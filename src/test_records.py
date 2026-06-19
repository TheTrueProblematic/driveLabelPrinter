"""Tests for the records layer: master parsing, the local mirror, and the
offline-sync logic. Fully isolated via temp dirs - the real Z drive and the
real logs/ folder are never touched.
"""

from __future__ import annotations

import logging
import tempfile
import unittest
from pathlib import Path

import records
from records import Record

SAMPLE_MASTER = (
    "#Columns\n"
    "#Serial number, hardware type, customer, description, date, extended notes\n"
    "1001,,,,, Boot Disk-- Delivered\n"
    "\n"
    "6891,Other,LIMITED,Vic&Queen,2026-06-19 15:59:38,Max,000000\n"
    "6892,ARS750,Houston PD,Data Drive,2026-06-15 14:15:32,Garrett,180536\n"
)


class RecordsTestBase(unittest.TestCase):
    def setUp(self) -> None:
        logging.disable(logging.CRITICAL)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.master = self.dir / "SERIAL_NUMBERS.txt"
        self.master.write_text(SAMPLE_MASTER, encoding="utf-8")

        # Redirect the module-level local-state paths into the temp dir.
        self._orig_csv = records.LOCAL_CSV
        self._orig_state = records.STATE_FILE
        records.LOCAL_CSV = self.dir / "serial_numbers.csv"
        records.STATE_FILE = self.dir / "dlp_state.json"

    def tearDown(self) -> None:
        records.LOCAL_CSV = self._orig_csv
        records.STATE_FILE = self._orig_state
        logging.disable(logging.NOTSET)
        self.tmp.cleanup()


class MasterParsingTests(RecordsTestBase):
    def test_parse_skips_comments_and_blanks(self) -> None:
        parsed = records.parse_master(self.master)
        serials = [r.serial for r in parsed]
        self.assertEqual(serials, [1001, 6891, 6892])

    def test_short_rows_padded(self) -> None:
        parsed = records.parse_master(self.master)
        first = parsed[0]
        self.assertEqual(first.serial, 1001)
        self.assertEqual(first.hardware, "")
        self.assertEqual(first.box_serial, "")

    def test_full_row_fields(self) -> None:
        parsed = records.parse_master(self.master)
        row = parsed[1]
        self.assertEqual(row.customer, "LIMITED")
        self.assertEqual(row.prepared_by, "Max")
        self.assertEqual(row.box_serial, "000000")

    def test_master_accessible(self) -> None:
        self.assertTrue(records.master_accessible(self.master))
        self.assertFalse(records.master_accessible(self.dir / "nope.txt"))


class NextSerialTests(RecordsTestBase):
    def test_next_serial_from_master(self) -> None:
        self.assertEqual(records.next_serial(self.master), 6893)

    def test_offline_master_uses_local(self) -> None:
        records.seed_local_from_master(self.master)
        offline = self.dir / "offline.txt"
        self.assertEqual(records.next_serial(offline), 6893)

    def test_no_data_raises(self) -> None:
        offline = self.dir / "offline.txt"
        with self.assertRaises(records.RecordsError):
            records.next_serial(offline)


class LocalMirrorTests(RecordsTestBase):
    def test_append_and_read_roundtrip(self) -> None:
        rec = Record(serial=7000, hardware="ARS700", customer="Acme", description="Data Drive",
                     date="2026-06-19 10:00:00", prepared_by="Max", box_serial="123")
        records.append_local(rec, synced=False)
        rows = records.read_local()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].record.serial, 7000)
        self.assertEqual(rows[0].record.customer, "Acme")
        self.assertFalse(rows[0].synced)

    def test_header_written_once(self) -> None:
        records.append_local(Record(serial=1), synced=True)
        records.append_local(Record(serial=2), synced=True)
        text = records.LOCAL_CSV.read_text(encoding="utf-8")
        self.assertEqual(text.count("serial,hardware,customer"), 1)


class SeedAndSyncTests(RecordsTestBase):
    def test_seed_imports_master_as_synced(self) -> None:
        imported = records.seed_local_from_master(self.master)
        self.assertEqual(imported, 3)
        rows = records.read_local()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r.synced for r in rows))
        self.assertTrue(records.is_seeded())

    def test_seed_is_one_time(self) -> None:
        records.seed_local_from_master(self.master)
        self.assertEqual(records.seed_local_from_master(self.master), 0)

    def test_offline_record_then_push(self) -> None:
        records.seed_local_from_master(self.master)
        offline = self.dir / "offline.txt"

        # Record a label while the master is "offline".
        rec = Record(serial=6893, hardware="X", customer="Cust", description="d",
                     date="2026-06-19 12:00:00", prepared_by="Max", box_serial="b")
        synced = records.record_label(offline, rec)
        self.assertFalse(synced)
        self.assertTrue(any(not r.synced for r in records.read_local()))

        # Master comes back: push should append it and mark synced.
        before = self.master.read_text(encoding="utf-8")
        pushed = records.push_unsynced_to_master(self.master)
        self.assertEqual(pushed, 1)
        self.assertTrue(all(r.synced for r in records.read_local()))

        after = self.master.read_text(encoding="utf-8")
        self.assertTrue(after.startswith(before.rstrip("\r\n")))  # append-only
        self.assertIn("6893,X,Cust,d", after)

    def test_record_label_online_appends_both(self) -> None:
        records.seed_local_from_master(self.master)
        rec = Record(serial=6893, hardware="X", customer="Cust", description="d",
                     date="2026-06-19 12:00:00", prepared_by="Max", box_serial="b")
        synced = records.record_label(self.master, rec)
        self.assertTrue(synced)
        self.assertIn("6893,X,Cust,d", self.master.read_text(encoding="utf-8"))
        local = records.read_local()
        self.assertTrue(local[-1].synced)


class MasterAppendFormatTests(RecordsTestBase):
    def test_append_preserves_existing_and_adds_newline(self) -> None:
        no_trailing = self.dir / "nonl.txt"
        no_trailing.write_text("6000,A,B,C,2026,Max,1", encoding="utf-8")  # no trailing newline
        records.append_to_master(no_trailing, Record(serial=6001, customer="New"))
        lines = no_trailing.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "6000,A,B,C,2026,Max,1")
        self.assertTrue(lines[1].startswith("6001,"))

    def test_comma_field_quoted_with_pipe(self) -> None:
        target = self.dir / "q.txt"
        target.write_text("1,a,b,c,d,e,f\n", encoding="utf-8")
        records.append_to_master(target, Record(serial=2, customer="A, B"))
        text = target.read_text(encoding="utf-8")
        self.assertIn("|A, B|", text)


if __name__ == "__main__":
    unittest.main()
