"""Check the CLI/viewer handoff, automatic launch and headless behavior."""

import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docs.benchmarks_v2.benchmark import ROOT
from rebalance.__main__ import main
from rebalance.visualization import DATA_SLOT


def run_cli(*args):
    with patch("sys.argv", ["rebalance", *map(str, args)]), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        main()


def embedded_run(path):
    return json.loads(path.read_text().split(DATA_SLOT, 1)[1].split("</script>", 1)[0])


class ViewerTests(unittest.TestCase):
    @patch("webbrowser.open_new_tab", return_value=True)
    def test_solve_opens_the_verified_plan(self, launch):
        with TemporaryDirectory() as folder:
            html = Path(folder) / "routes with spaces.html"
            plan = Path(folder) / "plan.json"
            run_cli("solve", ROOT / "cases/easy_daytime_s11.json", "--output", plan, "--html", html)
            launch.assert_called_once_with(html.resolve().as_uri())
            data = embedded_run(html)
            self.assertEqual(data["solution"], json.loads(plan.read_text()))
            self.assertAlmostEqual(data["metrics"]["distance_km"], 11.19)
            for route in data["solution"]["routes"]:
                traversals = data["states"][route["truck_id"]]["traversals"]
                self.assertEqual([tv["edge_id"] for tv in traversals],
                                 [e for stop in route["stops"] for e in stop["edge_ids"]])

    def test_missing_data_slot_preserves_existing_export(self):
        with TemporaryDirectory() as folder:
            template = Path(folder) / "template.html"
            template.write_text("<html></html>")
            html = Path(folder) / "saved.html"
            html.write_text("previous replay")
            with patch("rebalance.visualization.TEMPLATE", template), self.assertRaises(SystemExit):
                run_cli("demo", "--no-open", "--html", html)
            self.assertEqual(html.read_text(), "previous replay")

    @patch("webbrowser.open_new_tab")
    def test_headless_interactive_replay_uses_actual_closures(self, launch):
        with TemporaryDirectory() as folder:
            html = Path(folder) / "dispatch.html"
            with patch("builtins.input", return_value="-"):
                run_cli("demo", "--interactive", "--no-open", "--html", html)
            data = embedded_run(html)
            self.assertEqual(data["case"]["events"], [])
            self.assertEqual(data["metrics"]["reroute_count"], 0)
            self.assertAlmostEqual(data["metrics"]["distance_km"], 3.5)
            run_cli("demo", "--no-open", "--html", html)
            self.assertEqual(embedded_run(html)["states"]["v0"]["reroutes"],
                             [{"at_minute": 2, "node_id": "X"}])
            launch.assert_not_called()
