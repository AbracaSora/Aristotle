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
| E01 | 学习者完成首段诊断 | 新账号，已发布栈范围 | 登录、选范围、开始诊断，答三题看反馈，进入下一段并回到地图 | 线性结构与栈；每题选首项 | 逐题反馈、下一段“栈的概念 · 理解”和课程地图均可见 | 高 |
| E02 | 从锁定到掌握 | 三题前驱和受控出卷服务 | 三题全错，检查后继；订正两题，再提交最终小测 | 最近正确数 0 → 2；小测答案匹配夹具 | 全错时锁定，2/3 后可进入后继，通过小测才显示已掌握 | 高 |
| E03 | 私人讲义授权与删除 | 独立学生账号及自编 PDF | 上传、确认分块、授权解释、核对引文、删除后重新检索 | 夹具 PDF 及其知识点 | 引用指向原页；删除后停止新检索 | 高 |

I01–I02 对应[发布校验](curriculum/test_publication.py)中的 `test_publication_rejects_unrepresentable_utc_dates`。I03 对应[先修与订正](curriculum/test_progress.py)中的 `test_latest_answers_gate_each_completed_predecessor`。I04–I05 对应[部署入口测试](test_release.py)。E01、E02、E03 的完整可执行步骤见[初始诊断](../../code/frontend/tests/e2e/learning-flow.spec.ts)、[课程掌握](../../code/frontend/tests/e2e/course-progress.spec.ts)和[资料溯源](../../code/frontend/tests/e2e/material-source.spec.ts)。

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

运行 `uv run pytest -q tests/integration/test_model_assistance.py tests/integration/curriculum/test_final_test_jobs.py`。这些断言能验证授权、引用 ID 和判分边界。引用 ID 有效时，解释文字是否得到原文支持仍需核对原文。
