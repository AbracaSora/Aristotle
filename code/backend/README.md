# Aristotle 408 后端

Python 3.12 + FastAPI + Pydantic 2 + SQLAlchemy 2.0 + PostgreSQL（psycopg 3），使用 Alembic 迁移。SQLite 保留作测试和旧库导入。依赖在仓库根目录的 `pyproject.toml` / `uv.lock` 管理。

## 启动

运行完整学生端请按[根目录说明](../../README.md#本地启动)操作。仅调试 API 时，在仓库根目录运行以下命令。先确认数据库指向开发环境，已有数据按[迁移说明](../../docs/software/postgresql_migration.md)备份。

```bash
test -f .env || cp .env.example .env
docker compose up -d --wait postgres
uv sync --locked --python 3.12
uv run python -m aristotle_backend.migrations
uv run uvicorn aristotle_backend.app:create_app --factory --host 127.0.0.1 --port 8020
```

检查 [健康状态](http://127.0.0.1:8020/health) 和 [Swagger](http://127.0.0.1:8020/docs)。单独迁移仅升级表结构，单独启动 API 不会拉起三个后台进程。课程初始化、模型配置和进程命令见[部署说明](../../docs/software/deployment.md)。

<details>
<summary>旧版演示账号和初始化命令，仅限空白演示库</summary>

需要复现旧演示时，在迁移完成后、启动 API 前运行下列命令。常规学生端自行注册，无需执行。

```bash
uv run python -m aristotle_backend.seed --demo --design-flow --resource-demo
```

演示账号为 `student1`、`student2`、`editor`，初始密码均为 `demo-password`。首次初始化前可用环境变量 `ARISTOTLE_DEMO_PASSWORD` 改变演示密码；后续改变变量不会修改已建账号。演示账号只用于本地，不用于对外试用部署。

</details>

## 开发与验证

- [接口与错误处理](../../docs/software/backend_api.md) · [后端设计和数据流](../../docs/software/backend_technical_proposal.md)
- [学生端联调](../../docs/software/student_backend_handoff.md) · [测试入口](../../tests/README.md)
- 本地默认测试使用临时 SQLite。PostgreSQL 集成测试需要专用测试库，每个用例创建独立 schema。不要使用业务库连接。
