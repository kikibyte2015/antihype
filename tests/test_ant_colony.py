import json
import unittest

from docs.benchmarks_v2.benchmark import ROOT
from experiments.ant_colony import search


def case(name):
    return json.loads((ROOT / "cases" / (name + ".json")).read_text())


class AntColonyTests(unittest.TestCase):
    def test_seed_reproduces_verified_incumbents_on_capacity_case(self):
        city = case("edge_capacity_multiple_trips")
        def history():
            return [result for _, result in search(city, 23)]
        results = history()
        self.assertTrue(results)
        self.assertEqual(results, history())
        ranks = [(r["distance_km"], r["makespan_minutes"]) for _, r in results]
        self.assertEqual(ranks, sorted(set(ranks), reverse=True))
        for _, replay in results:
            self.assertTrue(replay["complete"])
            self.assertEqual(replay["unmet_target"], 0)
            for route in replay["routes"]:
                self.assertEqual(route["load"], 0)
                for visit in route["visits"]:
                    self.assertLessEqual(visit["load_after"], 10)

    def test_no_feasible_plan_is_not_counted_as_zero_distance(self):
        city = case("edge_closure_detour")
        city.update(deadline_minutes=0.1, events=[])
        self.assertEqual(list(search(city, 11)), [])

    def test_idle_vans_have_a_valid_zero_distance_plan(self):
        results = list(search(case("edge_balanced"), 47))
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0][1][1]["complete"])
        self.assertEqual(results[0][1][1]["distance_km"], 0)
