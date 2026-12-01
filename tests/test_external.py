"""Small source-format fixtures to catch mistakes that still produce feasible routes."""

from io import BytesIO
from unittest import TestCase
from zipfile import ZipFile

from experiments.instances import citibike, matrix_case


class ExternalInputTests(TestCase):
    def test_depot_balances_supply_and_preserves_every_station_delta(self):
        matrix = [[0, 1, 2], [1, 0, 3], [2, 3, 0]]
        case = matrix_case("depot", [8, 0], [0, 14], matrix, 2, 180)
        stations = case["stations"]
        self.assertEqual([(s["available"], s["target"]) for s in stations],
                         [(142, 136), (8, 0), (0, 14)])
        self.assertEqual(sum(s["available"] for s in stations), 150)

    def test_bbss_depot_last_both_directions_and_fleet_cutoff(self):
        # The third station would bring stock above 200. Its removal must not
        # shift the original depot row/column onto that omitted station.
        contents = ("3 1\n100 90 75 0\n100 98 99 0\n100 45 45 0\n1\n"
                    "0 1 2 3\n4 0 5 6\n7 8 0 9\n10 11 12 0\n")
        with ZipFile(BytesIO(), "w") as archive:
            for day in ("20130901", "20130902"):
                archive.writestr(f"CityBike_NYC_{day}_0600_294_40.bbs", contents)
            cases = list(citibike(archive))
        self.assertEqual(len(cases), 1)
        _, case = cases[0]
        self.assertEqual(case["id"], "citibike-20130902")
        self.assertEqual(len(case["nodes"]), 3)
        times = {e["id"]: e["travel_minutes"]["night"] for e in case["edges"]}
        self.assertAlmostEqual(times["0-1"], 10)
        self.assertAlmostEqual(times["1-0"], 3)
        self.assertAlmostEqual(times["0-2"], 11)
        self.assertAlmostEqual(times["2-0"], 6)
