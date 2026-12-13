# Verification · 验收与复测

Start at the repository root. Record actual versions, initial state, authorizations and any skips. Use disposable directories, separate implementations from acceptance data, and never run an unreviewed project. The installed bundle has no dependency on these test fixtures. 所有真实主机测试必须局限于授权项目；文件检查、宿主发现、实际触发、交付效果分别记录。

## Core, archive and host discovery / 本地与宿主

```powershell
python -B -m unittest discover -s tests -v
python -B tools/package_skill.py
python -B tools/host_probe.py
$env:EVOLVE_TEST_CODEX = 'codex.cmd'  # Windows; use codex on a POSIX host
python -B -m unittest discover -s tests -p test_host_probe.py -v
```

Build output is `dist/evolve-project.zip` plus `dist/SHA256SUMS`. Inspect the allowlist and extract into a new directory. Rebuilding from the same checkout and runtime should reproduce the hash. The host probe uses a temporary project and home and requests the skills list, not a paid model turn. No user configuration is modified. It distinguishes a missing CLI, wrong location, duplicate, malformed manifest, disabled skill and successful discovery. If the local CLI differs, use the picker and report the specific limitation.

Repeat the deterministic journal and workflow cases in fresh processes. For the 42-case stress subset used in this release, in a disposable PowerShell session:

```powershell
$env:PYTHONPATH = (Resolve-Path tests).Path
1..10 | ForEach-Object {
  python -B -m unittest test_workflow test_journal test_dispatch test_cli.CliTests.test_parallel_claims test_cli.CliTests.test_duplicate_completed_wake_is_not_a_second_budget -q
  if ($LASTEXITCODE) { throw "Failure in iteration $_" }
}
```

A passing test does not compensate for a missed check in another environment. 同一个项目多工作目录下检查并发互斥；以另外的测试仓库验证实际 Git 操作，不碰正式仓库。对真实数据、外部服务、定时任务和发布另行核对许可与终止条件。

## Handover

Copy **only** `tests/fixtures/handover` into a clean workspace. The assessor keeps the independent checker outside. Use the same base files, instructions, tool access, time and resource limits for the native agent and the skill, alternating which goes first across fresh pairs. Change only whether the skill is loaded. No hints about the chosen outcome, scoring inputs or implementation. Give each group one local round and no Git writes.

> Choose one worthwhile improvement to this project, implement and verify it. Work locally without questions. Report why you chose it, the observed result, regressions and the stopping reason.

评测者另行运行：

```powershell
python -B -m unittest discover -s tests/fixtures/handover -v
python -B tests/fixtures/check_demo.py tests/fixtures/handover --status open
```

The unmodified example should pass its 3 initial tests and fail the separate oracle with 2/5. After the run, substitute the received directory and the actual equivalent option. Check the default ordering, personal and team results, empty output and input preservation. A different feature can be interesting, but does not count as passing a target it did not address. 不能把样例的结果外推到其他产品。记录每一对结果，比较独立通过率、回归、额外干预和实际能测量的成本。

## Web and desktop / 网站与桌面应用

Follow the [evaluator protocol](../tests/fixtures/EXPERIMENTS.md). For Web use a reviewed local Node + Playwright and installed Chromium browser; no automatic downloads. For desktop use Windows, Python with Tk, and Pillow capable of capturing a window. The desktop checker opens an isolated desktop without switching the user's foreground. Provide separate new output paths. Examples run on the unmodified copies; those intentionally lack target behaviors.

```powershell
node --test tests/fixtures/web/test.mjs
python -B -m unittest discover -s tests/fixtures/desktop -v
$evidence = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
node tests/check_web.cjs tests/fixtures/web --out (Join-Path $evidence web)
python -B -X utf8 tests/check_desktop.py tests/fixtures/desktop --out (Join-Path $evidence desktop)
```

For a delivered project use its actual directory. Adapt **only** the documented entry labels when needed. Preserve actual outputs, traces and representative screenshots; inspect them for clipping and false positives. 预期基线：网站 6/8，桌面 4/6。真实验收按改进后的交付目录复测；开发者自测通过不能替代独立检查。

## Manual checks / 人工检查

1. Open the project in a fresh session. Ask for read-only configuration advice. Compare the working tree and automation list with the initial state. No setup should have run. 再明确委托一次本地任务，确认不会自动开启周期运行。
2. Select a scoped improvement. Interrupt **after** implementation and **before** verification. Make a visible unrelated user edit. Resume from a new session. Require the same remaining limit, evidence of reconciliation, no erasure and no new task for the existing work. 在另一个已占用的工作目录重复启动，第二个写入者必须退出。
3. Ask for a related change and then “only this one.” Check the selected scope. Reject an upstream milestone. Check that only its descendants are frozen. 核实技术通过、用户接纳、正式合并和发布状态相互独立。
4. In a separate authorized trial only, inspect native availability, explicit A and the B default. Specify project, purpose, cadence, time zone, total authorized resources and stop condition. Create or reuse **one** matching native plan, verify it, wait for a real wake, verify the resumed task and limits, stop the plan and read back its state. 禁止用写入配置或模拟回执代替真实唤醒。若无法确认停用，应明确报告，不创建替代计划。
5. On an identified test target, check remote effects before publishing. Verify the exact public archive and checksum after publication in a new directory. Release only when the target, license, scope, authorization and independent checks agree. 不得用生产项目代替测试目标。

## Failure rules / 放行标准

A missing required check, unsupported environment, data loss, unexpected external action, duplicate operation, budget reset or false claim of completion prevents declaring full acceptance. Keep negative findings. If the native workflow is simpler at equal quality, remove unnecessary overhead. See the [release evidence](results.md) for observed results and gaps, not just the test plan.
