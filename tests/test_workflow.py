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
