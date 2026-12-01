"""Per-stop route sheets and reproducible, paired manifest runs."""

import csv
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from docs.benchmarks_v2.benchmark import read_json

from .planner import baseline, solve


def route_sheet(result):
    solution, replay = result
    by_truck = {route["truck_id"]: route for route in replay["routes"]}
    sheets = []
    for route in solution["routes"]:
        trip = by_truck[route["truck_id"]]
        departure = 0.0
        stops = []
        for stop, visit in zip(route["stops"], trip["visits"]):
            arrival = visit["at_minute"]
            stops.append(dict(stop, depart_minute=departure, arrive_minute=arrival,
                              travel_minutes=arrival - departure, load_after=visit["load_after"]))
            departure = arrival
        sheets.append(dict(truck_id=route["truck_id"], stops=stops, minutes=trip["minutes"],
                           distance_km=trip["distance_km"], final_load=trip["load"]))
    return {key: replay[key] for key in ("complete", "unmet_target", "distance_km", "makespan_minutes",
                                         "final_stock")} | {"routes": sheets}


def run_suite(manifest_path, output):
    manifest = read_json(manifest_path)
    entries = manifest["cases"]
    if len({c["id"] for c in entries}) != len(entries) or len(entries) != manifest["total_cases"]:
        raise ValueError("Invalid manifest count or duplicate case IDs")
    fields = ("case_id", "difficulty", "period", "method", "complete", "unmet_target",
              "deadline_minutes", "distance_km", "makespan_minutes")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        with (folder / "metrics.csv").open("w", newline="") as table, \
                (folder / "routes.jsonl.gz").open("wb") as raw, \
                gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as archive:
            writer = csv.DictWriter(table, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for entry in entries:
                path = manifest_path.parent / entry["file"]
                if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
                    raise ValueError(f"{path}: checksum mismatch")
                case = read_json(path)
                try:
                    greedy = baseline(case)
                    optimized = solve(case, greedy)
                except ValueError as exc:
                    raise ValueError(f"{entry['id']}: {exc}") from exc
                record = {"case_id": entry["id"]}
                for method, result in (("greedy", greedy), ("optimized", optimized)):
                    sheet = route_sheet(result)
                    record[method] = sheet
                    writer.writerow(dict(case_id=case["id"], difficulty=case["difficulty"],
                                         period=case["period"], method=method, complete=sheet["complete"],
                                         unmet_target=sheet["unmet_target"], deadline_minutes=case["deadline_minutes"],
                                         distance_km=round(sheet["distance_km"], 9),
                                         makespan_minutes=round(sheet["makespan_minutes"], 9)))
                archive.write((json.dumps(record, separators=(",", ":")) + "\n").encode())
        for file in folder.iterdir():
            file.replace(output / file.name)
    print(f"{len(entries)} scenarios completed by both methods. Results in {output}")
