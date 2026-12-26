# ZZMES

ZZMES 管理客户订单、工程版本、生产与备料计划、车间作业、质检、交接库存和销售出库。后端使用 FastAPI 和 SQLAlchemy，数据保存在 PostgreSQL，前端使用 Vue 和 Element Plus。

- [业务逻辑](docs/ZZMES%20业务逻辑.md)
- [数据库设计](docs/ZZMES%20数据库设计.md)
- [前端设计规范](docs/ZZMES%20前端设计规范.md)
- [前端开发规范](docs/ZZMES%20前端开发规范.md)
- [后端开发规范](docs/ZZMES%20后端开发规范.md)
- [测试与验收规范](docs/ZZMES%20测试与验收规范.md)
- [整改实施记录](MODIFICATION.md)
- [协作规范](AGENTS.md)

## 项目导览

工程维护产品、BOM 和流程，业务录入订单，PMC 选定明细、厂编、表面效果编号与版本后发布计划。各部门在工序任务下领料、加工、检验和交接，仓库按实收记账。销售出库由业务部开单、仓库确认。所有细节集中在下面六份手册。

| 需要解决的问题 | 阅读入口 |
|---|---|
| 第一次使用，想从产品创建走到销售出库 | [业务逻辑](docs/ZZMES%20业务逻辑.md)第 1、2、23 章。第 23 章以 Z8739-B01 为例 |
| 查不到入口、不能操作，或希望核对报表口径 | [业务逻辑](docs/ZZMES%20业务逻辑.md)第 3、21、22、24 章和权限附录 |
| 想查某张单的来源、实际库存、交货量或撤回记录 | [数据库设计](docs/ZZMES%20数据库设计.md)第 2、4、5、9 节和表名速查 |
| 新增页面、修改表格、弹窗、提示、单据打印 | [前端设计规范](docs/ZZMES%20前端设计规范.md) |
| 切换页签、展开二级行、打开弹窗时请求重复 | [前端开发规范](docs/ZZMES%20前端开发规范.md) |
| 修改接口、权限范围、记账或优化 SQL | [后端开发规范](docs/ZZMES%20后端开发规范.md)第 1 至 9 节，第 10 节查路由 |
| 安排验收、复现缺陷或对照以往性能数据 | [测试与验收规范](docs/ZZMES%20测试与验收规范.md)第 1 至 9 节为当前要求，第 10 至 12 节为历史证据 |

## 32 类规则速查

此处的序号用于按主题查找，右栏是对应手册的章节。行为要求与实现差异以各手册的说明为准。

| 类别 | 规则 | 查阅位置 |
|---|---|---|
| 业务 | 01 组织职责、02 账户权限 | 业务逻辑 02、03 和附录 A |
| 业务 | 03 流程顺序、04 状态流转、05 数量额度 | 业务逻辑 04–09、11–13、18–19、22 和附录 B |
| 业务 | 06 物料流转、07 特殊业务 | 业务逻辑 10–20、23–24，数据库设计 4 |
| 设计 | 08 视觉、09 页面职责、10 信息展示 | 前端设计规范 01–06 |
| 设计 | 11 表格、12 操作入口、13 弹窗、14 表单 | 前端设计规范 04–09、12 |
| 设计 | 15 文案提示、16 单据打印 | 前端设计规范 10–11，前端开发规范 12 |
| 请求 | 17 请求控制、18 缓存、19 失效 | 前端开发规范 03–09、11 |
| 请求 | 20 刷新、21 实时校验 | 前端开发规范 10–14，测试与验收规范 6–7 |
| 后端与数据 | 22 查询性能、23 数据模型、24 数据库职责 | 后端开发规范 2、7，数据库设计 1–3、6–17 |
| 后端与数据 | 25 事务并发、26 记账一致性 | 后端开发规范 5，数据库设计 4–5、9、17 |
| 代码与架构 | 27 编码、28 模块依赖、29 组件复用 | 前端开发规范 01–02，前端设计规范 08，后端开发规范 1–2，AGENTS 3–4 |
| 协作与质量 | 30 修改授权、31 测试验收、32 变更记录与文档同步 | AGENTS 1–5，测试与验收规范 1–9 |

## 代码入口

| 位置 | 维护范围 |
|---|---|
| [前端业务模块](frontend/src/features) · [通用组件](frontend/src/shared) | 业务页面、交互与公共展示 |
| [路由](backend/src/routers) · [应用编排](backend/src/application) · [领域规则](backend/src/domain) | 请求入口、跨模块流程和纯业务计算 |
| [模块目录](backend/src/modules) · [表所有权](backend/src/modules/ownership.py) | 工程、组织、客户、订单、身份、计划与各部门的实际实现 |
| [模型注册](backend/src/core/schema_registry.py) · [建表基线](database/schema) · [导入顺序](scripts/database/database_sql.py) | ORM、数据库结构与初始化 |
| [应用入口](frontend/src/app) · [样例](frontend/src/playground) | 路由、布局与开发环境的 /test |
| [后端入口](backend/src/main.py) · [基础设施](backend/src/core) | FastAPI、连接、权限与结构检查 |
| [检查](scripts/checks) · [重建](scripts/database) · [测试](tests/backend) | 命令、SQL 清单、权限与业务回归 |
| [迁移归档](database/migrations/archive) · [脚本归档](scripts/archive) | 历史版本专用，禁止对新库批量执行 |

## 本地环境配置

首次安装时从根目录 [.env.example](.env.example) 复制一份 `.env`，填写本地数据库密码。已有卷必须沿用原连接参数，改环境变量不会重置已有数据库密码。Compose 使用 [docker/Dockerfile](docker/Dockerfile)，从项目根目录执行 `docker compose up -d`，进入 `docker compose exec app bash` 后执行开发命令。容器内 PostgreSQL 主机为 db。

开发后端与重建脚本使用根目录 `.env`，指定 `ENV_FILE` 时优先使用该文件，进程变量优先于文件。生产后端使用单独的 `.env.production` 或进程环境，配置生产连接、允许来源与安全 Cookie。可用 `DATABASE_URL` 覆盖分项连接。不要将开发配置复制为生产凭据。

前端从根目录读取环境变量，浏览器只应使用公开 API 地址和本机演示用的 `VITE_DEV_SEED_PASSWORD`。开发演示值留空则手动登录。生产构建使用同源 /api。真实密码、连接串及本地连接笔记不要提交。

## 运行组合

Docker Compose 使用 PostgreSQL 18.4。新环境默认使用 `zzmes_postgres_data` 卷。已有环境在根目录本地 `.env` 设置 `ZZMES_PG_VOLUME` 为原卷名、`ZZMES_PG_EXTERNAL=true`，启动前核对卷名和 PostgreSQL 主版本，避免连接空库。

后端主入口使用新版数据模型。运行库必须使用 `database/` 基线。接口和响应以当前路由、Schema 和后端开发规范中的索引为准。

`/health`检查服务存活。`/ready`核对public中的目标表、列类型/空值/identity及必需约束、有效索引、启用触发器和函数；不匹配返回503/schema_mismatch，连接失败返回503/unreachable。它只检查部署结构及必要对象存在，不核对函数体或代替完整SQL/ORM契约与数量对账。开发预置账号由[账户种子](database/seed/base/02_development_accounts.sql)定义，生产凭据与访问来源由部署方配置。

连接池显式配置DB_POOL_SIZE=5、DB_MAX_OVERFLOW=0、DB_POOL_TIMEOUT=30秒、DB_POOL_RECYCLE=300秒。总容量按进程数×(pool_size+max_overflow)+运维余量核算，不以无限连接解决锁等待。查询/锁超时须按实际环境测量配置。部署前按目标环境重新验证连接、并发和性能，历史数据只作对照。

## 初始化开发库

由开发人员在确认目标库和备份后执行。重建会清空所选开发库。

```bash
pnpm b:reset-db
```

可使用 `pnpm b:reset-db --without-demo` 跳过示例数据。由 [导入清单](scripts/database/database_sql.py) 按顺序在单一事务重建表，再写入部门、账号、仓位和可选示例。数据库密码只存放于环境配置。

## 开发入口

在已启动的 Docker 环境中，分别打开两个终端，在仓库根目录运行 `docker compose exec app pnpm b` 和 `docker compose exec app pnpm f`。应用容器启动后默认等待命令。访问 [登录页](http://localhost:5173/login) 和 [后端就绪检查](http://localhost:8000/ready)。[样例页](http://localhost:5173/test) 仅在开发模式注册。

不使用容器时，先配置本机可访问的数据库主机。以下安装命令只需在依赖缺失时执行，前后端分别占用一个终端。

```bash
python3 -m pip install -r backend/requirements.txt
pnpm --dir frontend install
pnpm b
pnpm f
```

`pnpm b:check` 检查模型、SQL、权限边界和主入口路由。`pnpm check` 还包括前端类型检查和生产构建。Agent 执行权限以协作规范为准。

Docker 开发环境由 [Compose 配置](docker-compose.yaml) 定义。开发前端默认连接当前主机的 8000 端口。部署生产构建时，站点需提供 `frontend/dist` 静态文件，将 `/api/*` 去掉 `/api` 前缀后转发至后端，其他前端路由回退至 `index.html`。将 `ALLOWED_ORIGINS` 设置为实际网页来源，包含协议与非默认端口。

网页主题采用 StyleKit「企业简洁风」，共享展示组件位于 `frontend/src/shared`。
