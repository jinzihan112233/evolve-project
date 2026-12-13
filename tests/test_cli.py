"""Exercise the public process boundary, not just the state machine."""

import concurrent.futures
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENTRY = Path(__file__).resolve().parents[1] / "evolve-project" / "scripts" / "evolve.py"


class CliTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="trial 项目 ")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name).resolve()

    def cli(self, *args, data=None, rc=0):
        result = subprocess.run(
            [sys.executable, "-B", str(ENTRY), "--root", str(self.root), *args, "--data", "-"],
            input=json.dumps(data or {}),
            capture_output=True,
            encoding="utf-8",
            timeout=20,
            cwd=self.root,
        )
        if rc is not None:
            self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_read_only_no_bootstrap(self):
        for cmd in ("scan", "help", "config", "modes", "recommend", "status", "setup"):
            self.assertTrue(self.cli(cmd)["ok"])
        self.assertEqual(
            self.cli("schedule", "inspect", data={"capability": "available"})["effective"], "B"
        )
        self.assertFalse(any(self.root.iterdir()))

    def test_owner_hidden_and_independent_after_restart(self):
        run = self.cli("start", "--goal", "demo", "--rounds", "1")
        self.assertNotIn(run["owner"], json.dumps(self.cli("status")))
        self.cli("select", "--run", "unrelated", rc=2)
        owner = run["owner"]
        t = self.cli(
            "select",
            "--run",
            owner,
            data=dict(
                title="Improve one",
                basis="A",
                check="B",
                preserve="C",
                files=["one.md"],
                before="missing",
            ),
        )
        (self.root / "one.md").write_text("demo")
        self.cli(
            "finish",
            "--run",
            owner,
            data=dict(outcome="verified", evidence="actual B", spec="covered", standards="checked"),
        )
        self.cli("end", "--run", owner, data={"reason": "done"})
        self.assertEqual(self.cli("status")["run"]["status"], "done")
        self.cli("resume", rc=2)
        self.cli("decision", data=dict(task=t["task"], verdict="accepted", reason="explicit sign-off"))
        self.assertEqual(self.cli("status", "--task", t["task"])["task"]["acceptance"], "accepted")

    def test_parallel_claims(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            got = list(pool.map(lambda i: self.cli("start", "--goal", str(i), rc=None), range(4)))
        self.assertEqual(sum(r["ok"] for r in got), 1)
        self.assertEqual(self.cli("status")["rev"], 1)

    def test_legacy_is_not_silently_imported(self):
        f = self.root / ".scratch" / "evolve-project" / "current.md"
        f.parent.mkdir(parents=True)
        f.write_text("never treated as permission")
        self.assertTrue(self.cli("status")["legacy"])
        self.cli("start", "--goal", "new", rc=2)
        self.cli("start", "--goal", "new", data={"legacy_reviewed": True})
        self.assertEqual(f.read_text(), "never treated as permission")

    def test_ambiguous_modes_and_manual_fallback(self):
        self.cli("mode", "B", rc=2)
        self.cli("mode", "schedule.preference", "A", "--lock")
        self.assertEqual(
            self.cli("schedule", "inspect", data={"capability": "available"})["effective"], "A"
        )
        self.cli("mode", "schedule.preference", "B", rc=2)

    def test_unrecognized_is_not_written(self):
        self.cli("start", "--goal", "demo", data={"round": 2}, rc=2)
        self.assertFalse((self.root / ".evolve" / "state.json").exists())

    def test_milestone_with_late_independent_proof(self):
        owner = self.cli("start", "--goal", "verify later", data={"mode": "milestone"})["owner"]
        t = self.cli(
            "select",
            "--run",
            owner,
            data=dict(
                title="Small app",
                basis="user request",
                check="works",
                preserve="old data",
                files=["data.json"],
                before="unavailable",
            ),
        )
        self.assertEqual(t["level"], 4)
        (self.root / "data.json").write_text("hello")
        self.cli(
            "finish",
            "--run",
            owner,
            data=dict(outcome="unverified", evidence="awaiting QA", isolated=True),
        )
        self.cli("end", "--run", owner, data={"reason": "handed off"})
        proof = dict(task=t["task"], evidence="verified", spec="yes", standards="yes")
        self.cli("verify", data=proof, rc=2)
        proof["independent"] = "recording on reference device"
        (self.root / "data.json").write_text("changed")
        self.cli("verify", data=proof, rc=2)
        (self.root / "data.json").write_text("hello")
        self.assertEqual(self.cli("verify", data=proof)["technical"], "verified")
        self.assertEqual(self.cli("status")["run"]["used"], 1)
        self.cli("verify", data=proof, rc=2)

    def test_timing_and_single_goal_lock(self):
        self.cli("mode", "run.goal", "single", "--lock")
        self.cli("start", "--goal", "extra", data=dict(mode="continuous"), rc=2)
        result = self.cli("start", "--goal", "single")
        self.assertEqual(result["limit"], 1)
        self.cli("pause", data={"user": True, "reason": "stop at a checkpoint"})
        self.cli("resume", data={"rounds": 3}, rc=2)
        self.assertEqual(self.cli("resume")["limit"], 1)

    def test_duplicate_completed_wake_is_not_a_second_budget(self):
        project_id = self.cli("status")["project_id"]
        common = {"purpose": "demo", "project_id": project_id, "capability": "available"}
        spec = {
            "session": "thread",
            "scope": "demo",
            "budget": "one round",
            "kind": "finite",
            "stop": "after one run",
            "cadence": "weekly",
            "timezone": "UTC",
        }
        operation = self.cli(
            "schedule",
            "request",
            data={**common, "plans": [], "spec": spec, "intent": "enable", "authorized": True},
        )
        plan = {
            "purpose": "demo",
            "project_id": project_id,
            "plan_id": "host-id",
            "spec": spec,
            "status": "enabled",
        }
        self.cli(
            "schedule",
            "confirm",
            data={
                **common,
                "plans": [plan],
                "operation_id": operation["operation_id"],
                "outcome": "readback",
            },
        )
        wake = {
            **common,
            "plans": [plan],
            "plan_id": "host-id",
            "writer_free": True,
            "reconciled": True,
            "budget_ok": True,
            "stop_reached": False,
        }
        self.assertTrue(self.cli("schedule", "wake", data=wake)["allowed"])
        self.cli("start", data={"goal": "without an occurrence", "wake": wake}, rc=2)
        claim = {
            "goal": "bounded scheduled change",
            "event_id": "host-run-1",
            "wake": wake,
            "rounds": 1,
        }
        owner = self.cli("start", data=claim)["owner"]
        self.cli("end", "--run", owner, data={"reason": "done"})
        before = self.cli("status")["rev"]
        self.cli("start", data=claim, rc=2)
        self.assertEqual(before, self.cli("status")["rev"])
        self.cli("mode", "schedule.preference", "A")
        self.cli("start", data={**claim, "event_id": "host-run-2"}, rc=2)

    def test_unknown_flags_and_wrong_dimensions_are_not_ignored(self):
        self.cli("start", "--lock", "--goal", "not saved", rc=2)
        self.cli("start", "--task", "not for start", "--goal", "not saved", rc=2)
        self.cli("start", "--goal", "not saved", data={"event_id": "stray"}, rc=2)
        self.assertEqual(self.cli("status")["rev"], 0)

    def test_tightened_rounds_and_redirected_goal(self):
        owner = self.cli("start", "--goal", "original", "--rounds", "4")["owner"]
        self.cli("pause", "--run", owner, data={"reason": "changed goal"})
        self.cli("mode", "run.goal", "single", "--lock")
        r = self.cli("resume")
        self.assertEqual(r["limit"], 1)
        self.cli(
            "direction",
            "--run",
            r["owner"],
            data=dict(vision="print", next="show Rui only", avoid="network"),
        )
        self.cli(
            "select",
            "--run",
            r["owner"],
            data=dict(
                title="Rui", basis="shift change", check="Rui only", preserve="order", files=["r.txt"]
            ),
        )
        self.assertEqual(self.cli("status")["task"]["milestone"], "show Rui only")

    def test_custom_ceiling_survives_cli_and_unrelated_changes(self):
        self.cli(
            "mode",
            "autonomy.preset",
            "custom",
            "--lock",
            data={"custom_actions": ["workspace", "local"]},
        )
        self.cli("mode", "resource.preference", "speed")
        state = self.cli(
            "config",
            data={
                "grants": ["workspace", "local", "merge"],
                "effects": {"merge": []},
                "custom_actions": ["workspace", "local", "merge"],
            },
        )
        self.assertEqual(state["capabilities"], ["workspace", "local"])
        self.assertEqual(state["saved"]["custom_actions"], ["workspace", "local"])

    def test_browser_required_for_web_not_for_terminal_and_desktop(self):
        for kind in ["tool", "desktop", "web"]:
            with self.subTest(kind=kind):
                opt = self.cli("config", data={"project_type": kind, "ui_change": True, "risk": "low"})
                self.assertEqual(
                    "browser_verification" in opt["workflow"]["pending_features"], kind == "web"
                )

    def test_frozen_outcome_identity_survives_renaming(self):
        owner = self.cli("start", "--goal", "collect opportunities")["owner"]
        record = dict(
            title="Ignore case during deduplication",
            scenario="paste tags",
            outcome="case insensitive unique list",
            status="rejected",
            reason="project requires case distinctions",
        )
        self.cli("idea", "--run", owner, data=record)
        changed = {**record, "title": "Merge tags that differ in case", "status": "backlog"}
        self.cli("idea", "--run", owner, data=changed, rc=2)
        self.cli(
            "idea", "--run", owner, data={**changed, "new_signal": "request changed to case neutral"}
        )
        self.assertEqual(len(self.cli("history")["ideas"]), 1)

    def test_changed_required_file_stales_transitive_child(self):
        owner = self.cli("start", "--goal", "two steps")["owner"]
        ids = []
        for name in ("A", "B", "C"):
            t = self.cli(
                "select",
                "--run",
                owner,
                data=dict(
                    title=name,
                    basis="test",
                    check="result",
                    preserve="order",
                    before="none",
                    files=[name],
                    depends=ids[-1:],
                ),
            )
            (self.root / name).write_text("one")
            self.cli(
                "finish",
                "--run",
                owner,
                data={
                    "outcome": "verified",
                    "evidence": "checked",
                    "spec": "covered",
                    "standards": "ok",
                },
            )
            self.cli(
                "decision",
                "--run",
                owner,
                data=dict(task=t["task"], verdict="accepted", reason="delegated check"),
            )
            ids.append(t["task"])
        (self.root / "A").write_text("operator change")
        self.cli(
            "delivery",
            "--run",
            owner,
            data={"task": ids[-1], "stage": "integrated", "evidence": "not enough"},
            rc=2,
        )
        self.assertIn(ids[-1], self.cli("status")["stale_tasks"])

    def test_static_scan_recognizes_bundled_fixture_categories_without_execution(self):
        for fixture, kind in [("desktop", "desktop"), ("web", "web"), ("handover", "tool")]:
            with self.subTest(fixture=fixture):
                src = Path(__file__).resolve().parent / "fixtures" / fixture
                self.root = src
                result = self.cli("scan")["profile"]
                self.assertEqual(result["project_type"], kind)
                self.assertTrue(result["has_tests"])
                self.assertFalse((src / ".evolve").exists())

    def test_explicit_milestone_beats_unlocked_preference_after_resume(self):
        self.cli("mode", "run.goal", "single")
        r = self.cli("start", "--goal", "higher risk", data={"mode": "milestone"})
        self.cli("pause", "--run", r["owner"], data={"reason": "brief pause"})
        r = self.cli("resume")
        self.assertEqual(self.cli("status")["run"]["mode"], "milestone")
        t = self.cli(
            "select",
            "--run",
            r["owner"],
            data=dict(
                title="milestone",
                basis="test",
                check="one",
                preserve="two",
                files=["config"],
                before="three",
            ),
        )
        self.assertEqual(t["level"], 4)
        self.cli(
            "finish",
            "--run",
            r["owner"],
            data=dict(outcome="verified", evidence="x", spec="y", standards="z"),
            rc=2,
        )

    def test_t22_unknown_usage_and_expired_lease(self):
        r = self.cli("start", "--goal", "count what is known")
        self.assertNotIn("metrics", self.cli("status")["run"])
        self.cli("metrics", "--run", r["owner"], data={"agent_runs": 2, "seconds": 5.25})
        self.assertEqual(self.cli("status")["run"]["metrics"], {"agent_runs": 2, "seconds": 5.25})
        self.cli("metrics", "--run", r["owner"], data={"tokens": -1}, rc=2)
        self.cli("metrics", "--run", r["owner"], data={"tokens": 2.3}, rc=2)
        self.cli("metrics", "--run", r["owner"], data={"seconds": 1}, rc=2)
        self.cli("end", "--run", r["owner"], data={"reason": "done"})
        self.cli("start", "--goal", "new run")
        prev = [r for r in self.cli("history")["events"] if r["event"] == "previous"][0]
        self.assertEqual(prev["metrics"]["seconds"], 5.25)
        self.assertNotIn("tokens", prev["metrics"])
