# AGENTS.md — engineering notes for driveLabelPrinter

Guidance for anyone (human or AI agent) working on this project.

## Living-documents policy (read this first)

`setup.bat`, `README.md`, and **this file (`AGENTS.md`)** are **living
documents**. They must be kept in sync with every change to the project:

- Add or change a Python dependency → update `src/requirements.txt` **and**
  make sure `setup.bat` still installs cleanly (it installs from
  `requirements.txt`, so usually no edit is needed) and note it here/README.
- Add a new bundled tool or asset → make `setup.bat` obtain/verify it (see
  `bootstrap.py`) and document it in `README.md` and the structure list.
- Add or rename a config key in `label.json` → update `config.py`, the
  `README.md` table, and the example `label.json`.
- Add a run mode / CLI flag → update `driveLabelPrinter.py`, the README run-mode
  table, and the `manualRun.bat` comment block.

The goal: a teammate on a brand-new Windows 11 machine can clone the repo, run
`setup.bat`, and have a working install with no tribal knowledge. If re-running
`setup.bat` does not fix a fresh-machine problem, that is a bug in `setup.bat`.

## Hard constraints

- The `SerialNumbers` share (`Z:\SerialNumbers`) is the **original** project and
  is **read-only** — never modify anything there. The exception is the data
  file `Z:\SerialNumbers\SERIAL_NUMBERS.txt`, which we **append to only**: never
  delete lines, never rewrite it, and always use the existing comma format
  (`serial,hardware,customer,description,date,prepared_by,box_serial`).
- Everything the project needs at runtime lives inside this folder. Only
  `SERIAL_NUMBERS.txt` may be read from / appended to on the Z drive; all other
  behavior must work entirely locally (the program must run with Z offline).
- No Adobe Acrobat. PDFs are printed with bundled SumatraPDF.

## Architecture (module map)

All code is in `src/` and runs flat (the entry script's directory is on
`sys.path`, so modules import each other by bare name).

| Module | Responsibility |
| --- | --- |
| `driveLabelPrinter.py` | CLI, run modes, orchestration. Entry point. |
| `paths.py` | Single source of truth for every path. |
| `config.py` | Load + validate `label.json` into a `Config` dataclass. |
| `logsetup.py` | Verbose logging; rotates `current.log` → `logPrev.log` (5 runs). |
| `records.py` | Serial allocation, master append-only I/O, local CSV mirror, offline sync. |
| `render.py` | Render the 24 mm round label PDF (vector QR via reportlab). |
| `printing.py` | Enumerate printers (pywin32) and print via SumatraPDF. |
| `bootstrap.py` | Setup helper run by `setup.bat`: download SumatraPDF, seed mirror, verify. |

### Run flow (`run_normal`)
`reconcile(master)` → `next_serial(master)` → build `Record` → `render_label` →
`record_label` (master if online + local) → `print_pdf`. The record is written
**before** printing (matches the original), so a failed print never wastes a
serial silently — the PDF is left at `local/last_label.pdf` to print manually.

### Serial & sync model
- `next_serial` = max serial across the master (if reachable) and the local
  mirror, plus one. Collision-safe whether or not Z is online.
- `seed_local_from_master` runs once (guarded by `logs/dlp_state.json`) and
  copies all existing master rows into the local CSV as `synced=true`.
- `push_unsynced_to_master` appends any `synced=false` local rows to the master
  and flips them to `true`. This is how the local CSV "updates the master to
  match it" once the drive returns.

## Testing

Unit tests are `src/test_*.py` (stdlib `unittest`). They are fully isolated:
they use temp dirs and never touch the real Z drive, the real `logs/` folder, or
a printer, and they silence logging so output stays clean.

Run them any of these ways:

```
manualRun.bat --self-test
local\venv\Scripts\python.exe -m unittest discover -s src -p "test_*.py"
local\venv\Scripts\python.exe src\driveLabelPrinter.py --self-test
```

**Print testing** (actually exercises the printer) is separate and must never
pollute records:

```
manualRun.bat --test-print     # prints a label, records nothing, consumes no serial
manualRun.bat --no-print       # renders local/test_label.pdf only, no printer
```

When adding features, add/extend tests. Keep tests free of real printing and of
writes to shared state.

## Dependencies & environment

- Python 3 (setup.bat installs 3.12 via winget if missing; newer versions work
  too — this repo was validated on 3.14).
- `reportlab` (PDF + vector QR), `pillow` (logo image), `pywin32` (printer
  enumeration). Pinned in `src/requirements.txt`.
- The venv lives in `local/venv` (git-ignored). SumatraPDF is downloaded into
  `src/bin/` (git-ignored; re-fetched by setup). The Brother driver
  (`src/drivers/bsq16aw140aus.exe`) and assets (`src/assets/`) are committed.

To bump the SumatraPDF version, edit `SUMATRA_VERSION` in `bootstrap.py`.

## Logging conventions

- File handler is always `DEBUG` (verbose, for debugging). Console is `INFO`
  (or `DEBUG` with `--verbose`).
- Log enough context to debug from `logs/current.log` alone: which printer was
  resolved, the serial allocated, whether the master was reachable, the exact
  SumatraPDF command line and exit code.

## Gotchas

- `printer_name` is a **substring** match (matches the original). The machine
  may list several Brother entries; the first containing the configured string
  wins.
- **Media mismatch**: SumatraPDF prints with the printer's *default* DEVMODE
  paper and ignores the PDF page size, so on the Brother it may select the wrong
  form (e.g. `0.9" x 0.9"`) and pop a blocking "roll does not match" dialog.
  `printing.resolve_paperkind` looks up the driver paper-kind id for
  `label_media` (via `win32print.DeviceCapabilities` DC_PAPERNAMES/DC_PAPERS) and
  passes `paperkind=<id>` in `-print-settings`. If you change the label stock,
  update `label_media` in `label.json` to match the loaded roll's media name.
- The label is a **round** die-cut: keep all content inside the inscribed circle
  (page corners are trimmed). `render._draw_fitted` auto-shrinks/truncates long
  text to fit; the QR is placed lower-left fully within the circle.
- The label logo asset is intentionally downscaled (~1000 px) — it is drawn at
  ~24 pt, so a huge source only bloats the PDF. Keep it small.
- The internal serial number is recorded but **not drawn** on the label.
