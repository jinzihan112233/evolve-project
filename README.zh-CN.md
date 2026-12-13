# evolve-project · 项目自主演进

[English](README.md) · [配置与操作](docs/usage.md) · [复测指南](docs/verification.md) · [实测记录](docs/results.md)

把已有项目交给 Codex，不必先替它写好任务清单。它会走一遍用户流程，选择下一件值得做的事，实现、验证，再决定继续、换方向还是停止。你保留调整方向、控制资源和正式接纳成果的权力。

例如，一个交班工具已经通过了现有测试，但值班员还得手动划掉已完成事项。智能体能否发现这个缺口，在不改变原有行为的前提下，让另一份数据也得到正确结果？可以先试[离线交班样例](docs/verification.md#handover)。

## 先在单个项目中安装

建议使用独立的项目副本。下载已核验版本的 `evolve-project.zip`，比对 `SHA256SUMS`，审阅内容后解压到**目标项目**的 `.agents/skills/`。也可只复制已审阅源代码中内层 `evolve-project/`。不要重复嵌套或覆盖同名安装。

```text
你的项目/
  .agents/skills/evolve-project/
    SKILL.md
    agents/openai.yaml
    scripts/
    references/
```

例如，在目标项目中打开 PowerShell，假设压缩包和校验文件位于上级目录：

```powershell
Get-FileHash ..\evolve-project.zip -Algorithm SHA256
Get-Content ..\SHA256SUMS
# 请先确认校验值匹配并审阅内容。
if (Test-Path .agents/skills/evolve-project) { throw '已存在同名安装，请先比较' }
Expand-Archive -LiteralPath ..\evolve-project.zip -DestinationPath .agents/skills
Test-Path .agents/skills/evolve-project/SKILL.md
```

以目标项目为主目录开启 Codex 新会话，在技能选择器里查找 `$evolve-project`。若没有出现，检查同名副本、禁用设置和目录层级，再重启客户端。仓库提供的 `tools/host_probe.py` 检查的是**隔离项目的 CLI 发现结果**，不能证明当前对话已经实际调用。

单个 Skill，无需额外安装第三方 Skill、数据库或模型 API 客户端。持久化辅助程序使用 **Python 3.10+ 标准库**。仅咨询或有明确边界的小任务可直接使用指令。Git、浏览器、桌面能力、远程写入权限及宿主调度只在对应工作需要时使用；评测工具有独立的运行要求。

## 从一个小任务开始

以下是发给 Codex 的消息，不是终端命令。

```text
$evolve-project scan
只读分析这个项目最值得做的一项改进、依据和可能的反例。
```

```text
$evolve-project run
自己选一个有价值的改进，完成一轮就停。只改本地项目文件，不操作 Git，保留旧行为，并实际验证结果。
```

```text
$evolve-project run
持续改进首次使用流程，直到新用户可以独立完成核心任务。每个里程碑重新判断下一步，保留在开发线上。汇报真实结果和未验证项。
```

用 `status` 看进展，用 `resume` 核对并恢复**未完成**的工作。`recommend` 只给配置建议，`setup` 提供可选的配置引导。也可以直接说“这轮只做导出”“暂停并保留进度”“不接纳上个里程碑，保留不相关的改进”。

## 几个容易混淆的默认值

| 维度 | 默认行为 | 不代表 |
|---|---|---|
| 自治权限 | D：可配置自主集成 | 自动获得提交、推送、合并和发布权限 |
| 主线合并 | B：仅考虑低风险机械性维护 | 新功能或夹带其他功能的修改能自动接纳 |
| 调度方式 | 支持时默认原生 B，始终保留手动 A | 普通运行会创建周期任务 |
| 工作强度 | 自适应、资源平衡、先单人处理 | 改一个错字也要完整走一遍团队审查 |
| 进度汇报 | 自适应，偏标准 | 虚构费用、运行数据和后台状态 |

配置不是授权，测试通过不是正式接纳，安装成功不是调度成功。**普通运行不会创建周期任务。** 原生调度需要明确委托、范围、时区、频率、预算、停止条件和实际回读。需要本地环境的任务在相应环境不可用时无法运行。

以原始需求为准，Matt Pocock Skills 不享有优先级。只在完全适配且确有收益时少量使用；其他极其适合的前置 Skill 即使没装，也可推荐并说明成本和替代方案。不会为了调用某个工具而更改需求，也不会自行安装。

## 状态、升级与卸载

请勿把 `.evolve/` 中的本地记录提交到代码仓库或公开产物。多个关联 Git 工作目录可能共用主工作目录中的状态。不要把任何凭据写入任务说明、日志或回执。辅助程序负责协调与记录，不替代系统权限控制。

升级前暂停当前工作，保留原安装并比较差异。卸载前先确认属于这个项目的原生调度已停用，然后仅移除实际安装的 `evolve-project/` 目录。保留用户文件和 `.evolve/`；卸载不会自动撤销改动或取消调度。

## 开发与验证

```text
python -B -m unittest discover -s tests -v
python -B tools/package_skill.py
python -B tools/host_probe.py
```

样例、验收工具和评测报告不进入安装包。真实宿主试验请先阅读[复测指南](docs/verification.md)。项目采用 [MIT 许可证](LICENSE)。
