"""Send a PDF to a USB-connected printer using bundled SumatraPDF.

SumatraPDF replaces the proprietary ``printto.exe``/Adobe path from the
original project. It is a small open-source viewer that can print silently to a
named printer from the command line.
"""

from __future__ import annotations

import logging
import subprocess

from paths import SUMATRA_PATH
from pathlib import Path

log = logging.getLogger(__name__)


class PrinterError(Exception):
    """Raised when printing cannot proceed (missing Sumatra, etc.)."""


def list_printers() -> list[str]:
    """Return installed printer names. Uses pywin32 if available, else empty."""

    try:
        import win32print  # type: ignore
    except ImportError:
        log.debug("pywin32 not available; skipping printer enumeration")
        return []

    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    names = [info[2] for info in win32print.EnumPrinters(flags)]
    log.debug("Installed printers: %s", names)
    return names


def resolve_printer(printer_name: str) -> str | None:
    """Find the installed printer whose name contains ``printer_name``.

    Mirrors the original substring match. Returns the full installed name, or
    ``None`` if no printer matched (or enumeration is unavailable).
    """

    printers = list_printers()
    if not printers:
        # Enumeration unavailable: trust the configured name and let Sumatra try.
        log.warning("Could not enumerate printers; will pass %r to SumatraPDF as-is", printer_name)
        return printer_name

    for name in printers:
        if printer_name in name:
            log.info("Resolved printer %r -> %r", printer_name, name)
            return name

    log.error("Printer %r not found. Installed printers: %s", printer_name, printers)
    return None


def print_pdf(pdf_path: Path, printer_name: str, copies: int = 1) -> None:
    """Print ``pdf_path`` to ``printer_name`` via SumatraPDF (silent)."""

    if not SUMATRA_PATH.is_file():
        raise PrinterError(
            f"SumatraPDF not found at {SUMATRA_PATH}. Run setup.bat to download it "
            f"(or place SumatraPDF.exe there manually)."
        )

    resolved = resolve_printer(printer_name)
    if resolved is None:
        raise PrinterError(
            f"Printer {printer_name!r} is not installed. Connect it via USB and run "
            f"setup.bat to install the Brother driver."
        )

    for copy_index in range(max(1, copies)):
        cmd = [
            str(SUMATRA_PATH),
            "-print-to",
            resolved,
            "-silent",
            "-exit-when-done",
            str(pdf_path),
        ]
        log.info("Printing (copy %d/%d): %s", copy_index + 1, copies, " ".join(f'"{c}"' for c in cmd))
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.stdout.strip():
            log.debug("SumatraPDF stdout: %s", result.stdout.strip())
        if result.stderr.strip():
            log.debug("SumatraPDF stderr: %s", result.stderr.strip())
        if result.returncode != 0:
            raise PrinterError(
                f"SumatraPDF exited with code {result.returncode} while printing {pdf_path}"
            )

    log.info("Printed %d cop%s to %r", copies, "y" if copies == 1 else "ies", resolved)
