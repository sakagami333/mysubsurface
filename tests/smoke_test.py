import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src"))

import generate
from parse import Dive, Sample, _calc_sac, _parse_dir_datetime, parse_dir


class ParseTests(unittest.TestCase):
    def test_parse_dir_datetime_handles_month_rollover(self) -> None:
        date, time = _parse_dir_datetime("10-01-Thu-06=56=00", "2026", "09")

        self.assertEqual((date, time), ("2026-10-01", "06:56:00"))

    def test_parse_dir_reads_trip_and_dive_data(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_dir = Path(temp_dir)
            trip_dir = cache_dir / "2026" / "09" / "09-Trip"
            dive_dir = trip_dir / "10-01-Thu-06=56=00"
            dive_dir.mkdir(parents=True)
            (trip_dir / "00-Trip").write_text('location "Test Bay"\n', encoding="utf-8")
            (dive_dir / "Dive-1000").write_text(
                'duration 20:00 min\ncylinder "vol=12l o2=32% start=200bar end=50bar"\n',
                encoding="utf-8",
            )
            (dive_dir / "Divecomputer").write_text(
                "maxdepth 18.4m\n"
                "meandepth 10.0m\n"
                "  0:00 0.0m 25.0°C 200bar:\n"
                "  0:10 10.0m 23.0°C 100bar:\n",
                encoding="utf-8",
            )

            dives = parse_dir(cache_dir)

        self.assertEqual(len(dives), 1)
        dive = dives[0]
        self.assertEqual((dive.date, dive.time), ("2026-10-01", "06:56:00"))
        self.assertEqual(dive.dive_number, 1000)
        self.assertEqual(dive.location, "Test Bay")
        self.assertEqual(dive.max_depth_m, 18.4)
        self.assertEqual([sample.depth_m for sample in dive.samples], [0.0, 10.0])
        self.assertEqual(dive.mean_temp_c, 24.0)
        self.assertIsNotNone(dive.sac_l_min)
        self.assertEqual(dive.sac_detail, "200→50 bar")

    def test_calc_sac_uses_sample_pressures_when_cylinder_bounds_missing(self) -> None:
        samples = [
            Sample(time_sec=0, depth_m=0, pressure_bar=200),
            Sample(time_sec=600, depth_m=10, pressure_bar=100),
        ]

        sac, detail = _calc_sac(samples, 12, "20:00 min", 10)

        self.assertIsNotNone(sac)
        self.assertGreater(sac, 0)
        self.assertEqual(detail, "200→100 bar")

    def test_calc_sac_returns_no_value_for_invalid_inputs(self) -> None:
        sac, detail = _calc_sac([], None, "20:00 min", 10)

        self.assertIsNone(sac)
        self.assertEqual(detail, "")


class GenerateTests(unittest.TestCase):
    def test_generate_writes_index_and_dive_pages(self) -> None:
        dive = Dive(
            date="2026-10-01",
            time="06:56:00",
            duration="52:20 min",
            location="Test Bay",
            max_depth_m=18.4,
            samples=[Sample(time_sec=0, depth_m=0.0, temp_c=25.0)],
            dive_number=42,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "public"
            with patch.object(generate, "PUBLIC_DIR", output_dir):
                generate.generate([dive])

            index_html = (output_dir / "index.html").read_text(encoding="utf-8")
            detail_html = (output_dir / "dive-42.html").read_text(encoding="utf-8")

        self.assertIn('href="dive-42.html"', index_html)
        self.assertIn("Test Bay", index_html)
        self.assertIn("<title>No.42 Test Bay</title>", detail_html)


if __name__ == "__main__":
    unittest.main()
