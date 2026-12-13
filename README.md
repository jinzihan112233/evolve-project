# evolve-project

[简体中文](README.zh-CN.md) · [Operator guide](docs/usage.md) · [Verification](docs/verification.md) · [Evidence](docs/results.md)

Give Codex a working project, not a prewritten task list. **Evolve Project** follows a user journey, finds a worthwhile next outcome, builds it and checks the result. It can also decide that the best next move is to stop. You retain control of the scope, cost and acceptance of the work.

For example, a shift handover utility already passes its tests. The people using it still cross out finished rows by hand. Can an agent recognize that missing step, preserve the default output and prove the difference on a fresh input? [Try the isolated exercise](docs/verification.md#handover).

## Install in a single project

Use a clean project copy first. Download `evolve-project.zip` from a verified release, compare its SHA-256 with `SHA256SUMS`, inspect it, then extract into **the target project's** `.agents/skills/`. Or copy only the `evolve-project/` subdirectory from a reviewed source checkout. Do not nest two directories with the same name. Do not overwrite an existing installation.

```text
my-project/
  .agents/skills/evolve-project/
    SKILL.md
    agents/openai.yaml
    scripts/
    references/
```

For example, from the target project in PowerShell, with the archive in the parent directory:

```powershell
Get-FileHash ..\evolve-project.zip -Algorithm SHA256
Get-Content ..\SHA256SUMS
# Continue only if the hashes match and you have reviewed the contents.
if (Test-Path .agents/skills/evolve-project) { throw 'Existing installation; compare first' }
Expand-Archive -LiteralPath ..\evolve-project.zip -DestinationPath .agents/skills
Test-Path .agents/skills/evolve-project/SKILL.md
```

Open the project as the primary directory in a new Codex session. Look for `$evolve-project` in the skill picker. If missing, check nested paths, same-name copies and disabled settings, then restart the client. `tools/host_probe.py` checks **isolated CLI discovery**, not whether your current conversation invoked it.

No package manager, model API key, database or mandatory third-party skill. The installed helpers use **Python 3.10+** and the standard library. Read-only consultation and bounded work can use instructions alone. Use the helpers for durable execution. Git, a browser, GUI support, remote write access and a native scheduler are needed only for their respective features. The evaluation suite has separate tooling.

## Try it

Send one of these as a **message**, not a shell command.

```text
$evolve-project scan
What is the strongest improvement suggested by this project's current user journey? Read only.
```

```text
$evolve-project run
Choose one useful improvement, stay local, preserve existing behavior, test the real result and stop after one round. No Git changes.
```

```text
$evolve-project run
Continue improving first use until a new user can complete the core job. Reassess at each milestone. Keep work on the development line. Report what you actually ran and anything still unverified.
```

`status` inspects progress. `resume` reconciles an interrupted run; it does not reopen completed work. `recommend` explains configuration changes without applying them. `setup` is optional. Ask in natural language to insert a task, lock a constraint, switch modes, pause, reject or accept a milestone.

## Defaults worth knowing

| Dimension | Default | What this does **not** grant |
| --- | --- | --- |
| Autonomy | D: integration ceiling | No automatic Git, remote or publishing authority |
| Mainline admission | B: low-risk mechanical maintenance only | No automatic acceptance of features or mixed changes |
| Scheduling | Native B where supported; manual A always available | No timer on an ordinary run and no self-hosted daemon |
| Effort | Adaptive, balanced, solo first | No mandatory team, planning package or full review for a typo |
| Reporting | Adaptive, normally standard | No invented usage or promises of unattended work |

A setting is not permission. A passing test is not user acceptance. An installed skill is not a scheduled service. **A normal run does not start a recurring job.** Native schedules need an explicit mandate, a supported host, verified scope, timing, budget, stopping conditions and readback. No wake can run when the required local execution environment is unavailable.

Optional skills are considered only against the original requirement. Matt Pocock Skills have no priority; use one sparingly and only on a verified exact fit. Other unusually good matches may be recommended even if absent. Nothing is auto-installed.

## Privacy, updates and removal

Durable records belong to the chosen project. Keep `.evolve/` out of version control and public artifacts. Where checkouts share Git metadata, review the primary working directory before using persistent state. The helper does not store credentials; do not put them in task text, logs or receipts. Do not rely on the helper as an operating-system permission boundary.

To upgrade, pause active work, preserve the existing installation and compare the new one before replacing just the skill folder. To uninstall, first verify any related native schedule is stopped. Remove only the installed `evolve-project/` directory. Keep project files and `.evolve/` unless separately reviewed. An uninstall is not a rollback or schedule cancellation.

## Develop and evaluate

```text
python -B -m unittest discover -s tests -v
python -B tools/package_skill.py
python -B tools/host_probe.py
```

The test projects, evaluation scripts and results are outside the installable bundle. Read the [verification guide](docs/verification.md) before exercising real hosts. Contributions use the [MIT license](LICENSE).
