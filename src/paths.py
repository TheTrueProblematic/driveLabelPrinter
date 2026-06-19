"""Central definition of every path the project uses.

Everything is resolved relative to this file's location so the project can be
moved/cloned anywhere and still work.  ``src/`` holds the code and bundled
assets; ``local/`` and ``logs/`` live next to ``src/`` at the project root and
are git-ignored (machine-local state).
"""

from __future__ import annotations

from pathlib import Path

# ``src/`` (this file lives in src/) and the project root one level up.
SRC_DIR = Path(__file__).resolve().parent
ROOT_DIR = SRC_DIR.parent

# Bundled, version-controlled resources that ship inside src/.
ASSETS_DIR = SRC_DIR / "assets"
BIN_DIR = SRC_DIR / "bin"
DRIVERS_DIR = SRC_DIR / "drivers"

FONT_PATH = ASSETS_DIR / "ARIALN.TTF"
LOGO_PATH = ASSETS_DIR / "Logo_Large.png"
SUMATRA_PATH = BIN_DIR / "SumatraPDF.exe"
BROTHER_DRIVER_PATH = DRIVERS_DIR / "bsq16aw140aus.exe"

# Machine-local, git-ignored state.
LOCAL_DIR = ROOT_DIR / "local"
LOGS_DIR = ROOT_DIR / "logs"
VENV_DIR = LOCAL_DIR / "venv"

# Where rendered PDFs are written (inspectable, git-ignored).
LAST_LABEL_PDF = LOCAL_DIR / "last_label.pdf"
TEST_LABEL_PDF = LOCAL_DIR / "test_label.pdf"

# User-editable configuration at the project root.
CONFIG_PATH = ROOT_DIR / "label.json"

# Logging + local data mirror (all under logs/).
CURRENT_LOG = LOGS_DIR / "current.log"
PREV_LOG = LOGS_DIR / "logPrev.log"
LOCAL_CSV = LOGS_DIR / "serial_numbers.csv"
STATE_FILE = LOGS_DIR / "dlp_state.json"


def ensure_runtime_dirs() -> None:
    """Create the git-ignored runtime directories if they do not exist."""
    for directory in (LOCAL_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
