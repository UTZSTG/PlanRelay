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
