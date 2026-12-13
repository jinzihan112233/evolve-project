# Native continuation

Load for recurring work, schedule changes or a host wake. The helper **never** calls a host, starts a run or grants permission. A means manual continuation. B adds native wakes and keeps A. An ordinary run sets no schedule.

`python -B <skill>/scripts/evolve.py --root <project> schedule <inspect|request|confirm|wake> [--data JSON|@file] [--run OWNER]`

## 1. Check first (read only)

Use `inspect` with the observed `capability`: `available` or `suggest_only` selects B unless the user chose A; `unsupported` falls back to A; `unknown` (default) means check again. Never substitute a background process or system task. `records` are local history, not live status.

Take `project_id` from inspect. Use one stable `purpose` per assignment. In the host, find **all** plans for that project and purpose and check any saved `plan_id`. Do not match by title alone. For a live preview use `inspect` with both owner fields and `plans`.

`plans` means a fresh, complete list. Each entry has `project_id`, `purpose`, `plan_id`, `status` (`enabled`, `paused`, `disabled`) and the full `spec` below, including `session`. Normalize actual host facts, never copy desired values as evidence. Use `[]` only after confirming no matches; omit or pass `null` if unreadable. Ambiguity, missing known IDs or uncertain writers mean stop and reconcile, not replace.

## 2. Prepare one change (writes intent)

Only after explicit delegation, verify the project, timing, time zone, scope, enforceable budget and stopping rule with the user and host. Ask only for missing choices. Example `request` data, not a live instruction:

```json
{
  "capability": "available", "project_id": "demo", "purpose": "maintenance",
  "intent": "enable", "authorized": true, "plans": [],
  "spec": {"cadence": "Mondays at 09:00", "timezone": "Asia/Shanghai",
           "scope": "Local checks only", "budget": "30 minutes total, no spend",
           "stop": "Stop when the checks pass", "kind": "finite", "session": "thread"}
}
```

Use `watch` for ongoing observation. Keep `thread` (default) unless the user requests `standalone`. For a change to an existing plan include its exact `plan_id`. A matching plan is reused. For `pause` or `disable`, omit `spec`; verify authority even after switching to A. Changing preference alone does not stop a plan.

For writes during a run supply its owner via `--run`. Only after the write succeeds and `execute` is true, recheck authority and perform **only** `host_action` once in the native host. For `suggest`, present the proposed `change` and wait. In plain language, tell the host which project to open, when to check, what to do, how much to spend, when to stop and to skip an occupied project. Do not handwrite scheduler directives.

## 3. Verify (writes evidence)

Send `confirm` with the same `project_id`, `purpose`, returned `operation_id` and actual `outcome`: `suggested`, `configured` (include `plan_id`), `unknown`, or `readback` (include freshly read `plans`). After interruption, look up the original object first. Never repeat an uncertain action. Only exact readback verifies status; report changes once (`notify`). A saved plan is not evidence of a run.

If the native host **deletes** instead of retaining a disabled plan, confirm only a prior `disable` intent using `outcome: deleted`, its exact `plan_id`, `capability: available`, `delete_status: deleted` from the actual host receipt and a fresh complete `plans` list that confirms absence. Absence alone never proves deletion. To start again after confirmed deletion, first obtain a new mandate; supply `renew: true` on a new enable request without the old ID.

## 4. On a real wake (read only)

Check [recovery](recovery.md), the actual host event and remaining limits. Pass `capability`, both owner fields, `plan_id`, fresh `plans` and verified booleans `writer_free`, `reconciled`, `budget_ok`, `stop_reached`; a watch also needs `new_signal`. Skip duplicates, paused, blocked or stopped work. Never reset limits or double-charge a round. No signal means wait at the original cadence. At the agreed endpoint request `disable` and verify it. For an emergency stop, halt first; check unknown effects later.

Only `allowed: true` permits attempting normal `start` with that same input under `wake` plus a top-level `event_id` from the actual host occurrence (run ID or verified scheduled instant, stable across redelivery). Without one, skip rather than invent a new ID. A consumed occurrence cannot start another batch. Recheck under the project lock; the decision is not a reservation. Keep the host event and actual run record as separate evidence.
