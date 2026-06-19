"""Tests for config.load_config. These never print and touch no shared state."""

from __future__ import annotations

import json
import logging
import tempfile
import unittest
from pathlib import Path

from config import ConfigError, load_config

VALID = {
    "printer_name": "Brother QL-810W",
    "cage_code": "5ET05",
    "qr_url": "churchillnavigation.com/specifications",
    "label": {
        "customer": "Australia",
        "purpose": "Master",
        "hardware": "Other",
        "prepared_by": "Max",
        "box_serial": "000000",
    },
    "copies": 1,
    "master_records_path": "Z:\\SerialNumbers\\SERIAL_NUMBERS.txt",
}


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        logging.disable(logging.CRITICAL)
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "label.json"

    def tearDown(self) -> None:
        logging.disable(logging.NOTSET)
        self.tmp.cleanup()

    def _write(self, data) -> Path:
        self.path.write_text(json.dumps(data), encoding="utf-8")
        return self.path

    def test_valid_config(self) -> None:
        cfg = load_config(self._write(VALID))
        self.assertEqual(cfg.printer_name, "Brother QL-810W")
        self.assertEqual(cfg.cage_code, "5ET05")
        self.assertEqual(cfg.label.customer, "Australia")
        self.assertEqual(cfg.label.box_serial, "000000")
        self.assertEqual(cfg.copies, 1)
        self.assertTrue(str(cfg.master_path).endswith("SERIAL_NUMBERS.txt"))

    def test_missing_file(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(Path(self.tmp.name) / "does_not_exist.json")

    def test_bad_json(self) -> None:
        self.path.write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load_config(self.path)

    def test_missing_required_key(self) -> None:
        data = dict(VALID)
        del data["printer_name"]
        with self.assertRaises(ConfigError):
            load_config(self._write(data))

    def test_empty_printer_name(self) -> None:
        data = dict(VALID)
        data["printer_name"] = "   "
        with self.assertRaises(ConfigError):
            load_config(self._write(data))

    def test_invalid_copies(self) -> None:
        data = dict(VALID)
        data["copies"] = 0
        with self.assertRaises(ConfigError):
            load_config(self._write(data))

    def test_default_master_path(self) -> None:
        data = dict(VALID)
        del data["master_records_path"]
        cfg = load_config(self._write(data))
        self.assertTrue(str(cfg.master_path).endswith("SERIAL_NUMBERS.txt"))

    def test_media_and_scale_defaults(self) -> None:
        data = dict(VALID)
        data.pop("label_media", None)
        data.pop("print_scale", None)
        cfg = load_config(self._write(data))
        self.assertEqual(cfg.label_media, '0.94" Dia')
        self.assertEqual(cfg.print_scale, "noscale")

    def test_media_and_scale_override(self) -> None:
        data = dict(VALID)
        data["label_media"] = "24mm Round Label"
        data["print_scale"] = "fit"
        cfg = load_config(self._write(data))
        self.assertEqual(cfg.label_media, "24mm Round Label")
        self.assertEqual(cfg.print_scale, "fit")


if __name__ == "__main__":
    unittest.main()
