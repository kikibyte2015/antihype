"""Distance-oriented construction and bounded local search over feasible van loads."""

from math import inf

from docs.benchmarks_v2.benchmark import EPS


def earliest_delivery_plan(case, router):
    """Course greedy ordering, using fastest-path tree costs shared across destinations."""
    supply = {s["id"]: s["available"] - s["target"] for s in case["stations"]
              if s["available"] > s["target"]}
    deficits = sorted((s["available"] - s["target"], s["id"]) for s in case["stations"]
                      if s["available"] < s["target"])
    nodes = {s["id"]: s["node_id"] for s in case["stations"]}
    positions = {v["id"]: v["start_node_id"] for v in case["trucks"]}
    ready = dict.fromkeys(positions, 0.0)
    stops = {tid: [] for tid in positions}
    for delta, dest in deficits:
        needed = -delta
        while needed:
            best = None
            for source, stock in supply.items():
                if stock == 0:
                    continue
                km, minutes = router.cost(nodes[source], nodes[dest])
                if minutes == inf:
                    continue
                for van in case["trucks"]:
                    tid = van["id"]
                    approach_km, approach_min = router.cost(positions[tid], nodes[source])
                    if approach_min == inf:
                        continue
                    count = min(stock, needed, van["capacity"])
                    finish = ready[tid] + approach_min + minutes
                    option = (finish, (approach_km + km) / count, tid, source, count)
                    if best is None or option < best:
                        best = option
            if best is None:
                break
            finish, _, tid, source, count = best
            stops[tid].extend([{"station_id": source, "pickup": count},
                               {"station_id": dest, "drop": count}])
            supply[source] -= count
            needed -= count
            positions[tid], ready[tid] = nodes[dest], finish
    return stops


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


class _Route:
    """Open path and load at every insertion gap. Rebuilt only after an accepted move."""

    def __init__(self, stops, start, capacity, deadline, nodes, costs):
        self.stops = stops
        self.shifts_exhausted = False
        self.capacity = capacity
        self.deadline = deadline
        self.costs = costs
        self.points = [start]
        self.loads = [0]
        self.km = self.minutes = 0.0
        for stop in stops:
            node = nodes[stop["station_id"]]
            km, minutes = costs[self.points[-1]][node]
            self.km += km
            self.minutes += minutes
            self.points.append(node)
            self.loads.append(self.loads[-1] + stop.get("pickup", 0) - stop.get("drop", 0))
        self.points.append(None)  # Open route: the final stop has no return leg.
        self.score = self.km if self.minutes <= deadline + EPS else inf

    def bridge(self, left, right, first, last):
        """Cost of replacing left -> right by left -> first ... last -> right, excluding the middle."""
        a = self.costs[left][first]
        b = self.costs[last][right]
        old = self.costs[left][right]
        return a[0] + b[0] - old[0], a[1] + b[1] - old[1]

    def best_shift(self, i):
        # Moving a stop left adds its quantity to the intervening prefix loads;
        # moving it right subtracts it. Once a prefix violates capacity, all
        # farther moves in that direction violate the same prefix.
        p, loads = self.points, self.loads
        quantity = loads[i + 1] - loads[i]
        low = high = i
        while low and 0 <= loads[low - 1] + quantity <= self.capacity:
            low -= 1
        while high + 1 < len(self.stops) and 0 <= loads[high + 2] - quantity <= self.capacity:
            high += 1
        node = p[i + 1]
        removed_km, removed_min = self.bridge(p[i], p[i + 2], node, node)
        base_km, base_min = self.km - removed_km, self.minutes - removed_min
        best_j, best_km = i, self.score
        for j in range(low, high + 1):
            if j == i:
                continue
            gap = j if j < i else j + 1
            added_km, added_min = self.bridge(p[gap], p[gap + 1], node, node)
            km = base_km + added_km
            if km + EPS < best_km and base_min + added_min <= self.deadline + EPS:
                best_j, best_km = j, km
        return best_j


def improve(case, router, plan, rounds=8):
    """First-improving local search with incremental distance, time and load checks."""
    nodes = {s["id"]: s["node_id"] for s in case["stations"]}
    fleet = {v["id"]: v for v in case["trucks"]}
    targets = {nodes[stop["station_id"]] for stops in plan.values() for stop in stops}
    origins = targets | {v["start_node_id"] for v in fleet.values()}
    costs = {a: {b: router.cost(a, b) for b in targets} for a in origins}
    for arcs in costs.values():
        arcs[None] = (0.0, 0.0)

    def profile(tid, stops):
        van = fleet[tid]
        return _Route(stops, van["start_node_id"], van["capacity"], case["deadline_minutes"], nodes, costs)

    routes = {tid: profile(tid, list(stops)) for tid, stops in plan.items()}

    def relocate_transfer():
        for tid, source in routes.items():
            stops, p = source.stops, source.points
            for i, (pickup, drop) in enumerate(zip(stops, stops[1:])):
                count = pickup.get("pickup")
                if not count or count != drop.get("drop"):
                    continue
                first, last = p[i + 1:i + 3]
                middle_km, middle_min = costs[first][last]
                km, minutes = source.bridge(p[i], p[i + 3], first, last)
                if source.minutes - minutes - middle_min > source.deadline + EPS:
                    continue
                remaining_km = source.km - km - middle_km
                for other, dest in routes.items():
                    if other == tid:
                        continue
                    for j, load in enumerate(dest.loads):
                        if load + count > dest.capacity:
                            continue
                        km, minutes = dest.bridge(dest.points[j], dest.points[j + 1], first, last)
                        if dest.minutes + minutes + middle_min > dest.deadline + EPS:
                            continue
                        new_km = dest.km + km + middle_km
                        if remaining_km + new_km + EPS < source.score + dest.score:
                            routes[tid] = profile(tid, stops[:i] + stops[i + 2:])
                            routes[other] = profile(other, dest.stops[:j] + [pickup, drop] + dest.stops[j:])
                            return True
        return False

    for _ in range(rounds):
        changed = relocate_transfer()
        for tid, route in routes.items():
            # Accepted moves replace the affected profiles, invalidating this result.
            if route.shifts_exhausted:
                continue
            for i in range(len(route.stops)):
                j = route.best_shift(i)
                if j != i:
                    stops = route.stops.copy()
                    stops.insert(j, stops.pop(i))
                    routes[tid] = profile(tid, stops)
                    changed = True
                    break
            else:
                route.shifts_exhausted = True
        if not changed:
            break
    return {tid: route.stops for tid, route in routes.items()}
