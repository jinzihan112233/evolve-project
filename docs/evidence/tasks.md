# Case index · 验收索引

Read the [results](../results.md) and [trial instructions](../verification.md) alongside this index. The IDs identify acceptance criteria rather than a claim that every scenario ran as a paid agent session. **Host** = observed on the local host, **fixture** = disposable application, **test** = executable regression, **review** = instructions and decision analysis. Simulated host inputs do not imply a real remote action.

## Product behavior

| Case | Evidence and outcome |
| --- | --- |
| T01 read-only advice | [Behavior](behavior.json): seven read paths without product execution. Registry tests check every value, option cost, evidence and rollback. |
| T02 autonomous ownership | [Trials](trials.json): agents selected a single outcome from project material. [Handoff](host.json): two selected tasks, interrupted and resumed. |
| T03 protect ongoing work | Handoff retained both a README edit and an unrelated file; CLI checks preserve drift. |
| T04 Git boundary | `test_project_identity_survives_git_initialization` and preset intersection tests. The repository and linked checkout were created in an authorized scope. Inspect actual root and identity before initializing; the helper never initializes Git on its own. |
| T05 lightweight edits | [Behavior](behavior.json): two local label changes, no team. `test_browser_required_for_web_not_for_terminal_and_desktop` fixes a pre-release overconstraint. |
| T06 grouping | `test_t06_t23_batch_shared_scope_and_only_reuse_current_evidence`, plus the two-label fixture. |
| T07 escalation | `test_t07_risk_reassessment_preserves_required_checks`: compatibility raises the floor without changing ordinary follow-up defaults. |
| T08 creative exploration | Handoff removed specific feature requests, tried status selection and follow-up comparison; the separate [arbitration](selection.json) tested two falsifiable designs. No demand claim. |
| T09 challenge a pivot | Offline design comparison rejected a shortcut that missed changed records. A competing persistent history would violate the fresh-list constraint in the [small fixture](behavior.json). |
| T10 convergence | Mature fixture closed with no product edit; test of stable scenario/outcome identity rejects a renamed backlog entry without new evidence. Semantic paraphrases still need judgment. |
| T11 delegation | Independent workers used disjoint fixture directories. `test_t11_team_requires_permission_benefit_and_verified_isolation` denies overlapping or unknown writes; actual linked-checkout conflict was refused. |
| T12 independent contradiction | [Calibration](calibration.json): eight intentionally wrong implementations failed external checks despite original tests passing. |
| T13 missing proof | `test_milestone_with_late_independent_proof` plus first GUI deliveries held unverified until fresh independent reports. |
| T14 fit and fallback | [Selection](selection.json): fixed requirements before reading optional instructions. No compatible dependency required. Full/partial/absent availability is an agent decision, not a filesystem invocation guarantee. |
| T15 user interaction mismatch | No compulsory interview, forced ticket or commit; the external candidate remained a suggestion with costs and an alternative. |
| T16 locks | Configuration tests exercise all 16 settings. CLI tests persist narrowed custom actions and keep a stricter verification choice after pause. |
| T17 scope and rejection | `test_tightened_rounds_and_redirected_goal` and `test_rejected_ancestor_invalidates_only_dependents`; the agent must assess what can be salvaged. |
| T18 integration | Test matrix covers approval, mixed changes and pending upstream tasks. A recorded technical pass never writes to a remote branch. |
| T19 stopping | Retry, exhaustion and late-evidence tests distinguish stalled work from a delayed pass; keep pre-existing failures separate. |
| T20 effects | `test_t20_unknown_or_ungranted_side_effects_preserve_local_work` leaves remote writes blocked without losing the local route. |
| T21 arbitration | [Two model comparisons](selection.json): 15/15 opt-in filtering cases versus a new-ID shortcut missing 5 of 8 changes. Not a user-preference study. |
| T22 honest costs | CLI checks require monotone counters and retain measured totals. Unavailable agent charges remain unknown across both arms. |
| T23 stale evidence | A renamed file or directory replacement marks prior evidence stale instead of blocking unrelated work. The integration test rejects stale transitive prerequisites. |
| T24 continuity | CLI refuses silent legacy adoption. Journal tests reject copied and damaged state; the recovery mirror preserves the charged task and still requires reconciliation. |

## Scheduling and recovery

| Case | Evidence and outcome |
| --- | --- |
| S01, S02, S03 | Contract tests: available native B, explicit A, unsupported A. Default selection alone never creates a plan. |
| S04 | Host: [one verified native plan](host.json); requesting the unchanged plan again returned reuse. Tests cover ambiguity and target checks. |
| S05 | Four concurrent CLI starts elect one owner. Real linked worktrees also reject a second writer. |
| S06 | Host: a fresh session reconciled user changes after a paused implementation and finished the second round. |
| S07 | `test_action_reconciliation_after_restart` and the interrupted schedule tests block duplicate effects. |
| S08 | Contract tests cover explicit manual fallback, rejected changes and the stop of a pinned prior plan. Actual host deletion was reconciled against fresh absence. |
| S09 | Contract tests with missing, foreign, ambiguous and unreadable plans refuse replacement. |
| S10 | One finite native wake completed. Watch-mode tests wait for new evidence and never change the cadence. |
| S11 | Pause and resume exercised on real work; owner fencing and stopped/blocked scheduler inputs tested separately. An external process must be stopped by the host. |
| S12 | Budget, expired deadline, recovery mirror and duplicate occurrence tests. Host handoff used exactly two of two rounds. |

See [full test names](tests.txt) and [repetition data](repeated.json). The evidence files deliberately omit machine paths, host IDs and private run claims. All remote, production and billing effects remain conditional on the host's permissions.
