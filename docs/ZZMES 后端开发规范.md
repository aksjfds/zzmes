# ZZMES 后端开发规范

适用于 [backend/src](../backend/src)、数据库变更、命令与只读接口。读者从第 2 节确定模块，从第 5 节判断是否记账，按第 10 节寻找路由。具体流程见 [业务逻辑](ZZMES%20业务逻辑.md)，物理结构见 [数据库设计](ZZMES%20数据库设计.md)，提交前核对 [测试与验收规范](ZZMES%20测试与验收规范.md)。后端源码路径如无前缀均相对 `backend/src/`。接口目录依据本次整理时工作树，包含尚未提交的账户、路线、报表和派工变更。

## 1. 请求经过哪些层

`main.py` 创建 FastAPI 应用，直接挂载认证、管理账户、生产部门以及 `routers/business.py` 聚合路由。后端路径不含前端代理前缀。`GET /` 返回服务消息，`GET/HEAD /health` 只确认进程响应，`GET /ready` 调用 `schema_ready` 检查数据库与结构。连接失败或结构不符返回 503，分别标识 `unreachable`、`schema_mismatch`。健康检查成功不能证明业务路径可访问。

```mermaid
flowchart LR
    A[HTTP 与请求模型] --> B[路由和身份依赖]
    B --> C[模块公开 API]
    B --> D[application 跨模块编排]
    D --> C
    D --> E[已声明的协作接口]
    C --> F[模块内部规则与持久化]
    E --> F
    F --> G[(PostgreSQL)]
    F --> H[domain 纯规则]
```

| 层 | 必须负责 | 不得承担 |
|---|---|---|
| `routers/` | HTTP 方法、位置参数、输入校验、认证依赖、操作权限、响应类型、文件下载 | 创建 ORM 会话、拼 SQL、操作余额、编排多模块规则 |
| `schemas/` | Pydantic 请求与响应结构、长度、类型及不依赖数据库的组合约束 | 访问数据库、决定用户能否操作、推测实际可用量 |
| `application/` | 多模块协作、事务边界、组装命令和读模型，调用已声明接口 | 自建第二套库存算法、依赖其他模块私有实现 |
| `modules/<name>/` | 本模块规则、投影、批量查询、持久化、锁后校验 | 直接导入其他模块的 persistence，构造或改写不归本模块的 ORM 行 |
| `domain/` | 共享权限、范围、时间、游标和无 I/O 规则 | 依赖 HTTP 请求、页面文案决定业务分支 |
| `core/database.py`、`core/schema_base.py` | 连接池、会话、统一元数据、事务级上下文 | 无业务授权的全局数据缓存 |
| `database/`（仓库根） | 键、唯一性、关系完整性、数量约束、事实保护、重建基线 | 解析工程流程图、替应用选择业务节点、重复维护完整状态机 |

### 1.1 文件定位

从仓库根目录使用 `uvicorn main:app --app-dir backend/src` 加载程序。配置、连接、认证依赖、授权、通用筛选、元数据注册与就绪检查集中在 [core](../backend/src/core)。业务路由聚合入口是 [routers/business.py](../backend/src/routers/business.py)。重命名文件时保持 HTTP 路径、端点操作 ID 和请求响应模型稳定。

八个部门工作台适配器位于 [modules/departments](../backend/src/modules/departments)。例如 `department_stamp` 对应 `modules/departments/stamp/`，描述符保留部门模块标识。架构检查递归读取描述符与所有包内 Python 文件，按所属模块检查公开接口、持久层访问和循环依赖。

完整检查会比对 [模块注册表](../backend/src/modules/registry.py) 和磁盘上的描述符，并检查接口文件归属。路由只能从模块公开 API 引入业务能力，不能从 `core` 引入数据库连接。应用编排还可访问描述符声明的协作接口及公共领域错误。包导入和相对导入都按解析后的路径核对，例如 `from modules.planning import execution_api` 对应 `modules.planning.execution_api`。动态构建的导入路径和运行时访问仍需代码审查。

[modules/planning](../backend/src/modules/planning) 对外保留统一所有权和协作入口。内部实现按下表定位，子目录不单独注册表所有权。新增跨模块调用仍须通过描述符声明的接口。共享事务、锁定与撤回链路的实现随所属业务维护。

| 子目录 | 职责 |
|---|---|
| plans | 生产、备料与补料计划，订单关系、排产、进度与部门任务 |
| execution | 任务、工艺配置、派工、返修、加工、冲压投料和送检 |
| quality | 质检和结果物料 |
| materials | 库存模型、余额、来源消耗、物料进度与查询 |
| handoffs | 交接单据、在单物料、发出、接收与入出库 |
| warehouse | 仓位范围、登记入库与库存转仓 |
| purchasing | 外购记录和收货事实 |
| shipments | 销售出库和查询 |
| ledger | 操作指纹、记账、流水、追溯和撤回 |
| reports | 计划、部门、生产和仓储报表及工作簿 |
| common | 模块内分页、数量查询及待办汇总 |

ORM 按原表归属在 `plans`、`execution`、`materials`、`ledger` 的 `persistence.py` 中定义。[模型注册清单](../backend/src/core/schema_registry.py) 负责集中导入。更改目录需同步检查清单、脚本、测试和文档。

## 2. 模块所有权与协作

以 [ownership.py](../backend/src/modules/ownership.py) 为表所有权依据，以各模块 `descriptor.py` 的 `public_api`、`collaborates_with`、`collaboration_apis` 为依赖清单。单模块由路由调用 `api.py`，跨模块在 application 中传入同一会话，或由已声明的协作者调用窄接口。下列接口名均相对 `modules/<所属模块>/`。

| 所属模块 | 数据与职责 | 可供协作的接口及限制 |
|---|---|---|
| organization | 部门、车间组、车间、工人、工艺 | `read_api`、`planning_catalog` 提供范围和目录。委外直属、装配共享要显式处理 |
| identity | 账户、会话、权限目录、部门默认、个人授权、范围 | `read_api`。需组织与工程资料时经声明的接口获取，仓位选项通过编排提供 |
| sales | 客户档案 | `customer_api`，不要因名称把销售出库单放入本模块 |
| customer_orders | 订单头、订单明细、交货及状态 | `order_api`，协作 sales、engineering。计划和销售经订单接口读取或更新 |
| engineering | 产品、表面效果编号、表面效果、版本、客编、BOM、流程节点和边、工艺路线与成员 | `planning_api`、`node_api`，协作 sales、organization |
| planning | 生产与备料、任务、仓位、采购、库存、派工、返修、检验、领发、交接、销售出库、流水与追溯 | `accounting_api`、`execution_api`、`material_api`、`shipment_api`、`version_usage`、`plan_api`、`task_state_api`、`operation_access` |
| department_* | 工序或部门工作台适配 | stamp、machining、surface、assembly、qc、outsource、purchase、warehouse 均不拥有独立余额表。目录中存在 purchase 不代表有外购部登录页面 |

新增跨模块字段先找所有权，优先复用已有投影。缺少字段时在所属模块加明确返回列或以键集合为输入的批量函数。只增加需要的协作公开面，检查循环依赖。例如销售报表需要客户名称，使用客户模块投影，交货量通过订单模块取得，扣库事实仍从 planning 读取。禁止恢复旧顶层 services、repositories、models，禁止为展示字段复制主数据表。

**命名及审查。** 使用能说明业务含义的命名，区分 `task_id`、`balance_id`、`result_no`、`ledger_no` 和 `document_no`。函数承担单一职责，先拒绝非法输入再进入核心逻辑。对锁顺序、数量换算和不直观的约束解释原因，不重复解释语句。复用现有入口，避免临时代码、无用兜底、深层分支和无关重构。旧前缀如 `grinding:*`、`process-sets` 仍是协议的一部分，不能因展示名称变化擅自改码。

## 3. 身份、授权和隔离

1. `core/auth_dependencies.py` 解析当前会话，`core/authorization.py` 的 `CurrentUser`、`CsrfUser` 分别用于当前身份与需要 CSRF 的请求。按路由声明携带 `X-CSRF-Token`。报表只读 POST 同样需要 CSRF。带 Origin 的 POST、PUT、PATCH、DELETE 经过来源检查，不能用放宽来源替代修复配置。
2. `require_any_permission` 和 `domain.permissions.require_grant` 是任一满足。必须同时具备的条件逐项判断，例如能查看列表不自动获得导出、打印、撤回或薪酬报表查询资格。可单独授权的动作保留其最小必要候选查询，不能借此返回完整档案。
3. `OperationActor` 的 ID、role、权限和范围取自服务器当前身份。`production_scope` 从部门、工序、车间、仓位构造范围。`None` 与空范围有不同含义，空集合不得回退为全部门。任务按实际工序节点，人员按覆盖车间，仓料按仓位。过滤必须进入候选、列表、总数、详情、打印、导出、写入和二次跳转。
4. 账户不再有主管/文员岗位选择。技术角色仍用于判断管理员、工程、业务、PMC 或生产身份。工人和质检员是执行档案。品质部有权账户录入，派检工人决定计件归属，流水经办人为当前账户。外购由仓库办理。共享组装工艺只按实际工人车间确定人员归属，不可放宽其他工序。
5. `POST /admin/accounts` 的 `scopes` 每项为 `scope_type` 与 `scope_code`。生产选择本部门一个或多个 operation，仓库选一个或多个 warehouse，办公无需生产范围。更新授权时省略 scopes 保留原范围，`permissions: null` 还原部门默认，`permissions: []` 清空。账户目录给出 permissions、default_permissions、operation_nodes、warehouses。会话只读返回 operation_node_codes、workshop_codes、warehouse_codes，禁用或授权变化使旧会话失效。管理路径只有新建、更新、启停、权限，不能把停用当成物理删除。
6. 新权限沿 `domain/permissions.py → modules/identity/permissions.py → SQL 种子与增量脚本 → 前端权限常量、菜单、路由、按钮 → 服务端动作与读取` 逐一同步。新报表权限默认关闭，不给旧账户自动增加薪酬访问。历史权限记录、可分配目录、默认授权和实际生效权限分别核对。
7. 扫码查询仅在明确允许的状态下向扫错部门提供接收去向。不得通过详情、异常、搜索命中数或打印返回其他部门明细。`purpose=read/print/scan` 选择用途，打印需另验权限，扫码到正确接收单位仍按接收权限及单据状态校验。

## 4. 输入、错误与时间

- 写入优先沿用 `PlanContract` 等禁止多余字段、去首尾空格的模型。数量通常为严格正整数，上限 9,007,199,254,740,991。结果和实收允许 0 的字段按各自 schema。行 ID 最大值 9,223,372,036,854,775,807。布尔值、浮点值、字符串数字不可替代严格整数。不要把缺失当 0，金额用 Decimal，工艺单价非负、最多十二位整数和两位小数，连多余的尾零也拒绝。
- `domain/time.py` 区分 UTC 和 Asia/Shanghai。业务日期、筛选边界、Excel 和流水按同一业务时区。日期字段不叠加时区转换。`business_iso` 输出本地年月日时分，可选秒。不要以格式化后的字符串决定日期先后。
- 已知规则冲突抛 `DomainError` 或 `DomainViolation`，提供稳定的 code、中文 message、必要的 path、element_id 与合适的状态码。使用者应能据此定位具体字段并知道如何处理。前端展示层按 [前端设计规范](ZZMES%20前端设计规范.md) 处理，禁止把数据库异常原文透出。
- `main.py` 映射请求校验为 422 `request_validation_failed`，取首个错误、移除 body 前缀，节点或连线错误尝试补充元素 code。缺授权一般为 403，完整性冲突为 409 `data_conflict`。响应结构错误为 500 `response_validation_failed`，未处理错误为 500 `internal_server_error`。异常编号可用于排查，不能从提示推断事务成功。来源拒绝等路径可能返回字符串 detail，前端需兼容已有错误形状。日志、文档与测试报告严禁附带令牌、口令、会话、完整敏感请求或连接串。
- 新请求类型同时核对路由、模型、应用参数、模块 API、ORM/SQL、前端调用和导出。可选字段区分省略、null、空列表和零。对失效候选、修订号冲突、无权限与业务校验失败分别处理，不静默改成其他物料、仓位或工人。

## 5. 事务、幂等和记账

### 5.1 入口选择

| 目标 | 使用方式 | 失败时 |
|---|---|---|
| 目录、详情、列表、报表 | 对照 application 中同类 `_read`，同一查询内共享会话与一致快照 | 不复用失败事务，不写任何业务事实 |
| 账户、档案和草稿修改 | 沿用模块修订号与关联检查，显式更新允许字段 | 修订冲突让使用者读取新值后决定，不自动覆盖 |
| 计划、材料、派工、送检、交接、销售等记账操作 | 通过 [execute_operation](../backend/src/application/operation_transaction.py) 进入 `modules.planning.accounting_api` | 业务结果、流水、来源和余额整笔回滚 |
| 重新打印、报表导出、扫码与撤回预览 | 重新读取当前授权和状态，下载按流和文件名处理 | 不生成新单据、流水或库存变动 |

`core/database.py` 使用 SQLAlchemy 会话，`autocommit=False`、`autoflush=False`。查询依赖未落盘结果时在正确顺序显式 flush，不能在子函数内自行 commit。普通外层事务设置 `SET LOCAL search_path TO mes_active, public`。历史读取通过既有 history 入口和 `session.info["ledger_history"]` 切换，避免把撤回事实当作有效数量，也不能以只读“看不到”为理由取消权限过滤。

### 5.2 一条记账命令的顺序

1. 调用前验证身份、CSRF、动作授权。凡接口声明 OperationKey 或 UUID Header，前端每个新动作生成唯一 `Idempotency-Key`，网络中断重试同一动作沿用同一个键。客户订单创建允许缺省并由服务端生成 UUID，但缺省不能保障跨次重发幂等。
2. 应用把业务主体和 `payload.model_dump(mode="json")` 一起装入 `OperationRequest`。`modules/planning/ledger/operations.py` 指纹覆盖动作、账户、角色、授权证据、主体与请求体。按账户和 UUID 串行检查既有流水，同指纹重放保存的响应，不产生第二份业务事实。异指纹返回 409 `operation_request_conflict`，不能改参数继续复用旧键。
3. `execute_operation` 使用 READ COMMITTED。正常命令获取事务级共享屏障，`operation_reverse`、`document_cancel` 使用同一屏障的排他锁。每个新动作取流水序号并检查开放条件。序号可能因回滚产生空档，不使用连续性证明数量或状态。
4. 依原业务路径锁订单、配置、任务状态和业务单据，再锁各余额与来源，多个键去重且稳定排序。`modules/planning/ledger/operation_locks.py` 负责业务单据锁。拿锁后重新核对授权范围、单据状态、版本、数量、冻结与是否已有后续引用。列表按钮、缓存、候选项或预览均不能充当锁。
5. `OperationJournal.record` 精确登记一个业务根，保留接收备注。若有投影变动，在同一批次列清来源、目标、实物和交货变化。一笔业务只 post 一份完整批次。可先 `prepare`，之后会话、事务和批次必须相同。撤回走 `reverse`。无实物流动的记账操作无需伪造零数量行。
6. `modules/planning/ledger/posting.py` 执行批次校验、来源发现、余额锁、来源锁、模拟、流水行和来源投影更新。工序内、在仓、在单三处实物各自记账。同维度余额允许合并。来源边保留。组装消耗数量与产出数量按 BOM 转换，不能强制不同物项相加相等。
7. 响应通过指定模型校验并序列化，`seal` 检查根记录、已准备批次和执行状态，保存 request_digest 与 result_payload。任何一步失败都要向外抛出使整个事务回滚。仅 SQLSTATE `40P01` 或 `40001` 可在该入口自动重试，总计最多三次。耗尽返回 409 `operation_concurrent_conflict`。不要把验证失败、权限错误或外部副作用纳入无条件重试。

### 5.3 取消、撤回与追溯

- 先分清待接收单据取消、计划撤销发布、订单取消、流水逆向记账。各自状态和权限不同。内部单取消退回来源，撤回接收恢复在单，不能双退。销售确认已合并发货，按原整笔撤回，同时恢复来源、库存、订单交货量和应有状态。
- 列表批量走 `modules.planning.ledger.reversal_rules.validate_page_reversals`。预览和执行分别重验，执行使用占锁路径。`may_reverse` 按原经办人区分 `ledger:reverse` 和 `ledger:reverse-others`，继续核对原动作、业务范围、是否已撤回和下游消耗。不得通过删除流水、直接覆写余额、补一条伪入库“对平”。
- `/operations/detail` 读取流水行，`/operations/trace` 按业务根查相关操作，`/operations/material-trace` 按流水行沿 sources 或 consumers 分页追踪。按边限量，禁止一次装载完整历史图。多级追溯同一来源会在多层出现，不能跨层累加。列表不加载完整幂等响应 JSON。

## 6. 各接口族的约束与易错点

### 6.1 工程、订单、计划

- 产品由厂编 `product_code`、表面效果编号 `finishing_code` 和版本 `version` 识别。例如 Z8739-B01 对应 Z8739、B、01。表面效果编号及表面效果名称 `finishing_name` 去除首尾空白后均为 1～100 字符，版本为 2～100 位数字字符串，保留前导零。名称只用于展示和搜索，不拼入厂编，也不参与唯一性判断。工艺路线的 `set_version` 保持独立。
- 新产品和 `POST /products/finishings` 需要表面效果编号与名称。复制表面效果传 `source_finishing_code`、`source_version`，同厂编按表面效果编号共享 BOM、客编和名称。`POST /products/versions` 通过查询参数指定厂编和表面效果编号，正文传新版本，可用 `source_version` 复制流程图；新版本沿用该表面效果编号的名称。既有授权标识保持不变，`engineering:product:version` 创建表面效果，`engineering:product:edition` 创建版本。
- 修改产品资料时提交产品名称、表面效果名称和 `expected_revision`。厂编、表面效果编号和版本不在此动作中修改。修改受产品行锁、修订号和现有计划、库存、交接引用保护。工程目录、详情、版本列表、客编与登记入库候选按厂编和表面效果编号关联名称。产品目录支持按名称搜索，先过滤再分页。
- 流程图按版本维护。草稿允许保留错误图，详情需返回编辑内容及问题。发布仍须校验连线、工序、QC、入库和引用。图节点 code 与工序定义编码不同，重复工序分支不能按部门合并为同一任务。
- 工艺路线 URL 沿用 `process-sets`。`scopes` 查询可授权的部门或车间组，`next-operations` 查下一工序，`processes` 取可选工艺。`members` 传 1–500 个有序成员，每项含 process_code、unit_price 和 inspection_after。中间检验为 self 或 OP-QC-IQC/IPQC/FQC/OQC/LINE 对应的完整编码。只有末项允许 null，须再按实际后继判断。下一工序已是主流程 QC 时末项不加重复检验。非 QC 路径需安排自检或品质检验。
- `PUT /products/process-sets/{set_id}?product_code=…` 沿用 `process-route:create`。提交新路线及 `expected_version`、`expected_members` 的完整原快照。厂编、适用范围固定。已被任务引用或系统默认路线锁定，另存新版本走 POST。配置任务另用任务权限与计划修订号，首次派工后锁定。
- 客户订单新建含 customer_code、no、order_date、delivery_date、items。upstream_no 选填，空串归 null，不参与交货或主键判断。交货日期不能早于下单日期。1–1000 条明细含 customer_product_code、quantity、note。新建为草稿，录单不绑定工程。编辑和状态动作需遵循修订号，交齐由实际交货驱动。
- 生产和备料的 `items` 均为 1–200 条。生产计划按 order_no、order_item_id 绑定，选择 product_code、finishing_code、version 与 quantity。补料复用生产接口，头传 source_plan_no、行传 source_plan_item_id，保持原计划明细归属，不允许补料再补料。备料用 item_kind 区分 finished、part。配件传 part_code、first_node_code，按候选选择正式 entry_node_code 或指定 qc_node_code，不能伪造图节点。
- 计划动作 `publish/withdraw/cancel/complete` 与冻结 `frozen` 分开。编辑、动作、单项排产、产品排产、工艺路线选择按实际模型携带 expected_revision，不得拿任务 ID 充当修订号。单项 due_date 可为空，产品排产按 dates 逐项映射 task_id。计划列表和进度看板不得用派工量、发出量代替合格实收入库量。

### 6.2 领料、仓库、内部流转

- 先查询任务、仓位、库存。申请传 warehouse_code、target_task_id、items，库存行携带 stock_in_warehouse_id 和 quantity，申请不扣仓。仓库发料按 request_no、可选 items（request_item_id 和 quantity）核实剩余库存。少发后原申请办结，未发部分释放可申请额度。移料传 balance_id、quantity、target_task_id。
- 预览无实际单号、二维码及写入。内部确认一次完成开单、扣来源、入在单，直接待接收。交接列表按历史、类型、来源、范围统一分页。接收按 lines 的 line_no、quantity 逐行核对，少收须 note 并计遗失。`/material-documents/actions` 的 confirm 必须有 lines 且不能含取消原因，cancel 不得含接收行或备注。送检、回料分别还有专用接收入口，须一致检查状态。
- 登记入库在发布版本、物料及仓位基础上传 quantity、可选 note、completed_operations，按候选和后端校验确定 entry_point_code，已加工工艺不凭空补全。库存转仓传 stock_in_warehouse_id、target_warehouse_code、quantity，检查双仓权限、同类、不同仓、非报废、无冻结转仓限制。禁止转仓增加计划进度。
- 外购入库按 task_id、warehouse_code 和采购批次关联 purchase_no，quantity 为采购数，received 为本次接收，accepted 为实收，returned 为退货，后两项之和等于 received。退货必须填 note，累计数量和真实来源按采购记录复核。不得捏造独立交接单。

### 6.3 派工与质检

- `/workshop/assignments/materials` 的 repair_only 为 false 查普通物料，true 查返修，省略查询两类。普通按余额维度和任务汇总，装配按目标装配体及套数展示。返修在分页前按检验结果或活动返修单拆分，一行一条，不以相同余额 ID 合并。使用 row_key 定位行，实际命令仍用业务键。
- 普通派工含 task_id、process_code、worker_code、quantity、materials。投入每行给 stock_in_operation_id/quantity，装配按 BOM 校验。冲压首工序投料与出料共用上限，出料另给 qc_task_id。返修按 result_no 读取可返修的剩余量并整笔派工，过程返修遵守原工艺车间。装配更换的 extra_items 含 stock_id 和 quantity，扣真实投入，旧件单独报废。
- `/workshop/executions/result` 和 `/quality/inspections/send` 根据 execution_type、execution_no 决定执行对象。路径允许时自检直接录入四项结果。计时工按合同提交 actual_work_hours。送检按候选传 qc_node_code 或 qc_task_id。主流程以工序物料及质检任务为主，过程以执行事实为主，不能强制所有送检都来自同一派工单。
- 冻结转仓使用 `material:freeze-transfer`，传 task_id、balance_id、quantity、qc_node_code。按整行空闲量办理，不允许分批，目标可选允许的品质工序。冻结只限制规则指定的新动作，已有单据按允许的收尾路径检查。
- 送检单列表 `state` 可省略或取 pending、unassigned、assigned、inspected（待接收、待派检、待检验、已检验）。按账户授权检验工序过滤。接收后整单派一名 inspector_worker_code。结果以 quality_assignment_no 定位，passed_quantity、repair_quantity、scrap_quantity、lost_quantity 合计等于实际检验量。客户端不自行划分来源，不提交旧版 allocations。区分录入账号和 inspector_name。
- 结果转回按 result_no 由后端汇总剩余可回项目，过程合格与返修同单分行，主流程合格走入库。入库可包含 additional_result_nos，结果不得重复。更换旧件通过 repair_balance_id、repair_quantity 单独走 scrap，禁止夹带结果号或入库点。检查 passed_transferred、repair_transferred、scrap_transferred 时区分已开单与已接收。

### 6.4 销售出库

成品候选首次展示全厂编，单条订单明细选定后用 product_code 在分页前筛选，可混用同厂编不同表面效果、版本。`POST /sales-shipments` 含 order_no 和 1–200 条 lines（order_item_id、stock_in_warehouse_id、quantity），一单可多条订单明细。业务开单不预占。仓库 `/sales-shipments/actions?shipment_no=…` 传 `{"action":"confirm"}`，一次完成扣库、交货和发货。计算时既合并检查每条订单行的未交量，也合并检查同一库存行在整张单中的总使用量。不能只逐行比较。确认前等待期间库存可能改变，锁后不足应整笔拒绝。

## 7. 查询、排序与性能

1. 在 SQL 中先按授权组织、工序、仓位限定可见集合，然后应用关键字、状态、日期和业务筛选。对材料和报表，明确最终展示行的业务键后再聚合、计数和分页。禁止全量拉回 Python 过滤权限或切页。关键字按字段含义和既有转义策略处理。
2. 一对多关系先按目标键聚合再连接。例如一条计划行有多个任务和多条收仓记录，直接连接会将收仓数乘以任务数。数量、进度、列表总数、导出共用同一受权事实集合。不要为了压低 SQL 次数改成全表扫描或宽联表。
3. 收集本页键，去重后调用所属模块批量接口，用字典映射。不得循环执行相同 SELECT、逐条查工艺或工人、依靠 ORM 懒加载制造 N+1。大键集分批，控制内存和 SQL 参数。详情按需读，主表只取需要字段。资格批量预判，执行时必须实时检查。
4. `modules/planning/common/read_paging.py` 的 read_page 按唯一排序元组查 limit+1，游标编码最后一条实际展示行的键。解码检查类型及键数，错误返回 422。底层上限 500，路由可能更严。日期和数量可重复，末尾使用稳定唯一键，空日期显式约定排序位置，不能把可空字段直接用作 SQL 元组边界。
5. read_list_page 在不传 page_number 时仅返回游标及数据，total 可为空。首页无游标用窗口计数。后续页带游标顺序续查。直接跳转先统计并找上一页末键，越界空页保留总数。`before_no`、`after_id`、`after_code`、`page/page_size` 等旧有接口按各自契约使用。改变过滤、排序或授权后清空游标。一个日期列的升降序必须覆盖整个结果集。
6. 同一 REPEATABLE READ 外层事务内允许复用工序及车间目录，按授权范围、启停条件和筛选键隔离。不得修改共享对象。锁定读取绕过缓存，事务结束清除 read_catalog、planning_read_scopes。不得跨会话复用库存、授权或交易资格。
7. 改查询前后用同数据、授权、筛选、页长和执行环境对照，记录 SQL 次数、端到端范围、多次运行中位数及完整返回摘要。新增查询对比 1 行与多行，不允许 SQL 随每行递增。变慢时检查排序键、索引、联接放大、空结果、授权子查询和游标。测试方法与历史数值见验收规范。

## 8. 报表和文件

- 正式部门接口 `/departments/{department_code}/reports/query` 与 `reports.xlsx` 经 `application/reports.py` 和 `domain.permissions.require_report` 检查部门、类型、查看或导出权限。部门与类型不匹配返回 422，跨范围返回 403。PMC 的 orders_progress、production、stocking、department 和生产范围用计划权限。不得访问业务部报表、piecework、hourly、settlement。其他账户限本部门与授权范围。旧 `/production-plans/reports/*` 仍有调用入口，不要仅按一个页面断言其无效。
- 数据集位于 `modules/planning/reports/` 的 plan_reports、warehouse_reports、department_reports 等模块。`modules/planning/reports/data.py` 统一列、键、取数、筛选和导出。新增报表同时维护后端目录、部门默认与可选权限、前端目录、报表名称、列名、单元格类型、日期主排序、唯一键与可求和规则。
- 部门报表首列用日期或时间字段，按业务日过滤，日期缺失两种方向均放最后。页面合计在游标切页前基于筛选结果计算，非本页小计。单价、时薪、单件用量、装配数、期初和期末不直接求和。现实现按列标题排除，改名需复查。可加列任一明细缺失时总计留空，不用 0 代替未知值。未记录的薪酬、QC 工时、计件单价等显示 `-`。
- 工作簿读取同一数据集，每批最多 500 行，累计整份合计，空集合返回 404 `report_empty`。`modules/planning/reports/workbook.py` 写入分类型 XLSX 并使用临时流，`routers/report_download.py` 负责下载。核对中文文件名、文件关闭、长文本和数字精度，禁止用预览页模拟数据补正式结果。

## 9. 环境、变更和交付

`core/config.py` 优先加载 ENV_FILE 指定文件，否则按 APP_ENV、ENVIRONMENT、默认 production 选择环境。development 读取根目录 `.env`，其余环境读取根目录 `.env.<环境>`。连接优先取 DATABASE_URL，否则组合 PostgreSQL 配置。执行开发检查明确 APP_ENV=development，独立核实实际目标。`pnpm b` 启动开发后端，`pnpm b:check` 检查结构，`pnpm check` 还会构建前端。`pnpm b:reset-db` 属于破坏性重建。命令介绍不构成授权，遵守 [根目录 AGENTS.md](../AGENTS.md)。

| 改动 | 需要同步核对 |
|---|---|
| 新表、列、键、类型、约束 | 先说明影响与迁移方式，更新 database/schema、所属模块 ORM、descriptor、ownership、schema_registry、SQL 契约提取与就绪检查。必要时维护升级脚本、触发器及索引 |
| 新增种子和默认授权 | `scripts/database/database_sql.py` 中 schema、seed/base、seed/demo 导入顺序，检查新旧库差异。禁止将开发样例当作所有环境必需的业务记录 |
| 增量迁移 | 先核实实际库已有值、依赖、锁影响和回退方式。区分建表基线与 upgrade 文件，不能假设新 SQL 自动修改运行库。校验孤儿行、重复值、金额精度、触发器与历史视图 |
| 路由、参数、响应调整 | 核对注册、请求模型、鉴权、错误映射、类型及前端调用、测试、下表和 `scripts/checks/check_backend.py` 中明确检查的路径 |
| 新动作与单据 | 逐项核对动作授权、数据范围、状态机、幂等、锁与扣账、撤回、来源追踪、扫码、打印、导出、流水和报表 |
| 代码提交前 | 审阅差异和关联配置，检查命名与副作用、模块依赖、事务生命周期、权限及错误边界。已授权时运行结构与场景检查。未执行项、阻碍和剩余风险明确记录 |

## 10. 路由索引

下列 131 个业务路由按实际 Python 装饰器及 APIRouter 前缀整理，不含第 1 节的服务探针与框架文档页。每组标题链接到实现文件，表中给出方法、完整路径、查询键或筛选模型、请求体与响应模型。大括号内容为路径参数。省略身份依赖、响应对象与通用头。`键` 栏指 Idempotency-Key，必填时传 UUID。查询字段列出名称不表示全都必填，长度、默认值和组合限制见对应的 [schemas](../backend/src/schemas) 与路由定义。GET 筛选模型的字段展开为查询参数，不要把模型名作为单个参数发出。

### [账户管理](../backend/src/routers/admin_accounts.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /admin/accounts` | — | — | — | `AccountDirectory` |
| `POST /admin/accounts` | — | `DepartmentAccountCreate` | — | `ManagedAccount` |
| `PUT /admin/accounts/{account_id}` | — | `DepartmentAccountUpdate` | — | `ManagedAccount` |
| `PUT /admin/accounts/{account_id}/state` | — | `AccountStateUpdate` | — | `ManagedAccount` |
| `PUT /admin/accounts/{account_id}/permissions` | — | `AccountPermissionsUpdate` | — | `ManagedAccount` |

### [登录与会话](../backend/src/routers/auth.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /login-options` | — | — | — | `list[LoginDepartmentOption]` |
| `POST /login` | — | `LoginPayload` | — | `LoginResponse` |
| `GET /current_user` | — | — | — | `CurrentUserResponse` |
| `POST /logout` | — | — | — | `MessageResponse` |

### [客户订单](../backend/src/routers/customer_orders.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /customer-orders` | RebuiltOrderFilters | — | — | `RebuiltOrderListEnvelope` |
| `POST /customer-orders` | — | `RebuiltOrderCreate` | 可选 | `RebuiltOrderEnvelope` |
| `GET /customer-orders/detail` | order_no | — | — | `RebuiltOrderEnvelope` |
| `PUT /customer-orders` | — | `OrderDraftUpdate` | — | `RebuiltOrderEnvelope` |
| `POST /customer-orders/publish` | order_no | `OrderRevision` | — | `RebuiltOrderEnvelope` |
| `POST /customer-orders/cancel` | order_no | `OrderRevision` | — | `RebuiltOrderEnvelope` |
| `POST /customer-orders/close` | order_no | `OrderRevision` | — | `RebuiltOrderEnvelope` |

### [客户](../backend/src/routers/customers.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /customers` | keyword | — | — | `RebuiltCustomerListEnvelope` |
| `POST /customers` | — | `CustomerCreate` | — | `RebuiltCustomerEnvelope` |

### [部门工序任务](../backend/src/routers/department_workspace.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /departments/{department_code}/work-orders` | ArrangementFilters | — | — | `OperationTaskListEnvelope` |

### [物料、仓库与交接](../backend/src/routers/materials.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /materials/quality` | cursor、page_number、limit | — | — | `QualityMaterialList` |
| `GET /warehouse-stock` | warehouse_code、page_number、after_id、limit | — | — | `StockListEnvelope` |
| `GET /warehouse-stock/bins` | — | — | — | `BinListEnvelope` |
| `GET /material-requests/task-options` | keyword、after_id、limit | — | — | `RequestTaskList` |
| `GET /material-requests/stock-options` | task_id、warehouse_code、after_id、limit | — | — | `RequestStockList` |
| `GET /material-requests` | before_no、page_number、limit、pending_only | — | — | `MaterialRequestListEnvelope` |
| `POST /material-requests` | — | `CreateMaterialRequestInput` | 必填 | `MaterialOperationEnvelope` |
| `GET /material-documents` | before_no、page_number、limit、history、descending、state、kind、include_qc、include_sales | — | — | `HandoffListEnvelope` |
| `GET /material-documents/detail` | document_no、purpose | — | — | `MaterialDocumentEnvelope` |
| `GET /material-documents/inbound-options` | result_no、result_type、repair_balance_id | — | — | `InboundOptions` |
| `POST /material-documents/inbound` | — | `InboundHandoffInput` | 必填 | `MaterialOperationEnvelope` |
| `POST /material-documents/outbound` | — | `OutboundHandoffInput` | 必填 | `MaterialOperationEnvelope` |
| `POST /material-documents/internal` | — | `InternalHandoffInput` | 必填 | `MaterialOperationEnvelope` |
| `POST /material-documents/actions` | document_no | `MaterialDocumentActionInput` | 必填 | `MaterialOperationEnvelope` |
| `GET /warehouse-stock/versions` | keyword | — | — | `list[StockVersion]` |
| `GET /warehouse-stock/entry-options` | StockEntrySelection | — | — | `list[StockEntryOption]` |
| `POST /warehouse-stock/transfers` | — | `WarehouseTransferInput` | 必填 | `MaterialOperationEnvelope` |
| `POST /warehouse-stock/entries` | — | `ManualStockInput` | 必填 | `MaterialOperationEnvelope` |
| `GET /warehouse-stock/purchase-options` | after_id、limit、keyword | — | — | `PurchaseOptions` |
| `POST /warehouse-stock/purchases` | — | `PurchaseReceiptInput` | 必填 | `MaterialOperationEnvelope` |

### [撤回与追溯](../backend/src/routers/operations.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /operations/reversal` | ledger_no | — | — | `ReversalPreview` |
| `POST /operations/reversal` | ledger_no | `ReversalInput` | 必填 | `ReversalResult` |
| `GET /operations/detail` | ledger_no、after_line_no、limit | — | — | `OperationEnvelope` |
| `GET /operations/trace` | record_kind、record_no、cursor、limit | — | — | `OperationTraceEnvelope` |
| `GET /operations/material-trace` | ledger_line_id、direction、after_edge_id、limit | — | — | `MaterialTraceEnvelope` |

### [计划、排产与任务路线](../backend/src/routers/plans.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /production-plans` | before_no、page_number、limit、order_no、state、keyword | — | — | `PlanListEnvelope` |
| `POST /production-plans` | — | `ProductionPlanCreate` | 必填 | `PlanEnvelope` |
| `GET /production-plans/detail` | plan_no | — | — | `PlanEnvelope` |
| `GET /production-plans/order-plan-links` | order_nos | — | — | `OrderPlanLinkEnvelope` |
| `PUT /production-plans/detail` | plan_no | `ProductionPlanUpdate` | 必填 | `PlanEnvelope` |
| `POST /production-plans/actions` | plan_no | `PlanStateChange` | 必填 | `PlanEnvelope` |
| `PUT /production-plans/freeze` | plan_no、item_id | `PlanFreezeChange` | 必填 | `PlanEnvelope` |
| `GET /stocking-plans` | before_no、page_number、limit、state、keyword | — | — | `PlanListEnvelope` |
| `POST /stocking-plans` | — | `StockingPlanCreate` | 必填 | `PlanEnvelope` |
| `GET /stocking-plans/detail` | plan_no | — | — | `PlanEnvelope` |
| `PUT /stocking-plans/detail` | plan_no | `StockingPlanUpdate` | 必填 | `PlanEnvelope` |
| `POST /stocking-plans/actions` | plan_no | `PlanStateChange` | 必填 | `PlanEnvelope` |
| `GET /stocking-plans/preparation-options` | product_code、finishing_code、version、part_code | — | — | `PreparationOptionsEnvelope` |
| `GET /operation-tasks` | kind、plan_no、item_id、operation_node_code、department_code、order_no、keyword、due_from、due_to、state、after_id、page_number、limit | — | — | `OperationTaskListEnvelope` |
| `GET /operation-tasks/schedule-context` | task_id | — | — | `ScheduleEnvelope` |
| `PUT /operation-tasks/product-schedule` | task_id | `ProductScheduleChange` | 必填 | `ScheduleEnvelope` |
| `PUT /operation-tasks/schedule` | task_id | `ScheduleChange` | 必填 | `ScheduleEnvelope` |
| `GET /operation-tasks/process-sets` | task_id | — | — | `ProcessSetsEnvelope` |
| `PUT /operation-tasks/process-sets` | task_id | `ProcessSetChoice` | 必填 | `ScheduleEnvelope` |

### [部门与工序目录](../backend/src/routers/production_departments.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /production-departments` | — | — | — | `list[DepartmentResponse]` |
| `GET /production-departments/process-nodes` | — | — | — | `list[OperationResponse]` |
| `GET /production-departments/workshops` | — | — | — | `WorkshopLocations` |

### [工程产品与工艺路线](../backend/src/routers/products.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /products` | page、page_size、keyword、customer_code、product_code、sort_order、published_only | — | — | `ProductListEnvelope` |
| `GET /products/detail` | product_code、finishing_code、version | — | — | `ProductDetailEnvelope` |
| `GET /products/versions` | product_code | — | — | `VersionsEnvelope` |
| `GET /products/customer-codes` | customer_code、keyword、limit | — | — | `EngineeringCustomerCodeSearchEnvelope` |
| `POST /products` | — | `CreateProductPayload` | — | `ProductDetailEnvelope` |
| `PUT /products/detail` | product_code、finishing_code、version | `UpdateProductPayload` | — | `ProductDetailEnvelope` |
| `POST /products/finishings` | product_code | `CreateFinishingPayload` | — | `ProductDetailEnvelope` |
| `POST /products/versions` | product_code、finishing_code | `CreateVersionPayload` | — | `ProductDetailEnvelope` |
| `PUT /products/customer-codes` | product_code、finishing_code、version | `ReplaceCustomerCodesPayload` | — | `ProductDetailEnvelope` |
| `PUT /products/bom` | product_code、finishing_code、version | `ReplaceBomPayload` | — | `ProductDetailEnvelope` |
| `PUT /products/assembly-bom` | product_code、finishing_code、version | `UpdateAssemblyLabelsPayload` | — | `ProductDetailEnvelope` |
| `PUT /products/route` | product_code、finishing_code、version | `SaveRoutePayload` | — | `ProductDetailEnvelope` |
| `POST /products/versions/publish` | product_code、finishing_code、version | `PublishVersionPayload` | — | `ProductDetailEnvelope` |
| `GET /products/process-sets` | keyword、before_id | — | — | `ProcessSetCatalogEnvelope` |
| `GET /products/process-sets/scopes` | — | — | — | `list[RouteScopeChoice]` |
| `GET /products/process-sets/next-operations` | product_code、scope_kind、scope_code | — | — | `list[str]` |
| `GET /products/process-sets/processes` | scope_kind、scope_code、keyword、after_code | — | — | `RouteProcessChoices` |
| `POST /products/process-sets` | product_code | `CreateProcessSetInput` | — | `ProcessSetData` |
| `PUT /products/process-sets/{set_id}` | product_code | `UpdateProcessSetInput` | — | `ProcessSetData` |

### [生产进度与物料查询](../backend/src/routers/progress.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /production-progress/board` | BoardFilters | — | — | `BoardEnvelope` |
| `GET /production-progress` | ProgressFilters | — | — | `ProductionProgressEnvelope` |
| `GET /production-progress/orders` | OrderProgressFilters | — | — | `OrderProgressEnvelope` |
| `GET /materials/current` | CurrentMaterialFilters | — | — | `CurrentMaterialEnvelope` |
| `GET /materials/summary` | cursor、page_number、limit | — | — | `StockSummaryEnvelope` |

### [操作流水和单据](../backend/src/routers/records.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /operations` | OperationFeedFilters | — | — | `DepartmentOperationEnvelope` |
| `GET /documents/detail` | kind、number、purpose | — | — | `BusinessDocumentEnvelope` |

### [报表与下载](../backend/src/routers/reports.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `POST /departments/{department_code}/reports/query` | — | `DepartmentReportQuery` | — | `ReportPage` |
| `POST /departments/{department_code}/reports.xlsx` | — | `DepartmentReportFilters` | — | `XLSX` |
| `GET /production-plans/reports/plan-choices` | ProductionReportChoiceFilters | — | — | `ReportPlanChoiceList` |
| `POST /production-plans/reports/query` | — | `ProductionReportQuery` | — | `ReportPage` |
| `POST /production-plans/reports/production.xlsx` | — | `ProductionReportFilters` | — | `XLSX` |

### [销售出库](../backend/src/routers/shipments.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /sales-shipments` | order_no、state、before_no、page_number、limit | — | — | `ShipmentListEnvelope` |
| `GET /sales-shipments/stock-options` | order_no、product_code、order_item_id、after_id、page_number、limit | — | — | `StockListEnvelope` |
| `GET /sales-shipments/sources` | stock_in_warehouse_id、after_id、limit、summary_only | — | — | `MaterialSourceList` |
| `POST /sales-shipments` | — | `ShipmentCreate` | 必填 | `MaterialOperationEnvelope` |
| `POST /sales-shipments/actions` | shipment_no | `ShipmentAction` | 必填 | `MaterialOperationEnvelope` |

### [工人与工艺](../backend/src/routers/workshop_catalog.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /workshop-catalog/workers` | RebuiltWorkerQuery | — | — | `RebuiltWorkerRecords` |
| `GET /workshop-catalog/processes` | RebuiltProcessQuery | — | — | `RebuiltProcessRecords` |
| `POST /workshop-catalog/workers` | operation_node_code | `RebuiltWorkerCreate` | — | `RebuiltWorkerRecord` |
| `PUT /workshop-catalog/workers/{code:path}` | operation_node_code | `RebuiltWorkerInput` | — | `RebuiltWorkerRecord` |
| `POST /workshop-catalog/processes` | operation_node_code | `RebuiltProcessCreate` | — | `RebuiltProcessRecord` |
| `PUT /workshop-catalog/processes/{code:path}` | operation_node_code | `WorkshopRecordInput` | — | `RebuiltProcessRecord` |

### [派工、冲压与质检](../backend/src/routers/workshop.py)

| 方法及路径 | 查询字段或模型 | 请求体 | 键 | 响应 |
|---|---|---|---|---|
| `GET /workshop/executions` | worker_code、balance_id、pending、cursor、page_number、limit | — | — | `DispatchExecutionList` |
| `GET /workshop/assignments/materials` | keyword、repair_only、workshop_code、cursor、page_number、limit | — | — | `DispatchMaterialList` |
| `GET /workshop/assignments/stock-options` | task_id、balance_id、process_code、after_id、limit | — | — | `SourceList` |
| `GET /workshop/repairs/stock-options` | result_no | — | — | `RepairSourceList` |
| `POST /workshop/stamp-inputs` | — | `StampInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /workshop/assignments` | — | `CreateAssignmentInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /workshop/repairs` | result_no | `CreateRepairInput` | 必填 | `WorkshopMutationEnvelope` |
| `GET /workshop/assignments/inspection-options` | execution_type、execution_no | — | — | `InspectionDestinationEnvelope` |
| `POST /quality/inspections/send-freeze` | — | `FreezeTransferInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /quality/inspections/send-main` | — | `MainInspectionInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /quality/inspections/send` | execution_type、execution_no | `InspectionSendInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /workshop/executions/result` | execution_type、execution_no | `DirectResultInput` | 必填 | `WorkshopMutationEnvelope` |
| `GET /quality/inspections` | state、before_no、page_number、limit | — | — | `InspectionList` |
| `POST /quality/inspections/receive` | inspection_no | `ReceiptInput` | 必填 | `WorkshopMutationEnvelope` |
| `GET /quality/inspections/assignments` | inspection_no、before_no、limit | — | — | `QualityAssignmentList` |
| `POST /quality/inspections/assignments` | inspection_no | `QualityAssignmentInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /quality/inspections/result` | quality_assignment_no | `QualityResultInput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /quality/result-transfers` | result_no | `ResultTransferInput` | 必填 | `WorkshopMutationEnvelope` |
| `GET /quality/results/detail` | result_no | — | — | `ResultEnvelope` |
| `POST /quality/result-transfers/receive` | move_no | `ReceiptInput` | 必填 | `WorkshopMutationEnvelope` |
| `GET /workshop/stamp-outputs` | task_id | — | — | `InspectionDestinationEnvelope` |
| `POST /workshop/stamp-outputs` | — | `StampOutput` | 必填 | `WorkshopMutationEnvelope` |
| `POST /workshop/stamp-reinspections` | result_no | `StampReinspection` | 必填 | `WorkshopMutationEnvelope` |
