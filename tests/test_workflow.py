import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evolve-project" / "scripts"))
import journal
import workflow


class FlowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.db = journal.Store(self.root)
        self.owner = None

    def send(self, cmd, **inputs):
        with self.db.write() as state:
            out = workflow.apply(self.db, state, cmd, inputs, self.owner)
        if "owner" in out:
            self.owner = out["owner"]
        return out

    def select(self, **extra):
        return self.send(
            "select",
            title="Show just the relevant items",
            basis="Observed manual deduplication",
            check="Case A gives B",
            preserve="Default unchanged",
            files=["output.txt"],
            **extra,
        )["task"]

    def finish(self, **args):
        self.send("checkpoint", before="old output contains C", note="implemented; run cases")
        return self.send(
            "finish",
            outcome="verified",
            evidence="A -> B; default unchanged",
            spec="met requirement",
            standards="no regressions",
            **args,
        )

    def test_busy_and_fencing(self):
        self.send("start", goal="improve first use")
        old = self.owner
        with self.assertRaises(journal.Busy):
            self.send("start", goal="duplicate")
        with self.assertRaises(ValueError):
            self.send("resume")
        self.send("resume", retired=True, reason="host confirmed former task exited")
        self.assertNotEqual(old, self.owner)
        self.owner = old
        with self.assertRaises(ValueError):
            self.select()

    def test_checkpoint_after_user_edits_and_budget(self):
        self.send("start", goal="one change", rounds=1)
        self.select()
        f = self.root / "output.txt"
        f.write_text("agent")
        self.send("checkpoint", before="old fixture C", note="run checker")
        self.send("pause", reason="break")
        f.write_text("user")
        self.assertEqual(self.send("resume")["changed"], ["output.txt"])
        self.assertEqual(self.db.read()["run"]["used"], 1)
        with self.assertRaises(ValueError):
            self.send("finish", outcome="verified", evidence="old result", spec="old", standards="old")
        self.send("checkpoint", note="preserved external edit; rechecking", reconciled=True)
        with self.assertRaisesRegex(ValueError, "rewrite baseline"):
            self.finish()
        self.send(
            "finish",
            outcome="verified",
            evidence="rechecked after edit",
            spec="met",
            standards="retained user change",
        )
        with self.assertRaises(ValueError):
            self.select()
        self.assertEqual(f.read_text(), "user")
        self.send("end", reason="scope delivered")
        with self.assertRaises(ValueError):
            self.send("resume")

    def test_independent_gate_and_nonblocking_isolation(self):
        self.send("start", goal="high risk")
        tid = self.select(level=4)
        with self.assertRaises(ValueError):
            self.finish()
        self.send("finish", outcome="unverified", evidence="UI unavailable", isolated=True)
        with self.assertRaises(ValueError):
            self.select(depends=[tid])
        self.select()
        self.finish()
        self.assertEqual(self.db.read()["tasks"][tid]["technical"], "unverified")

    def test_rejected_ancestor_invalidates_only_dependents(self):
        self.send("start", goal="three tasks")
        one = self.select()
        self.finish()
        two = self.select(depends=[one])
        self.finish()
        three = self.select()
        self.finish()
        self.send("decision", task=one, verdict="rejected", reason="contradicts product scope")
        s = self.db.read()["tasks"]
        self.assertIn(one, s[two]["invalidated_by"])
        self.assertFalse(s[three].get("invalidated_by"))
        self.assertEqual(s[three]["acceptance"], "pending")
        with self.assertRaises(ValueError):
            self.send("decision", task=two, verdict="accepted", reason="mistake")

    def test_no_progress_requires_new_evidence(self):
        self.send("start", goal="test failures")
        for i in range(2):
            self.select()
            self.send("finish", outcome="failed", evidence="no progress", isolated=True)
        with self.assertRaises(ValueError):
            self.select()
        self.send("end", reason="exploration exhausted")
        self.assertEqual(self.db.read()["run"]["status"], "done")

    def test_action_reconciliation_after_restart(self):
        self.send("start", goal="bounded action")
        self.send("intent", key="milestone:push", kind="push", target="branch at revision X")
        self.send("pause", reason="connection unavailable")
        result = self.send("resume")
        self.assertIn("milestone:push", result["pending"])
        with self.assertRaises(ValueError):
            self.send("intent", key="milestone:push", kind="push", target="branch at revision X")
        self.send(
            "receipt", key="milestone:push", result="confirmed", evidence="verified remote object X"
        )
        with self.assertRaises(ValueError):
            self.send("intent", key="milestone:push", kind="push", target="branch at revision X")
        self.send("end", reason="complete")

    def test_zero_work_and_no_automatic_reopening(self):
        self.send("start", goal="no useful opportunity")
        self.send("idea", title="Redundant setting", status="rejected", reason="Already exists")
        self.send("end", reason="no candidate")
        self.assertEqual(self.db.read()["run"]["used"], 0)
        with self.assertRaises(ValueError):
            self.send("resume")

    def test_retry_limit(self):
        self.send("start", goal="controlled fixes")
        self.select()
        self.send("retry", reason="first")
        self.send("retry", reason="second")
        with self.assertRaises(ValueError):
            self.send("retry", reason="third")

    def test_lost_latest_does_not_refund_the_only_round(self):
        self.send("start", goal="one", rounds=1)
        tid = self.select()
        self.db.file.rename(self.db.folder / "interrupted.part")
        rev = self.db.backup()["rev"]
        self.db.repair(rev)
        with self.assertRaises(ValueError):
            self.send("reconcile", note="unknown limits")
        self.send("reconcile", note="rechecked files and effects", used=1, effects_checked=True)
        info = self.send("resume")
        self.assertEqual(info["used"], 1)
        self.assertEqual(info["task"], tid)
        self.finish()
        with self.assertRaisesRegex(ValueError, "budget"):
            self.select()

    def test_late_evidence_clears_current_stalls(self):
        self.send("start", goal="four", rounds=4)
        tasks = []
        for _ in range(2):
            tasks.append(self.select(before="old"))
            self.send("finish", outcome="unverified", evidence="pending")
        for i, tid in enumerate(tasks):
            with self.db.write() as s:
                workflow.verify_later(
                    self.db, s, dict(task=tid, evidence="retested", spec="ok", standards="ok")
                )
            self.assertEqual(self.db.read()["run"]["stalls"], 1 - i)
        self.select()

    def test_closed_unaccepted_drift_blocks_approval_and_dependency(self):
        self.send("start", goal="before")
        tid = self.select()
        self.finish()
        self.send("pause", reason="handoff")
        (self.root / "output.txt").write_text("new")
        self.assertIn(tid, self.send("resume")["stale_tasks"])
        with self.assertRaises(ValueError):
            self.send("decision", task=tid, verdict="accepted", reason="stale proof")
        with self.assertRaises(ValueError):
            self.select(depends=[tid])

    def test_restrict_verification_between_runs(self):
        self.send("start", goal="upgrade")
        tid = self.select(before="before")
        self.send("pause", reason="make stricter")
        with self.db.write() as s:
            s["config"] = {"values": {"verification.level": "L4"}, "locks": ["verification.level"]}
        self.send("resume")
        with self.assertRaises(ValueError):
            self.send("finish", outcome="verified", evidence="ok", spec="ok", standards="ok")
        self.send(
            "finish", outcome="verified", evidence="ok", spec="ok", standards="ok", independent="case"
        )
        self.assertEqual(self.db.read()["tasks"][tid]["level"], 4)

    def test_file_replaced_by_directory_is_stale_not_an_unrelated_blocker(self):
        self.send("start", goal="old")
        tid = self.select()
        (self.root / "output.txt").write_text("before")
        self.finish()
        self.send("end", reason="done")
        (self.root / "output.txt").rename(self.root / "moved.txt")
        (self.root / "output.txt").mkdir()
        self.assertIn(tid, self.send("start", goal="another task")["stale_tasks"])
        with self.assertRaises(ValueError):
            self.select()
        self.send("select", title="new", basis="need", check="new", preserve="old", files=["other.txt"])

    def test_remaining_deadline_does_not_reset_on_resume(self):
        from unittest.mock import patch

        with patch("workflow.time.time", return_value=1000):
            self.send("start", goal="short deadline", seconds=5)
            self.send("pause", reason="handoff")
        with patch("workflow.time.time", return_value=1006):
            r = self.send("resume")
            self.assertEqual(r["deadline"], 1005)
            self.assertTrue(r["expired"])
            with self.assertRaisesRegex(ValueError, "time budget"):
                self.select()
            self.send("end", reason="time elapsed")
