# ZZMES

ZZMES 管理客户订单、工程版号、生产与备料计划、车间作业、质检、交接库存和销售出库。后端使用 FastAPI 和 SQLAlchemy，数据保存在 PostgreSQL，前端使用 Vue 和 Element Plus。

- [业务流程与模块职责](PROJECT_OVERVIEW.md)
- [新版数据库模型](docs/新版数据库模型.md)
- [新版业务流程](docs/新版业务流程.md)
- [数据库重构契约](docs/数据库重构契约.md)
- [历史模型讨论记录](docs/新版数据库模型讨论记录.md)
- [新版后端接口切换清单](docs/新版后端接口切换清单.md)
- [整改实施记录](MODIFICATION.md)
- [协作规范](AGENTS.md)

## 运行组合

Docker Compose 使用 PostgreSQL 18.4。新环境默认使用 `zzmes_postgres_data` 卷。已有环境在根目录本地 `.env` 设置 `ZZMES_PG_VOLUME` 为原卷名、`ZZMES_PG_EXTERNAL=true`，启动前核对卷名和 PostgreSQL 主版本，避免连接空库。

后端主入口使用新版数据模型。运行库必须使用 `database/` 基线。旧网页调用仍需适配新版路径和字段，登录、系统管理员和组织目录的入口保持原路径。

`/health`检查服务存活。`/ready`核对public中的目标表、列类型/空值/identity及必需约束、有效索引、启用触发器和函数；不匹配返回503/schema_mismatch，连接失败返回503/unreachable。它只检查部署结构及必要对象存在，不核对函数体或代替完整SQL/ORM契约与数量对账。开发预置账号由[账户种子](database/seed/base/02_development_accounts.sql)定义，生产凭据与访问来源由部署方配置。

连接池显式配置DB_POOL_SIZE=5、DB_MAX_OVERFLOW=0、DB_POOL_TIMEOUT=30秒、DB_POOL_RECYCLE=300秒。总容量按进程数×(pool_size+max_overflow)+运维余量核算，不以无限连接解决锁等待。查询/锁超时须按实际环境测量配置。本轮未启动服务或连接数据库；原生ORM/HTTP、数据库并发和性能验证尚未完成，源码切换不代表已可部署。

## 初始化开发库

由开发人员在确认目标库和备份后执行。重建会清空所选开发库。

```bash
pnpm b:reset-db
```

可使用 `pnpm b:reset-db --without-demo` 跳过示例数据。由 [导入清单](scripts/database_sql.py) 按顺序在单一事务重建表，再写入部门、账号、仓位和可选示例。数据库密码只存放于环境配置。

## 开发入口

```bash
python3 -m pip install -r backend/requirements.txt
pnpm --dir frontend install
pnpm b
pnpm f
```

`pnpm b:check` 检查模型、SQL、权限边界和主入口路由。`pnpm check` 还包括前端类型检查和生产构建。Agent 执行权限以协作规范为准。

Docker 开发环境由 [Compose 配置](docker-compose.yaml) 定义。部署入口配置见 [Render](render.yaml) 和 [Netlify](netlify.toml)。网页主题采用 StyleKit「企业简洁风」，共享展示组件位于 `frontend/src/shared`。
