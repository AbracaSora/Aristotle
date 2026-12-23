# 后端 API 联调约定

以下接口默认以 `/api/v1` 开头。登录后发送 `Authorization: Bearer <access_token>`。查字段用 [OpenAPI](openapi.json)，查页面操作用[学生端交接](student_backend_handoff.md)，查运行参数用[部署说明](deployment.md#模型服务配置)。运行中的 API 可访问 `/docs` 和 `/openapi.json`。

学生在地图上选点，`POST /tasks` 必须传 `knowledge_id`。学生端不再发起初诊和自动推荐。接口 `POST /recommendations` 已撤销。读取任务返回的 `policy_version` 决定走整卷还是逐题接口。

## 账号与会话

| 方法及路径（省略 /api/v1） | 权限 | 说明 |
| --- | --- | --- |
| POST /auth/register | 公开 | 学生自助注册，201 返回与登录相同的会话。账号名支持 2–32 个 Unicode 字母、ASCII 数字、下划线或短横线，去除两端空白并区分大小写。密码为 8–200 个字符。重名或保留账号名返回 409，额外角色字段及无效输入返回 422。 |
| POST /auth/login | 匿名 | username、password；返回令牌、过期时间和身份 |
| GET /auth/me | 已登录 | 当前用户与角色 |
| POST /auth/logout | 已登录 | 撤销当前令牌，204 |

同一请求来源和登录名在滚动 15 分钟内连续失败 5 次，从第 5 次起暂停 300 秒。前 4 次及普通凭据错误均为 401。暂停期返回 HTTP 429、`Retry-After` 整数秒及原有 `error.message`。等待期间重试不延长暂停，暂停到期或成功登录后重新计数。账号不存在与密码错误共用提示和计数规则。前端按返回秒数提示等待，切换账号允许重试，不撤销其他会话。

来源取 ASGI 解析的客户端地址，应用不自行读取转发头。经代理部署时仅信任实际代理节点并用真实链路核对来源。同一出口下不同登录名独立。跨来源的累计尝试仍需网关与运维监测。登录窗口只存组合摘要，不将它用作审计标识。`login_events` 记录随机关联号、事件 ID、时间和失败、暂停、暂停期重试或成功清零事件，不记录用户名、原始地址、密码或令牌。

## 地图、课程入口和进度

学生从已发布知识点进入练习，资料和学习记录从学习导航独立访问。详细操作与版本判断见 [联调清单](student_backend_handoff.md#团队联调清单)。以下保留地图缓存和启动行为，12 月 16 日的单题接口仅适用于旧版预设任务。

同一学生切换地图和列表时复用画布。从练习或学习记录回到地图时重新请求 `GET /subjects` 和 `GET /progress`，更新期间禁用练习入口。过期响应不能覆盖新目录，读取失败显示重试入口。地图缓存不跨账号共享，练习创建与提交协议不变。

地图的后台绘制只使用科目、章节和绘图参数。预加载使用已读取的科目和章节目录，最多传入另外三科的种子和章节摘要，不新增 API 请求。知识点的开放状态和作答进度仍以当前服务端响应为准。地图按 `completed_count` 占 `total_count` 的比例绘制练习进度条，展开区只显示先修标签。未解锁时按 `unmet_prerequisite_ids` 过滤直接先修，仅当前驱的 `prerequisite_qualified` 为真且未列入未达标列表时显示对勾。展开卡片不请求新数据。未完成时不再额外提示剩余题数及先修门槛，完成后保留订正提示。切换视图与缩放不会创建任务或提交答案。

本地一键启动先完成建表和目录检查。已导入旧版四科演示资源但缺少目录的本地开发库，在图谱、范围和题目校验通过后补齐课程快照。`GET /subjects` 仍只返回已发布的课程，不从诊断表推断发布状态。本地一键启动对全新开发空库初始化演示资源，并通过与练习任务相同的预设题读取函数检查可学入口。无有效入口时停止一键启动。独立 API、主动下架或运行期间内容变化仍可能返回空列表，接口语义保持不变。

进入个人加练时先查询在途任务，有任务则读取详情后直接显示当前进度。仅在确认没有在途任务后展示申请表单，查询失败时允许重试。

个人 AI 加练复用普通卷的题号和翻题布局，仍按题提交。右上角「返回」只退出页面，重新进入时恢复在途加练。「结束本轮加练」才调用放弃接口。

地图点选、高亮与定位不会创建任务。当前界面用 `knowledge_id` 申请普通练习，按取得的 `policy_version` 展示。新版允许整卷草稿与提交，不要求 `next_question_key`。新版即使收到该键为空也不会自动重开。旧版 `mastery-v3` 根据该键续做，向 `POST /tasks/{id}/attempts` 逐题提交。该键显式为 `null` 且全部已答时再次进入调用 `retry-preset` 复习。缺失或与作答记录不符时提示重新加载。交卷、变式和小测后重新拉取共享进度。知识点掌握后没有待订正状态。旧版预设题答疑从 `GET /retrieval/sources` 筛选允许外发的公共资料，提交 `POST /explanations`，作答后附带 `attempt_id`。新版答疑仍使用 `POST /learning-assistant`。旧版交互见 [当时的接口记录](https://github.com/AbracaSora/Aristotle/blob/6ccb785/docs/software/backend_api.md)。

## 学习流程联调注意事项

以下路径均省略 `/api/v1`。当前后端启动前运行 `uv run python -m aristotle_backend.migrations` 升至 `0010_login_windows`。维护者可查 `GET /admin/curriculum/readiness`。每点 `first_ready` 表示已配蓝图且四维题库各至少 3 题，`all_allocations_ready` 表示每维至少 6 题。使用[四科演示题包](backend_technical_proposal.md#本地四科练习题库)的全新本机开发库应返回 `ready_count=203`、`legacy_count=0`，另逐项检查 `all_allocations_ready`。该结果只反映题量与配置。区分环境时请再核对普通卷的 `questions[].dataset`，正式题包为 `408-course-v1`。本次上架保留 `source.title` 中的来源和待审标记。旧库保留原内容版本。发布新增直接前驱时保留原图已开放权限。存在未交的新版普通卷时冲突换版返回 422。

| 交互 | 客户端须遵守的契约 |
|---|---|
| 草稿与交卷 | 每次保存使用当前 `revision`，正式提交带最新 `draft_revision`，冲突 409 后重读。无版本旧请求仅在未存过草稿或全部已存选择一致时兼容。断线重发成功交卷须保留整组原提交编号与选择。 |
| 学生获得提示 | 普通卷 `POST /tasks/{id}/hints/{question_key}`，个人加练 `POST /ai-practices/{id}/hints/{question_key}`。成功返回 hint。重复读取成功提示不重复扣权。 |
| 判断能否进入下一步 | `progress-detail` 的 latest_correct_count 表示原分，independent_correct_count 表示本卷独立答对数。correction_question_keys 为剩余错题，supplemental_question_keys 为可独立补证的提示题。永久资格看 prerequisite_qualified、ai_test.eligible 和通过卷，历史普通卷依据见 qualification_papers。 |
| 小测生成失败 | 新版按 test_id 轮询失败原因。失败只保留任务回执，原 request_id 重放同一失败，新请求可重用正式卷号，排除最近有效卷的题干。普通重开或取得掌握后未交变式终止，原有已交记录仍可回看。 |
| 长任务预算 | 最终小测、个人加练、变式和整体报告共用 `long_generation`。默认单次 120 秒、含排队总预算 240 秒。兼容环境变量 `ARISTOTLE_FINAL_TEST_TIMEOUT`、`ARISTOTLE_FINAL_TEST_BUDGET`。任务创建时保存截止时间，排队占用预算。到期后预留 30 秒保存结果，不能用来继续调用模型。调大时限不延长在途任务。 |
| 统一学习记录 | `GET /learning-records` 按轮分页，小测使用该轮 `passed` 显示结果，`GET /learning-records/{round_id}` 展开。加练逐题提交后可查，变式归原题。 |
| 报告和答疑 | `POST /me/learning-report` 仅传 request_id，返回 202。查询 `GET /me/learning-report/jobs/{job_id}`，成功后读 `GET /me/learning-report`。聊天用 `POST /learning-assistant`，模型可按授权调用只读工具。 |
| 资料 | `POST /material-imports/selected` 或 `POST /material-imports/pdf/selected` 至少传一个 targets 值。授权向量化后需运行 import_worker 或 model_jobs 消费队列。按用途选 embedding、explanation 或 practice。 |

## 知识点分阶段练习 mastery-v4

> **独立证据**　[提示与独立作答](../requirements/point_practice.md#普通练习中的提示与独立作答后端已接入)要求支持提示后答对的原题申请变式，按原卷去重计算先修资格。进度详情分别返回独立答对数和可补证的原题。

> **画像计算**　普通练习和个人 AI 加练提示后答对时，调整画像的 weight 和 accuracy，total、correct 保留实际计数。见[画像设计](../requirements/student_portrait.md#提示后答对的画像权重降权已确认参数建议待验证)。

> **加练与订正**　个人加练从知识点创建，变式从原卷原题创建。即使共用作答接口，服务端根据已保存的原题关联识别变式，提交前禁止为该题提供 AI 提示或解析。提交后可回看解析，答错后可重新申请新变式。见[练习设计](../requirements/point_practice.md#个人-ai-加练与-ai-变式题设计已确认)。

以下路径省略 /api/v1。维护者发布新预设版本时在知识点上设置四维小测蓝图，示例为 <code>{"final_blueprint":{"remember":2,"understand":2,"apply":2,"analyze":2}}</code>，每维非负整数，总数 6～10。四维普通题库各至少 3 题，同一题目不可用多个版本充数。已有蓝图版本不得覆盖或降级。没有蓝图的旧知识点保持原接口。运行时不自动更改已发布内容。

| 学生操作 | 请求和响应 |
|---|---|
| 领取或恢复 | POST /tasks，传 mode=practice 和 knowledge_id。读取 stage、questions、draft_answers、draft_revision。题库容量不能用作本轮进度分母。 |
| 保存草稿 | PUT /tasks/{id}/draft，传 <code>{"answers":{"q1:v1":"A"},"revision":0}</code>。全量替换，成功后版本加 1。409 时重新读取任务。 |
| 交卷 | POST /tasks/{id}/submit，answers 包含每题的 question_key、selected_option_id 和独立 submission_id。保留原请求用于断线重试。拒绝单题 attempts。 |
| 整卷重开 | POST /tasks/{id}/retry-preset。可中途重开，重复请求返回同一后继卷。旧草稿清除，旧卷未交时不能再交。 |
| 变式订正 | POST /tasks/{id}/corrections/{question_key}，传新的 request_id。GET 同路径列出订正历史。用 GET /ai-practices/{practice_id} 读取生成结果，POST /ai-practices/{practice_id}/answers 提交。失败后用新请求号重试。 |
| 查询进度和分维表现 | GET /knowledge-points/{id}/progress-detail 和 GET /knowledge-points/{id}/portrait。分别返回本轮成绩及永久资格、各维度全历史加权统计。 |
| 小测 | POST /knowledge-points/{id}/ai-tests 保留 request_id 和 rules 请求格式。服务端覆盖客户端的题数与分数线。GET /ai-tests/{id} 读取蓝图和题目，POST /ai-tests/{id}/submit 整卷提交。未交卷主动重开先 POST /ai-tests/{id}/abandon，再用新请求号领卷。 |

首练、掌握前重练、掌握后复习分别为 12、9、6 题。画像在创建时参与组卷。后继资格按单卷独立答对至少三分之二，小测资格按同卷全对或错题变式全部订正，小测必须单卷一次全对才能掌握。个人加练不抵扣普通卷。历史已达标的前驱、已通过小测保留，旧版单凭做完获得的待测入口按新版重新核对。[详细规则](../requirements/point_practice.md)与 [OpenAPI](openapi.json)。

## 平台提示

新版普通练习和个人 AI 加练共用「学习助手 → 本题答疑 → 获取本题提示」。普通卷还可直接点「平台提示」，与助手共享本题提示状态。两个入口只调用下方对应的提示接口，不发送聊天内容。知识点对话、已提交题目回看、变式和最终小测不显示此操作。

普通卷交卷前、个人加练逐题提交前可获取提示。成功提示才计入独立证据和画像计算。学生与助手的自由对话不计入提示。

- `POST /api/v1/tasks/{task_id}/hints/{question_key}`：本人当前未交普通知识点卷。
- `POST /api/v1/ai-practices/{practice_id}/hints/{question_key}`：本人 ready 状态个人加练中的未交题。

返回 `{question_key, hint, replayed}`。重复成功请求重放已保存提示，不重复调用模型。非本人/不存在返回 404，题目不属于普通任务、已交、作废、变式、生成中或已结束返回 409。最终小测没有提示接口。无变式提交前解析输出。

成功提示按原题 key 去重，保存至 `Task.decision.hinted_keys` 或 `PracticeSheet.rules.hinted_keys`；同处的 `hint_results` 保存重放内容，`hint_pending` 保存有 180 秒期限的生成令牌。失败释放令牌，不加入 hinted_keys。学生写锁内认领，提交事务后才调用已有真实 provider adapter；模型返回后重新加锁、刷新任务并核对权限、当前卷、提交状态和令牌，模型调用期间交卷的迟到提示不能写入证据或返回正文。原作答接口无需等待外部 I/O。

模型输入只有本题题干与选项，不传标准答案、解析、其他题或私人资料。输出严格校验 hint 字段，最多 800 字，拒绝包含原答案文本、原解析和独立 A-H 选项标记。沿用服务开关、供应商超时/重试和持久化调用额度。模型失败返回脱敏 502。

## 个人加练

| 操作 | 请求 | 前端如何使用结果 |
|---|---|---|
| 创建自主加练 | POST /knowledge-points/{id}/ai-practices，客户端生成 request_id，沿用当前知识点，学生仅需确认 question_count（默认 3，允许 1–20），无需传难度或认知维度 | 知识点解锁即可开始，包括固定题只做了 1/3 或尚未作答时。202 返回 practice_id；同一请求重放定位原记录。不同请求碰到同点在途加练返回 409，从历史继续或主动结束。 |
| 查进度和历史 | GET /ai-practices/{practice_id}；GET /knowledge-points/{id}/ai-practices?limit=20&offset=0 | 轮询 generating，ready 后用 questions 渲染。卷题带 AI 来源和审核标志。feedback 仅含已交题；列表提供状态、题数、已答数、答对数和创建时间。generation_failed 可以用新 request_id 重试。 |
| 逐题提交、退出 | POST /ai-practices/{id}/answers，传 question_key、selected_option_id、submission_id；POST /ai-practices/{id}/abandon | 每题提交后立即返回正确选项、对错和解析；同编号同内容可重放，最后一题后变为 completed。结束未交完的加练得到 abandoned，已交题仍可回看。加练记录独立保存；预设完成数、后继解锁、诊断证据与 mastered 都沿用各自的数据。 |

## 学习记录与整体报告

[轮次规则](../requirements/point_practice.md#学习记录按轮次组织)和[画像规则](../requirements/student_portrait.md)分别约定如何回看原卷、如何使用多轮作答。

| 接口 | 行为 |
|---|---|
| GET /api/v1/learning-records | 学生本人，knowledge_id 可选，offset≥0、limit 1～100。倒序按整轮分页；total 是轮数，attempt_count 含关联变式的实际次数。摘要不带题目。 |
| GET /api/v1/learning-records/{round_id} | task:任务ID、practice:加练ID、final:小测ID。返回冻结顺序的题目、选项、选择、答案、解析、提示标记及原题下历次已交变式。其他账号返回404。 |
| GET /api/v1/me/learning-report | 返回本人最新成功报告 report 或 null，保留 generated_at、data_cutoff。有进行中请求时附带最新的 pending_job（同任务查询字段），用于继续查询。读取不调用模型。 |
| POST /api/v1/me/learning-report | 显式请求，request_id 幂等；返回202及任务ID、状态。新请求重新从有效作答重建完整时序。 |
| GET /api/v1/me/learning-report/jobs/{job_id} | 本人报告任务当前状态和脱敏错误编号；他人或其他种类任务返回404。无历史报告列表。 |

普通轮以 Task 和冻结题目集合核对，未提交完整的课程卷不计；小测仅取 submitted。个人加练仅已判分题有效，ready/completed/abandoned均保留已提交题。变式以 correction_task_id/correction_key 关联原卷原题；旧订正任务沿 corrects_attempt_id 回挂。原分保持不变。corrected 只计原错题；提示后答对的可选补证另列 optional_hint_total/hint_supplemented。复习、小测、个人加练不产生待订正要求。

原题选项身份来自该版本 StandardQuestion 或原字符串选项，按冻结 option_orders 展示；图谱题采用提交时的显示位置ID。提示仅取 Task.decision / PracticeSheet.rules.hinted_keys，聊天不推断提示使用。变式与原题均保留真实次数，不把画像权重当作实际题数。

报告输入保留各次有效作答的轮次、时间、知识点名称与标识、认知维度、来源、提示与对错，并给出科目和章节的原始统计及知识点各维度的加权统计。超过20万字符时依次按轮、月、年、全时段聚合；每组保留所有作答数、正确数、最早/最晚时间、点/维度/来源/提示分类，不丢早期记录。极多独立分组时改用列式编码，保留相同信息。聚合粒度随请求提供，不能据全时段数据声称轮次趋势。

请求时冻结数据截止及输入；以用户行锁分配单调请求时间，确定性任务ID防跨账号碰撞和重试重复。工作线程原子领取，重复执行不再外发；成功结果各自保存，读取始终按请求顺序选最新成功，迟到旧成功及新失败均不能替换较新的成功报告。失败保留脱敏状态，不改成绩与资格。模型调用前、重试前及返回后复核学生角色。无作答时输入为空，不能把无样本当成弱项。

## 辅导助手与平台的接口边界

学生调用 `POST /api/v1/learning-assistant` 时传 `message`，可附 `knowledge_id`、同一话题最多 8 轮 `exchanges`，绑定题时同时传 `round_id`、`question_key`。授权项 `include_statistics` 和 `include_materials` 是严格布尔值，默认均为 false，启用任意一项须指定知识点。前者开放本人本点学习查询，后者允许查阅已授权用于解释的本点和本章个人笔记。实际执行哪些查询由模型决定。

成功返回 `answer`、来源类别 `sources`、按执行顺序排列的工具名 `tool_trace` 和实际检索到的出处 `references`（title、location）。直接回答时后两项为空。授权缺少知识点返回 422，越权绑定他人试卷返回 404。上游调用失败、工具越界、非法输出、撤权或查询超限返回 502 和脱敏错误说明。前端不得把失败转换成提示、作答、报告或其他业务事件。见[查询工具](#答疑工具与查询权限)。

[辅导助手](architecture.md)仅返回对话内容及答疑所需的来源信息。聊天出题不触发正式加练、变式、交卷或报告接口。平台不要求助手回传 `hint_provided`。自由对话不参与独立作答认定和画像计算。

本题问答与平台提示共用当前试卷的选项顺序，保留原选项 ID。对绑定未交题的 `POST /learning-assistant`，检测到明确给出选项的回复时，接口返回 502 并提示改问解题思路，不透传该回答，不计一次平台提示。输出拦截只覆盖常见的直接报选项形式。[未交卷与切题回归](../../code/frontend/tests/mastery/tutor.spec.ts)

### 学生端对接与兼容

原请求可继续使用。下列授权开关均为严格布尔值，默认关闭。旧客户端可直接显示 `answer`。只读问答不保存聊天会话，前端负责维护本轮上下文。

- **资料检索**　`include_materials` 开启后，模型可调用 `search_materials`。文件须有解释许可。若另有向量许可及当前有效索引，配置为本地且指向回环地址的向量服务可自动检索。外部向量服务还需学生本次明确传 `allow_external_query: true`，用于发送经号码遮盖的检索短语。该许可独立于解释许可，不能由模型自行开启。默认不外发查询给外部向量服务。
- **显示检索方式**　每次实际查资料，在 `retrieval_trace` 依次追加一项。混合查询返回 `{"mode":"hybrid"}`。仅关键词查询返回 `{"mode":"keyword","reason":"query_consent"}` 等。原因包括未同意外发查询、未配置服务（`not_configured`）、缺少可用索引（`no_index`）或服务故障（如 `unavailable`）。未调用工具时不返回该字段。检索方式不能证明有命中，出处以 `references` 为准。
- **核对出处**　同时传 `knowledge_id`、`include_materials: true` 和 `include_reference_ids: true`。仅实际命中的个人笔记会在 `references[]` 的标题和位置之外附 `reference_id`。它不授予权限。按需携带学生令牌调用 `GET /api/v1/learning-assistant/references/{reference_id}?knowledge_id={原知识点}`，成功返回 `{title, location, text}`，含本人原始片段，最长 1200 字符，响应禁止缓存。原文按纯文本展示，勿回填对话或日志。未登录返回 401，跨账号、换点、撤权、资料变更导致旧标识失效时返回 404，提示重新核对授权。切换账号、话题或取消授权时清除片段。
- **隐私处理**　当前提问含疑似中国大陆手机号或身份证号，默认在模型调用前返回本地提示。用户也可自行删除号码，或显式传 `redact_private: true` 后重发，服务端先替换号码。发给答疑模型的历史消息、当前题面和命中笔记、返回的回答与出处同样处理。该匹配仅覆盖常见格式，不能保证清除所有个人信息。资料授权与号码处理彼此独立。外部服务的留存规则以服务方约定为准。
- **答疑边界**　明确正在考试并直接索要答案时，返回 200 和 `notice.kind=exam_assistance`、`risk=medium`、`blocked=true`，不调用模型。检查当前问题和上一条用户提问，隐私和已有风险边界优先。仅覆盖常见中文表达。
- **查询声明**　若回复声称查过个人学习记录或个人笔记，却缺少对应类别的本轮工具调用，命中规则时返回 502，不透传矛盾正文。授权本身不能证明查询发生。此检查不验证每个统计值或逐句引用。

- **区分结果**　HTTP 200 可选 `notice`，含 `kind`、`risk`、`blocked`、`message`。命中明确的诊疗、个案法律、投资或越权请求时为 high（medical、legal、finance、unsafe），疑似隐私为 medium（privacy），均为本地拦截，`blocked=true`。直接显示 `answer` 即可，勿自动重试或加入历史。已隐藏号码为 medium（redacted），实际查询笔记无命中为 low（no_evidence），两者均为 `blocked=false`。无命中时不展示推测的引用。风险识别为有限规则，未命中不代表安全认证。网络错误和 HTTP 502 另行处理。
- **等待和重试**　按一次提问维护请求状态。停止等待可中断浏览器请求并忽略迟到回复，服务端无法保证撤销已发出的模型调用。重新生成时复用原问题及其之前的历史，重新确认本轮授权，单独消耗调用额度。不要把清空对话视作撤回已发送的数据。

## 答疑工具与查询权限

[请求入口](../../code/backend/aristotle_backend/record_chat.py)只组装当前话题、已发布知识点和获准查看的题目。勾选个人数据只开放相应查询，首条模型消息不预填时序、个人统计或资料正文。请求中没有知识点时，只能直接对话。

[LangGraph 状态图](../../code/backend/aristotle_backend/tutor_agent.py)从 model 节点开始。模型可以直接给出回复，也可以返回原生 `tool_calls`。服务端校验整批请求后，read 节点按顺序执行函数，每条结果用 `tool_call_id` 对应原请求。结果交给 model 节点，模型可根据新证据继续查询。最终纯文本或兼容的 JSON answer 都通过同一回复校验。屏幕上的查询顺序由程序记录，模型不能自填。

| [查询函数](../../code/backend/aristotle_backend/tutor_tools.py) | 调用条件 | 返回范围 |
|---|---|---|
| knowledge_graph | 指定已发布知识点 | 本点直接前驱和后继的名称，不暴露试卷、题目或其他学生数据 |
| learning_progress | 允许参考学习记录 | 本人本点的实际进度、先修达标、掌握、能否参加小测。资格直接读平台计算结果 |
| learning_statistics | 同上 | 按认知维度统计有效答题数、答对数、加权正确率和薄弱项 |
| learning_timeline | 同上 | 本点有效作答的时间、来源、认知维度、提示与对错，沿用时序聚合规则，排除题干、答案和解析 |
| search_materials | 允许查询资料，且文件已授权用于解释 | 仅本人、本点或所属章节。每次输入最多 120 字，按授权使用混合或关键词检索，最多返回 3 段及标题、位置。无命中时为空 |

学生和知识点标识由服务器绑定，模型不能指定账号、读取范围或执行 SQL。每次读取、模型请求及重试前和模型返回后复核身份与来源。已检索片段通过内容指纹和授权版本复核。切题清空本题对话及所有本轮授权。取消授权后停止回传旧对话，包含个人摘录出处的回答保留在当前界面，后续请求不重发这段回答。当前话题的历史消息始终按用户输入处理。关闭图的外部追踪，不使用持久化检查点。

每次提问最多调用 5 次工具，至多 6 次模型决策，防止循环消耗。重复查询、重复调用编号、未授权名称、非法参数整批拒绝。各轮共用原总时限和账号配额，每次模型请求经原模型适配器审计。资料和对话原文不进入模型审计记录。上线需核实目标服务支持原生函数调用。工具只按结构化 `tool_calls` 执行。助手正文出现工具调用标签、残缺的闭合标签或疑似工具名与参数的协议文本，按模型输出无效返回 502。不要把失败当作无资料，或解析文本代替调用。

## 个人资料范围与检索

检索接口保留已有公共来源和学生本人资料的权限边界。本阶段不增加独立公共知识库的导入或管理接口，个人资料自动索引只处理本人授权的资料。

### 手动多选关联范围（后端已接入）

- 学生上传及改关联时显式选择至少一个章节或知识点，可跨章混选。新版文本请求用 `targets` 数组，PDF 表单重复传 `targets`。已有单值 `target` 等同一个元素，禁止同时传两种格式。空选择或任一目标失效时整次拒绝，不默默改为自动关联。原有存量记录仍可读。
- PDF 单文件上限沿用 20,971,520 字节和 100 页，粘贴文本上限 20,000 字符。大小和页数分别校验。超限不保存为可检索资料。上传只做本地抽取、切分、保留页段信息和手动关联，不调用 LLM。没有文本时显式报错，不自动改用外部解析。
- 每份资料只存一份正文和一套片段。保留学生显式勾选的不同目标，检索取并集，按资料和片段标识去重。点查询匹配该点和所属章，章查询匹配该章和章内点。个人加练也按此范围选材。只移除整章时仍保留显式选中的点。
- 原子替换关联集合。仅调整顺序或重复同一选项不构成变更。集合实际变更时沿用撤销授权、失效旧索引和解释的规则。删除、越权及检索范围校验覆盖全部关联。

### 我的资料页签与任务来源

- 资料库在浏览器内筛选 `GET /materials` 的本人资料。阅读窗口复用其中的 `text` 和 `chunks`，PDF 展示提取文字。关联选择沿用 `GET /material-targets` 的章节和点，独立提交 `chapter:` 与 `point:` 目标。学科选项从“学科 · 章节”形式的目录名称提取，缺少学科前缀时仍可按章节筛选。
- 检索来源筛选仅作用于本次返回的最多 6 条结果，按 `source_type` 的 personal 和 public 区分。切换筛选仅清空已选来源。记录只展示与 `result.citations` 匹配的 `result.sources[].text`，未返回原文时仅列出处。
- 「资料库」一次仅提交选中的内容。文本走 `POST /material-imports/selected`，PDF 走 `POST /material-imports/pdf/selected`。两者都显式传递 `embedding_allowed`、`explanation_allowed`、`practice_allowed`，默认均为 false。收到 202 后，使用返回的任务编号查询 `GET /jobs/{id}`。仅 `succeeded` 触发关闭弹窗并立即并行刷新资料与记录。`failed` 和 `cancelled` 保留表单并提示原因。查询中断或轮询超过两分钟时可继续查询原任务。
- 「资料问答」按 `POST /retrieval/search` 返回的 `external_processing_allowed` 判断片段能否用于问答。指定范围后按检索顺序预选最多 3 个不同的可用来源，允许手动改为 1～6 个。「匹配来源」仅检索，选择在对话内完成，点击「发送」直接提交最终勾选的 `source_keys`。问答和向量查询许可独立，首次默认关闭。问答许可按浏览器和账号记住，直至主动取消或清除本地存储。向量查询许可仅在当前「我的资料」页面保留。每次请求仍按相应选项传递许可，不能替代资料自身授权。指定范围内检索结果为空时，前端在对话中显示本地提示，不创建任务，下一轮关联跳过本地提示。命中但无授权时仍展示来源与授权说明。勾选问答许可并点击「发送」后，只有存在可用片段时才携带 `allow_external=true` 调用 `POST /explanations`。服务端仍会复核权限。前端使用返回的任务 ID 匹配 `GET /jobs` 的结果，在当前页显示状态、`answer`、`insufficient_evidence` 和可展开的引用。本人任务列表和详情对问答返回 `query`、可空的 `previous_job_id` 和 `selected_sources`。后者按请求顺序保存服务端校验过的来源标题 `title` 和位置 `location`，与回答的实际引用分开展示。旧任务缺失或撤权清理后返回空数组。发送下一轮时可传 `previous_job_id`，后端验证该编号属于本人、为问答任务且保留原问题。该编号只用于恢复展示，存在原任务参数中，无需修改数据库结构。前端刷新本人最近 50 条任务，沿前序编号回溯至所选轮，缺失或撤权即停止，旧任务不推测关联。每次单独调用解释接口，不附带历史消息。
- 「记录」使用 `GET /jobs`，按创建时间倒序读取本人最近 50 条导入、索引和问答任务。合并后的可见行数可能少于 50。问答用 `result.citations` 匹配 `result.sources` 中的标题及位置，导入用 `result.material_id` 匹配本人资料标题。没有上述信息时尝试显示 `knowledge_id` 对应的目录名称，仍缺失时显示「暂无来源信息」。任务失败时展示接口返回的失败原因。
- 单份资料的 `live_index` 在任务视图中提供顶层 `material_id`，其他任务或按范围准备时为 null。导入仍用 `result.material_id`。取同一资料最新一次准备状态，成功、取消时隐藏，排队、处理中或失败时合并至导入行，保留导入结果。已删除的导入不附加准备提示。缺少匹配导入时显示资料处理提示，按范围准备的任务依 `knowledge_id` 区分，不凭标题或时间推断关联。列表时间取当前展示的准备任务或原任务创建时间，详情保留各自时间和编号。

### 导入后自动建立向量索引（后端已接入）

- 本地提取和手动关联保存成功后，原文及关键词检索立即可用。若学生已明确允许将这份资料的文字片段发送给 Embedding 服务建索引，后台自动排队。未授权时不外发，后续首次获得相应授权时自动补建。授权可随导入一次确认，无需再点「更新资料搜索」。授权解析 PDF 不包含向量化许可，建索引也不自动授权问答或出题。
- 自动任务只处理该学生的本份资料。按片段标识、内容摘要及向量模型空间复用有效向量，多范围关联不增加调用次数。大文档在后台分批处理，避免沿用现有手动接口按范围加载、超过 200 个片段即拒绝的逻辑。
- 每批外发、重试和结果写入前重新检查归属、授权、关联及内容版本。撤销、删除或改关联后，旧任务不得继续外发或写回旧向量。重新授权后只补建缺失或失效的片段。
- 导入与向量化分别报告结果。索引未就绪、服务不可用或调用失败时保留原文和关键词检索，明确标明当前检索方式。索引失败不要求重新上传，不影响学习记录和资格。
- 当前 `POST /retrieval/index` 仍为手动入口，以下旧接口说明保留作实现对照。

### 单范围兼容接口

12 月 15 日新增。以下请求均使用学生本人会话及 `/api/v1` 前缀。迁移 `0007_material_target` 给 materials 增加可空的 rag_target，旧数据保留原语义。

| 操作 | 接口与约束 |
|---|---|
| 获取可选范围 | `GET /material-targets` 返回 chapters 和 points 两个字典，mineru_available 表示 API 是否配置 Token，不代表服务健康或额度可用。优先读取已发布课程，无课程时读取现有图谱及开放章节。章节包含 name 和 points 数组。 |
| 整份上传 | `POST /material-imports` 的 JSON 包含 source_type=text、title、text 和 target。PDF 用 `POST /material-imports/pdf` 的 multipart 表单 file、title、target。target 形如 `chapter:ds` 或 `point:linear`。不修改学习范围。未传 target 的旧客户端保留原学习范围和待确认流程。 |
| PDF 解析选择 | 默认 `parser=local`、`allow_mineru=false`。在线解析必须同时提交有效 target、`parser=mineru` 和 `allow_mineru=true`。服务端缺少 Token 返回 503，缺少许可或字段冲突返回 422。仅导入 worker 允许派发，手动 `/jobs/{id}/run` 返回 409。 |
| 解析与保存 | 返回 202 后查 `GET /jobs/{id}`。结果包含 material_id、chunk_count、skipped_pages，学生已选择时 requires_confirmation 为 false。实际写入前重查身份和范围。通过 `GET /materials` 查看本人的 target 和按原页或段号排列的 chunks。整章资料的旧 knowledge_id 留空，以 target 为准。 |
| 检索和问答 | `GET /retrieval/sources`、`POST /retrieval/search`、`POST /retrieval/index` 和 `POST /explanations` 的 knowledge_id 可传原始知识点 ID（例如 `linear`）或 `chapter:ds`。整章查找包含本章手动导入的整章及点级资料。单点查找还包括对应的公共资料和旧版已确认片段。检索范围标识不写入知识图。 |
| 许可与变更 | `PATCH /materials/{id}/external-consent` 控制整份资料是否允许模型处理，默认关闭。生成、向量索引和语义问题仍需当次许可。`PATCH /materials/{id}/target` 传 `{"target":"point:linear"}` 调整整份资料的范围，变更后清除旧索引、相关解释及模型许可。旧版片段接口不能改写此类文档。在确认框中提交 `DELETE /materials/{id}`，收到 204 后刷新资料和任务列表。 |

### 个人资料辅助加练

[个人加练](../requirements/point_practice.md#个人-ai-加练与-ai-变式题设计已确认)继续沿用当前知识点和题量。服务端确定本人身份与检索范围，不接收学生指定的来源列表或检索参数。加练生成时读取本点表现和本人许可范围内的相关片段。变式和小测不携带这些信息。

加练使用本人明确授予的 practice 许可。开始加练时应告知资料用途，无需另加选材步骤。现有请求编号、题量、旧问答许可和 MinerU 解析许可均不能单独证明授权。当前按知识点名称做本地关键词排序，最多取 6 条相关片段。没有匹配资料时只使用本点信息。生成、重试前复核资料权限和范围，结果保存前再次验证。授权失效时丢弃受影响的结果，按原流程重新生成，避免将私人片段带入共用的变式或小测生成流程。

### MinerU 公网适配

参考 [MinerU v4 精准解析 API](https://mineru.net/apiManage/docs)。沿用 20 MB、100 页限制。worker 在受限子进程预检文件类型、加密与页数，核对授权后以固定文件名和随机 data_id 申请单文件批次。请求使用 pipeline，启用表格和公式，is_ocr 为 false。签名地址仅用于上传，轮询完成后核对 data_id 并读取结果。只向官方控制接口发送 Bearer 凭据。两个文件传输地址限定为已验证的 HTTPS 存储和下载主机，不跟随重定向。

单次请求最长 30 秒，云端阶段最长 180 秒，运行中任务的清理阈值为 240 秒。本地任务仍为 60 秒。下载包上限 64 MiB，仅在内存读取至多 12 MiB 的 content_list.json，不解压文件到磁盘。表格按行转成文字，公式保留 LaTeX，原始 page_idx 从零转为一开始的页码。按页和内容块聚合，超长单块沿用检索分段逻辑。完成、失败或过期时清除队列内 PDF。响应中 implementation 为 `mineru-pipeline`，不返回授权信息、签名地址、第三方原始报错或 PDF。

## 检索与模型任务

[配置本机向量服务](deployment.md#本机向量检索)。授权建立索引和确认本次查询外发是两个独立动作。

| 方法与路径 | 请求 / 返回要点 |
| --- | --- |
| `GET /knowledge-map` | 学生；已发布版本、全图 nodes/edges、本人 states、window_days；不创建任务 |
| `GET /model-status` | 已登录；仅 configured/model/namespace、enabled、storage；不探测模型、不返回密钥 |
| `GET /retrieval/sources?knowledge_id=stack` | 学生；本人可用来源、位置、授权状态；linked-sources 不表示语义命中 |
| `POST /retrieval/search` | query、knowledge_id、mode（keyword/semantic/hybrid）、limit（1–12）；语义类须 allow_external_query=true |
| `POST /retrieval/index` | knowledge_id、allow_external=true；202 返回 live_index job |
| `PATCH /materials/{id}/external-consent` | allowed 布尔值；本人资料，撤销即清理派生索引及相关旧解释 |
| `POST /explanations` | knowledge_id、query、source_keys（1–6 个）、allow_external=true；可带本人 attempt_id；202 返回 live_explanation job |
| `POST /admin/questions/{key}/model-annotations` | 维护者；无需正文，仅可草稿/待审核版本；202 返回 live_annotation job，候选不会自动发布 |
| `GET /jobs/{id}` | 查询本人任务；status、result、implementation、知识点/作答上下文 |
| `POST /model-jobs/{id}/dispatch` | 显式执行本人 queued 真实任务；多次竞争只领取一次 |
| `POST /model-jobs/{id}/retry` | 仅 failed 且 retryable 的本人真实任务；重新计入调用配额 |
| `GET /admin/model-calls` | 管理员；最近 100 条调用状态、用量和耗时，不含输入正文 |

新任务返回 202 表示已接收，不能作为模型成功；轮询 `/jobs/{id}` 直到 succeeded/failed。默认后端响应后执行，也支持独立 worker。mock `/jobs/{id}/run` 不接受真实任务。关键词检索不发外部请求；语义查询是有总预算的同步请求，服务端最多 65 秒，前端等待响应头最多 75 秒。私人资料须逐份授权，不能只用请求中的 allow_external 绕过。

索引按批处理。每批选择片段和每次调用模型前都会重新读取授权与片段指纹，供应商返回可重试错误时也重新检查。若撤回已生效，后续批次跳过该私人片段，携带旧片段的整次重试终止。保存向量或解释前再核对一次。已经送达供应商的请求无法追回。

模型相关错误额外包含 `error.code`：403 consent_required、409 source_unavailable、413 scope_too_large、429 quota_exceeded、503 not_configured/disabled；无有效语义索引明确提示，不用关键词结果冒充。供应商或输出校验错误为 502；异步执行的错误记录在失败 job 中，返回可展示的脱敏原因。

服务明确报告免费额度耗尽时，适配器记录脱敏错误码 `provider_quota_exhausted`。资料任务通过 `result.error` 读取失败原因，引用依据 `result.citations` 对照 `result.sources` 中的 id、title 和 location 显示。

资料任务现可由`python -m aristotle_backend.import_worker`自动处理；原本人`POST /jobs/{id}/run`复用同一领取逻辑。任务冻结范围/图版本，抽取前后重查权限，完成/失败清理任务内原PDF。PDF在独立进程中受30秒墙钟/CPU限制；Linux限512MiB地址空间，macOS不宣称相同内存硬限制。本地解析运行超过 60 秒、MinerU 导入运行超过 240 秒、排队超过 24 小时都将标记失败并清理原文件。迟到结果不写入资料库。

资料解释任务对模型回复分两步校验。先检查 JSON 字段类型，`insufficient_evidence` 只接受布尔值。再检查每个引用 ID 均来自本次所选来源且没有重复。声称证据充足时必须至少有一条引用。校验失败时，任务返回 `invalid_output`，学生端没有可展示的模型答案。[解释任务回归 A03–A04](../../tests/integration/test_cases.md#智能体运行时护栏)

最终小测整卷提交后，服务端先保存评分和掌握事件，随后生成学习建议。评语使用该学生在本次交卷时间之前最近 20 条答题记录，不足 20 条取全部。预设练习、订正、诊断和此前的小测按题合并，按服务端时间从近到远选取。个人加练单独保存。时间相同的记录因无法确定先后顺序而排除。即使稍后才恢复生成，后续练习和试卷也不会进入这次反馈。

恢复进程每批最多选取 20 条未领取或已过期的待处理评语。评语从交卷时起计时。未领取且预算足够时可处理，已领取并过期的保留规则建议并记录 `interrupted`。旧版无截止时间的领取记录按 30 分钟回收。已超时的出卷任务收到迟到的模型响应时，仍保留原来的中断状态。[小测课程回归](../../tests/integration/curriculum/test_final_test_jobs.py)

模型标注、资料解释和索引同样从排队起计时。恢复进程只回收超时的领取记录，不重发结果不明的请求。配置了重试时，仅对模型服务明确返回的 HTTP 429 在剩余预算和预留额度内重试一次。连接中断、读取超时、5xx 和输出无效都不会自动重发。

`GET /jobs`、`GET /jobs/{job_id}` 读取本人资料任务时也能回收过期项。手动重试仅复用原业务输入，重新计算时限和模型版本，重复提交相同内容可复用正在处理的同一任务。浏览器对这些状态读和报告、试卷详情读遇到临时网络错误时最多重查两次，切换账号即停止。不自动重发生成或交卷请求。

## 管理台与资料删除

`GET /api/v1/admin/provider-settings` 返回表单 `settings`、配置状态 `generation` 和实际限制 `active_limits`、`final_test_limits`。其中 `generation.models` 是服务端允许的模型名，`generation.model` 是当前选择或后端默认值，`generation.configured` 只说明配置完整。管理员的调用统计来自 `GET /api/v1/admin/model-calls` 最近 100 条记录的 `external_calls`，一次重试也计入实际请求。禁用或配置无效时，限制字段为 null。

管理接口还返回 `policy_limits`。每组给出实际单次时限、总预算、可写字段名和上限，单位为秒。禁用时保留设定供查看，不允许发出请求。未单独设置的 Agent 和向量服务继承普通交互。可选时限字段传 null 取消覆盖，实际等待不超过剩余总预算。

| 组 | 用途 | PATCH 单次 / 总预算字段 | 两项上限 |
| --- | --- | --- | --- |
| interactive | 提示、考后评语、解释、标注 | timeout_seconds / total_budget_seconds | 30 / 65 |
| long_generation | 出题和整体报告，保留旧字段名 | final_timeout_seconds / final_budget_seconds | 600 / 600 |
| agent | 辅导助手多次推理共享预算 | agent_timeout_seconds / agent_budget_seconds | 65 / 65 |
| embedding | 语义检索和向量索引 | embedding_timeout_seconds / embedding_budget_seconds | 65 / 65 |

`PATCH /api/v1/admin/provider-settings` 可只发送 `{"generation_model":"glm-5.3-flash"}`。传 null 跟随后端默认值，省略则保留原选择。只改模型保留现行重试和时限。普通学生访问返回 403，提交名单外的模型名、密钥、服务地址或密钥文件路径返回 422。保存后返回新版本号并记录审计。变更不触发模型探测。密钥、路径和服务地址均不随响应返回。

平台发起生成时使用同一实例的选择。排队的组卷、解释、标注和新建报告任务记录服务与模型标识，执行前发现标识变化则停止。助手在相邻两轮查询间发现模型变更也会停止，学生可重新提问。已发出的请求无法撤回。BGE 向量索引使用独立配置。[本机示例](deployment.md#模型服务配置)。

`DELETE /api/v1/materials/{material_id}` 仅接受资料所有者的请求。启用独立日志后，每次成功响应 204 前都已持久化删除意图并清除业务内容。记录失败返回 503，可重试。安装及重放操作见[部署与恢复](deployment.md#资料删除与恢复)。

管理员保存配置的 PATCH 回执也包含同一组 `active_limits`。页面先显示已保存的生效值，再刷新任务和审计列表。列表暂不可用时仍显示保存结果。

学习记录 `GET /api/v1/history` 的每条作答返回 `prompt`，取自 `question_key` 指向的实际题目版本。历史和停用题沿用该版本的题干，纠错仍使用版本键。

## 题目维护与审核

| 操作 | 请求 | 前端如何使用结果 |
|---|---|---|
| 关闭未提交的最终卷 | 学生 POST /ai-tests/{id}/abandon；维护者 GET /admin/knowledge-points/{id}/open-tests，POST /admin/ai-tests/{id}/abandon 并传 reason | 维护者可定位阻碍集合换版的卷并逐份说明原因。状态为 abandoned 的卷保留版本和原因。管理端只列试卷摘要；已提交结果保留原有只读契约。 |
| 报告 AI 题错误 | POST /content-reports 保留 question_key、category、message。最终小测题另传 final_test_id，加练题另传 practice_sheet_id | 只允许报告本人已交的那一道题。管理端列表的 reported_question 给出该题的冻结内容，可 resolve 或 dismiss 并填写理由；原始判分和公共题库保持独立。 |
| 查轨迹和库存 | GET /learning-timeline?limit=12&offset=0；维护者 GET /admin/scopes/{id}/question-coverage | 轨迹返回 items、total、limit、offset。库存按知识点和认知维度给出每组可选题数、零题组、1–2 题组、至少 3 题组和本章蓝图题数。 |

生产同源入口使用 `aristotle_backend.release:create_app`，根路径提供打包的 Vue 客户端，`/demo` 保留调试页；API 使用原路径与鉴权。维护者向 `POST /api/v1/admin/curriculum` 发布标准题时，若带时区的创建或更新时间换算到 UTC 后超出可表示年份，返回 HTTP 422。复现与两端边界见 [Issue #11](https://github.com/AbracaSora/Aristotle/issues/11)。

创建题目请求必须包含 `question_id`、递增整数 version、knowledge_id、prompt、唯一 options、属于选项的 answer、explanation、source。题目键由服务端生成，如 `team_example_1:v1`。内容修改需要新版本，新版本从草稿重新审核；旧任务仍绑定旧版本。

候选请求示例：

```json
{"question_id":"team_example_1","question_version":1,"primary_level":"remember","secondary_levels":[],"rationale":"需要识别线性结构的一对一关系，属于事实提取。","confidence":0.5,"ambiguity_note":""}
```

主标签与次标签使用六类英文枚举，次标签不重复、不包含主标签；理由非空，confidence 限制为 0—1。题目版本不符返回 409；非法标签、非法字段或伪造审核状态返回 422。此手工候选入口使用 `manual-prototype`；真实模型候选使用第 6 节的独立入口，同样进入人工审核。

审核请求：

```json
{"decision":"approve","reason":"核验了答案、解析及认知要求","final_level":"remember","content_verified":true}
```

驳回使用 `decision=reject` 并填写理由。已批准版本不可重新标注；并发批准通过题目状态条件更新保证只有一个审核生效。评价/创造标签可保留在内容库，但首版选题不会分配它们。

## 错误与兼容

业务错误统一为 `{"error":{"message":"可展示原因"}}`；输入错误额外带 fields（location、message、type），不回显密码或私人原文。OpenAPI 对 401/403/404/409/422/503 使用统一 ErrorView 响应定义。

| HTTP | 前端行为 |
| --- | --- |
| 401 | 登录时凭据错误，其他接口检查会话 |
| 429 | 登录失败过多，等待 Retry-After 指定的秒数 |
| 403 | 角色不具备权限，不重试提交 |
| 404 | 资源不存在或不属于当前账号 |
| 409 | 幂等冲突、状态/版本变化或先修未满足；展示原因并刷新 |
| 422 | 修正输入，不自动循环重试 |
| 503 | 尚无知识结构，维护者需初始化或发布 |

数据库竞争、服务故障等非业务错误不应被前端当作成功；本原型尚未实现统一追踪 ID、故障告警及所有 5xx 的 JSON 错误模型。

## 旧版学习接口与兼容说明

下列历史协议供已有数据回放和旧客户端使用。当前课程入口看[地图和进度](#地图课程入口和进度)，新版判定看[分阶段练习](#知识点分阶段练习-mastery-v4)。

<details>
<summary>图谱任务、逐题订正和历史诊断</summary>

| 场景 | 请求与数据口径 |
|---|---|
| 只有图谱 | `POST /knowledge-points/{knowledge_id}/reviews` 无请求体。首次或新一轮返回 201，同一学生恢复本轮返回 200。响应为 `TaskView`，单一维度任务的 `target_level` 取该维度，混合题集返回 `null`，认知维度以每题的 `level` 为准。复习对完整题集重新洗牌，当前轮次的题序固定。 |
| 作答与完成 | `POST /tasks/{task_id}/attempts` 使用原提交编号重试。同一轮的已答题不可覆盖。图谱任务交齐后用 `POST /tasks/{task_id}/actions` 提交 `complete`。换版、锁定或切换到已发布课程后，失效的图谱轮次拒绝新作答。 |
| 地图进度 | 图谱使用 `GET /curriculum-progress`。首次达标须全题已答且最近正确数至少为 `ceil(2N/3)`。已取得的资格一直保留。已发布课程继续使用 `GET /progress` 和预设任务，`retry-preset` 也会重排题序。 |
| 画像 | `GET /me/learning-portrait` 仅返回自己的上次快照或 `{"portrait":null}`。以 UUID 型 `request_id` 调用同路径 POST，成功返回 200。同一账号同一请求重放原快照，无有效作答返回 409。新增迁移 `0006_learning_portrait`。 |
| 画像统计 | 统计当前已发布题目关联的全部有效作答，含订正。按稳定题号的最近一次作答比较各维度正确率和错题数，重合时优先列出待巩固项。无样本的正确率为 null。没有主动选题证据时偏好为空。个人 AI 加练和最终小测各有独立记录。 |

## 章节范围、先修和诊断题

`GET /learning-state` 用完整知识图和当前学生的作答计算证据，响应只含所选章节的知识点。跨章前驱仍可出现在 `unmet_prerequisites` 中。`GET /knowledge-map` 返回全图。`POST /diagnostics` 只为选定范围内的目标组题，允许对尚未解锁的目标做摸底。初测、复测和重建诊断均按该学生历次已提交的作答判断是否见过同一题号，包含已停用的旧版本。优先选未作答的题，再按上次作答时间从早到晚补足本段。任务的 `warnings` 会给出重复题数。已建立的诊断保留组题时的快照。

兼容模式下，未发布课程且已选章节时，`POST /tasks` 只为明确指定的知识点组题，沿用该章节历史诊断要求。同一知识点未完成的练习可复用，显式维度冲突返回 409。不同知识点互不替换。换题限本点，先选未做过的题，再选最久未做的题。已发布课程按预设练习契约处理，不要求先完成章节诊断。

**解锁和掌握只前进。** 每个直接前驱各自曾经完成非空题集且当时按各题最近一次有效作答达到至少 2/3，或已通过该前驱最终小测。所有前驱分别达标后，后继永久解锁。同一学生、同一知识点保留首次取得的资格和小测通过证据。掌握后的错答只写入作答记录并参与事实统计，不降级、不重新上锁、不增加待订正任务或学习状态。课程批量／单点／详情返回最新答对题数、所需题数和先修资格。重练走 `POST /api/v1/tasks/{task_id}/retry-preset`。完成、解锁和最终小测掌握分别判定，详见[交接最新规则](backend_handoff_objects_408.md)。

### 章节初诊与复测（2026-12-08）

正式课程发布后，每个含已发布知识点的开放章节出现在 `GET /scopes`。学生通过 `PATCH /learning-scope` 明确选择，浏览地图或进入预设练习不会改变选择。确认章节后，`GET /learning-context` 的 `initial_preview` 提供知识点数、预计段数和总题量；以建立轮次时的已发布题库为准。

`initial_completed` 表示当前章节是否完成初诊。复测期间该值保持为 true，`stage` 为 `retest`，`diagnostic` 返回进行中的复测。复测完成后恢复展示本章初诊，复测详情仍可按轮次 ID 查询。

`POST /diagnostics` 传 `{}` 创建章节初诊，传 `knowledge_id` 及可选 `target_level` 创建该点复测。复测要求本章已完成初诊。轮次返回 `kind`、实际 `question_count` 和缺题的 `missing` 组合。每个知识点在四个认知维度分别取最多三题。全章无题返回 409。已完成的知识点复测仅更新本轮涉及的证据；章节初诊只表示完成可出题的分段，正式掌握仍由知识点最终小测决定。

迁移 0004 保留旧轮次、作答和资料，只在旧蓝图覆盖全章且含多个知识点和维度时承认历史初诊。无法还原启动意图的轮次保留为历史测试。章节成员变动后使用新的初诊，原作答可从历史查看。

### 自主 AI 加练、订正与测试恢复（2026-12-08）

| 操作 | 请求 | 前端如何使用结果 |
|---|---|---|
| 查看和订正错题 | GET /knowledge-points/{id}/progress-detail 的 correction_question_keys；POST /knowledge-points/{id}/corrections/{question_key} | 未掌握时按当前集合题序返回各题最近一次有效提交仍答错的版本。已掌握时待订正列表为空，仍可从原作答记录主动订正。点某题可领取单题任务，用原有 POST /tasks/{id}/attempts 提交。更新后的进度和剩余错题可再次查询。 |
| 中止知识点复测 | POST /diagnostics/{id}/cancel；原有 restart 接口继续可用 | 复测进行中，正式证据保留上次结果；本轮已答题数从 segments 读取。完成最后一段才更新正式证据。主动取消或因全部目标题退役而重建时，原轮次变为 superseded，返回 200，可回到地图自主选点。有可用题时重建返回 201。章节初诊仍须完成。 |

[旧版请求示例与路由表](https://github.com/AbracaSora/Aristotle/blob/336ab2b/docs/software/backend_api.md#1-路由清单)

</details>
