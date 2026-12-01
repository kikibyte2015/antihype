"""Greedy construction and validation against the unmodified course evaluator."""

from docs.benchmarks_v2 import benchmark

from .dispatch import simulate
from .routing import Router
from .search import improve, nearby_plan


def greedy_plan(case):
    routes = benchmark.greedy(case)["routes"]
    plan = {t["id"]: [] for t in case["trucks"]}
    plan.update({r["truck_id"]: r["stops"] for r in routes})
    return plan


def verify(case, solution):
    routes = solution["routes"]
    if {r["truck_id"] for r in routes} != {t["id"] for t in case["trucks"]}:
        raise ValueError("Missing van in solution")
    if any("edge_ids" not in stop for route in routes for stop in route["stops"]):
        raise ValueError("Every stop must declare its road path")
    replay = benchmark.evaluate(case, solution)
    if not replay["complete"]:
        raise ValueError(f"Incomplete plan, unmet target {replay['unmet_target']}")
    return replay


def run_plan(case, plan, router):
    solution = simulate(router, case, plan)
    return solution, verify(case, solution)


def baseline(case):
    return run_plan(case, greedy_plan(case), Router(case))


def solve(case, greedy_result=None):
    """Replay candidates on the supplied scenario and keep the shortest valid one."""
    greedy = greedy_plan(case)
    distance = Router(case, "km")
    best = greedy_result
    errors = []

    def consider(stops, router):
        nonlocal best
        try:
            candidate = run_plan(case, stops, router)
        except ValueError as exc:
            errors.append(str(exc))
            return
        if best is None or rank(candidate) < rank(best):
            best = candidate

    def rank(candidate):
        replay = candidate[1]
        return round(replay["distance_km"], 9), round(replay["makespan_minutes"], 9)

    if best is None:
        consider(greedy, Router(case))
    seeds = [greedy]
    try:
        seeds.append(nearby_plan(case, distance))
    except ValueError as exc:
        errors.append(str(exc))
    for seed in seeds:
        consider(seed, distance)
        improved = improve(case, distance, seed)
        if improved != seed:
            consider(improved, distance)
    if best is None:
        raise ValueError("No complete on-time candidate: " + "; ".join(dict.fromkeys(errors)))
    return best
