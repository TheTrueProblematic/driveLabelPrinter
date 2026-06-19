"""Send a PDF to a USB-connected printer using bundled SumatraPDF.

SumatraPDF replaces the proprietary ``printto.exe``/Adobe path from the
original project. It is a small open-source viewer that can print silently to a
named printer from the command line.

Important: by default SumatraPDF prints using the printer's *default* paper
(DEVMODE) and ignores the PDF's page size. On the Brother QL-810W that default
may not be the loaded roll, which makes the driver pop a blocking "the roll of
labels or tape inside the machine does not match the one selected in the
application" dialog. To avoid that we look up the driver's numeric paper-kind
for the configured media (e.g. ``0.94" Dia``) and pass it via
``-print-settings "paperkind=<id>"`` so the printed page matches the roll.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from paths import SUMATRA_PATH

log = logging.getLogger(__name__)

# DeviceCapabilities indices (from wingdi.h, also win32con.DC_*).
_DC_PAPERS = 2
_DC_PAPERNAMES = 16

_VALID_SCALES = {"noscale", "shrink", "fit"}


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


def _printer_port(printer_name: str) -> str:
    """Return the port name for an installed printer ("" if unknown)."""

    try:
        import win32print  # type: ignore
    except ImportError:
        return ""
    try:
        handle = win32print.OpenPrinter(printer_name)
        try:
            return win32print.GetPrinter(handle, 2).get("pPortName", "") or ""
        finally:
            win32print.ClosePrinter(handle)
    except Exception as exc:  # noqa: BLE001 - any failure -> no port, caller copes
        log.debug("Could not get port for %r: %s", printer_name, exc)
        return ""


def paper_kinds(printer_name: str) -> dict[str, int]:
    """Map each supported paper/media name to its numeric driver id."""

    try:
        import win32print  # type: ignore
    except ImportError:
        return {}
    port = _printer_port(printer_name)
    try:
        names = win32print.DeviceCapabilities(printer_name, port, _DC_PAPERNAMES)
        ids = win32print.DeviceCapabilities(printer_name, port, _DC_PAPERS)
    except Exception as exc:  # noqa: BLE001 - driver may not support the query
        log.warning("Could not query paper kinds for %r: %s", printer_name, exc)
        return {}
    if not names or not ids:
        return {}
    return {str(name): int(pid) for name, pid in zip(names, ids)}


def resolve_paperkind(printer_name: str, media: str | None) -> int | None:
    """Resolve a media setting to a numeric paper-kind id.

    ``media`` may be a numeric id (as int or string) or a name substring such as
    ``0.94" Dia``. Returns ``None`` if it cannot be resolved (printing then
    falls back to the printer default).
    """

    if media is None:
        return None
    media = str(media).strip()
    if not media:
        return None
    if media.isdigit():
        return int(media)

    kinds = paper_kinds(printer_name)
    if not kinds:
        log.warning("No paper kinds available; cannot resolve media %r", media)
        return None

    wanted = media.lower()
    for name, pid in kinds.items():
        if wanted in name.lower():
            log.info("Resolved media %r -> paperkind %d (%r)", media, pid, name)
            return pid

    log.error("Media %r not found. Available: %s", media, sorted(kinds))
    return None


def build_print_settings(scale: str | None, paperkind: int | None) -> str:
    """Build the SumatraPDF ``-print-settings`` value (pure, testable)."""

    parts: list[str] = []
    if scale:
        scale = scale.lower()
        if scale not in _VALID_SCALES:
            log.warning("Unknown print scale %r; using 'noscale'", scale)
            scale = "noscale"
        parts.append(scale)
    if paperkind is not None:
        parts.append(f"paperkind={paperkind}")
    return ",".join(parts)


def print_pdf(
    pdf_path: Path,
    printer_name: str,
    media: str | None = None,
    scale: str = "noscale",
    copies: int = 1,
) -> None:
    """Print ``pdf_path`` to ``printer_name`` via SumatraPDF (silent).

    ``media`` selects the driver paper-kind (name substring or numeric id) so the
    printed page matches the loaded roll; ``scale`` is a SumatraPDF scaling mode.
    """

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

    paperkind = resolve_paperkind(resolved, media)
    if media and paperkind is None:
        log.warning(
            "Could not match media %r to a driver paper-kind; printing with the "
            "printer default, which may trigger a media-mismatch prompt.",
            media,
        )
    settings = build_print_settings(scale, paperkind)

    base_cmd = [str(SUMATRA_PATH), "-print-to", resolved]
    if settings:
        base_cmd += ["-print-settings", settings]
    base_cmd += ["-silent", "-exit-when-done", str(pdf_path)]

    for copy_index in range(max(1, copies)):
        log.info(
            "Printing (copy %d/%d): %s",
            copy_index + 1,
            copies,
            " ".join(f'"{c}"' for c in base_cmd),
        )
        result = subprocess.run(base_cmd, capture_output=True, text=True)
        if result.stdout.strip():
            log.debug("SumatraPDF stdout: %s", result.stdout.strip())
        if result.stderr.strip():
            log.debug("SumatraPDF stderr: %s", result.stderr.strip())
        if result.returncode != 0:
            raise PrinterError(
                f"SumatraPDF exited with code {result.returncode} while printing {pdf_path}"
            )

    log.info("Printed %d cop%s to %r", copies, "y" if copies == 1 else "ies", resolved)
