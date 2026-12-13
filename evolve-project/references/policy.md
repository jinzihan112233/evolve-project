# Policy, autonomy and user decisions

## Resolve separate choices

Use `python -B <skill>/scripts/evolve.py --root <project> modes` for the registry. `scan` reads static markers only; inspect the actual goal and conventions too. `config` and `recommend` take optional observed facts as UTF-8 JSON via `--data`. See [recovery](recovery.md) for the invocation convention. Never infer access from project files. A marker, a selected option, a real host capability, an authorization and a confirmed result are different facts.

| Setting | Default | Meaning |
| --- | --- | --- |
| `autonomy.preset` | D | A file edits only; B local Git; C1 scoped push; C2 PRs; C3 tracker; D policy-controlled integration; E separately authorized release/deployment. Each is a ceiling. |
| `merge.policy` | B | A approval for all; B automatic mechanical maintenance only; C approved class of ordinary verified features; custom can narrow further. |
| `schedule.preference` | auto | Native B on confirmed support; manual A on explicit choice or unsupported hosts; unknown is not permission. |
| `run.goal` | continuous | single / fixed / milestone / continuous. A hard user cap wins. |
| `workflow.intensity` | adaptive | Lite for a direct small change; Standard for normal behavior; Strict when risks demand it. |
| `resource.preference` | balanced | Economy reduces optional work; speed favors safe parallelism; quality invests in counterexamples. None increases a hard budget. |
| `reporting.preference` | adaptive | Standard by default: phases, decisions, risks and results. Also silent, milestone and verbose. |

Use a fully qualified key: `mode workflow.intensity lite --lock`. `--unlock` is an explicit user operation. If just “B” is ambiguous, clarify that dimension only. Preview guided setup without writing. Explain each relevant tradeoff, available alternatives, effect, cost, limits and restoration. With `mode autonomy.preset custom --lock`, supply `custom_actions` as a list, for example `["workspace","local"]`; grants are still checked separately. A locked setting never lifts a safety gate. A forced-on option unavailable here is a gap, not success.

Treat preferences as flexible unless locked or stated as hard constraints. Reassess on startup, user request, new risk or repeatedly measured waste, not every turn. Keep local, reversible adjustments quiet. Prefer temporary adjustments. Long-term automatic changes require an unlocked eligible field and cross-task evidence (`--auto --data '{"reason":"..."}'`); report afterwards with prior value and undo. Propose major changes first. Never tune away verification, expand authorization, increase charges or rewrite this skill.

## Versioned delivery

1. Inspect this project’s root, tracked and untracked differences, active checkouts, conventions and effects. In A do not initialize or commit. With authority for B or higher and the exact project root, initialize a missing local repository when useful. Avoid an unintended nested repository, broad staging, internal journals and global config edits. Missing commit identity is not permission to invent a user identity.
2. For sustained work prefer a separate integration branch and working directory. Isolate risky experiments from the stable checkout and from shared data, ports and services. Verify the base, name and ownership of each checkout. Respect host-specific workspace rules. Use one lead, isolated workers and explicit file sets. Recheck the integrated version. Never reset, clean or discard a user's work.
3. For a pending milestone present a runnable result, checks, known limitations, impact and rollback. Later technical passes may depend on it **on the development line only**. Record acceptance only for an explicit decision, delegated mandate, or an applicable preauthorized policy; distinguish these in the reason. If partially accepted, separate dependencies and retest the selected subset. Never infer approval from silence. On rejection quarantine the affected dependency closure, retain independent results and build a replacement from a trusted base.
4. Before each push, PR, issue, merge, release or deployment recheck the exact target, authorization, project requirements, revision, scope, side effects and rollback. Unknown effects block the action. A mixed change, pending dependency, material redesign, feature removal or product pivot is not low-risk. Policy B only covers reversible mechanical maintenance with no changed runtime behavior. `merge-check` is an additional check, never an executor or independent approval. Honor branch rules and required checks.
5. Record an intent before a nonrepeatable action. Confirm the exact resulting object through the host, then record the receipt. If uncertain, do not retry blindly. For a formal release confirm scope, destination, version, rights and user mandate; verify the published artifact in isolation. A build is not a release.
