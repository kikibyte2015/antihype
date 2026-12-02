"""Allocate scooters, replay explicit road paths, or demonstrate a live closure."""

import argparse
import json
from pathlib import Path

from docs.benchmarks_v2.benchmark import ROOT, read_json, validate_case, write_json

from .dispatch import simulate
from .hybrid import hybrid
from .planner import baseline, greedy_plan, solve, verify
from .report import route_sheet, run_suite
from .routing import Router
from .visualization import visualize


def describe(event):
    kind = event["kind"]
    if kind == "closure":
        return "CLOSE " + ", ".join(event["edge_ids"])
    tid = event["truck_id"]
    if kind == "replan":
        return (f"{tid} REPLAN at {event['node']} with load {event['load']}, "
                f"{event['completed_stops']} stops completed: {' '.join(event['old_path'])} -> "
                f"{' '.join(event['new_path'])}")
    if kind == "depart":
        return f"{tid} enters {event['edge_id']} until {event['arrive_minute']:.2f}"
    if kind == "leg":
        return f"{tid} plans {' '.join(event['planned_path'])} to {event['station_id']}"
    return (f"{tid} at {event['station_id']} picks up {event['pickup']}, drops {event['drop']}, "
            f"load now {event['load']}")


def demo(case, interactive, log_path, *, open_browser=False, html=None):
    validate_case(case)
    # Construct stops before the message source is connected.
    plan = greedy_plan(dict(case, events=[]))
    events = []

    def emit(event):
        events.append(event)
        print(f"{event['minute']:6.2f}  {describe(event)}", flush=True)

    def receive(message, fleet):
        default = message["edge_ids"]
        print(f"Road report at minute {message['at_minute']:g}. Press Enter to close "
              f"{' '.join(default)}, type other directed edge IDs, or '-' to skip.")
        while True:
            answer = input("> ").strip()
            ids = answer.split() if answer else default
            if ids == ["-"]:
                return []
            if len(set(ids)) == len(ids) and all(road in fleet.router.roads for road in ids):
                return ids
            print("Choose distinct IDs from: " + " ".join(sorted(fleet.router.roads)))

    solution = simulate(Router(case), case, plan, emit, receive if interactive else None)
    closures = [{"at_minute": e["minute"], "edge_ids": e["edge_ids"]} for e in events if e["kind"] == "closure"]
    case = dict(case, events=closures)
    replay = verify(case, solution)
    if log_path:
        write_json(log_path, {"case_id": case["id"], "events": events,
                              "route_sheet": route_sheet((solution, replay))})
    visualize(case, solution, replay, "Live dispatch", html=html, open_browser=open_browser, events=events)
    return replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    single = commands.add_parser("solve", help="Solve a case and open its animated routes")
    single.add_argument("case", type=Path)
    single.add_argument("--method", choices=("greedy", "optimized", "hybrid"), default="optimized")
    single.add_argument("--output", type=Path, help="Also write an evaluator-ready solution JSON")
    single.add_argument("--sheet", type=Path, help="Also write stop timings, quantities, paths and metrics")
    live = commands.add_parser("demo", help="Dispatch vans while revealing road reports")
    live.add_argument("case", nargs="?", type=Path, default=ROOT / "cases/edge_closure_detour.json")
    live.add_argument("--interactive", action="store_true", help="Choose the roads when each report arrives")
    live.add_argument("--log", type=Path, help="Save the event timeline and validated route sheet")
    for command in (single, live):
        command.add_argument("--no-open", action="store_true", help="Skip opening the browser")
        command.add_argument("--html", type=Path, help="Save a reusable standalone HTML replay")
    suite = commands.add_parser("benchmark", help="Compare explicit plans on every manifest entry")
    suite.add_argument("--manifest", type=Path, default=ROOT / "manifest.json")
    suite.add_argument("--output-dir", type=Path, default=Path("results"))
    args = parser.parse_args()
    try:
        if args.command == "benchmark":
            run_suite(args.manifest, args.output_dir)
            return
        case = read_json(args.case)
        if args.command == "demo":
            replay = demo(case, args.interactive, args.log, open_browser=not args.no_open, html=args.html)
        else:
            methods = {"greedy": baseline, "optimized": solve, "hybrid": hybrid}
            result = methods[args.method](case)
            solution, replay = result
            if args.output:
                write_json(args.output, solution)
            if args.sheet:
                write_json(args.sheet, route_sheet(result))
            visualize(case, solution, replay, args.method, html=args.html, open_browser=not args.no_open)
        print(json.dumps({key: replay[key] for key in ("complete", "unmet_target",
                                                       "distance_km", "makespan_minutes")}, indent=2))
    except (ValueError, KeyError, TypeError, OSError, EOFError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
