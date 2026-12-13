#!/usr/bin/env python3
"""Project-local bookkeeping for evolve-project. Actions are reports, not authority."""

from __future__ import annotations

import sys

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

import dispatch
import journal
import settings
import workflow as flow

READS = {
    "help",
    "status",
    "modes",
    "config",
    "setup",
    "recommend",
    "scan",
    "history",
    "backup",
    "merge-check",
}
FIELDS = {
    "start": "goal mode rounds seconds constraints legacy_reviewed wake event_id",
    "resume": "retired reason",
    "direction": "vision next avoid",
    "idea": "title status reason new_signal scenario outcome",
    "select": "title milestone basis check preserve files before risk level depends probe",
    "checkpoint": "note before add_files reconciled",
    "retry": "reason",
    "finish": "outcome evidence spec standards independent isolated",
    "decision": "task verdict reason",
    "verify": "task evidence spec standards independent",
    "intent": "key kind target",
    "receipt": "key result evidence",
    "pause": "reason user",
    "stop": "reason user",
    "end": "reason",
    "reconcile": "note used effects_checked",
    "repair": "revision",
    "mode": "reason custom_actions",
    "delivery": "task stage evidence",
    "metrics": "tokens seconds cost_usd agent_runs reviews",
}


def parse_data(source):
    if source == "-":
        raw = sys.stdin.buffer.read().decode("utf-8-sig")
    elif source.startswith("@"):
        raw = Path(source[1:]).read_text(encoding="utf-8-sig")
    else:
        raw = source
    data = json.loads(raw)
    flow.require(isinstance(data, dict), "--data must be a JSON object")
    return data


def sanitized_run(s):
    r = s["run"]
    return {k: v for k, v in r.items() if k != "owner"} if r else None


def status(db, s, task=None):
    run = sanitized_run(s)
    active = flow.current(s)
    focus = s["tasks"][task] if task else active
    same_root = not run or run["workspace"] == str(db.root)
    stale = flow.stale_tasks(db, s)
    legacy = db.primary / ".scratch" / "evolve-project" / "current.md"
    return dict(
        project_id=db.project_id,
        workspace=str(db.root),
        rev=s["rev"],
        run=run,
        same_workspace=same_root,
        task=focus,
        head=db.head,
        legacy=legacy.is_file() and not s.get("legacy_reviewed"),
        recovery_required=bool(s.get("recovery_required")),
        changed=journal.drift(db.root, focus["snapshot"]) if focus and same_root else None,
        head_changed=bool(run and run.get("head") != db.head),
        direction=s.get("direction"),
        stale_tasks=stale,
        pending=flow.pending(s),
        results=dict(Counter(t["technical"] for t in s["tasks"].values())),
        awaiting_acceptance=[
            t["id"]
            for t in s["tasks"].values()
            if t["id"] not in stale and flow.eligible(t) and t["acceptance"] == "pending"
        ],
        recent=s["history"][-8:],
        ideas=s["ideas"][-6:],
        schedule_record=s["schedule"] or None,
    )


def readonly(db, s, a, data):
    cmd = a.command
    if cmd == "status":
        return status(db, s, a.task)
    if cmd == "history":
        return {
            "events": s["history"],
            "ideas": s["ideas"],
            "actions": s["operations"],
            "tasks": [
                {
                    k: t.get(k)
                    for k in (
                        "id",
                        "title",
                        "depends",
                        "invalidated_by",
                        "technical",
                        "acceptance",
                        "integrated",
                        "published",
                        "opened",
                    )
                }
                for t in sorted(s["tasks"].values(), key=lambda t: t["opened"])
            ],
        }
    if cmd == "help":
        return dict(
            inspect=sorted(READS),
            actions=FIELDS,
            schedule=["inspect", "request", "confirm", "wake"],
            instructions="--data JSON, @file or - for stdin; --run requires the owner from start/resume",
        )
    if cmd == "modes":
        return {"options": settings.catalog()}
    if cmd == "merge-check":
        facts = dict(data)
        if a.task:
            t = s["tasks"][a.task]
            if not flow.ready(db, s, t) or any(
                s["tasks"][p]["acceptance"] != "accepted" for p in t["depends"]
            ):
                return {
                    "allowed": False,
                    "reasons": ["Unverified, rejected or dependent on unaccepted work"],
                }
        return settings.merge_check(s["config"], facts)
    if cmd == "schedule":
        return dispatch.evaluate(s, a.params[0], data)
    project = settings.profile(db.root)
    if cmd == "scan":
        return {"profile": project, "observed": "static only", "next": s.get("direction")}
    facts = {**project, **data}
    values = settings.resolve(s["config"], facts)
    if cmd == "config":
        return {**values, "saved": s["config"], "schedule_record": s["schedule"] or None}
    return {
        "profile": project,
        "config": values,
        "recommendations": settings.recommend(s["config"], facts),
    }


def mutate(db, s, a, data):
    cmd = a.command
    owner = a.run
    if s.get("recovery_required") and cmd != "reconcile":
        raise ValueError("check actual workspace, actions and budget; then reconcile backup")
    if cmd == "start" and (db.primary / ".scratch" / "evolve-project" / "current.md").is_file():
        flow.require(
            s.get("legacy_reviewed") or data.get("legacy_reviewed") is True,
            "check legacy .scratch/evolve-project/current.md; preview carry-over and explicitly confirm review",
        )
        s["legacy_reviewed"] = True
    if cmd == "start":
        values = s["config"].get("values", {})
        mode = values.get("run.goal", "auto")
        if mode != "auto":
            if "run.goal" in s["config"].get("locks", []):
                flow.require(data.get("mode", mode) == mode, "run goal is locked")
            data.setdefault("mode", mode)
    if cmd == "select":
        policy = settings.resolve(
            s["config"],
            {
                "risk": data.get("risk", "normal"),
                "explicit": {"run.goal": s["run"]["mode"]} if s["run"] else {},
                "important": s["run"] is not None and s["run"]["mode"] == "milestone",
            },
        )
        check = policy["workflow"]
        # A missing independent evaluator blocks *acceptance*, not an isolated implementation.
        conflicts = [note for note in check["blockers"] if note.startswith("Locked ")]
        flow.require(not conflicts, "; ".join(conflicts))
        if check["independent_required"]:
            data["level"] = 4
    if cmd == "start" and ("wake" in data or "event_id" in data):
        wake = data.get("wake")
        check = dispatch.evaluate(s, "wake", wake)
        flow.require(check.get("allowed") is True, "scheduled wake refused; inspect before claiming")
        event_id = flow.text(data, "event_id")
        occurrence = journal.digest(journal.canonical([wake["plan_id"], event_id]))
        seen = s.setdefault("consumed_wakes", {})
        flow.require(occurrence not in seen, "duplicate host occurrence; skip")
        seen[occurrence] = journal.now()  # committed atomically with the new run
        flow.event(s, "wake", plan=wake["plan_id"], occurrence=occurrence)
    if cmd in ("mode", "schedule", "decision", "verify", "delivery", "metrics"):
        if s["run"] and s["run"]["status"] == "running":
            flow.check_owner(s, owner, db.root)
        if cmd == "mode":
            flow.require(len(a.params) == 2, "specify setting and value, e.g. schedule.preference A")
            key, value = a.params
            new = settings.change(
                s["config"],
                key,
                value,
                lock=a.lock,
                unlock=a.unlock,
                auto=a.auto,
                reason=data.get("reason", ""),
                **({"custom_actions": data["custom_actions"]} if "custom_actions" in data else {}),
            )
            previous = s["config"].get("values", {}).get(key)
            s["config"] = new
            if (
                key == "run.goal"
                and value == "single"
                and s["run"]
                and s["run"]["status"] in ("running", "paused", "blocked")
            ):
                s["run"].update(mode="single", limit=1)
            flow.event(
                s,
                "mode",
                key=key,
                value=value,
                previous=previous,
                automatic=a.auto,
                reason=data.get("reason", "user instruction"),
            )
            return {
                "saved": new,
                "previous": previous,
                "schedule_recheck": key == "schedule.preference",
            }
        if cmd == "schedule":
            return dispatch.evaluate(s, a.params[0], data)
        if cmd == "verify":
            return flow.verify_later(db, s, data)
        if cmd == "decision":
            return flow.decide(db, s, data)
        if cmd == "delivery":
            t = s["tasks"][flow.text(data, "task")]
            stage = flow.text(data, "stage")
            flow.require(stage in ("integrated", "published"), "unknown delivery stage")
            flow.require(
                flow.ready(db, s, t) and t["acceptance"] == "accepted", "record actual acceptance first"
            )
            flow.require(stage == "integrated" or t["integrated"], "record integration first")
            proof = flow.text(data, "evidence")
            flow.require(not t[stage] or t[stage] == proof, "retain the original delivery receipt")
            t[stage] = proof
            flow.event(s, stage, task=t["id"], evidence=proof)
            return {"task": t["id"], stage: proof}
        if cmd == "metrics":
            flow.require(
                s["run"] and data and all(type(v) in (int, float) and v >= 0 for v in data.values()),
                "supply measured nonnegative totals for this run only",
            )
            previous = s["run"].get("metrics", {})
            flow.require(
                all(
                    key not in ("agent_runs", "reviews", "tokens") or type(value) is int
                    for key, value in data.items()
                ),
                "supply whole-number counts",
            )
            flow.require(
                all(value >= previous.get(key, 0) for key, value in data.items()),
                "cumulative measurements cannot decrease",
            )
            s["run"].setdefault("metrics", {}).update(data)
            return {"metrics": s["run"]["metrics"]}
    out = flow.apply(db, s, cmd, data, owner)
    if cmd == "select":
        out["acceptance_gaps"] = check["blockers"]
    return out


def execute(a):
    data = parse_data(a.data)
    cmd = a.command
    if cmd == "run":
        a.command = cmd = "start"
    if a.lock or a.unlock or a.auto:
        flow.require(cmd == "mode", "--lock, --unlock and --auto apply to mode only")
    if a.task:
        flow.require(cmd in ("status", "merge-check"), "--task applies to status and merge-check")
    if cmd == "schedule":
        flow.require(
            len(a.params) == 1 and a.params[0] in ("inspect", "request", "confirm", "wake"),
            "use schedule inspect/request/confirm/wake",
        )
    else:
        flow.require(cmd in READS or cmd in FIELDS, "unknown action")
        flow.require(not a.params or cmd == "mode", "unexpected positional argument")
    for k in ("goal", "rounds", "seconds"):
        v = getattr(a, k)
        if v is not None:
            flow.require(k not in data, "duplicate " + k)
            data[k] = v
    if cmd in FIELDS:
        unexpected = set(data) - set(FIELDS[cmd].split())
        flow.require(not unexpected, "unknown fields: " + ", ".join(sorted(unexpected)))
    db = journal.Store(a.root)
    if cmd == "backup":
        return {"backup": status(db, db.backup())}
    if cmd == "repair":
        db.repair(data.get("revision"))
        return {"recovery_required": True}
    if cmd in READS or (cmd == "schedule" and a.params[0] in ("inspect", "wake")):
        return readonly(db, db.read(), a, data)
    with db.write() as state:
        out = mutate(db, state, a, data)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--root", type=Path, required=True, help="the intended project directory, not the skill folder"
    )
    p.add_argument(
        "command", help="help, status, config, recommend, start, resume, select, finish, end, ..."
    )
    p.add_argument("params", nargs="*")
    p.add_argument("--data", default="{}", help="UTF-8 JSON object, @file, or - for stdin")
    p.add_argument("--run", help="current owner from start/resume, not a project permission")
    p.add_argument("--goal")
    p.add_argument("--task")
    p.add_argument("--rounds", type=int)
    p.add_argument("--seconds", type=int)
    for flag in ("lock", "unlock", "auto"):
        p.add_argument("--" + flag, action="store_true")
    args = p.parse_args()
    try:
        result = execute(args)
        raw = journal.canonical({**result, "ok": True})
        code = 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as e:
        code = 3 if isinstance(e, journal.Busy) else 2
        raw = journal.canonical({"ok": False, "busy": code == 3, "error": str(e)})
    sys.stdout.buffer.write(raw + b"\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
