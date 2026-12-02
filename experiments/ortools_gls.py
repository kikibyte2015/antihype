"""Optional OR-Tools GLS comparator with one mandatory visit per unit of station imbalance."""

from math import inf
from time import process_time
from ortools.constraint_solver import pywrapcp, routing_enums_pb2
from rebalance.planner import run_plan
from rebalance.routing import Router
from rebalance.search import nearby_plan


def solve_gls(case, search_ms=100, *, cpu_budget_ms=None):
    started = process_time()
    def remaining_ms():
        return cpu_budget_ms - 1000 * (process_time() - started)

    router = Router(case, "km")
    vans = case["trucks"]
    # Interchangeable unit visits permit arbitrary splits across vans and repeated stations.
    units, locations, changes = {}, [], []
    for station in case["stations"]:
        sid = station["id"]
        balance = station["available"] - station["target"]
        units[sid] = list(range(len(locations), len(locations) + abs(balance)))
        locations.extend([station["node_id"]] * abs(balance))
        changes.extend([1 if balance > 0 else -1] * abs(balance))
    if not locations:
        result = run_plan(case, {v["id"]: [] for v in vans}, router)
        if cpu_budget_ms is not None and remaining_ms() < 0:
            raise ValueError("No verified GLS plan within the CPU checkpoint")
        return result
    start = len(locations)
    end = start + len(vans)
    locations.extend(v["start_node_id"] for v in vans)
    locations.append(None)  # shared free end; no return to the depot
    changes.extend([0] * (len(vans) + 1))
    by_unit = {unit: sid for sid, ids in units.items() for unit in ids}
    manager = pywrapcp.RoutingIndexManager(len(locations), len(vans), list(range(start, end)), [end] * len(vans))
    model = pywrapcp.RoutingModel(manager)
    scale = 10**6
    deadline = round(case["deadline_minutes"] * scale)
    # Share immutable rows for unit copies before registering native cost matrices.
    unique_locations = set(locations)
    matrices = []
    for metric in (0, 1):
        rows = {}
        for origin in unique_locations:
            values = {}
            for dest in unique_locations:
                value = router.cost(origin, dest)[metric] if origin is not None and dest is not None else 0
                values[dest] = round(scale * value) if value != inf else 10**12
            rows[origin] = [values[dest] for dest in locations]
        matrices.append(model.RegisterTransitMatrix([rows[n] for n in locations]))
    model.SetArcCostEvaluatorOfAllVehicles(matrices[0])
    model.AddDimension(matrices[1], 0, deadline, True, "time")
    model.AddDimensionWithVehicleCapacity(model.RegisterUnaryTransitVector(changes), 0,
                                         [v["capacity"] for v in vans], True, "load")
    for i in range(len(vans)):
        model.GetDimensionOrDie("load").CumulVar(model.End(i)).SetValue(0)
    def extract(successor):
        plan = {v["id"]: [] for v in vans}
        for i, van in enumerate(vans):
            stops = plan[van["id"]]
            index = successor(model.Start(i))
            while not model.IsEnd(index):
                unit = manager.IndexToNode(index)
                sid = by_unit[unit]
                action = "pickup" if changes[unit] > 0 else "drop"
                if stops and stops[-1]["station_id"] == sid:
                    stops[-1][action] += 1
                else:
                    stops.append({"station_id": sid, action: 1})
                index = successor(index)
        return plan

    verified = None

    def record(plan):
        nonlocal verified
        if remaining_ms() <= 0:
            return
        try:
            candidate = run_plan(case, plan, router)
        except ValueError:
            return
        if remaining_ms() >= 0:
            key = lambda result: (round(result[1]["distance_km"], 9), round(result[1]["makespan_minutes"], 9))
            if verified is None or key(candidate) < key(verified):
                verified = candidate

    if cpu_budget_ms is not None:
        def on_solution():
            if remaining_ms() <= 0:
                model.solver().FinishCurrentSearch()
            else:
                record(extract(lambda idx: model.NextVar(idx).Value()))
        model.AddAtSolutionCallback(on_solution)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromMilliseconds(search_ms)
    model.CloseModelWithParameters(params)
    try:
        seed = nearby_plan(case, router)
    except ValueError:
        seed = None
    assignment = None
    if seed is not None:
        if cpu_budget_ms is not None:
            record(seed)
        warm = []
        for v in vans:
            visits = []
            for stop in seed[v["id"]]:
                count = stop.get("pickup", 0) + stop.get("drop", 0)
                visits.extend(manager.NodeToIndex(units[stop["station_id"]].pop()) for _ in range(count))
            warm.append(visits)
        assignment = model.ReadAssignmentFromRoutes(warm, True)
    if cpu_budget_ms is not None:
        left = int(remaining_ms())
        if left > 0:
            params.time_limit.FromMilliseconds(left)
            if assignment:
                model.SolveFromAssignmentWithParameters(assignment, params)
            else:
                model.SolveWithParameters(params)
        if verified is None:
            raise ValueError("No verified GLS plan within the CPU checkpoint")
        return verified
    answer = model.SolveFromAssignmentWithParameters(assignment, params) if assignment else model.SolveWithParameters(params)
    if not answer:
        raise ValueError("No GLS assignment within the search limit")
    return run_plan(case, extract(lambda idx: answer.Value(model.NextVar(idx))), router)
