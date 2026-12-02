"""Benchmark standalone ACO against the production solver on identical inputs."""
import argparse
import csv
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile
from time import process_time

from docs.benchmarks_v2.benchmark import ROOT
from rebalance.planner import solve
from .ant_colony import search
from .instances import allocation_cases


SEEDS = (11, 23, 47)
FIELDS = ("group", "case_id", "method", "seed", "cpu_ms", "complete", "km", "makespan_min")


def row(group, case, method, seed, seconds, result):
    metrics = result[1] if result is not None else {}
    return (group, case["id"], method, seed, round(seconds * 1000, 6), bool(metrics),
            round(metrics["distance_km"], 9) if metrics else "",
            round(metrics["makespan_minutes"], 9) if metrics else "")


def compare(task):
    group, case = task
    durations = []
    for _ in range(3):
        start = process_time()
        try:
            current = solve(case)
        except ValueError:
            current = None
        durations.append(process_time() - start)
    budget = median(durations)
    rows = [row(group, case, "solve", "", budget, current)]
    for seed in SEEDS:
        start = process_time()
        budget_result = full_result = None
        for elapsed, result in search(case, seed):
            if elapsed <= budget:
                budget_result = result
            full_result = result
        total = process_time() - start
        # A checkpoint in the same trace; do not credit a candidate verified after the cap.
        rows.append(row(group, case, "aco_budget", seed, min(total, budget), budget_result))
        rows.append(row(group, case, "aco_full", seed, total, full_result))
        start = process_time()
        control = None
        for _, result in search(case, seed, pheromones=False):
            control = result
        rows.append(row(group, case, "no_pheromone", seed, process_time() - start, control))
    return rows


def cases(data):
    for entry in json.loads((ROOT / "manifest.json").read_text())["cases"]:
        raw = (ROOT / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"Case checksum mismatch: {entry['id']}")
        yield entry["difficulty"], json.loads(raw)
    if data:
        for _, case in allocation_cases(data):
            yield case["id"].split("-")[0], case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--external-data", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile("w", dir=args.output.parent, newline="", delete=False) as temp:
        path = Path(temp.name)
        try:
            writer = csv.writer(temp, lineterminator="\n")
            writer.writerow(FIELDS)
            with ProcessPoolExecutor(max_workers=args.workers) as pool:
                for i, rows in enumerate(pool.map(compare, cases(args.external_data)), 1):
                    writer.writerows(rows)
                    if i % 100 == 0:
                        print(f"{i} cases compared", flush=True)
            temp.flush()
            path.replace(args.output)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
