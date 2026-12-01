"""Check explicit paths and unexpected closures on two urban street extracts."""

import argparse
import csv
import gzip
from itertools import permutations
import json
from pathlib import Path
import struct
from zipfile import ZipFile

from docs.benchmarks_v2.benchmark import RoadGraph
from rebalance.dispatch import Dispatch
from rebalance.routing import Router

from .instances import checked_file


def karlsruhe(path):
    coords, arcs = {}, []
    with ZipFile(path) as archive:
        with archive.open("osm-bawu/osm-bawu.co") as lines:
            for line in lines:
                if line.startswith(b"v "):
                    _, node, lon, lat = line.split()
                    x, y = int(lon), int(lat)
                    if 8380000 <= x <= 8440000 and 48990000 <= y <= 49020000:
                        coords[int(node)] = x / 1e6, y / 1e6
        with archive.open("osm-bawu/osm-bawu.gr") as lines:
            for line in lines:
                if line.startswith(b"a "):
                    _, a, b, weight = line.split()
                    a, b = int(a), int(b)
                    if a in coords and b in coords:
                        arcs.append((a, b, int(weight)))
    return coords, arcs


def new_york(path):
    # The published mirror stores the DIMACS arcs as compressed sparse rows.
    with gzip.open(path) as stream:
        magic, version, endian, length = struct.unpack("<4sIII", stream.read(16))
        if (magic, version, endian) != (b"GSNP", 1, 0x01020304):
            raise ValueError("Unexpected graph snapshot format")
        header = json.loads(stream.read(length))
        stream.read(-(16 + length) % 256)
        buffer = stream.read()

    def column(spec):
        types = {"u32": "I", "f32": "f", "f64": "d"}
        return struct.unpack_from(f"<{spec['length']}{types[spec['dtype']]}", buffer, spec["byteOffset"])

    columns = {c["meta"]["name"]: column(c["data"]) for c in header["nodeColumns"]}
    coords = {i: (x, y) for i, (x, y) in enumerate(zip(columns["longitude"], columns["latitude"]))
              if -74.03 <= x <= -73.94 and 40.69 <= y <= 40.80}
    rows, targets, weights = [column(header["core"][k]) for k in ("rowPtr", "colIdx", "weights")]
    if len(rows) - 1 != 264346 or rows[0] != 0 or rows[-1] != len(targets) or len(targets) != 733846:
        raise ValueError("Unexpected dimensions in New York source")
    arcs = [(a, targets[i], weights[i]) for a in coords for i in range(rows[a], rows[a+1])
            if targets[i] in coords]
    return coords, arcs


def check_cost(paths, router, source, target, closed, expected):
    node, cost = source, 0
    for edge_id in paths:
        edge = router.roads[edge_id]
        if edge.source != node or edge_id in closed:
            raise ValueError(f"Invalid traversal of {edge_id} from {node}")
        node, cost = edge.target, cost + edge.minutes
    if node != target or cost != expected:
        raise ValueError(f"Expected {expected} at {target}, got {cost} at {node}")
    return cost


def road_checks(name, coords, arcs, anchors):
    # Use the graph's native weight in both slots. No conversion to physical units.
    nodes = [{"id": str(i)} for i in coords]
    edges = [dict(id=str(i), distance_km=w, travel_minutes={"night": w},
                  **{"from": str(a), "to": str(b)}) for i, (a, b, w) in enumerate(arcs)]
    case = dict(period="night", nodes=nodes, edges=edges)
    oracle, router = RoadGraph(case), Router(case)
    stops = [str(min(coords, key=lambda n: ((coords[n][0]-x)**2 + (coords[n][1]-y)**2, n)))
             for x, y in anchors]
    if len(set(stops)) != len(anchors):
        raise ValueError("Road test anchors must represent distinct intersections")

    for source, target in permutations(stops, 2):
        initial = router.path(source, target)
        expected = oracle.path(source, target)
        initial_cost = check_cost(initial, router, source, target, set(), expected[1])
        if len(initial) < 3:
            raise ValueError("Need distinct committed and future edges for the closure test")
        middle = router.roads[initial[len(initial) // 2]]
        closed = frozenset(e.id for n in (middle.source, middle.target) for e in router.outgoing[n]
                           if {e.source, e.target} == {middle.source, middle.target})
        # At time zero the van commits to the first edge. Only then inject a road report.
        events = []
        truck = dict(id="v", start_node_id=source, capacity=10)
        stations = [dict(id=node, node_id=node) for node in (source, target)]
        plan = {"v": [dict(station_id=source, pickup=1), dict(station_id=target, drop=1)]}
        dispatch = Dispatch(router, [truck], stations, plan, events.append)
        dispatch.step()
        first = router.roads[initial[0]]
        van = dispatch.vans["v"]
        if van.on_road != first.id or van.load != 1 or van.index != 1:
            raise ValueError("Wrong departure state")
        dispatch.close(first.minutes / 2, sorted(closed))
        remaining = oracle.path(first.target, target, closed)
        row = dict(graph=name, nodes=len(nodes), arcs=len(edges), source=source, target=target,
                   baseline_cost=initial_cost, closed_from=middle.source, closed_to=middle.target)
        if remaining is None:
            try:
                dispatch.step()
            except ValueError as exc:
                if "No open path" not in str(exc):
                    raise
            else:
                raise ValueError("Dispatcher accepted a disconnected destination")
            yield dict(row, outcome="disconnected", closure_cost=None)
            continue
        while dispatch.queue:
            dispatch.step()
        actual = van.stops[1]["edge_ids"]
        replans = [e for e in events if e["kind"] == "replan"]
        if actual[0] != first.id or van.load != 0 or van.index != 2 or len(replans) != 1:
            raise ValueError("Closure replay lost the committed prefix, cargo or service order")
        update = replans[0]
        if (update["node"], update["load"], update["completed_stops"]) != (first.target, 1, 1):
            raise ValueError("Replan did not preserve the junction, cargo and completed pickup")
        cost = first.minutes + check_cost(actual[1:], router, first.target, target, closed, remaining[1])
        yield dict(row, outcome="rerouted", closure_cost=cost)
    oracle.path.cache_clear()


def run(data, output):
    jobs = [
        ("DIMACS New York", new_york, "road-ny.gsnp.gz",
         [(-74.008, 40.713), (-73.989, 40.735), (-73.982, 40.754), (-73.962, 40.779)]),
        ("OSM Karlsruhe", karlsruhe, "osm-bawu.zip",
         [(8.389, 49.006), (8.402, 49.011), (8.422, 49.006), (8.408, 48.995)]),
    ]
    rows = []
    for name, load, file, anchors in jobs:
        coords, arcs = load(checked_file(data, file))
        rows.extend(road_checks(name, coords, arcs, anchors))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Checked {len(rows)} directed routes before and after a closure")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.data, args.output)
