# ZZMES 数据库设计

本册供开发、数据核对与业务追溯使用。按业务问题先看第 1 至 9 节，按表查字段可直接点下表。操作条件与业务实例见[业务逻辑](ZZMES%20业务逻辑.md)，跨模块调用见[后端开发规范](ZZMES%20后端开发规范.md)，验证方案见[测试与验收规范](ZZMES%20测试与验收规范.md)。

| 主题 | 数据表速查 |
|---|---|
| 组织与生产目录 | [生产部门](#db-department) · [车间组](#db-group) · [车间](#db-workshop) · [工人和加工商](#db-worker) · [工艺](#db-process) · [工序定义](#db-product-operation-node) · [仓位](#db-warehouse-bin) |
| 账户与访问控制 | [登录账户](#db-users) · [权限字典](#db-permission) · [部门可授权项](#db-department-permission) · [账户自定义权限](#db-user-permission) · [账户范围](#db-user-scope) · [登录会话](#db-user-sessions) |
| 客户、产品与工程流程 | [客户](#db-customer) · [工程产品](#db-product) · [产品表面效果](#db-product-finishing) · [版本](#db-product-version) · [客编映射](#db-product-mapping) · [配件档案](#db-product-part) · [表面效果配件用量](#db-product-part-bom) · [装配体](#db-product-assembly) · [装配配方](#db-product-assembly-bom) · [物料目录](#db-product-material) · [工程流程图](#db-product-route) · [流程节点](#db-product-route-node) · [流程连线](#db-product-route-edge) · [工艺路线版本](#db-process-set) · [工艺步骤](#db-process-set-member) |
| 订单、计划与任务 | [客户订单](#db-customer-order) · [订单明细](#db-customer-order-item) · [生产与补料计划](#db-production-plan) · [生产与补料明细](#db-production-plan-item) · [备料计划](#db-stocking-plan) · [备料明细](#db-stocking-plan-item) · [工序任务](#db-operation-task) |
| 物料身份、进度与余额 | [物料总量](#db-stock) · [进度快照](#db-stock-progress) · [已完成工序](#db-stock-progress-operation) · [已完成工艺](#db-stock-progress-process) · [工序余额](#db-stock-in-operation) · [在仓余额](#db-stock-in-warehouse) · [在单余额](#db-stock-in-document) · [在单来源明细](#db-stock-in-document-item) · [来源剩余量](#db-stock-source-balance) · [消耗谱系](#db-material-stock-consumption) |
| 派工、换件与检验 | [派工单](#db-assignment) · [派工投入](#db-assignment-item) · [返修单](#db-repair) · [返修主料](#db-repair-source) · [返修更换配件](#db-repair-item) · [加工记录](#db-processing-record) · [送检单](#db-inspection) · [送检来源](#db-inspection-source) · [派检单](#db-quality-assignment) · [检验结果](#db-inspection-result) · [判定产出](#db-inspection-result-output) |
| 申请、移动、外购和销售 | [领料申请](#db-material-request) · [领料申请明细](#db-material-request-item) · [物料移动单](#db-material-move) · [物料移动明细](#db-material-move-line) · [外购采购记录](#db-purchase-order) · [外购分次收货](#db-purchase-receipt) · [销售出库单](#db-sales-shipment) · [出库订单行分配](#db-sales-shipment-item) · [出库库存明细](#db-sales-shipment-line) |
| 记账与冲销 | [操作流水头](#db-operation-ledger) · [操作分录](#db-operation-ledger-line) · [撤回关系](#db-operation-reversal) |

## 1 基线、证据与读法

本册以分域后的 SQL、ORM 和表所有权清单为结构基线。对象统计按工程产品表面效果编号与表面效果分离后的重建结构更新。当前开发环境 PostgreSQL 18.4，数据库 `zzmes`。统计只覆盖应用对象，不含系统目录、内建函数、内部外键触发器与个人数据。下次变更以实际环境和对应版本为准，不能用此快照推断别的服务器已完成迁移。

| 对象 | 当前数量 | 核对方式 |
|---|---:|---|
| public 普通表、字段 | 68、488 | 按下方数据字典汇总，含装配体备注 `product_assembly.remark` |
| 主键、唯一约束、外键 | 68、70、225 | 逐表列出组合键、删除动作及可延迟属性 |
| 非空、检查、约束触发器 | 368、170、3 | 非空按字段标注，约束触发器同时计入触发器总数 |
| 索引 | 345 | 含主键与唯一约束配套索引，独立创建 207 项，快照未发现无效索引 |
| 业务触发器、函数 | 92、41 | 触发器均为正常启用状态，41 份函数体均能在重建 SQL 中定位 |
| 视图、序列 | 20、27 | public 两个权限视图，mes_active 十八个有效事实视图。26 个标识列序列及一个流水序列 |
| 枚举 | 0 个用户定义枚举类型 | 受限值使用文本检查、目录引用或应用枚举 |

`scripts/checks/check_backend.py --schema-only` 在本次工作树通过，核对的是重建 SQL、ORM 和约束契约。数据库字典由实际系统目录另行提取。静态检查不能代替逐条触发器的写入验证。重建和回归结果见[实施记录](../MODIFICATION.md)。建表代码见 [schema](../database/schema)，SQL 与 ORM 的检查入口见 [check_backend.py](../scripts/checks/check_backend.py)，注册清单见 [core/schema_registry.py](../backend/src/core/schema_registry.py) 和 [ownership.py](../backend/src/modules/ownership.py)。

**快照与种子的区别。** 生产组织目录有 8 个部门、3 个组、21 个车间，工序目录 17 项、仓位 8 个。历史快照中有 10 个产品、3 张订单、8 张生产计划头。完整重建只会从[示例种子](../database/seed/demo)创建 1 个产品、1 张订单、1 张生产计划、13 个工序任务及订单和计划的创建流水。权限总字典 137 项，部门授权目录 359 行、135 个不同动作。仅留在总字典的 `grinding:report:view` 和 `grinding:report:export` 不作为新计件或计时权限。切勿按名称推断岗位或为迁移方便批量授予新权限。

**读字典。** 每张表先说明一行代表什么、谁在什么时候写入及其限制，再列全部物理列和反向引用。展开“约束、索引和触发器”查真实名称和定义，约束按“对象名 + 定义”摘录，不能将该段当作重建脚本执行。普通外键未写删除动作时采用 PostgreSQL 默认 NO ACTION；延迟外键仍须在提交前满足。生成列标记 s 表示存储型。默认栏的「—」表示无库端默认表达式，字段是否必填还要结合可空性和条件约束。表间间接引用、业务枚举和流程选择另见下文。

## 2 从业务单号找到数据

### 核心实体关系

下图聚焦有外键保障的主要关系，省略复合键中的重复上下文字段。计划行到任务使用带类型的引用，见下方路径表。

```mermaid
erDiagram
    customer ||--o{ customer_order : "customer_code"
    customer_order ||--o{ customer_order_item : "order_no"
    customer_order ||--o{ production_plan : "order_no"
    production_plan ||--o{ production_plan_item : "plan_no"
    customer_order_item ||--o{ production_plan_item : "order_item_id"
    product_version ||--o{ production_plan_item : "version"
    product_version ||--o{ operation_task : "version"
    operation_task ||--o{ assignment : "task_id"
    operation_task ||--o{ inspection : "task_id"
    operation_task ||--o{ stock_in_operation : "task_id"
    stock ||--o{ stock_in_operation : "stock_id"
    stock ||--o{ stock_in_document : "stock_id"
    stock ||--o{ stock_in_warehouse : "stock_id"
    stock_in_warehouse ||--o{ sales_shipment_line : "stock_in_warehouse_id"
    customer_order_item ||--o{ sales_shipment_item : "order_item_id"
    sales_shipment ||--o{ sales_shipment_item : "shipment_no"
    sales_shipment_item ||--o{ sales_shipment_line : "shipment_no + order_item_id"
```

### 业务流向

```mermaid
flowchart LR
  C[客户订单行] --> P[生产计划行]
  P --> S[补料计划行]
  P --> T[工序任务]
  S --> T
  B[备料计划行] --> T
  E[工程版本和流程节点] --> T
  T --> A[派工或返修]
  A --> R[加工记录]
  R --> Q[自检或送检]
  T --> Q
  Q --> D[判定产出]
  D --> M[回料或入库]
  W[在仓余额] --> H[发料]
  H --> F[在单余额]
  M --> F
  F --> O[工序余额]
  F --> W
  O --> A
  W --> X[销售出库行]
  X --> C
```

图中箭头表示业务依赖或流向。分组关系图仅选组内主要外键，省略通用审计、自引用和跨组连接。左端是被引用表，右端是引用表，圆圈表示可选，叉形表示可多行。组合键标首列以便查找，实际连接必须使用完整键。跨组核对时使用下列路径。

| 问题 | 连接路径和判断 |
|---|---|
| 计划用的是哪版图 | 计划行的 product_code、finishing_code、version → product_version → product_route。任务用 route_id、node_code 找节点，不能只按工序编码找 |
| 补料补哪一项 | 计划头 source_plan_no 指原生产计划；明细 source_plan_item_id 指原行。核对原单、厂编、订单行和来源，补料不可再作为补料来源 |
| 某一任务属于谁 | operation_task.plan_type 决定 plan_id 指 production_plan_item.id 或 stocking_plan_item.id。两表主键可能重号。补料沿用 production 分支。由触发器验证多态引用 |
| 一批工序料加工到哪一步 | stock_in_operation → stock_progress → stock_progress_operation / stock_progress_process。先分别聚合，再按进度合并；已加工工序与工艺不可直接交叉相乘 |
| 哪位工人做、谁录入 | assignment 或 repair 的 worker_code 指执行者，quality_assignment.inspector_worker_code 指检验者。inspection_result.created_by 和流水 actor_id 指登录账户 |
| 哪一笔需要返修 | inspection_result.no → repair.source_inspection_result_no → repair_source。过程结果可沿 processing_record 回查派工；主流程来源按 inspection_source 和流水拆解 |
| 已发未收的实物在哪 | 送检单号或移动单行号 → stock_in_document_item → stock_in_document。剩余看余额，来源看 source_ledger_line_id，转入看 credit_line_id |
| 哪张出库单交付了订单 | customer_order_item.id → sales_shipment_item → sales_shipment_line，按 shipment_no 和 order_item_id 同时关联，再查 confirmed_ledger_no 的交货分录 |
| 为什么原单能查到但不在待办 | 查 public 原事实的 reversed_by、发收时间和 operation_reversal。业务读取有效视图，审计读取历史；完成、取消、撤回分别判断 |

## 3 数据类型、身份与状态

- 业务档案用 `code`，业务单据用 `no`，单内顺序用 `line_no`，表内技术主键用 `id`。编码与单号不按整数解析。厂编、表面效果编号、版本分列，表面效果名称不参与键值拼接，网页的组合显示值不能拆字符串作为关联依据。
- 技术主键多为 bigint 标识列。数量通常为 bigint，常见上限 9,007,199,254,740,991。正数、允许零及有符号分录的边界以逐表 CHECK 为准。部件用量、成套产量、来源份额和交货件数是不同统计量。
- `numeric(14,2)` 为工艺单价，可保留 12 位整数。加工工时用 `numeric(12,4)`。应用在提交前检查精度，不能依赖数据库隐式舍入。零价与缺失价格分开，未记录工时、时薪、质检单价不反推。
- 业务日期用 date。事件时刻用带时区时间戳，跨日查询按业务时区换算边界。绘图位置用双精度数，展示属性、草稿和幂等响应使用 JSONB。权限、库存、BOM、来源和正式流程关系均有独立结构。
- 账户修订值、工程修订值和计划修订值用于识别并发更新；它们与版本、路线版本、单据号、UUID 请求号分工不同。序列可能跳号，不能通过相邻号码推断前后关联。

| 字段或组合 | 值和含义 | 使用边界 |
|---|---|---|
| users.role | system_admin 系统管理、engineer 工程、business 业务、planner 计划、production 生产 | 无主管或文员岗位列；是否启用、范围与动作另查 |
| user_scope.scope_type | operation 工序、warehouse 仓位 | 缺少应有范围不能默认扩大为全部门 |
| worker.pay_type | piece 计件、time 计时 | 质检工人受单独校验；工人不拥有业务登录角色 |
| product_version.state | draft 草稿、published 已发布 | 未完成图可留草稿，正式任务不得依赖草稿 JSON |
| product_route_node.node_kind | part 配件、operation 工序 | QC、外购入库、仓库节点再按工序定义识别 |
| product_material.item_kind | part 配件、assembly 装配体、finished 成品 | 装配配方子项只允许前两种，子装配体用量固定为 1 |
| process_set.scope_kind | department 部门、group 车间组 | 还要具备工序资格。工艺归属与路线适用范围不等同 |
| process_set_member.inspection_after | self 自检，或 OP-QC-IQC、OP-QC-IPQC、OP-QC-FQC、OP-QC-OQC、OP-QC-LINE | NULL 表示末道交主流程检验的衔接，不能解释成任意免检 |
| customer_order.status | draft 草稿、published 已发布、cancelled 已取消、completed 已完成、closed 已结单 | 交齐和人工结单分开；上游单号不参与查重或交付 |
| production_plan / stocking_plan.status | draft、published、completed、cancelled | 冻结是生产计划行属性，不增设计划头冻结状态 |
| stock_in_operation.work_status | idle 空闲、processing 加工、pending_inspection 待检、inspecting 检验中、pending_repair 待返修、pending_transfer 待流转、pending_handoff 待交接、pending_scrap 待报废 | 是库允许的值，不表示每个值均有独立按钮。实际在单量单独存放 |
| quality_status | unclassified 未判定、passed 合格、repair 返修、scrap 报废 | 质量和作业状态不同；遗失不形成库存 |
| inspection.inspection_type | process 过程、main 主流程、freeze 冻结转仓 | 过程与冻结使用原任务作为 qc_task_id，主流程为不同任务。复检不增加第四种分类 |
| material_move.move_type | requisition 仓库发料、operation_transfer 工序移料、return_transfer 回料、warehouse_in 合格入库、scrap_in 报废入库 | 送检由 inspection 管理，销售由 sales_shipment 管理。无需查旧交接单 |
| result_type | passed 合格、repair 返修、scrap 报废 | 回料按结果类型分行，遗失只记数量和流水 |

## 4 三类余额、谱系和计量

[余额键](../backend/src/modules/planning/materials/stock_keys.py)与下列唯一维度对应。相同维度可合并，质量、工序进度、人员或来源限制不同的实物不能按显示名称直接合成可操作数。

| 层次 | 对应键 | 核对要点 |
|---|---|---|
| 物料身份 | product_code + finishing_code + version + item_code | 同厂编不同版本是不同物料，允许混版销售也不改身份 |
| 工序内 | stock_id + task_id + department_code + progress_id + processing_worker_code + inspection_worker_code + work_status + quality_status | 唯一约束对 NULL 使用 NULLS NOT DISTINCT，两个无人持有的同维度余额不会因人员为空而重复 |
| 仓库 | stock_id + warehouse_code + progress_id + quality_status | 转仓更换仓位，保留进度和质量，仓库页数量不等于某个任务可领数 |
| 在单 | created_ledger_no + stock_id | 同单同物料可共用余额，明细按原来源分开。不同单不混 |
| 来源余量 | source_ledger_line_id | 记录哪笔正分录尚余多少，FIFO 按可用来源分录 ID 升序分配 |
| 消耗边 | source_ledger_line_id → consumer_ledger_line_id → output_ledger_line_id | 消耗与产出不必一比一。来源、扣减和产出方向不可互换 |

**示例，以下数字用于推演。** 仓库同一余额有两笔来源 50 和 7。申请 55 不动库存，实际发 53 时按 50 和 3 取份额，仓余 4、在单 53。接收 51 并填短少说明后，在单减 53、工序增 51、遗失 2，总实物由 57 变 55。若在接收前取消，恢复原仓 50 和 3 的来源份额，不新增 53 件无来源库存。若接收已完成，必须判断是否存在下游消耗和撤回资格，不能直接把单改成未收。

| 事件 | 分录与核对方式 |
|---|---|
| 派工持料 | 工序空闲位置减，人员持料位置增。装配投入按 BOM 子件计量，目标按套计量；加工转换不能用所有物料数量相加要求守恒 |
| 检验 | 合格 + 返修 + 报废 + 遗失 = 本次判定基数。接收已短少时用实收，不能再把同一短少计入判定遗失 |
| 回料 | 一张 material_move 可同时有 passed 和 repair 两类行。每行单独实收，计算同单在单量先按余额去重，禁止联明细后重复累计余额 |
| 返修 | 同一物料可共用余额，派工列表按检验结果和在工返修单拆开。比较某结果的返修量与其有效已派量，不能用整行工序库存代替 |
| 仓库直接转仓 | 同一事务内调出和调入。按转入一侧合计，避免多笔来源与目标重复；不生成跨部门待接收单 |
| 外购 | 每批 received = accepted + returned。采购数量来自采购头，累计各有效批次，不能按收货行重复加采购数。全退时实收为零 |
| 销售 | 开单不占量。确认时各仓库存扣减，订单行交货数增加，分别形成物料分录和交货分录。整笔撤回不能只恢复库存 |
| 无实物操作 | 建订单、计划等可有流水头而无数量分录。查操作历史以头为起点，不能用内连接分录漏掉这些记录 |

实现路径包括 [FIFO 及来源选择](../backend/src/modules/planning/materials/facts.py)、[在单记账](../backend/src/modules/planning/handoffs/stock.py)、[返修换件](../backend/src/modules/planning/execution/replacements.py)、[转仓](../backend/src/modules/planning/warehouse/transfer.py)与[返修列表拆分](../backend/src/modules/planning/execution/workshop_queries.py)。

## 5 写入、事务与并发

1. 应用先校验登录身份、动作和范围，写入校验请求与 CSRF。由 [run_operation](../backend/src/modules/planning/ledger/operations.py) 管理的命令锁定账户与请求号组合，查相同 actor_id、request_id。摘要相同重放已保存结果，参数、动作或授权范围不符则冲突，不再次扣料。不能把该机制外推为每个档案接口均写业务流水。
2. 普通命令通过共享事务屏障，撤回和单据取消用独占侧检查下游。流水号由 operation_ledger_no_seq 取值组合为 L-序号，取号并非提交。调用方先保护相关主单、计划、任务与操作资格，再声明根对象及完整记账批次。
3. [prepare_batch](../backend/src/modules/planning/ledger/posting.py) 验证批次、发现来源、锁余额、锁来源。净变化的 stock 按 ID 有序锁定；[余额层](../backend/src/modules/planning/materials/stock.py)按统一维度锁处理并发首次创建，唯一约束冲突后重读并核实维度。准备结果限同一会话、事务和原批次。
4. post_batch 先模拟数量和来源变化，写分录、来源和消耗边，更新三类余额与总量。涉及销售时同步写交货投影及对应分录。封账前 flush 不等于提交。部分外键延迟到事务末检查，允许事实先引用预分配的流水号。
5. 记账成功后封账形成操作头，触发器限制后续追加、改写与删除。异常回滚整个业务事务。冻结、派工、订单状态等操作不能只凭列表按钮决定，提交须锁后重验。
6. [撤回规则](../backend/src/modules/planning/ledger/reversal_rules.py)确定动作是否可退，[反向记账](../backend/src/modules/planning/ledger/reverse_posting.py)核对可恢复的来源和下游消耗，写冲销关系及反向影响。旧事实保留审计。标记 reversed_by 的对象应查 operation_reversal.reversal_ledger_no，不把它联到 users。

**修改与删除边界。** 档案及配置走所属模块的编辑、启停、版本化规则。工程草稿和未被引用的工艺路线经校验可编辑，已被任务引用时另存新版。计划行身份受引用保护，日期和允许变更的配置走专用命令。发收确认是受保护的里程碑。事实及来源表不提供随意改删的业务入口，余额数量仅随合法操作变化。无删除触发器不构成删除许可。会话有自己的失效清理周期，不将会话生命周期套用于工人和业务事实。

## 6 视图、序列与授权

[数据库会话](../backend/src/core/database.py)在普通事务设置本地 search_path 为 mes_active、public。历史会话通过 ledger_history 分支读取完整事实。连接外部 SQL 客户端时请显式写模式名。有效视图仅判断撤回关系，不能替代部门、工序、仓位及动作过滤。

| 视图 | 口径 |
|---|---|
| public.user_operation_node | 按 user_id 取同部门所选工序。仓库账户有合法仓位时展开仓库工序，仍需按具体仓位过滤 |
| public.user_workshop | 按工序所属部门、组或指定车间展开启用车间，多选取并集并去重。仓位不产生车间授权 |
| mes_active.assignment | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.assignment_item | 明细所属的 assignment 必须仍在有效视图中 |
| mes_active.inspection | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.inspection_result | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.inspection_result_output | 明细所属的 inspection_result 必须仍在有效视图中 |
| mes_active.inspection_source | 明细所属的 inspection 必须仍在有效视图中 |
| mes_active.material_move | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.material_move_line | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.material_request | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.material_request_item | 明细所属的 material_request 必须仍在有效视图中 |
| mes_active.processing_record | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.quality_assignment | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.repair | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.repair_item | 明细所属的 repair 必须仍在有效视图中 |
| mes_active.repair_source | 明细所属的 repair 必须仍在有效视图中 |
| mes_active.sales_shipment | 同名 public 表的 reversed_by IS NULL 行 |
| mes_active.sales_shipment_item | 明细所属的 sales_shipment 必须仍在有效视图中 |
| mes_active.sales_shipment_line | 明细所属的 sales_shipment 必须仍在有效视图中 |

**序列清单。** 除独立流水序列外，标识列使用所属表的序列生成 ID，禁止用 MAX(id)+1 分配。以下只列对象名，不读取当前序列值。

```text
assignment_item_id_seq
customer_order_item_id_seq
inspection_result_output_id_seq
material_move_line_id_seq
material_request_item_id_seq
material_stock_consumption_id_seq
operation_ledger_line_id_seq
operation_ledger_no_seq
operation_task_id_seq
process_set_id_seq
product_assembly_bom_id_seq
product_assembly_id_seq
product_route_id_seq
production_plan_item_id_seq
repair_item_id_seq
repair_source_id_seq
sales_shipment_line_id_seq
stock_id_seq
stock_in_document_id_seq
stock_in_document_item_id_seq
stock_in_operation_id_seq
stock_in_warehouse_id_seq
stock_progress_id_seq
stock_progress_process_id_seq
stocking_plan_item_id_seq
user_sessions_id_seq
users_id_seq
```

## 7 约束、触发器与索引

- 单行范围和互斥关系由 CHECK、非空、生成列保证；跨表身份优先组合外键。例如计划行与订单行同时带 order_no，防止引用另一张订单。任务的多态计划引用、工序匹配、来源和数量守恒需额外函数。
- 触发器的具体表、事件、时机、参数见各表展开区。延迟约束触发器 inspection_source_reference、result_output_reference、document_line_quantity 允许一次提交内先后写齐互相依赖的行，验证回滚场景时需走到约束检查点。未触发提交的回滚不证明全部延迟校验通过。
- 流程图是否合法、末步衔接哪道 QC、可申请额度、工人候选、整笔返修、谁有资格发收、如何展示按钮，由应用按上下文决定。数据库的上限检查不能替代业务要求的“必须一次办完”。例如 check_repair_reference 检查累计有效数量，提交仍须核实本次等于剩余量。
- 每张表的主键和唯一约束已有配套索引。查询先按授权和条件缩小范围，再使用稳定排序和唯一补键。operation_task 的部门、日期、ID 适合部门排产，operation_ledger 的部门、操作时间倒序、单号倒序适合部门流水，另有跨部门时间索引及对象索引。可空引用的部分索引只在谓词能推出索引条件时适用。不能承诺任意关键字搜索或排序均能命中索引。
- 多个一对多关系先按目标维度聚合。应分别核对返回总量、首尾页、相同日期及空日期、权限范围和汇总口径，再讨论索引。函数、触发器和索引基线与 [约束目录](../database/constraint_catalog.json) 一起维护。

| 函数及返回类型 | 责任 | 基线位置 |
|---|---|---|
| `assert_operation_open(p_operation_no text) → void` | 检查操作未封账，防止回填已完成流水 | [16_triggers.sql:921](../database/schema/16_triggers.sql#L921) |
| `assert_reversal_open(p_original text, p_reversal text) → void` | 核验指定冲销仍开放且对应原流水 | [16_triggers.sql:854](../database/schema/16_triggers.sql#L854) |
| `check_assignment_reference() → trigger` | 派工任务、工人、工艺、路线及产出引用 | [16_triggers.sql:238](../database/schema/16_triggers.sql#L238) |
| `check_assignment_source_reference() → trigger` | 派工投入与任务、来源及目标的相容性 | [16_triggers.sql:462](../database/schema/16_triggers.sql#L462) |
| `check_consumption_references() → trigger` | 消耗与来源、扣减、产出分录的引用关系 | [16_triggers.sql:1039](../database/schema/16_triggers.sql#L1039) |
| `check_document_item_reference() → trigger` | 在单份额与送检或移料来源、正分录匹配 | [16_triggers.sql:1353](../database/schema/16_triggers.sql#L1353) |
| `check_document_line_quantity() → trigger` | 按单据行校核在单份额合计 | [16_triggers.sql:613](../database/schema/16_triggers.sql#L613) |
| `check_inspection_reference() → trigger` | 核实送检类型、任务、加工记录及检验工序 | [16_triggers.sql:349](../database/schema/16_triggers.sql#L349) |
| `check_inspection_result_reference() → trigger` | 核实自检或派检结果的来源、可录入性和判定数量 | [16_triggers.sql:422](../database/schema/16_triggers.sql#L422) |
| `check_inspection_source_reference() → trigger` | 核对送检来源与实际流水、数量 | [16_triggers.sql:654](../database/schema/16_triggers.sql#L654) |
| `check_move_line_reference() → trigger` | 校核移动类型、明细、目标、来源和结果关系 | [16_triggers.sql:484](../database/schema/16_triggers.sql#L484) |
| `check_operation_stock_scope() → trigger` | 工序持料与实际任务及人员范围一致 | [16_triggers.sql:205](../database/schema/16_triggers.sql#L205) |
| `check_processing_record_reference() → trigger` | 加工记录与派工或返修来源一致 | [16_triggers.sql:307](../database/schema/16_triggers.sql#L307) |
| `check_processing_scope() → trigger` | 校验工艺路线范围确为可用的部门或车间组工序 | [16_triggers.sql:110](../database/schema/16_triggers.sql#L110) |
| `check_production_item_source() → trigger` | 补料行与原计划明细相符 | [16_triggers.sql:28](../database/schema/16_triggers.sql#L28) |
| `check_production_plan_source() → trigger` | 补料头与原计划相符，限制链式补料 | [16_triggers.sql:4](../database/schema/16_triggers.sql#L4) |
| `check_progress_process_member() → trigger` | 完成工艺属于任务所用范围 | [16_triggers.sql:333](../database/schema/16_triggers.sql#L333) |
| `check_quality_assignment_worker() → trigger` | 派检工人与实际检验范围匹配 | [16_triggers.sql:405](../database/schema/16_triggers.sql#L405) |
| `check_repair_reference() → trigger` | 锁定来源结果并限制累计有效返修数 | [16_triggers.sql:270](../database/schema/16_triggers.sql#L270) |
| `check_request_item_warehouse() → trigger` | 领料申请行与仓位一致 | [16_triggers.sql:558](../database/schema/16_triggers.sql#L558) |
| `check_result_output_reference() → trigger` | 判定产出分录与结果类别和数量一致 | [16_triggers.sql:624](../database/schema/16_triggers.sql#L624) |
| `check_sales_stock_reference() → trigger` | 销售出库明细对应订单行、成品库存、厂编、表面效果编号与版本 | [16_triggers.sql:574](../database/schema/16_triggers.sql#L574) |
| `check_source_balance_reference() → trigger` | 来源余额与正分录位置一致 | [16_triggers.sql:593](../database/schema/16_triggers.sql#L593) |
| `check_stock_progress_scope() → trigger` | 物料进度与流程、任务及入库点相容 | [16_triggers.sql:171](../database/schema/16_triggers.sql#L171) |
| `check_task_plan_reference() → trigger` | 任务与所属计划明细、物料及节点一致 | [16_triggers.sql:58](../database/schema/16_triggers.sql#L58) |
| `check_worker_inspection_pay() → trigger` | 限制检验工人的计薪方式 | [16_triggers.sql:144](../database/schema/16_triggers.sql#L144) |
| `protect_document_confirmation() → trigger` | 保护交接确认里程碑，限制重复或越序修改 | [16_triggers.sql:969](../database/schema/16_triggers.sql#L969) |
| `protect_plan_item_identity() → trigger` | 保护已引用的计划行身份 | [16_triggers.sql:94](../database/schema/16_triggers.sql#L94) |
| `protect_process_set_members() → trigger` | 锁定路线父记录，保护已派工的步骤和单价，约束中间检验 | [16_triggers.sql:813](../database/schema/16_triggers.sql#L813) |
| `protect_process_set_version() → trigger` | 保护已使用的工艺路线版本 | [16_triggers.sql:843](../database/schema/16_triggers.sql#L843) |
| `protect_processing_scope_parent() → trigger` | 防止上级归属变化破坏加工范围 | [16_triggers.sql:128](../database/schema/16_triggers.sql#L128) |
| `protect_progress_extension() → trigger` | 保护已形成的进度集合 | [16_triggers.sql:906](../database/schema/16_triggers.sql#L906) |
| `protect_quantity_dimensions() → trigger` | 禁止通过改写余额维度搬动物料 | [16_triggers.sql:894](../database/schema/16_triggers.sql#L894) |
| `protect_result_transfer_reference() → trigger` | 保护已发生结果流转的引用 | [16_triggers.sql:675](../database/schema/16_triggers.sql#L675) |
| `protect_route_identity() → trigger` | 保护流程图引用身份 | [16_triggers.sql:1300](../database/schema/16_triggers.sql#L1300) |
| `protect_shipment_milestones() → trigger` | 保护销售确认和发货字段及撤回路径 | [16_triggers.sql:994](../database/schema/16_triggers.sql#L994) |
| `protect_task_identity() → trigger` | 保护既有任务身份与执行配置 | [16_triggers.sql:1072](../database/schema/16_triggers.sql#L1072) |
| `protect_warehouse_custody() → trigger` | 保护已用仓位的归属 | [16_triggers.sql:1312](../database/schema/16_triggers.sql#L1312) |
| `protect_workshop_inspection_binding() → trigger` | 保护检验车间绑定 | [16_triggers.sql:158](../database/schema/16_triggers.sql#L158) |
| `reject_fact_change() → trigger` | 限制已封账事实改删，按触发器分支处理例外 | [16_triggers.sql:869](../database/schema/16_triggers.sql#L869) |
| `require_open_operation() → trigger` | 按触发器参数验证当前操作开放，防止封账后追加 | [16_triggers.sql:935](../database/schema/16_triggers.sql#L935) |

## 8 初始化、迁移与差异处理

[导入顺序](../scripts/database/database_sql.py)是唯一重建清单。[重建程序](../scripts/database/reset_database.py)要求显式开关，先执行破坏性清理，再依次执行 01 至 18。01–02 定义组织和账户，03–05 定义客户、工程产品与订单，06–09 定义计划、工艺路线、工序任务与加工执行，10–14 定义质检、库存、交接、销售与流水。15 补跨表引用，16 定义关联校验与事实保护，17 建有效视图。18 建立外购和收货表，依赖前面的任务、仓位、流水及事实保护函数。随后载入组织、开发账户、仓位、外发工艺四组基础数据。未指定 `--without-demo` 时再载入工人和工艺样例、客户、工程、订单、计划及创建流水。重建在一个事务内执行。连同清理脚本，基础重建执行 23 份 SQL，完整重建执行 29 份。基础种子含开发账户，不应直接用于生产环境。

[历史迁移](../database/migrations/archive) 仅供追溯旧库变更，不参与重建。新增迁移放在 database/migrations/，不得将历史脚本批量套到最新基线上。先核对环境、数据冲突、回退方式、锁和授权，变更时同步 ORM、基线、增量、约束目录、读写接口、权限与测试。历史契约中的旧表数、独立交接单、在途或预占表、岗位及质检工人登录、无序工艺集合、返修补料入口均不得据此恢复。

工序目录与仓位快照用于排查配置，不硬编码到前端。OP-LASER 当前显示焊接，OP-BUY 为外购入库。空缺仓位编号不代表数据丢失。

| 目录 | 编码与名称 |
|---|---|
| 工序 | OP-ST 冲压、OP-NC NC、OP-DRILL 钻床、OP-CNC CNC、OP-GRINDING 打磨、OP-VIBRATION 振机、OP-LASER 焊接、OP-ASSEMBLY 装配、OP-OUTSOURCE 外发、OP-BUY 外购入库、OP-WAREHOUSE 入库、OP-QC-IQC IQC、OP-QC-IPQC IPQC、OP-QC-FQC FQC、OP-QC-OQC OQC、OP-QC-LINE 线检、OP-FINISHED 成品入库 |
| 仓位 | WH-01 胚料仓、WH-02 机加中转仓、WH-03 半成品仓、WH-04 成品仓1、WH-05 成品仓2、WH-06 报废仓、WH-08 辅料仓、WH-09 外购件仓 |

## 9 只读对账方法

以下是开发库诊断示例，业务页面仍应从授权接口读取。核对中遇到差异先保留证据并定位关联操作，不直接改余额。

```sql
-- 每个物料身份的净存量是否等于三类余额之和。此次只读核对差异为 0 行。
WITH balances AS (
  SELECT stock_id, quantity FROM public.stock_in_operation
  UNION ALL SELECT stock_id, quantity FROM public.stock_in_warehouse
  UNION ALL SELECT stock_id, quantity FROM public.stock_in_document
)
SELECT s.id, s.quantity, coalesce(q.qty, 0) AS at_locations
FROM public.stock s
LEFT JOIN (SELECT stock_id, sum(quantity) AS qty FROM balances GROUP BY stock_id) q
  ON q.stock_id = s.id
WHERE s.quantity <> coalesce(q.qty, 0);

-- 只比较订单交货投影与含冲销在内的净分录，不再过滤原流水。
-- 本次只读核对差异为 0 行。
SELECT i.id, i.delivered_quantity, coalesce(sum(l.delivered_quantity_delta), 0) AS posted
FROM public.customer_order_item i
LEFT JOIN public.operation_ledger_line l ON l.order_item_id = i.id
GROUP BY i.id, i.delivered_quantity
HAVING i.delivered_quantity <> coalesce(sum(l.delivered_quantity_delta), 0);
```

**排障顺序。** 先找 record_kind、record_no 与对应里程碑流水，核对是否撤回；再按 ledger_no、line_no 取分录。由分录所在位置找到 stock_id，沿来源正分录、消耗边、后续产出核实余量。排查少收时单独核对 receipt_item_id 和 receipt_lost_quantity。排查生产统计时按图的对应入库节点和实收归属，不用仓库当前余量反推历史进度。下面八组数据字典按真实库结构提供全部物理字段。

## 10 组织与生产目录

```mermaid
erDiagram
    department ||--o{ group : "department_code"
    department ||--o{ workshop : "department_code"
    group |o--o{ workshop : "group_code"
    department ||--o{ worker : "department_code"
    workshop |o--o{ worker : "workshop_code"
    department ||--o{ process : "department_code"
    group |o--o{ process : "group_code"
    workshop |o--o{ process : "workshop_code"
    department ||--o{ product_operation_node : "department_code"
    group |o--o{ product_operation_node : "group_code"
    workshop |o--o{ product_operation_node : "workshop_code"
    department ||--o{ warehouse_bin : "department_code"
```

<a id="db-department"></a>

### 10.1 生产部门 `department`

组织种子维护执行归属。办公角色的授权目录另有编码，不能把此表行数当作所有可开户部门数。

建表见 [01_organization.sql:3](../database/schema/01_organization.sql#L3)。归属 `organization`，ORM 为 [Department](../backend/src/modules/organization/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |

直接引用本表的表包括 `group`、`material_move`、`operation_ledger`、`process`、`process_set`、`product_operation_node`、`stock_in_operation`、`users`、`warehouse_bin`、`worker`、`workshop`。

<details>
<summary>约束、索引和触发器（3 / 2 / 1）</summary>

```sql
department_pkey    PRIMARY KEY (code)
uq_department_name    UNIQUE (name)
ck_department_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE UNIQUE INDEX department_pkey ON public.department USING btree (code);
CREATE UNIQUE INDEX uq_department_name ON public.department USING btree (name);

CREATE TRIGGER scope_parent_department BEFORE DELETE OR UPDATE ON public.department FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('department');
```

</details>

<a id="db-group"></a>

### 10.2 车间组 `group`

按部门聚合车间。工序可以直接归组，引用时需核对部门。SQL

建表见 [01_organization.sql:12](../database/schema/01_organization.sql#L12)。归属 `organization`，ORM 为 [Group](../backend/src/modules/organization/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |

直接引用本表的表包括 `process`、`product_operation_node`、`workshop`。

<details>
<summary>约束、索引和触发器（5 / 3 / 1）</summary>

```sql
group_pkey    PRIMARY KEY (code)
uq_group_code_department_code    UNIQUE (code, department_code)
uq_group_department_code_name    UNIQUE (department_code, name)
fk_group_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
ck_group_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE UNIQUE INDEX group_pkey ON public."group" USING btree (code);
CREATE UNIQUE INDEX uq_group_code_department_code ON public."group" USING btree (code, department_code);
CREATE UNIQUE INDEX uq_group_department_code_name ON public."group" USING btree (department_code, name);

CREATE TRIGGER scope_parent_group BEFORE DELETE OR UPDATE ON public."group" FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('group');
```

</details>

<a id="db-workshop"></a>

### 10.3 车间 `workshop`

建档时绑定部门、可选车间组。启停影响候选与授权展开，历史执行仍保留原车间引用。

建表见 [01_organization.sql:23](../database/schema/01_organization.sql#L23)。归属 `organization`，ORM 为 [Workshop](../backend/src/modules/organization/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `group_code` | `text` | 是 | — | 车间组编码 |
| `enabled` | `boolean` | 否 | `true` | 是否启用 |

直接引用本表的表包括 `process`、`product_operation_node`、`worker`。

<details>
<summary>约束、索引和触发器（6 / 4 / 1）</summary>

```sql
workshop_pkey    PRIMARY KEY (code)
uq_workshop_code_department_code    UNIQUE (code, department_code)
uq_workshop_department_code_name    UNIQUE (department_code, name)
fk_workshop_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_workshop_group_code_department_code    FOREIGN KEY (group_code, department_code) REFERENCES "group"(code, department_code)
ck_workshop_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE INDEX idx_workshop_group_code_department_code ON public.workshop USING btree (group_code, department_code);
CREATE UNIQUE INDEX uq_workshop_code_department_code ON public.workshop USING btree (code, department_code);
CREATE UNIQUE INDEX uq_workshop_department_code_name ON public.workshop USING btree (department_code, name);
CREATE UNIQUE INDEX workshop_pkey ON public.workshop USING btree (code);

CREATE TRIGGER workshop_inspection_binding BEFORE UPDATE OF department_code ON public.workshop FOR EACH ROW EXECUTE FUNCTION protect_workshop_inspection_binding();
```

</details>

<a id="db-worker"></a>

### 10.4 工人和加工商 `worker`

档案维护时写入。加工、返修、派检引用实际人员，启用状态影响新派工。委外加工商可无车间，不建立登录关系。

建表见 [01_organization.sql:37](../database/schema/01_organization.sql#L37)。归属 `organization`，ORM 为 [Worker](../backend/src/modules/organization/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `workshop_code` | `text` | 是 | — | 车间编码 |
| `pay_type` | `text` | 否 | — | 计件或计时方式 |
| `enabled` | `boolean` | 否 | `true` | 是否启用 |

直接引用本表的表包括 `assignment`、`quality_assignment`、`repair`、`stock_in_operation`。

<details>
<summary>约束、索引和触发器（7 / 4 / 1）</summary>

```sql
worker_pkey    PRIMARY KEY (code)
uq_worker_code_workshop_code    UNIQUE (code, workshop_code)
fk_worker_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_worker_workshop_department    FOREIGN KEY (workshop_code, department_code) REFERENCES workshop(code, department_code)
ck_worker_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_worker_pay_type_4    CHECK ((pay_type = ANY (ARRAY['piece'::text, 'time'::text])))
ck_worker_placement    CHECK (((department_code = 'outsource'::text) = (workshop_code IS NULL)))

CREATE INDEX idx_worker_department_code_code ON public.worker USING btree (department_code, code);
CREATE INDEX idx_worker_workshop_code_code ON public.worker USING btree (workshop_code, code);
CREATE UNIQUE INDEX uq_worker_code_workshop_code ON public.worker USING btree (code, workshop_code);
CREATE UNIQUE INDEX worker_pkey ON public.worker USING btree (code);

CREATE TRIGGER worker_inspection_pay BEFORE INSERT OR UPDATE OF workshop_code, pay_type ON public.worker FOR EACH ROW EXECUTE FUNCTION check_worker_inspection_pay();
```

</details>

<a id="db-process"></a>

### 10.5 工艺 `process`

档案维护时选定归属。普通工艺归车间，组装共享工艺归组，外发工艺归委外部；派工时后端核实执行范围。

建表见 [01_organization.sql:54](../database/schema/01_organization.sql#L54)。归属 `organization`，ORM 为 [Process](../backend/src/modules/organization/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `group_code` | `text` | 是 | — | 车间组编码 |
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `workshop_code` | `text` | 是 | — | 车间编码 |
| `enabled` | `boolean` | 否 | `true` | 是否启用 |

直接引用本表的表包括 `assignment`、`process_set_member`、`repair`、`stock_progress_process`。

<details>
<summary>约束、索引和触发器（7 / 5 / 0）</summary>

```sql
process_pkey    PRIMARY KEY (code)
uq_process_code_workshop_code    UNIQUE (code, workshop_code)
fk_process_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_process_group_department    FOREIGN KEY (group_code, department_code) REFERENCES "group"(code, department_code)
fk_process_workshop_code_department_code    FOREIGN KEY (workshop_code, department_code) REFERENCES workshop(code, department_code)
ck_process_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_process_placement    CHECK ((((department_code = 'outsource'::text) AND (workshop_code IS NULL) AND (group_code IS NULL)) OR ((department_code <> 'outsource'::text) AND (num_nonnulls(workshop_code, group_code) = 1))))

CREATE INDEX idx_process_department_code_code ON public.process USING btree (department_code, code);
CREATE INDEX idx_process_group_department ON public.process USING btree (group_code, department_code);
CREATE INDEX idx_process_workshop_code_code ON public.process USING btree (workshop_code, code);
CREATE UNIQUE INDEX process_pkey ON public.process USING btree (code);
CREATE UNIQUE INDEX uq_process_code_workshop_code ON public.process USING btree (code, workshop_code);
```

</details>

<a id="db-product-operation-node"></a>

### 10.6 工序定义 `product_operation_node`

初始化工序目录时定义部门、组或车间执行范围。工程图、授权、排产共用，同一工序可在不同图节点重复出现。

建表见 [04_engineering.sql:114](../database/schema/04_engineering.sql#L114)。归属 `engineering`，ORM 为 [ProductOperationNode](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `group_code` | `text` | 是 | — | 车间组编码 |
| `workshop_code` | `text` | 是 | — | 车间编码 |

直接引用本表的表包括 `inspection`、`operation_task`、`product_route_node`、`stocking_plan_item`。

<details>
<summary>约束、索引和触发器（9 / 6 / 0）</summary>

```sql
product_operation_node_pkey    PRIMARY KEY (code)
uq_product_operation_node_code_department_code    UNIQUE (code, department_code)
uq_product_operation_node_code_department_code_workshop_code    UNIQUE (code, department_code, workshop_code)
fk_product_operation_node_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_product_operation_node_group_code_department_code    FOREIGN KEY (group_code, department_code) REFERENCES "group"(code, department_code)
fk_product_operation_node_workshop_code_department_code    FOREIGN KEY (workshop_code, department_code) REFERENCES workshop(code, department_code)
ck_product_operation_node_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_product_operation_node_department_code_8    CHECK (((department_code <> 'qc'::text) OR ((group_code IS NULL) AND (workshop_code IS NOT NULL))))
ck_product_operation_node_num_nonnulls_7    CHECK ((num_nonnulls(group_code, workshop_code) <= 1))

CREATE INDEX idx_product_operation_node_department_code_code ON public.product_operation_node USING btree (department_code, code);
CREATE INDEX idx_product_operation_node_group_code_department_code_active ON public.product_operation_node USING btree (group_code, department_code) WHERE (group_code IS NOT NULL);
CREATE INDEX idx_product_operation_node_workshop_code_department_code_active ON public.product_operation_node USING btree (workshop_code, department_code) WHERE (workshop_code IS NOT NULL);
CREATE UNIQUE INDEX product_operation_node_pkey ON public.product_operation_node USING btree (code);
CREATE UNIQUE INDEX uq_product_operation_node_code_department_code ON public.product_operation_node USING btree (code, department_code);
CREATE UNIQUE INDEX uq_product_operation_node_code_department_code_workshop_code ON public.product_operation_node USING btree (code, department_code, workshop_code);
```

</details>

<a id="db-warehouse-bin"></a>

### 10.7 仓位 `warehouse_bin`

基础目录定义仓位及归属部门。仓的使用限制由业务代码解释，调仓不改仓位归属。

建表见 [11_inventory.sql:3](../database/schema/11_inventory.sql#L3)。归属 `planning`，ORM 为 [WarehouseBin](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |

直接引用本表的表包括 `material_move_line`、`material_request`、`purchase_receipt`、`stock_in_warehouse`。

<details>
<summary>约束、索引和触发器（4 / 3 / 1）</summary>

```sql
warehouse_bin_pkey    PRIMARY KEY (code)
uq_warehouse_bin_code_department_code    UNIQUE (code, department_code)
fk_warehouse_bin_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
ck_warehouse_bin_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE INDEX idx_warehouse_bin_department_code_code ON public.warehouse_bin USING btree (department_code, code);
CREATE UNIQUE INDEX uq_warehouse_bin_code_department_code ON public.warehouse_bin USING btree (code, department_code);
CREATE UNIQUE INDEX warehouse_bin_pkey ON public.warehouse_bin USING btree (code);

CREATE TRIGGER warehouse_custody BEFORE UPDATE OF department_code ON public.warehouse_bin FOR EACH ROW EXECUTE FUNCTION protect_warehouse_custody();
```

</details>


## 11 账户与访问控制

```mermaid
erDiagram
    permission ||--o{ department_permission : "permission_code"
    permission ||--o{ user_permission : "permission_code"
    users ||--o{ user_permission : "user_id"
    users ||--o{ user_scope : "user_id"
    users ||--o{ user_sessions : "user_id"
```

<a id="db-users"></a>

### 11.1 登录账户 `users`

创建时指定系统角色和生产归属。修改时核对修订值；停用或改授权须使旧会话失效。历史删除标记不等于提供删除按钮。

建表见 [02_accounts.sql:1](../database/schema/02_accounts.sql#L1)。归属 `identity`，ORM 为 [User](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `username` | `text` | 否 | — | 登录名 |
| `display_name` | `text` | 否 | — | 账户显示名称 |
| `password_hash` | `text` | 是 | — | 密码摘要，禁止读取实际值用于文档 |
| `is_system` | `boolean` | 否 | `false` | 是否系统账户 |
| `role` | `text` | 否 | — | 系统角色，非主管或文员岗位 |
| `enabled` | `boolean` | 否 | `true` | 是否启用 |
| `deleted_at` | `timestamp with time zone` | 是 | — | 历史删除时间 |
| `revision` | `integer` | 否 | `1` | 并发修改修订值 |
| `department_code` | `text` | 是 | — | 归属或办理部门 |
| `uses_default_permissions` | `boolean` | 否 | `true` | 是否沿用部门默认权限 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |

直接引用本表的表包括 `assignment`、`customer_order`、`inspection`、`inspection_result`、`material_move`、`material_request`、`operation_ledger`、`processing_record`、`production_plan`、`quality_assignment`、`repair`、`sales_shipment`、`stocking_plan`、`user_permission`、`user_scope`、`user_sessions`。

<details>
<summary>约束、索引和触发器（9 / 5 / 0）</summary>

```sql
users_pkey    PRIMARY KEY (id)
uq_users_id_department_code    UNIQUE (id, department_code)
uq_users_username    UNIQUE (username)
fk_users_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
ck_users_deleted_at_11    CHECK ((((deleted_at IS NULL) OR (NOT enabled)) AND ((NOT is_system) OR enabled)))
ck_users_revision_12    CHECK ((revision >= 1))
ck_users_role_5    CHECK ((role = ANY (ARRAY['production'::text, 'engineer'::text, 'business'::text, 'planner'::text, 'system_admin'::text])))
ck_users_role_6    CHECK (((role = 'production'::text) = (department_code IS NOT NULL)))
ck_users_role_7    CHECK (((role = 'system_admin'::text) = is_system))

CREATE INDEX idx_users_department_code ON public.users USING btree (department_code);
CREATE UNIQUE INDEX uq_users_id_department_code ON public.users USING btree (id, department_code);
CREATE UNIQUE INDEX uq_users_role_active ON public.users USING btree (role) WHERE is_system;
CREATE UNIQUE INDEX uq_users_username ON public.users USING btree (username);
CREATE UNIQUE INDEX users_pkey ON public.users USING btree (id);
```

</details>

<a id="db-permission"></a>

### 11.2 权限字典 `permission`

初始化及权限迁移时注册动作码。存在于总字典不等于可以给任意部门分配。

建表见 [02_accounts.sql:27](../database/schema/02_accounts.sql#L27)。归属 `identity`，ORM 为 [Permission](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `label` | `text` | 否 | — | 权限显示名 |
| `group_name` | `text` | 否 | — | 权限分组 |

直接引用本表的表包括 `department_permission`、`user_permission`。

<details>
<summary>约束、索引和触发器（1 / 1 / 0）</summary>

```sql
permission_pkey    PRIMARY KEY (code)

CREATE UNIQUE INDEX permission_pkey ON public.permission USING btree (code);
```

</details>

<a id="db-department-permission"></a>

### 11.3 部门可授权项 `department_permission`

按部门配置可见动作、文案和默认开关。新报表项默认关，岗位名称不参与计算。

建表见 [02_accounts.sql:34](../database/schema/02_accounts.sql#L34)。归属 `identity`，ORM 为 [DepartmentPermission](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `permission_code` | `text` | 否 | — | 操作权限码 |
| `default_enabled` | `boolean` | 否 | — | 部门默认是否授予 |
| `label` | `text` | 否 | — | 权限显示名 |
| `group_name` | `text` | 否 | — | 权限分组 |

<details>
<summary>约束、索引和触发器（2 / 2 / 0）</summary>

```sql
department_permission_pkey    PRIMARY KEY (department_code, permission_code)
fk_department_permission_code    FOREIGN KEY (permission_code) REFERENCES permission(code)

CREATE UNIQUE INDEX department_permission_pkey ON public.department_permission USING btree (department_code, permission_code);
CREATE INDEX idx_department_permission_code ON public.department_permission USING btree (permission_code);
```

</details>

<a id="db-user-permission"></a>

### 11.4 账户自定义权限 `user_permission`

分配时按账户保存勾选集合。自定义空集与恢复部门默认含义不同；不得把历史授权与默认集合直接并集。

建表见 [02_accounts.sql:45](../database/schema/02_accounts.sql#L45)。归属 `identity`，ORM 为 [UserPermission](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `user_id` | `bigint` | 否 | — | 账户主键 |
| `permission_code` | `text` | 否 | — | 操作权限码 |

<details>
<summary>约束、索引和触发器（3 / 2 / 0）</summary>

```sql
user_permission_pkey    PRIMARY KEY (user_id, permission_code)
fk_user_permission_code    FOREIGN KEY (permission_code) REFERENCES permission(code)
fk_user_permission_user    FOREIGN KEY (user_id) REFERENCES users(id)

CREATE INDEX idx_user_permission_code ON public.user_permission USING btree (permission_code);
CREATE UNIQUE INDEX user_permission_pkey ON public.user_permission USING btree (user_id, permission_code);
```

</details>

<a id="db-user-scope"></a>

### 11.5 账户范围 `user_scope`

每个选择存一行，operation

建表见 [02_accounts.sql:53](../database/schema/02_accounts.sql#L53)。归属 `identity`，ORM 为 [UserScope](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `user_id` | `bigint` | 否 | — | 账户主键 |
| `scope_type` | `text` | 否 | — | 工序或仓位范围类型 |
| `scope_code` | `text` | 否 | — | 范围编码，按类型解释 |

<details>
<summary>约束、索引和触发器（4 / 1 / 0）</summary>

```sql
user_scope_pkey    PRIMARY KEY (user_id, scope_type, scope_code)
fk_user_scope_user    FOREIGN KEY (user_id) REFERENCES users(id)
ck_user_scope_code    CHECK ((btrim(scope_code) <> ''::text))
ck_user_scope_type    CHECK ((scope_type = ANY (ARRAY['operation'::text, 'warehouse'::text])))

CREATE UNIQUE INDEX user_scope_pkey ON public.user_scope USING btree (user_id, scope_type, scope_code);
```

</details>

<a id="db-user-sessions"></a>

### 11.6 登录会话 `user_sessions`

登录时建立，访问时检查有效期，退出、停用或权限变更后失效。禁止把会话数据作为报表或文档样本。

建表见 [02_accounts.sql:62](../database/schema/02_accounts.sql#L62)。归属 `identity`，ORM 为 [UserSession](../backend/src/modules/identity/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `user_id` | `bigint` | 否 | — | 账户主键 |
| `token_hash` | `text` | 否 | — | 会话凭证摘要，禁止对外输出 |
| `csrf_token` | `text` | 否 | — | 防跨站请求伪造凭据，禁止写入日志 |
| `expires_at` | `timestamp with time zone` | 否 | — | 绝对过期时间 |
| `idle_expires_at` | `timestamp with time zone` | 否 | — | 空闲过期时间 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |

<details>
<summary>约束、索引和触发器（4 / 4 / 0）</summary>

```sql
user_sessions_pkey    PRIMARY KEY (id)
uq_user_sessions_token_hash    UNIQUE (token_hash)
fk_user_sessions_user_id    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
ck_user_sessions_idle_expires_at_3    CHECK ((idle_expires_at <= expires_at))

CREATE INDEX idx_user_sessions_idle_expires_at ON public.user_sessions USING btree (idle_expires_at);
CREATE INDEX idx_user_sessions_user_id ON public.user_sessions USING btree (user_id);
CREATE UNIQUE INDEX uq_user_sessions_token_hash ON public.user_sessions USING btree (token_hash);
CREATE UNIQUE INDEX user_sessions_pkey ON public.user_sessions USING btree (id);
```

</details>


## 12 客户、产品与工程流程

```mermaid
erDiagram
    product ||--o{ product_finishing : "product_code"
    product_finishing ||--o{ product_version : "product_code"
    customer ||--o{ product_mapping : "customer_code"
    product_finishing ||--o{ product_mapping : "product_code"
    product ||--o{ product_part : "product_code"
    product_part ||--o{ product_part_bom : "product_code"
    product_finishing ||--o{ product_part_bom : "product_code"
    product_finishing ||--o{ product_assembly : "product_code"
    product_assembly ||--o{ product_assembly_bom : "assembly_id"
    product_assembly |o--o{ product_assembly_bom : "child_assembly_id"
    product_part_bom |o--o{ product_assembly_bom : "product_code"
    product_finishing ||--o{ product_material : "product_code"
    product_assembly |o--o{ product_material : "product_code"
    product_part_bom |o--o{ product_material : "product_code"
    product_version ||--o| product_route : "product_code"
    product_assembly |o--o{ product_route_node : "assembly_id"
    product_part_bom |o--o{ product_route_node : "product_code"
    product_route ||--o{ product_route_node : "route_id"
    product_route_node ||--o{ product_route_edge : "source_node_code"
    product_route_node ||--o{ product_route_edge : "target_node_code"
    product ||--o{ process_set : "product_code"
    process_set ||--o{ process_set_member : "process_set_id"
```

<a id="db-customer"></a>

### 12.1 客户 `customer`

维护客户编码和名称。订单与客编映射分别引用，页面按名称展示；没有下单类型开关。

建表见 [03_customers.sql:3](../database/schema/03_customers.sql#L3)。归属 `sales`，ORM 为 [Customer](../backend/src/modules/sales/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `name` | `text` | 否 | — | 显示名称 |

直接引用本表的表包括 `customer_order`、`product_mapping`。

<details>
<summary>约束、索引和触发器（3 / 2 / 0）</summary>

```sql
customer_pkey    PRIMARY KEY (code)
ck_customer_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_customer_btrim_2    CHECK ((btrim(name) <> ''::text))

CREATE UNIQUE INDEX customer_pkey ON public.customer USING btree (code);
CREATE INDEX idx_customer_name_code ON public.customer USING btree (name, code);
```

</details>

<a id="db-product"></a>

### 12.2 工程产品 `product`

建档按厂编确定产品，名称与修订值在编辑时维护。不要把表面效果编号和版本后缀拼进厂编键。

建表见 [04_engineering.sql:3](../database/schema/04_engineering.sql#L3)。归属 `engineering`，ORM 为 [Product](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `code` | `text` | 否 | — | 本表对象编码 |
| `product_name` | `text` | 否 | — | 工程产品名称 |
| `revision` | `integer` | 否 | `1` | 并发修改修订值 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |
| `updated_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 最近更新时间 |

直接引用本表的表包括 `process_set`、`product_part`、`product_finishing`、`sales_shipment_item`。

<details>
<summary>约束、索引和触发器（3 / 1 / 0）</summary>

```sql
product_pkey    PRIMARY KEY (code)
ck_product_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_product_revision_2    CHECK ((revision > 0))

CREATE UNIQUE INDEX product_pkey ON public.product USING btree (code);
```

</details>

<a id="db-product-finishing"></a>

### 12.3 产品表面效果 `product_finishing`

厂编与表面效果编号共同确定一条表面效果记录。表面效果编号 `finishing_code` 为原来的字母等编码，表面效果 `finishing_name` 是必填中文名，仅供展示和搜索，不要求名称唯一。配件用量、装配体 BOM 和客编映射按厂编和表面效果编号共用。一个表面效果编号可有多个版本（`version`），各版本有独立的流程图和发布状态。示例 `Z8739-B01` 的厂编是 `Z8739`，表面效果编号为 `B`，表面效果为“哑光黑”，版本为 `01`。

建表见 [04_engineering.sql:15](../database/schema/04_engineering.sql#L15)。归属 `engineering`，ORM 为 [ProductFinishing](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `finishing_name` | `text` | 否 | — | 表面效果，最多 100 字符，不能只填空白 |

直接引用本表的表包括 `product_assembly`、`product_version`、`product_mapping`、`product_material`、`product_part_bom`。

<details>
<summary>约束、索引和触发器（3 / 1 / 0）</summary>

```sql
product_finishing_pkey    PRIMARY KEY (product_code, finishing_code)
fk_product_finishing_product_code    FOREIGN KEY (product_code) REFERENCES product(code)
ck_product_finishing_name    CHECK (((char_length(finishing_name) <= 100) AND (finishing_name ~ '[^[:space:]]'::text)))

CREATE UNIQUE INDEX product_finishing_pkey ON public.product_finishing USING btree (product_code, finishing_code);
```

</details>

<a id="db-product-version"></a>

### 12.4 版本 `product_version`

在同一厂编与表面效果编号下建立版本草稿并发布。计划引用具体版本，不能用最新版本替换历史引用。

建表见 [04_engineering.sql:24](../database/schema/04_engineering.sql#L24)。归属 `engineering`，ORM 为 [ProductVersion](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `state` | `text` | 否 | `'draft'::text` | 版本发布状态 |

直接引用本表的表包括 `operation_task`、`product_route`、`production_plan_item`、`sales_shipment_line`、`stock`、`stocking_plan_item`。

<details>
<summary>约束、索引和触发器（4 / 1 / 0）</summary>

```sql
product_version_pkey    PRIMARY KEY (product_code, finishing_code, version)
fk_product_version_product_code_finishing_code    FOREIGN KEY (product_code, finishing_code) REFERENCES product_finishing(product_code, finishing_code)
ck_product_version_version_2    CHECK ((version ~ '^[0-9]{2,}$'::text))
ck_product_version_state_3    CHECK ((state = ANY (ARRAY['draft'::text, 'published'::text])))

CREATE UNIQUE INDEX product_version_pkey ON public.product_version USING btree (product_code, finishing_code, version);
```

</details>

<a id="db-product-mapping"></a>

### 12.5 客编映射 `product_mapping`

客编对应具体厂编和表面效果编号，供计划匹配使用。没有版本字段，销售选库存不以此作为过滤条件。

建表见 [04_engineering.sql:35](../database/schema/04_engineering.sql#L35)。归属 `engineering`，ORM 为 [ProductMapping](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `customer_code` | `text` | 否 | — | 客户档案编码 |
| `customer_product_code` | `text` | 否 | — | 客编 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |

<details>
<summary>约束、索引和触发器（4 / 2 / 0）</summary>

```sql
product_mapping_pkey    PRIMARY KEY (customer_code, customer_product_code)
fk_product_mapping_customer_code    FOREIGN KEY (customer_code) REFERENCES customer(code)
fk_product_mapping_product_code_finishing_code    FOREIGN KEY (product_code, finishing_code) REFERENCES product_finishing(product_code, finishing_code)
ck_product_mapping_btrim_3    CHECK ((btrim(customer_product_code) <> ''::text))

CREATE INDEX idx_product_mapping_product_code_finishing_code ON public.product_mapping USING btree (product_code, finishing_code);
CREATE UNIQUE INDEX product_mapping_pkey ON public.product_mapping USING btree (customer_code, customer_product_code);
```

</details>

<a id="db-product-part"></a>

### 12.6 配件档案 `product_part`

按厂编登记配件及名称。不同表面效果的配件用量分别保存，不能用名称做关联。

建表见 [04_engineering.sql:46](../database/schema/04_engineering.sql#L46)。归属 `engineering`，ORM 为 [ProductPart](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `product_code` | `text` | 否 | — | 工程厂编 |
| `code` | `text` | 否 | — | 本表对象编码 |
| `part_name` | `text` | 否 | — | 配件名称 |

直接引用本表的表包括 `product_part_bom`。

<details>
<summary>约束、索引和触发器（3 / 1 / 0）</summary>

```sql
product_part_pkey    PRIMARY KEY (product_code, code)
fk_product_part_product_code    FOREIGN KEY (product_code) REFERENCES product(code)
ck_product_part_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE UNIQUE INDEX product_part_pkey ON public.product_part USING btree (product_code, code);
```

</details>

<a id="db-product-part-bom"></a>

### 12.7 表面效果配件用量 `product_part_bom`

维护表面效果配件清单时写入每种配件的用量和备注，编辑要检查已使用范围。

建表见 [04_engineering.sql:55](../database/schema/04_engineering.sql#L55)。归属 `engineering`，ORM 为 [ProductPartBom](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `part_code` | `text` | 否 | — | 配件编码 |
| `usage_quantity` | `bigint` | 否 | — | 单位用量 |
| `remark` | `text` | 是 | — | 配件说明 |

直接引用本表的表包括 `product_assembly_bom`、`product_material`、`product_route_node`、`stocking_plan_item`。

<details>
<summary>约束、索引和触发器（5 / 3 / 0）</summary>

```sql
product_part_bom_pkey    PRIMARY KEY (product_code, finishing_code, part_code)
uq_product_part_bom_finishing_part_usage    UNIQUE (product_code, finishing_code, part_code, usage_quantity)
fk_product_part_bom_product_code_part_code    FOREIGN KEY (product_code, part_code) REFERENCES product_part(product_code, code)
fk_product_part_bom_product_code_finishing_code    FOREIGN KEY (product_code, finishing_code) REFERENCES product_finishing(product_code, finishing_code)
ck_product_part_bom_usage_quantity_4    CHECK (((usage_quantity >= 1) AND (usage_quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_product_part_bom_product_code_part_code ON public.product_part_bom USING btree (product_code, part_code);
CREATE UNIQUE INDEX product_part_bom_pkey ON public.product_part_bom USING btree (product_code, finishing_code, part_code);
CREATE UNIQUE INDEX uq_product_part_bom_finishing_part_usage ON public.product_part_bom USING btree (product_code, finishing_code, part_code, usage_quantity);
```

</details>

<a id="db-product-assembly"></a>

### 12.8 装配体 `product_assembly`

按厂编和表面效果编号登记装配体，使用内部 ID 关联组成明细。

建表见 [04_engineering.sql:68](../database/schema/04_engineering.sql#L68)。归属 `engineering`，ORM 为 [ProductAssembly](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `code` | `text` | 否 | — | 本表对象编码 |
| `assembly_name` | `text` | 否 | — | 装配体名称 |
| `remark` | `text` | 是 | — | 装配体备注，同厂编和表面效果编号下各版本共享 |

直接引用本表的表包括 `product_assembly_bom`、`product_material`、`product_route_node`。

<details>
<summary>约束、索引和触发器（5 / 3 / 0）</summary>

```sql
product_assembly_pkey    PRIMARY KEY (id)
uq_product_assembly_id_product_code_finishing_code    UNIQUE (id, product_code, finishing_code)
uq_product_assembly_product_code_finishing_code_code    UNIQUE (product_code, finishing_code, code)
fk_product_assembly_product_code_finishing_code    FOREIGN KEY (product_code, finishing_code) REFERENCES product_finishing(product_code, finishing_code)
ck_product_assembly_btrim_1    CHECK ((btrim(code) <> ''::text))

CREATE UNIQUE INDEX product_assembly_pkey ON public.product_assembly USING btree (id);
CREATE UNIQUE INDEX uq_product_assembly_id_product_code_finishing_code ON public.product_assembly USING btree (id, product_code, finishing_code);
CREATE UNIQUE INDEX uq_product_assembly_product_code_finishing_code_code ON public.product_assembly USING btree (product_code, finishing_code, code);
```

</details>

<a id="db-product-assembly-bom"></a>

### 12.9 装配配方 `product_assembly_bom`

每行指定父装配体和一个子项，用量按一套计算。子项为配件或下级装配体，发布前校验层级与引用。

建表见 [04_engineering.sql:81](../database/schema/04_engineering.sql#L81)。归属 `engineering`，ORM 为 [ProductAssemblyBom](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `assembly_id` | `bigint` | 否 | — | 装配体主键 |
| `child_kind` | `text` | 否 | — | 子件类型 |
| `part_code` | `text` | 是 | — | 配件编码 |
| `child_assembly_id` | `bigint` | 是 | — | 子装配体主键 |
| `usage_quantity` | `bigint` | 否 | — | 单位用量 |

<details>
<summary>约束、索引和触发器（7 / 4 / 0）</summary>

```sql
product_assembly_bom_pkey    PRIMARY KEY (id)
uq_product_assembly_bom_assembly_id_part_code_child_assembly_id    UNIQUE NULLS NOT DISTINCT (assembly_id, part_code, child_assembly_id)
fk_product_assembly_bom_assembly_id_product_code_finishing_code    FOREIGN KEY (assembly_id, product_code, finishing_code) REFERENCES product_assembly(id, product_code, finishing_code)
fk_product_assembly_bom_child_assembly_id_product_finishing    FOREIGN KEY (child_assembly_id, product_code, finishing_code) REFERENCES product_assembly(id, product_code, finishing_code)
fk_product_assembly_bom_finishing_part_usage    FOREIGN KEY (product_code, finishing_code, part_code, usage_quantity) REFERENCES product_part_bom(product_code, finishing_code, part_code, usage_quantity)
ck_product_assembly_bom_child_kind_6    CHECK ((((child_kind = 'part'::text) AND (part_code IS NOT NULL) AND (child_assembly_id IS NULL)) OR ((child_kind = 'assembly'::text) AND (part_code IS NULL) AND (child_assembly_id IS NOT NULL) AND (child_assembly_id <> assembly_id) AND (usage_quantity = 1))))
ck_product_assembly_bom_usage_quantity_5    CHECK (((usage_quantity >= 1) AND (usage_quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_product_assembly_bom_child_assembly_id_active ON public.product_assembly_bom USING btree (child_assembly_id) WHERE (child_assembly_id IS NOT NULL);
CREATE INDEX idx_product_assembly_bom_finishing_part_usage ON public.product_assembly_bom USING btree (product_code, finishing_code, part_code, usage_quantity);
CREATE UNIQUE INDEX product_assembly_bom_pkey ON public.product_assembly_bom USING btree (id);
CREATE UNIQUE INDEX uq_product_assembly_bom_assembly_id_part_code_child_assembly_id ON public.product_assembly_bom USING btree (assembly_id, part_code, child_assembly_id) NULLS NOT DISTINCT;
```

</details>

<a id="db-product-material"></a>

### 12.10 物料目录 `product_material`

保存工程产品时按厂编和表面效果编号确定物料身份。按类别派生配件或装配体引用；后续库存再区分版本。

建表见 [04_engineering.sql:99](../database/schema/04_engineering.sql#L99)。归属 `engineering`，ORM 为 [ProductMaterial](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `item_code` | `text` | 否 | — | 物料编码 |
| `item_kind` | `text` | 否 | — | 配件、装配体或成品类别 |
| `part_code` | `text` | 是 | 存储生成列 s `CASE WHEN (item_kind = 'part'::text) THEN item_code ELSE NULL::text END` | 配件编码 |
| `assembly_code` | `text` | 是 | 存储生成列 s `CASE WHEN (item_kind = 'assembly'::text) THEN item_code ELSE NULL::text END` | 装配体编码 |

直接引用本表的表包括 `operation_task`、`stock`。

<details>
<summary>约束、索引和触发器（7 / 3 / 0）</summary>

```sql
product_material_pkey    PRIMARY KEY (product_code, finishing_code, item_code)
uq_product_material_product_finishing_item_code_item_kind    UNIQUE (product_code, finishing_code, item_code, item_kind)
fk_product_material_product_code_finishing_code    FOREIGN KEY (product_code, finishing_code) REFERENCES product_finishing(product_code, finishing_code)
fk_product_material_product_code_finishing_code_assembly_code    FOREIGN KEY (product_code, finishing_code, assembly_code) REFERENCES product_assembly(product_code, finishing_code, code)
fk_product_material_product_code_finishing_code_part_code    FOREIGN KEY (product_code, finishing_code, part_code) REFERENCES product_part_bom(product_code, finishing_code, part_code)
ck_product_material_item_kind_5    CHECK ((item_kind = ANY (ARRAY['part'::text, 'assembly'::text, 'finished'::text])))
ck_product_material_item_kind_6    CHECK (((item_kind <> 'finished'::text) OR (item_code = product_code)))

CREATE INDEX idx_product_material_product_finishing_assembly_code_active ON public.product_material USING btree (product_code, finishing_code, assembly_code) WHERE (assembly_code IS NOT NULL);
CREATE UNIQUE INDEX product_material_pkey ON public.product_material USING btree (product_code, finishing_code, item_code);
CREATE UNIQUE INDEX uq_product_material_product_finishing_item_code_item_kind ON public.product_material USING btree (product_code, finishing_code, item_code, item_kind);
```

</details>

<a id="db-product-route"></a>

### 12.11 工程流程图 `product_route`

按版本保存图。未完成的配置可留在草稿载荷中，正式任务依据发布节点和边生成。

建表见 [04_engineering.sql:132](../database/schema/04_engineering.sql#L132)。归属 `engineering`，ORM 为 [ProductRoute](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `draft_graph` | `jsonb` | 是 | — | 未正式生效的流程图草稿 |

直接引用本表的表包括 `operation_task`、`product_route_node`、`stock_progress`、`stocking_plan_item`。

<details>
<summary>约束、索引和触发器（5 / 4 / 1）</summary>

```sql
product_route_pkey    PRIMARY KEY (id)
uq_product_route_id_product_code_finishing_code    UNIQUE (id, product_code, finishing_code)
uq_product_route_id_product_code_finishing_code_version    UNIQUE (id, product_code, finishing_code, version)
uq_product_route_product_code_finishing_code_version    UNIQUE (product_code, finishing_code, version)
fk_product_route_product_code_finishing_code_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)

CREATE UNIQUE INDEX product_route_pkey ON public.product_route USING btree (id);
CREATE UNIQUE INDEX uq_product_route_id_product_code_finishing_code ON public.product_route USING btree (id, product_code, finishing_code);
CREATE UNIQUE INDEX uq_product_route_id_product_code_finishing_code_version ON public.product_route USING btree (id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_product_route_product_code_finishing_code_version ON public.product_route USING btree (product_code, finishing_code, version);

CREATE TRIGGER route_identity BEFORE UPDATE ON public.product_route FOR EACH ROW EXECUTE FUNCTION protect_route_identity();
```

</details>

<a id="db-product-route-node"></a>

### 12.12 流程节点 `product_route_node`

保存图内配件节点或工序节点、装配关联及画布位置。外发节点另带工艺；工序码不替代图内节点码。

建表见 [04_engineering.sql:145](../database/schema/04_engineering.sql#L145)。归属 `engineering`，ORM 为 [ProductRouteNode](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `code` | `text` | 否 | — | 本表对象编码 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `node_kind` | `text` | 否 | — | 图节点类别 |
| `part_code` | `text` | 是 | — | 配件编码 |
| `operation_node_code` | `text` | 是 | — | 工序定义编码 |
| `assembly_id` | `bigint` | 是 | — | 装配体主键 |
| `outsource_process` | `text` | 是 | — | 外发工艺配置 |
| `x` | `double precision` | 否 | `0` | 画布横坐标 |
| `y` | `double precision` | 否 | `0` | 画布纵坐标 |
| `display` | `jsonb` | 否 | `'{}'::jsonb` | 图形展示属性 |

直接引用本表的表包括 `operation_task`、`product_route_edge`、`stock_progress`、`stock_progress_operation`、`stocking_plan_item`。

<details>
<summary>约束、索引和触发器（9 / 6 / 0）</summary>

```sql
product_route_node_pkey    PRIMARY KEY (route_id, code)
uq_product_route_node_route_id_code_operation_node_code    UNIQUE (route_id, code, operation_node_code)
fk_product_route_node_assembly_id_product_code_finishing_code    FOREIGN KEY (assembly_id, product_code, finishing_code) REFERENCES product_assembly(id, product_code, finishing_code)
fk_product_route_node_operation_node_code    FOREIGN KEY (operation_node_code) REFERENCES product_operation_node(code)
fk_product_route_node_product_code_finishing_code_part_code    FOREIGN KEY (product_code, finishing_code, part_code) REFERENCES product_part_bom(product_code, finishing_code, part_code)
fk_product_route_node_route_id_product_code_finishing_code    FOREIGN KEY (route_id, product_code, finishing_code) REFERENCES product_route(id, product_code, finishing_code)
ck_product_route_node_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_product_route_node_jsonb_typeof_8    CHECK ((jsonb_typeof(display) = 'object'::text))
ck_product_route_node_node_kind_7    CHECK ((((node_kind = 'part'::text) AND (part_code IS NOT NULL) AND (operation_node_code IS NULL) AND (assembly_id IS NULL)) OR ((node_kind = 'operation'::text) AND (part_code IS NULL) AND (operation_node_code IS NOT NULL))))

CREATE INDEX idx_product_route_node_assembly_id_product_finishing_active ON public.product_route_node USING btree (assembly_id, product_code, finishing_code) WHERE (assembly_id IS NOT NULL);
CREATE INDEX idx_product_route_node_operation_node_code_route_id_active ON public.product_route_node USING btree (operation_node_code, route_id) WHERE (operation_node_code IS NOT NULL);
CREATE INDEX idx_product_route_node_product_code_reference ON public.product_route_node USING btree (product_code);
CREATE UNIQUE INDEX product_route_node_pkey ON public.product_route_node USING btree (route_id, code);
CREATE UNIQUE INDEX uq_product_route_node_route_id_code_operation_node_code ON public.product_route_node USING btree (route_id, code, operation_node_code);
CREATE UNIQUE INDEX uq_product_route_node_route_id_part_code_active ON public.product_route_node USING btree (route_id, part_code) WHERE (part_code IS NOT NULL);
```

</details>

<a id="db-product-route-edge"></a>

### 12.13 流程连线 `product_route_edge`

保存图内有向边，两个端点均按同一图引用。编辑时处理相关边，发布时校验连通、分支与后继。

建表见 [04_engineering.sql:170](../database/schema/04_engineering.sql#L170)。归属 `engineering`，ORM 为 [ProductRouteEdge](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `code` | `text` | 否 | — | 本表对象编码 |
| `source_node_code` | `text` | 否 | — | 图内起点 |
| `target_node_code` | `text` | 否 | — | 图内终点 |
| `display` | `jsonb` | 否 | `'{}'::jsonb` | 图形展示属性 |

<details>
<summary>约束、索引和触发器（7 / 3 / 0）</summary>

```sql
product_route_edge_pkey    PRIMARY KEY (route_id, code)
uq_product_route_edge_route_id_source_node_code_target_7bb22b79    UNIQUE (route_id, source_node_code, target_node_code)
fk_product_route_edge_route_id_source_node_code    FOREIGN KEY (route_id, source_node_code) REFERENCES product_route_node(route_id, code)
fk_product_route_edge_route_id_target_node_code    FOREIGN KEY (route_id, target_node_code) REFERENCES product_route_node(route_id, code)
ck_product_route_edge_btrim_1    CHECK ((btrim(code) <> ''::text))
ck_product_route_edge_jsonb_typeof_6    CHECK ((jsonb_typeof(display) = 'object'::text))
ck_product_route_edge_source_node_code_5    CHECK ((source_node_code <> target_node_code))

CREATE INDEX idx_product_route_edge_route_id_target_node_code_sourc_50975d6e ON public.product_route_edge USING btree (route_id, target_node_code, source_node_code);
CREATE UNIQUE INDEX product_route_edge_pkey ON public.product_route_edge USING btree (route_id, code);
CREATE UNIQUE INDEX uq_product_route_edge_route_id_source_node_code_target_7bb22b79 ON public.product_route_edge USING btree (route_id, source_node_code, target_node_code);
```

</details>

<a id="db-process-set"></a>

### 12.14 工艺路线版本 `process_set`

按厂编和执行范围建立有序路线。任务引用后按业务规则另存新版，已经派工的配置不得原地改价。

建表见 [07_workshop.sql:3](../database/schema/07_workshop.sql#L3)。归属 `engineering`，ORM 为 [ProcessSet](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `scope_kind` | `text` | 否 | — | 工艺路线适用层级 |
| `scope_code` | `text` | 否 | — | 范围编码，按类型解释 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `set_version` | `text` | 否 | — | 工艺路线版本 |

直接引用本表的表包括 `operation_task`、`process_set_member`。

<details>
<summary>约束、索引和触发器（6 / 6 / 2）</summary>

```sql
process_set_pkey    PRIMARY KEY (id)
uq_process_set_id_product_code    UNIQUE (id, product_code)
uq_process_set_scope_kind_scope_code_product_code_7107828f    UNIQUE (scope_kind, scope_code, product_code, set_version)
fk_process_set_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_process_set_product_code    FOREIGN KEY (product_code) REFERENCES product(code)
ck_process_set_scope_kind_3    CHECK ((scope_kind = ANY (ARRAY['department'::text, 'group'::text])))

CREATE INDEX idx_process_set_department_code_product_code_id ON public.process_set USING btree (department_code, product_code, id);
CREATE INDEX idx_process_set_product_code_reference ON public.process_set USING btree (product_code);
CREATE INDEX idx_process_set_scope_kind_scope_code ON public.process_set USING btree (scope_kind, scope_code);
CREATE UNIQUE INDEX process_set_pkey ON public.process_set USING btree (id);
CREATE UNIQUE INDEX uq_process_set_id_product_code ON public.process_set USING btree (id, product_code);
CREATE UNIQUE INDEX uq_process_set_scope_kind_scope_code_product_code_7107828f ON public.process_set USING btree (scope_kind, scope_code, product_code, set_version);

CREATE TRIGGER process_set_version_immutable BEFORE UPDATE ON public.process_set FOR EACH ROW EXECUTE FUNCTION protect_process_set_version();
CREATE TRIGGER processing_scope_reference BEFORE INSERT OR UPDATE OF scope_kind, scope_code, department_code ON public.process_set FOR EACH ROW EXECUTE FUNCTION check_processing_scope();
```

</details>

<a id="db-process-set-member"></a>

### 12.15 工艺步骤 `process_set_member`

新建或编辑路线时写入工艺、序号、单价和检验安排。中间工艺须配置检验；末道接主流程

建表见 [07_workshop.sql:20](../database/schema/07_workshop.sql#L20)。归属 `engineering`，ORM 为 [ProcessSetMember](../backend/src/modules/engineering/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `process_set_id` | `bigint` | 否 | — | 选用的工艺路线版本记录 |
| `process_code` | `text` | 否 | — | 工艺编码 |
| `unit_price` | `numeric(14,2)` | 是 | — | 加工单价 |
| `step_no` | `integer` | 否 | — | 路线步骤顺序 |
| `inspection_after` | `text` | 是 | — | 工艺后检验安排 |

直接引用本表的表包括 `assignment`。

<details>
<summary>约束、索引和触发器（7 / 3 / 1）</summary>

```sql
process_set_member_pkey    PRIMARY KEY (process_set_id, process_code)
uq_process_set_member_step    UNIQUE (process_set_id, step_no)
fk_process_set_member_process_code    FOREIGN KEY (process_code) REFERENCES process(code)
fk_process_set_member_process_set_id    FOREIGN KEY (process_set_id) REFERENCES process_set(id)
ck_process_set_member_inspection_after    CHECK ((inspection_after = ANY (ARRAY['self'::text, 'OP-QC-IQC'::text, 'OP-QC-IPQC'::text, 'OP-QC-FQC'::text, 'OP-QC-OQC'::text, 'OP-QC-LINE'::text])))
ck_process_set_member_step    CHECK ((step_no > 0))
ck_process_set_member_unit_price_5    CHECK ((unit_price >= (0)::numeric))

CREATE INDEX idx_process_set_member_process_code ON public.process_set_member USING btree (process_code);
CREATE UNIQUE INDEX process_set_member_pkey ON public.process_set_member USING btree (process_set_id, process_code);
CREATE UNIQUE INDEX uq_process_set_member_step ON public.process_set_member USING btree (process_set_id, step_no);

CREATE TRIGGER process_set_members_immutable BEFORE INSERT OR DELETE OR UPDATE ON public.process_set_member FOR EACH ROW EXECUTE FUNCTION protect_process_set_members();
```

</details>


## 13 订单、计划与任务

```mermaid
erDiagram
    customer_order ||--o{ customer_order_item : "order_no"
    customer_order ||--o{ production_plan : "order_no"
    customer_order_item ||--o{ production_plan_item : "order_item_id"
    production_plan ||--o{ production_plan_item : "plan_no"
    stocking_plan ||--o{ stocking_plan_item : "plan_no"
```

<a id="db-customer-order"></a>

### 13.1 客户订单 `customer_order`

创建草稿后发布。交齐自动完成，结单保留办理人和时间；取消不物理删除已关联事实。上游单号不参与额度。

建表见 [05_orders.sql:3](../database/schema/05_orders.sql#L3)。归属 `customer_orders`，ORM 为 [CustomerOrder](../backend/src/modules/customer_orders/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `customer_code` | `text` | 否 | — | 客户档案编码 |
| `upstream_no` | `text` | 是 | — | 上游单号，仅备注 |
| `order_date` | `date` | 否 | — | 下单日期 |
| `delivery_date` | `date` | 否 | — | 约定交货日期 |
| `note` | `text` | 否 | `''::text` | 业务备注 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |
| `closed_by` | `bigint` | 是 | — | 结单账户 |
| `closed_at` | `timestamp with time zone` | 是 | — | 结单时间 |
| `revision` | `integer` | 否 | `1` | 并发修改修订值 |
| `status` | `text` | 否 | `'draft'::text` | 当前业务状态 |

直接引用本表的表包括 `customer_order_item`、`production_plan`、`sales_shipment`。

<details>
<summary>约束、索引和触发器（12 / 6 / 0）</summary>

```sql
customer_order_pkey    PRIMARY KEY (no)
uq_customer_order_no_customer_code    UNIQUE (no, customer_code)
fk_customer_order_closed_by    FOREIGN KEY (closed_by) REFERENCES users(id)
fk_customer_order_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_customer_order_customer_code    FOREIGN KEY (customer_code) REFERENCES customer(code)
ck_customer_order_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_customer_order_closed_at_7    CHECK ((closed_at >= created_at))
ck_customer_order_closed_by_6    CHECK (((closed_by IS NULL) = (closed_at IS NULL)))
ck_customer_order_closed_status    CHECK (((status = 'closed'::text) = (closed_at IS NOT NULL)))
ck_customer_order_delivery_date_5    CHECK ((delivery_date >= order_date))
ck_customer_order_revision_8    CHECK ((revision > 0))
ck_customer_order_status    CHECK ((status = ANY (ARRAY['draft'::text, 'published'::text, 'cancelled'::text, 'completed'::text, 'closed'::text])))

CREATE UNIQUE INDEX customer_order_pkey ON public.customer_order USING btree (no);
CREATE INDEX idx_customer_order_closed_by_reference ON public.customer_order USING btree (closed_by) WHERE (closed_by IS NOT NULL);
CREATE INDEX idx_customer_order_created_by_reference ON public.customer_order USING btree (created_by);
CREATE INDEX idx_customer_order_customer_code_order_date_no ON public.customer_order USING btree (customer_code, order_date, no);
CREATE INDEX idx_customer_order_delivery_date_no ON public.customer_order USING btree (delivery_date, no);
CREATE UNIQUE INDEX uq_customer_order_no_customer_code ON public.customer_order USING btree (no, customer_code);
```

</details>

<a id="db-customer-order-item"></a>

### 13.2 订单明细 `customer_order_item`

按客编保存订购数与备注，不提前绑定厂编。已交数由确认出库及撤回分录维护。

建表见 [05_orders.sql:32](../database/schema/05_orders.sql#L32)。归属 `customer_orders`，ORM 为 [CustomerOrderItem](../backend/src/modules/customer_orders/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `order_no` | `text` | 否 | — | 客户单号 |
| `customer_product_code` | `text` | 否 | — | 客编 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |
| `delivered_quantity` | `bigint` | 否 | `0` | 当前已交货件数 |
| `note` | `text` | 否 | `''::text` | 业务备注 |

直接引用本表的表包括 `operation_ledger_line`、`production_plan_item`、`sales_shipment_item`。

<details>
<summary>约束、索引和触发器（6 / 3 / 0）</summary>

```sql
customer_order_item_pkey    PRIMARY KEY (id)
uq_customer_order_item_id_order_no    UNIQUE (id, order_no)
fk_customer_order_item_order_no    FOREIGN KEY (order_no) REFERENCES customer_order(no)
ck_customer_order_item_btrim_5    CHECK ((btrim(customer_product_code) <> ''::text))
ck_customer_order_item_delivered_quantity_4    CHECK (((delivered_quantity >= 0) AND (delivered_quantity <= quantity)))
ck_customer_order_item_quantity_3    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE UNIQUE INDEX customer_order_item_pkey ON public.customer_order_item USING btree (id);
CREATE INDEX idx_customer_order_item_order_no_id ON public.customer_order_item USING btree (order_no, id);
CREATE UNIQUE INDEX uq_customer_order_item_id_order_no ON public.customer_order_item USING btree (id, order_no);
```

</details>

<a id="db-production-plan"></a>

### 13.3 生产与补料计划 `production_plan`

按客户订单建计划。补料头引用原生产计划，普通计划不填来源。状态和修订随发布、完成、取消等动作维护。

建表见 [06_plans.sql:3](../database/schema/06_plans.sql#L3)。归属 `planning`，ORM 为 [ProductionPlan](../backend/src/modules/planning/plans/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `status` | `text` | 否 | `'draft'::text` | 当前业务状态 |
| `note` | `text` | 否 | `''::text` | 业务备注 |
| `revision` | `integer` | 否 | `1` | 并发修改修订值 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |
| `published_by` | `bigint` | 是 | — | 发布账户 |
| `published_at` | `timestamp with time zone` | 是 | — | 发布时间 |
| `completed_by` | `bigint` | 是 | — | 完成账户 |
| `completed_at` | `timestamp with time zone` | 是 | — | 完成时间 |
| `cancelled_by` | `bigint` | 是 | — | 取消账户 |
| `cancelled_at` | `timestamp with time zone` | 是 | — | 取消时间 |
| `order_no` | `text` | 否 | — | 客户单号 |
| `source_plan_no` | `text` | 是 | — | 补料引用的原计划号 |

直接引用本表的表包括 `production_plan`、`production_plan_item`。

<details>
<summary>约束、索引和触发器（19 / 9 / 1）</summary>

```sql
production_plan_pkey    PRIMARY KEY (no)
uq_production_plan_no_order_no    UNIQUE (no, order_no)
fk_production_plan_cancelled_by    FOREIGN KEY (cancelled_by) REFERENCES users(id)
fk_production_plan_completed_by    FOREIGN KEY (completed_by) REFERENCES users(id)
fk_production_plan_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_production_plan_order_no    FOREIGN KEY (order_no) REFERENCES customer_order(no)
fk_production_plan_published_by    FOREIGN KEY (published_by) REFERENCES users(id)
fk_production_plan_source    FOREIGN KEY (source_plan_no, order_no) REFERENCES production_plan(no, order_no)
ck_production_plan_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_production_plan_cancelled_at_12    CHECK (((cancelled_at IS NOT NULL) = (cancelled_by IS NOT NULL)))
ck_production_plan_cancelled_by_11    CHECK (((cancelled_by IS NOT NULL) = (status = 'cancelled'::text)))
ck_production_plan_completed_at_10    CHECK (((completed_at IS NOT NULL) = (completed_by IS NOT NULL)))
ck_production_plan_completed_by_9    CHECK (((completed_by IS NOT NULL) = (status = 'completed'::text)))
ck_production_plan_published_at_13    CHECK (((published_at >= created_at) AND (completed_at >= published_at) AND (cancelled_at >= created_at)))
ck_production_plan_published_at_8    CHECK (((published_at IS NOT NULL) = (published_by IS NOT NULL)))
ck_production_plan_published_by_7    CHECK (((published_by IS NOT NULL) = (status = ANY (ARRAY['published'::text, 'completed'::text]))))
ck_production_plan_revision_3    CHECK ((revision > 0))
ck_production_plan_source    CHECK ((source_plan_no <> no))
ck_production_plan_status_2    CHECK ((status = ANY (ARRAY['draft'::text, 'published'::text, 'completed'::text, 'cancelled'::text])))

CREATE INDEX idx_production_plan_cancelled_by_reference ON public.production_plan USING btree (cancelled_by) WHERE (cancelled_by IS NOT NULL);
CREATE INDEX idx_production_plan_completed_by_reference ON public.production_plan USING btree (completed_by) WHERE (completed_by IS NOT NULL);
CREATE INDEX idx_production_plan_created_by_reference ON public.production_plan USING btree (created_by);
CREATE INDEX idx_production_plan_order_no_created_at_no ON public.production_plan USING btree (order_no, created_at, no);
CREATE INDEX idx_production_plan_published_by_reference ON public.production_plan USING btree (published_by) WHERE (published_by IS NOT NULL);
CREATE INDEX idx_production_plan_source ON public.production_plan USING btree (source_plan_no, order_no) WHERE (source_plan_no IS NOT NULL);
CREATE INDEX idx_production_plan_status_created_at_no ON public.production_plan USING btree (status, created_at, no);
CREATE UNIQUE INDEX production_plan_pkey ON public.production_plan USING btree (no);
CREATE UNIQUE INDEX uq_production_plan_no_order_no ON public.production_plan USING btree (no, order_no);

CREATE TRIGGER production_plan_source BEFORE INSERT OR UPDATE OF source_plan_no, status ON public.production_plan FOR EACH ROW EXECUTE FUNCTION check_production_plan_source();
```

</details>

<a id="db-production-plan-item"></a>

### 13.4 生产与补料明细 `production_plan_item`

选订单行和厂编、表面效果编号、版本，补料另选原计划行。冻结针对明细，不能按整个订单一并冻结。

建表见 [06_plans.sql:41](../database/schema/06_plans.sql#L41)。归属 `planning`，ORM 为 [ProductionPlanItem](../backend/src/modules/planning/plans/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `plan_no` | `text` | 否 | — | 所属计划号 |
| `order_no` | `text` | 否 | — | 客户单号 |
| `order_item_id` | `bigint` | 否 | — | 客户订单明细 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |
| `frozen` | `boolean` | 否 | `false` | 该计划明细是否冻结 |
| `source_plan_item_id` | `bigint` | 是 | — | 补料引用的原计划明细 |

直接引用本表的表包括 `production_plan_item`。

<details>
<summary>约束、索引和触发器（9 / 7 / 2）</summary>

```sql
production_plan_item_pkey    PRIMARY KEY (id)
uq_production_plan_item_id_product_code_finishing_code_version    UNIQUE (id, product_code, finishing_code, version)
uq_production_plan_item_plan_no_order_item_id_product__c0c73bcc    UNIQUE (plan_no, order_item_id, product_code, finishing_code, version)
uq_production_plan_item_source    UNIQUE (source_plan_item_id, plan_no)
fk_production_plan_item_order_item_id_order_no    FOREIGN KEY (order_item_id, order_no) REFERENCES customer_order_item(id, order_no)
fk_production_plan_item_plan_no_order_no    FOREIGN KEY (plan_no, order_no) REFERENCES production_plan(no, order_no)
fk_production_plan_item_product_code_finishing_code_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)
fk_production_plan_item_source    FOREIGN KEY (source_plan_item_id) REFERENCES production_plan_item(id)
ck_production_plan_item_quantity_6    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_production_plan_item_order_item_id_order_no ON public.production_plan_item USING btree (order_item_id, order_no);
CREATE INDEX idx_production_plan_item_plan_no_id ON public.production_plan_item USING btree (plan_no, id);
CREATE INDEX idx_production_plan_item_product_code_finishing_code_version ON public.production_plan_item USING btree (product_code, finishing_code, version);
CREATE UNIQUE INDEX production_plan_item_pkey ON public.production_plan_item USING btree (id);
CREATE UNIQUE INDEX uq_production_plan_item_id_product_code_finishing_code_version ON public.production_plan_item USING btree (id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_production_plan_item_plan_no_order_item_id_product__c0c73bcc ON public.production_plan_item USING btree (plan_no, order_item_id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_production_plan_item_source ON public.production_plan_item USING btree (source_plan_item_id, plan_no);

CREATE TRIGGER production_item_identity BEFORE DELETE OR UPDATE ON public.production_plan_item FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('production');
CREATE TRIGGER production_item_source BEFORE INSERT OR UPDATE OF plan_no, source_plan_item_id, order_item_id, product_code, finishing_code, version ON public.production_plan_item FOR EACH ROW EXECUTE FUNCTION check_production_item_source();
```

</details>

<a id="db-stocking-plan"></a>

### 13.5 备料计划 `stocking_plan`

独立建单，无订单外键。与生产计划分开发布和完成，不能按相同单号直接连接。

建表见 [06_plans.sql:63](../database/schema/06_plans.sql#L63)。归属 `planning`，ORM 为 [StockingPlan](../backend/src/modules/planning/plans/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `status` | `text` | 否 | `'draft'::text` | 当前业务状态 |
| `note` | `text` | 否 | `''::text` | 业务备注 |
| `revision` | `integer` | 否 | `1` | 并发修改修订值 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | `CURRENT_TIMESTAMP` | 创建时间 |
| `published_by` | `bigint` | 是 | — | 发布账户 |
| `published_at` | `timestamp with time zone` | 是 | — | 发布时间 |
| `completed_by` | `bigint` | 是 | — | 完成账户 |
| `completed_at` | `timestamp with time zone` | 是 | — | 完成时间 |
| `cancelled_by` | `bigint` | 是 | — | 取消账户 |
| `cancelled_at` | `timestamp with time zone` | 是 | — | 取消时间 |

直接引用本表的表包括 `stocking_plan_item`。

<details>
<summary>约束、索引和触发器（15 / 6 / 0）</summary>

```sql
stocking_plan_pkey    PRIMARY KEY (no)
fk_stocking_plan_cancelled_by    FOREIGN KEY (cancelled_by) REFERENCES users(id)
fk_stocking_plan_completed_by    FOREIGN KEY (completed_by) REFERENCES users(id)
fk_stocking_plan_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_stocking_plan_published_by    FOREIGN KEY (published_by) REFERENCES users(id)
ck_stocking_plan_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_stocking_plan_cancelled_at_12    CHECK (((cancelled_at IS NOT NULL) = (cancelled_by IS NOT NULL)))
ck_stocking_plan_cancelled_by_11    CHECK (((cancelled_by IS NOT NULL) = (status = 'cancelled'::text)))
ck_stocking_plan_completed_at_10    CHECK (((completed_at IS NOT NULL) = (completed_by IS NOT NULL)))
ck_stocking_plan_completed_by_9    CHECK (((completed_by IS NOT NULL) = (status = 'completed'::text)))
ck_stocking_plan_published_at_13    CHECK (((published_at >= created_at) AND (completed_at >= published_at) AND (cancelled_at >= created_at)))
ck_stocking_plan_published_at_8    CHECK (((published_at IS NOT NULL) = (published_by IS NOT NULL)))
ck_stocking_plan_published_by_7    CHECK (((published_by IS NOT NULL) = (status = ANY (ARRAY['published'::text, 'completed'::text]))))
ck_stocking_plan_revision_3    CHECK ((revision > 0))
ck_stocking_plan_status_2    CHECK ((status = ANY (ARRAY['draft'::text, 'published'::text, 'completed'::text, 'cancelled'::text])))

CREATE INDEX idx_stocking_plan_cancelled_by_reference ON public.stocking_plan USING btree (cancelled_by) WHERE (cancelled_by IS NOT NULL);
CREATE INDEX idx_stocking_plan_completed_by_reference ON public.stocking_plan USING btree (completed_by) WHERE (completed_by IS NOT NULL);
CREATE INDEX idx_stocking_plan_created_by_reference ON public.stocking_plan USING btree (created_by);
CREATE INDEX idx_stocking_plan_published_by_reference ON public.stocking_plan USING btree (published_by) WHERE (published_by IS NOT NULL);
CREATE INDEX idx_stocking_plan_status_created_at_no ON public.stocking_plan USING btree (status, created_at, no);
CREATE UNIQUE INDEX stocking_plan_pkey ON public.stocking_plan USING btree (no);
```

</details>

<a id="db-stocking-plan-item"></a>

### 13.6 备料明细 `stocking_plan_item`

成品按完整流程，配件备料指定起点和实际入库节点或独立质检工序。条件必填由组合检查和应用校验共同保障。

建表见 [06_plans.sql:95](../database/schema/06_plans.sql#L95)。归属 `planning`，ORM 为 [StockingPlanItem](../backend/src/modules/planning/plans/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `plan_no` | `text` | 否 | — | 所属计划号 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `item_kind` | `text` | 否 | — | 配件、装配体或成品类别 |
| `part_code` | `text` | 是 | — | 配件编码 |
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `first_node_code` | `text` | 是 | — | 备料起点 |
| `entry_point_code` | `text` | 是 | — | 入库点标识 |
| `entry_node_code` | `text` | 是 | — | 实际入库节点 |
| `qc_node_code` | `text` | 是 | — | 检验工序编码 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（12 / 7 / 1）</summary>

```sql
stocking_plan_item_pkey    PRIMARY KEY (id)
uq_stocking_plan_item_id_product_code_finishing_code_version    UNIQUE (id, product_code, finishing_code, version)
uq_stocking_plan_item_plan_product_finishing_version_part    UNIQUE NULLS NOT DISTINCT (plan_no, product_code, finishing_code, version, part_code)
fk_stocking_plan_item_plan_no    FOREIGN KEY (plan_no) REFERENCES stocking_plan(no)
fk_stocking_plan_item_product_code_finishing_code_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)
fk_stocking_plan_item_product_code_finishing_code_part_code    FOREIGN KEY (product_code, finishing_code, part_code) REFERENCES product_part_bom(product_code, finishing_code, part_code)
fk_stocking_plan_item_qc_node_code    FOREIGN KEY (qc_node_code) REFERENCES product_operation_node(code)
fk_stocking_plan_item_route_id_entry_node_code    FOREIGN KEY (route_id, entry_node_code) REFERENCES product_route_node(route_id, code)
fk_stocking_plan_item_route_id_first_node_code    FOREIGN KEY (route_id, first_node_code) REFERENCES product_route_node(route_id, code)
fk_stocking_plan_item_route_id_product_finishing_version    FOREIGN KEY (route_id, product_code, finishing_code, version) REFERENCES product_route(id, product_code, finishing_code, version)
ck_stocking_plan_item_item_kind_11    CHECK ((((item_kind = 'finished'::text) AND (num_nonnulls(part_code, first_node_code, entry_point_code, entry_node_code, qc_node_code) = 0)) OR ((item_kind = 'part'::text) AND (part_code IS NOT NULL) AND (first_node_code IS NOT NULL) AND (entry_point_code IS NOT NULL) AND (((entry_node_code IS NOT NULL) AND (qc_node_code IS NULL)) OR ((entry_node_code IS NULL) AND (qc_node_code IS NOT NULL))))))
ck_stocking_plan_item_quantity_10    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_stocking_plan_item_product_code_finishing_code_version ON public.stocking_plan_item USING btree (product_code, finishing_code, version);
CREATE INDEX idx_stocking_plan_item_qc_node_code_active ON public.stocking_plan_item USING btree (qc_node_code) WHERE (qc_node_code IS NOT NULL);
CREATE INDEX idx_stocking_plan_item_route_id_entry_node_code ON public.stocking_plan_item USING btree (route_id, entry_node_code);
CREATE INDEX idx_stocking_plan_item_route_id_first_node_code ON public.stocking_plan_item USING btree (route_id, first_node_code);
CREATE UNIQUE INDEX stocking_plan_item_pkey ON public.stocking_plan_item USING btree (id);
CREATE UNIQUE INDEX uq_stocking_plan_item_id_product_code_finishing_code_version ON public.stocking_plan_item USING btree (id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_stocking_plan_item_plan_product_finishing_version_part ON public.stocking_plan_item USING btree (plan_no, product_code, finishing_code, version, part_code) NULLS NOT DISTINCT;

CREATE TRIGGER stocking_item_identity BEFORE DELETE OR UPDATE ON public.stocking_plan_item FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('stocking');
```

</details>

<a id="db-operation-task"></a>

### 13.7 工序任务 `operation_task`

计划发布后按明细和图节点生成。排产维护日期，派工前允许按规则配置路线。入库按实收统计，不生成虚拟仓库任务。

建表见 [08_tasks.sql:3](../database/schema/08_tasks.sql#L3)。归属 `planning`，ORM 为 [OperationTask](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `plan_type` | `text` | 否 | — | 生产或备料计划分类 |
| `plan_id` | `bigint` | 否 | — | 对应类型的计划明细主键 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `node_code` | `text` | 是 | — | 图内节点编码 |
| `preparation_qc_node_code` | `text` | 是 | — | 备料单独指定的质检工序 |
| `operation_node_code` | `text` | 否 | — | 工序定义编码 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `item_kind` | `text` | 否 | — | 配件、装配体或成品类别 |
| `item_code` | `text` | 否 | — | 物料编码 |
| `task_quantity` | `bigint` | 否 | — | 任务目标数量 |
| `due_date` | `date` | 是 | — | 排产日期 |
| `process_set_id` | `bigint` | 是 | — | 选用的工艺路线版本记录 |

直接引用本表的表包括 `assignment`、`inspection`、`inspection_result`、`material_move_line`、`material_request`、`purchase_order`、`repair`、`stock_in_operation`、`stock_progress`。

<details>
<summary>约束、索引和触发器（16 / 11 / 2）</summary>

```sql
operation_task_pkey    PRIMARY KEY (id)
uq_operation_task_id_process_set_id    UNIQUE (id, process_set_id)
uq_operation_task_id_product_code_finishing_code_version    UNIQUE (id, product_code, finishing_code, version)
uq_operation_task_plan_type_plan_id_node_code_preparat_f271783d    UNIQUE NULLS NOT DISTINCT (plan_type, plan_id, node_code, preparation_qc_node_code, item_code)
fk_operation_task_operation_node_code_department_code    FOREIGN KEY (operation_node_code, department_code) REFERENCES product_operation_node(code, department_code)
fk_operation_task_preparation_qc_node_code    FOREIGN KEY (preparation_qc_node_code) REFERENCES product_operation_node(code)
fk_operation_task_process_set_id_product_code    FOREIGN KEY (process_set_id, product_code) REFERENCES process_set(id, product_code)
fk_operation_task_product_code_finishing_code_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)
fk_operation_task_product_finishing_item_code_item_kind    FOREIGN KEY (product_code, finishing_code, item_code, item_kind) REFERENCES product_material(product_code, finishing_code, item_code, item_kind)
fk_operation_task_route_id_node_code_operation_node_code    FOREIGN KEY (route_id, node_code, operation_node_code) REFERENCES product_route_node(route_id, code, operation_node_code)
fk_operation_task_route_id_product_code_finishing_code_version    FOREIGN KEY (route_id, product_code, finishing_code, version) REFERENCES product_route(id, product_code, finishing_code, version)
ck_operation_task_node_code_14    CHECK ((((node_code IS NOT NULL) AND (preparation_qc_node_code IS NULL)) OR ((node_code IS NULL) AND (plan_type = 'stocking'::text) AND (preparation_qc_node_code IS NOT NULL) AND (preparation_qc_node_code = operation_node_code) AND (department_code = 'qc'::text))))
ck_operation_task_plan_id_2    CHECK ((plan_id > 0))
ck_operation_task_plan_type_1    CHECK ((plan_type = ANY (ARRAY['production'::text, 'stocking'::text])))
ck_operation_task_process_set_id_15    CHECK (((process_set_id IS NULL) OR (process_set_id > 0)))
ck_operation_task_task_quantity_13    CHECK (((task_quantity >= 1) AND (task_quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_operation_task_department_code_due_date_id ON public.operation_task USING btree (department_code, due_date, id);
CREATE INDEX idx_operation_task_operation_node_code_department_code ON public.operation_task USING btree (operation_node_code, department_code);
CREATE INDEX idx_operation_task_plan_type_plan_id_id ON public.operation_task USING btree (plan_type, plan_id, id);
CREATE INDEX idx_operation_task_preparation_qc_node_code_reference ON public.operation_task USING btree (preparation_qc_node_code) WHERE (preparation_qc_node_code IS NOT NULL);
CREATE INDEX idx_operation_task_process_set_id_active ON public.operation_task USING btree (process_set_id) WHERE (process_set_id IS NOT NULL);
CREATE INDEX idx_operation_task_product_code_reference ON public.operation_task USING btree (product_code);
CREATE INDEX idx_operation_task_route_id_node_code ON public.operation_task USING btree (route_id, node_code);
CREATE UNIQUE INDEX operation_task_pkey ON public.operation_task USING btree (id);
CREATE UNIQUE INDEX uq_operation_task_id_process_set_id ON public.operation_task USING btree (id, process_set_id);
CREATE UNIQUE INDEX uq_operation_task_id_product_code_finishing_code_version ON public.operation_task USING btree (id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_operation_task_plan_type_plan_id_node_code_preparat_f271783d ON public.operation_task USING btree (plan_type, plan_id, node_code, preparation_qc_node_code, item_code) NULLS NOT DISTINCT;

CREATE TRIGGER task_identity BEFORE UPDATE ON public.operation_task FOR EACH ROW EXECUTE FUNCTION protect_task_identity();
CREATE TRIGGER task_plan_reference BEFORE INSERT OR UPDATE OF plan_type, plan_id, product_code, finishing_code, version, preparation_qc_node_code ON public.operation_task FOR EACH ROW EXECUTE FUNCTION check_task_plan_reference();
```

</details>


## 14 物料身份、进度与余额

```mermaid
erDiagram
    stock ||--o{ stock_progress : "stock_id"
    stock_progress ||--o{ stock_progress_operation : "progress_id"
    stock_progress ||--o{ stock_progress_process : "progress_id"
    stock_progress ||--o{ stock_in_operation : "progress_id"
    stock ||--o{ stock_in_operation : "stock_id"
    stock_progress ||--o{ stock_in_warehouse : "progress_id"
    stock ||--o{ stock_in_warehouse : "stock_id"
    stock ||--o{ stock_in_document : "stock_id"
    stock_in_document |o--o{ stock_in_document_item : "stock_in_document_id"
    stock_in_document |o--o{ stock_source_balance : "stock_in_document_id"
    stock_in_operation |o--o{ stock_source_balance : "stock_in_operation_id"
    stock_in_warehouse |o--o{ stock_source_balance : "stock_in_warehouse_id"
```

<a id="db-stock"></a>

### 14.1 物料总量 `stock`

按厂编、表面效果编号、版本、物料编码确定身份。数量是总量投影，不是某仓可发数，不得与三类余额再相加。

建表见 [11_inventory.sql:14](../database/schema/11_inventory.sql#L14)。归属 `planning`，ORM 为 [Stock](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `item_code` | `text` | 否 | — | 物料编码 |
| `quantity` | `bigint` | 否 | `0` | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `assignment`、`inspection`、`inspection_result`、`material_move_line`、`repair`、`repair_item`、`stock_in_document`、`stock_in_operation`、`stock_in_warehouse`、`stock_progress`。

<details>
<summary>约束、索引和触发器（6 / 3 / 1）</summary>

```sql
stock_pkey    PRIMARY KEY (id)
uq_stock_id_product_code_finishing_code_version    UNIQUE (id, product_code, finishing_code, version)
uq_stock_product_code_finishing_code_version_item_code    UNIQUE (product_code, finishing_code, version, item_code)
fk_stock_product_code_finishing_code_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)
fk_stock_product_code_finishing_code_item_code    FOREIGN KEY (product_code, finishing_code, item_code) REFERENCES product_material(product_code, finishing_code, item_code)
ck_stock_quantity_5    CHECK (((quantity >= 0) AND (quantity <= '9007199254740991'::bigint)))

CREATE UNIQUE INDEX stock_pkey ON public.stock USING btree (id);
CREATE UNIQUE INDEX uq_stock_id_product_code_finishing_code_version ON public.stock USING btree (id, product_code, finishing_code, version);
CREATE UNIQUE INDEX uq_stock_product_code_finishing_code_version_item_code ON public.stock USING btree (product_code, finishing_code, version, item_code);

CREATE TRIGGER dimensions_stock BEFORE UPDATE ON public.stock FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');
```

</details>

<a id="db-stock-progress"></a>

### 14.2 进度快照 `stock_progress`

物料流转时按路线、完成历史、当前工艺任务和入仓位置等复用或建立进度。摘要区分内容，不能拿进度

建表见 [11_inventory.sql:28](../database/schema/11_inventory.sql#L28)。归属 `planning`，ORM 为 [StockProgress](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `process_task_id` | `bigint` | 是 | — | 工艺进度对应任务 |
| `freeze_task_id` | `bigint` | 是 | — | 冻结转仓来源任务 |
| `entry_point_code` | `text` | 是 | — | 入库点标识 |
| `entry_node_code` | `text` | 是 | — | 实际入库节点 |
| `preparation_first_node_code` | `text` | 是 | — | 备料目标起始节点 |
| `content_digest` | `bytea` | 否 | — | 进度内容摘要 |

直接引用本表的表包括 `material_move_line`、`processing_record`、`stock_in_operation`、`stock_in_warehouse`、`stock_progress_operation`、`stock_progress_process`。

<details>
<summary>约束、索引和触发器（13 / 10 / 2）</summary>

```sql
stock_progress_pkey    PRIMARY KEY (id)
uq_stock_progress_id_process_task_id    UNIQUE (id, process_task_id)
uq_stock_progress_id_route_id    UNIQUE (id, route_id)
uq_stock_progress_id_stock_id    UNIQUE (id, stock_id)
fk_stock_progress_freeze_task_id    FOREIGN KEY (freeze_task_id) REFERENCES operation_task(id)
fk_stock_progress_process_task_id    FOREIGN KEY (process_task_id) REFERENCES operation_task(id)
fk_stock_progress_route_id    FOREIGN KEY (route_id) REFERENCES product_route(id)
fk_stock_progress_route_id_entry_node_code    FOREIGN KEY (route_id, entry_node_code) REFERENCES product_route_node(route_id, code)
fk_stock_progress_route_id_preparation_first_node_code    FOREIGN KEY (route_id, preparation_first_node_code) REFERENCES product_route_node(route_id, code)
fk_stock_progress_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
ck_stock_progress_entry_point_code_11    CHECK (((entry_point_code IS NOT NULL) = (num_nonnulls(entry_node_code, preparation_first_node_code) = 1)))
ck_stock_progress_num_nonnulls_10    CHECK ((num_nonnulls(entry_node_code, preparation_first_node_code) <= 1))
ck_stock_progress_octet_length_9    CHECK ((octet_length(content_digest) = 32))

CREATE INDEX idx_stock_progress_freeze_task_id ON public.stock_progress USING btree (freeze_task_id) WHERE (freeze_task_id IS NOT NULL);
CREATE INDEX idx_stock_progress_process_task_id_active ON public.stock_progress USING btree (process_task_id) WHERE (process_task_id IS NOT NULL);
CREATE INDEX idx_stock_progress_route_id_entry_node_code_active ON public.stock_progress USING btree (route_id, entry_node_code) WHERE (entry_node_code IS NOT NULL);
CREATE INDEX idx_stock_progress_route_id_preparation_first_node_code_active ON public.stock_progress USING btree (route_id, preparation_first_node_code) WHERE (preparation_first_node_code IS NOT NULL);
CREATE INDEX idx_stock_progress_route_id_reference ON public.stock_progress USING btree (route_id);
CREATE INDEX idx_stock_progress_stock_id_content_digest ON public.stock_progress USING btree (stock_id, content_digest);
CREATE UNIQUE INDEX stock_progress_pkey ON public.stock_progress USING btree (id);
CREATE UNIQUE INDEX uq_stock_progress_id_process_task_id ON public.stock_progress USING btree (id, process_task_id);
CREATE UNIQUE INDEX uq_stock_progress_id_route_id ON public.stock_progress USING btree (id, route_id);
CREATE UNIQUE INDEX uq_stock_progress_id_stock_id ON public.stock_progress USING btree (id, stock_id);

CREATE TRIGGER immutable_stock_progress BEFORE DELETE OR UPDATE ON public.stock_progress FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER stock_progress_scope BEFORE INSERT ON public.stock_progress FOR EACH ROW EXECUTE FUNCTION check_stock_progress_scope();
```

</details>

<a id="db-stock-progress-operation"></a>

### 14.3 已完成工序 `stock_progress_operation`

随进度记录图内已完成节点。同名工序不同节点不得去重成一次。登记入库可手选已有进度。

建表见 [11_inventory.sql:54](../database/schema/11_inventory.sql#L54)。归属 `planning`，ORM 为 [StockProgressOperation](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `progress_id` | `bigint` | 否 | — | 物料加工进度 |
| `route_id` | `bigint` | 否 | — | 工程流程图标识 |
| `node_code` | `text` | 否 | — | 图内节点编码 |

<details>
<summary>约束、索引和触发器（3 / 2 / 2）</summary>

```sql
stock_progress_operation_pkey    PRIMARY KEY (progress_id, route_id, node_code)
fk_stock_progress_operation_progress_id_route_id    FOREIGN KEY (progress_id, route_id) REFERENCES stock_progress(id, route_id)
fk_stock_progress_operation_route_id_node_code    FOREIGN KEY (route_id, node_code) REFERENCES product_route_node(route_id, code)

CREATE INDEX idx_stock_progress_operation_route_id_node_code ON public.stock_progress_operation USING btree (route_id, node_code);
CREATE UNIQUE INDEX stock_progress_operation_pkey ON public.stock_progress_operation USING btree (progress_id, route_id, node_code);

CREATE TRIGGER immutable_stock_progress_operation BEFORE DELETE OR UPDATE ON public.stock_progress_operation FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER progress_operation_extension BEFORE INSERT ON public.stock_progress_operation FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();
```

</details>

<a id="db-stock-progress-process"></a>

### 14.4 已完成工艺 `stock_progress_process`

随进度按任务及工艺写入。加工合格才推进；新任务不直接继承前任务的可跳过步骤。

建表见 [11_inventory.sql:63](../database/schema/11_inventory.sql#L63)。归属 `planning`，ORM 为 [StockProgressProcess](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `progress_id` | `bigint` | 否 | — | 物料加工进度 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `process_code` | `text` | 否 | — | 工艺编码 |

<details>
<summary>约束、索引和触发器（4 / 4 / 3）</summary>

```sql
stock_progress_process_pkey    PRIMARY KEY (id)
uq_stock_progress_process_progress_id_process_code    UNIQUE NULLS NOT DISTINCT (progress_id, process_code)
fk_stock_progress_process_process_code    FOREIGN KEY (process_code) REFERENCES process(code)
fk_stock_progress_process_progress_id_task_id    FOREIGN KEY (progress_id, task_id) REFERENCES stock_progress(id, process_task_id)

CREATE INDEX idx_stock_progress_process_process_code ON public.stock_progress_process USING btree (process_code);
CREATE INDEX idx_stock_progress_process_task_id ON public.stock_progress_process USING btree (task_id);
CREATE UNIQUE INDEX stock_progress_process_pkey ON public.stock_progress_process USING btree (id);
CREATE UNIQUE INDEX uq_stock_progress_process_progress_id_process_code ON public.stock_progress_process USING btree (progress_id, process_code) NULLS NOT DISTINCT;

CREATE TRIGGER immutable_stock_progress_process BEFORE DELETE OR UPDATE ON public.stock_progress_process FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER progress_process_extension BEFORE INSERT ON public.stock_progress_process FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();
CREATE TRIGGER progress_process_member BEFORE INSERT ON public.stock_progress_process FOR EACH ROW EXECUTE FUNCTION check_progress_process_member();
```

</details>

<a id="db-stock-in-operation"></a>

### 14.5 工序余额 `stock_in_operation`

任务内按进度、人员和状态持料。领料接收、派工、结果、退回都可能变更；界面合并行不改变来源。

建表见 [11_inventory.sql:75](../database/schema/11_inventory.sql#L75)。归属 `planning`，ORM 为 [StockInOperation](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `department_code` | `text` | 否 | — | 归属或办理部门 |
| `progress_id` | `bigint` | 否 | — | 物料加工进度 |
| `processing_worker_code` | `text` | 是 | — | 当前持料加工工人 |
| `inspection_worker_code` | `text` | 是 | — | 当前派检工人 |
| `work_status` | `text` | 否 | — | 作业状态 |
| `quality_status` | `text` | 否 | — | 质量状态 |
| `quantity` | `bigint` | 否 | `0` | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `assignment_item`、`inspection_source`、`material_move_line`、`operation_ledger_line`、`repair_item`、`repair_source`、`stock_source_balance`。

<details>
<summary>约束、索引和触发器（13 / 11 / 2）</summary>

```sql
stock_in_operation_pkey    PRIMARY KEY (id)
uq_stock_in_operation_id_stock_id    UNIQUE (id, stock_id)
uq_stock_in_operation_stock_id_task_id_department_code_a50884d0    UNIQUE NULLS NOT DISTINCT (stock_id, task_id, department_code, progress_id, processing_worker_code, inspection_worker_code, work_status, quality_status)
fk_stock_in_operation_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
fk_stock_in_operation_inspection_worker_code    FOREIGN KEY (inspection_worker_code) REFERENCES worker(code)
fk_stock_in_operation_processing_worker_code    FOREIGN KEY (processing_worker_code) REFERENCES worker(code)
fk_stock_in_operation_progress_id_stock_id    FOREIGN KEY (progress_id, stock_id) REFERENCES stock_progress(id, stock_id)
fk_stock_in_operation_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
fk_stock_in_operation_task_id    FOREIGN KEY (task_id) REFERENCES operation_task(id)
ck_stock_in_operation_num_nonnulls_11    CHECK ((num_nonnulls(processing_worker_code, inspection_worker_code) <= 1))
ck_stock_in_operation_quality_status_14    CHECK ((quality_status = ANY (ARRAY['unclassified'::text, 'passed'::text, 'repair'::text, 'scrap'::text])))
ck_stock_in_operation_quantity_9    CHECK (((quantity >= 0) AND (quantity <= '9007199254740991'::bigint)))
ck_stock_in_operation_work_status_13    CHECK ((work_status = ANY (ARRAY['idle'::text, 'processing'::text, 'pending_inspection'::text, 'inspecting'::text, 'pending_repair'::text, 'pending_transfer'::text, 'pending_handoff'::text, 'pending_scrap'::text])))

CREATE INDEX idx_stock_in_operation_department_code_reference ON public.stock_in_operation USING btree (department_code);
CREATE INDEX idx_stock_in_operation_department_code_work_status_tas_50865426 ON public.stock_in_operation USING btree (department_code, work_status, task_id, id) WHERE (quantity > 0);
CREATE INDEX idx_stock_in_operation_inspection_worker_code_id_active ON public.stock_in_operation USING btree (inspection_worker_code, id) WHERE ((inspection_worker_code IS NOT NULL) AND (quantity > 0));
CREATE INDEX idx_stock_in_operation_inspection_worker_code_reference ON public.stock_in_operation USING btree (inspection_worker_code) WHERE (inspection_worker_code IS NOT NULL);
CREATE INDEX idx_stock_in_operation_processing_worker_code_id_active ON public.stock_in_operation USING btree (processing_worker_code, id) WHERE ((processing_worker_code IS NOT NULL) AND (quantity > 0));
CREATE INDEX idx_stock_in_operation_processing_worker_code_reference ON public.stock_in_operation USING btree (processing_worker_code) WHERE (processing_worker_code IS NOT NULL);
CREATE INDEX idx_stock_in_operation_progress_id_stock_id ON public.stock_in_operation USING btree (progress_id, stock_id);
CREATE INDEX idx_stock_in_operation_task_id_id ON public.stock_in_operation USING btree (task_id, id);
CREATE UNIQUE INDEX stock_in_operation_pkey ON public.stock_in_operation USING btree (id);
CREATE UNIQUE INDEX uq_stock_in_operation_id_stock_id ON public.stock_in_operation USING btree (id, stock_id);
CREATE UNIQUE INDEX uq_stock_in_operation_stock_id_task_id_department_code_a50884d0 ON public.stock_in_operation USING btree (stock_id, task_id, department_code, progress_id, processing_worker_code, inspection_worker_code, work_status, quality_status) NULLS NOT DISTINCT;

CREATE TRIGGER dimensions_stock_in_operation BEFORE UPDATE ON public.stock_in_operation FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');
CREATE TRIGGER operation_stock_scope BEFORE INSERT ON public.stock_in_operation FOR EACH ROW EXECUTE FUNCTION check_operation_stock_scope();
```

</details>

<a id="db-stock-in-warehouse"></a>

### 14.6 在仓余额 `stock_in_warehouse`

仓位、进度、质量共同区分库存。实收增加，发料、销售或调出扣减，调入另增。没有当前生产计划外键。

建表见 [11_inventory.sql:104](../database/schema/11_inventory.sql#L104)。归属 `planning`，ORM 为 [StockInWarehouse](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `warehouse_code` | `text` | 否 | — | 仓位编码 |
| `progress_id` | `bigint` | 否 | — | 物料加工进度 |
| `quality_status` | `text` | 否 | — | 质量状态 |
| `quantity` | `bigint` | 否 | `0` | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `material_move_line`、`material_request_item`、`operation_ledger_line`、`sales_shipment_line`、`stock_source_balance`。

<details>
<summary>约束、索引和触发器（8 / 6 / 1）</summary>

```sql
stock_in_warehouse_pkey    PRIMARY KEY (id)
uq_stock_in_warehouse_id_stock_id    UNIQUE (id, stock_id)
uq_stock_in_warehouse_stock_id_warehouse_code_progress_7da9beec    UNIQUE (stock_id, warehouse_code, progress_id, quality_status)
fk_stock_in_warehouse_progress_id_stock_id    FOREIGN KEY (progress_id, stock_id) REFERENCES stock_progress(id, stock_id)
fk_stock_in_warehouse_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
fk_stock_in_warehouse_warehouse_code    FOREIGN KEY (warehouse_code) REFERENCES warehouse_bin(code)
ck_stock_in_warehouse_quality_status_8    CHECK ((quality_status = ANY (ARRAY['unclassified'::text, 'passed'::text, 'repair'::text, 'scrap'::text])))
ck_stock_in_warehouse_quantity_6    CHECK (((quantity >= 0) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_stock_in_warehouse_progress_id_stock_id ON public.stock_in_warehouse USING btree (progress_id, stock_id);
CREATE INDEX idx_stock_in_warehouse_warehouse_code_reference ON public.stock_in_warehouse USING btree (warehouse_code);
CREATE INDEX idx_stock_in_warehouse_warehouse_code_stock_id_id_active ON public.stock_in_warehouse USING btree (warehouse_code, stock_id, id) WHERE (quantity > 0);
CREATE UNIQUE INDEX stock_in_warehouse_pkey ON public.stock_in_warehouse USING btree (id);
CREATE UNIQUE INDEX uq_stock_in_warehouse_id_stock_id ON public.stock_in_warehouse USING btree (id, stock_id);
CREATE UNIQUE INDEX uq_stock_in_warehouse_stock_id_warehouse_code_progress_7da9beec ON public.stock_in_warehouse USING btree (stock_id, warehouse_code, progress_id, quality_status);

CREATE TRIGGER dimensions_stock_in_warehouse BEFORE UPDATE ON public.stock_in_warehouse FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');
```

</details>

<a id="db-stock-in-document"></a>

### 14.7 在单余额 `stock_in_document`

确认发出时从来源转入，实收或取消时扣清。查在单数量用当前余额，不累计历史单据开单数。

建表见 [14_ledger.sql:28](../database/schema/14_ledger.sql#L28)。归属 `planning`，ORM 为 [StockInDocument](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `quantity` | `bigint` | 否 | `0` | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `operation_ledger_line`、`stock_in_document_item`、`stock_source_balance`。

<details>
<summary>约束、索引和触发器（5 / 3 / 1）</summary>

```sql
stock_in_document_pkey    PRIMARY KEY (id)
uq_document_stock    UNIQUE (created_ledger_no, stock_id)
fk_document_creation    FOREIGN KEY (created_ledger_no) REFERENCES operation_ledger(no) DEFERRABLE INITIALLY DEFERRED
fk_document_stock    FOREIGN KEY (stock_id) REFERENCES stock(id)
ck_document_stock_quantity    CHECK (((quantity >= 0) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_document_stock_id ON public.stock_in_document USING btree (stock_id);
CREATE UNIQUE INDEX stock_in_document_pkey ON public.stock_in_document USING btree (id);
CREATE UNIQUE INDEX uq_document_stock ON public.stock_in_document USING btree (created_ledger_no, stock_id);

CREATE TRIGGER dimensions_document_stock BEFORE UPDATE ON public.stock_in_document FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');
```

</details>

<a id="db-stock-in-document-item"></a>

### 14.8 在单来源明细 `stock_in_document_item`

发出时按来源保存份额，关联移动行或送检单。取消按来源还原，少收关联遗失分录，结清后仍供审计。

建表见 [14_ledger.sql:40](../database/schema/14_ledger.sql#L40)。归属 `planning`，ORM 为 [StockInDocumentItem](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `move_line_id` | `bigint` | 是 | — | 移动单明细 |
| `inspection_no` | `text` | 是 | — | 送检单号 |
| `source_ledger_line_id` | `bigint` | 否 | — | 被消耗或追踪的来源分录 |
| `stock_in_document_id` | `bigint` | 是 | — | 在单余额 |
| `credit_line_id` | `bigint` | 是 | — | 转入在单余额的正分录 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `operation_ledger_line`。

<details>
<summary>约束、索引和触发器（12 / 6 / 1）</summary>

```sql
stock_in_document_item_pkey    PRIMARY KEY (id)
uq_document_item_credit    UNIQUE (credit_line_id)
uq_document_item_inspection_source    UNIQUE (inspection_no, source_ledger_line_id)
uq_document_item_move_source    UNIQUE (move_line_id, source_ledger_line_id)
fk_document_item_balance    FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document(id)
fk_document_item_credit    FOREIGN KEY (credit_line_id) REFERENCES operation_ledger_line(id)
fk_document_item_inspection    FOREIGN KEY (inspection_no) REFERENCES inspection(no)
fk_document_item_move    FOREIGN KEY (move_line_id) REFERENCES material_move_line(id)
fk_document_item_source    FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line(id)
ck_document_item_owner    CHECK ((num_nonnulls(move_line_id, inspection_no) = 1))
ck_document_item_posting    CHECK (((stock_in_document_id IS NULL) = (credit_line_id IS NULL)))
ck_document_item_quantity    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_document_item_balance ON public.stock_in_document_item USING btree (stock_in_document_id);
CREATE INDEX idx_document_item_source ON public.stock_in_document_item USING btree (source_ledger_line_id);
CREATE UNIQUE INDEX stock_in_document_item_pkey ON public.stock_in_document_item USING btree (id);
CREATE UNIQUE INDEX uq_document_item_credit ON public.stock_in_document_item USING btree (credit_line_id);
CREATE UNIQUE INDEX uq_document_item_inspection_source ON public.stock_in_document_item USING btree (inspection_no, source_ledger_line_id);
CREATE UNIQUE INDEX uq_document_item_move_source ON public.stock_in_document_item USING btree (move_line_id, source_ledger_line_id);

CREATE TRIGGER document_item_reference BEFORE INSERT OR DELETE OR UPDATE ON public.stock_in_document_item FOR EACH ROW EXECUTE FUNCTION check_document_item_reference();
```

</details>

<a id="db-stock-source-balance"></a>

### 14.9 来源剩余量 `stock_source_balance`

按正向来源分录维护可用余量和所在位置。依统一记账消耗、退回，不在前端让人手选批次。

建表见 [14_ledger.sql:101](../database/schema/14_ledger.sql#L101)。归属 `planning`，ORM 为 [StockSourceBalance](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `source_ledger_line_id` | `bigint` | 否 | — | 被消耗或追踪的来源分录 |
| `stock_in_operation_id` | `bigint` | 是 | — | 工序余额 |
| `stock_in_warehouse_id` | `bigint` | 是 | — | 仓位余额 |
| `stock_in_document_id` | `bigint` | 是 | — | 在单余额 |
| `remaining_quantity` | `bigint` | 否 | `0` | 来源尚未被消耗的数量 |

<details>
<summary>约束、索引和触发器（7 / 6 / 3）</summary>

```sql
stock_source_balance_pkey    PRIMARY KEY (source_ledger_line_id)
fk_source_document    FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document(id)
fk_stock_source_balance_source_ledger_line_id    FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line(id)
fk_stock_source_balance_stock_in_operation_id    FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation(id)
fk_stock_source_balance_stock_in_warehouse_id    FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse(id)
ck_stock_source_balance_num_nonnulls_5    CHECK ((num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_document_id) = 1))
ck_stock_source_balance_remaining_quantity_6    CHECK (((remaining_quantity >= 0) AND (remaining_quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_document_source ON public.stock_source_balance USING btree (stock_in_document_id);
CREATE INDEX idx_stock_source_balance_stock_in_operation_id_reference ON public.stock_source_balance USING btree (stock_in_operation_id) WHERE (stock_in_operation_id IS NOT NULL);
CREATE INDEX idx_stock_source_balance_stock_in_operation_id_source__5af2a1b3 ON public.stock_source_balance USING btree (stock_in_operation_id, source_ledger_line_id) WHERE ((stock_in_operation_id IS NOT NULL) AND (remaining_quantity > 0));
CREATE INDEX idx_stock_source_balance_stock_in_warehouse_id_reference ON public.stock_source_balance USING btree (stock_in_warehouse_id) WHERE (stock_in_warehouse_id IS NOT NULL);
CREATE INDEX idx_stock_source_balance_stock_in_warehouse_id_source__6a0e2341 ON public.stock_source_balance USING btree (stock_in_warehouse_id, source_ledger_line_id) WHERE ((stock_in_warehouse_id IS NOT NULL) AND (remaining_quantity > 0));
CREATE UNIQUE INDEX stock_source_balance_pkey ON public.stock_source_balance USING btree (source_ledger_line_id);

CREATE TRIGGER dimensions_stock_source_balance BEFORE UPDATE ON public.stock_source_balance FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('remaining_quantity');
CREATE TRIGGER source_balance_reference BEFORE INSERT OR UPDATE OF remaining_quantity ON public.stock_source_balance FOR EACH ROW EXECUTE FUNCTION check_source_balance_reference();
CREATE TRIGGER source_projection_history BEFORE DELETE ON public.stock_source_balance FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
```

</details>

<a id="db-material-stock-consumption"></a>

### 14.10 消耗谱系 `material_stock_consumption`

发生扣料时连接来源、实际扣减分录与可选产出。装配可多来源汇入一项，追溯按边的份额而非重复累加产出。

建表见 [14_ledger.sql:85](../database/schema/14_ledger.sql#L85)。归属 `planning`，ORM 为 [MaterialStockConsumption](../backend/src/modules/planning/ledger/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `source_ledger_line_id` | `bigint` | 否 | — | 被消耗或追踪的来源分录 |
| `consumer_ledger_line_id` | `bigint` | 否 | — | 扣减来源的负分录 |
| `output_ledger_line_id` | `bigint` | 是 | — | 对应产出分录，终止消耗时可无 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（8 / 4 / 2）</summary>

```sql
material_stock_consumption_pkey    PRIMARY KEY (id)
uq_material_stock_consumption_source_ledger_line_id_co_d21cc99e    UNIQUE NULLS NOT DISTINCT (source_ledger_line_id, consumer_ledger_line_id, output_ledger_line_id)
fk_material_stock_consumption_consumer_ledger_line_id    FOREIGN KEY (consumer_ledger_line_id) REFERENCES operation_ledger_line(id)
fk_material_stock_consumption_output_ledger_line_id    FOREIGN KEY (output_ledger_line_id) REFERENCES operation_ledger_line(id)
fk_material_stock_consumption_source_ledger_line_id    FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line(id)
ck_material_stock_consumption_output_ledger_line_id_7    CHECK (((output_ledger_line_id IS NULL) OR ((output_ledger_line_id <> source_ledger_line_id) AND (output_ledger_line_id <> consumer_ledger_line_id))))
ck_material_stock_consumption_quantity_5    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))
ck_material_stock_consumption_source_ledger_line_id_6    CHECK ((source_ledger_line_id <> consumer_ledger_line_id))

CREATE INDEX idx_material_stock_consumption_consumer_ledger_line_id_id ON public.material_stock_consumption USING btree (consumer_ledger_line_id, id);
CREATE INDEX idx_material_stock_consumption_output_ledger_line_id_id_active ON public.material_stock_consumption USING btree (output_ledger_line_id, id) WHERE (output_ledger_line_id IS NOT NULL);
CREATE UNIQUE INDEX material_stock_consumption_pkey ON public.material_stock_consumption USING btree (id);
CREATE UNIQUE INDEX uq_material_stock_consumption_source_ledger_line_id_co_d21cc99e ON public.material_stock_consumption USING btree (source_ledger_line_id, consumer_ledger_line_id, output_ledger_line_id) NULLS NOT DISTINCT;

CREATE TRIGGER consumption_references BEFORE INSERT ON public.material_stock_consumption FOR EACH ROW EXECUTE FUNCTION check_consumption_references();
CREATE TRIGGER immutable_material_stock_consumption BEFORE DELETE OR UPDATE ON public.material_stock_consumption FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
```

</details>


## 15 派工、换件与检验

```mermaid
erDiagram
    assignment ||--o{ assignment_item : "assignment_no"
    assignment |o--o{ repair : "assignment_no"
    inspection_result ||--o{ repair : "source_inspection_result_no"
    repair ||--o{ repair_source : "repair_no"
    repair ||--o{ repair_item : "repair_no"
    assignment |o--o{ processing_record : "assignment_no"
    repair |o--o{ processing_record : "repair_no"
    processing_record |o--o{ inspection : "processing_record_no"
    inspection ||--o{ inspection_source : "inspection_no"
    inspection ||--o{ quality_assignment : "inspection_no"
    inspection |o--o{ inspection_result : "inspection_no"
    processing_record |o--o{ inspection_result : "processing_record_no"
    quality_assignment |o--o{ inspection_result : "quality_assignment_no"
    inspection_result ||--o{ inspection_result_output : "inspection_result_no"
```

<a id="db-assignment"></a>

### 15.1 派工单 `assignment`

一次派工确定任务、工人、工艺和产出数量。装配按套，投入配件数另列。撤回靠冲销事实。

建表见 [09_execution.sql:1](../database/schema/09_execution.sql#L1)。归属 `planning`，ORM 为 [Assignment](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `process_set_id` | `bigint` | 是 | — | 选用的工艺路线版本记录 |
| `process_code` | `text` | 否 | — | 工艺编码 |
| `worker_code` | `text` | 否 | — | 实际加工工人或委外加工商 |
| `output_stock_id` | `bigint` | 否 | — | 产出物料身份 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `assignment_item`、`processing_record`、`repair`。

<details>
<summary>约束、索引和触发器（11 / 9 / 3）</summary>

```sql
assignment_pkey    PRIMARY KEY (no)
fk_assignment_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_assignment_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_assignment_output_stock_id    FOREIGN KEY (output_stock_id) REFERENCES stock(id)
fk_assignment_process_code    FOREIGN KEY (process_code) REFERENCES process(code)
fk_assignment_process_set_id_process_code    FOREIGN KEY (process_set_id, process_code) REFERENCES process_set_member(process_set_id, process_code)
fk_assignment_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_assignment_task_id    FOREIGN KEY (task_id) REFERENCES operation_task(id)
fk_assignment_worker_code    FOREIGN KEY (worker_code) REFERENCES worker(code)
ck_assignment_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_assignment_quantity_8    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE UNIQUE INDEX assignment_pkey ON public.assignment USING btree (no);
CREATE INDEX idx_assignment_created_by_reference ON public.assignment USING btree (created_by);
CREATE INDEX idx_assignment_created_ledger_no_reference ON public.assignment USING btree (created_ledger_no);
CREATE INDEX idx_assignment_output_stock_id ON public.assignment USING btree (output_stock_id);
CREATE INDEX idx_assignment_process_code ON public.assignment USING btree (process_code);
CREATE INDEX idx_assignment_process_set_id_process_code ON public.assignment USING btree (process_set_id, process_code);
CREATE INDEX idx_assignment_reversed_by ON public.assignment USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_assignment_task_id_no ON public.assignment USING btree (task_id, no);
CREATE INDEX idx_assignment_worker_code_created_at_no ON public.assignment USING btree (worker_code, created_at, no);

CREATE TRIGGER assignment_reference BEFORE INSERT ON public.assignment FOR EACH ROW EXECUTE FUNCTION check_assignment_reference();
CREATE TRIGGER immutable_assignment BEFORE DELETE OR UPDATE ON public.assignment FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_assignment BEFORE INSERT ON public.assignment FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
```

</details>

<a id="db-assignment-item"></a>

### 15.2 派工投入 `assignment_item`

派工时按来源余额记录投入件数和单位用量，普通派工与装配汇总不可直接相加当成产量。

建表见 [09_execution.sql:26](../database/schema/09_execution.sql#L26)。归属 `planning`，ORM 为 [AssignmentItem](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `assignment_no` | `text` | 否 | — | 原派工单号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `source_stock_in_operation_id` | `bigint` | 否 | — | 来源工序余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |
| `unit_usage` | `bigint` | 是 | — | 每套投入量 |

<details>
<summary>约束、索引和触发器（7 / 3 / 3）</summary>

```sql
assignment_item_pkey    PRIMARY KEY (id)
uq_assignment_item_assignment_no_line_no    UNIQUE (assignment_no, line_no)
fk_assignment_item_assignment_no    FOREIGN KEY (assignment_no) REFERENCES assignment(no)
fk_assignment_item_source_stock_in_operation_id    FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation(id)
ck_assignment_item_line_no_5    CHECK ((line_no > 0))
ck_assignment_item_quantity_4    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))
ck_assignment_item_unit_usage_6    CHECK (((unit_usage IS NULL) OR ((unit_usage >= 1) AND (unit_usage <= '9007199254740991'::bigint))))

CREATE UNIQUE INDEX assignment_item_pkey ON public.assignment_item USING btree (id);
CREATE INDEX idx_assignment_item_source_stock_in_operation_id ON public.assignment_item USING btree (source_stock_in_operation_id);
CREATE UNIQUE INDEX uq_assignment_item_assignment_no_line_no ON public.assignment_item USING btree (assignment_no, line_no);

CREATE TRIGGER assignment_source_reference BEFORE INSERT ON public.assignment_item FOR EACH ROW EXECUTE FUNCTION check_assignment_source_reference();
CREATE TRIGGER immutable_assignment_item BEFORE DELETE OR UPDATE ON public.assignment_item FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_assignment_item BEFORE INSERT ON public.assignment_item FOR EACH ROW EXECUTE FUNCTION require_open_operation('assignment', 'assignment_no');
```

</details>

<a id="db-repair"></a>

### 15.3 返修单 `repair`

按所选结果剩余返修数整笔派工。过程返修可追溯派工，主流程按结果和物料办理，不能要求一定有原派工单。

建表见 [09_execution.sql:42](../database/schema/09_execution.sql#L42)。归属 `planning`，ORM 为 [Repair](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `assignment_no` | `text` | 是 | — | 原派工单号 |
| `source_inspection_result_no` | `text` | 否 | — | 引发返修的原判定结果 |
| `worker_code` | `text` | 否 | — | 实际加工工人或委外加工商 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `process_code` | `text` | 否 | — | 工艺编码 |
| `output_stock_id` | `bigint` | 否 | — | 产出物料身份 |

直接引用本表的表包括 `processing_record`、`repair_item`、`repair_source`。

<details>
<summary>约束、索引和触发器（13 / 12 / 3）</summary>

```sql
repair_pkey    PRIMARY KEY (no)
uq_repair_no_assignment_no    UNIQUE (no, assignment_no)
fk_repair_assignment_no    FOREIGN KEY (assignment_no) REFERENCES assignment(no)
fk_repair_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_repair_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_repair_output_stock_id    FOREIGN KEY (output_stock_id) REFERENCES stock(id)
fk_repair_process_code    FOREIGN KEY (process_code) REFERENCES process(code)
fk_repair_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_repair_source_inspection_result_no    FOREIGN KEY (source_inspection_result_no) REFERENCES inspection_result(no)
fk_repair_task_id    FOREIGN KEY (task_id) REFERENCES operation_task(id)
fk_repair_worker_code    FOREIGN KEY (worker_code) REFERENCES worker(code)
ck_repair_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_repair_quantity_7    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_repair_assignment_no_no ON public.repair USING btree (assignment_no, no);
CREATE INDEX idx_repair_created_by_reference ON public.repair USING btree (created_by);
CREATE INDEX idx_repair_created_ledger_no_reference ON public.repair USING btree (created_ledger_no);
CREATE INDEX idx_repair_output_stock_id ON public.repair USING btree (output_stock_id);
CREATE INDEX idx_repair_process_code ON public.repair USING btree (process_code);
CREATE INDEX idx_repair_result ON public.repair USING btree (source_inspection_result_no);
CREATE INDEX idx_repair_reversed_by ON public.repair USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_repair_task_id ON public.repair USING btree (task_id);
CREATE INDEX idx_repair_worker_code_created_at_no ON public.repair USING btree (worker_code, created_at, no);
CREATE UNIQUE INDEX repair_pkey ON public.repair USING btree (no);
CREATE UNIQUE INDEX uq_repair_no_assignment_no ON public.repair USING btree (no, assignment_no);
CREATE UNIQUE INDEX uq_repair_process_result ON public.repair USING btree (source_inspection_result_no) WHERE ((assignment_no IS NOT NULL) AND (reversed_by IS NULL));

CREATE TRIGGER immutable_repair BEFORE DELETE OR UPDATE ON public.repair FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_repair BEFORE INSERT ON public.repair FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
CREATE TRIGGER repair_reference BEFORE INSERT ON public.repair FOR EACH ROW EXECUTE FUNCTION check_repair_reference();
```

</details>

<a id="db-repair-source"></a>

### 15.4 返修主料 `repair_source`

记录该返修单从哪些返修余额取走多少主料。一个结果的多份来源不得重复算整笔数量。

建表见 [09_execution.sql:109](../database/schema/09_execution.sql#L109)。归属 `planning`，ORM 为 [RepairSource](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `repair_no` | `text` | 否 | — | 返修单号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `source_stock_in_operation_id` | `bigint` | 否 | — | 来源工序余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（6 / 3 / 3）</summary>

```sql
repair_source_pkey    PRIMARY KEY (id)
uq_repair_source_repair_no_line_no    UNIQUE (repair_no, line_no)
fk_repair_source_repair_no    FOREIGN KEY (repair_no) REFERENCES repair(no)
fk_repair_source_source_stock_in_operation_id    FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation(id)
ck_repair_source_line_no_4    CHECK ((line_no > 0))
ck_repair_source_quantity_5    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_repair_source_source_stock_in_operation_id ON public.repair_source USING btree (source_stock_in_operation_id);
CREATE UNIQUE INDEX repair_source_pkey ON public.repair_source USING btree (id);
CREATE UNIQUE INDEX uq_repair_source_repair_no_line_no ON public.repair_source USING btree (repair_no, line_no);

CREATE TRIGGER immutable_repair_source BEFORE DELETE OR UPDATE ON public.repair_source FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_repair_source BEFORE INSERT ON public.repair_source FOR EACH ROW EXECUTE FUNCTION require_open_operation('repair', 'repair_no');
CREATE TRIGGER repair_source_reference BEFORE INSERT ON public.repair_source FOR EACH ROW EXECUTE FUNCTION check_assignment_source_reference();
```

</details>

<a id="db-repair-item"></a>

### 15.5 返修更换配件 `repair_item`

装配换件时取同任务可用配件并记录数量，旧件按报废处理。它不是返修主料来源，也不是补料计划。

建表见 [09_execution.sql:70](../database/schema/09_execution.sql#L70)。归属 `planning`，ORM 为 [RepairItem](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `repair_no` | `text` | 否 | — | 返修单号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `source_stock_in_operation_id` | `bigint` | 否 | — | 来源工序余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（7 / 4 / 2）</summary>

```sql
repair_item_pkey    PRIMARY KEY (id)
uq_repair_item_repair_no_line_no    UNIQUE (repair_no, line_no)
fk_repair_item_repair_no    FOREIGN KEY (repair_no) REFERENCES repair(no)
fk_repair_item_source    FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation(id)
fk_repair_item_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
ck_repair_item_line_no_5    CHECK ((line_no > 0))
ck_repair_item_quantity_4    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_repair_item_source ON public.repair_item USING btree (source_stock_in_operation_id);
CREATE INDEX idx_repair_item_stock_id ON public.repair_item USING btree (stock_id);
CREATE UNIQUE INDEX repair_item_pkey ON public.repair_item USING btree (id);
CREATE UNIQUE INDEX uq_repair_item_repair_no_line_no ON public.repair_item USING btree (repair_no, line_no);

CREATE TRIGGER immutable_repair_item BEFORE DELETE OR UPDATE ON public.repair_item FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_repair_item BEFORE INSERT ON public.repair_item FOR EACH ROW EXECUTE FUNCTION require_open_operation('repair', 'repair_no');
```

</details>

<a id="db-processing-record"></a>

### 15.6 加工记录 `processing_record`

派工或返修办理自检、送检时保存加工事实及原进度、实际工时。没有独立的登记完工操作要求。

建表见 [09_execution.sql:86](../database/schema/09_execution.sql#L86)。归属 `planning`，ORM 为 [ProcessingRecord](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `assignment_no` | `text` | 是 | — | 原派工单号 |
| `repair_no` | `text` | 是 | — | 返修单号 |
| `prior_progress_id` | `bigint` | 是 | — | 加工前进度 |
| `actual_work_hours` | `numeric(12,4)` | 是 | — | 实际工时 |

直接引用本表的表包括 `inspection`、`inspection_result`。

<details>
<summary>约束、索引和触发器（11 / 9 / 3）</summary>

```sql
processing_record_pkey    PRIMARY KEY (no)
fk_processing_record_assignment_no    FOREIGN KEY (assignment_no) REFERENCES assignment(no)
fk_processing_record_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_processing_record_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_processing_record_prior_progress_id    FOREIGN KEY (prior_progress_id) REFERENCES stock_progress(id)
fk_processing_record_repair_no    FOREIGN KEY (repair_no) REFERENCES repair(no)
fk_processing_record_repair_no_assignment_no    FOREIGN KEY (repair_no, assignment_no) REFERENCES repair(no, assignment_no)
fk_processing_record_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
ck_processing_record_actual_work_hours_6    CHECK ((actual_work_hours >= (0)::numeric))
ck_processing_record_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_processing_record_execution    CHECK (((assignment_no IS NOT NULL) OR (repair_no IS NOT NULL)))

CREATE INDEX idx_processing_record_assignment_no_no ON public.processing_record USING btree (assignment_no, no);
CREATE INDEX idx_processing_record_created_by_reference ON public.processing_record USING btree (created_by);
CREATE INDEX idx_processing_record_created_ledger_no_reference ON public.processing_record USING btree (created_ledger_no);
CREATE INDEX idx_processing_record_prior_progress_id ON public.processing_record USING btree (prior_progress_id);
CREATE INDEX idx_processing_record_repair_no_history ON public.processing_record USING btree (repair_no);
CREATE INDEX idx_processing_record_reversed_by ON public.processing_record USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE UNIQUE INDEX processing_record_pkey ON public.processing_record USING btree (no);
CREATE UNIQUE INDEX uq_processing_record_assignment_no_active ON public.processing_record USING btree (assignment_no) WHERE ((repair_no IS NULL) AND (reversed_by IS NULL));
CREATE UNIQUE INDEX uq_processing_record_repair_no ON public.processing_record USING btree (repair_no) WHERE (reversed_by IS NULL);

CREATE TRIGGER immutable_processing_record BEFORE DELETE OR UPDATE ON public.processing_record FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_processing_record BEFORE INSERT ON public.processing_record FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
CREATE TRIGGER processing_record_reference BEFORE INSERT ON public.processing_record FOR EACH ROW EXECUTE FUNCTION check_processing_record_reference();
```

</details>

<a id="db-inspection"></a>

### 15.7 送检单 `inspection`

确认发出记录来源、检验工序、送检数和办理事实。接收补实收，派检和判定另表；不再关联通用交接单头。

建表见 [10_quality.sql:3](../database/schema/10_quality.sql#L3)。归属 `planning`，ORM 为 [Inspection](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `sent_by` | `bigint` | 是 | — | 发出账户 |
| `sent_at` | `timestamp with time zone` | 是 | — | 发出时间 |
| `sent_ledger_no` | `text` | 是 | — | 发出流水 |
| `received_quantity` | `bigint` | 是 | — | 实收件数 |
| `received_by` | `bigint` | 是 | — | 接收账户 |
| `received_at` | `timestamp with time zone` | 是 | — | 接收时间 |
| `received_ledger_no` | `text` | 是 | — | 接收流水 |
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `processing_record_no` | `text` | 是 | — | 加工记录号 |
| `qc_task_id` | `bigint` | 否 | — | 检验归属任务 |
| `qc_node_code` | `text` | 否 | — | 检验工序编码 |
| `qc_department_code` | `text` | 否 | 存储生成列 s `'qc'::text` | 检验所属部门 |
| `inspection_workshop_code` | `text` | 否 | — | 实际检验车间 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `inspection_type` | `text` | 否 | — | 过程、主流程或冻结转仓检验 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `inspection_result`、`inspection_source`、`quality_assignment`、`stock_in_document_item`。

<details>
<summary>约束、索引和触发器（20 / 15 / 4）</summary>

```sql
inspection_pkey    PRIMARY KEY (no)
uq_inspection_no_processing_record_no    UNIQUE (no, processing_record_no)
fk_inspection_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_inspection_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_inspection_processing_record_no    FOREIGN KEY (processing_record_no) REFERENCES processing_record(no)
fk_inspection_qc_node_code_qc_department_code_inspecti_f51d5dba    FOREIGN KEY (qc_node_code, qc_department_code, inspection_workshop_code) REFERENCES product_operation_node(code, department_code, workshop_code)
fk_inspection_qc_task_id    FOREIGN KEY (qc_task_id) REFERENCES operation_task(id)
fk_inspection_received_by    FOREIGN KEY (received_by) REFERENCES users(id)
fk_inspection_received_ledger    FOREIGN KEY (received_ledger_no, received_by, received_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_inspection_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_inspection_sent_ledger    FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_inspection_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
fk_inspection_task_id    FOREIGN KEY (task_id) REFERENCES operation_task(id)
ck_inspection_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_inspection_quantity    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))
ck_inspection_receipt    CHECK ((((received_by IS NULL) = (received_at IS NULL)) AND ((received_at IS NULL) = (received_ledger_no IS NULL)) AND (received_at >= created_at)))
ck_inspection_received_quantity    CHECK ((((received_at IS NULL) = (received_quantity IS NULL)) AND ((received_quantity >= 1) AND (received_quantity <= quantity))))
ck_inspection_send    CHECK ((((sent_by IS NULL) = (sent_at IS NULL)) AND ((sent_at IS NULL) = (sent_ledger_no IS NULL)) AND ((sent_at IS NOT NULL) OR (reversed_by IS NOT NULL)) AND (sent_at >= created_at) AND ((received_at IS NULL) OR ((sent_at IS NOT NULL) AND (received_at >= sent_at)))))
ck_inspection_type    CHECK ((((inspection_type = 'process'::text) AND (processing_record_no IS NOT NULL) AND (task_id = qc_task_id)) OR ((inspection_type = 'main'::text) AND (task_id <> qc_task_id)) OR ((inspection_type = 'freeze'::text) AND (task_id = qc_task_id))))
inspection_source_reference    TRIGGER DEFERRABLE INITIALLY DEFERRED

CREATE INDEX idx_inspection_created_by_reference ON public.inspection USING btree (created_by);
CREATE INDEX idx_inspection_created_ledger_no_reference ON public.inspection USING btree (created_ledger_no);
CREATE INDEX idx_inspection_inspection_workshop_code_created_at_no ON public.inspection USING btree (inspection_workshop_code, created_at, no);
CREATE INDEX idx_inspection_processing_record_no_history ON public.inspection USING btree (processing_record_no);
CREATE INDEX idx_inspection_qc_node_code_qc_department_code_inspect_3d2738b4 ON public.inspection USING btree (qc_node_code, qc_department_code, inspection_workshop_code);
CREATE INDEX idx_inspection_qc_task_id_created_at_no ON public.inspection USING btree (qc_task_id, created_at, no);
CREATE INDEX idx_inspection_received_by ON public.inspection USING btree (received_by) WHERE (received_by IS NOT NULL);
CREATE INDEX idx_inspection_received_ledger ON public.inspection USING btree (received_ledger_no) WHERE (received_ledger_no IS NOT NULL);
CREATE INDEX idx_inspection_reversed_by ON public.inspection USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_inspection_sent_ledger ON public.inspection USING btree (sent_ledger_no) WHERE (sent_ledger_no IS NOT NULL);
CREATE INDEX idx_inspection_stock_id ON public.inspection USING btree (stock_id);
CREATE INDEX idx_inspection_task_id ON public.inspection USING btree (task_id);
CREATE UNIQUE INDEX inspection_pkey ON public.inspection USING btree (no);
CREATE UNIQUE INDEX uq_inspection_no_processing_record_no ON public.inspection USING btree (no, processing_record_no);
CREATE UNIQUE INDEX uq_inspection_processing_record_no ON public.inspection USING btree (processing_record_no) WHERE (reversed_by IS NULL);

CREATE TRIGGER inspection_confirmation BEFORE DELETE OR UPDATE ON public.inspection FOR EACH ROW EXECUTE FUNCTION protect_document_confirmation();
CREATE TRIGGER inspection_reference BEFORE INSERT ON public.inspection FOR EACH ROW EXECUTE FUNCTION check_inspection_reference();
CREATE CONSTRAINT TRIGGER inspection_source_reference AFTER INSERT ON public.inspection DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_inspection_source_reference();
CREATE TRIGGER open_operation_inspection BEFORE INSERT ON public.inspection FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
```

</details>

<a id="db-inspection-source"></a>

### 15.8 送检来源 `inspection_source`

按来源正分录和工序余额记录送检份额。追查主流程合并来源时不能假定一张派工单。

建表见 [10_quality.sql:103](../database/schema/10_quality.sql#L103)。归属 `planning`，ORM 为 [InspectionSource](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `inspection_no` | `text` | 否 | — | 送检单号 |
| `source_ledger_line_id` | `bigint` | 否 | — | 被消耗或追踪的来源分录 |
| `stock_in_operation_id` | `bigint` | 否 | — | 工序余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（5 / 3 / 2）</summary>

```sql
inspection_source_pkey    PRIMARY KEY (inspection_no, source_ledger_line_id)
fk_inspection_source_inspection_no    FOREIGN KEY (inspection_no) REFERENCES inspection(no)
fk_inspection_source_source_ledger_line_id    FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line(id)
fk_inspection_source_stock_in_operation_id    FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation(id)
ck_inspection_source_quantity    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_inspection_source_source_ledger_line_id ON public.inspection_source USING btree (source_ledger_line_id);
CREATE INDEX idx_inspection_source_stock_in_operation_id ON public.inspection_source USING btree (stock_in_operation_id);
CREATE UNIQUE INDEX inspection_source_pkey ON public.inspection_source USING btree (inspection_no, source_ledger_line_id);

CREATE TRIGGER immutable_inspection_source BEFORE DELETE OR UPDATE ON public.inspection_source FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_inspection_source BEFORE INSERT ON public.inspection_source FOR EACH ROW EXECUTE FUNCTION require_open_operation('inspection', 'inspection_no');
```

</details>

<a id="db-quality-assignment"></a>

### 15.9 派检单 `quality_assignment`

接收后整单分给实际检验工人，派检数量从送检实收推导。工人负责计件，录入人为获授权账户。

建表见 [10_quality.sql:45](../database/schema/10_quality.sql#L45)。归属 `planning`，ORM 为 [QualityAssignment](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `inspection_no` | `text` | 否 | — | 送检单号 |
| `inspector_worker_code` | `text` | 否 | — | 实际派检工人 |

直接引用本表的表包括 `inspection_result`。

<details>
<summary>约束、索引和触发器（8 / 8 / 3）</summary>

```sql
quality_assignment_pkey    PRIMARY KEY (no)
uq_quality_assignment_no_inspection_no    UNIQUE (no, inspection_no)
fk_quality_assignment_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_quality_assignment_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_quality_assignment_inspection_no    FOREIGN KEY (inspection_no) REFERENCES inspection(no)
fk_quality_assignment_inspector_worker_code    FOREIGN KEY (inspector_worker_code) REFERENCES worker(code)
fk_quality_assignment_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
ck_quality_assignment_btrim_1    CHECK ((btrim(no) <> ''::text))

CREATE INDEX idx_quality_assignment_created_by_reference ON public.quality_assignment USING btree (created_by);
CREATE INDEX idx_quality_assignment_created_ledger_no_reference ON public.quality_assignment USING btree (created_ledger_no);
CREATE INDEX idx_quality_assignment_inspection_no_history ON public.quality_assignment USING btree (inspection_no);
CREATE INDEX idx_quality_assignment_inspector_worker_code_created_at_no ON public.quality_assignment USING btree (inspector_worker_code, created_at, no);
CREATE INDEX idx_quality_assignment_reversed_by ON public.quality_assignment USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE UNIQUE INDEX quality_assignment_pkey ON public.quality_assignment USING btree (no);
CREATE UNIQUE INDEX uq_quality_assignment_inspection_no ON public.quality_assignment USING btree (inspection_no) WHERE (reversed_by IS NULL);
CREATE UNIQUE INDEX uq_quality_assignment_no_inspection_no ON public.quality_assignment USING btree (no, inspection_no);

CREATE TRIGGER immutable_quality_assignment BEFORE DELETE OR UPDATE ON public.quality_assignment FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_quality_assignment BEFORE INSERT ON public.quality_assignment FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
CREATE TRIGGER quality_assignment_worker BEFORE INSERT ON public.quality_assignment FOR EACH ROW EXECUTE FUNCTION check_quality_assignment_worker();
```

</details>

<a id="db-inspection-result"></a>

### 15.10 检验结果 `inspection_result`

关联自检加工记录或送检派检事实，记录合格、返修、报废和遗失。复检另留事实，不覆盖前次判定。

建表见 [10_quality.sql:62](../database/schema/10_quality.sql#L62)。归属 `planning`，ORM 为 [InspectionResult](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `processing_record_no` | `text` | 是 | — | 加工记录号 |
| `quality_assignment_no` | `text` | 是 | — | 派检单号 |
| `passed_quantity` | `bigint` | 否 | `0` | 合格数 |
| `repair_quantity` | `bigint` | 否 | `0` | 返修数 |
| `scrap_quantity` | `bigint` | 否 | `0` | 报废数 |
| `lost_quantity` | `bigint` | 否 | `0` | 遗失数 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `inspection_no` | `text` | 是 | — | 送检单号 |

直接引用本表的表包括 `inspection_result_output`、`material_move_line`、`repair`。

<details>
<summary>约束、索引和触发器（16 / 12 / 3）</summary>

```sql
inspection_result_pkey    PRIMARY KEY (no)
fk_inspection_result_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_inspection_result_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_inspection_result_inspection_no    FOREIGN KEY (inspection_no) REFERENCES inspection(no)
fk_inspection_result_processing_record_no    FOREIGN KEY (processing_record_no) REFERENCES processing_record(no)
fk_inspection_result_quality_assignment_no    FOREIGN KEY (quality_assignment_no) REFERENCES quality_assignment(no)
fk_inspection_result_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_inspection_result_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
fk_inspection_result_task_id    FOREIGN KEY (task_id) REFERENCES operation_task(id)
ck_inspection_result_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_inspection_result_lost_quantity_9    CHECK (((lost_quantity >= 0) AND (lost_quantity <= '9007199254740991'::bigint)))
ck_inspection_result_passed_quantity_10    CHECK (((((((passed_quantity)::numeric + (repair_quantity)::numeric) + (scrap_quantity)::numeric) + (lost_quantity)::numeric) >= (1)::numeric) AND (((((passed_quantity)::numeric + (repair_quantity)::numeric) + (scrap_quantity)::numeric) + (lost_quantity)::numeric) <= ('9007199254740991'::bigint)::numeric)))
ck_inspection_result_passed_quantity_6    CHECK (((passed_quantity >= 0) AND (passed_quantity <= '9007199254740991'::bigint)))
ck_inspection_result_repair_quantity_7    CHECK (((repair_quantity >= 0) AND (repair_quantity <= '9007199254740991'::bigint)))
ck_inspection_result_scrap_quantity_8    CHECK (((scrap_quantity >= 0) AND (scrap_quantity <= '9007199254740991'::bigint)))
ck_inspection_result_source    CHECK ((((inspection_no IS NULL) AND (quality_assignment_no IS NULL) AND (processing_record_no IS NOT NULL)) OR ((inspection_no IS NOT NULL) AND (quality_assignment_no IS NOT NULL))))

CREATE INDEX idx_inspection_result_created_by_reference ON public.inspection_result USING btree (created_by);
CREATE INDEX idx_inspection_result_created_ledger_no_reference ON public.inspection_result USING btree (created_ledger_no);
CREATE INDEX idx_inspection_result_inspection_no_history ON public.inspection_result USING btree (inspection_no);
CREATE INDEX idx_inspection_result_processing_record_no_history ON public.inspection_result USING btree (processing_record_no);
CREATE INDEX idx_inspection_result_quality_assignment_no_history ON public.inspection_result USING btree (quality_assignment_no);
CREATE INDEX idx_inspection_result_reversed_by ON public.inspection_result USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_inspection_result_stock_id ON public.inspection_result USING btree (stock_id);
CREATE INDEX idx_inspection_result_task_id ON public.inspection_result USING btree (task_id);
CREATE UNIQUE INDEX inspection_result_pkey ON public.inspection_result USING btree (no);
CREATE UNIQUE INDEX uq_inspection_result_inspection_no ON public.inspection_result USING btree (inspection_no) WHERE (reversed_by IS NULL);
CREATE UNIQUE INDEX uq_inspection_result_processing_record_no ON public.inspection_result USING btree (processing_record_no) WHERE (reversed_by IS NULL);
CREATE UNIQUE INDEX uq_inspection_result_quality_assignment_no ON public.inspection_result USING btree (quality_assignment_no) WHERE (reversed_by IS NULL);

CREATE TRIGGER immutable_inspection_result BEFORE DELETE OR UPDATE ON public.inspection_result FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER inspection_result_reference BEFORE INSERT ON public.inspection_result FOR EACH ROW EXECUTE FUNCTION check_inspection_result_reference();
CREATE TRIGGER open_operation_inspection_result BEFORE INSERT ON public.inspection_result FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
```

</details>

<a id="db-inspection-result-output"></a>

### 15.11 判定产出 `inspection_result_output`

关联结果类别与实际产出分录。遗失无库存产出，后续回料与入库需按有效来源扣减。

建表见 [10_quality.sql:91](../database/schema/10_quality.sql#L91)。归属 `planning`，ORM 为 [InspectionResultOutput](../backend/src/modules/planning/execution/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `inspection_result_no` | `text` | 否 | — | 质检或自检结果号 |
| `result_type` | `text` | 否 | — | 实物判定类别 |
| `ledger_line_id` | `bigint` | 否 | — | 对应流水分录 |

<details>
<summary>约束、索引和触发器（6 / 3 / 3）</summary>

```sql
inspection_result_output_pkey    PRIMARY KEY (id)
uq_inspection_result_output_ledger_line_id    UNIQUE (ledger_line_id)
fk_inspection_result_output_inspection_result_no    FOREIGN KEY (inspection_result_no) REFERENCES inspection_result(no)
fk_inspection_result_output_ledger_line_id    FOREIGN KEY (ledger_line_id) REFERENCES operation_ledger_line(id)
ck_inspection_result_output_result_type_4    CHECK ((result_type = ANY (ARRAY['passed'::text, 'repair'::text, 'scrap'::text])))
result_output_reference    TRIGGER DEFERRABLE INITIALLY DEFERRED

CREATE INDEX idx_inspection_result_output_inspection_result_no_resu_e0b45e2f ON public.inspection_result_output USING btree (inspection_result_no, result_type, id);
CREATE UNIQUE INDEX inspection_result_output_pkey ON public.inspection_result_output USING btree (id);
CREATE UNIQUE INDEX uq_inspection_result_output_ledger_line_id ON public.inspection_result_output USING btree (ledger_line_id);

CREATE TRIGGER immutable_inspection_result_output BEFORE DELETE OR UPDATE ON public.inspection_result_output FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_inspection_result_output BEFORE INSERT ON public.inspection_result_output FOR EACH ROW EXECUTE FUNCTION require_open_operation('inspection_result', 'inspection_result_no');
CREATE CONSTRAINT TRIGGER result_output_reference AFTER INSERT ON public.inspection_result_output DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_result_output_reference();
```

</details>


## 16 申请、移动、外购和销售

```mermaid
erDiagram
    material_request ||--o{ material_request_item : "request_no"
    material_request |o--o{ material_move : "request_no"
    material_move ||--o{ material_move_line : "move_no"
    material_request_item |o--o{ material_move_line : "request_item_id"
    purchase_order ||--o{ purchase_receipt : "purchase_no"
    sales_shipment ||--o{ sales_shipment_item : "shipment_no"
    sales_shipment_item ||--o{ sales_shipment_line : "shipment_no"
```

<a id="db-material-request"></a>

### 16.1 领料申请 `material_request`

按仓位和目标任务创建，不扣仓料。申请取消与发料单取消是不同业务动作。

建表见 [12_handoffs.sql:3](../database/schema/12_handoffs.sql#L3)。归属 `planning`，ORM 为 [MaterialRequest](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `warehouse_code` | `text` | 否 | — | 仓位编码 |
| `target_task_id` | `bigint` | 否 | — | 目标任务 |

直接引用本表的表包括 `material_move`、`material_request_item`。

<details>
<summary>约束、索引和触发器（7 / 6 / 2）</summary>

```sql
material_request_pkey    PRIMARY KEY (no)
fk_material_request_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_material_request_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_material_request_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_material_request_target_task_id    FOREIGN KEY (target_task_id) REFERENCES operation_task(id)
fk_material_request_warehouse_code    FOREIGN KEY (warehouse_code) REFERENCES warehouse_bin(code)
ck_material_request_btrim_1    CHECK ((btrim(no) <> ''::text))

CREATE INDEX idx_material_request_created_by_reference ON public.material_request USING btree (created_by);
CREATE INDEX idx_material_request_created_ledger_no_reference ON public.material_request USING btree (created_ledger_no);
CREATE INDEX idx_material_request_reversed_by ON public.material_request USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_material_request_target_task_id_created_at_no ON public.material_request USING btree (target_task_id, created_at, no);
CREATE INDEX idx_material_request_warehouse_code_created_at_no ON public.material_request USING btree (warehouse_code, created_at, no);
CREATE UNIQUE INDEX material_request_pkey ON public.material_request USING btree (no);

CREATE TRIGGER immutable_material_request BEFORE DELETE OR UPDATE ON public.material_request FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_material_request BEFORE INSERT ON public.material_request FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
```

</details>

<a id="db-material-request-item"></a>

### 16.2 领料申请明细 `material_request_item`

逐库存记录申请数量。允许实际发少，差额恢复申请额度；禁止按申请数反推实发。

建表见 [12_handoffs.sql:20](../database/schema/12_handoffs.sql#L20)。归属 `planning`，ORM 为 [MaterialRequestItem](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `request_no` | `text` | 否 | — | 领料申请号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `stock_in_warehouse_id` | `bigint` | 否 | — | 仓位余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `material_move_line`。

<details>
<summary>约束、索引和触发器（7 / 4 / 3）</summary>

```sql
material_request_item_pkey    PRIMARY KEY (id)
uq_material_request_item_id_request_no    UNIQUE (id, request_no)
uq_material_request_item_request_no_line_no    UNIQUE (request_no, line_no)
fk_material_request_item_request_no    FOREIGN KEY (request_no) REFERENCES material_request(no)
fk_material_request_item_stock_in_warehouse_id    FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse(id)
ck_material_request_item_line_no_6    CHECK ((line_no > 0))
ck_material_request_item_quantity_5    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_material_request_item_stock_in_warehouse_id ON public.material_request_item USING btree (stock_in_warehouse_id);
CREATE UNIQUE INDEX material_request_item_pkey ON public.material_request_item USING btree (id);
CREATE UNIQUE INDEX uq_material_request_item_id_request_no ON public.material_request_item USING btree (id, request_no);
CREATE UNIQUE INDEX uq_material_request_item_request_no_line_no ON public.material_request_item USING btree (request_no, line_no);

CREATE TRIGGER immutable_material_request_item BEFORE DELETE OR UPDATE ON public.material_request_item FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_material_request_item BEFORE INSERT ON public.material_request_item FOR EACH ROW EXECUTE FUNCTION require_open_operation('material_request', 'request_no');
CREATE TRIGGER request_item_warehouse BEFORE INSERT ON public.material_request_item FOR EACH ROW EXECUTE FUNCTION check_request_item_warehouse();
```

</details>

<a id="db-material-move"></a>

### 16.3 物料移动单 `material_move`

发料、回料、工序移料、合格入库、报废入库共用此头。发出和接收成对记录人、时、流水。送检另表。

建表见 [12_handoffs.sql:35](../database/schema/12_handoffs.sql#L35)。归属 `planning`，ORM 为 [MaterialMove](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `sent_by` | `bigint` | 是 | — | 发出账户 |
| `sent_at` | `timestamp with time zone` | 是 | — | 发出时间 |
| `sent_ledger_no` | `text` | 是 | — | 发出流水 |
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `move_type` | `text` | 否 | — | 移动单业务类型 |
| `request_no` | `text` | 是 | — | 领料申请号 |
| `from_department_code` | `text` | 否 | — | 发方部门 |
| `to_department_code` | `text` | 否 | — | 收方部门 |
| `received_by` | `bigint` | 是 | — | 接收账户 |
| `received_at` | `timestamp with time zone` | 是 | — | 接收时间 |
| `received_ledger_no` | `text` | 是 | — | 接收流水 |

直接引用本表的表包括 `material_move_line`。

<details>
<summary>约束、索引和触发器（16 / 13 / 2）</summary>

```sql
material_move_pkey    PRIMARY KEY (no)
fk_material_move_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_material_move_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_material_move_from_department_code    FOREIGN KEY (from_department_code) REFERENCES department(code)
fk_material_move_received_by    FOREIGN KEY (received_by) REFERENCES users(id)
fk_material_move_received_ledger_no_received_by_received_at    FOREIGN KEY (received_ledger_no, received_by, received_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_material_move_request_no    FOREIGN KEY (request_no) REFERENCES material_request(no)
fk_material_move_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_material_move_sent_ledger    FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_material_move_to_department_code    FOREIGN KEY (to_department_code) REFERENCES department(code)
ck_material_move_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_material_move_move_type_14    CHECK (((move_type = 'requisition'::text) = (request_no IS NOT NULL)))
ck_material_move_move_type_8    CHECK ((move_type = ANY (ARRAY['requisition'::text, 'return_transfer'::text, 'operation_transfer'::text, 'warehouse_in'::text, 'scrap_in'::text])))
ck_material_move_received_at_15    CHECK ((received_at >= created_at))
ck_material_move_received_by_11    CHECK ((((received_by IS NULL) = (received_at IS NULL)) AND ((received_at IS NULL) = (received_ledger_no IS NULL))))
ck_material_move_send    CHECK ((((sent_by IS NULL) = (sent_at IS NULL)) AND ((sent_at IS NULL) = (sent_ledger_no IS NULL)) AND ((sent_at IS NOT NULL) OR (reversed_by IS NOT NULL)) AND (sent_at >= created_at) AND ((received_at IS NULL) OR ((sent_at IS NOT NULL) AND (received_at >= sent_at)))))

CREATE INDEX idx_material_move_created_by_reference ON public.material_move USING btree (created_by);
CREATE INDEX idx_material_move_created_ledger_no_reference ON public.material_move USING btree (created_ledger_no);
CREATE INDEX idx_material_move_from_department_code_created_at_no_active ON public.material_move USING btree (from_department_code, created_at, no) WHERE (received_at IS NULL);
CREATE INDEX idx_material_move_from_department_code_reference ON public.material_move USING btree (from_department_code);
CREATE INDEX idx_material_move_received_by_reference ON public.material_move USING btree (received_by) WHERE (received_by IS NOT NULL);
CREATE INDEX idx_material_move_received_ledger_no_reference ON public.material_move USING btree (received_ledger_no) WHERE (received_ledger_no IS NOT NULL);
CREATE INDEX idx_material_move_request_no_history ON public.material_move USING btree (request_no);
CREATE INDEX idx_material_move_reversed_by ON public.material_move USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_material_move_sent_ledger ON public.material_move USING btree (sent_ledger_no) WHERE (sent_ledger_no IS NOT NULL);
CREATE INDEX idx_material_move_to_department_code_created_at_no_active ON public.material_move USING btree (to_department_code, created_at, no) WHERE (received_at IS NULL);
CREATE INDEX idx_material_move_to_department_code_reference ON public.material_move USING btree (to_department_code);
CREATE UNIQUE INDEX material_move_pkey ON public.material_move USING btree (no);
CREATE UNIQUE INDEX uq_material_move_request_no ON public.material_move USING btree (request_no) WHERE (reversed_by IS NULL);

CREATE TRIGGER document_confirmation BEFORE DELETE OR UPDATE ON public.material_move FOR EACH ROW EXECUTE FUNCTION protect_document_confirmation();
CREATE TRIGGER open_operation_material_move BEFORE INSERT ON public.material_move FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
```

</details>

<a id="db-material-move-line"></a>

### 16.4 物料移动明细 `material_move_line`

按来源、目标、结果和实物身份写入发出数。合格和返修可在一张回料单分行；短少按收料分录还原。

建表见 [12_handoffs.sql:70](../database/schema/12_handoffs.sql#L70)。归属 `planning`，ORM 为 [MaterialMoveLine](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `move_no` | `text` | 否 | — | 移动单号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `stock_id` | `bigint` | 否 | — | 物料身份 |
| `target_stock_id` | `bigint` | 否 | — | 到达后的物料身份 |
| `source_stock_in_operation_id` | `bigint` | 是 | — | 来源工序余额 |
| `source_stock_in_warehouse_id` | `bigint` | 是 | — | 来源仓位余额 |
| `target_task_id` | `bigint` | 是 | — | 目标任务 |
| `target_warehouse_code` | `text` | 是 | — | 目标仓位 |
| `target_progress_id` | `bigint` | 否 | — | 目标加工进度 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |
| `request_item_id` | `bigint` | 是 | — | 对应领料申请行 |
| `inspection_result_no` | `text` | 是 | — | 质检或自检结果号 |
| `result_type` | `text` | 是 | — | 实物判定类别 |

直接引用本表的表包括 `stock_in_document_item`。

<details>
<summary>约束、索引和触发器（20 / 13 / 5）</summary>

```sql
material_move_line_pkey    PRIMARY KEY (id)
uq_material_move_line_move_no_line_no    UNIQUE (move_no, line_no)
fk_material_move_line_inspection_result_no    FOREIGN KEY (inspection_result_no) REFERENCES inspection_result(no)
fk_material_move_line_move_no    FOREIGN KEY (move_no) REFERENCES material_move(no)
fk_material_move_line_request_item_id    FOREIGN KEY (request_item_id) REFERENCES material_request_item(id)
fk_material_move_line_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
fk_material_move_line_source_stock_in_operation_id_stock_id    FOREIGN KEY (source_stock_in_operation_id, stock_id) REFERENCES stock_in_operation(id, stock_id)
fk_material_move_line_source_stock_in_warehouse_id_stock_id    FOREIGN KEY (source_stock_in_warehouse_id, stock_id) REFERENCES stock_in_warehouse(id, stock_id)
fk_material_move_line_stock_id    FOREIGN KEY (stock_id) REFERENCES stock(id)
fk_material_move_line_target_task_id    FOREIGN KEY (target_task_id) REFERENCES operation_task(id)
fk_material_move_line_target_warehouse_code    FOREIGN KEY (target_warehouse_code) REFERENCES warehouse_bin(code)
fk_move_line_target_progress_stock    FOREIGN KEY (target_progress_id, target_stock_id) REFERENCES stock_progress(id, stock_id)
fk_move_line_target_stock    FOREIGN KEY (target_stock_id) REFERENCES stock(id)
ck_material_move_line_inspection_result_no_17    CHECK (((inspection_result_no IS NULL) = (result_type IS NULL)))
ck_material_move_line_line_no_13    CHECK ((line_no > 0))
ck_material_move_line_num_nonnulls_14    CHECK ((num_nonnulls(source_stock_in_operation_id, source_stock_in_warehouse_id) = 1))
ck_material_move_line_num_nonnulls_15    CHECK ((num_nonnulls(target_task_id, target_warehouse_code) = 1))
ck_material_move_line_quantity_12    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))
ck_material_move_line_result_type_18    CHECK ((result_type = ANY (ARRAY['passed'::text, 'repair'::text, 'scrap'::text])))
document_line_quantity    TRIGGER DEFERRABLE INITIALLY DEFERRED

CREATE INDEX idx_material_move_line_inspection_result_no_result__90579c8b ON public.material_move_line USING btree (inspection_result_no, result_type) WHERE (inspection_result_no IS NOT NULL);
CREATE INDEX idx_material_move_line_request_item_id_history ON public.material_move_line USING btree (request_item_id);
CREATE INDEX idx_material_move_line_reversed_by ON public.material_move_line USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE INDEX idx_material_move_line_source_stock_in_operation_id_active ON public.material_move_line USING btree (source_stock_in_operation_id) WHERE (source_stock_in_operation_id IS NOT NULL);
CREATE INDEX idx_material_move_line_source_stock_in_warehouse_id_active ON public.material_move_line USING btree (source_stock_in_warehouse_id) WHERE (source_stock_in_warehouse_id IS NOT NULL);
CREATE INDEX idx_material_move_line_stock_id ON public.material_move_line USING btree (stock_id);
CREATE INDEX idx_material_move_line_target_task_id_active ON public.material_move_line USING btree (target_task_id) WHERE (target_task_id IS NOT NULL);
CREATE INDEX idx_material_move_line_target_warehouse_code_active ON public.material_move_line USING btree (target_warehouse_code) WHERE (target_warehouse_code IS NOT NULL);
CREATE INDEX idx_move_line_target_progress_stock ON public.material_move_line USING btree (target_progress_id, target_stock_id);
CREATE INDEX idx_move_line_target_stock ON public.material_move_line USING btree (target_stock_id);
CREATE UNIQUE INDEX material_move_line_pkey ON public.material_move_line USING btree (id);
CREATE UNIQUE INDEX uq_material_move_line_move_no_line_no ON public.material_move_line USING btree (move_no, line_no);
CREATE UNIQUE INDEX uq_material_move_line_request_item_id ON public.material_move_line USING btree (request_item_id) WHERE (reversed_by IS NULL);

CREATE CONSTRAINT TRIGGER document_line_quantity AFTER INSERT ON public.material_move_line DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_document_line_quantity();
CREATE TRIGGER immutable_material_move_line BEFORE DELETE OR UPDATE ON public.material_move_line FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER move_line_reference BEFORE INSERT ON public.material_move_line FOR EACH ROW EXECUTE FUNCTION check_move_line_reference();
CREATE TRIGGER open_operation_material_move_line BEFORE INSERT ON public.material_move_line FOR EACH ROW EXECUTE FUNCTION require_open_operation('material_move', 'move_no');
CREATE TRIGGER result_transfer_reference BEFORE INSERT ON public.material_move_line FOR EACH ROW EXECUTE FUNCTION protect_result_transfer_reference();
```

</details>

<a id="db-purchase-order"></a>

### 16.5 外购采购记录 `purchase_order`

按外购入库任务创建一笔采购数量，多次收货沿用采购号。不是单独打印的移动单。

建表见 [18_purchasing.sql:1](../database/schema/18_purchasing.sql#L1)。归属 `planning`，ORM 为 [PurchaseOrder](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `task_id` | `bigint` | 否 | — | 所属工序任务 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

直接引用本表的表包括 `purchase_receipt`。

<details>
<summary>约束、索引和触发器（3 / 2 / 1）</summary>

```sql
purchase_order_pkey    PRIMARY KEY (no)
purchase_order_task_id_fkey    FOREIGN KEY (task_id) REFERENCES operation_task(id)
ck_purchase_order_quantity    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_purchase_order_task ON public.purchase_order USING btree (task_id);
CREATE UNIQUE INDEX purchase_order_pkey ON public.purchase_order USING btree (no);

CREATE TRIGGER immutable_purchase_order BEFORE DELETE OR UPDATE ON public.purchase_order FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
```

</details>

<a id="db-purchase-receipt"></a>

### 16.6 外购分次收货 `purchase_receipt`

每次收货以流水号标识，实收才增加仓料，退货必须写原因。汇总剔除撤回流水。

建表见 [18_purchasing.sql:8](../database/schema/18_purchasing.sql#L8)。归属 `planning`，ORM 为 [PurchaseReceipt](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `ledger_no` | `text` | 否 | — | 所属操作流水 |
| `purchase_no` | `text` | 否 | — | 采购记录号 |
| `warehouse_code` | `text` | 否 | — | 仓位编码 |
| `received` | `bigint` | 否 | — | 本批接收数 |
| `accepted` | `bigint` | 否 | — | 质检后实收入库数 |
| `returned` | `bigint` | 否 | — | 本批退货数 |
| `note` | `text` | 是 | — | 业务备注 |

<details>
<summary>约束、索引和触发器（6 / 3 / 1）</summary>

```sql
purchase_receipt_pkey    PRIMARY KEY (ledger_no)
purchase_receipt_ledger_no_fkey    FOREIGN KEY (ledger_no) REFERENCES operation_ledger(no) DEFERRABLE INITIALLY DEFERRED
purchase_receipt_purchase_no_fkey    FOREIGN KEY (purchase_no) REFERENCES purchase_order(no)
purchase_receipt_warehouse_code_fkey    FOREIGN KEY (warehouse_code) REFERENCES warehouse_bin(code)
ck_purchase_receipt_note    CHECK (((length(note) <= 1000) AND ((returned = 0) OR (COALESCE(btrim(note), ''::text) <> ''::text))))
ck_purchase_receipt_quantities    CHECK ((((received >= 1) AND (received <= '9007199254740991'::bigint)) AND (accepted >= 0) AND (returned >= 0) AND (received = (accepted + returned))))

CREATE INDEX idx_purchase_receipt_bin ON public.purchase_receipt USING btree (warehouse_code);
CREATE INDEX idx_purchase_receipt_order ON public.purchase_receipt USING btree (purchase_no);
CREATE UNIQUE INDEX purchase_receipt_pkey ON public.purchase_receipt USING btree (ledger_no);

CREATE TRIGGER immutable_purchase_receipt BEFORE DELETE OR UPDATE ON public.purchase_receipt FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
```

</details>

<a id="db-sales-shipment"></a>

### 16.7 销售出库单 `sales_shipment`

业务部确认开单，仓库确认时完成出库和发货，保留两组事实字段。开单不扣库存，整笔撤回回补库存和交货数。

建表见 [13_sales.sql:1](../database/schema/13_sales.sql#L1)。归属 `planning`，ORM 为 [SalesShipment](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `reversed_by` | `text` | 是 | — | 撤销该事实的流水号，非人员编号 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `created_by` | `bigint` | 否 | — | 创建账户 |
| `created_at` | `timestamp with time zone` | 否 | — | 创建时间 |
| `created_ledger_no` | `text` | 否 | — | 创建时的操作流水 |
| `order_no` | `text` | 否 | — | 客户单号 |
| `customer_code` | `text` | 否 | — | 客户档案编码 |
| `sender_name` | `text` | 是 | — | 发货方留存字段 |
| `confirmed_by` | `bigint` | 是 | — | 确认出库账户 |
| `confirmed_at` | `timestamp with time zone` | 是 | — | 出库时间 |
| `confirmed_ledger_no` | `text` | 是 | — | 出库流水 |
| `dispatched_by` | `bigint` | 是 | — | 发货登记账户 |
| `dispatched_at` | `timestamp with time zone` | 是 | — | 发货时间 |
| `dispatched_ledger_no` | `text` | 是 | — | 发货流水 |

直接引用本表的表包括 `sales_shipment_item`。

<details>
<summary>约束、索引和触发器（16 / 10 / 2）</summary>

```sql
sales_shipment_pkey    PRIMARY KEY (no)
uq_sales_shipment_no_order_no    UNIQUE (no, order_no)
fk_sales_shipment_confirmed_by    FOREIGN KEY (confirmed_by) REFERENCES users(id)
fk_sales_shipment_confirmed_ledger_no_confirmed_by_confirmed_at    FOREIGN KEY (confirmed_ledger_no, confirmed_by, confirmed_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_sales_shipment_created_by    FOREIGN KEY (created_by) REFERENCES users(id)
fk_sales_shipment_created_ledger_no_created_by_created_at    FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_sales_shipment_dispatched_by    FOREIGN KEY (dispatched_by) REFERENCES users(id)
fk_sales_shipment_dispatched_ledger_no_dispatched_by_d_1c1f8a10    FOREIGN KEY (dispatched_ledger_no, dispatched_by, dispatched_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_sales_shipment_order_no_customer_code    FOREIGN KEY (order_no, customer_code) REFERENCES customer_order(no, customer_code)
fk_sales_shipment_reversed_by    FOREIGN KEY (reversed_by) REFERENCES operation_reversal(reversal_ledger_no)
ck_sales_shipment_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_sales_shipment_btrim_6    CHECK ((btrim(sender_name) <> ''::text))
ck_sales_shipment_confirmed_at_10    CHECK (((confirmed_at >= created_at) AND (dispatched_at >= confirmed_at)))
ck_sales_shipment_confirmed_by_7    CHECK ((((confirmed_by IS NULL) = (confirmed_at IS NULL)) AND ((confirmed_at IS NULL) = (confirmed_ledger_no IS NULL))))
ck_sales_shipment_dispatched_at_9    CHECK (((dispatched_at IS NULL) OR (confirmed_at IS NOT NULL)))
ck_sales_shipment_dispatched_by_8    CHECK ((((dispatched_by IS NULL) = (dispatched_at IS NULL)) AND ((dispatched_at IS NULL) = (dispatched_ledger_no IS NULL))))

CREATE INDEX idx_sales_shipment_confirmed_by_reference ON public.sales_shipment USING btree (confirmed_by) WHERE (confirmed_by IS NOT NULL);
CREATE INDEX idx_sales_shipment_confirmed_ledger_no_reference ON public.sales_shipment USING btree (confirmed_ledger_no) WHERE (confirmed_ledger_no IS NOT NULL);
CREATE INDEX idx_sales_shipment_created_by_reference ON public.sales_shipment USING btree (created_by);
CREATE INDEX idx_sales_shipment_created_ledger_no_reference ON public.sales_shipment USING btree (created_ledger_no);
CREATE INDEX idx_sales_shipment_dispatched_by_reference ON public.sales_shipment USING btree (dispatched_by) WHERE (dispatched_by IS NOT NULL);
CREATE INDEX idx_sales_shipment_dispatched_ledger_no_reference ON public.sales_shipment USING btree (dispatched_ledger_no) WHERE (dispatched_ledger_no IS NOT NULL);
CREATE INDEX idx_sales_shipment_order_no_created_at_no ON public.sales_shipment USING btree (order_no, created_at, no);
CREATE INDEX idx_sales_shipment_reversed_by ON public.sales_shipment USING btree (reversed_by) WHERE (reversed_by IS NOT NULL);
CREATE UNIQUE INDEX sales_shipment_pkey ON public.sales_shipment USING btree (no);
CREATE UNIQUE INDEX uq_sales_shipment_no_order_no ON public.sales_shipment USING btree (no, order_no);

CREATE TRIGGER open_operation_sales_shipment BEFORE INSERT ON public.sales_shipment FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');
CREATE TRIGGER shipment_milestones BEFORE DELETE OR UPDATE ON public.sales_shipment FOR EACH ROW EXECUTE FUNCTION protect_shipment_milestones();
```

</details>

<a id="db-sales-shipment-item"></a>

### 16.8 出库订单行分配 `sales_shipment_item`

按出库单与订单行限定一个厂编。一单可覆盖多条订单行；同一订单行的具体版本分拆到下级行。

建表见 [13_sales.sql:34](../database/schema/13_sales.sql#L34)。归属 `planning`，ORM 为 [SalesShipmentItem](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `shipment_no` | `text` | 否 | — | 销售出库单号 |
| `order_item_id` | `bigint` | 否 | — | 客户订单明细 |
| `order_no` | `text` | 否 | — | 客户单号 |
| `product_code` | `text` | 否 | — | 工程厂编 |

直接引用本表的表包括 `sales_shipment_line`。

<details>
<summary>约束、索引和触发器（5 / 4 / 2）</summary>

```sql
sales_shipment_item_pkey    PRIMARY KEY (shipment_no, order_item_id)
uq_sales_shipment_item_product    UNIQUE (shipment_no, order_item_id, product_code)
fk_sales_shipment_item_order_item_id_order_no    FOREIGN KEY (order_item_id, order_no) REFERENCES customer_order_item(id, order_no)
fk_sales_shipment_item_product    FOREIGN KEY (product_code) REFERENCES product(code)
fk_sales_shipment_item_shipment_no_order_no    FOREIGN KEY (shipment_no, order_no) REFERENCES sales_shipment(no, order_no)

CREATE INDEX idx_sales_shipment_item_order_item_id_shipment_no ON public.sales_shipment_item USING btree (order_item_id, shipment_no);
CREATE INDEX idx_sales_shipment_item_product_code_reference ON public.sales_shipment_item USING btree (product_code);
CREATE UNIQUE INDEX sales_shipment_item_pkey ON public.sales_shipment_item USING btree (shipment_no, order_item_id);
CREATE UNIQUE INDEX uq_sales_shipment_item_product ON public.sales_shipment_item USING btree (shipment_no, order_item_id, product_code);

CREATE TRIGGER immutable_sales_shipment_item BEFORE DELETE OR UPDATE ON public.sales_shipment_item FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_sales_shipment_item BEFORE INSERT ON public.sales_shipment_item FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');
```

</details>

<a id="db-sales-shipment-line"></a>

### 16.9 出库库存明细 `sales_shipment_line`

按订单行、厂编、表面效果编号、版本和仓库余额记录数量。允许同厂编混版，提交按真实库存和未交额度复核。

建表见 [13_sales.sql:46](../database/schema/13_sales.sql#L46)。归属 `planning`，ORM 为 [SalesShipmentLine](../backend/src/modules/planning/materials/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `shipment_no` | `text` | 否 | — | 销售出库单号 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `order_item_id` | `bigint` | 否 | — | 客户订单明细 |
| `product_code` | `text` | 否 | — | 工程厂编 |
| `finishing_code` | `text` | 否 | — | 表面效果编号 |
| `version` | `text` | 否 | — | 版本 |
| `stock_in_warehouse_id` | `bigint` | 否 | — | 仓位余额 |
| `quantity` | `bigint` | 否 | — | 本行件数，具体口径见表说明 |

<details>
<summary>约束、索引和触发器（8 / 5 / 3）</summary>

```sql
sales_shipment_line_pkey    PRIMARY KEY (id)
uq_sales_shipment_line_shipment_no_line_no    UNIQUE (shipment_no, line_no)
uq_sales_shipment_line_shipment_no_order_item_id_stock_ab8ca7fb    UNIQUE (shipment_no, order_item_id, stock_in_warehouse_id)
fk_sales_shipment_line_version    FOREIGN KEY (product_code, finishing_code, version) REFERENCES product_version(product_code, finishing_code, version)
fk_sales_shipment_line_product    FOREIGN KEY (shipment_no, order_item_id, product_code) REFERENCES sales_shipment_item(shipment_no, order_item_id, product_code)
fk_sales_shipment_line_stock_in_warehouse_id    FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse(id)
ck_sales_shipment_line_line_no_6    CHECK ((line_no > 0))
ck_sales_shipment_line_quantity_5    CHECK (((quantity >= 1) AND (quantity <= '9007199254740991'::bigint)))

CREATE INDEX idx_sales_shipment_line_order_item_id ON public.sales_shipment_line USING btree (order_item_id);
CREATE INDEX idx_sales_shipment_line_stock_in_warehouse_id ON public.sales_shipment_line USING btree (stock_in_warehouse_id);
CREATE UNIQUE INDEX sales_shipment_line_pkey ON public.sales_shipment_line USING btree (id);
CREATE UNIQUE INDEX uq_sales_shipment_line_shipment_no_line_no ON public.sales_shipment_line USING btree (shipment_no, line_no);
CREATE UNIQUE INDEX uq_sales_shipment_line_shipment_no_order_item_id_stock_ab8ca7fb ON public.sales_shipment_line USING btree (shipment_no, order_item_id, stock_in_warehouse_id);

CREATE TRIGGER immutable_sales_shipment_line BEFORE DELETE OR UPDATE ON public.sales_shipment_line FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_sales_shipment_line BEFORE INSERT ON public.sales_shipment_line FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');
CREATE TRIGGER sales_stock_reference BEFORE INSERT ON public.sales_shipment_line FOR EACH ROW EXECUTE FUNCTION check_sales_stock_reference();
```

</details>


## 17 记账与冲销

```mermaid
erDiagram
    users ||--o{ operation_ledger : "actor_id"
    operation_ledger ||--o{ operation_ledger_line : "ledger_no"
    operation_ledger ||--o| operation_reversal : "original_ledger_no"
    operation_ledger ||--o| operation_reversal : "reversal_ledger_no"
    operation_ledger_line ||--o| stock_source_balance : "source_ledger_line_id"
    operation_ledger_line ||--o{ material_stock_consumption : "source_ledger_line_id"
    operation_ledger_line ||--o{ material_stock_consumption : "consumer_ledger_line_id"
    operation_ledger_line |o--o{ material_stock_consumption : "output_ledger_line_id"
    customer_order_item |o--o{ operation_ledger_line : "order_item_id"
```

<a id="db-operation-ledger"></a>

### 17.1 操作流水头 `operation_ledger`

成功操作保存动作、对象、账户、请求摘要及结果。作为封账点，列表无需读取结果载荷；并非每个业务动作都有实物变化。

建表见 [14_ledger.sql:3](../database/schema/14_ledger.sql#L3)。归属 `planning`，ORM 为 [OperationLedger](../backend/src/modules/planning/ledger/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `receipt_note` | `text` | 是 | — | 接收说明或登记入库备注 |
| `no` | `text` | 否 | — | 本表业务单号或流水号 |
| `action_kind` | `text` | 否 | — | 操作类型 |
| `record_kind` | `text` | 否 | — | 业务对象类型 |
| `record_no` | `text` | 否 | — | 业务对象编号 |
| `actor_id` | `bigint` | 否 | — | 办理账户 |
| `department_code` | `text` | 是 | — | 归属或办理部门 |
| `operated_at` | `timestamp with time zone` | 否 | `clock_timestamp()` | 记账时间 |
| `request_id` | `uuid` | 否 | — | 幂等请求标识 |
| `request_digest` | `text` | 否 | — | 请求内容摘要 |
| `result_payload` | `jsonb` | 否 | — | 幂等重放的结果载荷 |

直接引用本表的表包括 `assignment`、`inspection`、`inspection_result`、`material_move`、`material_request`、`operation_ledger_line`、`operation_reversal`、`processing_record`、`purchase_receipt`、`quality_assignment`、`repair`、`sales_shipment`、`stock_in_document`。

<details>
<summary>约束、索引和触发器（9 / 6 / 2）</summary>

```sql
operation_ledger_pkey    PRIMARY KEY (no)
uq_operation_ledger_actor_id_request_id    UNIQUE (actor_id, request_id)
uq_operation_ledger_no_actor_id_operated_at    UNIQUE (no, actor_id, operated_at)
fk_operation_ledger_actor_id    FOREIGN KEY (actor_id) REFERENCES users(id)
fk_operation_ledger_department_code    FOREIGN KEY (department_code) REFERENCES department(code)
ck_operation_ledger_btrim_1    CHECK ((btrim(no) <> ''::text))
ck_operation_ledger_jsonb_typeof_6    CHECK ((jsonb_typeof(result_payload) = 'object'::text))
ck_operation_ledger_receipt_note    CHECK (((receipt_note IS NULL) OR ((action_kind = ANY (ARRAY['inspection_receive'::text, 'qc_direct_transfer_receive'::text, 'material_move_receive'::text, 'manual_stock'::text])) AND ((length(btrim(receipt_note)) >= 1) AND (length(btrim(receipt_note)) <= 1000)))))
ck_operation_ledger_request_digest_5    CHECK ((request_digest ~ '^[0-9a-f]{64}$'::text))

CREATE INDEX idx_operation_ledger_department_code_operated_at_desc_no_desc ON public.operation_ledger USING btree (department_code, operated_at DESC, no DESC);
CREATE INDEX idx_operation_ledger_operated_at_desc_no_desc ON public.operation_ledger USING btree (operated_at DESC, no DESC);
CREATE INDEX idx_operation_ledger_record_kind_record_no_operated_at_no ON public.operation_ledger USING btree (record_kind, record_no, operated_at, no);
CREATE UNIQUE INDEX operation_ledger_pkey ON public.operation_ledger USING btree (no);
CREATE UNIQUE INDEX uq_operation_ledger_actor_id_request_id ON public.operation_ledger USING btree (actor_id, request_id);
CREATE UNIQUE INDEX uq_operation_ledger_no_actor_id_operated_at ON public.operation_ledger USING btree (no, actor_id, operated_at);

CREATE TRIGGER immutable_operation_ledger BEFORE DELETE OR UPDATE ON public.operation_ledger FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_header BEFORE INSERT ON public.operation_ledger FOR EACH ROW EXECUTE FUNCTION require_open_operation('no');
```

</details>

<a id="db-operation-ledger-line"></a>

### 17.2 操作分录 `operation_ledger_line`

一行只记一个位置的实物变化或一个订单行的交货变化。短收时另标在单明细及遗失，不能按绝对值合计当产量。

建表见 [14_ledger.sql:60](../database/schema/14_ledger.sql#L60)。归属 `planning`，ORM 为 [OperationLedgerLine](../backend/src/modules/planning/ledger/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `receipt_item_id` | `bigint` | 是 | — | 接收对应的在单明细 |
| `receipt_lost_quantity` | `bigint` | 否 | `0` | 本次接收短少数 |
| `id` | `bigint` | 否 | IDENTITY BY DEFAULT | 表内技术主键 |
| `ledger_no` | `text` | 否 | — | 所属操作流水 |
| `line_no` | `integer` | 否 | — | 单内行号 |
| `stock_in_operation_id` | `bigint` | 是 | — | 工序余额 |
| `stock_in_warehouse_id` | `bigint` | 是 | — | 仓位余额 |
| `stock_in_document_id` | `bigint` | 是 | — | 在单余额 |
| `order_item_id` | `bigint` | 是 | — | 客户订单明细 |
| `quantity_delta` | `bigint` | 否 | `0` | 实物增减量 |
| `delivered_quantity_delta` | `bigint` | 否 | `0` | 订单交货增减量 |

直接引用本表的表包括 `inspection_result_output`、`inspection_source`、`material_stock_consumption`、`stock_in_document_item`、`stock_source_balance`。

<details>
<summary>约束、索引和触发器（13 / 7 / 2）</summary>

```sql
operation_ledger_line_pkey    PRIMARY KEY (id)
uq_operation_ledger_line_ledger_no_line_no    UNIQUE (ledger_no, line_no)
fk_ledger_document    FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document(id)
fk_operation_ledger_line_ledger_no    FOREIGN KEY (ledger_no) REFERENCES operation_ledger(no) DEFERRABLE INITIALLY DEFERRED
fk_operation_ledger_line_order_item_id    FOREIGN KEY (order_item_id) REFERENCES customer_order_item(id)
fk_operation_ledger_line_stock_in_operation_id    FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation(id)
fk_operation_ledger_line_stock_in_warehouse_id    FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse(id)
fk_receipt_item    FOREIGN KEY (receipt_item_id) REFERENCES stock_in_document_item(id)
ck_operation_ledger_line_delivered_quantity_delta_11    CHECK (((delivered_quantity_delta >= '-9007199254740991'::bigint) AND (delivered_quantity_delta <= '9007199254740991'::bigint)))
ck_operation_ledger_line_line_no_8    CHECK ((line_no > 0))
ck_operation_ledger_line_quantity_delta_12    CHECK ((((quantity_delta <> 0) AND (delivered_quantity_delta = 0) AND (num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_document_id) = 1) AND (order_item_id IS NULL)) OR ((quantity_delta = 0) AND (delivered_quantity_delta <> 0) AND (num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, stock_in_document_id) = 0) AND (order_item_id IS NOT NULL))))
ck_operation_ledger_line_quantity_delta_9    CHECK (((quantity_delta >= '-9007199254740991'::bigint) AND (quantity_delta <= '9007199254740991'::bigint)))
ck_operation_ledger_line_receipt_lost_quantity    CHECK ((((receipt_item_id IS NULL) AND (receipt_lost_quantity = 0)) OR ((receipt_item_id IS NOT NULL) AND ((receipt_lost_quantity >= 1) AND (receipt_lost_quantity <= (- quantity_delta))))))

CREATE INDEX idx_ledger_document ON public.operation_ledger_line USING btree (stock_in_document_id, id);
CREATE INDEX idx_ledger_receipt_item ON public.operation_ledger_line USING btree (receipt_item_id);
CREATE INDEX idx_operation_ledger_line_order_item_id_id_active ON public.operation_ledger_line USING btree (order_item_id, id) WHERE (order_item_id IS NOT NULL);
CREATE INDEX idx_operation_ledger_line_stock_in_operation_id_id_active ON public.operation_ledger_line USING btree (stock_in_operation_id, id) WHERE (stock_in_operation_id IS NOT NULL);
CREATE INDEX idx_operation_ledger_line_stock_in_warehouse_id_id_active ON public.operation_ledger_line USING btree (stock_in_warehouse_id, id) WHERE (stock_in_warehouse_id IS NOT NULL);
CREATE UNIQUE INDEX operation_ledger_line_pkey ON public.operation_ledger_line USING btree (id);
CREATE UNIQUE INDEX uq_operation_ledger_line_ledger_no_line_no ON public.operation_ledger_line USING btree (ledger_no, line_no);

CREATE TRIGGER immutable_operation_ledger_line BEFORE DELETE OR UPDATE ON public.operation_ledger_line FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_line BEFORE INSERT ON public.operation_ledger_line FOR EACH ROW EXECUTE FUNCTION require_open_operation('ledger_no');
```

</details>

<a id="db-operation-reversal"></a>

### 17.3 撤回关系 `operation_reversal`

追加原流水与冲销流水的对应关系，记录操作人、时间及原因。统计需分清当前有效事实和历史审计。

建表见 [14_ledger.sql:123](../database/schema/14_ledger.sql#L123)。归属 `planning`，ORM 为 [OperationReversal](../backend/src/modules/planning/ledger/persistence.py)。

| 字段 | 类型 | 可空 | 默认值或生成规则 | 含义 |
|---|---|:---:|---|---|
| `original_ledger_no` | `text` | 否 | — | 被撤回流水 |
| `reversal_ledger_no` | `text` | 否 | — | 冲销流水 |
| `operator_id` | `bigint` | 否 | — | 撤回账户 |
| `reversed_at` | `timestamp with time zone` | 否 | — | 撤回时间 |
| `reason` | `text` | 否 | — | 撤回原因 |

直接引用本表的表包括 `assignment`、`inspection`、`inspection_result`、`material_move`、`material_move_line`、`material_request`、`processing_record`、`quality_assignment`、`repair`、`sales_shipment`。

<details>
<summary>约束、索引和触发器（6 / 2 / 2）</summary>

```sql
operation_reversal_pkey    PRIMARY KEY (original_ledger_no)
uq_operation_reversal_ledger    UNIQUE (reversal_ledger_no)
fk_operation_reversal_ledger    FOREIGN KEY (reversal_ledger_no, operator_id, reversed_at) REFERENCES operation_ledger(no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED
fk_operation_reversal_original    FOREIGN KEY (original_ledger_no) REFERENCES operation_ledger(no)
ck_operation_reversal_different    CHECK ((original_ledger_no <> reversal_ledger_no))
ck_operation_reversal_reason    CHECK (((length(btrim(reason)) >= 1) AND (length(btrim(reason)) <= 500)))

CREATE UNIQUE INDEX operation_reversal_pkey ON public.operation_reversal USING btree (original_ledger_no);
CREATE UNIQUE INDEX uq_operation_reversal_ledger ON public.operation_reversal USING btree (reversal_ledger_no);

CREATE TRIGGER immutable_operation_reversal BEFORE DELETE OR UPDATE ON public.operation_reversal FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER open_operation_reversal BEFORE INSERT ON public.operation_reversal FOR EACH ROW EXECUTE FUNCTION require_open_operation('reversal_ledger_no');
```

</details>
