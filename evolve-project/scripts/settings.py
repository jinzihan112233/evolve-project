"""Read-only project hints and pure settings policy. No command or persistence layer.

Supply live facts separately from project files. Grants are independent, scoped to
this target and revision; a preset, marker or recommendation never creates one.
For external actions, effects[action] must be a checked list ([] means none).
Missing or null means unknown. Recheck facts before acting on any decision.

Feature facts use short names, e.g. 'browser_verification'. needed_features
requests useful work, available_features attests a suitable permitted path
(including isolation for prototypes), required_features adds hard gates and
verified_features records valid results for this revision. A route is not proof.
Caller-supplied explicit/temporary settings are scoped choices, never grants.
"""

import json
import os
import re
import stat
from copy import deepcopy
from itertools import islice
from pathlib import Path


# Each tier adds to the ceiling, not to the user's grants.
_TIERS = {
    "A": ("workspace",), "B": ("local",), "C1": ("push",), "C2": ("pr",),
    "C3": ("issues",), "D": ("merge",), "E": ("release", "deploy"),
}
_ACTIONS = [action for tier in _TIERS.values() for action in tier]
_EFFECTS = {"deploy", "release", "notify", "cost"}
_INTENSITIES = ("lite", "standard", "strict")
_LEVELS = ("artifact", "L3", "L4")


def _option(label, when, avoid, cost):
    return {"label": label, "when": when, "avoid": avoid, "cost": cost}


def _field(label, default, related, options, *, tuning=None):
    if default != "auto":
        options["auto"] = _option(
            "Automatic", f"Follow the {default} default for {label.lower()}.",
            "Use an explicit choice for a fixed requirement.", options[default]["cost"])
    return {
        "label": label, "default": default, "options": options, "related": related,
        "auto_tuning": tuning or {},
        "lock_rule": "Unlock explicitly before changing this preference. Safety gates still apply.",
        "rollback": f"Restore the previous value or remove the override (default: {default}).",
    }


def _switch(label, when, avoid, cost, *, capability=False, grant=None):
    field = _field(label, "auto", ["workflow.intensity", "verification.level"], {
        "auto": _option("On demand", when, avoid, cost),
        "on": _option("Request when eligible", when, avoid, cost),
        "off": _option("Disabled", "Skip optional work.", "Cannot waive a mandatory check.",
                       "Required evidence must still be supplied or acceptance remains blocked."),
    })
    field.update(requires_capability=capability, grant=grant)
    return field


_CATALOG = {
    "run.goal": _field("Run goal", "continuous", ["schedule.preference"], {
        "single": _option("One round", "Check a single change.", "Long dependency chains.", "One pass; follow-up is manual."),
        "fixed": _option("Fixed rounds", "Apply a supplied round cap.", "No explicit cap.", "May stop mid-milestone."),
        "milestone": _option("Milestone", "Deliver a named outcome.", "Unclear finish line.", "Needs an acceptance target."),
        "continuous": _option("Continuous", "Reassess value at each milestone.", "One-off instructions.", "Variable effort within hard limits; no scheduled wake."),
    }),
    "autonomy.preset": _field("Autonomy ceiling", "D", ["merge.policy"], {
        "A": _option("Workspace only", "Edit specified files without Git.", "Versioned checkpoints.", "Manual version control."),
        "B": _option("Local development", "Use local Git, branches and worktrees.", "Workspace-only requests.", "Local history and disk use."),
        "C1": _option("Remote sync", "Push a designated development branch.", "Unverified remote effects.", "Remote write and possible CI."),
        "C2": _option("Pull requests", "Open and update review requests.", "Private local experiments.", "Review traffic and CI."),
        "C3": _option("Project management", "Maintain issues, labels and milestones.", "Code-only tasks.", "Shared tracker changes."),
        "D": _option("Integration", "Integrate only through the merge gate.", "Development-only mandates.", "Mainline and downstream impact."),
        "E": _option("Delivery", "Release or deploy under separate grants.", "No recovery plan.", "Distribution or production exposure."),
        "custom": _option("Custom ceiling", "Limit work to custom_actions.", "No reviewed allowlist.", "Maintain an explicit action list."),
    }),
    "merge.policy": _field("Mainline merge policy", "B", ["autonomy.preset", "verification.level"], {
        "A": _option("Approval required", "Get approval for each exact diff.", "Unattended integration.", "Wait for a decision."),
        "B": _option("Low-risk maintenance", "Only reversible mechanical changes.", "Mixed or behavioral changes.", "Features stay on the development line."),
        "C": _option("Authorized features", "Also admit authorized ordinary features.", "High-risk or mixed changes.", "Wider regression exposure."),
        "custom": _option("Custom gate", "Apply a verified additional project rule.", "No rule result.", "Maintain and recheck the rule."),
    }),
    "schedule.preference": _field("Continuation method", "auto", ["run.goal"], {
        "auto": _option("Host-aware", "Prefer B only on confirmed support.", "Manual-only mandates.", "Requires a capability check."),
        "A": _option("Manual", "Resume on request only.", "Recurring delegation.", "User initiates each run; verify any old plan separately."),
        "B": _option("Host-native plus manual", "Use a capable host; activation is separate.", "Unknown host state.", "Scheduling needs explicit terms and readback."),
    }),
    "workflow.intensity": _field("Workflow intensity", "adaptive", ["verification.level", "agents.mode"], {
        "lite": _option("Lite", "Group related small edits and check the affected path.", "Compatibility or broad changes.", "Limited review breadth."),
        "standard": _option("Standard", "Specify ordinary behavior before implementation.", "Trivial copy fixes.", "Short spec and regression checks."),
        "strict": _option("Strict", "Protect stored data or important changes.", "Isolated reversible polish.", "Isolation, review and broader regression checks."),
        "adaptive": _option("Adaptive", "Use the least sufficient process for current risk.", "Fixed process mandates.", "Reassess when evidence changes."),
    }),
    "resource.preference": _field("Resource preference", "balanced", ["workflow.intensity"], {
        "economy": _option("Economy", "Reuse valid checks and reduce optional work.", "Skipping required evidence.", "Less optional exploration."),
        "balanced": _option("Balanced", "Trade off time and breadth within budget.", "A single overriding priority.", "Moderate optional work."),
        "speed": _option("Speed", "Prioritize short feedback loops.", "Overlapping parallel work.", "May consume more concurrent resources."),
        "quality": _option("Quality", "Compare alternatives and probe regressions.", "Tiny changes or tight budgets.", "More time within existing limits."),
    }, tuning={"balanced": "economy", "auto": "economy"}),
    "reporting.preference": _field("Progress reporting", "adaptive", ["workflow.intensity"], {
        "silent": _option("Silent", "Minimize routine updates.", "Close supervision.", "Less visibility; blockers still surface."),
        "milestone": _option("Milestones", "Report completed outcomes.", "Rapid decision loops.", "Long gaps between reports."),
        "standard": _option("Standard", "Share phases, decisions and blockers.", "Detailed troubleshooting.", "Periodic interruptions."),
        "verbose": _option("Verbose", "Explain investigation and trade-offs.", "Routine background work.", "More reading and context."),
        "adaptive": _option("Adaptive", "Start at standard and flag material risk.", "Fixed reporting cadence.", "Variable update frequency."),
    }),
    "agents.mode": _field("Temporary teams", "auto", ["workflow.intensity", "resource.preference"], {
        "auto": _option("Dynamic", "Use authorized, useful independent work only.", "A fixed single writer.", "Check isolation and integration."),
        "on": _option("Enabled when eligible", "Request beneficial isolated assistance.", "Shared writes or simple edits.", "Coordination and integration checks."),
        "off": _option("Single agent", "Keep local work serial.", "Assuming self-review is independent.", "Independent acceptance may remain pending."),
    }),
    "innovation.preference": _field("Innovation preference", "adaptive", ["run.goal", "resource.preference"], {
        "adaptive": _option("Adaptive", "Favor exploration when ordinary work allows it.", "Fixed product scope.", "Revisit scope and risk."),
        "focused": _option("Focused", "Protect a narrow request or compatibility.", "Open-ended discovery.", "May miss new opportunities."),
        "explore": _option("Explore", "Test an original falsifiable idea in isolation.", "Unapproved product pivots.", "Experiments may deliver no feature."),
    }),
    "verification.level": _field("Verification requirement", "auto", ["workflow.intensity", "merge.policy"], {
        "auto": _option("Risk-based", "Check artifacts for docs, L3 for behavior, L4 for important work.", "Stricter project requirements.", "Depends on required evidence."),
        "L3": _option("Actual use", "Run the real entry point and check the result.", "Replacing independent acceptance.", "A working runtime and inputs."),
        "L4": _option("Independent acceptance", "Use independent black-box, negative and regression cases.", "Calling self-review independent.", "Independent checks and isolation."),
    }),
    "features.external_research": _switch(
        "External research", "Check an unresolved question against public sources.",
        "Private inputs or a question answered locally.", "External queries and source review.",
        capability=True, grant="external_research"),
    "features.prototypes": _switch(
        "Isolated prototypes", "Test a material uncertainty before committing to a design.",
        "Known local fixes or unisolated experiments.", "Disposable implementation and comparison.",
        capability=True, grant="workspace"),
    "features.adversarial_review": _switch(
        "Adversarial review", "Challenge direction-changing decisions and compare alternatives.",
        "Routine polish or claiming self-challenge is independent.", "Time to seek counterexamples."),
    "features.independent_acceptance": _switch(
        "Independent acceptance", "Check important changes against independent black-box cases.",
        "Reusing author self-tests as independent evidence.", "A separate verifier and regression cases.",
        capability=True),
    "features.browser_verification": _switch(
        "Browser verification", "Exercise a changed web flow, failures and relevant viewports.",
        "Non-UI work or treating a build as a browser test.", "Browser access and test data.",
        capability=True, grant="browser_verification"),
    "features.retrospective": _switch(
        "Retrospective", "Reassess a milestone or repeated failure using recorded evidence.",
        "A full review after every trivial edit.", "Time to compare outcomes and revise the approach."),
}
_FEATURES = {k.removeprefix("features."): v for k, v in _CATALOG.items() if k.startswith("features.")}
for _tier, _added in _TIERS.items():
    _CATALOG["autonomy.preset"]["options"][_tier]["actions"] = _ACTIONS[:_ACTIONS.index(_added[-1]) + 1]


def catalog() -> dict:
    """Return a detached, JSON-compatible registry keyed by qualified setting name."""
    return deepcopy(_CATALOG)


_MARKERS = (
    ".git", ".github", "README.md", "AGENTS.md", "SKILL.md", "tests", "test", "examples",
    "package.json", "index.html", "next.config.js", "vite.config.ts", "src-tauri", "electron",
    "benchmarks", "apps", "packages", "migrations",
)
_TOOL_MARKERS = (
    "pyproject.toml", "setup.py", "requirements.txt", "main.py", "__main__.py", "cli.py", "Cargo.toml", "go.mod",
    "Makefile", "CMakeLists.txt",
)
_HINTS = {
    "desktop": "Check launch, a core action, saved output and restart on the target platform.",
    "web": "Exercise a real page, error states and representative viewport sizes.",
    "tool": "Compare real inputs, invalid inputs and existing output in isolation.",
    "skill": "Check actual triggering and non-triggering examples in isolation.",
    "algorithm": "Compare independent examples and a fixed benchmark.",
    "unknown": "Identify a representative entry point and observable result first.",
}


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _entry_hints(root):
    """Shallow, bounded reads for a small project without a package manifest."""
    entries = []
    tests = False
    try:
        with os.scandir(root) as listing:
            for f in islice(listing, 256):
                if not f.is_file(follow_symlinks=False):
                    continue
                if re.search(r"(?:^test[_.]|[_.]test\.|_test\.)", f.name):
                    tests = True
                elif f.name.endswith('.py'):
                    entries.append(f.name)
    except OSError:
        return [], False
    hints = []
    for name in sorted(entries, key=lambda n: (n not in ('app.py','main.py','cli.py'), n))[:8]:
        path = root / name
        try:
            if _linked(path.lstat()):
                continue
            with path.open('rb') as f:
                blob = f.read(8192)
        except OSError:
            continue
        imports = re.findall(rb'(?m)^(?:from|import) +(tkinter|PySide[26]|PyQt[56]|wx|argparse|click|typer)\b', blob)
        hints.extend(i.decode('ascii') for i in imports)
    return sorted(set(hints)), tests


def profile(root: Path) -> dict:
    """Inspect shallow root markers, bounded Python import hints and up to 64 KiB of package.json.

    No recursive search, parent discovery, Git or product commands. Hints never
    assert task risk, a clean worktree, host capabilities or successful checks.
    """
    if not isinstance(root, Path):
        raise ValueError("root must be a directory Path")
    try:
        info = root.lstat()
    except OSError as exc:
        raise ValueError("Cannot inspect project root") from exc
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("Expected a non-linked project directory")

    evidence, unverified = [], ["Working tree, runtime, permissions and test results were not checked."]
    package = {}
    for name in _MARKERS + _TOOL_MARKERS:
        path = root / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            unverified.append(f"Cannot inspect {name}.")
            continue
        if _linked(info) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            unverified.append(f"Skipped linked or special marker: {name}.")
            continue
        evidence.append(name)
        if name == "package.json" and stat.S_ISREG(info.st_mode):
            try:
                with path.open("rb") as stream:
                    raw = stream.read(65537)
                data = json.loads(raw.decode("utf-8-sig")) if len(raw) <= 65536 else None
                if not isinstance(data, dict):
                    raise ValueError
                package = data
            except (OSError, ValueError, RecursionError):
                unverified.append("Unreadable, invalid or oversized package.json; dependencies not inferred.")

    markers = set(evidence)
    deps = {dep for section in ("dependencies", "devDependencies")
            if isinstance(package.get(section), dict) for dep in package[section]}
    frameworks = deps & {"electron", "@tauri-apps/api", "react", "vue", "next", "svelte", "vite", "@angular/core"}
    evidence.extend(sorted(frameworks))
    hints, loose_tests = _entry_hints(root)
    evidence.extend('python:'+hint for hint in hints)
    if loose_tests:
        evidence.append('root test file')
    gui = set(hints) - {'argparse','click','typer'}
    if gui or markers & {"src-tauri", "electron"} or frameworks & {"electron", "@tauri-apps/api"}:
        kind = "desktop"
    elif "SKILL.md" in markers:
        kind = "skill"
    elif frameworks or markers & {"index.html", "next.config.js", "vite.config.ts"}:
        kind = "web"
    elif "benchmarks" in markers:
        kind = "algorithm"
    elif hints or "package.json" in markers or not markers.isdisjoint(_TOOL_MARKERS):
        kind = "tool"
    else:
        kind = "unknown"
    scripts = package.get("scripts")
    if isinstance(scripts, dict) and isinstance(scripts.get("test"), str) and scripts["test"].strip():
        evidence.append("package.json:scripts.test")
    if package.get("workspaces"):
        evidence.append("package.json:workspaces")
    if markers & {"migrations", "apps", "packages"} or package.get("workspaces") or kind == "desktop":
        complexity = "complex"
    elif kind == "unknown":
        complexity = "unknown"
    else:
        complexity = "small" if len(markers - {".git", "README.md"}) <= 2 else "normal"
    return {
        "project_type": kind, "complexity": complexity, "evidence": evidence,
        "has_git": ".git" in markers, "has_tests": bool(loose_tests or markers & {"tests", "test"} or "package.json:scripts.test" in evidence),
        "verification_hint": _HINTS[kind], "unverified": unverified,
    }


def _strings(value, name):
    if not isinstance(value, list) or any(not isinstance(s, str) or not s.strip() for s in value):
        raise ValueError(f"{name} must be a list of nonempty strings")
    return value


def _values(values):
    if not isinstance(values, dict):
        raise ValueError("Expected a dictionary of qualified setting names")
    for key, value in values.items():
        if key not in _CATALOG or not isinstance(value, str) or value not in _CATALOG[key]["options"]:
            raise ValueError(f"Invalid setting or option: {key}={value!r}")
    return values.copy()


def _custom_actions(value):
    actions = _strings(value, "custom_actions")
    if not set(actions).issubset(_ACTIONS):
        raise ValueError("Unknown action in custom_actions")
    return actions.copy()


def _config(config):
    if not isinstance(config, dict) or config.keys() - {"values", "locks", "custom_actions"}:
        raise ValueError("Configuration accepts only values, locks and custom_actions")
    locks = _strings(config.get("locks", []), "locks")
    if len(set(locks)) != len(locks) or set(locks) - _CATALOG.keys():
        raise ValueError("Unknown or duplicate lock")
    values = _values(config.get("values", {}))
    actions = None
    if "custom_actions" in config:
        if values.get("autonomy.preset") != "custom":
            raise ValueError("custom_actions requires autonomy.preset=custom")
        actions = _custom_actions(config["custom_actions"])
    return values, locks.copy(), actions


def change(config: dict, key: str, value: str, *, lock=False, unlock=False, auto=False, reason='',
           custom_actions=None) -> dict:
    """Return a new sparse config. To unlock only, pass the current value.

    For autonomy.preset=custom, supply a list of action names, never grants.
    None preserves the saved list; [] clears it. Leaving custom drops the list.

    For a durable tune the caller attests cross-task evidence via reason and
    journals the recommendation, old state and outcome. Only a one-way reduction
    of optional work is tunable; undo explicitly from the saved previous value.
    """
    values, locks, saved_actions = _config(config)
    if not isinstance(key, str) or not isinstance(reason, str) or not all(
            isinstance(flag, bool) for flag in (lock, unlock, auto)):
        raise ValueError("Expected string key and reason, and boolean flags")
    _values({key: value})
    if sum((lock, unlock, auto)) > 1:
        raise ValueError("lock, unlock and auto are mutually exclusive")
    if key in locks:
        if not unlock:
            raise ValueError(f"{key} is locked; unlock it explicitly")
        locks.remove(key)
    field = _CATALOG[key]
    previous = values.get(key, field["default"])
    if auto and (not reason.strip() or field["auto_tuning"].get(previous) != value):
        raise ValueError("Automatic change requires an eligible transition and cross-task evidence")
    if custom_actions is not None:
        if key != "autonomy.preset" or value != "custom":
            raise ValueError("custom_actions requires autonomy.preset=custom")
        saved_actions = _custom_actions(custom_actions)
    if lock:
        locks.append(key)
    values[key] = value
    result = {"values": values, "locks": locks}
    if values.get("autonomy.preset") == "custom" and saved_actions is not None:
        result["custom_actions"] = saved_actions
    return result


_CHOICES = {
    "risk": ("low", "normal", "high"),
    "schedule_activation": ("unknown", "unconfigured", "pending", "enabled", "paused", "disabled"),
    "change_kind": ("mechanical", "feature", "mixed", "other"),
    "approval": ("pending", "approved", "rejected", "not_required"),
    "verified_level": _LEVELS,
    "min_verification": ("L3", "L4"),
    "project_type": tuple(_HINTS), "complexity": ("small", "normal", "complex", "unknown"),
}
_FLAGS = (
    "agents_available", "agent_benefit", "overlap", "important", "data_compatibility", "docs_only",
    "remote_needed", "tuning_regressed", "scope_clear", "reversible", "checks_passed", "reviews_passed",
    "dependencies_clear", "behavior_changed", "custom_merge_ok", "direction_change", "ui_change", "repeated_failures",
)


def _validate_facts(facts):
    if not isinstance(facts, dict) or any(not isinstance(k, str) for k in facts):
        raise ValueError("Expected a facts dictionary")
    for name, options in _CHOICES.items():
        if name in facts and facts[name] not in options:
            raise ValueError(f"Invalid {name}")
    for name in _FLAGS:
        if name in facts and not isinstance(facts[name], bool):
            raise ValueError(f"{name} must be boolean")
    if facts.get("native_schedule") is not None and not isinstance(facts["native_schedule"], bool):
        raise ValueError("native_schedule must be boolean or null")
    for name in ("grants", "blocked_actions", "evidence", "unverified", "waste_tasks"):
        _strings(facts.get(name, []), name)
    if "custom_actions" in facts:
        _custom_actions(facts["custom_actions"])
    for name in ("needed_features", "available_features", "required_features", "verified_features"):
        if set(_strings(facts.get(name, []), name)) - _FEATURES.keys():
            raise ValueError(f"Unknown feature in {name}")
    effects = facts.get("effects", {})
    if not isinstance(effects, dict) or effects.keys() - set(_ACTIONS):
        raise ValueError("effects must map known actions to checked consequences")
    for action, impacts in effects.items():
        if impacts is not None and set(_strings(impacts, action)) - _EFFECTS:
            raise ValueError(f"Unrecognized consequence of {action}")
    if facts.get("docs_only") and (facts.get("behavior_changed") or facts.get("ui_change")
                                   or facts.get("change_kind") in ("feature", "mixed")):
        raise ValueError("A behavior change cannot be documentation-only")


def _permissions(preset, facts, ceiling):
    """Compute the action intersection, not a promotion to an entire tier."""
    grants = facts.get("grants", [])
    denied = facts.get("blocked_actions", [])
    allowed, blocked = [], {}
    for action in _ACTIONS:
        reasons = []
        if action not in ceiling:
            reasons.append(f"{action} exceeds autonomy preset {preset}.")
        if action in denied:
            reasons.append(f"{action} is prohibited by the host or project.")
        if action not in grants:
            reasons.append(f"Missing grant: {action}.")
        impacts = facts.get("effects", {}).get(action, [] if action in ("workspace", "local") else None)
        if impacts is None:
            reasons.append(f"External effects of {action} are unknown.")
        for effect in impacts or []:
            if effect in denied or (effect in _ACTIONS and effect not in ceiling):
                reasons.append(f"{action} would trigger prohibited {effect}.")
            if effect not in grants:
                reasons.append(f"{action} would trigger {effect} without its grant.")
        if reasons:
            blocked[action] = reasons
        else:
            allowed.append(action)
    return allowed, blocked


def _batch(tasks, can_group):
    """Only group tasks sharing the first item's scope and validation identity."""
    if not isinstance(tasks, list):
        raise ValueError("tasks must be an ordered list")
    batch, deferred, seen, reuse = [], [], set(), bool(tasks)
    for item in tasks:
        if not isinstance(item, dict) or not isinstance(item.get("evidence_valid", False), bool):
            raise ValueError("Invalid task or evidence flag")
        task, scope, check = _strings([item.get(k) for k in ("id", "scope", "check")], "task fields")
        if task in seen:
            raise ValueError("Duplicate task id")
        seen.add(task)
        if not batch or (can_group and scope == tasks[0]["scope"] and check == tasks[0]["check"]):
            batch.append(task)
            reuse = reuse and item.get("evidence_valid", False)
        else:
            deferred.append(task)
    return {"batch": batch, "deferred": deferred, "reuse_check": reuse}


def _team_blocker(facts, effective, blockers):
    if effective["agents.mode"] == "off":
        return "Single-agent work requested."
    if effective["workflow.intensity"] == "lite" or blockers:
        return "Use one writer for lite work or unresolved workflow conflicts."
    if "agents" in facts.get("blocked_actions", []) or "agents" not in facts.get("grants", []):
        return "No permission for additional agents."
    if not facts.get("agents_available") or not facts.get("agent_benefit"):
        return "Host support and a concrete benefit must both be confirmed."
    if facts.get("overlap") is not False:
        return "Write overlap is present or unknown; keep work serial."
    return ""


def _route_features(facts, effective, capabilities, workflow):
    """Feature lists contain short names. Availability is not evidence of use."""
    required = set(facts.get("required_features", []))
    verified = set(facts.get("verified_features", []))
    if workflow["independent_required"]:
        required.add("independent_acceptance")
    if facts.get("verified_level") == "L4":
        verified.add("independent_acceptance")
    if facts.get("direction_change"):
        required.add("adversarial_review")
    if facts.get("ui_change") and facts.get("project_type", "unknown") in ("web", "unknown"):
        required.add("browser_verification")
    needed = required.union(facts.get("needed_features", []))
    if facts.get("repeated_failures") or effective["run.goal"] == "milestone":
        needed.add("retrospective")
    workflow["pending_features"] = sorted(required - verified)
    routes = {}
    for name, field in _FEATURES.items():
        key = f"features.{name}"
        preference, grant = effective[key], field["grant"]
        wanted = preference == "on" or (preference == "auto" and name in needed and name not in verified)
        missing = grant is not None and grant not in facts.get("grants", [])
        if preference == "off":
            reason = "Disabled by preference."
        elif not wanted:
            reason = "Valid evidence is available." if name in verified else "No current need identified."
        elif name in facts.get("blocked_actions", []) or (grant == "workspace" and not missing and grant not in capabilities):
            reason = "Prohibited by the host, project or autonomy ceiling."
        elif missing:
            reason = f"Missing grant: {grant}."
        elif field["requires_capability"] and name not in facts.get("available_features", []):
            reason = "Suitable capability or isolation is unconfirmed."
        else:
            reason = ""
        effective[key] = "off" if reason else "on"
        if name in workflow["pending_features"] and reason:
            workflow["blockers"].append(f"Required {name}: {reason}")
        routes[key] = {"needed": name in needed, "required": name in required, "verified": name in verified,
                       "requires_authorization": wanted and missing,
                       "reason": ("Required evidence pending. " if name in workflow["pending_features"] else "")
                                 + (reason or "Eligible for this task; execution is not confirmed.")}
    return routes


def resolve(config: dict, facts: dict) -> dict:
    """Resolve locks > explicit > temporary > project > default without mutation.

    effective['autonomy.preset'] names the highest available tier, not a bundle
    of permissions. Use capabilities for individual grants and merge_check for
    mainline admission. Workflow blockers require isolation or a human decision.
    """
    values, locks, saved_actions = _config(config)
    _validate_facts(facts)
    requested = {k: field["default"] for k, field in _CATALOG.items()}
    sources = dict.fromkeys(requested, "default")
    ignored = []
    for source, layer in (("project", values), ("temporary", facts.get("temporary", {})),
                          ("explicit", facts.get("explicit", {}))):
        for key, value in _values(layer).items():
            if key in locks and source != "project":
                if requested[key] != value:
                    ignored.append(f"Ignored {source} change to locked {key}.")
                continue
            requested[key], sources[key] = value, source
    effective = {k: _CATALOG[k]["default"] if v == "auto" else v for k, v in requested.items()}

    preset = effective["autonomy.preset"]
    if preset == "custom":
        # Unlocked callers can still supply a temporary list. A legacy lock
        # without a saved list has no reviewed actions to delegate.
        saved_actions = saved_actions or []
        ceiling = set(facts.get("custom_actions", saved_actions))
        if "autonomy.preset" in locks:
            if ceiling.difference(saved_actions):
                ignored.append("Ignored expansion of locked autonomy.preset custom_actions.")
            ceiling.intersection_update(saved_actions)
    else:
        ceiling = _CATALOG["autonomy.preset"]["options"][preset]["actions"]
    capabilities, blocked = _permissions(preset, facts, ceiling)
    highest = next((tier for tier, adds in reversed(_TIERS.items()) if not set(adds).isdisjoint(capabilities)), "none")
    effective["autonomy.preset"] = "custom" if preset == "custom" and capabilities else highest
    native = facts.get("native_schedule")
    manual = requested["schedule.preference"] == "A"
    schedule = "A" if manual or native is False else "B" if native else "unknown"
    effective["schedule.preference"] = schedule
    activation = facts.get("schedule_activation", "unknown")

    risk = facts.get("risk", "normal")
    if (facts.get("data_compatibility") or facts.get("important") or facts.get("direction_change")
            or effective["run.goal"] == "milestone"):
        risk = "high"
    minimum = dict(zip(_CHOICES["risk"], _INTENSITIES))[risk]
    level = "L4" if risk == "high" else "artifact" if facts.get("docs_only") else "L3"
    if "independent_acceptance" in facts.get("required_features", []):
        level = "L4"
    if "min_verification" in facts:
        level = max(level, facts["min_verification"], key=_LEVELS.index)
    blockers = []
    for key, dynamic, floor, order in (("workflow.intensity", "adaptive", minimum, _INTENSITIES),
                                        ("verification.level", "auto", level, _LEVELS)):
        value = effective[key]
        if value == dynamic:
            effective[key] = floor
        elif order.index(value) < order.index(floor):
            if key in locks:
                blockers.append(f"Locked {key}={value} conflicts with required {floor}.")
            else:
                effective[key] = floor
    required = max(level, effective["verification.level"], key=_LEVELS.index)
    team_blocker = _team_blocker(facts, effective, blockers)
    effective["agents.mode"] = "off" if team_blocker else "on"
    if effective["reporting.preference"] == "adaptive":
        effective["reporting.preference"] = "standard"
    if effective["innovation.preference"] == "adaptive":
        effective["innovation.preference"] = "explore" if risk == "normal" else "focused"
    workflow = {
        "risk": risk, "minimum_intensity": minimum, "required_verification": required,
        "independent_required": required == "L4", "blockers": blockers,
        **_batch(facts.get("tasks", []), risk == "low" and not blockers),
    }
    routes = _route_features(facts, effective, capabilities, workflow)
    reasons = {
        **{key: route["reason"] for key, route in routes.items()},
        "run.goal": "The run goal controls scope, not wake-ups or budget renewal.",
        "autonomy.preset": f"Ceiling {preset}; available actions: {', '.join(capabilities) or 'none'}.",
        "merge.policy": "A separate admission check is required even with a merge grant.",
        "schedule.preference": ("Manual selection takes priority." if manual else
                                "Native scheduling is available." if native else
                                "Native scheduling is unsupported; resume manually." if native is False else
                                "Host capability is unknown; verify existing plans before proceeding."),
        "workflow.intensity": f"{risk} risk requires at least {minimum}; reevaluate when the risk changes.",
        "resource.preference": "Resource preferences never relax required checks or raise hard limits.",
        "reporting.preference": "Adaptive starts at standard; critical decisions always surface.",
        "agents.mode": team_blocker or "Isolated help is available, authorized and useful.",
        "innovation.preference": f"Limit exploration to the delegated scope at {risk} risk.",
        "verification.level": f"Require {required}. {_HINTS[facts.get('project_type', 'unknown')]}",
    }
    return {
        "requested": requested, "effective": effective, "sources": sources, "locks": locks,
        "reasons": reasons, "ignored": ignored, "capabilities": capabilities, "blocked_actions": blocked,
        "schedule": {"effective": schedule, "activation": activation}, "workflow": workflow, "features": routes,
    }


def recommend(config: dict, facts: dict) -> list:
    """Explain each setting without applying anything. Only auto=True rows are
    candidates for durable tuning; retain the row for notification and rollback.
    waste_tasks identifies distinct tasks with measured redundant checks.
    """
    state = resolve(config, facts)
    current, effective = state["requested"], state["effective"]
    risk = state["workflow"]["risk"]
    size, kind = facts.get("complexity", "unknown"), facts.get("project_type", "unknown")
    context = f"Project: {kind}, complexity: {size}, task risk: {risk}."
    suggestions = current.copy()
    reasons = state["reasons"]
    if facts.get("remote_needed") and "push" not in state["capabilities"]:
        if current["autonomy.preset"] in ("A", "B"):
            suggestions["autonomy.preset"] = "C1"
        reasons["autonomy.preset"] += " Remote sync requested. " + " ".join(state["blocked_actions"]["push"])
    if risk == "high":
        suggestions["merge.policy"] = "A"
    if effective["schedule.preference"] != "unknown":
        suggestions["schedule.preference"] = effective["schedule.preference"]
    suggestions["workflow.intensity"] = state["workflow"]["minimum_intensity"]
    suggestions["agents.mode"] = effective["agents.mode"]
    suggestions["innovation.preference"] = effective["innovation.preference"]
    suggestions["verification.level"] = "auto" if effective["verification.level"] == "artifact" else effective["verification.level"]
    suggestions["reporting.preference"] = "standard" if risk != "low" else "milestone"

    for key, route in state["features"].items():
        if route["needed"] and not route["verified"] and effective[key] == "on":
            suggestions[key] = "on"

    resource = "resource.preference"
    waste = sorted({task.strip() for task in facts.get("waste_tasks", [])})
    if facts.get("tuning_regressed"):
        suggestions[resource] = "balanced"
        reasons[resource] += " The trial regressed; restore the saved preference and stop tuning."
    elif risk == "high":
        suggestions[resource] = "quality"
    elif len(waste) >= 2:
        suggestions[resource] = "economy"
        reasons[resource] += f" Redundant checks across tasks: {', '.join(waste)}."
    elif size == "complex":
        suggestions[resource] = "quality"
    elif size == "small" or risk == "low":
        suggestions[resource] = "economy"

    rows = []
    for key, field in _CATALOG.items():
        locked = key in state["locks"]
        value = current[key] if locked else suggestions[key]
        option = field["options"][value]
        previous = field["options"][current[key]]
        route = state["features"].get(key, {})
        pending = route.get("required") and not route["verified"] and effective[key] == "off"
        rollback = key == resource and facts.get("tuning_regressed") and current[key] == "economy" and not locked
        tune = (not locked and len(waste) >= 2 and not facts.get("tuning_regressed")
                and state["sources"][key] in ("default", "project")
                and field["auto_tuning"].get(current[key]) == value)
        permission = (route.get("requires_authorization", False)
                      or key == "autonomy.preset" and (current[key] != effective[key] or
                                                       facts.get("remote_needed", False) and "push" not in state["capabilities"])
                      or key == "merge.policy" and "merge" not in state["capabilities"]
                      or key == "schedule.preference" and value == "B"
                      or key == "agents.mode" and current[key] == "on" and "agents" not in facts.get("grants", [])
                      or key == resource and value == "quality" and current[key] != value)
        rows.append({
            "key": key, "current": current[key], "effective": effective[key], "recommended": value,
            "source": state["sources"][key], "locked": locked, "requires_authorization": permission,
            "scope": "project" if tune or rollback or key in ("autonomy.preset", "merge.policy", "schedule.preference") else "task",
            "reason": f"{context} {reasons[key]} {option['when']}" + (" Preference locked." if locked else ""),
            "evidence": list(facts.get("evidence", [])), "unverified": list(facts.get("unverified", [])),
            "cost": option["cost"], "avoid": option["avoid"], "rollback": field["rollback"],
            "alternative": None if current[key] == value else {
                "value": current[key], "cost": previous["cost"], "avoid": previous["avoid"]},
            "auto": tune, "notice": "suggest" if permission or pending else "report" if tune or rollback else "silent",
        })
    return rows


def merge_check(config: dict, facts: dict) -> dict:
    """Decide mainline eligibility only, never acceptance, release or execution.

    change_kind='mechanical' attests a pure non-behavioral diff. reviews_passed
    includes mandatory branch protection; dependencies_clear covers every
    upstream approval. L4 denotes completed independent acceptance, not a plan.
    """
    state = resolve(config, facts)
    policy = state["effective"]["merge.policy"]
    workflow = state["workflow"]
    reasons = state["blocked_actions"].get("merge", []) + workflow["blockers"]
    for key, reason in (
        ("scope_clear", "The exact scope has not been confirmed."),
        ("reversible", "A rollback path has not been confirmed."),
        ("checks_passed", "Required checks have not passed."),
        ("reviews_passed", "Required reviews or branch protections are unconfirmed."),
        ("dependencies_clear", "Dependencies may be pending or rejected."),
    ):
        if facts.get(key) is not True:
            reasons.append(reason)
    for name in workflow["pending_features"]:
        reasons.append(f"Missing required evidence: {name}.")
    required = workflow["required_verification"]
    if "verified_level" not in facts or _LEVELS.index(facts["verified_level"]) < _LEVELS.index(required):
        reasons.append(f"Missing required verification: {required}.")
    kind, approval = facts.get("change_kind"), facts.get("approval")
    if "risk" not in facts:
        reasons.append("The change risk has not been assessed.")
    if kind is None:
        reasons.append("Change classification is unknown.")
    if approval in ("pending", "rejected"):
        reasons.append(f"User decision: {approval}.")
    if policy == "A":
        if approval != "approved":
            reasons.append("Policy A requires approval of this diff.")
    elif policy in ("B", "C"):
        mechanical = kind == "mechanical" and not facts.get("behavior_changed") and workflow["risk"] == "low"
        feature = (policy == "C" and kind == "feature" and workflow["risk"] != "high"
                   and "feature_merge" not in facts.get("blocked_actions", [])
                   and (approval == "approved" or "feature_merge" in facts.get("grants", [])))
        if not (mechanical or feature):
            reasons.append(f"Policy {policy} requires low-risk mechanical work" +
                           (" or an authorized ordinary feature." if policy == "C" else "."))
    elif facts.get("custom_merge_ok") is not True:
        reasons.append("Custom policy has not been verified for this diff.")
    return {"allowed": not reasons, "reasons": reasons}
