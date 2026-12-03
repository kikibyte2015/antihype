"""Regression cases for our planner and the online dispatcher."""

from contextlib import redirect_stdout
import io
import unittest
from unittest.mock import patch

from docs.benchmarks_v2.benchmark import ROOT, evaluate, read_json
from rebalance.__main__ import demo
from rebalance.dispatch import Dispatch, simulate
from rebalance.planner import baseline, greedy_plan, solve, verify
from rebalance.report import route_sheet
from rebalance.routing import Router


def case(name):
    return read_json(ROOT / "cases" / f"{name}.json")


class DispatchTests(unittest.TestCase):
    def test_external_message_during_trip_preserves_cargo_and_prefix(self):
        city = case("edge_parallel_vans")  # no scheduled closures
        fleet = Dispatch(Router(city), city["trucks"], city["stations"], greedy_plan(city))
        fleet.step()
        fleet.step()
        van = fleet.vans["v0"]
        self.assertEqual((van.on_road, van.index, van.load), ("A_X", 1, 6))
        self.assertEqual(list(van.remaining), ["X_D"])
        fleet.close(1, ["X_D", "D_X"])
        while fleet.queue:
            fleet.step()
        route = fleet.solution()["routes"][0]
        self.assertEqual(route["stops"][1]["edge_ids"], ["A_X", "X_C", "C_D"])
        city["events"] = [{"at_minute": 1, "edge_ids": ["X_D", "D_X"]}]
        result = verify(city, fleet.solution())
        self.assertEqual(result["makespan_minutes"], 8)
        self.assertEqual([r["load"] for r in result["routes"]], [0, 0])

    def test_exact_junction_and_mid_edge_closures(self):
        for name, minute, path in (("edge_closure_at_junction", 8, ["A_X", "X_C", "C_D"]),
                                   ("edge_closure_during_traversal", 4, ["A_X", "X_D"])):
            with self.subTest(name=name):
                city = case(name)
                solution, replay = baseline(city)
                self.assertEqual(solution["routes"][0]["stops"][-1]["edge_ids"], path)
                self.assertEqual(replay["makespan_minutes"], minute)

    def test_traffic_and_distance_have_distinct_paths(self):
        city = case("edge_traffic_changes_path")
        self.assertEqual(Router(city).path("A", "D"), ["A_X", "X_C", "C_D"])
        self.assertEqual(Router(city, "km").path("A", "D"), ["A_X", "X_D"])

    def test_cached_roads_follow_each_closure_snapshot(self):
        router = Router(case("edge_traffic_changes_path"), "km")
        detour = frozenset({"X_D"})
        isolated = detour | {"X_C"}
        self.assertEqual(router.path("A", "D"), ["A_X", "X_D"])
        self.assertEqual(router.path("A", "D", detour), ["A_X", "X_C", "C_D"])
        with self.assertRaisesRegex(ValueError, "No open path"):
            router.path("X", "D", isolated)
        # Revisit a cached source tree, then request a new tree on reopened roads.
        self.assertEqual(router.path("A", "D", detour), ["A_X", "X_C", "C_D"])
        self.assertEqual(router.path("X", "D"), ["X_D"])

    def test_multiple_closures_at_same_minute(self):
        city = case("edge_closure_detour")
        city["events"].append({"at_minute": 1, "edge_ids": ["X_C"]})
        with self.assertRaisesRegex(ValueError, "No open path"):
            simulate(Router(city), city, greedy_plan(city))

    def test_interactive_message_can_change_result(self):
        city = case("edge_closure_detour")
        with patch("builtins.input", side_effect=["unknown", "A_X X_A"]), redirect_stdout(io.StringIO()):
            replay = demo(city, True, None)
        self.assertEqual(replay["makespan_minutes"], 4)
        self.assertEqual(replay["distance_km"], 3.5)


class PlannerTests(unittest.TestCase):
    def test_all_reference_cases_and_all_levels(self):
        names = [path.stem for path in (ROOT / "reference").glob("*.json")]
        names += [f"{level}_daytime_s11" for level in ("easy", "medium", "hard")]
        for name in names:
            with self.subTest(name=name):
                city = case(name)
                greedy = baseline(city)
                solution, replay = solve(city, greedy)
                sheet = route_sheet((solution, replay))
                self.assertLessEqual(replay["distance_km"], greedy[1]["distance_km"] + 1e-9)
                self.assertEqual(sheet["final_stock"], {s["id"]: s["target"] for s in city["stations"]})
                for route, timed in zip(solution["routes"], sheet["routes"]):
                    self.assertAlmostEqual(sum(s["travel_minutes"] for s in timed["stops"]), timed["minutes"])
                    self.assertEqual(timed["final_load"], 0)
                    self.assertTrue(all(isinstance(s["edge_ids"], list) for s in route["stops"]))
                self.assertTrue(evaluate(city, solution)["complete"])

    def test_strict_improvement_and_zero_length_pickups(self):
        city = case("easy_daytime_s11")
        self.assertLess(solve(city)[1]["distance_km"], baseline(city)[1]["distance_km"])
        solution, _ = solve(case("edge_single_transfer"))
        self.assertEqual(solution["routes"][0]["stops"][0]["edge_ids"], [])

    def test_deadline_selects_faster_candidate(self):
        city = case("edge_traffic_changes_path")
        city["deadline_minutes"] = 9
        _, replay = solve(city)
        self.assertEqual(replay["makespan_minutes"], 8)
        self.assertAlmostEqual(replay["distance_km"], 3.4)

    def test_optimized_can_finish_when_baseline_is_late(self):
        city = case("medium_daytime_s11")
        city["deadline_minutes"] = 40
        with self.assertRaisesRegex(ValueError, "deadline"):
            baseline(city)
        _, replay = solve(city)
        self.assertTrue(replay["complete"])
        self.assertLessEqual(replay["makespan_minutes"], 40)

    def test_all_candidates_infeasible(self):
        city = case("edge_single_transfer")
        city["deadline_minutes"] = 1
        with self.assertRaisesRegex(ValueError, "No complete on-time candidate"):
            solve(city)

    def test_explicit_mode_rejects_missing_paths_and_vans(self):
        city = case("edge_single_transfer")
        solution, _ = solve(city)
        solution["routes"].pop()
        with self.assertRaisesRegex(ValueError, "Missing van"):
            verify(city, solution)
        solution, _ = solve(city)
        del solution["routes"][0]["stops"][0]["edge_ids"]
        with self.assertRaisesRegex(ValueError, "declare"):
            verify(city, solution)


if __name__ == "__main__":
    unittest.main()
