# 操作协议：核心

在目标项目根运行 `python -I -B -X utf8 <已安装的 relay.py 绝对路径> <动作> [选项]`。默认项目根为当前目录，显式 `--root`（绝对路径）优先于 `PWF_PLAN_ROOT`，`--plan` 优先于 `PLAN_ID`。确认选择器指向预期项目。命名计划在 `.planning/<ID>`，ID 以字母或数字开头，仅用 ASCII 字母、数字、下划线、短横线，最长 80 字符。已有根目录计划可显式指定 `--plan @root`（不用于 init）。无选择器的 check 优先读已登记总计划；没有索引时使用旧选择规则。不写活动指针。

## 创建、检查、写入

- `init --goal 目标 --phase 阶段一 --phase 阶段二`：用户授权后在新位置初始化，阶段标题要含验收标准。返回 `saved`。每个计划只有一个 `run_id`，收尾后新任务用新 ID。
- `check [--binding 已知绑定 --run 已知运行号]`：只读。退出码 0 且 `status=verified` 才继续。核对 `directory`、`plan_id`、`binding`、`mode`、`writable`、`sha256`。只有 `mode=relay` 可写；还需核对 `run_id`、`revision`、`state`、`step`、`next_step`、`pending` 和三份文件。`check` 不会自动修复或认定任务成功。
- **所有后续变更**都须携带相同选择器和 `--binding 目录摘要 --run 运行号 --revision 已读版本号`。仅退出码 0 且 `saved` 成功；每次用返回的新版本，恢复或提交前重新检查。不把过期命令换成最新版本盲目重放。`state` 为 active / paused / stopped / completed。`pause`、`resume`、`stop` 依用户指示执行；暂停后只允许明确恢复或停止，终态不重开。停止保留未决事实，不取消外部作业。
- `note --note 摘要 [--next-step 下一步]`、`finding --note 发现`：追加带 UTC 时间的非敏感单行文字，单字段不超过 2000 字符。运行范围、对话简称、首报、目标与调度状态使用 note；不要保存敏感数据。
- 协作时复用 `note` 分开记录续跑来源、目标状态、调度状态及审批结果，不新增计划字段。仅在确有专用回调时写明调度标识、到期点和处理状态；未知、待审批和已拒绝都不等于成功。记录不授予管理权限，也不能替代 `reserve` 或证明宿主已唤醒。
- `accept --evidence 证据摘要`：验收当前阶段并切换下一阶段；末阶段完成后封闭运行。未决尝试、最近尝试失败或无证据则拒绝。程序不能判断证据真伪，须另行核实业务结果和范围。

按需读：[父子关系与写入限制](hierarchy.md) · [桌面让行](desktop.md) · [旧计划迁移、修复与冲突](legacy.md)。先核对冲突、锁定和父级限制。

## 独立收尾（2.4）

仅绑定同一次已获授权的运行，`check --binding … --run …` 确认终态及最新 `revision`。2.4 引擎提供 `closeout.count` 和 `closeout.last`，无记录为 0 和 null。`completed` 时 `step`、`phase`、`handoff`、`pending` 均应为 null，不再按活动阶段校验。`stopped` 可能仍有未决尝试，不可视为完成。仅询问状态时只读。

- `closeout` 带原选择器、绑定、运行、终态版本、`--after` 已读条数、`--goal-status`、`--schedule-status` 和 `--evidence` 非敏感单行摘要。目标为 `released`（本次完成回执及空位已核实）、`retained`（仍保留）、`none`（本次未建）或 `unknown`。复查为 `deleted`（已核实删除）、`none`（本次未安排）、`cleanup_pending`（清理待办）或 `unknown`。未知不当作成功。用户补充写明来源和事实，不包含原始输入。
- 唯一例外：此动作不更改计划版本、状态、视图或未决项，只在计划目录内原子更新 `closeout-<run_id>.json`。记录原状态摘要、结束时间、已验收数和总阶段数；保留以前的每条事件。`saved` 后重查同一版本、条数加一及最新事件。重复、过期或中断先核实，不换条数重放。对已有记录仅在有新证据且获准时补充；未获授权、旧引擎或回执异常时只在对话报告。不把本地记录当作实时宿主证明或授权。

## 阶段目标接力（可选，2.2）

`check` 的 `goal` 始终是总目标；`phase` 是当前阶段原文（完成后为 null），`next_step` 可细化。`handoff` 属于本绑定和运行，默认 null，独立于业务 `pending`。以下动作同样需要选择器、绑定、运行和最新版本。

1. 仅非末阶段、核实原生阶段目标及下一阶段授权后，`accept --evidence 验收依据 --handoff 原目标标识` 在同一状态写入中保存验收、下一阶段和 `prepared`。回读 `previous`、`step` 及下一阶段，再由协调者处理旧目标。末阶段仅用普通 `accept`，完成后不创建新目标。
2. 旧目标完成已证实、目标槽确认为空后，`handoff --outcome creating --evidence 完成及空槽依据`。只在本次连续操作写入成功并回读后允许协调者发起一次创建。恢复时若已是 `creating`，先核实实际结果，不重发。
3. 宿主回读匹配且活动后，`handoff --outcome active --evidence 新目标标识及回读依据`。明确无法切换且已排除未知效果时，可从 `prepared` 或 `creating` 写 `handoff --outcome fallback --evidence 原因及实际显示方式`。暂停、冲突和不明结果不能降级绕过。
4. `prepared` / `creating` 期间拒绝 `reserve` 和再次 `accept`；可记录、暂停和停止。`active` / `fallback` 只表示最后一次核实，下一次验收替换或清除，历史保留在进度中。引擎不能核实宿主或授予权限。仅用 2.2+ 的兼容引擎写接力中的计划。

## 单次提交与回执

1. 预检已获授权且未执行，`reserve --attempt 唯一尝试号 --target 目标环境 --input-version 输入版本`。成功后用 `check` 回读 `pending`，确认身份未变，重新观察后在本次连续操作内仅发送一次。只有一个未决槽；等待时可以追加独立发现与进度，但不能并发提交。断线、回调或结果不明永远先查证。
2. `receipt` 从标准输入读取一个 UTF-8 JSON 对象（不要通过命令行传原始回执）。必须恰好提供下面 13 个键，前六项逐项等于 `pending` 中的字符串：

`binding, run_id, step, target, input_version, attempt_id, event_id, observed_at, window, effect, job_id, evidence, next_check`

`event_id` 在运行内唯一，重送保持原号。`observed_at` 使用带时区的 ISO 8601 时间，不早于登记或前次观察。`window`、`job_id`、`evidence`、`next_check` 为非敏感单行摘要或 null。已知作业号不得切换或省略。DIY 仅返回 observed / uncertain / manual / blocked。只有协调者独立查证作业号与依据后可报 running。观察不会自动关闭尝试。不同来源的时间不可信时先人工核对。
3. `resolve --attempt 原尝试号 --outcome success|failed|not_sent --evidence 独立证据`，已知作业号必须另带 `--job 原作业号`。success 须核实实际结果；failed 表示确认结束且失败；not_sent 只用于明确未发出且无作业号。未知不能 resolve。失败后须先排错并获准新尝试。相同阶段、目标和输入成功后不得再提交。不要通过换标识规避检查。
