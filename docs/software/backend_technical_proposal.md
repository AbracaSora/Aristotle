# 后端技术方案与数据流

FastAPI 接收请求并校验身份，Pydantic 校验请求和模型输出。SQLAlchemy 通过 psycopg 访问 PostgreSQL，Alembic 管理迁移，pgvector 保存检索向量。SQLite 用于隔离测试、旧库导入和独立的删除日志。部署拓扑见[部署与恢复](deployment.md)，原始设计见[架构说明](architecture.md)。

## 本地四科练习题库

[题包装载器](../../code/backend/aristotle_backend/practice_bank.py)将 [4,222 道 AI 补充题](../../code/backend/practice_bank.json)与原 650 题合并为 4,872 道普通练习题。按原始来源，共有 4,849 道 AI 题和 23 道真题改编题。9 道诊断补充题不进入正式练习池。

正式课程使用 `408-course-v1`。经项目负责人授权，本期先启用待审题。接口中的 `review_status=published` 表示已上架，原始 `pending_review` 保留在来源标题、源文件与发布记录中，人工审题尚未完成。新题版本和预设版本各自递增，保留旧卷和旧答案。开发空库仍可自动初始化 `demo-seed`，正式发布拒绝混入该数据集。

### 发布与回退

1. 备份目标 PostgreSQL 库，在备份副本上执行 `uv run python -m aristotle_backend.migrations` 并核对原表行数。
2. 运行 `uv run python -m aristotle_backend.bank_release` 查看题包摘要、来源和待审数量。默认不连接数据库。
3. 核对目标连接、题包和在途试卷后，在已迁移的目标库运行 `uv run python -m aristotle_backend.bank_release --apply <已核对的摘要>`。发布器在同一事务内写入题目、课程与发布记录。摘要不符、版本冲突、题量不足或换版受阻时回滚。
4. 用下文的就绪接口核对目录，再以学生身份领取普通卷，核对 `dataset`。部署后需回退时先停止写入，保留当前库，在新库恢复发布前备份并核对增量作答，验证后切换连接。

| 入口 | 先修 | 小测配比（记忆、理解、应用、分析） |
|---|---|---|
| DS-basics → DS-list → DS-stack | 按箭头逐点解锁 | 2/2/1/1、1/2/2/2、1/2/3/2 |
| CO-system、CO-radix | 均可直接进入 | 2/2/2/2、1/2/3/3 |
| OS-basics、CN-basics | 均可直接进入 | 2/2/2/1、1/2/2/2 |

上表列出七个联调示例。四科共 203 个点，每点 24 题，四维各 6 题。首练每维抽 3 题，重练最多从一维抽 6 题。抽题时优先选未见题，单卷内不重复。最终小测另按各点的配比生成 6～10 题。当前配比尚未经教师评定。维护者可通过 `GET /api/v1/admin/curriculum/readiness` 检查 203 项的 `all_allocations_ready`。具体断言见[题库回归](../../tests/integration/curriculum/test_demo_practice.py)。

## 谁写入数据，谁使用数据

| 环节 | 写入与一致性 | 读取和用途 |
|---|---|---|
| 内容发布 | [课程发布](../../code/backend/aristotle_backend/curriculum_publication.py)校验先修关系、版本和题量，冻结题目、预设集合及蓝图。更新前检查在途卷并保留已开放资格。 | 地图只读已发布目录。新建练习使用当前版本，已领取的卷保留原题序、选项与判分依据。 |
| 普通卷 | 领取时保存任务和题目快照。保存整份草稿校验版本，交卷后才写入作答。重试复用原提交标识。 | [进度计算](../../code/backend/aristotle_backend/adaptive_history.py)按同一轮的原题归集答题、提示和变式，分别提供原分、先修资格和小测资格。 |
| 订正与加练 | [订正](../../code/backend/aristotle_backend/adaptive_corrections.py)绑定原任务及原题。个人加练独立创建、逐题提交。 | 变式补充原卷证据，原卷分数不变。加练进入本人学习记录与画像，不能补原卷资格。 |
| 最终小测 | [小测](../../code/backend/aristotle_backend/final_papers.py)按蓝图检查生成结果。交卷时由程序判分并保存掌握证据。 | 反馈在判分之后生成，延迟或失败不影响分数。后续答错保留在记录中，已获掌握和开放资格继续有效。 |
| 画像与报告 | 按有效作答重建四维统计，保留原始次数。学生主动生成报告时冻结输入与截止时间。 | [配题](../../code/backend/aristotle_backend/adaptive_selection.py)根据画像分配本点重练和复习题。报告读取最近成功版本，新任务失败保留旧结果。 |
| 个人资料 | 学生手选章节或知识点。导入进程提取片段和来源位置，按授权建立索引。改变范围或撤权后清理相关派生数据。 | 资料页支持关键词、语义和混合检索。答疑由 LangGraph 按需调用只读工具，复用向量索引与混合排序，解释、向量化和外发查询分别授权。加练按独立许可选取片段。资料内容不能修改知识图、题库或成绩。 |

## 平台与模型的边界

[LangGraph 助手](backend_api.md#答疑工具与查询权限)可以直接回答，也可以调用只读查询工具。学生身份由服务端绑定。模型根据问题选择查询，程序校验权限并记录调用顺序。聊天中生成的练习只显示在对话中。

正式出题、提示、报告和认知标注由平台单独发起。模型调用前预留额度，调用期间释放数据库事务，写回前重查任务、版本和授权。标注先进入候选区，需人工审核后才能发布。后台进程和模型切换见[运行配置](deployment.md#模型服务配置)。

## 规则与验证

- [练习与小测](../requirements/point_practice.md)定义答题门槛与抽题算法。[学生画像](../requirements/student_portrait.md)说明权重和报告输入。
- [接口文档](backend_api.md)列出版本冲突、幂等重试及失败处理。[学生端交接](student_backend_handoff.md)提供两版数据的验证方法。
- [旧版数据流与推演](https://github.com/AbracaSora/Aristotle/blob/336ab2b1b90c868fe757a86cb49007f1007e5ba6/docs/software/learning_state_and_data_flow.md)和[隔离库轨迹](learning_state_trace.json)保留早期行为，供排查历史记录。

## 参考

- [项目功能规范](../requirements/functional_spec.md)、[非功能规范](../requirements/nonfunctional_spec.md)
- [FastAPI 官方教程：校验、依赖、数据库、测试及 OpenAPI](https://fastapi.tiangolo.com/tutorial/)
- [SQLAlchemy 2.0：Session 和事务边界](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)
