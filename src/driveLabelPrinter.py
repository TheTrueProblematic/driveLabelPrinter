"""driveLabelPrinter - unattended SHOTOVER drive-label printer.

The modern replacement for the original ``labels.py``. Instead of popping up a
Tkinter prompt, it reads every field from ``label.json``, allocates the next
serial number, renders the 24 mm round label to a PDF and prints it on the
USB-connected Brother label printer via SumatraPDF. The serial record is
appended to the shared master list and to a local CSV mirror.

Run modes
---------
(no args)        Real run: allocate a serial, print, and record it.
--test-print     Print a label for testing. Does NOT record or consume a serial.
--no-print       Render the PDF only (for inspecting layout). No print, no record.
--self-test      Run the unit-test suite (never prints, never records).

See manualRun.bat for the everyday wrapper.
"""

from __future__ import annotations

import argparse
import datetime
import logging
import sys

import records
from config import ConfigError, load_config
from logsetup import log_uncaught, setup_logging
from paths import LAST_LABEL_PDF, TEST_LABEL_PDF, CONFIG_PATH, SRC_DIR
from printing import PrinterError, print_pdf
from records import Record
from render import render_label

log = logging.getLogger("driveLabelPrinter")


def _build_record(config, serial: int) -> Record:
    return Record(
        serial=serial,
        hardware=config.label.hardware,
        customer=config.label.customer,
        description=config.label.purpose,
        date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        prepared_by=config.label.prepared_by,
        box_serial=config.label.box_serial,
    )


def run_normal(config) -> int:
    """Allocate a serial, render, record, and print one (or more) labels."""

    records.reconcile(config.master_path)

    serial = records.next_serial(config.master_path)
    record = _build_record(config, serial)
    log.info("Preparing label for serial %d", serial)

    render_label(config, LAST_LABEL_PDF)

    # Record first (matches the original ordering: the serial is consumed even
    # if printing later needs to be retried manually from local/last_label.pdf).
    synced = records.record_label(config.master_path, record)
    log.info("Recorded serial %d (synced to master=%s)", serial, synced)

    try:
        print_pdf(
            LAST_LABEL_PDF,
            config.printer_name,
            media=config.label_media,
            scale=config.print_scale,
            copies=config.copies,
        )
    except PrinterError as exc:
        log.error("Printing failed: %s", exc)
        log.error("The label PDF is at %s - print it manually if needed.", LAST_LABEL_PDF)
        return 2

    log.info("Done. Serial %d printed and recorded.", serial)
    return 0


def run_test_print(config) -> int:
    """Print a label for testing WITHOUT recording or consuming a serial."""

    log.info("TEST PRINT mode: nothing will be recorded and no serial is consumed")
    render_label(config, TEST_LABEL_PDF)
    try:
        print_pdf(
            TEST_LABEL_PDF,
            config.printer_name,
            media=config.label_media,
            scale=config.print_scale,
            copies=1,
        )
    except PrinterError as exc:
        log.error("Test print failed: %s", exc)
        return 2
    log.info("Test print complete. No records were written.")
    return 0


def run_no_print(config) -> int:
    """Render the label PDF only - no printing, no recording."""

    log.info("NO-PRINT mode: rendering PDF only, nothing recorded or printed")
    out = render_label(config, TEST_LABEL_PDF)
    log.info("Label rendered to %s", out)
    return 0


def run_self_test() -> int:
    """Run the bundled unit tests."""

    import unittest

    log.info("Running self-test suite")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(SRC_DIR), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="driveLabelPrinter",
        description="Print a SHOTOVER drive label from label.json.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test-print", action="store_true", help="Print a test label without recording it.")
    mode.add_argument("--no-print", action="store_true", help="Render the PDF only; do not print or record.")
    mode.add_argument("--self-test", action="store_true", help="Run the unit-test suite and exit.")
    parser.add_argument("--config", default=None, help=f"Path to config (default: {CONFIG_PATH}).")
    parser.add_argument("--verbose", action="store_true", help="Verbose (DEBUG) console output.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(verbose_console=args.verbose)
    log_uncaught(log)

    if args.self_test:
        return run_self_test()

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        log.error("Configuration error: %s", exc)
        return 1

    try:
        if args.test_print:
            return run_test_print(config)
        if args.no_print:
            return run_no_print(config)
        return run_normal(config)
    except records.RecordsError as exc:
        log.error("%s", exc)
        return 1
    except FileNotFoundError as exc:
        log.error("Required file missing: %s", exc)
        return 1
    except Exception:  # noqa: BLE001 - top-level guard, full traceback logged
        log.exception("Unexpected failure")
        return 1


if __name__ == "__main__":
    sys.exit(main())
