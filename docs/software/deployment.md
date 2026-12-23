# Aristotle 408 部署与验收

可在发布前用独立临时 PostgreSQL 重跑当前工作区的构建、迁移、学生登录及后台进程验收。[一键验收与结果展示](../../tests/run_checks.md) · [三级等保对照](security_baseline.md)

12 月 1 日已在本机用隔离 PostgreSQL 17 + pgvector、生产模式的 API、Vue 构建产物和三个后台进程演练。正式服务器、域名及运维负责人待团队确定。本文给出单台 Linux 主机的部署步骤，以及现场验收需要保留的证据。

## 本地开发启动

在仓库根目录运行 `uv run python scripts/run_learning_space.py --host 0.0.0.0` 可供可信局域网访问。脚本等待 PostgreSQL 就绪后执行 `aristotle_backend.learning_startup`，按 Alembic 历史建表和升级，再检查应用模型所需的表名。若库已标记为最新但表缺失，启动会失败并列出缺表，避免在损坏的库中静默重建空表。

开发模式下，只有本地旧版演示图谱、开放章节成员和已发布的预设题完全匹配资源包，同时课程目录、题目快照、预设集合及标签设置均为空时，才会加锁并在一个事务中补齐目录。不会改写原学习范围、诊断轮次、账号或旧题。资源不匹配会在启动输出中说明跳过原因。正式部署、独立 API 和 worker 的迁移及发布流程保持不变。

一键启动（含 `code/start.sh`）会额外检查课程可用性。仅在 development 模式的本地开发库中，所有应用表均为空时才允许初始化内置演示资源。检查在取得课程发布锁后再次执行，账号不会自动创建。新库首次使用需注册。仅需空表时单独执行 `uv run python -m aristotle_backend.migrations`。

就绪条件是至少有一个科目和章节均已发布、没有先修要求、预设集合版本与题号列表一致且题目实际可读取的知识点。没有可用入口时，初始化事务回滚并停止本次一键启动。先核对连接指向的数据库，再由维护者检查课程发布、停用题和预设集合版本。不要清空业务库或强制导入种子。

## 模型服务配置

本地开发从[环境变量示例](../../.env.example)复制缺少的配置到根目录 `.env`。生产环境使用下文的独立配置文件。API 和后台进程共享配置，环境变量变更后都要重启。浏览器不接收服务端凭据。

| 用途 | 配置与操作 |
|---|---|
| 生成服务 | `ARISTOTLE_LLM_BASE_URL` 填兼容服务根地址。Micu 示例为 `https://www.micuapi.ai/v1`。密钥使用 `ARISTOTLE_LLM_API_KEY` 或 `ARISTOTLE_LLM_API_KEY_FILE`，非空的直接配置优先。 |
| 选择模型 | `ARISTOTLE_LLM_MODEL` 是默认值，`ARISTOTLE_LLM_MODELS` 列出同一服务下允许切换的模型。示例默认 `deepseek-v4.1-flash`，备选 `glm-5.3-flash`。助手需要原生函数调用。 |
| 管理员操作 | 在「系统管理 → 模型调用设置」选择并保存，清空选择后恢复默认值。移除已选模型时须重新选择。切换后按[模型调用契约](backend_api.md#管理台与资料删除)处理排队请求。就绪状态只代表配置可用，实际调用查看审计。 |
| PDF | 默认本地提取文本。可选 MinerU 需单独设置 `ARISTOTLE_MINERU_TOKEN`，按[接口](backend_api.md#mineru-公网适配)取得本次上传整份文件的授权。 |
| 诊断连接 | 开发启动脚本加 `--probe-models` 会用自编样本实际调用外部服务，可能计费。若仅运行回归，使用[测试入口](../../tests/run_checks.md)。 |

### 本机向量检索

语义或混合检索使用 pgvector 和独立向量服务。按[示例文件](../../.env.example)设置 `ARISTOTLE_EMBEDDING_` 系列变量。使用本机 BGE-M3 时设 `LOCAL=1`、`BASE_URL=http://127.0.0.1:11435/v1`、`MODEL=bge-m3:latest`、`DIMENSIONS=1024`，密钥留空。远程服务设 `LOCAL=0` 并配置其所需凭据。

```bash
# 需要 llama-server，必要时用 LLAMA_SERVER 指定可执行文件。
bash scripts/serve_bge.sh --download  # 首次下载约 1.16 GB 权重并校验
# 以后启动改用 bash scripts/serve_bge.sh。另开终端验证服务。
curl -fsS http://127.0.0.1:11435/health
```

更换服务地址、权重或维度后，为仍有许可的资料重新建立索引。向量化、问答和加练三种许可分别管理。验证授权和撤销的步骤见[资料检索与问答](student_backend_handoff.md#个人资料检索与问答)。

### 排查后台任务

导入、生成和小测分别由 `import_worker`、`model_jobs` 和 `final_tests` 处理。先查 `GET /api/v1/jobs/{id}` 或对应的小测回执，再按任务 ID 查看 `.local/logs/aristotle-<service>-<pid>.log`。不要把资料正文和密钥写入日志。

## 拓扑和发布准备

浏览器通过 HTTPS 访问反向代理，代理转发到回环地址上的 Uvicorn。发布应用在根路径提供构建后的 Vue，在同一域名下提供 `/api/v1` 与 `/health`。三个独立进程分别消费资料导入、模型请求和最终小测任务。PostgreSQL 使用持久卷，宿主端口绑定回环地址。

在目标机安装 Git、Docker Compose、uv、Python 3.12、Node.js 22 和 Caddy。建立专用服务账号 `aristotle`。每次将要发布的提交检出到独立目录，例如 `/opt/aristotle/releases/<提交号>`。在该目录以服务账号执行：

```bash
git rev-parse HEAD
uv sync --locked --python 3.12 --no-dev
npm --prefix code/frontend ci
npm --prefix code/frontend run build
test -s code/frontend/dist/index.html
```

部署管理员在 `/etc/aristotle/runtime.env` 配置下表的变量，限制为服务账号可读（0600）。可用 `openssl rand -hex 32` 生成数据库口令。Compose 初始化和应用连接应使用同一组凭据。升级已有卷时沿用已有口令，变更口令另行在数据库事务和配置中协调。

| 配置项 | 值及用途 |
|---|---|
| ARISTOTLE_ENV、PYTHON_DOTENV_DISABLED | 分别设为 production、1，明确运行环境 |
| ARISTOTLE_POSTGRES_DB、ARISTOTLE_POSTGRES_USER、ARISTOTLE_POSTGRES_PASSWORD、ARISTOTLE_POSTGRES_PORT | 单独的业务库、数据库角色、随机口令、回环映射端口（如 5433） |
| ARISTOTLE_DATABASE_URL | postgresql+psycopg://用户:URL编码后的口令@127.0.0.1:映射端口/数据库名 |
| ARISTOTLE_DELETION_JOURNAL | API 和三个 worker 共用的独立持久卷文件，例如 /var/lib/aristotle-privacy/deletions.sqlite3，使用支持 SQLite 文件锁的本地文件系统 |
| ARISTOTLE_CORS_ORIGINS | 正式 HTTPS 客户端源地址 |
| ARISTOTLE_INLINE_WORKER | 0，任务由独立 worker 领取 |
| ARISTOTLE_LLM_BASE_URL、ARISTOTLE_LLM_MODEL、ARISTOTLE_LLM_API_KEY | 生成服务地址、模型名和后端密钥；智能体功能验收需具备服务额度 |
| ARISTOTLE_MODEL_TIMEOUT、ARISTOTLE_MODEL_RETRIES | 普通交互默认单次 30 秒，总计 65 秒。重试默认 0，仅明确限流可重试。助手与向量时限默认跟随普通交互。 |
| ARISTOTLE_FINAL_TEST_TIMEOUT、ARISTOTLE_FINAL_TEST_BUDGET | 报告、小测、加练和订正共用，默认 120、240 秒。数据库中的[管理设置](backend_api.md#管理台与资料删除)优先。API 与工作进程须加载同一环境，改环境变量后一起重启。同步调用的代理等待时间须覆盖 65 秒预算及传输耗时。 |
| ARISTOTLE_EMBEDDING_BASE_URL、ARISTOTLE_EMBEDDING_MODEL、ARISTOTLE_EMBEDDING_API_KEY、ARISTOTLE_EMBEDDING_DIMENSIONS | 向量服务与实际维度。另设请求超时、重试与每日限额，见[配置样例](../../.env.example) |

在可信管理员 shell 中加载专用环境文件（值按 shell 兼容格式保存），并在目标发布目录执行：

```bash
set -a
. /etc/aristotle/runtime.env
set +a
docker compose -p aristotle-prod --env-file /etc/aristotle/runtime.env up -d --wait postgres
.venv/bin/python -m aristotle_backend.migrations
```

首次启用删除日志时，停止 API 和三个 worker，挂载独立卷，确认服务账号独占读写目录，再从当前已迁移的业务库执行一次 `.venv/bin/python scripts/material_deletions.py init`。该命令创建权限 0600 的文件并导入已有删除记录，遇到已存在文件会停止。生产环境要求显式配置日志路径。开发和测试环境可通过同一变量启用。

首次建表后还需要正式账号和课程内容。由数据负责人提供已授权的账号、题目版本、来源和审定记录，按[课程发布契约](backend_handoff_objects_408.md)核对后发布。已有业务库应先备份再迁移。公开演示口令会导致生产启动失败。生产环境会拒绝 demo 种子导入。

## 启动和流量切换

先将 `/opt/aristotle/current` 指到已构建并迁移的发布目录，确保服务账号可写仓库内 `.local/logs`。下面的 systemd 模板保存为 `/etc/systemd/system/aristotle@.service`。每个实例一份参数文件，例如 `/etc/aristotle/web.args` 的内容为 `ARGS=-m uvicorn aristotle_backend.release:create_app --factory --host 127.0.0.1 --port 8128`。其余三个文件分别使用表中的参数。

| 实例 | ARGS |
|---|---|
| import | -m aristotle_backend.import_worker |
| models | -m aristotle_backend.model_jobs |
| finals | -m aristotle_backend.final_tests |

```ini
[Unit]
Description=Aristotle 408 %i
After=network-online.target docker.service

[Service]
User=aristotle
WorkingDirectory=/opt/aristotle/current
EnvironmentFile=/etc/aristotle/runtime.env
EnvironmentFile=/etc/aristotle/%i.args
ExecStart=/opt/aristotle/current/.venv/bin/python $ARGS
Restart=on-failure
RestartSec=3
UMask=0077

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now aristotle@{web,import,models,finals}.service
curl --fail --silent http://127.0.0.1:8128/health
```

为已分配域名配置 DNS、80/443 和证书。在 Caddyfile 用实际域名替换下面的保留示例域名，执行 `caddy validate --config /etc/caddy/Caddyfile`，成功后重载 Caddy。

```caddy
study.example.org {
    reverse_proxy 127.0.0.1:8128
}
```

## 验收与故障恢复

| 检查 | 操作和证据 |
|---|---|
| 版本与入口 | 记下 Git 提交、构建时间、部署人。外部设备打开 HTTPS 首页，浏览器应显示新版登录页且加载的 JS/CSS 返回 200；保留截图、时间、URL。 |
| 数据和身份 | 检查健康接口的数据库和 schema revision；匿名访问知识接口应为 401。使用独立学生账号登录，读取四科，刷新并确认作答持久化。 |
| 后台任务 | 查四个 systemd 实例的状态。用自编 PDF 核对从排队到可确认；用授权片段检查真实解释及引文；提交一份最终小测并检查成绩和反馈。模型健康标记只说明配置存在。 |
| 运维观察 | 用 journalctl -u aristotle@web 或对应 worker 查询启动状态。应用脱敏日志保存在 .local/logs。对外提交截图时去掉凭据和学生数据。 |
| 备份 | 在受限目录执行下列 pg_dump。记录发布版本、备份时间及校验和，限制读取权限。迁移前先在独立库验证可恢复。 |
| 撤回发布 | 先停止流量和消费者，保留当前快照。若旧应用兼容当前结构，重新指向上一发布目录并重启服务；否则将备份恢复到独立新库，重放备份后删除记录、核对新增业务数据后再切换连接。保留原卷。 |

```bash
umask 077
docker compose -p aristotle-prod --env-file /etc/aristotle/runtime.env exec -T postgres pg_dump -U "$ARISTOTLE_POSTGRES_USER" -d "$ARISTOTLE_POSTGRES_DB" -Fc > "$backup_file"
```

`backup_file` 应指向专用备份目录中的新文件。恢复时在同版本 PostgreSQL/pgvector 中先创建独立空库，再将上面命令的 `pg_dump ...` 部分换为 `pg_restore --exit-on-error -U "$ARISTOTLE_POSTGRES_USER" -d "$restore_db"`，以 `< "$backup_file"` 输入。在开放访问前核对用户、课程、作答、反馈以及资料删除记录。项目的[恢复演练脚本](../../scripts/rehearse_postgres_restore.py)可在专用测试实例中检查关键表与删除重放。

### 资料删除与恢复

学生删除资料时，服务先将资料 ID 持久化到独立日志，再清除业务库中的资料和派生内容。独立日志只存资料 ID。日志写入失败时，接口返回 503，学生可重试。业务备份保留期间须保留对应的全部删除记录并独立备份日志。可用 SQLite 在线备份工具保存一致副本。

恢复旧业务备份时，保持流量及三个 worker 停止，挂载包含最近一次成功删除的独立日志。将 `ARISTOTLE_DATABASE_URL` 指向恢复库，执行 `.venv/bin/python scripts/material_deletions.py replay` 并核对删除结果，再开放访问。API 和三个 worker 启动时也执行相同的幂等重放。如果原日志丢失、不可读或损坏，先恢复可靠的最新日志才可启动；在旧库上重新初始化会遗漏备份后的删除。

## 12 月 1 日本地演练记录

独立 Compose 项目使用回环端口 15483 和专用数据卷，迁移至 `0003_curriculum_tests`。演练库使用自编／演示内容和随机口令。以生产模式启动应用及三个 worker，实测 Vue 首页和其实际 JS 地址均返回 200，匿名知识接口 401，测试学生登录后取得 4 个科目。本轮验证结束后退出演练应用进程。外部模型调用、目标机的 systemd、域名、HTTPS 及公网访问待正式环境复核。

正式发布后在此补录日期、目标地址、部署提交号、执行人、外部访问截图、模型任务编号及回滚版本，由另一位组员从校外或独立网络复验。

## 课程演示服务器（codex/server 分支）

在仓库根目录运行 `bash code/start.sh`。需要 Bash、uv、Node.js 22、npm、运行中的 Docker 和 Compose。优先使用 `docker compose`，也可使用独立的 `docker-compose`。若两种命令均不可用，Ubuntu 系统源可安装 `docker-compose-v2`，Docker 官方源可安装 `docker-compose-plugin`。脚本不会自动修改系统软件包。

首次运行前，若没有 .env，先复制 .env.example 为 .env。更换演示密码，为新数据库设置随机口令，并同步更新 ARISTOTLE_DATABASE_URL。已有卷沿用原凭据。模型密钥只写入后端 .env。脚本自动迁移数据库，不自动填充题库。首次使用空演示库时，先保持防火墙关闭外部访问，启动成功后按 Ctrl+C，再执行以下命令。

```bash
.venv/bin/python -m aristotle_backend.seed --demo --design-flow --resource-demo
bash code/start.sh
```

网页和 API 共用 `http://公网IP:5173`。如需其他端口，用 `PORT=8080 bash code/start.sh`。仅向演示访问者放行对应 TCP 端口，数据库保持回环绑定。明文 HTTP 仅用于临时演示，请使用虚拟资料与专用口令。不要开放 8018 或 5433。

在服务器执行 `curl -f http://127.0.0.1:5173/health`，再用外部网络访问首页。脚本在前台运行，可使用 tmux 保持会话。Ctrl+C 停止应用和三个后台任务，保留数据库。开发时用 `bash code/start.sh --local`，该模式沿用需要 Compose 插件的本地开发流程。
