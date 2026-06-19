"""Verbose logging with simple run-based rotation.

Layout (all under ``logs/``):

* ``current.log``  - the verbose log for the most recent run only.
* ``logPrev.log``  - the previous up-to-5 runs, newest first, each wrapped in a
  ``===== RUN ... =====`` banner so it is easy for a human or an agent to scan.

At startup the previous ``current.log`` is folded into ``logPrev.log`` and the
oldest runs beyond five are dropped.  Then ``current.log`` is truncated and the
new run logs into it.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime

from paths import CURRENT_LOG, PREV_LOG, ensure_runtime_dirs

KEEP_RUNS = 5
RUN_BANNER_PREFIX = "===== RUN "
_LOG_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _rotate_previous_run() -> None:
    """Fold the last run's ``current.log`` into ``logPrev.log`` (keep 5 runs)."""

    if not CURRENT_LOG.exists():
        return

    try:
        last_run = CURRENT_LOG.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return
    if not last_run:
        return

    existing = ""
    if PREV_LOG.exists():
        try:
            existing = PREV_LOG.read_text(encoding="utf-8", errors="replace")
        except OSError:
            existing = ""

    # Split existing history into run blocks on the banner boundary.
    blocks: list[str] = []
    if existing.strip():
        for chunk in existing.split(RUN_BANNER_PREFIX):
            chunk = chunk.strip()
            if chunk:
                blocks.append(RUN_BANNER_PREFIX + chunk)

    banner = f"{RUN_BANNER_PREFIX}{datetime.now().strftime(_DATE_FORMAT)} ====="
    new_block = f"{banner}\n{last_run}"

    # Newest first, keep only the most recent KEEP_RUNS.
    blocks.insert(0, new_block)
    blocks = blocks[:KEEP_RUNS]

    try:
        PREV_LOG.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    except OSError:
        # Logging rotation must never crash the program.
        pass


def setup_logging(verbose_console: bool = False) -> logging.Logger:
    """Configure root logging for a fresh run and return the project logger.

    File output is always DEBUG (verbose, for debugging by agents). Console
    output is INFO by default, or DEBUG when ``verbose_console`` is set.
    """

    ensure_runtime_dirs()
    _rotate_previous_run()

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    # Clear handlers so repeated setup (e.g. in tests) does not duplicate output.
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    file_handler = logging.FileHandler(CURRENT_LOG, mode="w", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if verbose_console else logging.INFO)
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    log = logging.getLogger("driveLabelPrinter")
    log.info("Logging initialised; verbose log at %s", CURRENT_LOG)
    return log


def log_uncaught(log: logging.Logger) -> None:
    """Route any uncaught exception to the log before the process dies."""

    def handler(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        log.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = handler
