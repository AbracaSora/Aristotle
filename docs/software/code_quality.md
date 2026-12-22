# 代码质量检查与重构

## 四科题库验收

本机默认 PostgreSQL 库备份、迁移后发布 `408-course-v1`，逐一核对 4,872 题答案、来源与组卷就绪状态，账号、资料、作答和小测记录保持一致。另用同一正式包在临时 SQLite 库经 HTTP 接口按先修顺序完成 203 张首练卷（2,436 条作答），在隔离副本完成 203 张小测卷（1,722 题）。小测由受控模型响应生成，检查配比、通过条件和状态落库。正式课程可用性与人工审题进度分开记录。

[正式题包回归](../../tests/integration/curriculum/test_bank_release.py)验证只读预览、摘要变化、换版保护、重复发布、旧卷续答与失败回滚。独立 PostgreSQL 上的发布、课程契约和迁移共 43 项通过。业务备份副本从 0009 升级到 0010 后，原有 32 张表行数一致。首次发布新增 4,872 题，再次新增 0 题。按冻结选项 ID 逐题核对答案文本，覆盖 24 章、203 点。

[集成用例 I12](../../tests/integration/test_cases.md)以知识图的点集为准。最初只有 795 道普通题，要求 4,872 道时测试失败。保留 650 道原题和首批 145 道补充题，按缺口增加数据结构 1,261 道、组成原理 791 道、操作系统 937 道、计算机网络 1,088 道。合并后按点检查四维题量与答案位置，逐一把每个维度设为最弱，验证 6+1+1+1 的重练和 3+1+1+1 的复习。检查整卷无重复、优先用未见题和按点覆盖客户端的小测参数。

本地独立 PostgreSQL 演示库从 7 个就绪点升级至 203 个，原 795 道标准题内容逐条一致，重复发布新增 0 题。另在临时 SQLite 库按先修顺序通过后端接口完成 203 张首练卷，提交 2,436 条不同题目的作答。测试程序按答案键选对，验证资格和记录。题意、答案和教学效果仍需人工评估。

## 演示题库导入开销

在同一套 795 道练习题及 9 道补充题的临时 SQLite 库，用 SQLAlchemy 执行事件计数。首次装载并发布的 SQL 次数由 8,886 降至 2,522，第二次由 5,648 降至 1,675。两次复测均未增加重复题。该计数包含课程结构、版本和题目读写。另用[原始 650 题的回归测试](../../tests/integration/test_resource_seed.py)单独统计两张题表的查询次数，改动前为 3,909，改动后首次和重复发布均不超过 12。SQLite 和 PostgreSQL 均通过。扩充至 4,872 道练习题及 9 道补充题后，同口径 SQLite 首次装载 2,562 次 SQL，重复装载 1,715 次。

## 新版学习规则的行为回归

[同分对照与完整小测](../../tests/integration/curriculum/test_demo_practice.py)使用实际演示题包，在两名学生各自的首练卷中分别将应用或分析的三道题答错。两人均为 9/12，均取得先修资格，均不能参加小测。重练各自有 4/9 题针对本人的薄弱维度。每维只有 6 题，首练使用 3 题后，重练的 4 题中包含 3 道未见题和 1 道旧题。七点通过路径单独使用受控生成响应核对，并保留 6 至 10 题的配比边界。以上对照验证程序按个人记录配题，不能推断学习效果。

## 登录失败与并发

[登录保护测试](../../tests/integration/test_login_throttle.py)以可控时钟覆盖第 900 秒的旧失败、成功清零、暂停后最后半秒和到期重试。并发发起 6 个同来源同名的错误登录，预期 4 个 401、2 个 429。另一来源或另一登录名不共用窗口。单独读取数据库核对审计内容，避免把来源地址或凭据带进审计表。

## 学习助手的出处与风险反馈

[问答集成测试](../../tests/integration/curriculum/test_tutor_agent.py)使用真实 LangGraph 和数据库读取，用脚本化的模型响应验证发送内容和调用次数。针对原文核对，比较本人、未登录、另一学生、同一学生换点、撤权和重新授权后的结果。针对答疑风险，区分本地拦截、号码隐藏、笔记空检索与已有的上游故障。断言普通单调栈问题仍可提问，脱敏保留数学上标。这组用例不评价模型的回答质量或前端呈现。

## 开发环境的分阶段练习题库

空库注册后进入 DS-basics 的用例最初得到 mastery-v3。增加独立题包后返回 mastery-v4，12 个不同题目，每维 3 题，重新进入保持同一卷。SQLite 与独立 PostgreSQL 都通过[题库测试](../../tests/integration/curriculum/test_demo_practice.py)三项，覆盖错误题包拒绝、来源与答案分布、跨三个知识点交卷和重练。测试读取冻结答案构造提交，未评价 AI 题的教学效果。

## 模型任务复核

基线 `568d219` 的报告沿用普通交互单次 30 秒，固定 95 秒回收。现在报告、出卷、加练和变式共用长任务策略，任务记录排队截止时间，后台和状态接口均可识别过期任务。见[复审 SM-111～113](code_review.md#模型任务复审)和[接口说明](backend_api.md#管理台与资料删除)。

| 本地复核 | 结果 |
|---|---|
| 完整护栏，按提交比较 | `864f423` 变更 294 行，可执行行覆盖 125/128。`f727776` 变更 380 行，覆盖 155/164，495 项通过、1 项仅 PostgreSQL 适用，核心文件最低分支覆盖 83.33%。两批重复块、模块环和阻断扫描项均为 0。 |
| 加入资料列表与重试回归后 | 独立 PostgreSQL 测试库逐例隔离 schema，441 项通过。前端 76 项通过，格式检查和生产构建通过。不同测试集有重叠。 |
| 慢请求与页面操作 | 在浏览器申请报告后刷新页面，本机模拟上游延迟 32 秒，客户端只申请一次并续查成功。下一次手动更新收到 503，旧报告仍可读。另测[管理配置、断线与续查](../../code/frontend/tests/e2e/model-policies.spec.ts)。没有使用真实学生资料重放线上请求。 |

## 合并后复验

[336ab2b](https://github.com/AbracaSora/Aristotle/commit/336ab2b1b90c868fe757a86cb49007f1007e5ba6) 的[后端检查](https://github.com/AbracaSora/Aristotle/actions/runs/50790430231)、[前端检查](https://github.com/AbracaSora/Aristotle/actions/runs/50790430006)和 [SonarCloud](https://github.com/AbracaSora/Aristotle/commit/336ab2b1b90c868fe757a86cb49007f1007e5ba6/checks)均通过。以下结果对应这个版本。新的运行结果以各次提交的工作流为准。

| 范围 | 结果 |
|---|---|
| 后端 | GitHub 护栏 472 项通过，1 项仅适用于 PostgreSQL。独立 PostgreSQL 集成测试 414 项通过，两组有重叠。 |
| 前端 | 单元测试 72 项和生产构建通过。本机 Playwright 测试覆盖常规流程 36 项、新版样例 3 项，使用临时库和受控模型。 |
| 覆盖与扫描 | 相对 `6ccb785` 的后端变更可执行行 2600/2680，覆盖率 97.01%，7 个核心文件最低分支覆盖 84.62%。静态安全扫描 6 条提示，阻断项 0。 |
| 修复 | 串行覆盖测试原先超过 300 秒。锁定 pytest-xdist 并使用 4 个进程后，远端测试用时 213 秒。显式标明资料提交按钮类型，按任务 ID 区分变式和个人加练，新增代码可靠性从 C 恢复至 A。[复审](code_review.md#可靠性与测试执行复审) |

[首次合并的本地摘要](quality_evidence/merged_checks.json)和 [74 批评审包](../../quality/backend-review.zip)对应 `6ccb785 → 59f6d9d`，最大每批 260 行。最后的[小补丁](https://github.com/AbracaSora/Aristotle/compare/59f6d9d...336ab2b)单独评审。此前的运行次数、失败和重跑条件见[原始报告](https://github.com/AbracaSora/Aristotle/blob/336ab2b1b90c868fe757a86cb49007f1007e5ba6/docs/software/code_quality.md#合并后复验)。

在根目录运行 `uv sync --locked --python 3.12`、`npm ci --prefix tools/quality --ignore-scripts` 和 `uv run --locked python scripts/check_guardrails.py --full`。复核指定差异时在最后一条命令末尾加 `--base <基线提交>`。详见[完整测试方法](../../tests/run_checks.md)和[评审记录](code_review.md)。

## 模型与检索验证

- 助手检索初次完整检查发现两处圈复杂度为 12，另有一处可能将空知识点传给检索。拆出向量维度匹配和候选筛选后，`scores` 降至 9、`merge_hits` 降至 7，限值仍为 10。入口在读取数据库前拒绝空范围，并用独立测试验证。

- [助手检索测试](../../tests/integration/curriculum/test_tutor_retrieval.py)覆盖跨学生、范围、外发许可、调用中撤权、索引变化和服务故障。本机 BGE-M3（1,024 维）与 PostgreSQL/pgvector 实测使用三篇自编笔记和真实 LangGraph 执行，聊天模型按脚本选择工具。LIFO 和 round robin 经术语扩展分别命中栈和调度。三条自然语言改述分别命中栈、调度、缓存。天气、二分法、TCP 拥塞控制均未引用笔记。初版后两条改述多引了栈。修复后仅排序首位可凭语义入选，纯语义候选余弦相似度至少 0.55，关键词候选命中比例至少 0.5，单次最多三段。数值仅用于助手选取出处，八个样例不能代表总体准确率。

- [Micu 实测](quality_evidence/micu_models.json)使用自编材料。默认模型 `deepseek-v4.1-flash` 验证了答疑、出题、提示、报告、资料解释和标注。候选 `glm-5.3-flash` 仅验证[管理员切换](quality_evidence/micu_selector.png)后的工具答疑。题目等价性和学习效果仍需独立评估。
- [本机 BGE-M3 对照](quality_evidence/local_bge.json)验证检索和授权隔离。一次查询中队列笔记排在栈和树之前，不能据此推断整体检索精度。[早期 PDF 对照](https://github.com/AbracaSora/Aristotle/blob/336ab2b1b90c868fe757a86cb49007f1007e5ba6/docs/software/pdf_retrieval_check.md)保留抽取与在线解析差异。
- [助手工具轨迹](quality_evidence/tutor_agent.json)、[题目上下文](quality_evidence/tutor_context.json)、[业务流程回放](quality_evidence/backend_lifecycle_verification.json)和[联调样例](quality_evidence/learning_integration.json)分别记录不同阶段的验证。浏览器回归不代替真实模型评测。
- [发布前核对](student_backend_handoff.md#如何验证新版)需要分开检查题库就绪情况和数据库迁移。内置 203 个点均保留旧版，隔离样例只配置 `DS-basics`。

## 扫描与重构证据

[本组提交的扫描截图和重构对照](#扫描报告截图) · [后端五项重点重构](#4-五项重点重构) · [代码评审](code_review.md)

以下报告按扫描时的代码版本保留，历史缺口及测试数量以当时为准。当前版本结果见[合并后复验](#合并后复验)。

## 1. 课程任务与范围

依据课程 [part3develop.md 的第 9 周实践任务](https://github.com/bettermorn/IntelligentSWEPractice/blob/main/courseware/pages/part3develop.md)、[CodeQualitySkill](https://github.com/bettermorn/ACMWDevHubPPT/blob/master/Methodology/CodeQualitySkill.md) 和 [CodeReviewTemplate](https://github.com/bettermorn/ACMWDevHubPPT/blob/master/Methodology/CodeReviewTemplate.md)。用户提供的 `/courseware/171`、`172` 页面读取为 404，因此核对了课程仓库中的原始课件，未据失效页面臆造任务。

| 课程要求 | 本次交付 |
| --- | --- |
| 至少一种静态分析工具 | Pylint 4.1.4；配套 Ruff、Radon、Bandit、jscpd、pip-audit |
| Bug / Code Smell / 圈复杂度 / 重复率 | 下表与原始 JSON；区分扫描诊断、确认缺陷和误报 |
| Top5，先测试后重构 | 重构前全量 109 项通过；五项高风险复杂流程的原函数、后函数、diff、回归证据 |
| 重构后复扫 | 相同源码范围、相同 Pylint 版本和 jscpd 参数；包含新增辅助函数 |
| 扫描报告截图 | 下方应用内浏览器实拍图，非绘制或模拟的 SonarQube 界面 |
| 代码评审 | [code_review.md](code_review.md)，标明 AI 自审、未关闭项和待人工确认事项 |

源码扫描范围：`code/backend/aristotle_backend`、`code/core_engine/aristotle_core`，包括迁移和种子工具；不把测试、前端或生成的 OpenAPI 算入后端圈复杂度。测试覆盖率范围相同。SQL、Vue、依赖漏洞和人工业务判断不是 Pylint 的替代指标。

## 2. 基线与方法

先保存重构前工作区副本及 [源码 SHA256 清单](quality_evidence/before/source_manifest.json)，再运行原有测试和扫描。本次基线已经包含此前尚未提交的 408 后端开发，**不是将 `git HEAD` 当作重构前全部源码**。五个原函数另保存为文本，保证进入仓库的交付包含可查看的重构前代码。

初扫使用 Pylint 3.3.9，依赖审计发现其已知漏洞后升级为 4.1.4，**重新扫描保留的原始源码**，用 4.1.4 的前后结果比较；初扫另存 `before/pylint-3.3.9-initial.json`，不混入比较。Pylint 的动态类型诊断在两版工具间也不同，不能把这部分变化计作修复收益。jscpd 固定为 5.4.3，`python / min-lines=6 / min-tokens=50`；没有为通过扫描关闭规则、忽略新文件或删除测试。

## 3. 扫描结果

| 指标 | 重构前 | 重构后 | 判读 |
| --- | ---: | ---: | --- |
| Pylint Error / Fatal | 1 | 0 | 原 `model_fields` 迭代被静态分析误判；改成显式公开字段白名单，不等于修复了一个运行时 Bug |
| Pylint C / R / W 诊断 | 532 | 554 | 结构类 R 从 103 降至 93；新增模块使文档/命名等 C 增至 436，W 为 25。告警总数并未下降 |
| 最大圈复杂度 | 87 | 26 | 全部扫描块，不只统计五个入口 |
| Radon 分析块平均圈复杂度 | 4.33 | 3.98 | 含类等 Radon 报告块；不冒充函数的平均复杂度 |
| 重复率 | 0.392% | 0.371% | 重复块仍为 3 块、28 行；比例降低主要因为源码分母增加 |
| 综合覆盖率（含分支） | 85.28% | 85.69% | pytest-cov，不是纯分支覆盖率 |
| 分支覆盖率 | 71.73% | 72.18% | 全后端仍未达到 80%；核心流程需继续逐文件评审 |
| Bandit 告警 | 5 | 3 | 去掉吞异常和动态 SQL 拼接；3 项保留判读见评审文档 |
| 审计当时的依赖已知漏洞 | 2 | 0 | 升级 Pylint 与 opentelemetry-api；不代表没有未知漏洞 |
| 后端测试 | 109 通过 / 1 跳过 | 121 通过 / 1 跳过 | 跳过的是 PostgreSQL 专用用例，不计为通过 |

完整数据：[前置扫描](quality_evidence/before/pylint.json)、[后置扫描](quality_evidence/after/pylint.json)、[全部诊断 CSV](quality_evidence/after/findings.csv)、[机器可读对比](quality_evidence/comparison.json)、[HTML 报告](quality_evidence/report.html)、[最终测试日志](quality_evidence/after/tests.txt)。

### 扫描报告截图

截图来自应用内浏览器打开本地报告，报告数值直接读取原始扫描 JSON。报告生成器、HTML、原始输出与截图一并保存。Chrome 独立 headless 启动受本机会话限制，故实际采用应用内浏览器截图。

![真实扫描报告及重构前后对比](quality_evidence/scan-report.jpg)

## 4. 五项重点重构

按复杂度、调用频率、学生状态正确性与外部调用风险选择。它们是本次优先处理的五项，不声称是全库仅有的五个问题。每项都先使用已有保护测试通过基线，再进行重构并复跑；发现新增行为缺陷时另补先失败的回归用例。

| 项目 | 原因与重构 | CC 前 → 后 | 测试保护与源码证据 |
| --- | --- | --- | --- |
| Q01 课程发布 | 原函数混合层级、图、版本、题目校验与持久化；拆为 `curriculum_publication` 中独立校验与写入步骤，先校验全体后写入。PG 首次发布使用事务 advisory lock，避免配置行尚不存在时失去串行化 | 87 → 7 | `test_publication_rejects_invalid_content`、不可变题目/预设版本、活动小测不能换预设；[前后 diff](quality_evidence/publish_curriculum.diff) |
| Q02 进度计算 | 原函数加载用户全部 Attempt 和小测试卷，再按知识点重复筛选。按 question_key 聚合作答计数/正确数/时间，仅查询小测摘要列；拆开状态与先修解锁计算 | 34 → 3 | 错答也计完成、重复作答不增加完成题数、多个/空题先修、新版本不继承旧小测通过；[前后 diff](quality_evidence/progress_views.diff) |
| Q03 推荐编排 | 将诊断准入、近期错误与复习截止、应用需求和活动选择分离；保持 FR-5.3 原规则含义 | 36 → 8 | `test_design_flow.py` 全流程及 `test_policy.py` 规则测试；[前后 diff](quality_evidence/create_recommendation.diff) |
| Q04 语义检索 | 分离有效索引筛选、向量评分、混合排序和外传授权；模型调用后仍重新验证资料权限/hash，防止撤销后恢复私人资料 | 31 → 7 | 跨用户隔离、未授权不外传、模型更换、检索中撤销、无索引不伪装成关键词；[前后 diff](quality_evidence/semantic_search.diff) |
| Q05 模型调用 | 拆分配置生效、预留配额、响应信封、用量校验、有限响应读取及重试；错误落入持久化调用记录 | 26 → 7 | 重试/配额/异常格式用例；新配置、直接禁用、上海日期用例先失败后通过；[前后 diff](quality_evidence/request_model.diff) |

上述 CC 只描述被列函数；辅助函数和其他历史模块仍有超过 10 的函数，全部包含于 [后置 Radon 报告](quality_evidence/after/complexity.json)。不能通过把判断搬进辅助函数就宣称整个模块达标。

## 5. 与重构分开记录的功能修复

- **真实调用配置**：管理员 timeout/retries/total budget/标注日限额实际进入适配器，禁用开关在底层也生效。配额按 Asia/Shanghai 自然日统计，个人默认 100 次、标注全局默认 200 次，重试预留调用次数。未知 Token 继续保持未知。
- **标注输入**：加入知识点 ID、六类认知规则及独立规则版本；候选仍需人工审核，不允许模型直接发布或写学生能力结论。
- **PDF 文本导入**：真实字节抽取、页码保存、20 MB / 100 页边界、加密/无文本/损坏拒绝；不是 OCR。知识关联由可解释的名称匹配给出候选，必须学生确认。
- **小测反馈**：历史读取/模型错误有安全日志，失败保留规则建议和错误码；并发领取一次，中断反馈转 fallback，不自动重放可能已收费的请求；成绩先提交，反馈失败不能撤销判分。
- **模式与隐私**：公开题目使用明确字段白名单；数据库迁移检查使用 SQLAlchemy Table 查询；公开响应不带供应商密钥。

失败优先证据：[配置/禁用/日界线 3 项失败](quality_evidence/before/regressions.txt)、[原 PDF 占位导致 4 项失败](quality_evidence/before/pdf-regressions.txt)。修复后进入最终 121 项通过集合。新增反馈防重、PDF限制、排队过期和PDF异步返回测试也在最终日志内；后二者先失败证据见 `quality_evidence/remaining-regressions-before.txt`。

## 6. 复现与 CI

在仓库根目录执行，依赖版本以 `uv.lock` 和 `tools/quality/package-lock.json` 为准：

```bash
UV_CACHE_DIR=.local/uv-cache uv sync --locked --python 3.12
npm ci --prefix tools/quality --ignore-scripts --no-audit --no-fund
uv run python scripts/scan_quality.py --output .local/quality-current
uv run pip-audit --local --skip-editable -f json -o .local/quality-current/dependencies.json
uv run pytest -q --cov=aristotle_backend --cov=aristotle_core --cov-branch --cov-report=json:.local/quality-current/coverage.json --cov-report=term
uv run ruff check code/backend code/core_engine tests scripts
uv run ruff format --check code/backend code/core_engine tests scripts
```

`render_quality_report.py --date YYYY-MM-DD` 使用交付目录已有的 before/after JSON 生成表格与源码 diff。独立 Chrome 可启动的环境可运行 `node tools/quality/capture-report.cjs` 再次截图。不要覆盖原基线来制造更好看的对比。

CI 已加入扫描、依赖审计、综合覆盖率 80% 检查与报告 artifact；这不是 CodeQualitySkill 全部严格门槛的实现。此次未推送，**不能据配置文件声称远程 CI 已通过**。本地 Ruff、格式、编译检查通过；前端 20 项测试及生产构建通过，仍有包体积警告。

## 7. 数据库与未关闭事项

原项目已使用 PostgreSQL/pgvector，本次新增的是 `0003_curriculum_tests`，不是再次从零切换数据库。SQLite 路径的迁移、回滚保留数据和契约测试已通过；本轮 Docker daemon 不可连接，不能把 PostgreSQL 专用跳过项或历史 0002 验证算成本次通过。

数据库启动后执行 `uv run python scripts/verify_backend_upgrade.py`：先在独立测试数据库的随机 schema 中验证，全部通过后才迁移业务库，并逐表核对旧数据行数；不导入示例题、不重建业务库。成功后会生成 `postgresql-tests.txt` 与 `business-migration.json`。当前没有这两份成功证据。

| 未关闭项 | 状态与验收条件 |
| --- | --- |
| PostgreSQL 0003 迁移、真实并发/pgvector | 待本机服务可用后执行隔离测试与业务行数核对 |
| 严格复杂度、文件/函数长度、参数数与重复块门槛 | 未全部达到；按 code_review.md 的 SM-06/07 跟踪，不关闭规则绕过 |
| 核心分支覆盖率、类型分析、性能容量 | 综合覆盖率不能替代；需针对核心文件的缺失分支和性能样本继续验证 |
| 模型排队在内的 65 秒任务预算、PDF 接收后 2 秒状态返回及资源隔离 | 已加入排队在内的任务期限与先返回 queued 再抽取；网络流式阻塞、抽取性能与资源隔离要求仍缺运行验收，见 SM-08/09 |
| 内容与教育效果 | 408 演示资源仍须人工审核；100 题双评审、真实模型质量与教学效果没有据此自动验收 |
| 人工代码评审 | AI 已自审；真实评审者及评审时间未填写，不虚构组员意见 |

本报告可用于课堂检查真实代码质量和改进过程，不能作为正式发布已验收的证明。


---

# Aristotle 408 代码质量报告

2026-11-25 · 第 9 周开发实践

本次扫描覆盖后端 API、数据库迁移和学习规则引擎，共 24 个 Python 文件。按基线圈复杂度从高到低选择五个函数，先为它们补回归测试，再修改实现。前端另行运行类型检查、测试和生产构建。[课程任务](https://github.com/bettermorn/IntelligentSWEPractice/blob/HEAD/courseware/pages/part3develop.md#第9周实践任务) · [测试与扫描基线](https://github.com/AbracaSora/Aristotle/commit/5dcf79e) · [五项重构的代码差异](https://github.com/AbracaSora/Aristotle/commit/835374c)

## 两次扫描结果

| 指标 | 重构前 | 重构后 |
| --- | ---: | ---: |
| Bug 候选告警（Pylint E/F） | 101 | 101 |
| Code Smell（已启用的 Pylint R 类规则） | 29 | 24 |
| 函数最高圈复杂度 | 36 | 24 |
| 函数平均圈复杂度 | 5.17 | 4.86 |
| 圈复杂度大于 20 的函数 | 10 | 5 |
| 函数数（含方法和嵌套函数） | 180 | 190 |
| 重复代码行数及重复率 | 24 行，0.45% | 24 行，0.45% |

两次均使用 Python 3.12、Pylint 3.3.8 和 Radon 6.0.1。Pylint 统计重复代码、分支过多、局部变量过多、语句过多和嵌套过深五类坏味道。Radon 对每个函数单独计分，提取出的辅助函数也计入均值。[扫描配置](../../pyproject.toml) · [统计脚本](../../scripts/scan_course_quality.py)

**101 条 Bug 候选告警的复核。** 其中 98 条来自 Alembic 迁移代理的 14 个不同成员。核对已安装版本后，13 个成员可直接访问，另一个成员 `context.config` 在迁移上下文中可访问。另有 3 条指向 SQLAlchemy 的 `func.count`，在 SQLite 上实际执行 `select(func.count())` 返回了 1。本次在这些告警中确认的运行缺陷为 0。原始告警全部保留，便于检查者复核。

## 扫描报告截图

两图均为浏览器直接打开扫描器输出文本后的截图。文本版还包含每条 Pylint 告警的位置和原因。

**重构前** · [完整输出](quality/before.txt)

![重构前扫描摘要，最高圈复杂度 36，29 条代码坏味道](quality/before.png)

**重构后** · [完整输出](quality/after.txt)

![重构后扫描摘要，最高圈复杂度 24，24 条代码坏味道](quality/after.png)

## 五处重构前后对照

| 函数 | 复杂度 | 原实现 | 本次修改与验证 |
| --- | ---: | --- | --- |
| `workflow.create_recommendation` | 36 → 14 | 在同一函数内检查诊断资格、选择认知层级、回溯错题并创建任务。 | 拆出三项业务判断。已完成先修、理解证据充足时，显式请求理解题仍返回 3 道理解题。 |
| `retrieval.semantic_search` | 31 → 16 | 向量打分、授权复查和混合排序写在同一段流程中。 | 分离向量计算和结果排序。模型请求期间撤回授权的私人资料会从返回结果中消失。 |
| `providers.request_model` | 26 → 14 | 在重试循环内同时判断 HTTP 状态、解析响应、提取用量和记录结果。 | 提取响应校验，保留失败记账。允许重试一次时，连续 429 记录两次调用，403 只记录一次。 |
| `resource_seed.import_resource_demo` | 26 → 9 | 在一次长循环中写入题目、资料和章节，多次过滤知识点。 | 分开导入知识点内容和发布章节，按学科、章节预分组。第二个知识点缺题时，已处理的图和第一道题均回滚。 |
| `policy.recommend` | 26 → 14 | 给每个候选知识点排序时反复遍历题库和作答，同分时再查拓扑位置。 | 先按知识点和层级归集库存，再一次汇总最近作答时间。验证乱序重练记录下，未练题优先、已练题按最近练习时间升序排列。 |

逐项评审意见、对应测试和仍需关注的代码见[代码评审记录](code_review.md)。

## 回归结果与复现

| 检查 | 结果 |
| --- | --- |
| 原版后端测试 | 78 通过，1 项 PostgreSQL 专用测试在本地 SQLite 环境跳过 |
| 新增回归测试 | 6 个用例在重构前全部通过，重构后再次通过 |
| 重构后后端测试 | 本地 84 通过，1 项 PostgreSQL 专用测试跳过 |
| Ruff 检查与格式 | 均通过，检查 39 个 Python 文件的格式 |
| 前端类型、测试与构建 | 20 个测试通过，生产构建成功。Vite 提示主代码包超过 500 kB |
| PostgreSQL / pgvector | GitHub Actions 使用 PostgreSQL 17 和 pgvector 运行后端集成测试，检查通过。[运行记录](https://github.com/AbracaSora/Aristotle/actions/runs/45630380174) |

在仓库根目录执行下列命令。使用 `5dcf79e` 可复现重构前的业务代码，使用 `835374c` 可复现重构后。两个提交使用相同的扫描脚本和规则。

```sh
uv run --locked --python 3.12 --with pylint==3.3.8 --with radon==6.0.1 python scripts/scan_course_quality.py
uv run --locked pytest -q
uv run --locked ruff check code/backend code/core_engine tests scripts
uv run --locked ruff format --check code/backend code/core_engine tests scripts
```

<details>
<summary>历次前端、后端与课程验收记录</summary>

## 12 月 16 日学习记录页面回归

FE-1216-HISTORY-02。构建、格式检查、65 项单元测试、9 项 PC 回归和完整护栏通过。验证首屏入口可见、跳转后标题聚焦、记录可见、展开前答案隐藏。PC 示例数据检查覆盖 1280、1440、1920 像素窗口宽度。报告见 `.local/history-ui/jump/guardrails.json`，未测量前端新增行覆盖率。

FE-1216-HISTORY-01。前端构建、变更文件格式检查、65 项单元测试和 9 项 PC Chromium 隔离库回归通过。覆盖章节展开与收起、画像生成、键盘回顾作答、打开和取消反馈、返回地图。另用示例数据检查空状态和 1280、1440、1920 像素宽度的对齐与横向溢出。完整护栏通过，报告位于 `.local/history-ui/full/guardrails.json`。护栏中的 Python 差异行数为 0，未测量本次前端新增行覆盖率。

## 12 月 16 日前端学习流程清理回归

FE-1216-FLOW-01。前端生产构建、63 项单元测试、格式检查通过。PC Chromium 隔离库两组回归分别通过 20 和 8 项，统一草稿判定后重跑交卷和重练恢复两项通过。预设题重练从首题开始，小测仍能恢复至第 2 题并保留原答案。检查生产源码的挂载点和请求路径，防止旧入口回流。仓库完整护栏通过，304 项通过、1 项跳过。日志位于本机 `.local/closure-clean/`，没有使用真实模型验证。

## 12 月 16 日知识点简介回归

FE-1216-INTRO-01。构建、格式检查、58 项单元测试、20 项 PC 浏览器回归及完整护栏通过。四科 203 个知识点均匹配到独立非空导读。验证简介页返回不创建任务，确认练习后仅创建一次，继续学习及小测直达不受影响。使用隔离测试库。记录位于本机 `.local/lesson-intro/`。

## 12 月 16 日小测作答体验回归

FE-1216-PAPER-09。前端生产构建、57 项单元测试、9 项 PC Chromium 测试和格式检查通过。仓库完整护栏通过，304 项通过、1 项跳过。首次构建发现旧入口缺账号参数，已补齐。浏览器首轮有一条断言未匹配全角空格，改为核对完整选项后全组通过。验证生成与重试、地图返回和刷新恢复、题号跳转、补答、交卷取消与确认、草稿清理和正误答案对照。使用隔离库和受控响应，未验证真实模型与跨设备同步。日志在本机 `.local/ux-three/`。

## 12 月 16 日新增小测入口回归

FE-1216-PAPER-08。前端构建、54 项单元测试、8 项 PC Chromium 测试、格式检查和完整护栏通过。护栏测试 304 项通过、1 项跳过。隔离环境中可正常新增时未复现误跳，已验证无法新增时保留新增选项并拦截进入，模拟旧卷回执时不读取旧卷，重试获得新卷后显示首题。未调用真实模型。日志位于本机 `.local/paper-create/`。

## 12 月 16 日小测编号与生成流程回归

FE-1216-PAPER-07。54 项单元测试、18 项 PC Chromium 回归、生产构建、格式检查和完整护栏通过。验证前三次失败时第四卷显示为第一卷、选中不出卷、进入后加载、失败重试与自动展示第一题。预览使用模拟响应，未验证真实模型可用性。日志和截图位于本机 `.local/paper-new/`。

## 12 月 16 日地图直达小测回归

FE-1216-PAPER-06。54 项单元测试、17 项 PC Chromium 回归、格式检查、生产构建和完整护栏通过。验证下拉框排除生成失败卷、无卷时禁用、作答卷和已提交卷直达、两种返回方式及跳转期间未创建任务。模拟多卷预览首次选中未解锁节点，修正预览数据准备后通过。记录位于本机 `.local/map-paper/`。

## 12 月 16 日小测作答布局与提示入口回归

FE-1216-PAPER-05。54 项单元测试、10 项 PC Chromium 回归、生产构建、格式检查与完整护栏通过。已验证小测作答时无提示入口、无结果卡片，预设练习仍可获取提示，交卷后可查看解析。隔离测试数据的桌面截图及日志位于本机 `.local/paper-flat/`。

## 12 月 16 日最终小测逐题作答回归

FE-1216-PAPER-04。54 项前端单元测试、5 项 PC Chromium 回归、生产构建、格式检查和完整护栏通过。已验证单题显示、浏览器后退后恢复题号、前后翻题改选、跳题补答、提交前无交卷请求及最终一次提交五个答案。隔离数据截图与日志见本机 `.local/paper-step/`。

## 12 月 16 日独立小测页回归

FE-1216-PAPER-03。调整模拟渲染节点样式支持和浏览器事件注册时机后，54 项单元测试通过。开发版切换旧卷用例曾超时，保留 page.log 和 page-results。构建后 5 项 PC Chromium 回归均通过，包括浏览器后退、恢复作答、整卷提交、查看解析和切卷。格式检查与完整护栏通过。测试日志和 1440 × 900 预览位于本机 `.local/paper-check/`。

## 12 月 16 日历史失败卷过滤回归

FE-1216-PAPER-02。54 项单元测试、5 项桌面 Chromium 测试、格式检查、生产构建与完整护栏通过。模拟历史全失败、混合状态分页、本次生成失败后重试，未调用真实模型。日志见本机 `.local/paper-check/hidden*.log`。

## 12 月 16 日历史试卷回归

FE-1216-PAPER-01。修复前同一超时提示无法标识当前卷。修复后 5 项 PC 端 Chromium 用例、54 项前端单元测试、格式检查与生产构建通过。重试出卷采用模拟响应，未验证真实模型。默认护栏因未运行覆盖率失败，完整护栏通过。日志位于本机 `.local/paper-check/`。

## 12 月 16 日结果卡片布局回归

FE-1216-ROUND-03。54 项单元测试、24 项 PC 端 Chromium 测试、格式检查和生产构建通过。另在 1440 × 900 的桌面视口验证可生成小测和模拟生成中两种状态，卡片高度均为 780 像素。默认护栏因未运行覆盖率返回失败，完整护栏通过。截图和日志位于本机 `.local/round-layout/`。

## 12 月 16 日练习结果单卡回归

FE-1216-ROUND-02。54 项单元测试、24 项 PC 端 Chromium 测试、格式检查及生产构建通过。另使用桌面演示课程验证答错两题时只显示待复习数量，点击「前往最终小测」能聚焦小测标题。默认护栏因未运行覆盖率返回失败，完整护栏通过。截图与日志保存在本机 `.local/unified-result/`。

## 12 月 16 日本轮结果展示回归

FE-1216-ROUND-01。54 项单元测试、24 项 PC 端 Chromium 测试、格式检查和生产构建通过。首轮历史试卷测试有两项换题超时，改为等待下一题可提交并识别实际的结果按钮，复跑全部通过。验证续答、最后一题反馈、查看结果和重新练习时的展示边界。未执行手机或窄屏检查。默认护栏未运行覆盖率而失败，完整护栏通过。日志位于本机 `.local/round-only/`。

## 12 月 16 日本题助手气泡对话回归

FE-1216-CHAT-01。54 项单元测试、28 项 Chromium 测试、格式检查和生产构建通过。测试覆盖四个预设、保留手写草稿、原题上下文、换题清空和本题解析。390 像素模拟视口中，抽屉完全打开后连续展示 7 轮本地解析，最新回复可见且输入框位置保持不变。远程生成使用测试替身，未评估真实模型效果。默认护栏未运行覆盖率而返回失败，完整护栏通过。报告与截图在本机 `.local/tutor-chat/`。

## 12 月 16 日扁平答题页回归

FE-1216-PRACTICE-02。54 项单元测试、28 项 Chromium 测试、格式检查与生产构建通过。使用演示课程在 1366、390、320 像素宽度检查未选、选中及答错状态，未观察到横向溢出。默认护栏未运行覆盖率，返回失败，完整护栏通过。日志、截图与报告位于本机 `.local/flat-quiz/`。

## 12 月 16 日答题页回归

FE-1216-PRACTICE-01。54 项前端单元测试、28 项 Chromium 测试、格式检查和生产构建通过。覆盖桌面换题按钮位置、提示与解析切换、答错选项对照、窄屏反馈可见性、断网重试与历史试卷。另以演示课程在 1366、390 和 320 像素宽度检查布局。完整护栏通过，最后一次前端反馈定位调整后复查默认护栏，因未执行覆盖率检查返回失败。日志和截图保存在本机 `.local/practice-focus/`。

## 12 月 16 日前端可靠性与先修标签回归

FE-1216-RELIABILITY-01。SonarQube 26.12 同范围复扫，可靠性从 D 恢复为 A，地图边界 2 条 S2871 和字体 3 条 S4649 均已消除。全量 Bug 告警为 0，原有 21 条代码异味未变。Vitest 综合覆盖率为 38.3%，不包含浏览器覆盖率。临时实例首次分析没有门禁条件，不能判断新增代码门禁。对比报告见本机 `.local/fe-reliability/report.md`。

54 项单元测试、27 项 Chromium 测试、生产构建和格式检查通过。新增用例在修复前复现标签跳转缺少高亮，修复后验证焦点、唯一高亮和恢复。另对比 14,641 组端点，新旧去重键全部相同。

## 12 月 16 日前端格式与分块回归

FE-1216-FORMAT-01。Prettier 格式检查、前端 Python 脚本的 Ruff 格式检查、54 项单元测试、26 项 Chromium 端到端测试和生产构建均通过。默认护栏因未运行覆盖率检查返回失败，补跑 `--full` 后通过。完整报告位于本机 `.local/frontend-format/full/guardrails.json`。

## 12 月 16 日学习地图引导回归

UX-1216-GUIDE-09 旗帜定位。54 项前端单元测试、26 项 Chromium 测试和生产构建通过。隔离课程中点击旗帜，采样确认目标卡片仅高亮一次并恢复原色。另验证重复点击、减少动态效果及 390 px 模拟视口的详情标题。默认护栏未运行覆盖率，完整护栏通过。报告与截图保存在本机 `.local/flag-flash/`。

UX-1216-GUIDE-08 解锁定位。54 项前端单元测试、26 项 Chromium 测试和生产构建通过。验证了同章重复点击、跨章定位、手机模拟视口抽屉关闭、减少动态效果和普通定位。隔离课程的浏览器采样记录到一次高亮，目标卡片恢复原色。默认检查未采集覆盖率，完整护栏通过。报告和截图位于本机 `.local/unlock-flash/`。

UX-1216-GUIDE-07 先修标签。54 项前端单元测试及生产构建通过。首轮 Chromium 测试有 1 项同时匹配标题及正在收起的同名标签，限定到标题后 24 项通过。另在隔离课程中模拟 2/3 进度，检查桌面及 390 px 视口的标签、折叠与键盘操作。默认护栏未采集覆盖率，完整护栏通过。报告、首次失败记录及截图位于本机 `.local/map-tags/`。

UX-1216-GUIDE-06 学习卡片。53 项前端单元测试、24 项 Chromium 测试和生产构建通过。增加解锁后先修链接的展开和收起断言后，重跑课程进度用例通过。另在隔离测试库模拟已答 2/3 的状态，核对桌面地图、列表和 390 px 手机视口，验证键盘切换及单项展开。默认护栏未运行覆盖率，完整护栏通过。报告及截图保存在本机 `.local/map-cards/`。

UX-1216-GUIDE-05 后续调整。移除未完成练习的门槛提示后，53 项前端单元测试、24 项 Chromium 回归及生产构建通过。另用模拟进度核对「抽象数据类型与基本操作」已答 2/3 的卡片，保留答对数、继续学习与先修入口。默认护栏未采集覆盖率，完整护栏通过。记录保存在本机 `.local/map-hint/`。

对应 UX-1216-GUIDE-01 至 04。前端单元测试 52 项及生产构建通过。Chromium 回归首轮 23 项通过，1 项发现无简介时展开内容为空。增加进度断言后，第二轮发现复用的展开区显示旧提示。修复后 24 项通过，覆盖首次引导、跨章定位不下发任务、订正后解锁、手机续答、桌面等高与高分屏地图缓存。失败输出保留在本机 `.local/map-guidance/e2e-first.log` 和 `e2e-second.log`。

四科演示在隔离 SQLite 库使用新账号和受控小测试卷。1366 × 768 视口的章节总览及知识点页面均无纵向溢出。预设题最近答对 1/3 且小测通过，地图同时显示已掌握与再订正 1 题。全部订正后原点可复习，已开放的后继点获得推荐。820 × 1180 为 Chromium 模拟视口，未验证 iPad 真机、线上模型或跨设备同步。

默认护栏因 `coverage=not_run` 返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。该数值仅覆盖 Python，未测量 Vue 行覆盖率。完整报告在本机 `.local/map-guidance/guardrails/guardrails.json`。

## 12 月 16 日四科地图缓存与高分屏回归

在本机 Chromium 中用同一份课程目录、1440 × 900 视口和三种像素比采样。每组首次进入后等待预加载，再切换十次科目，最后打开章节并放大。四科底图的像素尺寸均未改变。内存为按底图宽高和每像素四字节估算的 RGBA 用量，不含地形、画布和浏览器开销。

| 像素比 | 绘制任务数（改前 → 改后） | 绘制提示次数（改前 → 改后） | 四张底图估算 |
|---|---|---|---|
| 1 | 4 → 4 | 4 → 1 | 36.1 MiB |
| 1.5 | 9 → 4 | 9 → 1 | 81.2 MiB |
| 2 | 11 → 4 | 11 → 1 | 144.3 MiB |

首次浏览器检查发现拆分地形时河流绘制仍引用旧函数，已修复。48 项前端单元测试、23 项 Chromium 测试和生产构建通过。新增双倍像素比浏览器用例验证四科预加载完成后再切换不启动新任务，切回首科时画面校验值相同。默认护栏未测量覆盖率返回失败，完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。

UX-1216-PIXEL-01 记录逐像素比较的限制。39 组 RGBA 校验值中 38 组完全相同，1.5 倍放大后的整帧严格比较未通过。用最终版本重复采集 33 帧，首帧复现修改前的校验值，其余帧相对首帧的变化只在画布最下方一行，每帧最多 15 个颜色通道值变化，最大差值 1。该轮未复现严格比较中另一张差异帧的精确校验值，未断言全部帧逐像素一致。记录保存在 `.local/map-cache-check/` 下的 `before/`、`final/`、`compare-exact.log`、`initial-error.log` 和 `guardrails/guardrails.json`。

## 12 月 16 日地图与目录高度回归

Chromium 中实测科目总览，1366 × 768、1460 × 790、1440 × 900 和 1920 × 1080 视口下地图与目录分别等高至 518、540、650 和 830 px，距窗口底部均为 24 px。1460 × 790 的章节页两栏高度为 501 px，图例完整可见。另检查了 1280 × 640 矮窗口、平板、手机及纯列表布局。测量记录及截图位于 `.local/map-height/`。

生产构建成功，43 项单元测试和 22 项 Chromium 测试通过。默认护栏因未测量覆盖率返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。报告位于 `.local/map-height/guardrails/guardrails.json`。

## 12 月 15 日学习地图移除练习横幅回归

43 项前端单元测试和 21 项 Chromium 测试通过，生产构建成功。在本机课程页面检查 1440 × 900 的地图、章节与列表，以及 390 × 844 的章节视图。科目栏与章节栏间距分别为 24 px 和 18 px，未发现横幅、遗留占位或页面横向溢出。窄屏样本有一个地图内的长标签部分超出画布，仍可在知识点目录中查看全名，记录为 UX-1215-LABEL-01。

默认护栏未测量覆盖率，返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。截图和测试日志位于 `.local/map-no-banner/`，完整报告位于该目录下的 `guardrails/guardrails.json`。

## 12 月 15 日学习地图有向路径回归

前端新增 8 项用例，覆盖不同方向、弯道、遮挡、退化路径及标签避让。43 项单元测试通过，生产构建成功。默认 Playwright 端口 18021 已占用，改用现有隔离端口配置运行，21 项 Chromium 用例通过。窄屏尺寸微调后再次运行 6 项地图相关用例，全部通过。

使用 1440 × 900 视口核对了章节总览、选中节点与缩放后的箭头。390 × 844 视口下，线性表样本中的四条道路均可看到方向，五个名称中有一个因没有空位暂时隐藏。可放大地图或点选旗帜查看。截图及浏览器日志位于 `.local/map-direction/`。

默认仓库护栏因未测量覆盖率返回失败，完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。该数字不代表前端覆盖率。完整报告位于 `.local/map-direction/guardrails/guardrails.json`。

## 12 月 15 日 PC 端地图与换题回归

在 1440 × 900 的 Chromium 中使用本地四科目录，首次进入后切换四次科目。全程复用一个地图 iframe，四科各生成一次底图。科目滑块每次从此前的 3–5 个采样位置增至 13 个，最大帧间隔从 150–183 ms 降至 17 ms，切科采样窗口内未观察到 50 ms 及以上的主线程长任务。放大、缩小和复位各记录到 17 次画布绘制。地图与列表切换时目录宽度有 13–14 个采样值，展开知识点详情有 18 个高度值。

在 1366 × 768 的 Chromium 生产预览中使用隔离测试库检查练习。换题时操作区原先瞬移 115 px，修改后浏览器在约 250 ms 内显示了 16 个位置，题目有 16 个透明度采样值。测量对象为浏览器视图过渡快照。上述结果只代表本机样本，未覆盖所有显卡或回退绘制路径。采样和录屏保存在 `.local/student-motion/after/` 下的 `map.log`、`quiz.log`、`PC-map-final.webm` 和 `PC-study.webm`。

生产构建成功，入口 JS 为 454.23 kB，地图单独加载本地 Popmotion。35 项 Vitest 测试通过。首次浏览器回归中两条连续作答用例在旧题仍显示时选中了旧答案。改为等待新题号后，21 项 Chromium 用例全部通过。初次与最终日志分别为 `code/frontend/.local/ux1215/next-1.log` 和 `next-3.log`。

默认护栏因未测量覆盖率返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%，结构问题和模块环均为零。完整报告位于 `.local/student-motion/after/guardrails/guardrails.json`。

## 12 月 15 日学生端动效与地图复用回归

修改前，手机端切换列表后 iframe 数量变为 0，切回地图或练习返回各产生两次约 158–181 ms 的地图长任务。修改后使用隔离测试库和 Chromium 生产构建预览，连续进行三次地图与列表往返、两次练习返回，地图文档总共加载一次。各次操作及随后 520 ms 的采样窗口内，未观察到超过 50 ms 的长任务。观察到标签滑块位移、抽屉位移和遮罩透明度、进度条宽度与反馈展开过渡。该样本不涵盖首次生成地形和切换到新科目。

31 项 Vitest 和 19 项 Chromium 测试通过。新增验证覆盖地图文档复用、窗口变窄后指示条位置、进度数值、键盘展开错题与历史作答、小测解析和旗帜点击异常。排查中修正了模板结束标签错误，整页截图会暂时改变浏览器视口，改为对地图元素截图并检查桌面不弹出手机详情。构建按页面拆分，入口 JS 从 581.77 kB 降至 453.91 kB，UX-1215-RAIL-01 已解决。该数字不包含按需加载的页面。

默认护栏缺少覆盖率，返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。报告保存在 `.local/student-motion/guardrails/guardrails.json`。浏览器性能和回归日志分别位于 `code/frontend/.local/ux1215/motion-perf.log` 和 `code/frontend/.local/ux1215/motion-checked.log`。

## 12 月 15 日学生导航回归

修改前，登录用例复现了学生页面带有 `sidebar-expanded` 的问题。修改后 31 项 Vitest 和 18 项 Chromium 用例均通过，覆盖登录、刷新、练习返回和头像查看记录。另在隔离环境核实 1366 × 768 下侧栏宽 64 像素，390 × 844 下可通过头像打开记录、点击首页图标返回地图。构建成功，Vite 仍提示主包 581.77 kB 超过 500 kB，记录为本地评审项 UX-1215-RAIL-01。

默认护栏因未测覆盖率返回失败。完整护栏通过，Python 测试 304 项通过、1 项跳过，综合覆盖率 91%。报告见 `.local/student-rail/guardrails/guardrails.json`。

## 12 月 15 日一键启动课程就绪回归

独立 PostgreSQL 测试库通过 33 项迁移、题库和启动测试。新增用例从空库开始，验证注册、四科目录、203 条进度、创建练习和再次初始化后恢复同一任务。另验证已下架课程、停用题、禁止非开发环境自动导入及初始化失败回滚。当前开发库复查保留了 5 个账号、23 条作答和 668 道题。

默认检查因未测覆盖率返回失败。完整护栏通过，304 项通过、1 项跳过，Python 综合覆盖率 91%，相对当前 HEAD 的变更可执行行覆盖 111 / 117（94.87%）。本地报告位于 `.local/startup-check/course-ready/guardrails.json`。

## 12 月 15 日本地启动回归

独立 PostgreSQL 测试库的建表、恢复、迁移与资源测试共 29 项通过。SQLite 临时库另验证缺表、空库、重复执行和不匹配题目。首轮 Pylint 对会话工厂的 begin 调用报 E1101，改为显式会话和事务后清零。默认检查缺覆盖率，最终完整检查通过，300 项通过、1 项跳过，综合覆盖率 91%。首轮和最终报告分别保留在 `.local/startup-check/full` 和 `.local/startup-check/final`。

本地开发库恢复 4 科、24 章、203 个知识点和 650 个标准题快照，原有 5 个账号、668 道题和 23 条作答保持不变。已在运行中的 5180 前端核实科目和进度数据，无需重新导入演示题。

## 12 月 15 日学生端体验分支验证

`codex/student-learning-ux` 的前端构建通过，主包为 582.76 kB，Vite 提示超过 500 kB。31 项 Vitest 测试、18 项 Chromium 测试通过。Playwright 在独立端口、临时数据库和受控模型环境中运行，覆盖手机宽度的地图详情和续练、键盘作答、断网重试、原题反馈、错题回顾、解锁与整卷提交。已检查 1366 × 768 和 390 × 844 的截图。

SonarQube Community Build 26.12.0.136340 仅扫描前端。全量可靠性、安全性、可维护性均为 A，Bug、漏洞和热点均为 0，重复行占比 0.0%。21 条代码异味与上一轮按文件、规则、消息比对一致。综合覆盖率 55.6%，行覆盖率 51.9%，分支覆盖率 78.9%。第二次扫描的门禁基线为本轮第一次扫描，不能用它代表整个分支。

按 Vitest V8 生成的 LCOV 中 src 下 TS 和 Vue 的 DA 行号，与 ef5d800 至工作区的新增行（含未跟踪源文件及前序补丁）相交，覆盖 440 / 509 行，即 86.4%。不含 public 静态页、CSS 和浏览器测试。默认护栏因未运行覆盖率返回失败。完整护栏通过，Python 测试 296 项通过、1 项跳过，综合覆盖率 91%。Python 护栏没有计量前端差异。

## 12 月 15 日前端可靠性复查

在本地 master 的未提交工作区上，用 SonarQube Community Build 26.12.0.136340 两次独立扫描 `code/frontend`。两次均索引 66 个文件，使用相同的规则和范围。可靠性从 E 提升至 A，Bug 告警从 5 条降至 0 条。安全性和可维护性均为 A。21 条代码异味未变，见 SM-FE-01。首次分析的门禁条件为空，不能据此判定新增代码达标。

27 项前端单元测试和 `learning-flow.spec.ts` 的 5 项 Chromium 测试通过。浏览器使用独立端口、临时数据库和模拟模型服务。构建通过，主包压缩前为 564.73 kB，超过 Vite 的 500 kB 提示值。SonarQube 导入 Vitest 的 LCOV 后，全量综合覆盖率为 52.5%，行覆盖率为 49.7%，分支覆盖率为 75.1%，未合并浏览器覆盖率。

## 12 月 15 日知识点统一入口验证

基于 ef5d800 的前端构建通过，27 项测试通过。对 dacf107 的隔离副本应用前端补丁后，构建及 29 项测试通过。Vue 内存渲染测试覆盖打开知识点、显示最终小测区域、返回原章节和忽略历史诊断。临时 SQLite 库加载四科 203 个知识点，未选择诊断范围即完成 3 道预设题，核实历史共 3 条、小测已开放、状态为 completed，重练可创建。

后端完整测试 296 项通过、1 项跳过，覆盖率 91%。SM-MAP-01 的浏览器测试受限于本地端口监听权限。SM-MAP-02 的 pip-audit 无法解析 pypi.org，完整质量检查未通过。

## 12 月 14 日学生端补交验证

master 在 `daf2d3e` 基础上补交界面、测试和启动脚本。完整质量检查通过，后端 296 项通过、1 项跳过，综合覆盖率 91%。前端 22 项单测、构建和 15 项 Chrome 端到端测试通过。开发脚本帮助及两种监听地址的端口探测参数已检查，未实测局域网连接。[测试环境与覆盖边界](student_regression_20261212.md#12-月-14-日补交复验)

## 12 月 3 日普通推荐的新题优先级

在同一知识点、同一维度的七题夹具上，学生两轮分别作答第 1～3 题和第 4～6 题。修复前普通推荐返回 1、2、3；修复后返回 7、1、2。更换该任务后得到 3、4、5。旧版练习入口对同一人的排序一致；另一名学生首次进入得到 1、2、3。第二轮完成后仍只有 3 条本轮知识状态证据。隔离 PostgreSQL 的相关诊断、推荐与换题测试 33 项通过。完整质量护栏通过，264 项通过、1 项跳过，变更可执行行覆盖 21/21。[评审 SM-43](code_review.md)

## 12 月 1 日诊断复测的新题计数

| 场景 | 修复前 | 修复后 |
|---|---|---|
| 同一学生连续三轮做栈的理解题或应用题 | 第三轮实际全是旧题，蓝图仍记录 3 道新题且无提示 | 三轮新题数依次为 3、3、0，第三轮提示 3 道曾练习过，每轮完成后的该维度证据数均为 3 |
| 学生答过一道后重建诊断，该题已换版本 | 原逻辑依据本轮证据，已停用版本也不在现行证据查询中 | 先取两道未答题，再取答过题号的新版，提示重复 1 道；另一位学生首次诊断没有重复提示 |

使用隔离 PostgreSQL 运行诊断流程与资源导入两个集成测试文件，57 项通过。完整护栏首轮串行覆盖测试在 300 秒超时；三个隔离进程重跑相同套件与阈值后通过，263 项通过、1 项 PostgreSQL 专用用例在默认库上跳过。变更可执行行覆盖 12/12。[评审记录 SM-42](code_review.md)

## 12 月 1 日跨章先修与课程练习

| 检查 | 修改前 | 修改后 |
|---|---|---|
| 四科章节 | 24 章中有 19 章缺少诊断所需的章外前驱，学习状态和知识地图返回 500，建立诊断也失败 | 24 章逐一核对全图前驱、本章返回范围和诊断任务 |
| 栈的诊断样题 | 理解 0 题，应用 3 题 | 两个维度各 6 题，接口回归比较两轮题号；课程集合仍为原有 4 题 |
| 学生端 | 跨章前驱仅展示名称，预设练习缺少逐题认知目标 | Chromium 三条端到端流程通过，含跨章定位、订正解锁、逐题反馈及 PDF 来源。浏览器使用临时库和模型夹具；前端 21 项单测及生产构建通过 |

严格护栏复验通过。变更可执行行覆盖 35/35（100.00%），规则引擎分支覆盖 100%，结构超限和模块依赖环各 0 个。默认测试环境 262 项通过、1 项 PostgreSQL 专用检查跳过；独立 PostgreSQL 测试库集成套件 219 项通过，另验证了补充题与既有题号冲突时拒绝导入。

本次接口与浏览器复核对应 [SM-39 至 SM-41](code_review.md)。四科资源生成器已按现有请求模型与图校验代码复算，验证通过。

## SonarCloud 复核

交付提交 `850fc26` 的 GitHub Actions 前后端工作流均成功。独立 SonarCloud 检查中，新增代码安全性为 C、可靠性为 E，要求均为 A。安全告警涉及工作流依赖使用及评审基线的 Git 参数传递。可靠性发现中有 103 条来自对 PostgreSQL 升级快照运行 Oracle PL/SQL 长度规则。迁移证据现以 PostgreSQL 专用的 `.pgsql` 扩展名归档，升降级快照的既有字节摘要保持一致。实际迁移通过 Alembic 执行。另补齐扫描报告表头及截图工具的异步错误处理。[原检查](https://github.com/AbracaSora/Aristotle/runs/139727126028) · [升级快照](quality_evidence/strict_backend/postgres-upgrade.pgsql) · [降级快照](quality_evidence/strict_backend/postgres-downgrade.pgsql) · [原始摘要](quality_evidence/strict_backend/ddl-digests.json)

## 单提交发布核对

本次发布在远端 `feb760c` 的基础上整合课程扫描、同伴可复核的历史记录与六个新增回归用例。从该基线重新生成 57 个评审补丁，最大一批 389 行。提交钩子对真实父提交逐批重放并校验最终源码，完整覆盖率仍针对累计差异。已提交的版本可用 `uv run python scripts/check_guardrails.py --full --base HEAD^` 重验。[本次发布评审包](../../quality/backend-review.zip)

## 后端重构与分批评审（2026-11-26）

| 指标 | 上次完整扫描 | 当前工作区 |
|---|---:|---:|
| 后端及规则引擎结构超限 | 88 | 0 |
| 6 行及以上重复块（50 token 起） | 2 | 0 |
| 新增及修改的可执行行覆盖率 | 93.98% | 93.64% |
| 逐文件分支覆盖达标 | 7/7 | 7/7，最低 84.62% |
| 相对 `c0d8539` 累计 Python 增删行 | 6132 | 9088 |

整份 master 工作区的严格门禁仍因 TH-11（每批最多 400 行）返回失败。独立检出按依赖拆成 57 批，Git 增删数和护栏口径每批均通过，最大 389 行。每批均实际重放、编译且验证 Git tree，最终两个包内的全部 57 个 Python 文件与工作区逐字节一致。在独立检出另配同版测试与质量工具，将**最后一批**作为当前差异运行完整护栏，结果通过（286 行）。完整工作区的覆盖率以上表为准；各中间批次的检查范围见包内说明。[可重放补丁与清单](quality_evidence/strict_backend/backend-review.zip) · [全量报告](quality_evidence/strict_backend/guardrails.json) · [最后一批完整护栏](quality_evidence/strict_backend/last-batch-guardrails.json)

后端回归 230 项通过，默认数据库运行跳过 1 项 PostgreSQL 专用测试。独立 PostgreSQL 集成套件 207 项通过。Chromium 的课程订正与掌握、诊断与反馈、PDF 来源授权与撤回三条流程均通过。浏览器使用受控模型响应。编译、格式、类型、依赖审计均通过，Pylint 错误、模块导入环、中高安全告警和未处理密钥候选均为零。[测试](quality_evidence/strict_backend/tests.txt) · [PostgreSQL](quality_evidence/strict_backend/postgresql.txt) · [Chromium](quality_evidence/strict_backend/browser.txt) · [六个函数的前后指标及代码](quality_evidence/strict_backend/comparison.md)

![后端扫描、变更覆盖及分批评审结果](quality_evidence/strict_backend/report.png)

### 历史复核记录

## 最终小测复核（2026-11-26）

本轮重点检查成绩保存、异步反馈与任务恢复。并行检查期间，旧护栏两次因测试子进程超出 300 秒而在写汇总前退出。护栏现保留该步骤的退出码 124 与部分输出，继续生成失败报告；失败步骤的旧扫描或覆盖文件不参与本次评定。保留原时限，9 项护栏单测均通过。[超时复核](quality_evidence/final_paper/guard-timeout.txt)

默认后端回归 **229 项通过，1 项 PostgreSQL 专用用例跳过**。真实 PostgreSQL 共通过 **206 项**，其中 204 项来自完整集成套件，随后新增的 2 个独立用例在同一版应用代码上补跑。Chromium 复跑了订正解锁至通过最终小测的学生流程。模型调用由本地替身响应。[后端日志](quality_evidence/final_paper/tests.txt) · [数据库日志](quality_evidence/final_paper/postgresql.txt) · [浏览器日志](quality_evidence/final_paper/browser.txt)

| 护栏检查 | 资料授权复核 | 最终小测复核 |
|---|---:|---:|
| 小测相关结构超限 | 15 | 2 |
| 全仓结构超限 | 101 | 88 |
| 重复块 | 2 | 2 |
| 累计 Python 变更行，门槛 400 | 6044 | 6132 |
| 新增／修改行覆盖率 | 93.61% | 93.98% |
| 列入逐文件分支门禁的核心文件 | 5 | 7 |

**严格门禁仍失败。** 创建试卷和提交试卷这两个 Python 函数各有 5 个形参，阈值为 4。两个重复块仍在历史迁移中。各核心文件的分支覆盖均达到 80%，最低为 84.62%。编译、格式、Ruff、类型、依赖审计均通过，Pylint Error/Fatal、未处理的密钥候选和中高安全告警均为零。[逐项扫描](quality_evidence/final_paper/guardrails.json) · [所有超限位置](quality_evidence/final_paper/findings.csv) · [重构前后对比](quality_evidence/final_paper/comparison.md)

![最终小测复核的严格扫描结果](quality_evidence/final_paper/report.png)

## 上轮资料授权复核

2026-11-26，在 master 工作区 `c0d8539` 上复查了资料授权、诊断蓝图、证据计算与旧库导入。**完整回归通过，严格质量门禁仍失败。** 结构诊断由 129 条降至 101 条。工作区与 HEAD 的累计差异增至 6044 行，本次提交审查的规模仍需拆分。

| 检查 | 上轮 | 本轮 |
|---|---:|---:|
| 默认后端回归 | 219 通过、1 跳过 | 222 项通过、1 项跳过 |
| 真实 PostgreSQL 集成回归 | 197 通过 | 200 项通过 |
| Chromium 学生端流程 | 3 通过 | 3 项通过 |
| 新增／修改行覆盖率 | 93.27% | 93.61% |
| 五个核心文件的最低分支覆盖率 | 80.95% | 80.95% |
| 结构超限条数 | 129 | 101 |
| 重复块 | 3 | 2 |
| 累计 Python 变更行，门槛 400 | 4947 | 6044 |

默认后端测试跳过的 PostgreSQL schema 隔离用例已在独立数据库套件执行。前端另有 21 项单测通过，生产构建成功并提示部分包体积超过建议值。Ruff、格式、编译、mypy、依赖审计均通过，Pylint 的 Error/Fatal 为零。中高安全告警与未处理的密钥候选均为零。剩余两个重复块位于 Alembic 的 0001 和 0002 历史迁移。学生端验证使用临时 SQLite、自编 PDF 和进程内模型响应，PostgreSQL 另用独立测试库逐例创建 schema。[完整扫描](quality_evidence/source_review/guardrails.json) · [结构问题逐条位置](quality_evidence/source_review/findings.csv) · [后端日志](quality_evidence/source_review/tests.txt) · [PostgreSQL 日志](quality_evidence/source_review/postgresql.txt) · [浏览器日志](quality_evidence/source_review/browser.txt)

![后端严格门禁扫描截图](quality_evidence/source_review/report.png)

本轮先用测试复现三种撤回授权后仍继续发送正文的情况，再在索引、模型重试和结果落库三个位置校验来源。诊断蓝图、任务引用与迁移也分别重构。授权修复的关键代码、五个函数的前后指标与验证口径见[本轮重构对比](quality_evidence/source_review/comparison.md)。上轮订正解锁、推荐与上传的验证保存在 [mastery-v2 扫描](quality_evidence/mastery_v2/guardrails.json)。

以下第1–7节保留11月25日的基线与Top5重构对比，作为历史阶段证据，不替代上表的最新状态。旧阶段使用包名覆盖范围；最新改用源码路径，包含Alembic动态加载脚本，因此总覆盖率不可无说明地直接横比。历史“数据库不可连接”等状态已由11月26日真实验证取代。

## 12 月 1 日课程用例与实测

| 核心逻辑文件 | 逐文件分支覆盖率 |
|---|---:|
| policy.py（诊断与推荐） | 97.06% |
| curriculum.py（课程进度） | 88.89% |
| curriculum_publication.py（发布） | 86.67% |
| final_tests.py（最终小测任务） | 84.62% |
| final_generation.py（生成校验） | 95.83% |
| final_papers.py（判卷） | 88.24% |
| providers.py（外部服务边界） | 88.89% |

以上为 12 月 1 日完整护栏实测，7 个文件分别超过课程要求的 60% 和项目门槛 80%。SQLite 用例各自复制一份已迁移并用自编数据初始化的空白学习环境，保留真实密码验证和数据库行为；PostgreSQL 用例逐个创建独立 schema。可在根目录执行 `uv run python scripts/check_guardrails.py --full`，逐文件数据在 `.local/guardrails/guardrails.json` 的 `coverage.core_branches`。

[日期越界缺陷与修复复验](https://github.com/AbracaSora/Aristotle/issues/11) · [诊断反馈按钮的浏览器复验](https://github.com/AbracaSora/Aristotle/issues/12) · [实机部署验收](deployment.md) · [测试与部署记录](../retrospection/2026-12-delivery.md)。

### 2026-12-03 测试结构

原课程接口测试文件有 1,222 行。拆分后的四个测试文件分别为学生进度 326 行、课程发布 209 行、最终小测 270 行、后台任务 284 行。pytest 在拆分前后均收集到 265 项，其中课程接口 58 项。[测试索引和运行命令](../../tests/README.md)

资料解释输出的四组回归覆盖两个布尔值和两种类型错误。修复前字符串与数值两项失败，修复后四项通过。[用例 A04 与运行方式](../../tests/integration/test_cases.md#智能体运行时护栏)

### 资料恢复与界面回归

隔离 PostgreSQL 演练先备份含有资料正文的业务库，再通过学生接口删除资料并移除源库。恢复旧备份时确认正文仍在，随后启动 API，核对正文和外发许可均已清除。再次重放处理 0 份资料。恢复前后逐行摘要一致的五张表分别为用户 3 行、题目 12 行、审核 12 行、任务 1 行和作答 1 行。[演练脚本](../../scripts/rehearse_postgres_restore.py)

逐题审核、课程发布错误更正、跨页查看旧试卷和管理员设置均有独立 Chromium 场景。另在空白临时库关闭发布成功响应的模拟，重复更正和发布操作，实际发布接口返回版本号与 1 个知识点。各用例实际使用的服务与受控数据见[测试索引](../../tests/README.md#从学习行为找到断言)。

资料浏览器用例对第一次解释状态查询注入 HTTP 503，检查后续查询取得原页引文，并断言创建解释任务的 POST 只有一次。用例接着删除资料，再次检索确认该来源消失。[资料浏览器用例](../../code/frontend/tests/e2e/material-source.spec.ts)

管理员设置的浏览器回归让保存后的任务列表返回 503，验证页面同时显示已保存的超时与刷新失败提示。另由接口回归核对 PATCH 回执和随后 GET 的生效限制相同。[管理台用例](../../code/frontend/tests/e2e/model-settings.spec.ts)

浏览器回归使用独立学生账号完成三段诊断，验证应用题全错后只点一次“查看下一步安排”即可接受复习，并能开始不同题目的复测。[诊断到复测的学生操作](https://github.com/AbracaSora/Aristotle/blob/ef5d800/code/frontend/tests/e2e/recommendation-journey.spec.ts)

小测浏览器测试分别阻塞历史列表和生成状态响应，核对新卷能在翻页期间显示、迟到的结果不会覆盖学生选中的旧卷。[试卷状态与翻页](../../code/frontend/tests/e2e/paper-history.spec.ts)

学生从复测反馈进入历史后按题干找到原题，展开能核对选项与版本，点击纠错仍定位同一版本。接口回归另核对已停用版本的题干。[学生走查](https://github.com/AbracaSora/Aristotle/blob/ef5d800/code/frontend/tests/e2e/recommendation-journey.spec.ts)

题库审核用例向“栈操作与分析”发布题目，学生诊断固定覆盖“栈的概念”。整套浏览器用例共用隔离数据库时，审核记录不会改变此次诊断的题目集合。

注册覆盖同名并发请求、密码登录、会话撤销、学生角色和独立历史。浏览器用例从登录页打开注册页，检查密码确认、提交第一题、重名反馈与重新登录后的记录。[接口用例](../../tests/integration/test_student_registration.py) · [浏览器用例](../../code/frontend/tests/e2e/registration.spec.ts)

### 章节初诊与局部复测

原逻辑按账号和范围取最近一轮诊断；知识点复测完成也能放行范围推荐。现在轮次保存用途、知识点及维度快照，学习上下文分别提供本章初诊完成情况和当前进行中的测试。章节发布、迁移和旧快照导入使用同一套章节投影。质量检查覆盖规则分支、接口、正式课程改版和历史数据兼容。[代码自审与回归入口](code_review.md#章节初诊与局部复测cr-diag-01)

2026-12-08 完整护栏通过。后端变更的 135 行可执行代码全部命中，评审差异按 Python 源码口径为 398 行。默认后端回归通过 282 项，跳过 1 项 PostgreSQL 专属检查。独立 PostgreSQL 集成套件通过 243 项，另单独复验旧 SQLite 快照导入 PostgreSQL。前端 21 项单测及生产构建通过，隔离 Chromium 的 11 项浏览器用例全部通过。完整本地报告位于 `.local/guardrails-chapter-release/guardrails.json`。

### 个人加练、订正和复测恢复

完整后端护栏通过。当前工作区相对 d26cf8d 的 Python 变更共 1134 行，评审包分为 26 批，最大一批 220 行。结构检查发现 0 项违规，依赖检查发现 0 个环。默认后端套件通过 290 项，跳过 1 项。独立 PostgreSQL 套件通过 252 项。Chromium 原有界面回归通过 11 项。个人加练接口使用受控模型响应检查生成、判分及状态隔离。[评审补丁包](../../quality/backend-review.zip) · [加练回归](../../tests/integration/curriculum/test_private_practice.py)

本地 PostgreSQL 迁移前已备份并核验归档目录。由 0004 升级到 0005 后，原有 29 张业务表的记录数与逐行内容摘要均一致，共保留 149 行。新增个人练习表初始为空。

### 测试入口、应用安全与发布验收

课堂模式在同一次执行中通过 26 项学习用例、36 项安全专项、21 项前端单测、生产构建及 5 项真实 PostgreSQL 发布冒烟。Bandit 在后端与规则引擎中检出高 0、中 0、低 5 项；此项按中高严重度阻断。各组分别显示统计，完整回归与安全专项存在交集。[IDE 运行与报告](../../tests/run_checks.md) · [三级安全通用要求对照](security_baseline.md)

独立临时容器从空库迁移至当前版本。实测未发布时学生读图返回 503，维护者发布本次演练内容后学生读到同一版本，登出后旧令牌返回 401。资料、模型及小测三个消费者各执行一次空队列轮询。生产构建预览通过既有 11 项 Chromium 流程。本地验收覆盖回环 HTTP；公网 HTTPS、主机防护、集中审计与外组测试留待实际环境验证。

### 学生实机演示入口

以独立 Chromium 验证了仓库根目录的一键命令。演示按顺序通过章节推荐与复测、先修解锁与最终掌握两个场景，九处中文讲解均已出现。验证时为父进程指定了无效的前端 API 地址，演示仍从同源代理访问临时库。相同用例在普通端到端配置下亦通过。[运行说明](../media/README.md#一键运行学生实机演示)

在 macOS 的 VS Code 内启动可见 Chromium，实际操作了答题页右上角的暂停、继续和下一步，确认恢复后脚本提交当前选项并展示判分。演示配置、讲解控件和两条场景通过 TypeScript 严格检查；仓库完整质量护栏通过。课堂验证也从 VS Code 重新生成了六组通过的本地报告。

</details>
