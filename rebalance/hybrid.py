"""Opt-in distance improvement under the optimized plan's finish-time ceiling."""

from docs.benchmarks_v2.benchmark import EPS
from .ant_colony import search
from .planner import NoFeasiblePlan, solve


def hybrid(case, seed=11):
    try:
        best = solve(case)
    except NoFeasiblePlan as exc:
        # A failed heuristic does not establish infeasibility.
        original_error = exc
        best = None
    if best is not None and best[1]["distance_km"] == 0:
        return best
    limit = best[1]["makespan_minutes"] if best is not None else float("inf")
    for _, candidate in search(case, seed, latest_finish=limit):
        if best is None or candidate[1]["distance_km"] + EPS < best[1]["distance_km"]:
            best = candidate
    if best is None:
        raise NoFeasiblePlan(f"No verified hybrid plan. {original_error}") from original_error
    return best
