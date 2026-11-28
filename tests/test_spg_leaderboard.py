import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

import reportspg


class SpgLeaderboardTests(unittest.TestCase):
    def test_scheduled_spg_renders_with_no_sales(self):
        week_end = date(2026, 1, 9)
        workday = date(2026, 1, 3)
        sales = pd.DataFrame(
            columns=[
                "Minggu_Akhir",
                "Tanggal",
                "SPG_Key",
                "Jumlah_Bungkus",
                "Omset_Rp",
                "Nama_Konsumen",
            ]
        )
        shifts = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Jumlah_Shift": 1,
                }
            ]
        )
        scheduled_days = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": workday,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Target_SPG": 50,
                }
            ]
        )

        ranking, _ = reportspg._build_spg_weekly_leaderboard(
            sales, shifts, scheduled_days, [week_end]
        )

        self.assertEqual(ranking["Nama_SPG"].tolist(), ["Ayu"])
        self.assertEqual(ranking.iloc[0]["Pencapaian_Target_Persen"], 0)
        self.assertEqual(ranking.iloc[0]["Rata2_Bungkus_Per_Hari"], 0)
        self.assertEqual(ranking.iloc[0]["Rata2_Pencapaian_Harian"], 0)

    def test_rank_priority_is_target_then_daily_bundles_then_consumers(self):
        first_week = date(2026, 1, 9)
        second_week = date(2026, 1, 16)
        first_day = date(2026, 1, 3)
        second_day = date(2026, 1, 10)
        profiles = [
            ("ayu", "Ayu", first_week, first_day, 50, 90, 10, 100_000_000),
            ("bela", "Bela", first_week, first_day, 30, 30, 3, 1),
            ("citra", "Citra", first_week, first_day, 40, 40, 5, 1),
            ("dara", "Dara", first_week, first_day, 40, 40, 8, 1),
        ]
        sales_rows = []
        for spg_key, name, week, workday, _, bundles, buyers, revenue in profiles:
            for index in range(buyers):
                sales_rows.append(
                    {
                        "Minggu_Akhir": week,
                        "Tanggal": workday,
                        "SPG_Key": spg_key,
                        "Nama_SPG": name,
                        "Jumlah_Bungkus": bundles / buyers,
                        "Omset_Rp": revenue / buyers,
                        "Nama_Konsumen": f"{name} {index}",
                    }
                )
        scheduled_days = [
            {
                "SPG_Key": spg_key,
                "Nama_SPG": name,
                "Minggu_Akhir": week,
                "Tanggal": workday,
                "Target_SPG": target,
            }
            for spg_key, name, week, workday, target, _, _, _ in profiles
        ]
        scheduled_days.append(
            {
                "SPG_Key": "ayu",
                "Nama_SPG": "Ayu",
                "Minggu_Akhir": first_week,
                "Tanggal": date(2026, 1, 4),
                "Target_SPG": 25,
            }
        )
        scheduled_days.append(
            {
                "SPG_Key": "ayu",
                "Nama_SPG": "Ayu",
                "Minggu_Akhir": second_week,
                "Tanggal": second_day,
                "Target_SPG": 50,
            }
        )
        shifts = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": first_week,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Jumlah_Shift": 1,
                },
                {
                    "Minggu_Akhir": second_week,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Jumlah_Shift": 1,
                },
                {
                    "Minggu_Akhir": first_week,
                    "SPG_Key": "bela",
                    "Nama_SPG": "Bela",
                    "Jumlah_Shift": 1,
                },
                {
                    "Minggu_Akhir": first_week,
                    "SPG_Key": "citra",
                    "Nama_SPG": "Citra",
                    "Jumlah_Shift": 1,
                },
                {
                    "Minggu_Akhir": first_week,
                    "SPG_Key": "dara",
                    "Nama_SPG": "Dara",
                    "Jumlah_Shift": 1,
                },
            ]
        )

        ranking, _ = reportspg._build_spg_weekly_leaderboard(
            pd.DataFrame(sales_rows),
            shifts,
            pd.DataFrame(scheduled_days),
            [first_week, second_week],
        )

        self.assertEqual(
            ranking["Nama_SPG"].tolist(), ["Dara", "Citra", "Bela", "Ayu"]
        )
        ayu = ranking.set_index("Nama_SPG").loc["Ayu"]
        self.assertEqual(ayu["Pencapaian_Target_Persen"], 72)
        self.assertEqual(ayu["Minggu_Berjadwal"], 2)
        self.assertEqual(ayu["Hari_Berjadwal"], 3)
        self.assertEqual(ayu["Rata2_Bungkus_Per_Hari"], 30)
        self.assertAlmostEqual(ayu["Rata2_Konsumen_Per_Hari"], 10 / 3)
        self.assertEqual(ayu["Rata2_Pencapaian_Harian"], 60)
        self.assertAlmostEqual(ayu["Rata2_Omset_Rp_Per_Hari"], 100_000_000 / 3)

    def test_shift_count_deduplicates_same_spg_and_date_across_sectors(self):
        details = {
            "2026-01-03 00:00:00|surabaya|a": {
                "tanggal": "2026-01-03",
                "spg_1": "Ayu",
                "brands": ["Brand A"],
            },
            "2026-01-03 00:00:00|surabaya|b": {
                "tanggal": "2026-01-03",
                "spg_1": "Ayu",
                "brands": ["Brand B"],
            },
            "2026-01-06 00:00:00|surabaya|c": {
                "tanggal": "2026-01-06",
                "spg_1": "Ayu",
                "brands": ["Brand C"],
            },
        }

        with (
            patch.object(reportspg, "load_details", return_value=details),
            patch.object(reportspg, "get_target_for_brand", return_value=25),
        ):
            scheduled_days, shifts = reportspg._get_spg_schedule_data()

        self.assertEqual(len(shifts), 1)
        self.assertEqual(shifts.iloc[0]["Jumlah_Shift"], 2)
        first_day_target = scheduled_days.loc[
            scheduled_days["Tanggal"] == date(2026, 1, 3), "Target_SPG"
        ].iloc[0]
        self.assertEqual(first_day_target, 50)


if __name__ == "__main__":
    unittest.main()
