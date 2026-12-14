# 后端代码质量检查与重构报告

## 12 月 14 日学生端交接验收

本地 `master` 基线为 `daf2d3e`。相对该版本，后端生产源码共 698 行变更，按依赖整理为 [21 批可重放的评审补丁](../../quality/backend-review.zip)，最大一批 186 行。独立检出重放验证通过。[逐项评审 SM-44 至 SM-52](code_review.md) · [接口与业务验收](student_backend_handoff.md)

| 检查 | 结果 |
|---|---|
| 练习选项分布（SM-52） | 在 `90ae7db` 上为图谱、课程预设新增的两项回归均复现偏位。修复后，在独立 PostgreSQL 容器运行 [演示题](../../tests/integration/test_practice_options.py)、[图谱](../../tests/integration/test_graph_practice.py) 与 [预设进度](../../tests/integration/curriculum/test_progress.py) 共 23 项通过。后端本批改动 86 行。 |
| 交接版完整后端护栏（90ae7db） | `uv run --locked python scripts/check_guardrails.py --full` 通过。变更可执行行覆盖 338/341（99.12%），最低核心分支覆盖 80.77%。结构违规、重复块、模块导入环、未复核密钥告警及 Bandit 中高风险项均为 0。 |
| 结构复核 | 画像强弱项计算的圈复杂度初测为 15，拆分了汇总、比较和排除重复归类。课程目录分组的圈复杂度初测为 11，消除重复的父级检查后为 10。沿用上限 10。 |
| 后端与数据库 | 默认测试 321 项通过，1 项 PostgreSQL 专用测试跳过。本次独立 PostgreSQL 容器复验反馈窗口、小测与恢复共 30 项，全部通过。此前 275 项集成测试全部通过，包含上述专用测试、同账号并发恢复和应用重启后读取画像。两组有重叠。 |
| 学生端 | 前端单测 43 项通过。此前 Chromium 双模式用例 17 项通过。本次用 Chromium 与临时 PostgreSQL 复验已发布课程和图谱入口各 1 项，均通过。类型检查和生产构建通过，Vite 仍提示主包超过 500 kB。 |
| 发布与模型 | 生产模式冒烟 5 项通过。验证了临时 PostgreSQL 上的迁移、静态资源、账号和后台 worker。浏览器的模型生成使用受控响应。未在业务库执行迁移，未评估真实模型出题质量。 |

**本次复验**　扩窗前，6 条和 22 条历史的两个用例都只取到 5 条。现在分别取到 6 条和 20 条，验证了实际交给受控模型的明细。已发布课程连续答题后，不再手动点刷新即可读到 6 条记录。模拟请求失败后点击重试可重新读取。图谱回归首次运行时浏览器使用容器主机名，登录页不预填演示密码，测试等待超时。显式填写测试密码后通过，生产登录逻辑未改。

复验时使用 [一键测试入口](../../tests/run_checks.md)。断网重试、先修回落、个人加练与历史作答隔离分别在测试中断言。图谱首次三题全错、订正两题后，五次作答全部保留，只有三个不同题号。先修资格取各题最新结果，形成画像时对累计量和每题最近一次表现分别统计。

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

浏览器回归使用独立学生账号完成三段诊断，验证应用题全错后只点一次“查看下一步安排”即可接受复习，并能开始不同题目的复测。[诊断到复测的学生操作](../../code/frontend/tests/e2e/recommendation-journey.spec.ts)

小测浏览器测试分别阻塞历史列表和生成状态响应，核对新卷能在翻页期间显示、迟到的结果不会覆盖学生选中的旧卷。[试卷状态与翻页](../../code/frontend/tests/e2e/paper-history.spec.ts)

学生从复测反馈进入历史后按题干找到原题，展开能核对选项与版本，点击纠错仍定位同一版本。接口回归另核对已停用版本的题干。[学生走查](../../code/frontend/tests/e2e/recommendation-journey.spec.ts)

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
