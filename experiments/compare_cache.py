"""Measure solve before and after caching on paired inputs in isolated processes."""
import argparse
import csv
from functools import partial
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile

from .compare_ants import cases
from .compare_planners import measure_child


def compare(task, before, after):
    index, (group, case) = task
    versions = [("before", before), ("after", after)]
    if index % 2:
        versions.reverse()
    rows = []
    for version, checkout in versions:
        result = measure_child(case, checkout, "optimized")
        rows.append(dict(group=group, **result, version=version))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="checkout of the optimized solver before caching")
    parser.add_argument("output", type=Path)
    parser.add_argument("--external-data", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    before = args.before.resolve()
    after = Path(__file__).resolve().parents[1]
    if before == after or not (before / "rebalance/planner.py").is_file():
        parser.error("Provide a separate checkout containing the baseline planner.")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile("w", dir=args.output.parent, newline="", delete=False) as out:
        path = Path(out.name)
        try:
            fields = ("group", "case_id", "version", "method", "cpu_ms", "wall_ms", "rss_mib",
                      "complete", "km", "makespan", "solution_sha256", "error")
            writer = csv.DictWriter(out, fields, lineterminator="\n")
            writer.writeheader()
            run = partial(compare, before=before, after=after)
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                for rows in pool.map(run, enumerate(cases(args.external_data))):
                    writer.writerows(rows)
            out.flush()
            path.replace(args.output)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
