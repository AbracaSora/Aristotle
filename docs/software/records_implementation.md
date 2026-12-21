# 学习记录、整体报告与只读助手实现契约

依据 backend_implementation_plan.md D 批 SM-77/79/84，以及 point_practice.md、student_portrait.md、architecture.md 的现行规则。新增模块入口 `learning_records.install(app)`，应用工厂负责挂载。报告复用 ServiceJob。学习助手接入知识点页面，不增加学习业务表。

| 接口 | 行为 |
|---|---|
| GET /api/v1/learning-records | 学生本人，knowledge_id 可选，offset≥0、limit 1～100。倒序按整轮分页；total 是轮数，attempt_count 含关联变式的实际次数。摘要不带题目。 |
| GET /api/v1/learning-records/{round_id} | task:任务ID、practice:加练ID、final:小测ID。返回冻结顺序的题目、选项、选择、答案、解析、提示标记及原题下历次已交变式。其他账号返回404。 |
| GET /api/v1/me/learning-report | 只读本人最新成功报告或null，不调用模型。保留 generated_at、data_cutoff。 |
| POST /api/v1/me/learning-report | 显式请求，request_id 幂等；返回202及任务ID、状态。新请求重新从有效作答重建完整时序。 |
| GET /api/v1/me/learning-report/jobs/{job_id} | 本人报告任务当前状态和脱敏错误编号；他人或其他种类任务返回404。无历史报告列表。 |
| POST /api/v1/learning-assistant | 传 message，可指定 knowledge_id。可选 exchanges 是当前话题至多 8 轮 question/response，服务端不保留。本人普通卷或个人加练未交题只发送题干和选项。已交题可提供作答和解析。可选 include_statistics 和 include_materials 均需指定当前知识点。返回 answer、sources、tool_trace 和 references。 |

普通轮以 Task 和冻结题目集合核对，未提交完整的课程卷不计；小测仅取 submitted。个人加练仅已判分题有效，ready/completed/abandoned均保留已提交题。变式以 correction_task_id/correction_key 关联原卷原题；旧订正任务沿 corrects_attempt_id 回挂。原分保持不变。corrected 只计原错题；提示后答对的可选补证另列 optional_hint_total/hint_supplemented。复习、小测、个人加练不产生待订正要求。

原题选项身份来自该版本 StandardQuestion 或原字符串选项，按冻结 option_orders 展示；图谱题采用提交时的显示位置ID。提示仅取 Task.decision / PracticeSheet.rules.hinted_keys，聊天不推断提示使用。变式与原题均保留真实次数，不把画像权重当作实际题数。

报告输入保留各次有效作答的轮次、时间、知识点名称与标识、认知维度、来源、提示与对错，并给出科目和章节的原始统计及知识点各维度的加权统计。超过20万字符时依次按轮、月、年、全时段聚合；每组保留所有作答数、正确数、最早/最晚时间、点/维度/来源/提示分类，不丢早期记录。极多独立分组时改用列式编码，保留相同信息。聚合粒度随请求提供，不能据全时段数据声称轮次趋势。

请求时冻结数据截止及输入；以用户行锁分配单调请求时间，确定性任务ID防跨账号碰撞和重试重复。工作线程原子领取，重复执行不再外发；成功结果各自保存，读取始终按请求顺序选最新成功，迟到旧成功及新失败均不能替换较新的成功报告。失败保留脱敏状态，不改成绩与资格。模型调用前、重试前及返回后复核学生角色。无作答时输入为空，不能把无样本当成弱项。

助手不持久化对话。每次请求独立创建工具权限和查询结果。不提取聊天题目、不记成绩、不写任务/画像/提示/报告，不提供未交小测或未交变式上下文。模型调用审计与额度仍由已有 providers 处理，这些审计不属于学习记录。

## 答疑工具与查询权限

[请求入口](../../code/backend/aristotle_backend/record_chat.py)只组装当前话题、已发布知识点和获准查看的题目。勾选个人数据只开放相应查询，首条模型消息不预填时序、个人统计或资料正文。请求中没有知识点时，只能直接对话。

[LangGraph 状态图](../../code/backend/aristotle_backend/tutor_agent.py)从 model 节点开始。模型可以直接给出回复，也可以返回原生 `tool_calls`。服务端校验整批请求后，read 节点按顺序执行函数，每条结果用 `tool_call_id` 对应原请求。结果交给 model 节点，模型可根据新证据继续查询。最终纯文本或兼容的 JSON answer 都通过同一回复校验。屏幕上的查询顺序由程序记录，模型不能自填。

| [查询函数](../../code/backend/aristotle_backend/tutor_tools.py) | 调用条件 | 返回范围 |
|---|---|---|
| knowledge_graph | 指定已发布知识点 | 本点直接前驱和后继的名称，不暴露试卷、题目或其他学生数据 |
| learning_progress | 允许参考学习记录 | 本人本点的实际进度、先修达标、掌握、能否参加小测。资格直接读平台计算结果 |
| learning_statistics | 同上 | 按认知维度统计有效答题数、答对数、加权正确率和薄弱项 |
| learning_timeline | 同上 | 本点有效作答的时间、来源、认知维度、提示与对错，沿用时序聚合规则，排除题干、答案和解析 |
| search_materials | 允许查询资料，且文件已授权用于解释 | 仅本人、本点或所属章节。每次输入最多 120 字关键词，返回最多 3 段及标题、位置。无命中时为空，不调用向量模型 |

学生和知识点标识由服务器绑定，模型不能指定账号、读取范围或执行 SQL。每次读取、模型请求及重试前和模型返回后复核身份与来源。已检索片段通过内容指纹和授权版本复核。切题清空本题对话和两个开关。取消授权后停止回传旧对话，包含个人摘录出处的回答保留在当前界面，后续请求不重发这段回答。当前话题的历史消息始终按用户输入处理。关闭图的外部追踪，不使用持久化检查点。

每次提问最多调用 5 次工具，至多 6 次模型决策，防止循环消耗。重复查询、重复调用编号、未授权名称、非法参数整批拒绝。各轮共用原总时限和账号配额，每次模型请求经原模型适配器审计。资料和对话原文不进入模型审计记录。上线需核实目标服务支持原生函数调用。

### Micu 直连验证

本机预览与独立 PostgreSQL 测试库均由应用通过 HTTP 直连 Micu。默认模型为 `deepseek-v4.1-flash`，向量模型为本地 `bge-m3:latest`。在隔离库通过管理员接口选择 `glm-5.3-flash` 后，知识图工具和最终回答的两条调用审计都记录该模型。备选模型只验证了答疑。[脱敏结果](quality_evidence/micu_models.json) · [管理员配置](learning_space_implementation.md#模型服务配置)

| 场景 | 实际结果 |
|---|---|
| 先查资格，再按需查笔记 | 首次回答混淆后继和小测门槛。工具拆分 `qualifies_as_predecessor` 与 `quiz_eligible`、`quiz_rule` 后，在原五题兼容样例复测，助手正确说明需完成全部预设题，随后引用授权笔记中的蓝色餐盘架。除调用审计外，30 张映射表内容不变。 |
| 新规则 12 题普通卷 | 自编练习答对 11 题。模型先查进度再查知识图，回答可解锁后继、仍需完成错题变式订正才能小测。个人加练与订正分别生成 1 题，提交订正后原始正确数仍为 11，小测资格变为可用。 |
| 提示、组卷、反馈和报告 | 练习提示和整体报告生成成功。首次验证脚本漏传 `rules`，接口返回 422 且没有发出模型请求。在独立普通卷全对样例补齐请求后，小测生成 8 题，四个认知维度各 2 题，交卷后反馈生成成功。 |
| 资料和候选标注 | BGE 生成索引并检索到 1 条语义命中。Micu 返回带 1 个出处的解释和需人工审核的标注候选，未增加学习证据。 |

以上使用自编样例，生成题按服务端答案键机械提交。核对的是请求、响应结构、资格与记录，未独立评定生成题的内容质量或教学效果。

### 如何复验

- 执行 `uv run --locked python -m pytest -q tests/integration/curriculum/test_tutor_agent.py`。用受控模型协议核对分支、拒绝越权、撤权、配额、错误输出与未交题限制。图执行和数据库查询使用实际代码。
- 在 `code/frontend` 执行 `npx playwright test --config playwright.mastery.config.ts --workers=1`。客观核对选题、授权、工具结果、出处与撤权后追问。浏览器套件使用独立数据库和受控响应。
- [会话转交与机器检查结果](quality_evidence/tutor_agent.json)记录了三条自编问题。例题先问小测资格，若未解锁再请助手查笔记。实际顺序为 `learning_progress → search_materials`。数据库返回小测未解锁，笔记第 1 段给出蓝色餐盘架的例子。测试用的是独立五题夹具，不能据此推断正式题量。
- 历史对照中由 Codex 会话逐轮转交生成决策。三次请求共有 7 条模型调用审计，对照前后 30 张其他映射表的内容均相同。当前预览使用上文的 Micu 直连配置。
- 管理配置回归用 `uv run --locked python -m pytest -q tests/integration/test_model_selection.py tests/integration/test_admin_model_limits.py`。在 `code/frontend` 运行 `npx playwright test tests/e2e/model-settings.spec.ts --workers=1`，验证管理员保存、状态回显、重载、恢复默认以及保留重试次数。常规自动化测试不调用付费服务。

## 本题答疑验收范围

[已确认的助手边界](architecture.md#当前辅导助手边界2026-12-17-设计决定)与[学习记录使用条件](../requirements/student_portrait.md)是依据。平台核验本人身份、知识点、试卷和授权，模型可以按需规划查询。

| 学生操作 | 要核对的行为 | 本机复核 |
|---|---|---|
| 未交卷时问“屏幕上的第一项是什么意思” | 同一题的选项顺序、编号及文字与试卷一致，模型输入不带标准答案或解析。 | [答疑测试](../../tests/integration/curriculum/test_lifecycle_connections.py)和[平台提示测试](../../tests/integration/curriculum/test_platform_hints.py)曾在试卷 B、A 与模型 A、B 时失败。修复后两条路径均通过，同一卷 12 题另行逐题比对通过。 |
| 未交题的模型回复直接给出选项 | 在输出端校验常见直报选项形式，不能只检查发给模型的数据。交卷后仍允许讲解。 | 受控响应“答案是 A”原样返回的情况已复现并修复。规则不保证识别暗示、推导、改写或用户自行粘贴的题目。 |
| 第一题勾选参考学习记录，换题后再问“给我提示” | 核对两次的轮次和题目标识。第二次不带前题问答和统计选择，不发起平台提示或交卷。 | [浏览器回归](../../code/frontend/tests/mastery/tutor.spec.ts)使用临时库和受控模型，两题均完成界面发送、后端处理和回复展示。 |
| 在聊天中让助手出题并记分 | 只回复消息，成绩、报表和正式练习不变。 | [只读回归](../../tests/integration/test_learning_records.py)核对历史、后台任务数和模型请求。 |
| 学生希望按资料解惑或加练 | 资料问答、个人加练、悬浮助手是不同调用路径。 | 资料页可授权检索和选择片段。个人加练用[关键词匹配](../../code/backend/aristotle_backend/material_practice.py)自动选已授权资料。悬浮助手有单独的资料授权开关，模型可查解释授权范围内的笔记。BGE 语义检索仍在资料页。 |

学生页面使用受控的模型响应。当前验证不能证明线上生成服务可用或回答质量达标。[原型联调](learning_integration_check.md)记录了此前的服务商额度限制。

## 验证证据

命令：`env -u ARISTOTLE_TEST_DATABASE_URL PYTHON_DOTENV_DISABLED=1 .venv/bin/python -m pytest tests/integration/test_learning_records.py -q`。使用每测试独立临时 SQLite、合成题和 MockTransport；不使用学生业务记录、不外发真实模型请求。覆盖按轮分页与隔离、7/12+5变式+7/8+8/8+0/6=4轮39次、部分退出加练、未交草稿排除、报告全时序、请求重放、失败保留、旧请求迟到、无样本失败、任务状态隔离、权限撤销、聊天出题零学习写入、按需统计、冻结选项映射与题序、订正/提示补证分开、长期全历史聚合。

本单元实测12项通过，新增7个生产模块合计行覆盖95%（最低90%，报告100%）；Ruff检查与结构度量均无发现。覆盖命令在上述 pytest 后加 --cov=aristotle_backend.learning_records 及各 record_* 模块。SQLite及模拟模型协议不等于 PostgreSQL、真实模型质量或前端联调；统一接口快照、全量护栏和人工验收由主任务执行。进程中断后的 queued/running 任务在学生查看任务状态或主动申请报告时回收：超过请求时模型总预算加30秒后标记 interrupted。允许用新 request_id 主动重试；不在启动时自动补发模型请求。
