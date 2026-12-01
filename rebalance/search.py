"""Distance-oriented construction and bounded local search over feasible van loads."""

from math import inf

from docs.benchmarks_v2.benchmark import EPS


def nearby_plan(case, router):
    """The next available van reserves the nearest feasible pickup or delivery."""
    stations = {s["id"]: s for s in case["stations"]}
    balance = {sid: s["available"] - s["target"] for sid, s in stations.items()}
    fleet = {t["id"]: t for t in case["trucks"]}
    node = {tid: t["start_node_id"] for tid, t in fleet.items()}
    ready = dict.fromkeys(fleet, 0.0)
    loads = dict.fromkeys(fleet, 0)
    plan = {tid: [] for tid in fleet}
    while any(balance.values()):
        choice = None
        for tid in sorted(fleet, key=lambda tid: (ready[tid], tid)):
            options = []
            for sid, remaining in balance.items():
                if remaining > 0:
                    count = min(remaining, fleet[tid]["capacity"] - loads[tid])
                else:
                    count = -min(-remaining, loads[tid])
                if count:
                    km, minutes = router.cost(node[tid], stations[sid]["node_id"])
                    if km < inf:
                        options.append((km, minutes, -abs(count), sid, count))
            if options:
                choice = min(options)
                break
        if choice is None:
            raise ValueError("No reachable pickup or delivery for remaining imbalance")
        _, minutes, _, sid, count = choice
        action = "pickup" if count > 0 else "drop"
        plan[tid].append({"station_id": sid, action: abs(count)})
        loads[tid] += count
        balance[sid] -= count
        ready[tid] += minutes
        node[tid] = stations[sid]["node_id"]
    return plan


def improve(case, router, plan, rounds=8):
    """First-improving relocation. Each accepted move shortens the affected routes."""
    station_nodes = {s["id"]: s["node_id"] for s in case["stations"]}
    starts = {t["id"]: t["start_node_id"] for t in case["trucks"]}
    capacities = {t["id"]: t["capacity"] for t in case["trucks"]}
    routes = {tid: list(stops) for tid, stops in plan.items()}
    nodes = set(starts.values()) | set(station_nodes.values())
    costs = {a: {b: router.cost(a, b) for b in station_nodes.values()} for a in nodes}
    deadline = case["deadline_minutes"]

    def length(tid, stops):
        node, load, km, minutes = starts[tid], 0, 0.0, 0.0
        for stop in stops:
            target = station_nodes[stop["station_id"]]
            leg_km, leg_minutes = costs[node][target]
            km += leg_km
            minutes += leg_minutes
            load += stop.get("pickup", 0) - stop.get("drop", 0)
            if not 0 <= load <= capacities[tid] or minutes > deadline + EPS:
                return inf
            node = target
        return km if load == 0 else inf

    def relocate_transfer():
        # Equal adjacent pickup/drop amounts form a self-contained transfer.
        for tid, stops in routes.items():
            for i, (pickup, drop) in enumerate(zip(stops, stops[1:])):
                if "pickup" not in pickup or pickup["pickup"] != drop.get("drop"):
                    continue
                remainder = stops[:i] + stops[i + 2:]
                remaining_km = length(tid, remainder)
                for other, dest in routes.items():
                    if other == tid:
                        continue
                    for j in range(len(dest) + 1):
                        candidate = dest[:j] + [pickup, drop] + dest[j:]
                        new_km = length(other, candidate)
                        if remaining_km + new_km + EPS < lengths[tid] + lengths[other]:
                            routes[tid], routes[other] = remainder, candidate
                            lengths[tid], lengths[other] = remaining_km, new_km
                            return True
        return False

    lengths = {tid: length(tid, stops) for tid, stops in routes.items()}
    for _ in range(rounds):
        changed = relocate_transfer()
        for tid, stops in routes.items():
            for i, stop in enumerate(stops):
                remainder = stops[:i] + stops[i + 1:]
                best, best_km = stops, lengths[tid]
                for j in range(len(stops)):
                    candidate = remainder[:j] + [stop] + remainder[j:]
                    km = length(tid, candidate)
                    if km + EPS < best_km:
                        best, best_km = candidate, km
                if best is not stops:
                    routes[tid], lengths[tid] = best, best_km
                    changed = True
                    break
        if not changed:
            break
    return routes
