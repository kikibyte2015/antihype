import json
from importlib.util import find_spec
from random import Random
import unittest

from docs.benchmarks_v2.benchmark import EPS, ROOT
from rebalance.hybrid import hybrid
from rebalance.planner import greedy_plan, solve
from rebalance.routing import Router
from rebalance.search import _Route, earliest_delivery_plan


class UpgradeTests(unittest.TestCase):
    def test_incremental_shifts_match_full_replay(self):
        random = Random(87)
        nodes = {i: i for i in range(7)}
        costs = {i: {j: (random.randint(1, 15), random.randint(1, 12)) if i != j else (0, 0)
                     for j in nodes} for i in nodes}
        for row in costs.values():
            row[None] = (0, 0)
        for _ in range(100):
            stops, load = [], 0
            for _ in range(12):
                change = random.choice([x for x in range(-load, 5 - load) if x])
                stops.append({"station_id": random.randrange(7),
                              "pickup" if change > 0 else "drop": abs(change)})
                load += change
            if load:
                stops.append({"station_id": 0, "drop": load})
            deadline = random.randint(45, 100)
            route = _Route(stops, 0, 4, deadline, nodes, costs)
            for i in range(len(stops)):
                best_index, best_km = i, route.score
                for j in range(len(stops)):
                    candidate = stops.copy()
                    candidate.insert(j, candidate.pop(i))
                    checked = _Route(candidate, 0, 4, deadline, nodes, costs)
                    if min(checked.loads) >= 0 and max(checked.loads) <= 4 and checked.score + EPS < best_km:
                        best_index, best_km = j, checked.score
                self.assertEqual(route.best_shift(i), best_index)

    def test_fast_construction_matches_reference(self):
        for name in ("edge_balanced", "edge_closure_detour", "medium_evening_s33", "hard_morning_s33"):
            city = json.loads((ROOT / "cases" / (name + ".json")).read_text())
            self.assertEqual(earliest_delivery_plan(city, Router(city)), greedy_plan(city))

    def test_hybrid_respects_original_finish(self):
        for name in ("easy_daytime_s11", "hard_morning_s33", "edge_closure_detour", "edge_balanced"):
            city = json.loads((ROOT / "cases" / (name + ".json")).read_text())
            original = solve(city)[1]
            result = hybrid(city)[1]
            self.assertTrue(result["complete"])
            self.assertLessEqual(result["distance_km"], original["distance_km"] + EPS)
            self.assertLessEqual(result["makespan_minutes"], original["makespan_minutes"] + EPS)


@unittest.skipUnless(find_spec("ortools"), "optional GLS experiment")
class SplitVisitTests(unittest.TestCase):
    def test_expired_budget_cannot_claim_a_verified_route(self):
        from experiments.ortools_gls import solve_gls
        city = json.loads((ROOT / "cases/edge_balanced.json").read_text())
        with self.assertRaisesRegex(ValueError, "CPU checkpoint"):
            solve_gls(city, cpu_budget_ms=0)

    def test_deadline_forces_both_vans_to_share_one_station(self):
        from experiments.ortools_gls import solve_gls
        city = json.loads((ROOT / "cases/edge_capacity_multiple_trips.json").read_text())
        city["deadline_minutes"] = 4
        plan, replay = solve_gls(city)
        self.assertTrue(replay["complete"])
        for route in plan["routes"]:
            self.assertEqual([(s.get("pickup", 0), s.get("drop", 0)) for s in route["stops"]],
                             [(10, 0), (0, 10)])
        self.assertEqual(replay["makespan_minutes"], 4)
