# 模块边界

后端主入口加载routers/rebuilt.py中的新版接口，以及身份、账户和组织目录。schema_registry.py以同一SQLAlchemy元数据注册62张目标表；所有权由ownership.py和各模块descriptor共同声明，不恢复顶层services、repositories或models。

| 模块 | 数据和职责 |
| --- | --- |
| identity | 账户、节点/车间授权、实际检验工人绑定、会话与操作账号查询 |
| organization | 部门、组、车间、工人和工艺目录 |
| sales | 客户档案 |
| customer_orders | 订单/明细、订单锁与已交货投影窄接口 |
| engineering | 厂编、版本、版号、客编对应、BOM、节点连线、图中入库关系及内部路线版本 |
| planning | 计划/任务、派工/返修、加工/检验、三类余额、领料/交接、销售、流水和读模型 |
| department_* | 八部门生产安排入口，调用规划公开接口并固定部门归属 |

单模块HTTP通过模块公开api；跨模块由application编排，经descriptor声明的公开API/窄接口协作。应用和协作者不构造或修改其他模块ORM。planning/api.py仅导出读取能力；plan_api、task_state_api、execution_api、material_api、shipment_api与accounting_api分别承担已声明的命令及协作边界。

锁顺序和逐命令协议以根目录MODIFICATION.md及数据库重构契约为准。统一记账是数量投影的唯一生产写入者。流水保存实际数量与来源边；无旧回交、拆分派检、检查点或撤回状态机混入正常事实。

读侧先在SQL限定实际节点、工艺/检验车间、本人派检及负责仓位，再游标分页。流水只读头部摘要；余额直接读取当前投影。任务统计按唯一执行事实汇总，来源和产出先各自归并，完成量仅认合格实收入库。报表预览/导出共用数据集，页内批量补标签与进度，导出分块读取。来源追溯逐边有界展开，单据上下文只读实际关联，不把当前数量当历史数量。

工程实际路线与内部版本只有一份配置，任务不复制步骤。普通新任务重置已完成工艺，仓料/在途保留进度。三类位置不以文员定位。阶段6离线审查和运行证据边界见根目录MODIFICATION.md，原生ORM/HTTP及PostgreSQL验收待实际验证。
