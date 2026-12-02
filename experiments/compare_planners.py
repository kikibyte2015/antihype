"""Measure four planners in fresh processes on the same checksummed cases."""
import argparse
import csv
from functools import partial
import hashlib
import json
import resource
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile
from time import perf_counter, process_time


def measure(checkout, method, repeats, budget_ms=None):
    sys.path.insert(0, checkout)
    if method in ("gls", "gls_matched"):
        from experiments.ortools_gls import solve_gls
        solver = partial(solve_gls, cpu_budget_ms=budget_ms)
    elif method == "hybrid":
        from rebalance.hybrid import hybrid as solver
    else:
        from rebalance.planner import solve as solver
    case = json.load(sys.stdin)
    cpu, wall = [], []
    for repeat in range(repeats):
        start, real = process_time(), perf_counter()
        error = ""
        try:
            solution, metrics = solver(case)
        except ValueError as exc:
            solution, metrics, error = None, {}, str(exc)
        cpu.append(1000 * (process_time() - start))
        wall.append(1000 * (perf_counter() - real))
        if repeat + 1 < repeats:
            del solution, metrics
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform != "darwin":
        rss *= 1024
    digest = hashlib.sha256(json.dumps(solution, sort_keys=True).encode()).hexdigest() if solution else ""
    return dict(cpu_ms=round(median(cpu), 4), wall_ms=round(median(wall), 4),
                rss_mib=round(rss / 2**20, 3), complete=metrics.get("complete", False),
                km=metrics.get("distance_km", ""), makespan=metrics.get("makespan_minutes", ""),
                solution_sha256=digest, error=error)


def measure_child(case, checkout, method, budget_ms=None):
    repeats = 1 if method.startswith("gls") else 3
    cmd = [sys.executable, __file__, "--measure", str(checkout), method, str(repeats)]
    if budget_ms is not None:
        cmd.append(str(budget_ms))
    result = subprocess.run(cmd, input=json.dumps(case), text=True, capture_output=True, check=True)
    return dict(case_id=case["id"], method=method, **json.loads(result.stdout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="directory exported from revision f5fca8b")
    parser.add_argument("output", type=Path)
    parser.add_argument("--external-data", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    from .compare_ants import cases
    current = Path(__file__).resolve().parents[1]
    def run(task):
        group, case = task
        rows = []
        for method in ("original", "optimized", "hybrid", "gls"):
            checkout = args.original.resolve() if method == "original" else current
            rows.append(dict(group=group, **measure_child(case, checkout, method)))
        budget = next(r["cpu_ms"] for r in rows if r["method"] == "hybrid")
        rows.append(dict(group=group, **measure_child(case, current, "gls_matched", budget)))
        return rows
    fields = ("group", "case_id", "method", "cpu_ms", "wall_ms", "rss_mib", "complete", "km",
              "makespan", "solution_sha256", "error")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile("w", dir=args.output.parent, newline="", delete=False) as out:
        path = Path(out.name)
        try:
            writer = csv.DictWriter(out, fields, lineterminator="\n")
            writer.writeheader()
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                for i, rows in enumerate(pool.map(run, cases(args.external_data)), 1):
                    writer.writerows(rows)
                    if i % 100 == 0:
                        print(i, "cases", flush=True)
            out.flush()
            path.replace(args.output)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--measure"]:
        print(json.dumps(measure(sys.argv[2], sys.argv[3], int(sys.argv[4]),
                                 float(sys.argv[5]) if len(sys.argv) > 5 else None)))
    else:
        main()
