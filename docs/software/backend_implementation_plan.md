# 后端集中实施与复核清单

以本地 master 4b49292 的工作区增量为起点。每批动手及恢复上下文时重读本表、对应原文、现有实现及失败用例，再更新证据。业务规则如需变化先停在该项，不用旧接口行为反推新版需求。后续已授权本地数据库迁移、客户端接入和会话模型验证，见[联调记录](learning_integration_check.md)。未变更生产数据、计费和远端历史。

唯一业务依据为[学习全流程审查](learning_lifecycle_review.md)、[知识点练习](../requirements/point_practice.md)、[学生画像](../requirements/student_portrait.md)、[授权契约](backend_api.md)、[助手边界](architecture.md)。旧版无蓝图保留兼容，不给题库编造内容，不用用户记录凑测试。

| 批次 | 规则和代码边界 | 必验场景 |
|---|---|---|
| A 发布、草稿 SM-85/86/87/89 | curriculum、curriculum_publication、practice_sheet。发布前检查 v4 蓝图。保留同一已发布点的开放权限，预设换版不能丢在途答案。交卷核对草稿版本，已成功请求可重放。 | 双学生换图、已解锁未开始、已掌握、同卷两设备、未交卷换版、发布检查 |
| B 小测与变式 SM-88/90 | final_papers、final_generation、curriculum_routes。6～10 四维统一蓝图，100% 通过。失败不占正式卷号，排除最近有效试卷，慢请求、超时、撤销和迟到写入有界。通过或重开后未交变式失效。 | 失败夹在两卷中、重复原题拒收、重复交卷、通过后旧变式、原 9 题续做与新 6 题复习 |
| C 提示与证据 SM-73/74/76/78/91 | adaptive_history、adaptive_corrections、提示路由。提示仅限未交普通卷与个人加练，成功后写 Task.decision 或 PracticeSheet.rules 的 hinted_keys。原分不改，独立达标按同卷原题去重，提示后正确画像权重暂用建议 0.5，错答 1。 | 12/12 中五次有效提示，独立 7 不开放后继，小测可开；一道对应变式后 8 达标；不得因聊天、失败、重复提示误扣。订正更新时间、跨轮证据 |
| D 学习记录、报告和助手 SM-77/79/84 | 以任务和试卷区分轮次，变式挂原题。个人加练只计已交题。时序重建，整体报告主动请求，仅展示最新成功报告。答疑由 [LangGraph 只读工具](records_implementation.md#答疑工具与查询权限)支持，无跨题记忆，不写学习状态。 | 7/12 + 五道变式 + 7/8 + 8/8 + 0/6 得 4 轮 39 次；个人加练部分退出；并发报告、失败、隔离、聊天出题无记录 |
| E 资料与加练 SM-75/80～83 | 手选多章或多点，PDF 20 MiB/100 页、文本 2 万字符，本地抽取，不用 LLM 归类。向量化、问答、加练分用途许可，自动索引只处理单文件，超 200 分批，撤销复核。个人加练默认 3 题、1～20，按需带本点画像和本人授权相关片段。 | 无授权零外发、事后授权、删除改关联、跨账号、无资料降级、变式小测无材料、不新增公共库 |

## 共享接口与核验顺序

- 个人加练模型请求在真正发出前由 material_practice.practice_context(db, row) 提供可选补充字典，包含本点画像和可用片段。仅普通个人加练调用，禁止把私人片段固化到题卷上下文。失败可退回知识点示例。
- 跨模块读取提示记录统一使用 hinted_keys。新路由模块各自提供 install(app)，在 app 工厂集中挂载。报告使用现有 ServiceJob，材料扩展使用迁移 0008，开放权限使用 0009。
- 先运行分模块回归，再运行整套测试、接口快照、护栏和补丁复验。临时库、模拟模型、真实服务分别报告。复核时对照每一行的必验场景，不以通过数量代替验收。

## 验收记录

以下对应本地后端与隔离库。接口联调见[交接文档](student_backend_handoff.md)，检查结果见[质量报告](code_quality.md)。

| 批次 | 实现与实测结果 | 主要回归用例 |
|---|---|---|
| A | publication_access 与 curriculum_progress 保留仍在发布的已开放点，包括已掌握和未开始的点。新账号跟随新图。预设换版遇到在途普通卷返回 422，原卷仍可交。practice_sheet 拒绝覆盖新草稿的旧提交，返回 409 且不计分。资源实测见下。 | [发布与草稿](../../tests/integration/curriculum/test_lifecycle_integrity.py) |
| B | final_papers、final_generation 将失败回执与正式卷分开。同一请求重放，换请求重试仍排除最近有效卷。超时可重试，通过或重开终止未交变式。掌握前已有 9 题卷可继续，新复习卷为 6 题。 | [卷号和变式](../../tests/integration/curriculum/test_lifecycle_integrity.py) · [跨模块回放](../../tests/integration/curriculum/test_lifecycle_connections.py) |
| C | 12 题全对且 5 题用提示时保留满分，可以小测，独立答对仅 7 题。对应变式通过后达到 8 题，取得先修资格。重复提示、失败和聊天不额外扣权。提示后正确权重暂设 0.5，错误仍为 1，教学效果待验证。 | [提示与补证](../../tests/integration/curriculum/test_platform_hints.py) · [实现说明](hints_implementation.md) |
| D | 首练 7/12 加 5 次变式，随后小测 7/8、8/8 和复习 0/6，合计 4 轮 39 次，掌握保留。加练中途退出仅计已交题。报告显式生成，失败或迟到不覆盖较新的成功报告。聊天出题不新增学习记录。 | [记录与报告](../../tests/integration/test_learning_records.py) · [实现说明](records_implementation.md) |
| E | 新上传入口手选范围，本地解析，按用途授权。单文件 205 段分 26 批，撤权后停止调用和写回。个人加练临时读取本人允许的相关资料，检索不可用时仍可出题。变式和小测不携带私人资料。本阶段未引入公共知识库。 | [资料与索引](../../tests/integration/curriculum/test_material_scopes.py) · [实现说明](materials_implementation.md) |

### 上线前仍需核对

1. **SM-85 内容准备**。在空白临时库导入仓库 resource-demo-ed5b5bec955a，得到 203 点、650 道目录题和 9 道补充题。管理接口 `GET /api/v1/admin/curriculum/readiness` 所用的同一检查函数返回 total=203、legacy_count=203、ready_count=0。外部部署库未采样。逐点配置四维小测蓝图，首练每维至少 3 道，覆盖全部合法抽题组合每维至少 6 道。核对 first_ready、all_allocations_ready 后，再用实际发布题目验收。保留旧无蓝图行为，未自动改题、扩题或替换原图。
2. **环境与客户端**。本机开发库已备份、试还原并迁移至 0009，客户端已接入。其他环境部署前备份，运行 `uv run python -m aristotle_backend.migrations` 应用 0008、0009，并运行 `uv run python -m aristotle_backend.import_worker` 消费导入和自动索引。按[接口契约](backend_api.md)接入新入口和草稿版本号。旧导入入口仍可按历史流程使用。
3. **校验边界**。自动化测试使用模拟响应。已另行验证 [Micu 直连](records_implementation.md#micu-直连验证)、本地 BGE 和浏览器单点流程。部署环境的模型可用性、语义检索、题目等价性及报告准确性仍需独立评测。
