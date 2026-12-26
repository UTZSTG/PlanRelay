## 兼容与冲突

- 旧计划仅检查 `task_plan.md`、`progress.md`、`findings.md`，英文 `### Phase 1: …` 与 `- **Status:** pending` / `in_progress` / `complete`，以及已有 `.mode` 和摘要（根 `.plan-attestation`，命名目录 `.attestation`）。不是原版全部规则的复刻。无有效摘要的 gated / autonomous 计划拒绝读取为有效计划。不得自动转写、重签或关闭门控。需要继续时先结清原任务，获明确同意后将剩余工作整理为新命名计划，保留原文件，不继承授权。
- `.plan-relay.json` 是新计划的权威状态，三份 Markdown 由它生成。状态先原子替换，随后逐份刷新视图。`repair_needed` 仅表示视图仍等于上一版；核对运行、绑定、版本及原始证据，获准后调用 `repair`。它不会重发作业。`file_conflict`、状态损坏、绑定变更或其他异常时停写并保留现场，不以删除文件或强制重建解决。`.plan-relay.lock` 防止合作写入者并发更新；`busy` 先查占用，异常遗留锁须计划所有者确认后处理。
- 本地摘要、版本和锁不是身份认证，也不能约束外部程序、网络存储与界面动作。不要同时用其他工具编辑，备份时保留整个计划目录。没有跨系统的恰好一次保证。

## 仅显式迁移普通根计划

1. check --plan @root 只读。多项 in_progress 保留，warnings=multiple_in_progress，current_phase 是最后一项的顺序号，不代表授权或业务优先级。Next Step 跳过空行。先核实真实剩余范围、原任务已结清和目标；有门控、摘要或原生状态不迁移。
2. 在同一根执行 `adopt --plan @root --into 新ID`，只预览，核对源绑定、三文件摘要、目标、下一步及阶段顺序。最后进行中项排第一，其他未完成项保留原序。完成项及进度、发现原文只留在源和备份，不导入历史授权、回执、作业或验收结论。
3. 获准备份后，原命令追加 `--backup 预览fingerprint`，原文逐字节保存至根下 .plan-relay-backup-摘要。核对 backed_up 后展示预览与位置，等待用户明确确认迁移。
4. 仅获确认后，原预览命令追加 `--confirm 同一摘要`。只创建新命名计划，不覆盖根文件或其他计划，不建立父子关系。要求 saved、verified=true 并另行 check --plan 新ID，核对目标、阶段、绑定及独立运行号。预览或备份变化、目标已存在、中断或回读失败即停查，不盲重试。未关联时继续显式选择。
