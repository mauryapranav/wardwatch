"""Behaviour checks for the one-time upgrade review journal."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "upgrade_log.py"
spec = importlib.util.spec_from_file_location("upgrade_log", SCRIPT)
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)


class UpgradeLogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def add(self, title="A verified upgrade"):
        return journal.record(
            self.root, title=title, changes=["Changed one feature"],
            verification=["A behaviour check passed"], confidence="medium",
            limitations=["Cloud integration unverified"],
        )

    def test_records_have_unique_ids_actual_ist_time_and_visible_evidence(self):
        first, second = self.add(), self.add()
        self.assertEqual((first["id"], second["id"]), ("U001", "U002"))
        self.assertTrue(first["recorded_at"].endswith("+05:30"))
        self.assertEqual(first["timezone"], "Asia/Kolkata")
        self.assertEqual(first["recheck_count"], 0)
        rendered = (self.root / "UPGRADE_LOG.md").read_text(encoding="utf-8")
        self.assertIn("Cloud integration unverified", rendered)
        self.assertIn("PENDING_RECHECK", rendered)

    def test_rechecked_entries_never_return_in_the_next_pending_batch(self):
        for _ in range(4):
            self.add()
        journal.recheck(self.root, ["U001", "U002", "U003"],
                        verification=["Independent checks passed"],
                        confidence="high", limitations=["Still no live cloud test"])
        self.assertEqual([entry["id"] for entry in journal.pending(self.root)], ["U004"])
        entry = journal.read(self.root)["entries"][0]
        self.assertEqual(entry["recheck_count"], 1)
        self.assertEqual(entry["status"], "RECHECKED_ONCE")
        self.assertEqual(entry["confidence"], "high")
        self.assertEqual(entry["initial_confidence"], "medium")
        self.assertIn("Still no live cloud test", entry["recheck"]["limitations"])

    def test_rechecking_old_entry_rejects_whole_batch_without_partial_updates(self):
        for _ in range(4):
            self.add()
        journal.recheck(self.root, ["U001", "U002", "U003"], verification=["Checked"],
                        confidence="medium", limitations=[])
        before = journal.read(self.root)
        with self.assertRaises(ValueError):
            journal.recheck(self.root, ["U004", "U001", "U002"], verification=["Checked"],
                            confidence="high", limitations=[])
        self.assertEqual(journal.read(self.root), before)

    def test_cycles_cannot_skip_pending_upgrades_or_recheck_a_partial_batch(self):
        for _ in range(4):
            self.add()
        for ids in [["U001"], ["U002", "U003", "U004"], ["U003", "U002", "U001"]]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                journal.recheck(self.root, ids, verification=["Checked"], confidence="high", limitations=[])
        self.assertEqual(len(journal.pending(self.root, 10)), 4)

    def test_corrupted_review_cannot_silently_hide_pending_work(self):
        self.add()
        data = journal.read(self.root)
        data["entries"][0].update(status="RECHECKED_ONCE", recheck_count=1, recheck=None)
        (self.root / "UPGRADE_LOG.json").write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            journal.pending(self.root)

    def test_empty_evidence_and_duplicate_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            journal.record(self.root, title="Unsupported claim", changes=["Changed"],
                           verification=[], confidence="high", limitations=[])
        self.add()
        with self.assertRaises(ValueError):
            journal.recheck(self.root, ["U001", "U001"], verification=["Checked"],
                            confidence="high", limitations=[])

    def test_confidence_is_scoped_to_each_entry_in_a_review_cycle(self):
        for _ in range(3):
            self.add()
        journal.recheck(self.root, ["U001", "U002", "U003"], verification=["Scoped checks"],
                        confidence="medium", limitations=["One dependency issue remains"],
                        confidence_overrides={"U001": "high", "U002": "high"})
        self.assertEqual([entry["confidence"] for entry in journal.read(self.root)["entries"]],
                         ["high", "high", "medium"])


if __name__ == "__main__":
    unittest.main()
