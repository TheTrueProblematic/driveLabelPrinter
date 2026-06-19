"""Post-install setup, run by setup.bat inside the virtual environment.

Does everything that is easier (and safer) to express in Python than in a .bat
file:

* download SumatraPDF into ``src/bin`` if it is not already there;
* seed the local CSV mirror from the master records (if the Z drive is online);
* verify that the Python dependencies and bundled assets are present; and
* print a clear status report so the operator knows what, if anything, still
  needs attention.

It is safe to re-run at any time (idempotent) - which is exactly how setup.bat
is meant to be used after pulling changes.
"""

from __future__ import annotations

import io
import sys
import urllib.request
import zipfile

from paths import (
    BIN_DIR,
    BROTHER_DRIVER_PATH,
    FONT_PATH,
    LOGO_PATH,
    SUMATRA_PATH,
    ensure_runtime_dirs,
)

SUMATRA_VERSION = "3.6.1"
SUMATRA_URL = f"https://www.sumatrapdfreader.org/dl/rel/{SUMATRA_VERSION}/SumatraPDF-{SUMATRA_VERSION}-64.zip"

_OK = "[ OK ]"
_WARN = "[WARN]"
_FAIL = "[FAIL]"


def _print(status: str, message: str) -> None:
    print(f"{status} {message}")


def download_sumatra(force: bool = False) -> bool:
    """Download SumatraPDF into src/bin. Returns True on success/already-present."""

    if SUMATRA_PATH.is_file() and not force:
        _print(_OK, f"SumatraPDF already present at {SUMATRA_PATH}")
        return True

    BIN_DIR.mkdir(parents=True, exist_ok=True)
    _print("[....]", f"Downloading SumatraPDF {SUMATRA_VERSION} from {SUMATRA_URL}")
    try:
        request = urllib.request.Request(SUMATRA_URL, headers={"User-Agent": "driveLabelPrinter-setup"})
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = response.read()
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            exe_names = [n for n in archive.namelist() if n.lower().endswith(".exe")]
            if not exe_names:
                raise RuntimeError("no .exe found inside the SumatraPDF archive")
            SUMATRA_PATH.write_bytes(archive.read(exe_names[0]))
    except Exception as exc:  # noqa: BLE001 - report any failure clearly
        _print(_FAIL, f"Could not download SumatraPDF: {exc}")
        _print(
            _WARN,
            "Download the 64-bit portable build from "
            "https://www.sumatrapdfreader.org/download-free-pdf-viewer , "
            f"rename the .exe to SumatraPDF.exe and place it at {SUMATRA_PATH}",
        )
        return False

    _print(_OK, f"SumatraPDF installed at {SUMATRA_PATH}")
    return True


def seed_records() -> bool:
    """Seed the local CSV mirror from the master file (best effort)."""

    import records  # imported here so a missing dependency does not break setup

    from config import DEFAULT_MASTER_PATH, load_config
    from paths import CONFIG_PATH

    master_path = None
    if CONFIG_PATH.is_file():
        try:
            master_path = load_config().master_path
        except Exception:  # noqa: BLE001 - fall back to the default below
            master_path = None
    if master_path is None:
        from pathlib import Path

        master_path = Path(DEFAULT_MASTER_PATH)

    if not records.master_accessible(master_path):
        _print(_WARN, f"Master records not reachable at {master_path}; will seed local mirror on a later run")
        return False

    imported = records.seed_local_from_master(master_path)
    records.push_unsynced_to_master(master_path)
    if imported:
        _print(_OK, f"Seeded local mirror with {imported} existing records from {master_path}")
    else:
        _print(_OK, f"Local mirror already seeded (master at {master_path})")
    return True


def verify_dependencies() -> bool:
    ok = True
    for module, label in (("reportlab", "reportlab"), ("PIL", "Pillow"), ("win32print", "pywin32")):
        try:
            __import__(module)
            _print(_OK, f"Python dependency present: {label}")
        except ImportError:
            _print(_FAIL, f"Python dependency MISSING: {label} (re-run setup.bat)")
            ok = False
    return ok


def verify_assets() -> bool:
    ok = True
    for path, label in ((FONT_PATH, "font"), (LOGO_PATH, "logo"), (BROTHER_DRIVER_PATH, "Brother driver")):
        if path.is_file():
            _print(_OK, f"Bundled {label} present: {path.name}")
        else:
            _print(_WARN, f"Bundled {label} missing: {path}")
            ok = False
    return ok


def verify_printer() -> None:
    try:
        from printing import list_printers
    except ImportError:
        return
    printers = list_printers()
    if printers:
        _print(_OK, f"Installed printers: {', '.join(printers)}")
    else:
        _print(_WARN, "No printers enumerated yet (install the Brother driver when prompted)")


def main() -> int:
    ensure_runtime_dirs()
    print("=" * 70)
    print("driveLabelPrinter setup")
    print("=" * 70)

    deps_ok = verify_dependencies()
    verify_assets()
    sumatra_ok = download_sumatra()
    seed_records()
    verify_printer()

    print("-" * 70)
    if deps_ok and sumatra_ok:
        print("Setup checks complete. You can now run manualRun.bat to print a label.")
        return 0
    print("Setup finished with warnings (see above). Re-run setup.bat after resolving them.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
