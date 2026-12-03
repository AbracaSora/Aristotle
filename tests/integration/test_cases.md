# 408 学习流程的集成与端到端测试

在仓库根目录执行 `uv run pytest -q tests/integration`。默认使用临时 SQLite；传入指向独立 PostgreSQL 测试库的 `ARISTOTLE_TEST_DATABASE_URL` 后，每例迁移一个新 schema 并在结束时清理。浏览器用例从前端目录执行 `npm run test:e2e`，使用临时账号、课程夹具和受控模型响应。

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
|---|---|---|---|---|---|---|
| I01 | 发布时间转换下溢 | 维护者登录，有合法发布包 | 仅替换第一道题的创建时间，发布；恢复合法值后重发 | 0001-01-01T00:00:00+01:00 | 拒绝并返回 422；合法包返回 200 | 高 |
| I02 | 发布时间转换上溢 | 同 I01 | 替换更新时间，发布，再提交合法包 | 9999-12-31T23:59:59-01:00 | 422，随后 200，服务可继续发布 | 高 |
| I03 | 两个前驱分别达标 | 新学生，后继依赖两个前驱 | 完成五题前驱且全错，再完成另一个三题前驱 | 0/5 和 2/3 | 后继仍锁定，未达标清单只列五题前驱 | 高 |
| I04 | 同源发布入口 | 已迁移的库；在临时构建目录写入最小 HTML 夹具 | 请求首页、旧演示页、健康端点和匿名知识接口 | GET /、/demo、/health、/api/v1/knowledge | 首页返回夹具 HTML；/demo 和 /health 返回 200，匿名知识接口返回 401 | 高 |
| I05 | 构建缺失 | 构建目录不存在 | 创建发布应用 | 缺少 index.html | 启动失败，给出构建命令 | 高 |
| E01 | 学习者完成首段诊断 | 新账号，已发布栈范围 | 登录、选范围、开始诊断，答三题看反馈，进入下一段并回到地图 | 线性结构与栈；每题选首项 | 逐题反馈、下一段“栈的概念 · 理解”和课程地图均可见 | 高 |
| E02 | 从锁定到掌握 | 三题前驱和受控出卷服务 | 三题全错，检查后继；订正两题，再提交最终小测 | 最近正确数 0 → 2；小测答案匹配夹具 | 全错时锁定，2/3 后可进入后继，通过小测才显示已掌握 | 高 |
| E03 | 私人讲义授权与删除 | 独立学生账号及自编 PDF | 上传、确认分块、授权解释、核对引文、删除后重新检索 | 夹具 PDF 及其知识点 | 引用指向原页；删除后停止新检索 | 高 |

I01–I02 对应[发布校验](curriculum/test_publication.py)中的 `test_publication_rejects_unrepresentable_utc_dates`。I03 对应[先修与订正](curriculum/test_progress.py)中的 `test_latest_answers_gate_each_completed_predecessor`。I04–I05 对应[部署入口测试](test_release.py)。E01、E02、E03 的完整可执行步骤见[初始诊断](../../code/frontend/tests/e2e/learning-flow.spec.ts)、[课程掌握](../../code/frontend/tests/e2e/course-progress.spec.ts)和[资料溯源](../../code/frontend/tests/e2e/material-source.spec.ts)。

同一日期缺陷的两个输入分别检验 UTC 表示范围的两端。复现、修复和回归结果记在 [Issue #11](https://github.com/AbracaSora/Aristotle/issues/11)。现场观察及学习者对反馈的判断另填[交叉用户测试表](../Aristotle_agent_demo_user_test.md)。
