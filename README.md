# PlanRelay · 计划接力

**继续任务前，先确认接手的是哪一份计划。** PlanRelay 是一个面向 Windows 的只读 Codex Skill。它调用已安装的 [planning-with-files](https://github.com/OthmanAdi/planning-with-files)，核对计划目录、文件格式及已有的摘要记录，帮助你在中断或切换项目后避免接错任务。

**调用名** `$plan-relay` · **版本** `1.0.0` · **环境** Windows / PowerShell 7.2+

## 安装

先按上游说明安装 `planning-with-files`（验证基线 v3.28.0），再将本仓库克隆到它的同级目录。使用默认 Codex 目录时，在 PowerShell 运行：

```powershell
git clone https://github.com/UTZSTG/PlanRelay.git "$env:USERPROFILE/.codex/skills/plan-relay"
```

自定义安装时，请保留文件夹名 `plan-relay`。如果已有同名目录，先核对本地改动，不要直接覆盖。打开目标项目，在新对话中选择 **PlanRelay · 计划接力**。

## 使用

```text
$plan-relay 只读检查当前计划，列出未决提交和恢复前还需要确认的事项。
```

例如，昨天的任务在等待计算结果，今天项目里又多了一份计划。PlanRelay 不会凭修改时间猜测该继续哪一份。若有多个候选，请先确认正确的 `PLAN_ID`。即使计划匹配，也应查看原任务编号和回执后再决定是否继续。

### 从 PowerShell 检查

在目标项目根目录执行。若设置了 `PWF_PLAN_ROOT` 或 `PLAN_ID`，先确认它们指向本次项目和计划。

```powershell
$check = "$env:USERPROFILE/.codex/skills/plan-relay/scripts/check-plan.ps1"
$first = & $check | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $first.status -ne 'verified') { throw "检查未通过：$($first.status)" }
$first | Select-Object plan_id, mode, attested, binding, sha256

# 在同一会话中复查：若换了目录，拒绝继续。
& $check -ExpectedBinding $first.binding
```

只有退出码为 `0` 且 `status` 为 `verified` 才表示脚本检查通过。`binding` 标识目录；`sha256` 标识当时的 `task_plan.md` 内容。两者都不是用户授权、互斥锁或作业成功的证据。原始 JSON 含本地路径，分享前请脱敏。

| 结果 | 建议 |
| --- | --- |
| `ambiguous` / `unresolved` | 核对候选计划与活动指针，不自动切换。 |
| `binding_changed` | 暂停恢复，检查是否切换了项目或计划。 |
| `missing_file` / `invalid_format` | 请计划所有者检查三份规划文件和阶段格式。 |
| `attestation_missing` / `attestation_mismatch` | 复核原计划和摘要，不自动重签。 |

## 协作边界

PlanRelay 可以独立使用，不依赖桌面插件。脚本只核对文件和绑定；Skill 再结合 `task_plan.md`、`progress.md` 和 `findings.md` 说明恢复条件。它不写计划、不自动提交任务，也不创建目标或定时唤醒。与支持 PlanRelay 的 [unattended-progress](https://github.com/UTZSTG/unattended-progress) 搭配时，由后者管理进度和验收。详见[技能入口](SKILL.md)和[交接规则](references/binding.md)。

## 测试

同级安装后，在本仓库根目录使用 Python 3 和 `pwsh` 执行：

```powershell
python -B -X utf8 tests/test_binding.py -v
```

测试调用本机已安装的规划脚本，在临时目录构造计划，并比较检查前后的文件内容。它不启动桌面操作或调度。

## 许可证 / License

Copyright © 2026 [UTZSTG](https://github.com/UTZSTG).

PlanRelay 采用 [GNU 通用公共许可证第 3 版](LICENSE)（仅限第 3 版，`GPL-3.0-only`）。你可以使用、修改和分发本项目，包括商业使用。分发时须遵守 GPLv3，包括保留适用的版权和许可声明、按要求提供相应源码。项目不提供担保，完整条款见 [LICENSE](LICENSE)。

PlanRelay is free software licensed under the GNU General Public License, version 3 only. It is distributed without any warranty. See [LICENSE](LICENSE) for the full terms.

## 鸣谢 / Acknowledgements

感谢 [Ahmad Othman Ammar Adi（@OthmanAdi）](https://github.com/OthmanAdi) 和 [planning-with-files](https://github.com/OthmanAdi/planning-with-files) 的贡献者。上游项目采用 [MIT 许可](https://github.com/OthmanAdi/planning-with-files/blob/v3.28.0/LICENSE)，Copyright (c) 2026 Ahmad Adi，详见[上游引用信息](https://github.com/OthmanAdi/planning-with-files/blob/v3.28.0/CITATION.cff)。PlanRelay 是独立的非官方集成，不捆绑上游源码；上述许可说明仅针对上游项目。

Thanks to Ahmad Othman Ammar Adi and the contributors to `planning-with-files`. PlanRelay is an independent, unofficial integration. It calls the separately installed upstream tools without bundling or modifying their source.
