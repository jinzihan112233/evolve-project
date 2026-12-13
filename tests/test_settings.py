"""Policy tests only. No real project, host, network, scheduler or Git operations."""

import json
import stat
import unittest
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "evolve-project" / "scripts" / "settings.py"
SPEC = spec_from_file_location("evolve_settings", MODULE)
settings = module_from_spec(SPEC)
SPEC.loader.exec_module(settings)


FEATURES = ("external_research", "prototypes", "adversarial_review", "independent_acceptance",
            "browser_verification", "retrospective")


def advice(config, facts):
    return {row["key"]: row for row in settings.recommend(config, facts)}


def project(markers=(), package=None, linked=()):
    """Supply in-memory directory entries. Only permit one bounded manifest read."""
    root = Path("synthetic-project")
    reads = []

    def lstat(path):
        if path == root:
            mode = stat.S_IFDIR
        elif path.parent != root:
            raise AssertionError(f"Outside the root marker set: {path}")
        elif path.name in linked:
            mode = stat.S_IFLNK
        elif path.name in markers or (path.name == "package.json" and package is not None):
            mode = stat.S_IFREG
        else:
            raise FileNotFoundError
        return SimpleNamespace(st_mode=mode)

    class Manifest(BytesIO):
        def read(self, size=-1):
            if not 0 < size <= 65537:
                raise AssertionError("Unbounded manifest read")
            reads.append(size)
            return super().read(size)

    def open_file(path, mode):
        if path != root / "package.json" or mode != "rb" or "package.json" in linked:
            raise AssertionError(f"Unexpected file access: {path} {mode}")
        return Manifest(package)

    with patch.object(Path, "lstat", lstat), patch.object(Path, "open", open_file), \
            patch.object(Path, "mkdir", side_effect=AssertionError), \
            patch("subprocess.Popen", side_effect=AssertionError), patch("os.system", side_effect=AssertionError):
        result = settings.profile(root)
        settings.recommend({}, result)
    if len(reads) > 1:
        raise AssertionError("Repeated manifest read")
    return result


class RegistryTests(unittest.TestCase):
    def test_t01_defaults_and_dimensions(self):
        state = settings.resolve({}, {})
        self.assertEqual(state["requested"], {
            "run.goal": "continuous", "autonomy.preset": "D", "merge.policy": "B",
            "schedule.preference": "auto", "workflow.intensity": "adaptive",
            "resource.preference": "balanced", "reporting.preference": "adaptive",
            "agents.mode": "auto", "innovation.preference": "adaptive", "verification.level": "auto",
            **{f"features.{name}": "auto" for name in FEATURES},
        })
        for name in ("requested", "effective", "sources", "reasons"):
            self.assertEqual(settings.catalog().keys(), state[name].keys())
        json.dumps(state)
        self.assertEqual(state["effective"]["reporting.preference"], "standard")
        self.assertEqual(state["capabilities"], [])
        self.assertEqual(state["effective"]["autonomy.preset"], "none")
        self.assertEqual(set(state["sources"].values()), {"default"})
        self.assertEqual(settings.resolve({"values": {"autonomy.preset": "B"}}, {"native_schedule": True})
                         ["schedule"]["effective"], "B")
        with self.assertRaises(ValueError):
            settings.change({}, "mode", "B")

    def test_t01_every_option_has_guidance_and_round_trips(self):
        fields = settings.catalog()
        small, complex_project = project(["index.html"]), project(["src-tauri", "migrations", "tests"])
        for key, field in fields.items():
            self.assertIn(field["default"], field["options"])
            self.assertIn("auto", field["options"])
            self.assertTrue(set(field["related"]) <= fields.keys())
            self.assertIn("auto_tuning", field)
            for name in ("label", "rollback", "lock_rule"):
                self.assertTrue(field[name].strip())
            for value, option in field["options"].items():
                with self.subTest(key=key, value=value):
                    for name in ("label", "when", "avoid", "cost"):
                        self.assertTrue(option[name].strip())
                    config = settings.change({}, key, value)
                    left, right = (advice(config, facts)[key] for facts in (small, complex_project))
                    self.assertEqual(left["current"], value)
                    self.assertEqual(left["effective"], settings.resolve(config, small)["effective"][key])
                    self.assertIn(left["recommended"], field["options"])
                    self.assertNotEqual(left["reason"], right["reason"])
                    self.assertIsInstance(left["requires_authorization"], bool)
                    if value != left["recommended"]:
                        self.assertEqual(left["alternative"]["value"], value)
                        self.assertTrue(left["alternative"]["cost"])
                    self.assertTrue(left["rollback"] and left["cost"] and left["evidence"] and left["scope"])
                    reset = settings.change(config, key, field["default"])
                    self.assertEqual(settings.resolve(reset, small)["effective"], settings.resolve({}, small)["effective"])
        fields["autonomy.preset"]["options"]["D"]["actions"].append("release")
        self.assertNotIn("release", settings.catalog()["autonomy.preset"]["options"]["D"]["actions"])

    def test_t01_static_profiles_and_contextual_recommendations(self):
        empty = project()
        self.assertEqual(empty["project_type"], "unknown")
        self.assertFalse(empty["has_git"] or empty["has_tests"])
        self.assertTrue(empty["unverified"])
        web = project([".git"], b'{"dependencies":{"react":"*"},"scripts":{"test":"DO NOT RUN"}}')
        self.assertEqual(web["project_type"], "web")
        self.assertTrue(web["has_git"] and web["has_tests"])
        self.assertNotIn("DO NOT RUN", json.dumps(web))
        desktop = project(package=b'{"dependencies":{"vue":"*"},"devDependencies":{"electron":"*"}}')
        self.assertEqual(desktop["project_type"], "desktop")
        self.assertNotEqual(web["verification_hint"], desktop["verification_hint"])
        self.assertEqual(advice({}, web)["resource.preference"]["recommended"], "economy")
        self.assertEqual(advice({}, desktop)["resource.preference"]["recommended"], "quality")
        for marker, kind in (("pyproject.toml", "tool"), ("SKILL.md", "skill"), ("benchmarks", "algorithm")):
            self.assertEqual(project([marker])["project_type"], kind)

    def test_t01_missing_linked_malformed_and_large_inputs(self):
        with patch.object(Path, "lstat", side_effect=FileNotFoundError):
            with self.assertRaises(ValueError):
                settings.profile(Path("missing"))
        for mode, attributes in ((stat.S_IFREG, 0), (stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=mode, st_file_attributes=attributes)):
                with self.assertRaises(ValueError):
                    settings.profile(Path("invalid"))
        linked = project(linked=[".git", "package.json"])
        self.assertFalse(linked["has_git"])
        self.assertEqual(linked["evidence"], [])
        for data in (b"invalid", b"\xff", b"[]", b" " * 65536 + b"{}", b"[" * 1500):
            self.assertGreater(len(project(package=data)["unverified"]), 1)

    def test_s01_s02_s03_s08_s09_preference_is_not_activation(self):
        for preference, native in product(("A", "B", "auto"), (True, False, None)):
            config = settings.change({}, "schedule.preference", preference)
            state = settings.resolve(config, {"native_schedule": native})
            expected = "A" if preference == "A" or native is False else "B" if native else "unknown"
            self.assertEqual(state["requested"]["schedule.preference"], preference)
            self.assertEqual(state["effective"]["schedule.preference"], expected)
            self.assertEqual(state["schedule"], {"effective": expected, "activation": "unknown"})
        manual = settings.change({}, "schedule.preference", "A")
        self.assertEqual(settings.resolve(manual, {"native_schedule": True, "schedule_activation": "enabled"})
                         ["schedule"], {"effective": "A", "activation": "enabled"})


class WorkflowTests(unittest.TestCase):
    TEAM = {"agents_available": True, "agent_benefit": True, "overlap": False, "grants": ["agents"]}

    def test_t05_lite_targeted_verification_does_not_force_team(self):
        config = settings.change({}, "agents.mode", "on")
        state = settings.resolve(config, self.TEAM | {"risk": "low"})
        self.assertEqual(state["effective"]["workflow.intensity"], "lite")
        self.assertEqual(state["effective"]["agents.mode"], "off")
        self.assertFalse(state["workflow"]["independent_required"])
        self.assertEqual(state["workflow"]["required_verification"], "L3")
        docs = settings.resolve({}, {"risk": "low", "docs_only": True})
        self.assertEqual(docs["workflow"]["required_verification"], "artifact")

    def test_t06_t23_batch_shared_scope_and_only_reuse_current_evidence(self):
        tasks = [{"id": i, "scope": s, "check": c, "evidence_valid": True} for i, s, c in (
            ("spacing", "page", "layout"), ("refactor", "backend", "layout"),
            ("copy", "page", "layout"), ("logic", "page", "behavior"))]
        facts = {"risk": "low", "tasks": tasks}
        plan = settings.resolve({}, facts)["workflow"]
        self.assertEqual(plan["batch"], ["spacing", "copy"])
        self.assertEqual(plan["deferred"], ["refactor", "logic"])
        self.assertTrue(plan["reuse_check"])
        tasks[2]["evidence_valid"] = False
        self.assertFalse(settings.resolve({}, facts)["workflow"]["reuse_check"])
        self.assertEqual(settings.resolve({}, facts | {"risk": "high"})["workflow"]["batch"], ["spacing"])

    def test_t07_risk_reassessment_preserves_required_checks(self):
        config = {"values": {"resource.preference": "economy", "verification.level": "L3"}}
        for extra, intensity, level in (({}, "lite", "L3"), ({"data_compatibility": True}, "strict", "L4"),
                                        ({}, "lite", "L3"), ({"risk": "normal"}, "standard", "L3"),
                                        ({"important": True}, "strict", "L4"), ({"min_verification": "L4"}, "lite", "L4")):
            state = settings.resolve(config, {"risk": "low"} | extra)
            self.assertEqual(state["effective"]["workflow.intensity"], intensity)
            self.assertEqual(state["workflow"]["required_verification"], level)
        locked = settings.change(config, "workflow.intensity", "lite", lock=True)
        locked = settings.change(locked, "verification.level", "L3", lock=True)
        state = settings.resolve(locked, {"risk": "high"})
        self.assertEqual(sum(msg.startswith("Locked") for msg in state["workflow"]["blockers"]), 2)
        self.assertEqual(state["workflow"]["required_verification"], "L4")
        self.assertEqual(state["effective"]["workflow.intensity"], "lite")

    def test_t11_team_requires_permission_benefit_and_verified_isolation(self):
        self.assertEqual(settings.resolve({}, self.TEAM)["effective"]["agents.mode"], "on")
        for missing in self.TEAM:
            facts = {key: value for key, value in self.TEAM.items() if key != missing}
            with self.subTest(missing=missing):
                self.assertEqual(settings.resolve({}, facts)["effective"]["agents.mode"], "off")
        unconfirmed = self.TEAM.copy()
        del unconfirmed["overlap"]
        self.assertIn("overlap", settings.resolve({}, unconfirmed)["reasons"]["agents.mode"])
        for extra in ({"blocked_actions": ["agents"]}, {"overlap": True}, {"agent_benefit": False}):
            self.assertEqual(settings.resolve({}, self.TEAM | extra)["effective"]["agents.mode"], "off")
        config = settings.change({}, "agents.mode", "off")
        self.assertEqual(settings.resolve(config, self.TEAM)["effective"]["agents.mode"], "off")

    def test_t05_t09_t13_switches_are_demand_driven_and_not_grants(self):
        permissions = {"grants": ["workspace", "external_research", "browser_verification"],
                       "available_features": list(FEATURES)}
        basic = settings.resolve({}, permissions | {"risk": "low"})
        for name in FEATURES:
            key = f"features.{name}"
            with self.subTest(name=name):
                self.assertEqual(set(settings.catalog()[key]["options"]), {"auto", "on", "off"})
                self.assertEqual(basic["effective"][key], "off")
                needed = permissions | {"needed_features": [name]}
                self.assertEqual(settings.resolve({}, needed)["effective"][key], "on")
                self.assertEqual(advice({}, needed)[key]["recommended"], "on")
                on = settings.change({}, key, "on")
                self.assertEqual(settings.resolve(on, permissions)["effective"][key], "on")
                denied = permissions | {"blocked_actions": [name]}
                self.assertEqual(settings.resolve(on, denied)["effective"][key], "off")
                off = settings.change({}, key, "off", lock=True)
                state = settings.resolve(off, needed | {"required_features": [name], "explicit": {key: "on"}})
                self.assertEqual(state["effective"][key], "off")
                self.assertIn(name, state["workflow"]["pending_features"])
                self.assertEqual(advice(off, {"required_features": [name]})[key]["notice"], "suggest")
                self.assertTrue(state["workflow"]["blockers"])
        for name in ("external_research", "prototypes", "independent_acceptance", "browser_verification"):
            key = f"features.{name}"
            on = settings.change({}, key, "on")
            self.assertEqual(settings.resolve(on, {"grants": permissions["grants"]})["effective"][key], "off")
            if name != "independent_acceptance":
                self.assertEqual(settings.resolve(on, {"available_features": [name]})["effective"][key], "off")
                self.assertTrue(advice(on, {"available_features": [name]})[key]["requires_authorization"])

    def test_t09_t12_t13_mandatory_routes_never_count_as_results(self):
        for context, name in (({"direction_change": True}, "adversarial_review"),
                              ({"ui_change": True}, "browser_verification"),
                              ({"risk": "high"}, "independent_acceptance")):
            off = settings.change({}, f"features.{name}", "off")
            state = settings.resolve(off, context)
            self.assertTrue(state["workflow"]["blockers"])
            self.assertIn(name, state["workflow"]["pending_features"])
        self.assertEqual(settings.resolve({}, {"repeated_failures": True})["effective"]["features.retrospective"], "on")
        state = settings.resolve({}, {"required_features": ["independent_acceptance"]})
        self.assertEqual(state["workflow"]["required_verification"], "L4")
        self.assertEqual(state["effective"]["features.independent_acceptance"], "off")


class ChangeTests(unittest.TestCase):
    def test_t16_precedence_immutability_and_explicit_unlock(self):
        key = "reporting.preference"
        config = settings.change({}, key, "milestone")
        facts = {"temporary": {key: "silent"}, "explicit": {key: "verbose"}}
        original = deepcopy((config, facts))
        self.assertEqual(settings.resolve(config, facts)["sources"][key], "explicit")
        self.assertEqual(settings.resolve(config, facts)["effective"][key], "verbose")
        self.assertEqual(settings.resolve(config, {"temporary": facts["temporary"]})["effective"][key], "silent")
        self.assertEqual(settings.resolve(config, {})["effective"][key], "milestone")
        locked = settings.change(config, key, "milestone", lock=True)
        result = settings.resolve(locked, facts)
        self.assertEqual(len(result["ignored"]), 2)
        self.assertEqual(result["effective"][key], "milestone")
        self.assertTrue(advice(locked, facts)[key]["locked"])
        with self.assertRaises(ValueError):
            settings.change(locked, key, "verbose")
        unlocked = settings.change(locked, key, "standard", unlock=True)
        self.assertEqual(unlocked, {"values": {key: "standard"}, "locks": []})
        self.assertEqual(locked, {"values": {key: "milestone"}, "locks": [key]})
        self.assertEqual((config, facts), original)

    def test_t16_evidence_notification_no_oscillation_or_authority_expansion(self):
        key = "resource.preference"
        for tasks in ([], ["a"], ["a", "a"], ["a", " a "]):
            self.assertFalse(advice({}, {"waste_tasks": tasks, "risk": "low"})[key]["auto"])
        facts = {"waste_tasks": ["a", "b"]}
        row = advice({}, facts)[key]
        self.assertEqual((row["scope"], row["auto"], row["notice"]), ("project", True, "report"))
        self.assertIn("a, b", row["reason"])
        tuned = settings.change({}, key, row["recommended"], auto=True, reason=row["reason"])
        self.assertEqual(tuned["values"][key], "economy")
        self.assertFalse(advice(tuned, facts)[key]["auto"])
        self.assertFalse(advice({}, facts | {"risk": "high"})[key]["auto"])
        self.assertFalse(advice({}, facts | {"temporary": {key: "balanced"}})[key]["auto"])
        rollback = advice(tuned, facts | {"tuning_regressed": True})[key]
        self.assertEqual(rollback["recommended"], row["current"])
        self.assertFalse(rollback["auto"])
        self.assertEqual(rollback["notice"], "report")
        self.assertEqual(rollback["scope"], "project")
        locked = settings.change({}, key, "balanced", lock=True)
        self.assertFalse(advice(locked, facts)[key]["auto"])
        for config, target, value, why in (({}, key, "economy", " "), (locked, key, "economy", "waste"),
                (tuned, key, "balanced", "undo"), ({}, key, "speed", "faster"),
                ({}, "schedule.preference", "B", "native"), ({}, "autonomy.preset", "E", "delivery"),
                ({}, "merge.policy", "C", "speed"), ({}, "verification.level", "L3", "cheap"),
                ({}, "features.external_research", "on", "new tools")):
            with self.assertRaises(ValueError):
                settings.change(config, target, value, auto=True, reason=why)

    def test_invalid_input_raises_value_error(self):
        for config in (None, [], {"grants": ["merge"]}, {"values": []}, {"locks": "x"}, {"locks": ["nope"]},
                       {"locks": ["run.goal"] * 2}, {"values": {"run.goal": []}}, {"values": {"x": "y"}}):
            with self.assertRaises(ValueError):
                settings.resolve(config, {})
        for facts in ([], None, {"risk": "tiny"}, {"grants": "merge"}, {"grants": [1]}, {"native_schedule": 1},
                      {"temporary": {"autonomy.preset": "C"}}, {"explicit": []}, {"checks_passed": "false"},
                      {"effects": {"merge": "none"}}, {"effects": {"push": ["other"]}}, {"overlap": 0},
                      {"custom_actions": ["unknown"]}, {"ui_change": True, "docs_only": True},
                      {"tasks": [{}]}, {"required_features": ["unknown"]}, {"docs_only": True, "change_kind": "mixed"}):
            with self.subTest(facts=facts), self.assertRaises(ValueError):
                settings.merge_check({}, facts)
        for flags in ({"lock": 1}, {"unlock": True, "lock": True}, {"auto": True, "unlock": True}, {"reason": 42}):
            with self.assertRaises(ValueError):
                settings.change({}, "resource.preference", "economy", **flags)


def clean_diff(**overrides):
    return {"risk": "low", "grants": ["merge"], "effects": {"merge": []}, "scope_clear": True,
            "reversible": True, "dependencies_clear": True, "reviews_passed": True,
            "checks_passed": True, "verified_level": "L3", "change_kind": "mechanical"} | overrides


class AdmissionTests(unittest.TestCase):
    def test_t04_t20_presets_are_cumulative_but_grants_are_not(self):
        actions = ["workspace", "local", "push", "pr", "issues", "merge", "release", "deploy"]
        all_facts = {"grants": actions, "effects": {action: [] for action in actions}}
        for preset, limit in zip(("A", "B", "C1", "C2", "C3", "D", "E"), (1, 2, 3, 4, 5, 6, 8)):
            config = settings.change({}, "autonomy.preset", preset)
            self.assertEqual(settings.resolve(config, all_facts)["capabilities"], actions[:limit])
            self.assertEqual(settings.resolve(config, {})["capabilities"], [])
            one = all_facts | {"grants": [actions[limit - 1]]}
            self.assertEqual(settings.resolve(config, one)["capabilities"], one["grants"])
        limited = settings.change({}, "autonomy.preset", "custom")
        self.assertEqual(settings.resolve(limited, all_facts)["capabilities"], [])
        self.assertEqual(settings.resolve(limited, all_facts | {"custom_actions": ["local"]})["capabilities"], ["local"])
        self.assertEqual(settings.resolve({}, {"grants": ["local"]})["effective"]["autonomy.preset"], "B")

    def test_t16_custom_ceiling_round_trips_without_persisting_grants(self):
        actions = ["workspace", "local", "issues"]
        config = settings.change({}, "autonomy.preset", "custom", custom_actions=actions)
        actions.append("merge")
        updated = settings.change(config, "reporting.preference", "silent")
        self.assertIsNot(updated["custom_actions"], config["custom_actions"])
        restored = json.loads(json.dumps(updated))
        self.assertEqual(restored["custom_actions"], ["workspace", "local", "issues"])
        self.assertEqual(settings.resolve(restored, {})["capabilities"], [])
        facts = {"grants": ["workspace", "local", "issues", "push"], "effects": {"push": [], "issues": []}}
        self.assertEqual(settings.resolve(restored, facts)["capabilities"], restored["custom_actions"])
        restricted = facts | {"blocked_actions": ["local"], "effects": {"issues": ["notify"]}}
        self.assertEqual(settings.resolve(restored, restricted)["capabilities"], ["workspace"])

    def test_t16_locked_custom_ceiling_can_only_narrow_at_runtime(self):
        key = "autonomy.preset"
        config = settings.change({}, key, "custom", custom_actions=["workspace", "local"])
        locked = settings.change(config, key, "custom", lock=True)
        facts = clean_diff(grants=["workspace", "local", "merge"], custom_actions=["local", "merge"],
                           temporary={key: "D"}, explicit={key: "E"})
        original = deepcopy((locked, facts))
        self.assertEqual(settings.resolve(locked, facts)["capabilities"], ["local"])
        self.assertFalse(settings.merge_check(locked, facts)["allowed"])
        self.assertEqual(settings.resolve(locked, {"grants": ["workspace", "local"]})["capabilities"],
                         ["workspace", "local"])
        with self.assertRaises(ValueError):
            settings.change(locked, key, "custom", custom_actions=["merge"])
        unlocked = settings.change(locked, key, "custom", unlock=True)
        self.assertEqual(unlocked["custom_actions"], ["workspace", "local"])
        changed = settings.change(unlocked, key, "custom", custom_actions=["merge"])
        self.assertTrue(settings.merge_check(changed, clean_diff())["allowed"])
        self.assertNotIn("custom_actions", settings.change(changed, key, "B"))
        self.assertEqual((locked, facts), original)

    def test_t16_legacy_and_empty_custom_ceilings(self):
        key = "autonomy.preset"
        legacy = {"values": {key: "custom"}, "locks": []}
        facts = {"custom_actions": ["local"], "grants": ["local"]}
        self.assertEqual(settings.resolve(legacy, facts)["capabilities"], ["local"])
        self.assertEqual(settings.resolve(legacy | {"locks": [key]}, facts)["capabilities"], [])
        locked = settings.change(legacy, key, "custom", lock=True, custom_actions=[])
        self.assertEqual(locked["custom_actions"], [])
        self.assertEqual(settings.resolve(locked, facts)["capabilities"], [])

    def test_invalid_custom_actions_on_write_and_reload(self):
        key = "autonomy.preset"
        for invalid in ("local", {"local": True}, [""], [1], ["local", "unknown"]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                settings.change({}, key, "custom", custom_actions=invalid)
            with self.subTest(saved=invalid), self.assertRaises(ValueError):
                settings.resolve({"values": {key: "custom"}, "custom_actions": invalid}, {})
        for target, value in ((key, "B"), ("merge.policy", "custom")):
            with self.subTest(target=target), self.assertRaises(ValueError):
                settings.change({}, target, value, custom_actions=["local"])

    def test_t18_fail_closed_when_any_required_evidence_is_missing(self):
        self.assertEqual(settings.merge_check({}, clean_diff()), {"allowed": True, "reasons": []})
        for key in clean_diff():
            facts = clean_diff()
            del facts[key]
            result = settings.merge_check({}, facts)
            with self.subTest(missing=key):
                self.assertFalse(result["allowed"])
                self.assertTrue(result["reasons"])
        for overrides in ({"approval": "pending"}, {"approval": "rejected"}, {"behavior_changed": True},
                          {"blocked_actions": ["merge"]}, {"data_compatibility": True}, {"checks_passed": False}):
            self.assertFalse(settings.merge_check({}, clean_diff(**overrides))["allowed"])
        for preset in ("A", "B", "C1", "C2", "C3"):
            self.assertFalse(settings.merge_check(settings.change({}, "autonomy.preset", preset), clean_diff())["allowed"])

    def test_t18_policy_approval_diff_and_pending_dependency_matrix(self):
        for policy, kind, approved, clear in product(("A", "B", "C"), ("mechanical", "feature", "mixed"),
                                                     (False, True), (False, True)):
            config = settings.change({}, "merge.policy", policy)
            facts = clean_diff(change_kind=kind, dependencies_clear=clear,
                               approval="approved" if approved else "not_required")
            expected = clear and (approved if policy == "A" else
                                  kind == "mechanical" or policy == "C" and kind == "feature" and approved)
            with self.subTest(policy=policy, kind=kind, approved=approved, clear=clear):
                self.assertEqual(settings.merge_check(config, facts)["allowed"], expected)
        config = settings.change({}, "merge.policy", "C")
        feature = clean_diff(change_kind="feature", grants=["merge", "feature_merge"], risk="normal")
        self.assertTrue(settings.merge_check(config, feature)["allowed"])
        self.assertFalse(settings.merge_check(config, feature | {"blocked_actions": ["feature_merge"]})["allowed"])
        self.assertFalse(settings.merge_check(config, feature | {"risk": "high", "verified_level": "L4"})["allowed"])
        custom = settings.change({}, "merge.policy", "custom")
        self.assertFalse(settings.merge_check(custom, clean_diff())["allowed"])
        self.assertTrue(settings.merge_check(custom, clean_diff(custom_merge_ok=True))["allowed"])
        self.assertFalse(settings.merge_check(custom, clean_diff(custom_merge_ok=True, reviews_passed=False))["allowed"])

    def test_t12_t13_browser_and_independent_results_not_inferred_from_availability(self):
        manual = settings.change({}, "merge.policy", "A")
        facts = clean_diff(approval="approved", risk="high", ui_change=True,
                           grants=["merge", "browser_verification"],
                           available_features=["independent_acceptance", "browser_verification"])
        self.assertFalse(settings.merge_check(manual, facts)["allowed"])
        facts["verified_level"] = "L4"
        self.assertFalse(settings.merge_check(manual, facts)["allowed"])
        facts["verified_features"] = ["browser_verification"]
        self.assertTrue(settings.merge_check(manual, facts)["allowed"])
        facts["verified_level"] = "L3"
        off = settings.change(manual, "features.independent_acceptance", "off")
        self.assertFalse(settings.merge_check(off, facts)["allowed"])

    def test_t16_t18_no_policy_bypasses_missing_risk_or_project_gates(self):
        facts = clean_diff(approval="approved", custom_merge_ok=True)
        for policy in ("A", "B", "C", "custom"):
            config = settings.change({}, "merge.policy", policy)
            for key in ("risk", "verified_level", "dependencies_clear", "reviews_passed", "effects"):
                incomplete = facts.copy()
                del incomplete[key]
                with self.subTest(policy=policy, missing=key):
                    self.assertFalse(settings.merge_check(config, incomplete)["allowed"])
            locked = settings.change(config, "workflow.intensity", "lite", lock=True)
            self.assertFalse(settings.merge_check(locked, facts | {"risk": "high", "verified_level": "L4"})["allowed"])

    def test_t20_unknown_or_ungranted_side_effects_preserve_local_work(self):
        for effects in (None, ["deploy"], ["notify"], ["cost"], ["release"], ["cost", "notify"]):
            facts = clean_diff(grants=["local", "push", "merge"], effects={"push": effects, "merge": effects},
                               remote_needed=True)
            before = deepcopy(facts)
            state = settings.resolve({}, facts)
            self.assertEqual(state["capabilities"], ["local"])
            self.assertEqual(state["requested"]["autonomy.preset"], "D")
            self.assertTrue(advice({}, facts)["autonomy.preset"]["requires_authorization"])
            result = settings.merge_check({}, facts)
            self.assertFalse(result["allowed"])
            for effect in effects or ["unknown"]:
                self.assertIn(effect, " ".join(result["reasons"]))
            self.assertEqual(before, facts)
        facts = clean_diff(grants=["merge", "notify"], effects={"merge": ["notify"]})
        self.assertTrue(settings.merge_check({}, facts)["allowed"])
        self.assertFalse(settings.merge_check({}, facts | {"blocked_actions": ["notify"]})["allowed"])


if __name__ == "__main__":
    unittest.main()
