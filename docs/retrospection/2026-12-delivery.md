# 十二月迭代记录

| 事项 | 相关记录 | 进展与后续工作 |
|---|---|---|
| 测试用例 | [12 项单元用例](../../tests/unit/test_cases.md)、[8 项集成和浏览器用例](../../tests/integration/test_cases.md) | 等价类和边界使用同一个题量字段；场景法走完整的选范围、诊断、反馈和查看地图。核心逻辑覆盖率见[质量记录](../software/code_quality.md)。 |
| 缺陷修改 | [GitHub Issue #11](https://github.com/AbracaSora/Aristotle/issues/11) | 先在旧版重现两个 500，再以同一请求验证 422 及后续合法发布。Issue 有可复验输入、预期和结果。 |
| 12 月 24 日交叉用户测试 | [33 题互测表与任务卡](../../tests/Aristotle_agent_demo_user_test.md) | 已准备空表。配对组待定；两组实际互测后分别提交现场记录、截图、最严重的三项问题和改进反馈。 |
| 12 月 31 日部署 | [部署、回滚与本地演练](../software/deployment.md) | 本机独立环境完成冒烟验证。待确定服务器、域名、责任人，正式发布后补外部访问、模型任务及复验证据。 |

## 按课程模板核对仓库

| 课程路径 | 本仓库可检查的内容 |
|---|---|
| docs/requirements | [问题定义](../requirements/problem_definition.md)、[功能](../requirements/functional_spec.md)、[非功能](../requirements/nonfunctional_spec.md)、[用户故事与验收](../requirements/user_stories.md) |
| docs/algorithm | [研究与选型](../algorithm/research.md)串联新课程规则、旧诊断和资料检索，附实现及验证入口。 |
| docs/software | [交互原型](../software/prototype/README.md)、[架构](../software/architecture.md)、[质量](../software/code_quality.md)、[评审](../software/code_review.md)、[部署](../software/deployment.md) |
| docs/mgmt | [沟通计划](../mgmt/communication_mgmt_plan.md)、[风险计划](../mgmt/risk_mgmt_plan.md) |
| docs/retrospection | 本次迭代的测试结果、缺陷修复与后续安排。 |
| code | [后端](../../code/backend)、[前端](../../code/frontend)、[规则引擎](../../code/core_engine) |
| tests | [单元](../../tests/unit)、[集成](../../tests/integration)、[交叉用户测试](../../tests/Aristotle_agent_demo_user_test.md)；浏览器脚本位于[前端测试目录](../../code/frontend/tests/e2e)。 |

## 本次复盘

1. 合法的本地时间和时区偏移组合，换算到 UTC 后可能超出运行时能表示的年份。只测格式和一般日期会漏掉这个缺陷；回归需同时测 UTC 两端，并在拒绝后再发一个合法包。
2. 部署演练最初只检查 HTTP 200，旧演示页也能满足。改为检查实际首页内容、脚本资源和鉴权行为后，定位到根路由优先级。保留旧演示入口，给新版生产入口增加集成测试。
3. 课程掌握、私人资料引用可以用自动化比对状态。真实学生能否理解“解锁”和“掌握”、能否核对模型引文，需要到互测现场观察，记录原话、操作和耗时。

课程依据：[测试与缺陷管理](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part4test.md#L622-L666)、[交叉用户测试](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part4test.md#L817-L823)、[部署任务](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part5deploy.md#L27-L35)、[仓库结构模板](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part5deploy.md#L2097-L2126)。

浏览器回归还发现，完成首段后立即点“继续下一段诊断”，刷新中的按钮可能忽略点击。修复后在同一场景验证进入“栈的概念 · 理解”，并检查从地图打开当前范围内知识点时不会切换范围。三条 Chromium 端到端场景全部通过，模型使用测试夹具。[Issue #12](https://github.com/AbracaSora/Aristotle/issues/12)

| 12 月 1 日执行环境 | 结果 | 验证范围 |
|---|---|---|
| PostgreSQL 17 + pgvector，按用例隔离 schema | 215 项集成测试全部通过 | 真实迁移、持久化、权限、并发、日期边界及发布入口 |
| Vue / Vitest | 3 个文件，21 项通过；生产构建成功 | 学习状态、任务流程和布局逻辑 |
| Chromium + 打包的 Vue + API | 3 个端到端场景全部通过 | 新版掌握、早期诊断和私人 PDF；生成模型使用受控响应 |
