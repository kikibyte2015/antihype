"""Ant-colony search over capacitated pickup/drop visits, with verified road replay."""

from math import inf
from random import Random
from time import process_time

from docs.benchmarks_v2.benchmark import EPS
from rebalance.planner import run_plan
from rebalance.routing import Router


def construct(case, stations, router, trail, rng, exploit):
    """Choose a van and a pickup whenever cargo is empty; finish unloading before switching."""
    vans = case["trucks"]
    remaining = [s["available"] - s["target"] for s in stations]
    nodes = [v["start_node_id"] for v in vans]
    minutes = [0.0] * len(vans)
    plan = {v["id"]: [] for v in vans}
    transitions = []
    load = 0
    active = None
    while any(remaining):
        choices = []
        weights = []
        for van in (range(len(vans)) if active is None else (active,)):
            for i, balance in enumerate(remaining):
                quantity = min(balance, vans[van]["capacity"] - load) if balance > 0 else -min(-balance, load)
                if quantity == 0:
                    continue
                target = stations[i]["node_id"]
                km, duration = router.cost(nodes[van], target)
                if km == inf or minutes[van] + duration > case["deadline_minutes"] + EPS:
                    continue
                edge = (nodes[van], target)
                # Favour short moves and larger batches without forcing a full load.
                weight = trail.get(edge, 1.0) * abs(quantity) ** 0.5 / (0.25 + km) ** 2
                choices.append((van, i, quantity, duration, edge))
                weights.append(weight)
        if not choices:
            return None
        if exploit or rng.random() < 0.65:
            choice = choices[max(range(len(choices)), key=weights.__getitem__)]
        else:
            choice = rng.choices(choices, weights=weights, k=1)[0]
        van, i, quantity, duration, edge = choice
        action = "pickup" if quantity > 0 else "drop"
        plan[vans[van]["id"]].append({"station_id": stations[i]["id"], action: abs(quantity)})
        load += quantity
        remaining[i] -= quantity
        nodes[van] = edge[1]
        minutes[van] += duration
        active = van if load else None
        transitions.append(edge)
    return plan, transitions


def search(case, seed, *, rounds=5, ants=5, pheromones=True, latest_finish=inf):
    """Yield (CPU seconds since entry, verified result) at each incumbent improvement."""
    start = process_time()
    rng = Random(seed)
    routers = {key: Router(case, key) for key in ("km", "minutes")}
    stations = [s for s in case["stations"] if s["available"] != s["target"]]
    trail = {}
    best_rank = (inf, inf)
    for iteration in range(rounds):
        round_rank = (inf, inf)
        round_edges = []
        for ant in range(ants):
            router = routers["minutes" if ant == ants - 1 else "km"]
            built = construct(case, stations, router, trail, rng, exploit=(iteration == ant == 0))
            if built is None:
                continue
            plan, edges = built
            try:
                result = run_plan(case, plan, router)
            except ValueError:
                continue
            metrics = result[1]
            rank = (round(metrics["distance_km"], 9), round(metrics["makespan_minutes"], 9))
            if rank < round_rank:
                round_rank, round_edges = rank, edges
            if metrics["makespan_minutes"] <= latest_finish + EPS and rank < best_rank:
                best_rank = rank
                yield process_time() - start, result
                if rank == (0, 0):
                    return
        if not pheromones:
            continue
        # The untouched edges have implicit pheromone 1. Excess above that floor evaporates.
        trail = {edge: 1.0 + 0.8 * (value - 1.0) for edge, value in trail.items()}
        for edge in set(round_edges):
            trail[edge] = trail.get(edge, 1.0) + 1.0
