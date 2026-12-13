"""Small state machine for a coordinator; no code execution, Git writes or networking."""

from __future__ import annotations

import time
import uuid

from journal import Busy, drift, now, snapshot


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(data, name):
    v = data.get(name)
    require(isinstance(v, str) and v.strip(), f"provide {name}")
    return v.strip()


def positive(n):
    return type(n) is int and n > 0


def event(s, action, **detail):
    events = s["history"]
    events.append({"at": now(), "event": action, **detail})
    del events[:-80]


def current(s):
    return s["tasks"].get((s["run"] or {}).get("current"))


def pending(s):
    return [k for k, v in s["operations"].items() if v["result"] == "unknown"]


def check_owner(s, owner, root=None):
    r = s["run"]
    require(
        r and r["status"] == "running" and owner and r.get("owner") == owner,
        "no matching live owner; inspect status before resuming",
    )
    if root is not None:
        require(r["workspace"] == str(root), "use the assigned working directory")
    return r


def _new_run(db, s, data):
    old = s.get("run")
    if old and old["status"] not in ("done", "stopped"):
        raise Busy("run not closed: inspect and resume only after ruling out a live writer")
    require(not pending(s), "check outstanding operation results before starting")
    rounds = data.get("rounds")
    seconds = data.get("seconds")
    require(rounds is None or positive(rounds), "rounds must be a positive integer")
    require(seconds is None or positive(seconds), "seconds must be a positive integer")
    mode = data.get("mode", "fixed" if rounds else "continuous")
    require(mode in {"single", "fixed", "milestone", "continuous"}, "invalid run mode")
    if mode == "single":
        rounds = 1
    if mode == "fixed":
        require(rounds, "fixed mode needs rounds")
    r = {
        "id": uuid.uuid4().hex[:16],
        "workspace": str(db.root),
        "head": db.head,
        "goal": text(data, "goal"),
        "constraints": data.get("constraints", ""),
        "mode": mode,
        "started": now(),
        "limit": rounds,
        "used": 0,
        "stalls": 0,
        "deadline": int(time.time()) + seconds if seconds else None,
        "current": None,
    }
    if old:
        event(
            s,
            "previous",
            id=old["id"],
            goal=old["goal"],
            reason=old["reason"],
            used=old["used"],
            metrics=old.get("metrics", {}),
        )
    s["run"] = r
    return r


def _claim(db, s, cmd, data):
    r = s["run"] if cmd == "resume" else _new_run(db, s, data)
    if cmd == "resume":
        require(
            r and r["status"] not in ("done", "stopped"),
            "no unfinished run; do not reopen a completed batch",
        )
    require(r["workspace"] == str(db.root), "resume from the original working directory")
    if r.get("status") == "running":
        if data.get("retired") is not True:
            raise Busy("possibly active writer; only reclaim after independently confirming exit")
        event(s, "retired", reason=text(data, "reason"))
    t = current(s)
    changed = drift(db.root, t["snapshot"]) if t else []
    changed_head = r["head"] != db.head
    if t and (changed or changed_head):
        t["reconcile"] = True
    r.update(status="running", owner=uuid.uuid4().hex)
    r.pop("closed", None)
    r.pop("reason", None)
    event(s, cmd, id=r["id"])
    return dict(
        owner=r["owner"],
        id=r["id"],
        used=r["used"],
        limit=r["limit"],
        deadline=r["deadline"],
        expired=bool(r["deadline"] and time.time() >= r["deadline"]),
        changed=changed,
        head_changed=changed_head,
        pending=pending(s),
        task=r["current"],
        reconcile=bool(t and t.get("reconcile")),
        stale_tasks=stale_tasks(db, s),
    )


def _select(db, s, r, data):
    require(not r["current"], "finish the active task before selecting another")
    require(not r["limit"] or r["used"] < r["limit"], "round budget exhausted; end this batch")
    if r["stalls"] >= 2:
        require(
            not r.get("extra_probe") and data.get("probe") is True,
            "no progress: end or do one focused discovery probe",
        )
        r["extra_probe"] = True
    deps = data.get("depends", [])
    require(
        isinstance(deps, list) and all(isinstance(k, str) for k in deps), "depends must be task IDs"
    )
    for dep in deps:
        parent = s["tasks"].get(dep)
        require(parent and ready(db, s, parent), f"dependency {dep} is not technically ready")
    level = data.get("level", 3)
    require(level in (3, 4), "level must be 3 or 4")
    risk = data.get("risk", "normal")
    require(risk in ("low", "normal", "high"), "risk must be low, normal or high")
    if risk == "high":
        level = 4
    t = {k: text(data, k) for k in ("title", "basis", "check", "preserve")}
    t["snapshot"] = snapshot(db.root, data.get("files"))
    tid = f"{r['id']}-{r['used'] + 1}"
    t.update(
        id=tid,
        milestone=data.get("milestone", r.get("focus", r["goal"])),
        level=level,
        risk=risk,
        depends=deps,
        attempts=0,
        head=db.head,
        start_files=t["snapshot"],
        phase="selected",
        technical="pending",
        acceptance="pending",
        integrated=False,
        published=False,
        opened=now(),
        notes=[],
    )
    if data.get("before"):
        t["before"] = text(data, "before")
    s["tasks"][tid] = t
    r.update(current=tid, used=r["used"] + 1, head=db.head)
    event(s, "selected", task=tid)
    return {"task": tid, "used": r["used"], "level": level, "scope": list(t["snapshot"])}


def eligible(t):
    return (
        t["technical"] == "verified"
        and not t.get("invalidated_by")
        and t["acceptance"] not in ("rejected", "changes_requested")
    )


def needs_independent(s, t):
    return t["level"] == 4 or s["config"].get("values", {}).get("verification.level") == "L4"


def ready(db, s, t):
    """A pass is about a specific integration, not just the last file changed.

    A child can legitimately evolve a parent file. Compare its final digest
    while still checking every inherited input not superseded by the child.
    """
    stack = [t]
    seen = set()
    expected = {}
    while stack:
        item = stack.pop()
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        if (
            not eligible(item)
            or item.get("workspace") != str(db.root)
            or (needs_independent(s, item) and not item.get("independent"))
        ):
            return False
        for name, value in item["snapshot"].items():
            expected.setdefault(name, value)
        stack.extend(s["tasks"][dep] for dep in item["depends"])
    return not drift(db.root, expected)


def stale_tasks(db, s):
    return [k for k, v in s["tasks"].items() if eligible(v) and not ready(db, s, v)]


def _checkpoint(db, s, t, data):
    t["notes"].append({"at": now(), "note": text(data, "note")})
    if "before" in data:
        before = text(data, "before")
        require(t.get("before", before) == before, "cannot rewrite baseline")
        t["before"] = before
    if data.get("reconciled") is True:
        t.pop("reconcile", None)
    more = data.get("add_files")
    if more:
        for p, old in snapshot(db.root, more).items():
            t["start_files"].setdefault(p, old)
    t["snapshot"] = snapshot(db.root, list(t["start_files"]))
    t["phase"] = "checkpoint"
    s["run"]["head"] = db.head
    return {
        "task": t["id"],
        "changed_since_selection": [p for p, h in t["snapshot"].items() if t["start_files"][p] != h],
    }


def _proof(s, t, data):
    require(not t.get("invalidated_by"), "revalidate dependencies first")
    require(t["acceptance"] == "pending", "replan a rejected task")
    require(t.get("before"), "missing independent baseline")
    t["review"] = {k: text(data, k) for k in ("spec", "standards")}
    if needs_independent(s, t) or "independent" in data:
        t["level"] = 4
        t["independent"] = text(data, "independent")


def verify_later(db, s, data):
    """Accept late evidence only for the exact archived implementation, never a different revision."""
    task = s["tasks"][text(data, "task")]
    upgrade = eligible(task) and needs_independent(s, task) and not task.get("independent")
    require(task["technical"] == "unverified" or upgrade, "only awaiting evidence can be rechecked")
    require(
        task.get("workspace") == str(db.root)
        and task.get("last_head") == db.head
        and not drift(db.root, task["snapshot"]),
        "implementation changed; replan on a fresh baseline",
    )
    _proof(s, task, data)
    task["prior_evidence"] = task["evidence"]
    task.update(technical="verified", evidence=text(data, "evidence"), rechecked=now())
    r = s["run"]
    if r and task["id"].startswith(r["id"] + "-"):
        stalls = 0
        for n in range(r["used"], 0, -1):
            item = s["tasks"].get(f"{r['id']}-{n}")
            if not item or item["technical"] in ("verified", "disproved"):
                break
            if item["technical"] != "pending":
                stalls += 1
        r["stalls"] = stalls
        if stalls < 2:
            r.pop("extra_probe", None)
    event(s, "verified_later", task=task["id"])
    return {"task": task["id"], "technical": task["technical"], "acceptance": task["acceptance"]}


def _finish(db, s, r, t, data):
    result = text(data, "outcome")
    require(result in ("verified", "failed", "unverified", "disproved", "deferred"), "invalid outcome")
    require(not t.get("reconcile"), "reconcile changed files and checkpoint before continuing")
    t["evidence"] = text(data, "evidence")
    if result == "verified":
        _proof(s, t, data)
    t["snapshot"] = snapshot(db.root, list(t["start_files"]))
    t.update(technical=result, phase="closed", closed=now(), last_head=db.head, workspace=str(db.root))
    if (
        result in ("failed", "deferred", "unverified", "disproved")
        and t["snapshot"] != t["start_files"]
    ):
        require(
            data.get("isolated") is True, "restore only your own edits or explicitly confirm isolation"
        )
        t["isolated"] = True
    if result in ("verified", "disproved"):
        r["stalls"] = 0
        r.pop("extra_probe", None)
    else:
        r["stalls"] += 1
    r.update(current=None, head=db.head)
    event(s, result, task=t["id"])
    return {
        "task": t["id"],
        "technical": result,
        "acceptance": t["acceptance"],
        "used": r["used"],
        "stalls": r["stalls"],
        "limit": r["limit"],
    }


def decide(db, s, data):
    tid, choice = text(data, "task"), text(data, "verdict")
    require(tid in s["tasks"], "unknown task")
    t = s["tasks"][tid]
    require(choice in ("accepted", "rejected", "changes_requested"), "invalid verdict")
    if choice == "accepted":
        require(ready(db, s, t), "evidence is stale or not ready for acceptance")
        require(
            all(s["tasks"][dep]["acceptance"] == "accepted" for dep in t["depends"]),
            "accept or separate dependencies first",
        )
    t.update(acceptance=choice, decision_reason=text(data, "reason"))
    affected = []
    if choice != "accepted":
        invalid = {tid}
        # Edges point to previously selected tasks. Iterate to closure even after JSON sorting.
        while True:
            added = {k for k, v in s["tasks"].items() if invalid.intersection(v["depends"])} - invalid
            if not added:
                break
            invalid.update(added)
        for key in sorted(invalid - {tid}):
            child = s["tasks"][key]
            causes = child.setdefault("invalidated_by", [])
            if tid not in causes:
                causes.append(tid)
            affected.append(key)
    event(s, choice, task=tid, reason=t["decision_reason"])
    return {"task": tid, "verdict": choice, "review_dependencies": affected}


def _effect(s, cmd, data):
    key = text(data, "key")
    ops = s["operations"]
    if cmd == "intent":
        require(key not in ops, "previous intent exists: inspect the receipt, never replay")
        kind, target = text(data, "kind"), text(data, "target")
        require(
            not any(
                o["kind"] == kind and o["target"] == target and o["result"] != "absent"
                for o in ops.values()
            ),
            "same operation already recorded",
        )
        ops[key] = {"kind": kind, "target": target, "result": "unknown", "at": now()}
    else:
        require(key in ops and ops[key]["result"] == "unknown", "no outstanding intent for key")
        result = text(data, "result")
        require(result in ("confirmed", "absent", "unknown"), "verify target first")
        ops[key].update(result=result, evidence=text(data, "evidence"), checked=now())
    return {"key": key, "record": ops[key]}


def _idea(s, data):
    title = text(data, "title")
    status = text(data, "status")
    require(
        status in ("opportunity", "idea", "backlog", "deferred", "rejected", "disproved", "done"),
        "bad idea status",
    )
    # Keep stable terms for the same user situation and intended outcome. A
    # renamed heading must not silently revive a rejected opportunity.
    identity = {}
    if "scenario" in data or "outcome" in data:
        identity = {k: " ".join(text(data, k).casefold().split()) for k in ("scenario", "outcome")}
    key = " ".join(title.casefold().split())
    old = next(
        (
            v
            for v in s["ideas"]
            if v["key"] == key or (identity and all(v.get(k) == value for k, value in identity.items()))
        ),
        None,
    )
    if not old:
        old = dict(key=key, title=title)
        s["ideas"].append(old)
    elif old["status"] in ("rejected", "disproved", "deferred", "done") and old["status"] != status:
        old["new_signal"] = text(data, "new_signal")
    if identity and "scenario" in old:
        require(
            all(old.get(k) == v for k, v in identity.items()),
            "reuse the original outcome or choose a distinct title",
        )
    old.update(status=status, reason=text(data, "reason"), updated=now(), **identity)
    return old


def apply(db, s, cmd, data, owner):
    """Call inside Store.write. Exceptions cancel the entire transaction."""
    if s.get("recovery_required"):
        require(
            cmd == "reconcile", "verify live workspace, budget and receipts before reconciling backup"
        )
        require(
            data.get("effects_checked") is True, "verify receipts, constraints and active writers first"
        )
        if s["run"]:
            r = s["run"]
            require(
                type(data.get("used")) is int and data["used"] == r["used"],
                "used rounds disagree or unknown; do not resume from a stale copy",
            )
        event(s, "reconciled", note=text(data, "note"))
        s.pop("recovery_required")
        if s["run"] and s["run"]["status"] == "running":
            s["run"].update(status="blocked", owner=None)
        return {"recovered": True}
    if cmd in ("start", "resume"):
        return _claim(db, s, cmd, data)
    if cmd in ("pause", "stop") and data.get("user") is True:
        r = s["run"]
        require(r and r["status"] in ("running", "paused", "blocked"), "no active run")
    else:
        r = check_owner(s, owner, db.root)
    if cmd in ("pause", "stop", "end"):
        if cmd == "end":
            require(not r["current"] and not pending(s), "unfinished task or unknown external result")
        if cmd == "stop" and pending(s):
            status = "blocked"
        else:
            status = {"pause": "paused", "stop": "stopped", "end": "done"}[cmd]
        r.update(status=status, owner=None, reason=text(data, "reason"), closed=now())
        event(s, status, id=r["id"], reason=r["reason"])
        return {"id": r["id"], "status": status, "reason": r["reason"], "used": r["used"]}
    if cmd == "receipt":
        return _effect(s, cmd, data)
    require(not pending(s), "check outstanding operation results before proceeding")
    expired = r["deadline"] and time.time() >= r["deadline"]
    if expired and cmd not in ("checkpoint", "finish"):
        raise ValueError("time budget exhausted; preserve actual status and end")
    if cmd == "intent":
        return _effect(s, cmd, data)
    if cmd == "decision":
        return decide(db, s, data)
    if cmd == "idea":
        return _idea(s, data)
    if cmd == "select":
        return _select(db, s, r, data)
    if cmd == "direction":
        s["direction"] = {k: text(data, k) for k in ("vision", "next", "avoid")}
        r["focus"] = s["direction"]["next"]
        event(s, "direction", **s["direction"])
        return s["direction"]
    t = current(s)
    require(t, "select a task first")
    if cmd == "checkpoint":
        return _checkpoint(db, s, t, data)
    if cmd == "retry":
        require(t["attempts"] < 2, "retry budget exhausted")
        t["attempts"] += 1
        event(s, "retry", task=t["id"], reason=text(data, "reason"))
        return {"retry": t["attempts"]}
    if cmd == "finish":
        return _finish(db, s, r, t, data)
    raise ValueError("unrecognized action")
