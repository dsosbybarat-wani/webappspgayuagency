import unittest

import pandas as pd

from reportspg import _filter_warkop_map_points


class AdminMapPointsTests(unittest.TestCase):
    def setUp(self):
        self.locations = pd.DataFrame(
            [
                {"Nama": "Warung Tegalsari", "Sektor": "Tegalsari"},
                {"Nama": "Warung Sawahan", "Sektor": "Sawahan"},
            ]
        )

    def test_only_points_from_selected_sectors_are_shown(self):
        results = _filter_warkop_map_points(
            self.locations,
            ["Tegalsari"],
        )

        self.assertEqual(results["Nama"].tolist(), ["Warung Tegalsari"])

    def test_case_and_extra_spaces_do_not_break_sector_matching(self):
        locations = self.locations.copy()
        locations.loc[0, "Sektor"] = "  TEGALSARI  "

        results = _filter_warkop_map_points(
            locations,
            ["tegalsari"],
        )

        self.assertEqual(results["Nama"].tolist(), ["Warung Tegalsari"])

    def test_no_selected_sectors_returns_no_warkop_points(self):
        results = _filter_warkop_map_points(self.locations, [])

        self.assertTrue(results.empty)


if __name__ == "__main__":
    unittest.main()
