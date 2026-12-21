# 操作协议 · 2.7

在目标项目根运行 `python -I -B -X utf8 <已安装的 relay.py 绝对路径> <动作> [选项]`。默认项目根为当前目录，显式 `--root`（绝对路径）优先于 `PWF_PLAN_ROOT`，`--plan` 优先于 `PLAN_ID`。确认选择器指向预期项目。命名计划在 `.planning/<ID>`，ID 以字母或数字开头，仅用 ASCII 字母、数字、下划线、短横线，最长 80 字符。已有根目录计划可显式指定 `--plan @root`（不用于 init）。无选择器的 check 优先读已登记总计划；没有索引时使用旧选择规则。不写活动指针。

## 创建、检查、写入

- `init --goal 目标 --phase 阶段一 --phase 阶段二`：用户授权后在新位置初始化，阶段标题要含验收标准。返回 `saved`。每个计划只有一个 `run_id`，收尾后新任务用新 ID。
- `check [--binding 已知绑定 --run 已知运行号]`：只读。退出码 0 且 `status=verified` 才继续。核对 `directory`、`plan_id`、`binding`、`mode`、`writable`、`sha256`。只有 `mode=relay` 可写；还需核对 `run_id`、`revision`、`state`、`step`、`next_step`、`pending` 和三份文件。`check` 不会自动修复或认定任务成功。
- **所有后续变更**都须携带相同选择器和 `--binding 目录摘要 --run 运行号 --revision 已读版本号`。仅退出码 0 且 `saved` 成功；每次用返回的新版本，恢复或提交前重新检查。不把过期命令换成最新版本盲目重放。`state` 为 active / paused / stopped / completed。`pause`、`resume`、`stop` 依用户指示执行；暂停后只允许明确恢复或停止，终态不重开。停止保留未决事实，不取消外部作业。
- `note --note 摘要 [--next-step 下一步]`、`finding --note 发现`：追加带 UTC 时间的非敏感单行文字，单字段不超过 2000 字符。运行范围、对话简称、首报、目标与调度状态使用 note；不要保存敏感数据。
- 协作时复用 `note` 分开记录续跑来源、目标状态、调度状态及审批结果，不新增计划字段。仅在确有专用回调时写明调度标识、到期点和处理状态；未知、待审批和已拒绝都不等于成功。记录不授予管理权限，也不能替代 `reserve` 或证明宿主已唤醒。
- `accept --evidence 证据摘要`：验收当前阶段并切换下一阶段；末阶段完成后封闭运行。未决尝试、最近尝试失败或无证据则拒绝。程序不能判断证据真伪，须另行核实业务结果和范围。

## 项目层级（引擎 2.7）

每个根目录可登记一个总计划。阶段由总计划的 `step` 和 `phase` 确定，同一阶段可有多个独立命名子计划。关联是该阶段必须验收的任务，不是参考资料。只用同一项目根加显式选择器写入，不把子目录当作项目根。无索引的旧计划继续独立；`ambiguous` 的 `candidates` 只列候选 ID，不代表归属。按已知绑定、任务上下文和根目录三份记录定向查询，不按目录名猜测。

1. 分别定向 `check` 两份计划，核对总目标、父阶段、身份和授权。父须 active，子须 active 或 completed；双方须为 relay 模式，无待核提交、未决交接。兼容三文件计划只读。需要补录历史成果时先确认与当前阶段确实对应。
2. 使用 `link --plan 父ID --binding 父绑定 --run 父运行 --revision 父版本 --child 子ID --child-binding 子绑定 --child-run 子运行 --child-revision 子版本`。首次登记同时指定总计划，原子写入 `.planning/.plan-relay-index.json`，不改两份计划、版本和历史回执。拒绝自关联、重复、二次归属及更换父计划。收到 saved 后重查两端；中断先查原索引，不盲重试。
3. 父计划 `hierarchy.children` 列已登记关系，`current` 只汇总当前阶段，`completed` 是本阶段完成数，`outstanding` 为未通过的子 ID。子计划 `hierarchy.project` 指向父身份，`parent_step/parent_phase` 为登记阶段，`project_state/project_step` 是父当前状态。核对目标时须查原证据，不能仅凭计数。父被暂停、停止或有待核提交时不推进子任务；允许按原协议核对既有回执。
4. 子计划未完成、已停止或无法核验（unverified）时，父阶段 `accept` 返回 `children_pending`。全部完成后仍须另行核实父阶段证据并验收。只读检查不自动写入或启动下一项。索引损坏停写并保留现场；备份须包含索引和所有关联计划。关联只追加，不能通过删除、手改索引或旧引擎绕过限制。需要改归属时先由所有者复核。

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

## 桌面让行和人工交接（2.3）

**2.6 临时让行（优先于下方通用冲突规则）。** 仅在协调者确认普通切窗或本次控制期间手动 Esc，且宿主允许、无持续停止或更强限制时，使用 `desktop --coordinated --mode auto --reason window_switch` 或 `--reason esc_exit`，带共同写入参数和下一条件。立即回读原绑定、运行、版本、原因、120 秒截止和不变的 pending。仅临时让行，不写 locked，不推断中断来源。明确停止可随时升级为 locked + user。旧锁、旧冲突、后台限制不得降级。

到期不是许可。协调者核对授权、原操作、独立后续步骤、宿主和新预检后，用 `desktop --coordinated --independent --mode auto --reason ready` 加共同参数和下一条件，回读后再按正常流程申请。该标志是协调者对独立性的声明，不由引擎猜测；仅接受上述两种记录，拒绝冷却中、待核或未决接力。不得补发中断动作。按运行保存，不提供跨会话全局锁服务；调用方必须核对已知跨任务限制，不能通过新建运行跳过等待。

**2.5 起的任务委托。** 协调者核实当前任务授权、目标和新的单步许可后，用 `desktop --coordinated --task-authorized --mode exclusive --reason ready` 加共同写入参数及下一条件，回读同一绑定、运行、版本和 `desktop.source=task`。仅在无记录或无冲突的 auto/exclusive（ready、busy 或 unknown 已重新检测通过）时可用；不解除后台、锁定、冷却、未决提交或未决接力。与 `--handback` 互斥。先登记模式再预留提交，等待时释放许可。source 仅记录本次声明，不作为未来授权；新任务不复制其他运行的 desktop，也不能新建运行绕过锁定。

接管或冲突后，用户新发的「继续操作 Citrix」等明确指向该目标的指令可作为交还，不要求特定措辞。核实未决操作、用户限制与冷却后才用原 `--handback`；普通恢复或值守启动不是解锁。两种声明均由协调者判断，不由引擎推断。

**三方协作比通用 CLI 更严格。** 引擎 2.4 起，三方每次 `desktop` 都加 `--coordinated`，不可在失败后去掉参数重试。此时冲突只接受锁定，不同时交还；锁定或有冲突后退出锁定、登记交还或写 ready 均要求明确交还并等冷却结束。旧引擎仍由协调者逐项核查。 首次正式许可冲突（不含新版临时让行、activity）立即让行。协调者用 `desktop --coordinated --mode locked --reason conflict --next-step '等待明确交还及冷却结束'` 加共同写入参数，立即 `check` 核对同一绑定与运行的 `mode=locked`、`reason=conflict`、`cooldown_until` 为本次记录时间后 120 秒，且原 `pending`、人工标记、作业号不变。写入失败、回读不符或旧冲突未核实，留在后台，不重放、不写 `ready`。用户明确停止桌面或已接管记 `locked + user`，保存原冷却。`resume` 或读数恢复均不代表交还；明确交还也不能缩短冷却。模式写入成功不是输入许可。

无预留时只记桌面条件，不为受阻创建业务尝试。仅对匹配的 `pending` 写回执；可能已发送时保留原尝试并按 `uncertain` 核验，不能改入口重发。诊断结束不构成 `resolve` 或 `accept` 的依据。

一次真实预检最终失败记一次 `desktop --mode auto --reason unknown --probe-error not_input_desktop --next-step '输入桌面可见后重新预检'`（示例；保留真实偏好、选择器及写入参数）。不要重复计算回调、内部采样或纯诊断。失败不占提交槽，不增加冲突，不取消已有冷却或人工交接。`--probe-error` 仅可配 `unknown`，取 DIY 0.4 原因码 `not_input_desktop`、`desktop_unverified`、`unsupported_platform`、`no_foreground`、`input_unavailable`、`ambiguous_time`、`probe_error`、`slot_unavailable`、`lease_unavailable`；缺失或未识别时协调者使用 `unspecified`。禁止传原始异常文本。

`desktop.probe_failures` 按连续失败的预检轮数计，`probe_error` 保留最近未恢复故障，`next_check` 写具体恢复条件。可靠 `busy` 或实际恢复的 `ready` 清零失败并更新 `last_reliable`（原因、模式、UTC 时间）；偏好变化不表示恢复。旧计划缺字段视为无历史证据，不凭历史发放许可。

- `check` 的 `engine` 表示当前引擎，`desktop` 是运行级偏好与最近让行记录（未设置为 null），不是许可或实时空闲证明。`desktop --mode auto|background|exclusive|locked --reason ready|busy|unknown|conflict|user|away --next-step 恢复条件` 不改变阶段、业务下一步或未决尝试。仅在状态变化或新一轮真实检测失败时记录。`conflicts` 按连续冲突累计，成功恢复后记 ready；`cooldown_until` 保留最近冲突后 120 秒的 UTC 截止时间，不因改记 busy 而遗失；冷却期间不得用 ready 提前解锁。通用 CLI 可以登记 `auto + conflict`；记录 `ready` 时若累计冲突仍达两次，另需 `--handback`。用户停止桌面时记 locked；退出 locked 或未使用上述任务委托时首次进入 exclusive 必须有用户明确交还并带 `--handback`。该参数只记协调者声明，不能验证授权。等待不创建定时器。
- 交付人工操作内容**之前**用 `reserve --manual` 加原三个参数并回读 `pending.manual=true`。已登记尝试转人工时复用原身份写 `manual` 回执，写入前先确认不会导致重复操作。后续观察不清除该标志。不要存粘贴正文、剪贴板、原始窗口信息或凭据。
- 交接后只查原操作，不自动输入或补回车。明确撤回交接、确认未执行且无残留输入或作业号时，方可用 `resolve --outcome not_sent --withdrawn` 加原尝试号和证据；未知继续待核。独立核实成功或失败沿用原流程。交接中的计划不可用旧版引擎写入。

## 兼容与冲突

- 旧计划仅检查 `task_plan.md`、`progress.md`、`findings.md`，英文 `### Phase 1: …` 与 `- **Status:** pending` / `in_progress` / `complete`，以及已有 `.mode` 和摘要（根 `.plan-attestation`，命名目录 `.attestation`）。不是原版全部规则的复刻。无有效摘要的 gated / autonomous 计划拒绝读取为有效计划。不得自动转写、重签或关闭门控。需要继续时先结清原任务，获明确同意后将剩余工作整理为新命名计划，保留原文件，不继承授权。
- `.plan-relay.json` 是新计划的权威状态，三份 Markdown 由它生成。状态先原子替换，随后逐份刷新视图。`repair_needed` 仅表示视图仍等于上一版；核对运行、绑定、版本及原始证据，获准后调用 `repair`。它不会重发作业。`file_conflict`、状态损坏、绑定变更或其他异常时停写并保留现场，不以删除文件或强制重建解决。`.plan-relay.lock` 防止合作写入者并发更新；`busy` 先查占用，异常遗留锁须计划所有者确认后处理。
- 本地摘要、版本和锁不是身份认证，也不能约束外部程序、网络存储与界面动作。不要同时用其他工具编辑，备份时保留整个计划目录。没有跨系统的恰好一次保证。
