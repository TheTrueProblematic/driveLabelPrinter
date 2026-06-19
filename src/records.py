"""Serial-number bookkeeping.

Two stores are kept in sync:

* The **master** file at ``Z:\\SerialNumbers\\SERIAL_NUMBERS.txt`` - the shared,
  authoritative, append-only list.  It is never rewritten or deleted from; new
  rows are appended in the exact comma format already in the file.
* The **local CSV mirror** at ``logs/serial_numbers.csv`` - a complete copy of
  the same data plus a ``synced`` column tracking whether each row has made it
  to the master yet.  The program runs entirely from this copy when the Z drive
  is offline, then pushes any unsynced rows up the next time the master is
  reachable.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from paths import LOCAL_CSV, STATE_FILE

log = logging.getLogger(__name__)

# Column order of the master file (and the first 7 columns of the local CSV).
FIELDS = ["serial", "hardware", "customer", "description", "date", "prepared_by", "box_serial"]
LOCAL_HEADER = FIELDS + ["synced"]

# Match the original writer dialect so appended master rows look identical.
_MASTER_DIALECT = dict(delimiter=",", quotechar="|", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")


class RecordsError(Exception):
    """Raised when a serial number cannot be safely determined."""


@dataclass
class Record:
    serial: int
    hardware: str = ""
    customer: str = ""
    description: str = ""
    date: str = ""
    prepared_by: str = ""
    box_serial: str = ""

    def as_row(self) -> list[str]:
        return [
            str(self.serial),
            self.hardware,
            self.customer,
            self.description,
            self.date,
            self.prepared_by,
            self.box_serial,
        ]


@dataclass
class LocalRow:
    record: Record
    synced: bool


# --------------------------------------------------------------------------- #
# Master file
# --------------------------------------------------------------------------- #
def master_accessible(master_path: Path) -> bool:
    """True if the master file can actually be opened for reading right now."""

    try:
        with open(master_path, "r", encoding="utf-8", errors="replace"):
            return True
    except OSError as exc:
        log.warning("Master records not accessible (%s): %s", master_path, exc)
        return False


def _row_from_fields(fields: list[str]) -> Record | None:
    """Build a Record from a parsed master/CSV row, or None if it is not data."""

    if not fields or not "".join(fields).strip():
        return None
    first = fields[0].strip()
    if not first or first.startswith("#"):
        return None
    try:
        serial = int(first)
    except ValueError:
        log.debug("Skipping row with non-numeric serial: %r", fields)
        return None
    padded = (fields + [""] * len(FIELDS))[: len(FIELDS)]
    return Record(
        serial=serial,
        hardware=padded[1].strip(),
        customer=padded[2].strip(),
        description=padded[3].strip(),
        date=padded[4].strip(),
        prepared_by=padded[5].strip(),
        box_serial=padded[6].strip(),
    )


def parse_master(master_path: Path) -> list[Record]:
    """Read every data row from the master file (comments/blanks skipped)."""

    records: list[Record] = []
    with open(master_path, "r", encoding="utf-8", errors="replace", newline="") as handle:
        reader = csv.reader(handle, delimiter=",", quotechar="|")
        for fields in reader:
            record = _row_from_fields(fields)
            if record is not None:
                records.append(record)
    log.debug("Parsed %d data rows from master %s", len(records), master_path)
    return records


def _file_needs_newline(path: Path) -> bool:
    """True if the file exists, is non-empty and does not end in a newline."""

    try:
        size = path.stat().st_size
    except OSError:
        return False
    if size == 0:
        return False
    with open(path, "rb") as handle:
        handle.seek(-1, io.SEEK_END)
        return handle.read(1) not in (b"\n", b"\r")


def append_to_master(master_path: Path, record: Record) -> None:
    """Append a single record to the master file. Append-only, never deletes."""

    if _file_needs_newline(master_path):
        with open(master_path, "a", encoding="utf-8", newline="") as handle:
            handle.write("\r\n")
    with open(master_path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, **_MASTER_DIALECT)
        writer.writerow(record.as_row())
    log.info("Appended serial %s to master %s", record.serial, master_path)


# --------------------------------------------------------------------------- #
# Local CSV mirror
# --------------------------------------------------------------------------- #
def read_local() -> list[LocalRow]:
    """Read the local CSV mirror; returns an empty list if it does not exist."""

    if not LOCAL_CSV.exists():
        return []
    rows: list[LocalRow] = []
    with open(LOCAL_CSV, "r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for raw in reader:
            try:
                serial = int(str(raw.get("serial", "")).strip())
            except (TypeError, ValueError):
                continue
            record = Record(
                serial=serial,
                hardware=(raw.get("hardware") or "").strip(),
                customer=(raw.get("customer") or "").strip(),
                description=(raw.get("description") or "").strip(),
                date=(raw.get("date") or "").strip(),
                prepared_by=(raw.get("prepared_by") or "").strip(),
                box_serial=(raw.get("box_serial") or "").strip(),
            )
            synced = str(raw.get("synced", "")).strip().lower() in ("1", "true", "yes")
            rows.append(LocalRow(record=record, synced=synced))
    return rows


def _write_local(rows: list[LocalRow]) -> None:
    LOCAL_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCAL_CSV, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(LOCAL_HEADER)
        for row in rows:
            writer.writerow(row.record.as_row() + ["true" if row.synced else "false"])


def append_local(record: Record, synced: bool) -> None:
    """Append one record to the local CSV, creating it (with header) if needed."""

    new_file = not LOCAL_CSV.exists()
    LOCAL_CSV.parent.mkdir(parents=True, exist_ok=True)
    if not new_file and _file_needs_newline(LOCAL_CSV):
        with open(LOCAL_CSV, "a", encoding="utf-8", newline="") as handle:
            handle.write("\r\n")
    with open(LOCAL_CSV, "a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(LOCAL_HEADER)
        writer.writerow(record.as_row() + ["true" if synced else "false"])
    log.debug("Local CSV: appended serial %s (synced=%s)", record.serial, synced)


# --------------------------------------------------------------------------- #
# State (the "have we seeded the local mirror yet" flag)
# --------------------------------------------------------------------------- #
def _read_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def is_seeded() -> bool:
    return bool(_read_state().get("master_seeded"))


def _mark_seeded() -> None:
    state = _read_state()
    state["master_seeded"] = True
    _write_state(state)


# --------------------------------------------------------------------------- #
# Reconciliation between the two stores
# --------------------------------------------------------------------------- #
def seed_local_from_master(master_path: Path) -> int:
    """Copy every existing master row into the local CSV (one-time).

    Returns the number of rows imported. Does nothing if already seeded or if
    the master is unreachable.
    """

    if is_seeded():
        return 0
    if not master_accessible(master_path):
        log.info("Cannot seed local mirror yet: master not accessible")
        return 0

    master_records = parse_master(master_path)
    existing = read_local()
    rows = [LocalRow(record=rec, synced=True) for rec in master_records] + existing
    _write_local(rows)
    _mark_seeded()
    log.info("Seeded local mirror with %d existing master rows", len(master_records))
    return len(master_records)


def push_unsynced_to_master(master_path: Path) -> int:
    """Append any local rows not yet in the master, marking them synced.

    Returns the number of rows pushed. This is how the local CSV "updates
    SERIAL_NUMBERS.txt to match it" once the Z drive comes back online.
    """

    if not master_accessible(master_path):
        return 0

    rows = read_local()
    pending = [row for row in rows if not row.synced]
    if not pending:
        return 0

    log.info("Pushing %d unsynced row(s) to master %s", len(pending), master_path)
    for row in pending:
        append_to_master(master_path, row.record)
        row.synced = True
    _write_local(rows)
    return len(pending)


def reconcile(master_path: Path) -> None:
    """Bring the two stores into agreement at the start of a run."""

    seed_local_from_master(master_path)
    push_unsynced_to_master(master_path)


def next_serial(master_path: Path) -> int:
    """Determine the next serial number to allocate.

    Uses the highest serial seen in the master (if reachable) and in the local
    mirror, so it is collision-safe whether or not the Z drive is online.
    """

    candidates: list[int] = []

    if master_accessible(master_path):
        try:
            candidates += [rec.serial for rec in parse_master(master_path)]
        except OSError as exc:
            log.warning("Failed to read master for serial calculation: %s", exc)

    candidates += [row.record.serial for row in read_local()]

    if not candidates:
        raise RecordsError(
            "Can't find any existing serial numbers (master offline and local "
            "mirror empty). Run setup.bat while the Z drive is online to seed "
            "the local mirror."
        )

    last = max(candidates)
    new = last + 1
    log.info("Last serial = %d; new serial = %d", last, new)
    return new


def record_label(master_path: Path, record: Record) -> bool:
    """Persist a freshly printed label to both stores.

    Appends to the master when reachable; always appends to the local mirror.
    Returns True if the row reached the master.
    """

    synced = False
    if master_accessible(master_path):
        try:
            append_to_master(master_path, record)
            synced = True
        except OSError as exc:
            log.warning("Could not append to master, keeping local only: %s", exc)
    else:
        log.warning("Master offline; recording serial %s locally only", record.serial)

    append_local(record, synced=synced)
    return synced
