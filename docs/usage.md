# Operator guide · 配置与操作

[English overview](../README.md) · [中文介绍](../README.zh-CN.md) · [Verification / 验收](verification.md)

## 1. Choose the result, not a team / 选择结果，而不是指定团队

| Ask Codex / 消息 | Observable result / 预期结果 |
| --- | --- |
| `$evolve-project help` or `modes` | Explain options and tradeoffs. 只读，不建档。 |
| `$evolve-project scan` | Read existing evidence, separate hypotheses, pick the strongest opportunity. 仅读取，不启动应用。 |
| `$evolve-project recommend` | Explain the project's options, effective constraints, cost, alternatives and reversal. 不自动套用建议。 |
| `$evolve-project config` or `status` | Review saved vs effective values, current outcome and open proof. 未配置不等于已禁用。 |
| `$evolve-project setup` | Optional preview; persist only chosen changes. 不必先完成问卷。 |
| `$evolve-project run` | Start one explicitly scoped mandate; default continuous in the current execution. 先核实旧批次，可限定单轮、次数或里程碑。 |
| `$evolve-project resume` | Reconcile changed files and receipts before continuing. 只恢复未完成工作，不能重置预算。 |
| `Only fix this` / `这次只做这一项` | No adjacent development. Otherwise complete necessary related behavior only. 明确的范围限制优先。 |
| `Pause` / `保存进度暂停` | Checkpoint and stop taking new work. 紧急停止优先于整理报告。 |
| `Reject this milestone` / `否决上一个方案` | Freeze dependent integration, keep unrelated work and retest any replacement. 不重置整个项目。 |

### How to choose / 选择示例

- **Personal prototype / 快速原型**: local B, adaptive or Lite, Economy, single round. Try a reversible prototype before engineering. 不做无关的全套审查。
- **Shared tool / 开源协作**: C2 for review requests or C3 for explicitly delegated tracker work. Keep the development line separate. 确认远程分支、公开范围、CI 后果和费用。
- **Compatibility change / 兼容性改造**: Strict, one milestone, L4, mandatory rollback evidence. Even one line can affect persisted data. 缺少必要验证就隔离，不降低标准。
- **Recurring checks / 长期运行**: retain `schedule.preference=auto` and give a separate, bounded scheduling instruction. 用户可以选 A；默认 B 只表示优先采用可用的宿主调度方式。

## 2. Configuration reference / 配置速查

The executable source of truth is `modes` in `scripts/evolve.py`. Each option describes when to choose it, when to avoid it and its cost. To change one setting, name the dimension and value. 单独说“B”有三种含义，应先明确维度。`on` 不能创造宿主能力，`off` 不能免除必要验收。

| Key | Values and intent / 取值与用途 |
| --- | --- |
| `autonomy.preset` | A workspace only; B local Git; C1 designated remote branch; C2 PRs; C3 tracker; D controlled integration; E release/deployment; custom narrows allowed actions. 每一级只是权限上限。 |
| `merge.policy` | A explicit approval; B low-risk mechanical maintenance; C authorized routine features; custom additional checks. 不得夹带未接纳的依赖。 |
| `schedule.preference` | auto, A manual, B native if supported. 保存偏好不等于计划已启动或已停。 |
| `run.goal` | single, fixed, milestone, continuous. A count or deadline limits the run. 不以固定三轮替代持续推进。 |
| `workflow.intensity` | lite, standard, strict, adaptive. 风险越高，验证越严格。 |
| `resource.preference` | economy, balanced, speed, quality. 不增加硬预算或额外授权。 |
| `reporting.preference` | silent, milestone, standard, verbose, adaptive. 默认按标准强度报告关键变化。 |
| `agents.mode` | auto/on/off. Requires useful isolated tasks, host capability and explicit delegation. 禁止并行修改重叠范围。 |
| `innovation.preference` | adaptive, focused, explore. 控制探索幅度，不能改变明确的项目定位。 |
| `verification.level` | auto/L3/L4. 以真实入口和独立验收区分，不能用自审代替独立结论。 |
| `features.external_research` | auto/on/off. Only decision-relevant public research. 不上传私有材料。 |
| `features.prototypes` | auto/on/off. Isolated experiments, not production changes. 快速验证一个假设。 |
| `features.adversarial_review` | auto/on/off. Challenge major choices with alternatives and counterevidence. 重大方向保留反证。 |
| `features.independent_acceptance` | auto/on/off. Separate proof when required. 暂不可用时保留待验收状态。 |
| `features.browser_verification` | auto/on/off. Verify the actual UI. 构建成功不代表交互正常。 |
| `features.retrospective` | auto/on/off. Review failures and costly repetition. 不自行改写 Skill。 |

Example of a project-specific allowlist: send `mode autonomy.preset custom --lock` to the helper with `--data` containing `{"custom_actions":["workspace","local"]}`. These values never grant an operation. A later request cannot widen the lock. `--unlock` needs the user's explicit instruction. 锁定项目允许列表后，临时改动只能缩小权限。

Preferences can be temporary. A lock requires an explicit unlock. Durable tuning is restricted to registered transitions backed by cross-task evidence, with restoration and notification. 用户明确锁定优先，自动调整不得自行增权、超预算或削弱必要检查。实际权限按操作逐项核对，不用最高模式字母代表所有操作都可用。

## 3. Exercise the helper / 手工核对状态

The agent normally runs it. The following commands use a disposable folder, not your actual product. Use Python 3.10+ from the source checkout. The helper neither runs product code nor makes remote writes. It does **not** grant approval or prove the truth of a supplied claim.

以下 PowerShell 片段演示一个零改动的调研任务。每步失败应先停下检查；不要把演示回执当成真实产品验证。

```powershell
$entry = (Resolve-Path .\evolve-project\scripts\evolve.py).Path
$project = Join-Path ([IO.Path]::GetTempPath()) ('evolve-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $project | Out-Null
python -B $entry --root $project status
'{"capability":"available"}' | python -B $entry --root $project schedule inspect --data -
$run = python -B $entry --root $project start --goal 'Inspect for an actionable gap' --rounds 1 | ConvertFrom-Json
if (!$run.ok) { throw 'Not started' }
'{"reason":"No product in disposable directory"}' | python -B $entry --root $project end --run $run.owner --data -
python -B $entry --root $project status
```

Expected / 预期：`status` initially has revision zero and no run. The simulated capability in `inspect` yields B, not an active schedule. The final state is `done`, zero rounds used. The helper writes only inside the disposable project. Inspect that path before removing only that temporary project. Older Windows PowerShell users should pipe JSON via `--data -` with UTF-8 output or pass `--data @file` rather than rely on shell quote handling.

For a full action protocol, read [recovery](../evolve-project/references/recovery.md), [policy](../evolve-project/references/policy.md) and [scheduling](../evolve-project/references/scheduling.md). To inspect an open task use `status`; for a historical ID use `status --task ID`. `history` gives task summaries, decisions and the recent event window. Read records selectively. `--run` takes the specific **owner** assigned by start/resume, not the public run ID.

### How to interpret the records / 如何理解这些状态

- Technical proof, user acceptance, recorded integration and published evidence are independent. `unknown` is not `absent`. `unverified` is not a failure that may be ignored. 成果被否决后不能把其依赖夹带进正式版本。
- Read `config` with observed facts. Examples: `native_schedule` is true, false or null; `risk` is low/normal/high; `grants` are independently confirmed for the exact action; `effects` declares checked side effects, with an empty list meaning verified none. Unknown external effects block the route. For role scheduling use `agents_available`, `agent_benefit` and explicit `overlap:false`. Feature lists use short names without `features.`. Do not assert facts just to obtain a positive decision.
- `merge-check` checks a supplied scenario. It does not inspect the remote, grant approval or merge. Review the target revision, mixed changes and branch rules immediately before acting. 需要提供实际证据，不可把配置判断当作审批回执。
- The journal keeps the latest recovery mirror, a previous generation and a short event window; it is not a permanent audit database. A crash can happen between host effects and their receipt. Reconcile the external object first, never blindly retry. Do not assign a second writer based on age of a lock alone. 本地文件互斥不能跨设备保证独占。

## 4. Troubleshooting / 常见问题

| Symptom | Next action / 处理方式 |
| --- | --- |
| No skill in picker | Check the folder name, `SKILL.md`, project root and local enablement. Restart and verify the exact path. 不要重复安装到多个路径。 |
| Busy or interrupted | Inspect live work first. A stale-looking file is not proof of termination. 确认原任务退出后，按恢复协议续做。 |
| Invalid or moved state | Preserve originals, inspect `backup`, reconcile current work before any repair. 不将其他项目的记录当作授权。 |
| Repeated schedule request | Read the exact project and purpose on the host before creating anything. Avoid duplicate host tasks. 检查目标、节奏、时区、预算与停止条件。 |
| Optional tool missing | Use basic methods; mark required proof pending if necessary. Only recommend a verified close fit. 不因某个工具的前提而改需求。 |
| Tests already green | Check an actual workflow, not only existing assertions. 没有值得做的变化时允许零改动结束。 |
