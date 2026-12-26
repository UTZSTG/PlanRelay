# PlanRelay · 计划接力

**独立的文件化规划 Skill，适用于需要中断、恢复和分阶段验收的 Codex 任务。** 从创建计划到记录提交和验收，全程使用本地 Python 标准库。无需安装 `planning-with-files`、无人值守技能或桌面插件。

`$plan-relay` · **2.8.0** · Python 3.10+ · [GPL-3.0-only](LICENSE)

## 2.8.0：旧计划核对与显式迁移

多个进行中阶段保留原状态，提示歧义并以最后一项作为核对起点。旧计划仍只读；经预览、备份和确认可迁移到新的命名计划，不覆盖原文，不推断父子关系。详见[操作协议](references/binding.md)。

## 2.7.0：项目总计划与阶段计划关联

引擎原生支持 **项目总计划 → 阶段 → 小目标**。日常下一步用 `next_step`，独立验收的小目标用命名子计划。确认归属后，`link` 将它登记到总计划当前阶段。关系保存在一份项目索引中，不移动目录，不修改历史回执。只读 `check` 自动定位已登记总计划，汇总当前阶段子任务；定向检查子计划可反查总计划和所属阶段。

例如已有项目总计划 `report` 和独立任务 `charts`，可提出：

```text
$plan-relay 检查 report 当前阶段和 charts 的验收范围，确认匹配后将 charts 登记为该阶段的小目标。
$plan-relay 只读汇总项目当前阶段、尚未验收的小目标和下一步。
```

每个项目根登记一个总计划。未完成或无法核验的子任务会阻止父阶段验收；子任务全部完成也不会自动代签父阶段。旧计划不自动迁移。未登记时 `ambiguous` 列出候选 ID，可用 `check --plan ID` 或 `check --plan @root` 定向核对。备份时务必保留 `.planning/.plan-relay-index.json` 及关联计划；登记后不要用旧引擎写入。详见[登记参数与恢复规则](references/binding.md)。

## 2.6.0：临时让行不等于持续停止

配合 unattended-progress 1.11.0 和 DIY 0.8.0，普通切窗和已确认的本次手动 Esc 可分别记为 window_switch、esc_exit。120 秒后，仅协调者核实后续独立步骤才可登记恢复自动判断；不自动解锁历史记录、接管或待核，不重放中断动作。见[协议](references/binding.md)。

## 2.5.0：区分任务委托和接管后恢复

配合 unattended-progress 1.10.0 与 DIYComputer Use 0.7.0，首次单步独占用 [`desktop --coordinated --task-authorized`](references/binding.md) 记录当前任务委托，不再伪作交还。它不解除后台限制、锁定、冲突、冷却或未决尝试，也不是操作许可。沿用 v2 格式。

## 2.4.0：计划结束后仍可记录收尾结果

计划验收与宿主清理是两件事。`completed` 或 `stopped` 后，用 [closeout 协议](references/binding.md) 保存目标释放、复查清理和用户反馈。独立文件按运行编号命名，不改计划状态、版本或三份 Markdown。没有回执不能推断清理成功。

配套 unattended-progress 1.7.0 和 DIYComputer Use 0.5.2。引擎 2.4.0 沿用 v2 计划格式，不迁移旧计划。`check --run` 拒绝错配；三方协作用 `desktop --coordinated` 拒绝未锁定的首次冲突。旧调用不自动启用此检查。

## 2.3.3：区分目标续跑与定时回调

与无人值守配合时，协调者用已有 `note` 分别记录续跑来源、调度和审批状态。目标自动继续不等于定时回调；PlanRelay 不管理调度，也不触发工具审批来检查调度。详见[操作协议](references/binding.md)。

## 2.3.2：允许自动识别，默认只读

询问已有文件化计划的进度、未决提交或恢复条件时，可以由宿主自动选择 PlanRelay，仍可用 `$plan-relay` 点名。仅讨论或修改技能不查业务计划。识别本身不创建计划、不修改文件、不启动无人值守。若要值守，仍须明确调用 `$unattended-progress`。

配合 unattended-progress 1.6.0 时，分别检查包版本和引擎回执。当时的包为 2.3.3，`check.engine` 仍为 `2.3.0`，无需迁移计划。`active` 只表明计划未暂停或结束，不能证明有工作进程、持续目标或定时复查。

## 安装与调用

Windows PowerShell 示例（默认 Codex 目录）：

```powershell
git clone https://github.com/UTZSTG/PlanRelay.git "$env:USERPROFILE/.codex/skills/plan-relay"
```

已有 1.x 用户先备份并核对本地改动；使用 Git 安装且工作区干净时可在技能目录快进更新。2.0 不再需要原版脚本，不再接受 `-PlanningSkill`。在目标项目打开新对话：

```text
$plan-relay 为当前项目创建名为 report 的计划。先检查输入文件，再汇总并复核结果。每个阶段写清验收标准。
$plan-relay 只读检查 report，列出当前阶段、未决提交和下一步。
```

单独调用默认只读。`task_plan.md` 展示目标、阶段、验收证据和唯一下一步；`progress.md` 保存操作记录；`findings.md` 保存发现。**请用引擎更新，不要手改这些视图。** 备份时一并保存 `.plan-relay.json`，其中有运行号、版本、回执和未决尝试。另有 `closeout-<run_id>.json` 时一并备份。不要把含项目隐私的计划目录提交到公开仓库。

## 在空白项目中试用

以下示例会创建 `.planning/demo`，不执行任何业务任务。先确认当前目录及 `PWF_PLAN_ROOT` 设置，已有同名计划不会被覆盖。

```powershell
$cli = "$env:USERPROFILE/.codex/skills/plan-relay/scripts/relay.py"
python -I -B -X utf8 $cli init --root "$PWD" --plan demo --goal '核对报告' --phase '校验输入及行数' --phase '复核总计'
if ($LASTEXITCODE -ne 0) { throw '未创建新计划，请核对目录' }
$p = python -I -B -X utf8 $cli check --root "$PWD" --plan demo | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $p.status -ne 'verified' -or !$p.writable) { throw '计划不可写' }
python -I -B -X utf8 $cli note --root "$PWD" --plan demo --binding $p.binding --run $p.run_id --revision $p.revision --note '已列出待核项目' --next-step '比对行数'
```

每次成功写入后使用新版本。`reserve` 先保存提交意图，`receipt` 登记观察，`resolve` 在独立核实后结束尝试，`accept` 才推进阶段。断线后先 `check`：存在 `pending` 时查原作业，不重发。程序会拒绝重复事件、过期写入、错误作业号和未决提交下的阶段验收。证据是否真实仍需协调者判断。

完整命令、回执字段、暂停恢复与冲突处理见[操作协议](references/binding.md)，技能入口见 [SKILL.md](SKILL.md)。

## 2.3.1：首次冲突如何锁定

与 unattended-progress 1.4.1、DIYComputer Use 0.5.1 协作时，首次正式冲突就由协调者登记锁定，回读冷却时间和未决尝试。暂停再恢复不会交还桌面。此版只更新协作规则和测试，`check.engine` 仍为 `2.3.0`；通用 CLI 不会把每次冲突自动改成锁定，无需迁移计划。

## 2.3：桌面检测与冲突分开记录

`check.desktop` 可查看最近故障码、连续检测失败次数、上次可靠状态和恢复条件。检测不到桌面不表示用户在场，也不触发冲突冷却。上次可靠状态仅作诊断，不是操作许可。兼容旧计划；详见[操作协议](references/binding.md)。

## 2.2：分阶段显示目标

总目标保留在计划里。与 unattended-progress 1.2 配合时，可明确要求「按阶段创建并接力目标」。宿主支持时，目标栏依次显示如 `[1/2] 校验输入及行数`、`[2/2] 复核总计`。否则保留总目标并用消息报告阶段。计划引擎只保存验收证据及切换进度，不操作目标栏或唤醒会话。

`check` 新增 `phase`（阶段标题，不随下一步变化）和 `handoff`（交接记录）。普通 `accept` 用法不变。旧版计划无需迁移；启用接力后不要用旧引擎写入。断线先查[交接协议](references/binding.md)，不重放创建请求。

## 2.1：桌面等待和人工粘贴

`check` 可读回桌面偏好、连续冲突次数、恢复条件和人工交接标记。等待桌面不占提交名额；给用户粘贴内容前先登记一次人工尝试，重启或桌面恢复空闲都不会自动清除待核状态。只有独立证据才能结束核对。详见[操作协议](references/binding.md)。兼容 2.0 计划，无需迁移；本技能不监听键鼠、不接管桌面。

## 兼容与协作

- 旧三文件计划由本项目独立解析，只读检查常用阶段格式和已有摘要。不会修改原版计划、重签或调用上游脚本。已有任务先核对原作业，另建新计划需要明确授权。
- 与 [unattended-progress](https://github.com/UTZSTG/unattended-progress) 配合时，由值守协调执行、监控和验收；PlanRelay 管理状态，不会自行唤醒 Codex、点击桌面或执行项目命令。
- Windows 用户可继续用 PowerShell 7.2+ `scripts/check-plan.ps1` 做只读检查。测试使用 Python 3.10+ 和 `pwsh`，在仓库根目录运行：

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

独立流程测试只复制 `relay.py`，使用隔离 Python 和空的子进程搜索路径；兼容测试在临时目录检查旧格式与摘要。


## 许可证 / License

Copyright © 2026 [UTZSTG](https://github.com/UTZSTG).

PlanRelay 采用 [GNU 通用公共许可证第 3 版](LICENSE)（仅限第 3 版，`GPL-3.0-only`）。你可以使用、修改和分发本项目，包括商业使用。分发时须遵守 GPLv3，包括保留适用的版权和许可声明、按要求提供相应源码。项目不提供担保，完整条款见 [LICENSE](LICENSE)。

PlanRelay is free software licensed under the GNU General Public License, version 3 only. It is distributed without any warranty. See [LICENSE](LICENSE) for the full terms.

## 鸣谢 / Acknowledgements

感谢 [Ahmad Othman Ammar Adi（@OthmanAdi）](https://github.com/OthmanAdi) 和 [planning-with-files](https://github.com/OthmanAdi/planning-with-files) 的贡献者。上游项目采用 [MIT 许可](https://github.com/OthmanAdi/planning-with-files/blob/v3.28.0/LICENSE)，Copyright (c) 2026 Ahmad Adi，详见[上游引用信息](https://github.com/OthmanAdi/planning-with-files/blob/v3.28.0/CITATION.cff)。PlanRelay 的文件化规划设计受到该项目启发。2.0 独立实现，不调用、不捆绑上游源码；MIT 许可仅针对上游项目。

Thanks to Ahmad Othman Ammar Adi and the contributors to `planning-with-files`. PlanRelay is an independent, unofficial integration. Version 2 implements its own planning engine and does not require or bundle upstream code.
