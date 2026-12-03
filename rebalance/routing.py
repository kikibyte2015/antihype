"""Directed Dijkstra trees for a single weekday's traffic weights."""

from dataclasses import dataclass
from heapq import heappop, heappush
from math import inf


@dataclass(frozen=True)
class Road:
    id: str
    source: str
    target: str
    km: float
    minutes: float


class Router:
    def __init__(self, case, objective="minutes"):
        if objective not in ("minutes", "km"):
            raise ValueError(f"Unknown routing objective {objective}")
        self.objective = objective
        self.outgoing = {node["id"]: [] for node in case["nodes"]}
        self.roads = {}
        for edge in case["edges"]:
            road = Road(edge["id"], edge["from"], edge["to"], edge["distance_km"],
                        edge["travel_minutes"][case["period"]])
            self.roads[road.id] = road
            self.outgoing[road.source].append(road)
        self.trees = {}
        # Only the most recent closure snapshot needs prepared adjacency lists.
        self._adjacency = (frozenset(), {})

    def _open_arcs(self, node, closed):
        if self.objective == "minutes":
            return [(e.target, e.minutes, e.km, e) for e in self.outgoing[node] if e.id not in closed]
        return [(e.target, e.km, e.minutes, e) for e in self.outgoing[node] if e.id not in closed]

    def _tree(self, source, closed):
        key = (source, closed)
        if key in self.trees:
            return self.trees[key]
        cached_closed, adjacency = self._adjacency
        if closed != cached_closed:
            adjacency = {}
            self._adjacency = (closed, adjacency)
        costs, parent = {source: (0.0, 0.0)}, {}
        queue = [(0.0, 0.0, source)]
        while queue:
            first, second, node = heappop(queue)
            if costs[node] != (first, second):
                continue
            arcs = adjacency.get(node)
            if arcs is None:
                arcs = adjacency[node] = self._open_arcs(node, closed)
            for target, primary, secondary, edge in arcs:
                cost = (first + primary, second + secondary)
                if cost < costs.get(target, (inf, inf)):
                    costs[target] = cost
                    parent[target] = edge
                    heappush(queue, (*cost, target))
        self.trees[key] = (costs, parent)
        return costs, parent

    def cost(self, source, target, closed=frozenset()):
        """Return (km, minutes). An unreachable leg has infinite cost."""
        costs, _ = self._tree(source, closed)
        a, b = costs.get(target, (inf, inf))
        return (b, a) if self.objective == "minutes" else (a, b)

    def path(self, source, target, closed=frozenset()):
        costs, parent = self._tree(source, closed)
        if target not in costs:
            raise ValueError(f"No open path from {source} to {target}")
        edges = []
        while target != source:
            edge = parent[target]
            edges.append(edge.id)
            target = edge.source
        return edges[::-1]
