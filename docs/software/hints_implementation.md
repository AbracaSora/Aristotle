# 平台提示与独立证据实现核对（C 批）

本批核对 [SM-73、74、76、78、91](backend_implementation_plan.md)、[练习规则](../requirements/point_practice.md)第 3 节提示与独立作答、第 4 节变式、第 6 节取样，以及[画像权重](../requirements/student_portrait.md)、[平台提示](backend_api.md)和[助手边界](architecture.md)。

## 接口契约

`hint_routes.install(app)` 挂载两个学生接口，无请求体：

- `POST /api/v1/tasks/{task_id}/hints/{question_key}`：本人当前未交普通知识点卷。
- `POST /api/v1/ai-practices/{practice_id}/hints/{question_key}`：本人 ready 状态个人加练中的未交题。

返回 `{question_key, hint, replayed}`。重复成功请求重放已保存提示，不重复调用模型。非本人/不存在返回 404，题目不属于普通任务、已交、作废、变式、生成中或已结束返回 409。最终小测没有提示接口。无变式提交前解析输出。

成功提示按原题 key 去重，保存至 `Task.decision.hinted_keys` 或 `PracticeSheet.rules.hinted_keys`；同处的 `hint_results` 保存重放内容，`hint_pending` 保存有 180 秒期限的生成令牌。失败释放令牌，不加入 hinted_keys。学生写锁内认领，提交事务后才调用已有真实 provider adapter；模型返回后重新加锁、刷新任务并核对权限、当前卷、提交状态和令牌，模型调用期间交卷的迟到提示不能写入证据或返回正文。原作答接口无需等待外部 I/O。

模型输入只有本题题干与选项，不传标准答案、解析、其他题或私人资料。输出严格校验 hint 字段，最多 800 字，拒绝包含原答案文本、原解析和独立 A-H 选项标记。沿用服务开关、供应商超时/重试和持久化调用额度。模型失败返回脱敏 502。

## 资格与画像

原卷分数、原始 total/correct 不变。画像中普通卷或个人加练「使用有效提示且答对」权重乘 0.5；提示后仍答错权重为 1。变式原有来源系数 0.5 不额外降权。客户端 used_hint 和聊天内容不作为证据。

每轮独立正确原题集合为「原答正确且未提示」并上「对应独立变式正确」；按不同原题去重，不跨轮拼分。小测准入仍按原卷正确或同轮错题已订正，与独立资格分开。提示后原答正确题可申请变式，仍不进入错题集合。

`ProgressDetail` 新增：

- `independent_correct_count`：当前轮独立正确原题数。
- `supplemental_question_keys`：当前轮提示后正确、尚未通过变式补证的原题。
- `qualification_papers`：历史达标卷的 task_id、independent_correct_count、total；已有 ai_test.passed_test_id 保留最终小测永久资格依据。

`correction_question_keys` 继续仅表示待订正错题。成功变式的有效提交时间参与 updated_at。后续低分卷保留历史资格与对应卷依据；未交卷和其他轮次不得贡献当前轮独立正确数。

## 核验与限制

新增行为回归覆盖五次有效提示后的 12/12→独立 7、小测准入与先修分离、补一道变式后独立 8、历史达标低分后保留、订正推进更新时间、正确/错误权重、失败不扣证据、提示重放、跨账号、无效题目、停用、重复生成、模型返回前已交卷、超时令牌重试、泄露答案文本拒收、个人加练和变式边界。

隔离测试使用 SQLite、httpx.MockTransport，仅验证后端接口与证据行为，不代表真实模型质量或 PostgreSQL 并发压力验收。原文语义级答案泄露不能只由字符串校验完整证明；已有硬校验与模型指令不能代替真实服务内容评审，保留该质量边界。没有使用业务记录或调用付费模型。

分模块测试结果与整套质量护栏由本次主验收汇总；此文件不宣称人工签字或生产验收。C 批新增 Python 源码结构指标已逐文件调用项目 inspect_source 核验，无 TH-01～TH-07 超限。Ruff 检查与格式化完成。全仓 mypy 当前报 `record_history.py:154` groups 缺少类型标注（其他批次文件，已交主验收处理）。
