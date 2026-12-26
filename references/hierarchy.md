## 项目层级

每个根目录可登记一个总计划。阶段由总计划的 `step` 和 `phase` 确定，同一阶段可有多个独立命名子计划。关联是该阶段必须验收的任务，不是参考资料。只用同一项目根加显式选择器写入，不把子目录当作项目根。无索引的旧计划继续独立；`ambiguous` 的 `candidates` 只列候选 ID，不代表归属。按已知绑定、任务上下文和根目录三份记录定向查询，不按目录名猜测。

1. 分别定向 `check` 两份计划，核对总目标、父阶段、身份和授权。父须 active，子须 active 或 completed；双方须为 relay 模式，无待核提交、未决交接。兼容三文件计划只读。需要补录历史成果时先确认与当前阶段确实对应。
2. 使用 `link --plan 父ID --binding 父绑定 --run 父运行 --revision 父版本 --child 子ID --child-binding 子绑定 --child-run 子运行 --child-revision 子版本`。首次登记同时指定总计划，原子写入 `.planning/.plan-relay-index.json`，不改两份计划、版本和历史回执。拒绝自关联、重复、二次归属及更换父计划。收到 saved 后重查两端；中断先查原索引，不盲重试。
3. 父计划 `hierarchy.children` 列已登记关系，`current` 只汇总当前阶段，`completed` 是本阶段完成数，`outstanding` 为未通过的子 ID。子计划 `hierarchy.project` 指向父身份，`parent_step/parent_phase` 为登记阶段，`project_state/project_step` 是父当前状态。核对目标时须查原证据，不能仅凭计数。父被暂停、停止或有待核提交时不推进子任务；子回执 project_pending 为父待核提示，不能代替双向检查。限制 note、finding、repair、恢复、接力、预留、验收与桌面 ready/独占；保留原回执对账、暂停、停止和让行。
4. 子计划未完成、已停止或无法核验（unverified）时，父阶段 `accept` 返回 `children_pending`。全部完成后仍须另行核实父阶段证据并验收。只读检查不自动写入或启动下一项。索引损坏停写并保留现场；备份须包含索引和所有关联计划。关联只追加，不能通过删除、手改索引或旧引擎绕过限制。需要改归属时先由所有者复核。
