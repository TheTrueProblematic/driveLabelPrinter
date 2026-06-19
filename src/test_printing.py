"""Tests for the pure parts of the printing layer (no printer required)."""

from __future__ import annotations

import logging
import unittest

import printing


class BuildPrintSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        logging.disable(logging.CRITICAL)

    def tearDown(self) -> None:
        logging.disable(logging.NOTSET)

    def test_scale_and_paperkind(self) -> None:
        self.assertEqual(printing.build_print_settings("noscale", 363), "noscale,paperkind=363")

    def test_scale_only(self) -> None:
        self.assertEqual(printing.build_print_settings("fit", None), "fit")

    def test_paperkind_only(self) -> None:
        self.assertEqual(printing.build_print_settings(None, 363), "paperkind=363")

    def test_empty(self) -> None:
        self.assertEqual(printing.build_print_settings(None, None), "")

    def test_unknown_scale_falls_back(self) -> None:
        self.assertEqual(printing.build_print_settings("bogus", 5), "noscale,paperkind=5")


class ResolvePaperkindTests(unittest.TestCase):
    def setUp(self) -> None:
        logging.disable(logging.CRITICAL)

    def tearDown(self) -> None:
        logging.disable(logging.NOTSET)

    def test_numeric_media_passthrough(self) -> None:
        # A numeric id needs no printer lookup.
        self.assertEqual(printing.resolve_paperkind("AnyPrinter", "363"), 363)

    def test_blank_media_is_none(self) -> None:
        self.assertIsNone(printing.resolve_paperkind("AnyPrinter", ""))
        self.assertIsNone(printing.resolve_paperkind("AnyPrinter", None))


if __name__ == "__main__":
    unittest.main()
