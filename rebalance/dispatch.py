"""Online dispatch. Only the event driver has access to future messages."""

from collections import deque
from dataclasses import dataclass, field
from heapq import heappop, heappush

from docs.benchmarks_v2.benchmark import EPS


@dataclass
class Van:
    node: str
    stops: list
    capacity: int
    load: int = 0
    index: int = 0
    # The next junction becomes the current node only when the van arrives.
    on_road: str = ""
    remaining: deque = field(default_factory=deque)
    started_leg: bool = False


class Dispatch:
    def __init__(self, router, trucks, stations, plan, emit=None):
        self.router = router
        self.emit = emit
        self.closed = frozenset()
        self.stations = {s["id"]: s["node_id"] for s in stations}
        self.queue = []
        self.vans = {}
        for truck in trucks:
            tid = truck["id"]
            stops = [dict(stop, edge_ids=[]) for stop in plan[tid]]
            self.vans[tid] = Van(truck["start_node_id"], stops, truck["capacity"])
            if stops:
                heappush(self.queue, (0.0, tid))

    def log(self, kind, minute, **fields):
        if self.emit:
            self.emit(dict(kind=kind, minute=minute, **fields))

    def close(self, minute, edge_ids):
        unknown = set(edge_ids) - self.router.roads.keys()
        if unknown:
            raise ValueError(f"Unknown road IDs: {sorted(unknown)}")
        self.closed = self.closed.union(edge_ids)
        self.log("closure", minute, edge_ids=list(edge_ids))

    def step(self):
        minute, tid = heappop(self.queue)
        van = self.vans[tid]
        if van.on_road:
            van.node = self.router.roads[van.on_road].target
            van.on_road = ""
        while van.index < len(van.stops):
            stop = van.stops[van.index]
            target = self.stations[stop["station_id"]]
            affected = self.closed.intersection(van.remaining)
            if not van.started_leg or affected:
                revised = self.router.path(van.node, target, self.closed)
                if affected:
                    self.log("replan", minute, truck_id=tid, node=van.node, load=van.load,
                             completed_stops=van.index, old_path=list(van.remaining), new_path=revised)
                elif revised:
                    self.log("leg", minute, truck_id=tid, node=van.node, station_id=stop["station_id"],
                             planned_path=revised, load=van.load)
                van.remaining = deque(revised)
                van.started_leg = True
            if van.remaining:
                van.on_road = van.remaining.popleft()
                road = self.router.roads[van.on_road]
                stop["edge_ids"].append(road.id)
                self.log("depart", minute, truck_id=tid, edge_id=road.id, load=van.load,
                         arrive_minute=minute + road.minutes)
                heappush(self.queue, (minute + road.minutes, tid))
                return
            van.load += stop.get("pickup", 0) - stop.get("drop", 0)
            if not 0 <= van.load <= van.capacity:
                raise ValueError(f"{tid}: invalid load at {van.node}")
            van.index += 1
            van.started_leg = False
            self.log("service", minute, truck_id=tid, node=van.node, station_id=stop["station_id"],
                     pickup=stop.get("pickup", 0), drop=stop.get("drop", 0), load=van.load)

    def solution(self):
        return {"routes": [{"truck_id": tid, "stops": van.stops} for tid, van in self.vans.items()]}


def simulate(router, case, plan, emit=None, receive=None):
    """Introduce each event before new road entries, including ties at a junction."""
    fleet = Dispatch(router, case["trucks"], case["stations"], plan, emit)
    events = deque(sorted(case["events"], key=lambda e: e["at_minute"]))
    while fleet.queue:
        minute, _ = fleet.queue[0]
        while events and events[0]["at_minute"] <= minute + EPS:
            event = events.popleft()
            roads = receive(event, fleet) if receive else event["edge_ids"]
            if roads:
                fleet.close(event["at_minute"], roads)
        fleet.step()
    return fleet.solution()
