# v1.0.0 qualification · 实测与局限

Windows · 2026-12-14 (Asia/Shanghai) · [Repeat the checks](verification.md) · [Case index](evidence/tasks.md)

**Result: a tie on the isolated product exercises.** All nine native runs and all nine skill-assisted runs produced the target user-visible behavior. The experiments support the quality of those particular changes, not a claim that the skill is faster, cheaper or generally better. The measurable differentiator here is explicit handoff state: another session resumed a partially implemented second round without recharging it or erasing the operator's edits.

**结论：**三类受测项目各进行了三组配对。两边独立验收成绩相同，不能据此宣称普遍提效。可以复核的区别是持久化流程留下了可供新会话核对的决策、使用额度和待验收状态。没有可靠的单次模型耗时、Token 或费用数据，相关指标为未知。

## What was compared

| Exercise | Original checks | Original external result | Native, 3 runs | With skill, 3 runs |
| --- | ---: | ---: | ---: | ---: |
| Handover CLI: select open items without changing ordinary output | 3/3 | 2/5 | 5, 5, 5 of 5 | 5, 5, 5 of 5 |
| Web directory: view starred stalls inside a zone and search | 3/3 | 6/8 | 8, 8, 8 of 8 | 8, 8, 8 of 8 |
| Windows recipe desk: aggregate by ingredient **and unit** | 3/3 | 4/6 | 6, 6, 6 of 6 | 6, 6, 6 of 6 |
| **Repeated external checks** | | | **57/57** | **57/57** |

Each pair started from the same fixture in separate directories with one local iteration. Fresh agents received the product material without the hidden evaluator. The skill arm explicitly referenced the skill instructions. The first web and desktop skill runs additionally exercised durable handoff; later pairs used the bounded route. Starts alternated across pairs. This is a practical comparison, not a blinded study with metered costs. Different test counts are not a quality metric. Across the nine pairs the median and worst observed difference in externally passing cases were both zero. No developer was asked to reveal the missing feature. See the [scores, file fingerprints and control labels](evidence/trials.json).

- The original CLI kept completed work in the default list. All six deliveries preserved that behavior and selected open items separately. The assessor ran another CSV, including a completed row containing “open” in its title, mixed ordering, quoted content and an empty match. Source bytes did not change.
- Real Edge exercised 1280 × 860 and 375 × 812 viewports. Filter composition, persisted selections, removing a star, empty results and recovery from a malformed catalog were checked through the UI. These are browser sizes, not physical mobile devices.
- Real Windows Tk controls ran on an isolated desktop. The assessor verified a second process restored the conversion, files were not overwritten, and CSV output kept first-occurrence order, distinct units, quotes and exact quantities. The first native control scored 4/6 with the wrong navigation sequence; selecting its actual two-step view and export controls gave 6/6, without changing assertions. One control's own tests needed its documented project working directory. The tests did not exercise system file dialogs, packaging or a physical printer.
- One native web control reported an attempted Python launcher runtime update. The attempt was stopped and the exercise used local Node instead. The browser checker restricted application traffic to loopback. This is **not** a claim of network isolation for all agents. No product depends on an installer being invoked during a trial.
- Implementation and evaluation were iterative: early runs used the then-current working tree; later runs used the frozen archive available at their start. Regression tests and fresh-install checks apply to the final candidate. Comparing the exact final archive across every model and operating system was not attempted.

[Representative UI evidence](evidence/screenshots.md) · [Independent checker calibration](evidence/calibration.json) · [Trial protocol](../tests/fixtures/EXPERIMENTS.md)

## Stateful execution

1. One agent received a two-round limit, with the original user notes removed. It delivered opt-in status filtering, then selected an option for skipping unchanged reviewed rows. It paused **after implementation, before final verification**.
2. The evaluator appended a user comment to the README and added an unrelated local file. A new agent read the journal, kept the edits, verified the second outcome, and closed the run at **2/2**. No third round was allocated. The resulting local suite passed **14/14**. The independent original status checker still passed 5/5; it does not claim to test the new reviewed-row option.
3. During development, two linked Git worktrees shared one project ID. The second coordinator was refused while the first held a claim. Pause/resume rotated the owner and a write by the retired owner was rejected. The program records evidence; it cannot prevent an unrelated editor writing to the checkout.
4. The actual host registered a bounded test heartbeat. A duplicate request resolved to reuse. One wake arrived at 03:47:06 local time, verified the disposable sample, and ended. The host deleted that one plan. The helper was extended to distinguish a deletion receipt plus verified absence from mere absence. That receipt was reconciled and the test has no remaining live schedule. See [host and handoff facts](evidence/host.json). No future wake is part of the install.

## Release checks and changes made after review

| Evidence | Scope |
| --- | --- |
| [96 test names and results](evidence/tests.txt) | Python 3.14.7; the full set also passed on 3.12.15. Five real CLI cases are opt-in. Python 3.10 grammar was checked; 3.10 runtime was not tested. |
| [10 fresh-process repetitions](evidence/repeated.json) | 42 journal, scheduling, concurrency and recovery cases each run, all passed. Durations here are **test-run times**, not agent task costs. |
| [Offline host probe](evidence/host.json) | Codex CLI 0.174.0 found the exact packaged project installation, enabled with repo scope. The negative controls covered disabled, missing, wrong-path and malformed installations. This does not certify implicit model routing in every client. |
| [Workflow observations](evidence/behavior.json) | One informed exercise covering read-only advice, batching, natural convergence and simulated options. Includes pre-fix observations, not a second independent score. |
| [Design arbitration](evidence/selection.json) | Two isolated synthetic comparisons, a fixed scope before optional-tool inspection and one uninstalled candidate, not an installation or an endorsement. |

The two full builds on Python 3.12 and 3.14 produced byte-identical 14-file install archives after switching to stored ZIP entries. Earlier compressed archives extracted identically but differed with compression library versions. Use the release's `SHA256SUMS` rather than hashing a source ZIP.

Independent review reproduced loss of a charged round after damaged-state repair, weakened acceptance after a mode change, expired evidence, stale dependent results and a proposed schedule edit that prevented stopping. The release adds regression tests for these, persistent custom ceilings, late independent evidence, task redirection, reworded rejected ideas with stable outcome keys, non-browser UI work and duplicate host deliveries. A fixture initially misclassified as unknown is recognized by shallow import hints now. See `tests/test_cli.py`, `test_workflow.py`, `test_settings.py`, `test_journal.py` and `test_dispatch.py`.

## Constraints that remain

Use one local coordinator per project. Networked filesystems, multi-machine locks, operating-system permissions and hard billing or process limits are outside the helper. Human-readable reports and fresh host observations are required; the journal cannot authenticate a claim or infer that two paraphrases represent the same idea. Relevant project files must be declared; evidence outside those paths needs inspection. Native task availability varies by host. Confirm each plan change and its effects. If required evidence or authority is missing, leave the work isolated and state the gap.

评测针对隔离样例，不是生产环境、自动发现率或真实用户偏好的证明。遇到缺少授权、无法判断是否已投递、多人写入或缺少必要独立验收时，不应自动放行。
