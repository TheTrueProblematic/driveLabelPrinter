"""Tests for label rendering. Produces a PDF in a temp dir; never prints."""

from __future__ import annotations

import logging
import tempfile
import unittest
from pathlib import Path

from config import Config, LabelFields
from render import render_label


def _config() -> Config:
    return Config(
        printer_name="Brother QL-810W",
        cage_code="5ET05",
        qr_url="churchillnavigation.com/specifications",
        label=LabelFields(
            customer="Australia",
            purpose="Master",
            hardware="Other",
            prepared_by="Max",
            box_serial="000000",
        ),
        master_records_path="Z:\\SerialNumbers\\SERIAL_NUMBERS.txt",
        copies=1,
    )


class RenderTests(unittest.TestCase):
    def setUp(self) -> None:
        logging.disable(logging.CRITICAL)
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "label.pdf"

    def tearDown(self) -> None:
        logging.disable(logging.NOTSET)
        self.tmp.cleanup()

    def test_renders_pdf(self) -> None:
        result = render_label(_config(), self.out)
        self.assertEqual(result, self.out)
        self.assertTrue(self.out.is_file())
        self.assertGreater(self.out.stat().st_size, 0)

    def test_pdf_magic_bytes(self) -> None:
        render_label(_config(), self.out)
        with open(self.out, "rb") as handle:
            self.assertEqual(handle.read(4), b"%PDF")

    def test_renders_without_box_serial(self) -> None:
        cfg = _config()
        cfg.label.box_serial = ""
        out = Path(self.tmp.name) / "nobox.pdf"
        render_label(cfg, out)
        self.assertTrue(out.is_file())


if __name__ == "__main__":
    unittest.main()
