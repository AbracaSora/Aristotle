# 在 IDE 验证 Aristotle

以含有 `pyproject.toml` 的 Aristotle 仓库目录为项目根目录。首次准备 Python 3.12、uv、Node.js 22、npm 和可用的 Docker 环境，执行：

```bash
uv sync --locked --python 3.12
npm --prefix code/frontend ci
docker pull pgvector/pgvector:pg17
```

**VS Code** 安装 Python 与 Python Debugger 扩展，选择项目 `.venv` 解释器，在“运行和调试”中选择 **Aristotle · 课堂验证**，按 F5。**PyCharm** 选择同一解释器，右键运行 [run_checks.py](../scripts/run_checks.py)。可在 Python 运行配置中加 `--open`，结束时自动打开离线 HTML 报告。单步调试某一条规则时，直接点 pytest 用例旁的运行/调试图标。[订正与后继解锁](integration/curriculum/test_progress.py)

| 运行方式 | 实际执行 |
|---|---|
| `uv run --locked python scripts/run_checks.py --open` | 代表性学习规则与进度测试、应用安全回归、Bandit 中高风险扫描、Vitest 单测与 TypeScript 检查、Vue 生产构建、独立 PostgreSQL 发布冒烟。 |
| `uv run --locked python scripts/run_checks.py --full --open` | 用全部后端 pytest 替换代表用例，生成后端分支覆盖 HTML，在新建的 PostgreSQL 容器中再执行全部集成用例，另以本次构建的发布产物启动预览，跑现有 Playwright 浏览器流程。安全专项中的部分用例也属于全量后端；分组数量应分别阅读。 |

完整模式首次使用前，在 `code/frontend` 运行 `npx playwright install chromium`；已安装 Chrome 的机器也可按已有 Playwright 配置设置 `PLAYWRIGHT_CHANNEL=chrome`。浏览器回归分别启动已发布课程（18021、15180）和仅有图谱（18022、15181）两套服务，需要四个端口空闲。课堂模式使用随机回环端口和独立临时 PostgreSQL 容器，可以单独运行。两种模式都关闭项目 dotenv 加载，个人资料、业务库和真实模型凭据不作为测试输入。

## 报告怎么读

每次执行都在 `.local/checks/<时间-编号>/` 生成独立报告，终端打印 `index.html` 路径。打开一组可看到逐条用例、通过/失败/跳过、耗时和原始日志。pytest、Vitest 和 Playwright 输出标准 JUnit XML，可交给 IDE 或 CI 测试查看器读取；完整模式另外提供可点击的覆盖率源码页。报告头部标明本次基准提交及工作区状态。

任一步失败，进程返回非零，报告保留失败日志。构建失败会阻止使用旧产物做部署验收。数据库容器随演练删除。部署组实测发布入口、前端引用的 JS、最新迁移、空库到首次发布、学生注册登录与退出，以及三个消费者各执行一轮空队列轮询。域名、证书、异地备份、真实模型任务和外组用户测试仍以实际环境或参与者的记录为准。

课堂上可依次展开 **学习规则、订正解锁与个人加练**、**身份、私人资料、模型调用与生产配置**、**生产模式 · PostgreSQL、页面、账号和三个 worker**。结合[用例表](integration/test_cases.md)、[三级等保对照](../docs/software/security_baseline.md)和[部署手册](../docs/software/deployment.md)解释对应的业务含义。

下图取自 12 月 9 日的一次实际执行。IDE 每次运行都会重新生成可展开的报告。

![12 月 9 日课堂模式的六组验证结果](../docs/software/quality_evidence/verification-report.png)
