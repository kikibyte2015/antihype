"""Run both planners independently and retain failures in the external benchmark table."""

import argparse
import csv
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from rebalance.planner import baseline, solve
from rebalance.report import route_sheet

from .instances import allocation_cases


def run(data, output):
    output.mkdir(parents=True, exist_ok=True)
    fields = ("case_id", "source_file", "nodes", "vans", "fleet", "transfers", "deadline_minutes",
              "method", "complete", "unmet_target", "distance_km", "makespan_minutes", "error")
    with TemporaryDirectory(dir=output) as temp:
        dest = Path(temp)
        with (dest / "metrics.csv").open("w", newline="") as table, \
                (dest / "routes.jsonl.gz").open("wb") as raw, \
                gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as archive:
            writer = csv.DictWriter(table, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for source, case in allocation_cases(data):
                stations = case["stations"]
                record = {"case_id": case["id"]}
                greedy = None
                for method in ("greedy", "optimized"):
                    row = dict(case_id=case["id"], source_file=source, method=method,
                               nodes=len(case["nodes"]), vans=len(case["trucks"]),
                               fleet=sum(s["available"] for s in stations),
                               transfers=sum(max(0, s["target"]-s["available"]) for s in stations),
                               deadline_minutes=case["deadline_minutes"])
                    try:
                        if method == "greedy":
                            greedy = result = baseline(case)
                        else:
                            result = solve(case, greedy)
                    except ValueError as exc:
                        row.update(complete=False, error=str(exc))
                        record[method] = {"error": str(exc)}
                    else:
                        sheet = route_sheet(result)
                        record[method] = sheet
                        row.update(complete=sheet["complete"], unmet_target=sheet["unmet_target"],
                                   distance_km=round(sheet["distance_km"], 9),
                                   makespan_minutes=round(sheet["makespan_minutes"], 9))
                    writer.writerow(row)
                archive.write((json.dumps(record, separators=(",", ":")) + "\n").encode())
                print(case["id"], flush=True)
        for file in dest.iterdir():
            file.replace(output / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="directory with the pinned source archives")
    parser.add_argument("output", type=Path, help="directory for external benchmark results")
    args = parser.parse_args()
    run(args.data, args.output)
