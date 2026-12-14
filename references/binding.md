# 操作协议 · 2.1

在目标项目根运行 `python -I -B -X utf8 <已安装的 relay.py 绝对路径> <动作> [选项]`。默认项目根为当前目录，显式 `--root`（绝对路径）优先于 `PWF_PLAN_ROOT`，`--plan` 优先于 `PLAN_ID`。先确认选择器指向预期项目。命名计划在 `.planning/<ID>`，ID 以字母或数字开头，仅用 ASCII 字母、数字、下划线、短横线，最长 80 字符。多个命名计划必须指定 ID。根计划与命名计划并存且无有效指针时拒绝猜测；不写活动指针。不要将项目文件夹当作技能安装目录。

## 创建、检查、写入

- `init --goal 目标 --phase 阶段一 --phase 阶段二`：用户授权后在新位置初始化，阶段标题要含验收标准。返回 `saved`。每个计划只有一个 `run_id`，收尾后新任务用新 ID。
- `check [--binding 已知绑定]`：只读。退出码 0 且 `status=verified` 才继续。核对 `directory`、`plan_id`、`binding`、`mode`、`writable`、`sha256`。只有 `mode=relay` 可写；还需核对 `run_id`、`revision`、`state`、`step`、`next_step`、`pending` 和三份文件。`check` 不会自动修复或认定任务成功。
- **所有后续变更**都须携带相同选择器和 `--binding 目录摘要 --run 运行号 --revision 已读版本号`。仅退出码 0 且 `saved` 成功；每次用返回的新版本，恢复或提交前重新检查。不把过期命令换成最新版本盲目重放。`state` 为 active / paused / stopped / completed。`pause`、`resume`、`stop` 依用户指示执行；暂停后只允许明确恢复或停止，终态不重开。停止保留未决事实，不取消外部作业。
- `note --note 摘要 [--next-step 下一步]`、`finding --note 发现`：追加带 UTC 时间的非敏感单行文字，单字段不超过 2000 字符。运行范围、对话简称、首报、目标与调度状态使用 note；不要保存敏感数据。
- `accept --evidence 证据摘要`：验收当前阶段并切换下一阶段；末阶段完成后封闭运行。未决尝试、最近尝试失败或无证据则拒绝。程序不能判断证据真伪，须另行核实业务结果和范围。

## 单次提交与回执

1. 预检已获授权且未执行，`reserve --attempt 唯一尝试号 --target 目标环境 --input-version 输入版本`。成功后用 `check` 回读 `pending`，确认身份未变，重新观察后在本次连续操作内仅发送一次。只有一个未决槽；等待时可以追加独立发现与进度，但不能并发提交。断线、回调或结果不明永远先查证。
2. `receipt` 从标准输入读取一个 UTF-8 JSON 对象（不要通过命令行传原始回执）。必须恰好提供下面 13 个键，前六项逐项等于 `pending` 中的字符串：

`binding, run_id, step, target, input_version, attempt_id, event_id, observed_at, window, effect, job_id, evidence, next_check`

`event_id` 在运行内唯一，重送保持原号。`observed_at` 使用带时区的 ISO 8601 时间，不早于登记或前次观察。`window`、`job_id`、`evidence`、`next_check` 为非敏感单行摘要或 null。已知作业号不得切换或省略。DIY 仅返回 observed / uncertain / manual / blocked。只有协调者独立查证作业号与依据后可报 running。观察不会自动关闭尝试。不同来源的时间不可信时先人工核对。
3. `resolve --attempt 原尝试号 --outcome success|failed|not_sent --evidence 独立证据`，已知作业号必须另带 `--job 原作业号`。success 须核实实际结果；failed 表示确认结束且失败；not_sent 只用于明确未发出且无作业号。未知不能 resolve。失败后须先排错并获准新尝试。相同阶段、目标和输入成功后不得再提交。不要通过换标识规避检查。

## 桌面让行和人工交接（2.1）

- `check` 的 `engine` 表示当前引擎，`desktop` 是运行级偏好与最近让行记录（未设置为 null），不是许可或实时空闲证明。`desktop --mode auto|background|exclusive|locked --reason ready|busy|unknown|conflict|user|away --next-step 恢复条件` 不改变阶段、业务下一步或未决尝试。仅在状态变化时记录。`conflicts` 按连续冲突累计，成功恢复后记 ready；`cooldown_until` 保留最近冲突后 120 秒的 UTC 截止时间，不因改记 busy 而遗失；冷却期间不得用 ready 提前解锁。连续两次冲突须明确交还。用户停止桌面时记 locked；退出 locked 或首次进入 exclusive 必须有用户明确交还并带 `--handback`。该参数只记协调者声明，不能验证授权。等待不创建定时器。
- 交付人工操作内容**之前**用 `reserve --manual` 加原三个参数并回读 `pending.manual=true`。已登记尝试转人工时复用原身份写 `manual` 回执，写入前先确认不会导致重复操作。后续观察不清除该标志。不要存粘贴正文、剪贴板、原始窗口信息或凭据。
- 交接后只查原操作，不自动输入或补回车。明确撤回交接、确认未执行且无残留输入或作业号时，方可用 `resolve --outcome not_sent --withdrawn` 加原尝试号和证据；未知继续待核。独立核实成功或失败沿用原流程。交接中的计划不可用旧版引擎写入。

## 兼容与冲突

- 旧计划仅检查 `task_plan.md`、`progress.md`、`findings.md`，英文 `### Phase 1: …` 与 `- **Status:** pending` / `in_progress` / `complete`，以及已有 `.mode` 和摘要（根 `.plan-attestation`，命名目录 `.attestation`）。不是原版全部规则的复刻。无有效摘要的 gated / autonomous 计划拒绝读取为有效计划。不得自动转写、重签或关闭门控。需要继续时先结清原任务，获明确同意后将剩余工作整理为新命名计划，保留原文件，不继承授权。
- `.plan-relay.json` 是新计划的权威状态，三份 Markdown 由它生成。状态先原子替换，随后逐份刷新视图。`repair_needed` 仅表示视图仍等于上一版；核对运行、绑定、版本及原始证据，获准后调用 `repair`。它不会重发作业。`file_conflict`、状态损坏、绑定变更或其他异常时停写并保留现场，不以删除文件或强制重建解决。`.plan-relay.lock` 防止合作写入者并发更新；`busy` 先查占用，异常遗留锁须计划所有者确认后处理。
- 本地摘要、版本和锁不是身份认证，也不能约束外部程序、网络存储与界面动作。不要同时用其他工具编辑，备份时保留整个计划目录。没有跨系统的恰好一次保证。
