"""Automated tests for config, data_loader, image_processor, history_store, and browser_engine helpers."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from app.browser_engine import _is_truthy, _normalize_date
from app.config import FieldMapping, PhotoConfig, Profile, create_default_sample_profile, load_profile, save_profile
from app.data_loader import DataLoadError, build_google_sheet_csv_url, get_row_identifier, load_local_file, slice_rows
from app.history_store import HistoryStore, RunRecord, export_run_report
from app.image_processor import (
    extract_google_drive_file_id,
    normalize_image_url,
    process_photo_bytes,
    render_filename,
)


def _make_sample_portrait_bytes(bg=(100, 160, 220)) -> bytes:
    """Create a simple synthetic portrait PNG with a colored background and dark person silhouette."""
    img = Image.new("RGB", (240, 320), bg)
    draw = ImageDraw.Draw(img)
    # Head
    draw.ellipse((85, 50, 155, 130), fill=(210, 165, 130))
    # Shoulders / shirt
    draw.rectangle((45, 150, 195, 320), fill=(35, 45, 70))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class TestConfig(unittest.TestCase):
    def test_profile_roundtrip(self) -> None:
        p = create_default_sample_profile()
        p.name = "Test Campus Profile"
        with tempfile.TemporaryDirectory() as tmp:
            out = save_profile(p, Path(tmp) / "test.json")
            loaded = load_profile(out)
        self.assertEqual(loaded.name, "Test Campus Profile")
        self.assertEqual(len(loaded.mappings), len(p.mappings))
        self.assertEqual(loaded.photo.background_color, "#FFFFFF")


class TestDataLoader(unittest.TestCase):
    def test_google_sheet_url_conversion(self) -> None:
        url = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/edit#gid=123456"
        expected = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz/export?format=csv&gid=123456"
        self.assertEqual(build_google_sheet_csv_url(url), expected)

        already_csv = "https://docs.google.com/spreadsheets/d/abc/pub?output=csv"
        self.assertEqual(build_google_sheet_csv_url(already_csv), already_csv)

        with self.assertRaises(DataLoadError):
            build_google_sheet_csv_url("https://example.com/not-a-sheet")

    def test_load_sample_csv_and_slice(self) -> None:
        sample = Path(__file__).resolve().parent.parent / "samples" / "sample_students.csv"
        sheet = load_local_file(sample)
        self.assertIn("Full Name", sheet.columns)
        self.assertEqual(len(sheet.rows), 3)
        subset = slice_rows(sheet.rows, start_row=2, end_row=3)
        self.assertEqual([r[0] for r in subset], [2, 3])
        self.assertEqual(get_row_identifier(2, subset[0][1], "Roll Number"), "STD-102")


class TestImageProcessor(unittest.TestCase):
    def test_drive_link_normalization(self) -> None:
        share = "https://drive.google.com/file/d/1XyZ9876543210AbCdEf/view?usp=sharing"
        self.assertEqual(extract_google_drive_file_id(share), "1XyZ9876543210AbCdEf")
        norm, did = normalize_image_url(share)
        self.assertEqual(did, "1XyZ9876543210AbCdEf")
        self.assertIn("export=download&id=1XyZ9876543210AbCdEf", norm)

    def test_dropbox_link_normalization(self) -> None:
        db = "https://www.dropbox.com/s/abc/photo.jpg?dl=0"
        norm, did = normalize_image_url(db)
        self.assertIsNone(did)
        self.assertTrue(norm.endswith("dl=1"))

    def test_threshold_white_background_and_resize(self) -> None:
        src_bytes = _make_sample_portrait_bytes(bg=(242, 245, 250))
        cfg = PhotoConfig(
            engine="threshold",
            white_threshold=230,
            background_color="#FFFFFF",
            resize_enabled=True,
            output_width=413,
            output_height=531,
            output_format="JPEG",
            max_file_size_kb=300,
        )
        out_bytes, ext, w, h, engine = process_photo_bytes(src_bytes, cfg)
        self.assertEqual(ext, ".jpg")
        self.assertEqual((w, h), (413, 531))
        self.assertEqual(engine, "threshold")
        self.assertLessEqual(len(out_bytes), 300 * 1024)
        with Image.open(io.BytesIO(out_bytes)) as out_img:
            top_left = out_img.getpixel((5, 5))
            # Corner should now be pure white (within JPEG tolerance)
            self.assertTrue(all(c >= 250 for c in top_left), f"Expected white corner, got {top_left}")

    def test_render_filename(self) -> None:
        name = render_filename("{id}_{name}", 1, "STD/101", {"Full Name": "Ali Hassan"})
        self.assertEqual(name, "STD_101_Ali_Hassan")


class TestHistoryAndHelpers(unittest.TestCase):
    def test_date_and_truthy_helpers(self) -> None:
        self.assertEqual(_normalize_date("14/05/2009"), "2009-05-14")
        self.assertEqual(_normalize_date("2009-05-14"), "2009-05-14")
        self.assertTrue(_is_truthy("Yes"))
        self.assertFalse(_is_truthy("no"))

    def test_history_and_report_export(self) -> None:
        hist = HistoryStore("_unit_test_profile")
        hist.clear()
        rec = RunRecord(1, "STD-101", "Ali Hassan", "success", "Saved")
        hist.mark(rec)
        self.assertTrue(hist.is_completed("STD-101"))
        hist.clear()
        with tempfile.TemporaryDirectory() as tmp:
            out_csv = export_run_report([rec], "Test", Path(tmp) / "r.csv")
            self.assertTrue(out_csv.exists())
            self.assertIn("STD-101", out_csv.read_text(encoding="utf-8-sig"))
            out_xlsx = export_run_report([rec], "Test", Path(tmp) / "r.xlsx")
            self.assertTrue(out_xlsx.exists())


if __name__ == "__main__":
    unittest.main()
