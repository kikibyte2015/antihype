"""Project external station inventories and travel matrices onto the course model."""

from datetime import datetime
import hashlib
from pathlib import Path
from zipfile import ZipFile

from docs.benchmarks_v2.benchmark import PERIODS, validate_case


# Reference speed used to supply a missing metric in the matrix-based experiments.
KM_PER_MINUTE = 24 / 60
SOURCES = {
    "emdrbs.zip": "af52e2fc6ef32feb3b71be8a90feb998c1a09a5ee321dfc0e5a4440a2d68f8ad",
    "citibike.zip": "c9d5be3e4569f8ad132956ce247bf3283ff604002787d6f675598ce916d31629",
    "hku.zip": "a78f1316bded822b2788b4fe51cb23408d8f261efe88c0c6bf2744f8a7afa140",
    "road-ny.gsnp.gz": "a5703c970f993a33bd623846e0fdf2296fc833443ee1fcd3e301743d1cd7c979",
    "osm-bawu.zip": "9e61561339c8b9102d99fa26fd070d2c3c047d76aee1856590eed8bdabc94e26",
}


def checked_file(folder, name):
    path = folder / name
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != SOURCES[name]:
        raise ValueError(f"{path}: source checksum mismatch")
    return path


def matrix_case(case_id, current, target, matrix_km, vans, deadline):
    """Node 0 is the depot. Preserve every non-depot quantity, balancing at the depot."""
    if len(current) != len(target) or len(matrix_km) != len(current) + 1:
        raise ValueError(f"{case_id}: wrong matrix or inventory dimensions")
    fleet = max(150, sum(current), sum(target))
    current = [fleet - sum(current)] + current
    target = [fleet - sum(target)] + target
    ids = [str(i) for i in range(len(current))]
    edges = []
    for i, row in enumerate(matrix_km):
        if len(row) != len(ids):
            raise ValueError(f"{case_id}: wrong matrix width")
        for j, km in enumerate(row):
            if i != j:
                edges.append({"id": f"{i}-{j}", "from": ids[i], "to": ids[j], "distance_km": km,
                              "travel_minutes": dict.fromkeys(PERIODS, km / KM_PER_MINUTE)})
    case = dict(version=2, distance_model="weighted_graph", day_type="weekday", period="night",
                difficulty="external", id=case_id, deadline_minutes=deadline, events=[],
                nodes=[{"id": node} for node in ids], edges=edges,
                stations=[dict(id=node, node_id=node, available=a, target=b)
                          for node, a, b in zip(ids, current, target)],
                trucks=[dict(id=f"v{i}", start_node_id="0", capacity=10, initial_load=0)
                        for i in range(vans)])
    validate_case(case)
    return case


def sabanci(archive):
    for number in range(1, 23):
        name = f"KocaSharafi-EMDRSP-DataSet/{number}.txt"
        lines = archive.read(name).decode().splitlines()
        n = int(lines[0])
        demand = list(map(int, lines[lines.index("# Scooter demand") + 1].split()))
        if n != len(demand) or demand[0] != 0:
            raise ValueError(f"{name}: unexpected demand vector")
        # Interpret signed demand as requested change in station inventory.
        current = [max(0, -d) for d in demand[1:]]
        target = [max(0, d) for d in demand[1:]]
        if max(sum(current), sum(target)) > 200:
            continue
        start = lines.index("# Distance matrix") + 1
        matrix = [[float(v) / 1000 for v in row.split()] for row in lines[start:start+n]]
        yield name, matrix_case(f"sabanci-{number:02}", current, target, matrix, 5, 540)


def hku(archive):
    # A matched vehicle-count experiment. Vary only the supplied fleet and network size.
    for vans in (2, 3):
        for n in (10, 15, 19, 25, 50):
            name = f"Datasets_0897/SDTBRP/Dataset_1/v{vans}n{n}_20_10800_false_M.txt"
            rows = [line.split() for line in archive.read(name).decode().splitlines() if line.strip()]
            count, vehicles, _, seconds = map(int, rows[0][:4])
            if (count, vehicles) != (n, vans) or [int(r[0]) for r in rows[1:n+1]] != list(range(n)):
                raise ValueError(f"{name}: unexpected station order or header")
            # The source README defines a positive e-bike quantity as surplus.
            surplus = [int(row[1]) for row in rows[2:n+1]]
            current = [max(0, x) for x in surplus]
            target = [max(0, -x) for x in surplus]
            matrix = [[float(s) / 60 * KM_PER_MINUTE for s in row] for row in rows[n+1:2*n+1]]
            yield name, matrix_case(f"hku-v{vans}-n{n}", current, target, matrix, vans, seconds / 60)


def citibike(archive):
    for name in sorted(archive.namelist()):
        if not name.endswith("_40.bbs"):
            continue
        date = Path(name).stem.split("_")[2]
        if datetime.strptime(date, "%Y%m%d").weekday() >= 5:
            continue
        rows = [line.split() for line in archive.read(name).decode().splitlines() if line.strip()]
        n, depots = map(int, rows[0])
        if depots != 1 or rows[n+1] != ["1"]:
            raise ValueError(f"{name}: expected one depot and one travel matrix")
        current, target = [], []
        for row in rows[1:n+1]:
            capacity, a, b = map(int, row[:3])
            if not (0 <= a <= capacity and 0 <= b <= capacity):
                raise ValueError(f"{name}: invalid station stock")
            if max(sum(current) + a, sum(target) + b) > 200:
                break
            current.append(a)
            target.append(b)
        # BBSS orders stations first and the depot last in BOTH matrix dimensions.
        indices = [n] + list(range(len(current)))
        matrix_rows = rows[n+2:2*n+3]
        matrix = [[int(matrix_rows[i][j]) * KM_PER_MINUTE for j in indices] for i in indices]
        yield name, matrix_case(f"citibike-{date}", current, target, matrix, 3, 540)


def allocation_cases(folder):
    for name, read in (("emdrbs.zip", sabanci), ("hku.zip", hku), ("citibike.zip", citibike)):
        with ZipFile(checked_file(folder, name)) as archive:
            yield from read(archive)
