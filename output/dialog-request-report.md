# 全站弹窗重复请求测试

Chrome 模拟接口验证 100 个场景。首次打开合计 55 次请求，同条件重开 2 次，分别为出库库存核对和撤回资格检查。未发现多余请求。

## 测试口径

- 使用本地前端和模拟业务数据，按组件挂载或页面内弹窗状态触发。共用确认框按用途模拟，未逐一登录实际账户点击菜单。未提交业务数据、打印或导出实物。
- 每行单独统计，首次打开前清空缓存。只计打开动作产生的接口请求，排除父列表初始化、静态资源和浏览器预检。重开列表示相同条件下再次打开的新增请求。
- 快速重开列记录是否有额外重复请求。独立弹窗延后响应并在完成前卸载重开，内嵌弹窗连续重开，领料与派检另做了延迟测试。撤回和派检单先返回结果再显示。流水详情另用列表点击、关闭、切换记录和延迟响应测试。
- 已验证刷新、授权变化、模拟提交后重新查询，失败可重试，取消等待不影响其他调用方。库存按测试样例的一个库存来源统计。

## 逐项记录

| 序号 | 场景 | 首次 | 重开 | 快速重开多余请求 | 接口或说明 |
| ---: | --- | ---: | ---: | ---: | --- |
| 1 | 新建订单 | 1 | 0 | 0 | ‘/customers’ |
| 2 | 编辑订单 | 2 | 0 | 0 | ‘/products/customer-codes’、‘/customers’ |
| 3 | 登记入库 | 1 | 0 | 0 | ‘/warehouse-stock/editions’ |
| 4 | 外购入库 | 1 | 0 | 0 | ‘/warehouse-stock/purchase-options’ |
| 5 | 排产 | 1 | 0 | 0 | ‘/operation-tasks/schedule-context’ |
| 6 | 配置工艺 | 1 | 0 | 0 | ‘/operation-tasks/process-sets’ |
| 7 | 查看结果 | 1 | 0 | 0 | ‘/quality/results/detail’ |
| 8 | 出料 | 1 | 0 | 0 | ‘/workshop/stamp-outputs’ |
| 9 | 投料 | 0 | 0 | 0 | 本地展示 |
| 10 | 派工 | 4 | 0 | 0 | ‘/operation-tasks/process-sets’、‘/workshop/assignments/stock-options’、‘/workshop-catalog/processes’、‘/workshop-catalog/workers’ |
| 11 | 委外派工 | 4 | 0 | 0 | ‘/operation-tasks/process-sets’、‘/workshop/assignments/stock-options’、‘/workshop-catalog/processes’、‘/workshop-catalog/workers’ |
| 12 | 过程返修 | 2 | 0 | 0 | ‘/workshop/repairs/stock-options’、‘/workshop-catalog/workers’ |
| 13 | 主流程返修 | 3 | 0 | 0 | ‘/workshop/repairs/stock-options’、‘/workshop-catalog/processes’、‘/workshop-catalog/workers’ |
| 14 | 录入 | 0 | 0 | 0 | 本地展示 |
| 15 | 送检 | 0 | 0 | 0 | 本地展示 |
| 16 | 返修录入 | 0 | 0 | 0 | 本地展示 |
| 17 | 复检 | 0 | 0 | 0 | 本地展示 |
| 18 | 录入质检结果 | 0 | 0 | 0 | 本地展示 |
| 19 | 主流程送检 | 0 | 0 | 0 | 本地展示 |
| 20 | 移料 | 0 | 0 | 0 | 本地展示 |
| 21 | 合格入库 | 2 | 0 | 0 | ‘/material-documents/inbound-options’、‘/warehouse-stock/bins’ |
| 22 | 报废入库 | 2 | 0 | 0 | ‘/material-documents/inbound-options’、‘/warehouse-stock/bins’ |
| 23 | 创建生产计划 | 1 | 0 | 0 | ‘/products’ |
| 24 | 编辑生产计划 | 1 | 0 | 0 | ‘/customer-orders/detail’ |
| 25 | 创建备料计划 | 0 | 0 | 0 | 本地展示 |
| 26 | 编辑备料计划 | 0 | 0 | 0 | 本地展示 |
| 27 | 销售出库 | 1 | 0 | 0 | ‘/sales-shipments/stock-options’ |
| 28 | 确认出库 | 1 | 1 | 0 | 实时核对 ‘/sales-shipments/sources’ |
| 29 | 撤回 | 1 | 1 | 0 | 实时核对 ‘/operations/reversal’ |
| 30 | 选择工艺 | 1 | 0 | 0 | ‘/products/process-sets/processes’ |
| 31 | 计划产品设计 | 1 | 0 | 0 | ‘/products/detail’ |
| 32 | 导出报表 | 1 | 0 | 0 | ‘/production-plans/reports/query’ |
| 33 | 单据查询空窗 | 0 | 0 | 0 | 本地展示 |
| 34 | 查看单据 · 生产计划 | 1 | 0 | 0 | ‘/documents/detail’ |
| 35 | 查看单据 · 备料计划 | 1 | 0 | 0 | ‘/documents/detail’ |
| 36 | 查看单据 · 派工单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 37 | 查看单据 · 返修单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 38 | 查看单据 · 加工记录 | 1 | 0 | 0 | ‘/documents/detail’ |
| 39 | 查看单据 · 送检单 | 1 | 0 | 0 | ‘/material-documents/detail’ |
| 40 | 查看单据 · 派检单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 41 | 查看单据 · 检验结果单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 42 | 查看单据 · 领料申请单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 43 | 查看单据 · 物料单据 | 1 | 0 | 0 | ‘/material-documents/detail’ |
| 44 | 查看单据 · 销售出库单 | 1 | 0 | 0 | ‘/documents/detail’ |
| 45 | 申请领料 | 1 | 0 | 0 | ‘/material-requests/task-options’ |
| 46 | 创建发料单 | 0 | 0 | 0 | 本地展示 |
| 47 | 领料申请详情 | 0 | 0 | 0 | 本地展示 |
| 48 | 派检 | 1 | 0 | 0 | ‘/workshop-catalog/workers’ |
| 49 | 派检单 | 1 | 0 | 0 | ‘/quality/inspections/assignments’ |
| 50 | 回料单 | 0 | 0 | 0 | 本地展示 |
| 51 | 冲压复检 | 0 | 0 | 0 | 本地展示 |
| 52 | 确认接收 · 仓库发料 | 0 | 0 | 0 | 本地展示 |
| 53 | 取消单据 · 仓库发料 | 0 | 0 | 0 | 本地展示 |
| 54 | 确认接收 · 工序移料 | 0 | 0 | 0 | 本地展示 |
| 55 | 取消单据 · 工序移料 | 0 | 0 | 0 | 本地展示 |
| 56 | 确认接收 · 合格入库 | 0 | 0 | 0 | 本地展示 |
| 57 | 取消单据 · 合格入库 | 0 | 0 | 0 | 本地展示 |
| 58 | 确认接收 · 报废入库 | 0 | 0 | 0 | 本地展示 |
| 59 | 取消单据 · 报废入库 | 0 | 0 | 0 | 本地展示 |
| 60 | 确认接收 · 送检 | 0 | 0 | 0 | 本地展示 |
| 61 | 取消单据 · 送检 | 0 | 0 | 0 | 本地展示 |
| 62 | 确认接收 · 回料 | 0 | 0 | 0 | 本地展示 |
| 63 | 取消单据 · 回料 | 0 | 0 | 0 | 本地展示 |
| 64 | 新增工人 | 0 | 0 | 0 | 本地展示 |
| 65 | 编辑工人 | 0 | 0 | 0 | 本地展示 |
| 66 | 新增工艺 | 0 | 0 | 0 | 本地展示 |
| 67 | 编辑工艺 | 0 | 0 | 0 | 本地展示 |
| 68 | 工艺路线详情 | 0 | 0 | 0 | 本地展示 |
| 69 | 新建路线 | 0 | 0 | 0 | 本地展示 |
| 70 | 新建版本 | 0 | 0 | 0 | 本地展示 |
| 71 | 新建版号 | 0 | 0 | 0 | 本地展示 |
| 72 | 新建客户 | 0 | 0 | 0 | 本地展示 |
| 73 | 选择检验类型 | 0 | 0 | 0 | 本地展示 |
| 74 | 选择外发工序 | 0 | 0 | 0 | 本地展示 |
| 75 | 选择入库类型 | 0 | 0 | 0 | 本地展示 |
| 76 | 创建账户 | 0 | 0 | 0 | 本地展示 |
| 77 | 编辑账户 | 0 | 0 | 0 | 本地展示 |
| 78 | 分配权限 | 0 | 0 | 0 | 本地展示 |
| 79 | 扫码提示 | 0 | 0 | 0 | 本地展示 |
| 80 | 确认-发布订单 | 0 | 0 | 0 | 本地展示 |
| 81 | 确认-取消订单 | 0 | 0 | 0 | 本地展示 |
| 82 | 确认-订单结单 | 0 | 0 | 0 | 本地展示 |
| 83 | 确认-发布产品 | 0 | 0 | 0 | 本地展示 |
| 84 | 确认-删除配件 | 0 | 0 | 0 | 本地展示 |
| 85 | 确认-发布计划 | 0 | 0 | 0 | 本地展示 |
| 86 | 确认-取消计划 | 0 | 0 | 0 | 本地展示 |
| 87 | 确认-撤回发布 | 0 | 0 | 0 | 本地展示 |
| 88 | 确认-完成计划 | 0 | 0 | 0 | 本地展示 |
| 89 | 确认-冻结 | 0 | 0 | 0 | 本地展示 |
| 90 | 确认-解冻 | 0 | 0 | 0 | 本地展示 |
| 91 | 确认-未保存修改 | 0 | 0 | 0 | 本地展示 |
| 92 | 确认-取消申请 | 0 | 0 | 0 | 本地展示 |
| 93 | 确认-停用账户 | 0 | 0 | 0 | 本地展示 |
| 94 | 确认-放弃修改 | 0 | 0 | 0 | 本地展示 |
| 95 | 选择领料任务与仓位 | 3 | 0 | 0 | ‘/warehouse-stock/bins’、‘/material-requests/task-options’、‘/material-requests/stock-options’ |
| 96 | 新增加工商 | 0 | 0 | 0 | 本地展示 |
| 97 | 编辑加工商 | 0 | 0 | 0 | 本地展示 |
| 98 | 编辑备料计划配件 | 2 | 0 | 0 | ‘/products/detail’、‘/stocking-plans/preparation-options’ |
| 99 | 确认出库（无库存查看权限） | 0 | 0 | 0 | 本地展示 |
| 100 | 操作流水详情 | 2 | 0 | 0 | /operations/detail、/operations/trace |
