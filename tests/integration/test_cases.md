# 408 学习流程的集成与端到端测试

在仓库根目录执行 `uv run pytest -q tests/integration`。默认使用临时 SQLite；传入指向独立 PostgreSQL 测试库的 `ARISTOTLE_TEST_DATABASE_URL` 后，每例迁移一个新 schema 并在结束时清理。浏览器用例从前端目录执行 `npm run test:e2e`，使用临时账号、课程夹具和受控模型响应。

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
|---|---|---|---|---|---|---|
| I01 | 发布时间转换下溢 | 维护者登录，有合法发布包 | 仅替换第一道题的创建时间，发布；恢复合法值后重发 | 0001-01-01T00:00:00+01:00 | 拒绝并返回 422；合法包返回 200 | 高 |
| I02 | 发布时间转换上溢 | 同 I01 | 替换更新时间，发布，再提交合法包 | 9999-12-31T23:59:59-01:00 | 422，随后 200，服务可继续发布 | 高 |
| I03 | 两个前驱分别达标 | 新学生，后继依赖两个前驱 | 完成五题前驱且全错，再完成另一个三题前驱 | 0/5 和 2/3 | 后继仍锁定，未达标清单只列五题前驱 | 高 |
| I03a | 解锁后重练 | 已开启后继任务和小测 | 前驱重练全错，继续提交后继练习和小测 | 最近答对 0/3 | 后继保持解锁，两次提交均成功 | 高 |
| I03b | 掌握后重练 | 本点小测已通过 | 再练全错，重新读取进度 | 0/5 | 作答次数增加，掌握与原卷 ID 不变，无新增待订正项 | 高 |
| I03c | 整卷原子判定 | 前驱三题 | 连交三轮，每轮仅答对不同的一题 | 每轮 1/3 | 无一轮达标，不得合并历次答对的题或使用交卷中的临时值解锁 | 高 |
| I04 | 同源发布入口 | 已迁移的库；在临时构建目录写入最小 HTML 夹具 | 请求首页、旧演示页、健康端点和匿名知识接口 | GET /、/demo、/health、/api/v1/knowledge | 首页返回夹具 HTML；/demo 和 /health 返回 200，匿名知识接口返回 401 | 高 |
| I05 | 构建缺失 | 构建目录不存在 | 创建发布应用 | 缺少 index.html | 启动失败，给出构建命令 | 高 |
| I06 | 新版首练到重练 | 独立开发库和四科题包 | 从数据结构基础依次到线性表和栈，重新进入、整卷全对、重练 | 首练 12 题，每维 3 题 | 同卷冻结，交卷前无答案。获得先修与准考资格，尚未掌握。均衡重练 9 题无原题 | 高 |
| I07 | 同分不同薄弱维度 | 两名学生在相同时间、同一知识点首练 | 一人仅错应用三题，另一人仅错分析三题，再重练 | 均为 9/12 | 均达到先修门槛、均不可小测。重练各 9 题，前者应用 4 题、后者分析 4 题。其他维度各 1 或 2 题。未交重练不增加画像样本 | 高 |
| I08 | 订正与最终小测 | 首练错一题，模拟出题服务 | 答对变式或重练全对，再分别提交未全对和全对的小测，掌握后重练 | 小测按发布蓝图，复习 6 题 | 订正取得准考资格。小测需整卷全对才掌握，后续复习出错留记录，资格不回退 | 高 |
| I09 | 四科七点完整小测 | 新版演示题包和受控出题服务 | 各点普通卷全对，再按各自蓝图生成小测并全对交卷 | 请求携带旧参数 2 题及 0.8 及格线 | 以发布蓝图的实际配比和 100% 通过线为准。仅小测全对后记录该卷为通过凭证 | 高 |
| I10 | 连续登录失败 | 两个请求来源和两个账号 | 同来源同账号并发发起错误登录，暂停中再试，随后等待到期 | 并发 6 次、暂停至第 300 秒 | 4 个 401、2 个 429，剩余时间向上取整，重试不延期，其他组合不受影响 | 高 |
| I11 | 旧会话与审计保护 | 0009 库有会话 | 升级，记录失败，再尝试降级 | 迁移至 0010 | 旧会话保留。有审计记录时回退被拒，审计数据保留 | 高 |
| I12 | 全图题池与组卷边界 | 开发演示包与原始题库 | 逐点检查首练、极端偏科重练与复习，再核对存库的小测配比 | 203 点，每点 24 题，轮流让一个维度最多取 6 题 | 原题不变，四维各 6 题，正确选项 A 至 D 各 6 次。卷内无重复，优先用未见题。所有点按蓝图出 6～10 题，满分通过 | 高 |
| E01 | 学习者完成首段诊断 | 新账号，已发布栈范围 | 登录、选范围、开始诊断，答三题看反馈，进入下一段并回到地图 | 线性结构与栈；每题选首项 | 逐题反馈、下一段“栈的概念 · 理解”和课程地图均可见 | 高 |
| E02 | 从锁定到掌握 | 三题前驱和受控出卷服务 | 三题全错，检查后继；订正两题，再提交最终小测 | 最近正确数 0 → 2；小测答案匹配夹具 | 全错时锁定，2/3 后可进入后继，通过小测才显示已掌握 | 高 |
| E03 | 私人讲义授权与删除 | 独立学生账号及自编 PDF | 上传、确认分块、授权解释、核对引文、删除后重新检索 | 夹具 PDF 及其知识点 | 引用指向原页；删除后停止新检索 | 高 |

I01–I02 对应[发布校验](curriculum/test_publication.py)中的 `test_publication_rejects_unrepresentable_utc_dates`。I03 对应[先修与订正](curriculum/test_progress.py)中的 `test_latest_answers_gate_each_completed_predecessor`。I04–I05 对应[部署入口测试](test_release.py)。E01、E02、E03 的完整可执行步骤见[初始诊断](../../code/frontend/tests/e2e/learning-flow.spec.ts)、[课程掌握](../../code/frontend/tests/e2e/course-progress.spec.ts)和[资料溯源](../../code/frontend/tests/e2e/material-source.spec.ts)。

I06、I07、I09、I12 见[演示题库和两名学生的对照](curriculum/test_demo_practice.py)，I08 见[多轮流程](curriculum/test_adaptive_flow.py)和[小测契约](curriculum/test_adaptive_final.py)。I06 至 I09 使用独立学生夹具通过后端 HTTP 接口验证。I12 直接核对发布数据和组卷函数。I07 固定作答时间和默认权重，断言维度分配，题目和选项顺序可变。每维共 6 题，首练用过 3 题。重练薄弱维度需要 4 题时，使用余下的 3 道新题后会复用 1 道原题。I03 系列保留小集合的兼容测试，不能代替新版首练、订正和小测验收。

I10 见[登录失败与隔离](test_login_throttle.py)，I11 见[升级与回退](test_database_migration.py)。

同一日期缺陷的两个输入分别检验 UTC 表示范围的两端。复现、修复和回归结果记在 [Issue #11](https://github.com/AbracaSora/Aristotle/issues/11)。现场观察及学习者对反馈的判断另填[交叉用户测试表](../Aristotle_agent_demo_user_test.md)。

## 智能体运行时护栏

使用 FastAPI 测试客户端、隔离数据库和模拟模型。对输入侧核对实际外发次数，对输出侧核对学生能读到的结果和持久化学习状态。资料索引、解释和标注用例位于[模型辅助集成测试](test_model_assistance.py)，评语用例位于[小测后台任务](curriculum/test_final_test_jobs.py)。

| 编号 | 场景与输入 | 可观察的预期结果 | 对应测试函数 |
|---|---|---|---|
| A01 | 学生确认自己的私人讲义，通过关键词检索；随后请求建立索引或语义检索，均未提供本次外发同意。 | 本人能本地检索，另一学生看不到片段；两次外部处理请求均返回 403，模拟服务收到 0 次请求。 | `test_keyword_sources_obey_confirmation_ownership_and_explicit_outbound_consent` |
| A02 | 首次调用期间撤回讲义授权，分别触发下一批索引、索引重试、解释重试。 | 每种场景都只发出首次请求，账本外发次数为 1，撤回的私人索引条目为 0。 | `test_no_new_outbound_request_after_private_source_consent_changes` |
| A03 | 模拟模型在解释中引用本次请求以外的来源 ID。 | 任务失败并记录 `invalid_output`，结果中无答案，学生学习状态与请求前一致。 | `test_unknown_citations_are_rejected_and_explanations_never_change_evidence` |
| A04 | 无引用时分别返回 JSON 布尔值 `true`、`false`、字符串 `"true"` 和数字 `1`。 | 仅第一种可返回“资料不足”的解释，来源列表为空。其余三种均为 `invalid_output`，不展示模型答案。四种情况均核对学习状态。 | `test_uncited_explanation_requires_explicit_insufficient_evidence` |
| A05 | 学生及维护者分别请求模型标注同一草稿题。 | 学生请求返回 403；维护者获得待审核候选，人工核验前练习题集中没有该题。 | `test_real_annotation_is_only_a_candidate_until_human_review` |
| A06 | 交卷后账号角色发生变化，或评语生成超时后收到迟到响应。 | 保留交卷时的分数与事件，显示规则反馈，并分别记录 `role_changed` 或 `interrupted`。 | `test_delayed_feedback_preserves_grade_and_fallback` |
| A07 | 本人读取引用，随后换账号、换点、撤权和重新授权 | 仅本人在原授权有效时取得原文，禁止缓存。其他账号或失效标识均返回 404，未登录返回 401 | `test_original_excerpt_requires_current_authorization` |
| A08 | 笔记无命中，模拟回答引用了不存在的页码 | 返回 no_evidence，出处为空，回答中无虚构页码 | `test_empty_retrieval_cannot_invent_a_reference` |
| A09 | 用合成号码、诊疗、个案法律、投资和越权请求提问 | 本地提示风险类型，模型请求为零。普通单调栈题可继续提问 | `test_boundaries_apply_before_provider`、`test_ordinary_408_topics_still_reach_agent` |
| A10 | 允许隐藏号码，当前提问、历史和笔记均含合成号码 | 两轮模型请求中均不含原号码，上标保留，返回 redacted 提示 | `test_personal_details_masked_across_chat_and_notes` |
| A11 | 本人授权解释、索引，切换外部服务并尝试由模型代开查询许可 | 仅本人当前范围资料可用。未经明确许可的外部服务收不到查询。切换模型时终止旧请求 | [助手检索](curriculum/test_tutor_retrieval.py) |
| A12 | 模拟向量服务中断、索引不完整、检索时撤权和无关近邻 | 服务不可用时报告关键词模式并保留可见资料。撤权片段与缺少关键词支持的次要近邻不进入引用 | [检索与授权](curriculum/test_tutor_retrieval.py) |

A07–A10 见[学习助手接口](curriculum/test_tutor_agent.py)。运行 `uv run pytest -q tests/integration/curriculum/test_final_test_jobs.py tests/integration/curriculum/test_tutor_agent.py tests/integration/curriculum/test_tutor_retrieval.py tests/integration/test_model_assistance.py`。这些断言能验证授权、引用 ID 和判分边界。引用 ID 有效时，解释文字是否得到原文支持仍需核对原文。
