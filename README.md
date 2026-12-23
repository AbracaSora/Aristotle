# Aristotle 408

[团队交接与运行方法](docs/software/student_backend_handoff.md) · [更新日志](docs/software/CHANGELOG.md) · [接口文档](docs/software/backend_api.md) · [测试与部署](tests/run_checks.md) · [安全对照](docs/software/security_baseline.md)

Aristotle 408 帮助学生按知识点练习计算机考研四科。学生在地图上自主选点，完成练习、订正与小测，在学习记录中按轮回看作答。学习助手可按授权查阅本人的进度或笔记。

## 课程演示服务器

在已配置的 `codex/server` 工作目录中，先停止旧服务并备份数据库，再执行以下命令。启动脚本会同步依赖、构建网页、迁移数据库并启动 API 和后台任务。已有数据库无需重新导入演示数据。

```bash
git pull --ff-only origin codex/server
bash code/start.sh
```

默认端口为 5173。自定义端口、首次部署和健康检查见[服务器部署说明](docs/software/deployment.md#课程演示服务器codexserver-分支)。

如需同步新版题库，先用 Ctrl+C 停止旧应用，保留原 PostgreSQL 容器和 .env。在 codex/server 分支执行以下两条命令。

```bash
git pull --ff-only origin codex/server
bash code/update-aristotle-server.sh
```

脚本在 ~/aristotle-backups 下备份并检查归档目录。核对目标库和题包后输入 APPLY，脚本会执行迁移、发布并启动服务。自定义端口可在第二条命令前加 PORT=8080。发布冲突时保留原卷并检查报错，勿清空数据库。

## 本地启动

准备 Python 3.12、uv、Node.js 22 和运行中的 Docker。在仓库根目录执行以下命令。

```bash
uv sync --locked --python 3.12
npm ci --prefix code/frontend
uv run python scripts/run_learning_space.py
```

打开 [学习地图](http://127.0.0.1:5180/) 注册学生账号。[模型设置](docs/software/deployment.md#模型服务配置)由后端和管理员管理。已有数据库请先读[迁移说明](docs/software/postgresql_migration.md)。

**先核对课程版本。** 内置四科的 203 个知识点使用旧版逐题流程。新版整卷练习需要为知识点发布四维小测蓝图和充足题目。[用隔离样例验证新版](docs/software/student_backend_handoff.md#如何验证新版)无需修改业务库。

## 团队入口

| 想了解什么 | 从这里开始 |
|---|---|
| 学生怎么练习，怎样取得资格 | [练习、订正与小测](docs/requirements/point_practice.md) · [学生画像](docs/requirements/student_portrait.md) |
| 前后端怎样对接 | [联调清单](docs/software/student_backend_handoff.md) · [API 契约](docs/software/backend_api.md) · [OpenAPI](docs/software/openapi.json) |
| 如何启动服务和处理数据 | [后端设计](docs/software/backend_technical_proposal.md) · [部署与回滚](docs/software/deployment.md) |
| 如何复验 | [测试用例](tests/README.md) · [质量报告](docs/software/code_quality.md) · [代码评审](docs/software/code_review.md) |

## 实机与测试演示

[运行当前学生端演示](docs/media/README.md#一键运行学生实机演示) · [历史演示视频](docs/media/README.md) · [安全与测试报告包](docs/reports/aristotle-security-testing-20261209.zip)

<details>
<summary>早期原型演示与学习记录更新</summary>

2026 年 10 月的「栈」演示展示如何用不同认知维度的题目观察学习表现。旧版初诊和自动推荐已从当前学生端移除。

[![栈知识点实机演示：诊断、认知目标、反馈调整与新题复测](docs/media/stack-learning-flow.gif)](docs/media/stack-learning-flow.mp4)

| 教育学概念 | 在这段流程中的作用 |
| --- | --- |
| **布鲁姆认知过程维度** | 理解题已有支持、应用证据不足时，选取推演操作的应用任务；标签用于目标与选题，不直接作为学生能力等级。 |
| **知识空间的先修约束思路** | 先修“线性结构”已有证据，再安排“栈”的学习；当前采用先修图规则基线。 |
| **基于多题证据的诊断** | 答对一道题仍显示证据不足；理解、应用分别统计，未覆盖的维度保留不确定性。 |
| **形成性评价的反馈调整思路** | 作答暴露困难 → 提供解析与资料复习 → 用另一组题重新收集证据；阅读完成不直接增加掌握分数。 |

### 学习记录更新（2026-12-16）

[查看全部更新，包括学习地图、预设练习、小测和后端改动](docs/software/CHANGELOG.md)

统计区去掉了多余的外框，认知分布与正确率并排展示，点击科目可查看章节表现。作答记录仍在统计下方，页首新增带条数的直达入口。题目默认只显示对错图标和一行题干，展开后可查看时间、标签、答案和解析，也可直接反馈问题。

## 课程流程记录（2026-11-26）

旧版流程与验证记录可查[当时的 README](https://github.com/AbracaSora/Aristotle/blob/336ab2b/README.md#课程流程记录2026-11-26)。

</details>

## 产品定位

408 备考覆盖数据结构、计算机组成原理、操作系统和计算机网络。针对薄弱点不清、复习路径固定、个人讲义与练习脱节的问题，Aristotle 408 计划结合知识空间理论诊断掌握状态，利用 LLM 为题目提出布鲁姆认知标签，经人工审核后用于知识点内的选题和学习反馈。学生自主选择学习路径，系统根据已选知识点的作答表现调整练习，帮助学生从概念理解走向应用与分析。

首批计划邀请 **30—50 名学生**试用，首版暂定于 **2026 年 12 月**发布，具体范围与日期随课程排期和开发进度调整。完整背景、5W1H 分析和评估方式见[问题定义与产品描述](docs/requirements/problem_definition.md)。

## 需求文档

| 文档 | 内容 |
| --- | --- |
| [问题定义与产品描述](docs/requirements/problem_definition.md) | 目标用户、痛点、方案、评估方式与交付计划 |
| [功能需求规范](docs/requirements/functional_spec.md) | 系统角色、功能分解、LLM 认知标签规则、用例验收与领域模型 |
| [非功能需求规范](docs/requirements/nonfunctional_spec.md) | URPS、安全隐私、标签质量与可测量的验收目标 |

以下为立项阶段的目标。两份需求规范对应 [issue #5](https://github.com/AbracaSora/Aristotle/issues/5)，并纳入 [issue #6](https://github.com/AbracaSora/Aristotle/issues/6) 的认知标签建议。目前为待课程评审的需求分析稿，指标是设计目标，尚无功能或学习效果验证结果。

<details>
<summary>项目原始规划、仓库结构与团队分工</summary>

## 首版规划

先以**数据结构的部分章节**验证完整学习流程，再逐步扩展至其他科目；具体章节在需求分析阶段确定。

| 能力 | 首版计划 |
| --- | --- |
| 知识诊断 | 结合知识点、先修关系和多次作答，估计掌握状态与薄弱点 |
| 题目认知标签 | LLM 结合题干、答案和解析提出布鲁姆标签与理由，人工审核后发布并保留版本 |
| 自主选点 | 学生决定练哪个已解锁的知识点，系统根据本点历史表现调整重练和复习的题目配比 |
| 个人资料 | 支持文本型 PDF 或粘贴讲义，将内容关联到预设知识点，保留来源位置 |
| 知识点练习 | 保存作答并给出反馈，按[分阶段练习规则](docs/requirements/point_practice.md)区分首练、重练、复习和小测 |
| 学习记录 | 保存作答与进度，展示知识点及认知维度的证据，学生可按需生成整体报告 |

内容准备：**知识点与题目录入 → LLM 候选认知标注 → 人工核验答案、解析和标签 → 发布题库**。

当前学生流程为 **选择章节 → 进入已解锁知识点 → 作答与反馈 → 复习订正 → 核对先修进度和学习记录**。已发布课程通过最终小测确认掌握。不上传个人讲义也能使用公共题库学习。

首版重点覆盖**记忆、理解、应用、分析**四类认知目标；完整分类保留“评价、创造”，相关开放活动及人工评价作为后续增强。首版暂不覆盖全部 408 题型、扫描件识别、复杂主观题自动评分和社交排行榜。

## 自适应学习思路

- **知识空间**：依据知识点及先修关系约束可能的掌握状态，识别当前状态下适合继续学习的内容；不将一次答错直接等同于未掌握。
- **布鲁姆标签**：描述题目要求的认知活动，不等于难度或学生实际能力。不仅展示标签，还用于设置关卡目标、筛选题目和生成下一步建议；不能凭一次答对就认定学生达到某级认知能力。
- **个性化练习**由学生主动发起。掌握前重练、掌握后复习都只在本知识点内按薄弱认知维度配题。最终小测使用统一蓝图。
- **辅导 Agent 只做答疑**。模型按需调用只读工具。认知标注、正式组卷、提示、判分和资格计算由平台独立处理。模型服务需要支持 OpenAI 兼容的函数调用。[接口与验证边界](docs/software/backend_api.md#答疑工具与查询权限)

使用独立测评题检查诊断效果，并记录薄弱点前后测表现、关卡完成情况与用户反馈；另用双人独立标注、分歧裁定后的题集评测 LLM 标签质量。两类评估分开进行：标签一致率高不代表学习收益已成立，关卡进度也不代表掌握程度。具体口径见非功能需求规范。

## 仓库结构

沿用课程建议的文档、代码、测试分层结构：

```text
.
├── docs/
│   ├── requirements/     # 问题定义、需求规格、用户故事与验收标准
│   ├── algorithm/        # 理论调研、证据统计与选题算法
│   ├── software/         # 原型、系统架构与接口设计
│   ├── mgmt/             # 分工、沟通与风险管理
│   └── retrospection/    # 迭代复盘
├── code/
│   ├── frontend/         # 学习界面与交互
│   ├── backend/          # API、资料处理与数据存储
│   └── core_engine/      # 可独立测试的诊断与选题逻辑
└── tests/
    ├── unit/             # 单元测试
    └── integration/      # 集成测试
```

[测试用例与运行方法](tests/README.md) · [用户测试记录表](tests/Aristotle_agent_demo_user_test.md) · [部署与回滚](docs/software/deployment.md) · [十二月迭代记录](docs/retrospection/2026-12-delivery.md)

## 开发里程碑

以下周次对应课程的 17 周安排，具体日历日期以课程进度为准。

| 阶段 | 课程周次 | 主要交付 |
| --- | --- | --- |
| 分析 | 第 1—2 周 | 用户调研、问题定义、功能与非功能需求 |
| 设计 | 第 3—6 周 | 评审领域模型与功能分解，设计认知标注规则、交互原型、技术方案及沟通和风险计划 |
| 开发 | 第 7—10 周 | 资料处理、LLM 标注与审核、自主选点、组卷及学习反馈的完整流程，代码质量检查 |
| 测试 | 第 11—13 周 | 单元与集成测试、标签与内容质量评测、URPS 检查、小组交叉测试及缺陷修复 |
| 发布与迭代 | 第 14—17 周 | 部署、试用反馈、迭代复盘与作品答辩 |

## 团队协作与开发说明

团队拟按前端体验、后端服务、学习引擎、测试与集成划分工作，具体负责人待在项目管理文档中确认。协作约定为使用 Issue 跟踪任务，通过分支和 Pull Request 提交变更，经评审后合并；功能变更同步更新相关文档和测试。

</details>
