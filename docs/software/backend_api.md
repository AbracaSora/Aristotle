# 后端 API 联调约定 v0.1（基础接口）

> **2026-12-17**　撤销 `POST /api/v1/recommendations`（404）。`POST /api/v1/tasks` 缺少 `knowledge_id` 返回 422。旧流程版本 `learning-flow-0.4` 的新片段从 `pending` 开始，历史 `recommended` 可读。没有进行中活动且整章已完成时，`learning-context.stage` 返回 `map`。定向普通练习完成后 `next_action=map`，不再自动创建任务。旧诊断分段和指定点资料复测保留各自完成标志。

## 地图、课程入口和进度

学生从已发布知识点进入练习，资料从头像菜单独立访问。详细操作与版本判断见 [联调清单](student_backend_handoff.md#团队联调清单)。以下保留地图缓存和启动行为，12 月 16 日的单题接口仅适用于旧版预设任务。

同一学生切换地图和列表时复用画布。从练习或学习记录回到地图时重新请求 `GET /subjects` 和 `GET /progress`，更新期间禁用练习入口。过期响应不能覆盖新目录，读取失败显示重试入口。地图缓存不跨账号共享，练习创建与提交协议不变。

地图的后台绘制只使用科目、章节和绘图参数。预加载使用已读取的科目和章节目录，最多传入另外三科的种子和章节摘要，不新增 API 请求。知识点的开放状态和作答进度仍以当前服务端响应为准。地图按 `completed_count` 占 `total_count` 的比例绘制练习进度条，展开区只显示先修标签。未解锁时按 `unmet_prerequisite_ids` 过滤直接先修，仅当前驱的 `prerequisite_qualified` 为真且未列入未达标列表时显示对勾。展开卡片不请求新数据。未完成时不再额外提示剩余题数及先修门槛，完成后保留订正提示。切换视图与缩放不会创建任务或提交答案。

本地一键启动先完成建表和目录检查。已导入旧版四科演示资源但缺少目录的本地开发库，在图谱、范围和题目校验通过后补齐课程快照。`GET /subjects` 仍只返回已发布的课程，不从诊断表推断发布状态。本地一键启动对全新开发空库初始化演示资源，并通过与练习任务相同的预设题读取函数检查可学入口。无有效入口时停止一键启动。独立 API、主动下架或运行期间内容变化仍可能返回空列表，接口语义保持不变。

地图点选、高亮与定位不会创建任务。当前界面用 `knowledge_id` 申请普通练习，按取得的 `policy_version` 展示。新版允许整卷草稿与提交，不要求 `next_question_key`。旧版根据该键续做。交卷、变式和小测后重新拉取共享进度。知识点掌握后没有待订正状态。旧版交互见 [当时的接口记录](https://github.com/AbracaSora/Aristotle/blob/6ccb785/docs/software/backend_api.md)。

## 本机向量模型

[运行 BGE-M3](local_bge.md)使用既有 `POST /api/v1/retrieval/search` 契约。语义和混合检索均保留 `allow_external_query` 确认。向量化许可与问答、加练分开。模型提供方的 `_LOCAL=1` 仅影响该提供方，允许空密钥且不使用共享模型代理。

## 学习流程联调注意事项

[本机验证范围与蓝图示例](learning_integration_check.md) · 服务明确报告免费额度耗尽时，适配器记录脱敏错误码 `provider_quota_exhausted`。资料任务通过 `result.error` 读取失败原因，引用依据 `result.citations` 对照 `result.sources` 中的 id、title 和 location 显示。

[实施与验收清单](backend_implementation_plan.md) · [平台提示](hints_implementation.md) · [学习记录、报告和助手](records_implementation.md) · [个人资料和加练](materials_implementation.md) · [完整 OpenAPI](openapi.json)

以下路径均省略 `/api/v1`。使用新版前先运行迁移至 `0009_point_access`。维护者可查 `GET /admin/curriculum/readiness`。每点 `first_ready` 表示已配蓝图且四维题库各至少 3 题，`all_allocations_ready` 表示每维至少 6 题。演示导入读取各点自带的 `final_blueprint` 和 `preset_version`，不会为旧内容猜测蓝图。发布新增直接前驱时保留原图已开放权限。存在未交的新版普通卷时冲突换版返回 422。

| 交互 | 客户端须遵守的契约 |
|---|---|
| 草稿与交卷 | 每次保存使用当前 `revision`，正式提交带最新 `draft_revision`，冲突 409 后重读。无版本旧请求仅在未存过草稿或全部已存选择一致时兼容。断线重发成功交卷须保留整组原提交编号与选择。 |
| 学生获得提示 | 普通卷 `POST /tasks/{id}/hints/{question_key}`，个人加练 `POST /ai-practices/{id}/hints/{question_key}`。成功返回 hint。重复读取成功提示不重复扣权。 |
| 判断能否进入下一步 | `progress-detail` 的 latest_correct_count 表示原分，independent_correct_count 表示本卷独立答对数。correction_question_keys 为剩余错题，supplemental_question_keys 为可独立补证的提示题。永久资格看 prerequisite_qualified、ai_test.eligible 和通过卷，历史普通卷依据见 qualification_papers。 |
| 小测生成失败 | 新版按 test_id 轮询失败原因。失败只保留任务回执，原 request_id 重放同一失败，新请求可重用正式卷号，排除最近有效卷的题干。普通重开或取得掌握后未交变式终止，原有已交记录仍可回看。 |
| 小测生成预算 | 默认单次 120 秒、含排队总预算 240 秒，环境变量 ARISTOTLE_FINAL_TEST_TIMEOUT 和 ARISTOTLE_FINAL_TEST_BUDGET。管理员可单独设置 final_timeout_seconds 和 final_budget_seconds，实际单次不超过总预算，最大 600 秒。其他模型沿用原限额。超时与作答未通过分开处理。 |
| 统一学习记录 | `GET /learning-records` 按轮分页，`GET /learning-records/{round_id}` 展开。加练逐题提交后可查，变式归原题。 |
| 报告和答疑 | `POST /me/learning-report` 仅传 request_id，返回 202。查询 `GET /me/learning-report/jobs/{job_id}`，成功后读 `GET /me/learning-report`。聊天用 `POST /learning-assistant`，模型可按授权调用只读工具。 |
| 资料 | `POST /material-imports/selected` 或 `POST /material-imports/pdf/selected` 至少传一个 targets 值。授权向量化后需运行 import_worker 或 model_jobs 消费队列。按用途选 embedding、explanation 或 practice。 |

## 整体学习报告

[报告读取与更新](../requirements/student_portrait.md#整体报告的查看与更新后端已接入)区分本次生成任务的状态和当前可读的报告。读取只返回本人最近成功的一份或空值，不调用模型。失败、重试和迟到的旧请求不能覆盖较新的成功结果。原有 `/me/learning-portrait` 提供统计快照。整体报告由 `POST /me/learning-report` 主动申请。

## 学习记录按轮次查询（本机已联调）

[学习记录设计](../requirements/point_practice.md#学习记录按轮次组织已确认待联调)要求用任务或试卷标识区分轮次，提供每轮摘要、逐题明细及关联变式。按轮次分页时不拆卷，累计作答数与轮次总数分别提供。当前逐题分页的 `GET /history` 和只覆盖部分任务的 `GET /learning-timeline` 均不能直接代表全部轮次。前端不按日期或相邻题目猜测分组。

本题问答与平台提示共用当前试卷的选项顺序，保留原选项 ID。对绑定未交题的 `POST /learning-assistant`，检测到明确给出选项的回复时，接口返回 502 并提示改问解题思路，不透传该回答，不计一次平台提示。见[验收范围](records_implementation.md#本题答疑验收范围)。

## 辅导助手与平台的接口边界

学生调用 `POST /api/v1/learning-assistant` 时传 `message`，可附 `knowledge_id`、同一话题最多 8 轮 `exchanges`，绑定题时同时传 `round_id`、`question_key`。授权项 `include_statistics` 和 `include_materials` 是严格布尔值，默认均为 false，启用任意一项须指定知识点。前者开放本人本点学习查询，后者允许查阅已授权用于解释的本点和本章个人笔记。实际执行哪些查询由模型决定。

成功返回 `answer`、来源类别 `sources`、按执行顺序排列的工具名 `tool_trace` 和实际检索到的出处 `references`（title、location）。直接回答时后两项为空。授权缺少知识点返回 422，越权绑定他人试卷返回 404。上游调用失败、工具越界、非法输出、撤权或查询超限返回 502 和脱敏错误说明。前端不得把失败转换成提示、作答、报告或其他业务事件。见[工具明细与实测记录](records_implementation.md#答疑工具与查询权限)。

[辅导助手](architecture.md)仅返回对话内容及答疑所需的来源信息。聊天出题不触发正式加练、变式、交卷或报告接口。平台不要求助手回传 `hint_provided`。自由对话不参与独立作答认定和画像计算。

**平台提示（后端已接入）**　普通练习交卷前、个人 AI 加练逐题提交前，学生可以主动获取解题思路。平台校验学生、轮次、题目和提交状态，自行请求模型并在成功提供有效提示后记录本题使用情况。仅点击、请求失败和提交后查看解析均不计入。重复请求不重复降权，续做保留同一轮的使用情况。变式题提交前和最终小测交卷前不开放本题提示。

## 知识点分阶段练习 mastery-v4

> **独立证据**　[提示与独立作答](../requirements/point_practice.md#普通练习中的提示与独立作答后端已接入)要求支持提示后答对的原题申请变式，按原卷去重计算先修资格。进度详情分别返回独立答对数和可补证的原题。

> **画像计算**　普通练习和个人 AI 加练提示后答对时，调整画像的 weight 和 accuracy，total、correct 保留实际计数。见[画像设计](../requirements/student_portrait.md#提示后答对的画像权重降权已确认参数建议待验证)。

> **待联调**　个人加练从知识点创建，变式从原卷原题创建。即使共用作答接口，服务端也应根据已保存的原题关联识别变式，提交前禁止为该题提供 AI 提示或解析。提交后可回看解析，答错后可重新申请新变式。见[练习设计](../requirements/point_practice.md#个人-ai-加练与-ai-变式题设计已确认)。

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

## 个人资料范围与检索

检索接口保留已有公共来源和学生本人资料的权限边界。本阶段不增加独立公共知识库的导入或管理接口，个人资料自动索引只处理本人授权的资料。

### 手动多选关联范围（后端已接入）

- 学生上传及改关联时显式选择至少一个章节或知识点，可跨章混选。新版文本请求用 `targets` 数组，PDF 表单重复传 `targets`。已有单值 `target` 等同一个元素，禁止同时传两种格式。空选择或任一目标失效时整次拒绝，不默默改为自动关联。原有存量记录仍可读。
- PDF 单文件上限沿用 20,971,520 字节和 100 页，粘贴文本上限 20,000 字符。大小和页数分别校验。超限不保存为可检索资料。上传只做本地抽取、切分、保留页段信息和手动关联，不调用 LLM。没有文本时显式报错，不自动改用外部解析。
- 每份资料只存一份正文和一套片段。保留学生显式勾选的不同目标，检索取并集，按资料和片段标识去重。点查询匹配该点和所属章，章查询匹配该章和章内点。个人加练也按此范围选材。只移除整章时仍保留显式选中的点。
- 原子替换关联集合。仅调整顺序或重复同一选项不构成变更。集合实际变更时沿用撤销授权、失效旧索引和解释的规则。删除、越权及检索范围校验覆盖全部关联。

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
| 许可与变更 | `PATCH /materials/{id}/external-consent` 控制整份资料是否允许模型处理，默认关闭。生成、向量索引和语义问题仍需当次许可。`PATCH /materials/{id}/target` 传 `{"target":"point:linear"}` 调整整份资料的范围，变更后清除旧索引、相关解释及模型许可。旧版片段接口不能改写此类文档。删除继续使用 `DELETE /materials/{id}`。 |

### 个人资料辅助加练

[个人加练](../requirements/point_practice.md#个人-ai-加练与-ai-变式题设计已确认)继续沿用当前知识点和题量。服务端确定本人身份与检索范围，不接收学生指定的来源列表或检索参数。加练生成时读取本点表现和本人许可范围内的相关片段。变式和小测不携带这些信息。

加练使用本人明确授予的 practice 许可。开始加练时应告知资料用途，无需另加选材步骤。现有请求编号、题量、旧问答许可和 MinerU 解析许可均不能单独证明授权。当前按知识点名称做本地关键词排序，最多取 6 条相关片段。没有匹配资料时只使用本点信息。生成、重试前复核资料权限和范围，结果保存前再次验证。授权失效时丢弃受影响的结果，按原流程重新生成，避免将私人片段带入共用的变式或小测生成流程。

### MinerU 公网适配

参考 [MinerU v4 精准解析 API](https://mineru.net/apiManage/docs)。沿用 20 MB、100 页限制。worker 在受限子进程预检文件类型、加密与页数，核对授权后以固定文件名和随机 data_id 申请单文件批次。请求使用 pipeline，启用表格和公式，is_ocr 为 false。签名地址仅用于上传，轮询完成后核对 data_id 并读取结果。只向官方控制接口发送 Bearer 凭据。两个文件传输地址限定为已验证的 HTTPS 存储和下载主机，不跟随重定向。

单次请求最长 30 秒，云端阶段最长 180 秒，运行中任务的清理阈值为 240 秒。本地任务仍为 60 秒。下载包上限 64 MiB，仅在内存读取至多 12 MiB 的 content_list.json，不解压文件到磁盘。表格按行转成文字，公式保留 LaTeX，原始 page_idx 从零转为一开始的页码。按页和内容块聚合，超长单块沿用检索分段逻辑。完成、失败或过期时清除队列内 PDF。响应中 implementation 为 `mineru-pipeline`，不返回授权信息、签名地址、第三方原始报错或 PDF。

## 2026-12-14 学生端入口

学生登录后从地图直接练习。以下路径均在 `/api/v1` 下，使用学生本人的 Bearer 会话。[交接与验收](student_backend_handoff.md) · [完整结构](openapi.json)

| 场景 | 请求与数据口径 |
|---|---|
| 只有图谱 | `POST /knowledge-points/{knowledge_id}/reviews` 无请求体。首次或新一轮返回 201，同一学生恢复本轮返回 200。响应为 `TaskView`，单一维度任务的 `target_level` 取该维度，混合题集返回 `null`，认知维度以每题的 `level` 为准。复习对完整题集重新洗牌，当前轮次的题序固定。 |
| 作答与完成 | `POST /tasks/{task_id}/attempts` 使用原提交编号重试。同一轮的已答题不可覆盖。图谱任务交齐后用 `POST /tasks/{task_id}/actions` 提交 `complete`。换版、锁定或切换到已发布课程后，失效的图谱轮次拒绝新作答。 |
| 地图进度 | 图谱使用 `GET /curriculum-progress`。首次达标须全题已答且最近正确数至少为 `ceil(2N/3)`。已取得的资格一直保留。已发布课程继续使用 `GET /progress` 和预设任务，`retry-preset` 也会重排题序。 |
| 画像 | `GET /me/learning-portrait` 仅返回自己的上次快照或 `{"portrait":null}`。以 UUID 型 `request_id` 调用同路径 POST，成功返回 200。同一账号同一请求重放原快照，无有效作答返回 409。新增迁移 `0006_learning_portrait`。 |
| 画像统计 | 统计当前已发布题目关联的全部有效作答，含订正。按稳定题号的最近一次作答比较各维度正确率和错题数，重合时优先列出待巩固项。无样本的正确率为 null。没有主动选题证据时偏好为空。个人 AI 加练和最终小测各有独立记录。 |

## 旧版学习接口与兼容说明

2026-11-23：408 课程、完整预设任务、完成度/解锁及 AI 最终小测接口已补齐，见 [实现对照与部署](apifox_api_408_implementation_check.md)。新对象使用 ISO 时间；旧诊断任务仍按本页约定，预设任务响应使用新版结构。

状态：后端原型已实现，Vue 学习端已接入，整体需求与正式发布仍待评审验收。基础路径 `/api/v1`，内容为 JSON，认证为 `Authorization: Bearer <access_token>`。时间字段使用 UTC Unix 秒，前端 `new Date(created_at * 1000)` 转成本地时间显示。

2026-10-28 新增范围、诊断轮次、任务动作、资料 job、mock 标注、纠错和系统管理，见 [原设计对齐流程与新增 API](design_aligned_workflow.md)。旧版章节分段继续使用 `/diagnostics`。

运行时 `/openapi.json` 是机器契约，`/docs` 可交互调用。公开题目响应模型不含答案和解析；只有维护者题目接口，以及学生自己的已提交作答反馈可以包含这些字段。

2026-11-26 的内部重构将一次学习操作的会话、用户和时间归入 `LearnerAction`；诊断与组卷使用含知识图、作答和状态的 `LearningRun`。生成模型调用由 `ModelContext` 传递会话和调用者，`GenerationPrompt` 传递用途、指令、输入和输出预算。前端继续使用已导出的 [OpenAPI 契约](openapi.json)，测试比对全部路径、方法、参数、响应及组件。

## 章节范围、先修和诊断题

`GET /learning-state` 用完整知识图和当前学生的作答计算证据，响应只含所选章节的知识点。跨章前驱仍可出现在 `unmet_prerequisites` 中。`GET /knowledge-map` 返回全图。`POST /diagnostics` 只为选定范围内的目标组题，允许对尚未解锁的目标做摸底。初测、复测和重建诊断均按该学生历次已提交的作答判断是否见过同一题号，包含已停用的旧版本。优先选未作答的题，再按上次作答时间从早到晚补足本段。任务的 `warnings` 会给出重复题数。已建立的诊断保留组题时的快照。

兼容模式下，未发布课程且已选章节时，`POST /tasks` 只为明确指定的知识点组题，沿用该章节历史诊断要求。同一知识点未完成的练习可复用，显式维度冲突返回 409。不同知识点互不替换。换题限本点，先选未做过的题，再选最久未做的题。已发布课程按预设练习契约处理，不要求先完成章节诊断。

## 1. 路由清单

| 方法及路径（省略 /api/v1） | 权限 | 说明 |
| --- | --- | --- |
| POST /auth/register | 公开 | 学生自助注册，201 返回与登录相同的会话。账号名支持 2–32 个 Unicode 字母、ASCII 数字、下划线或短横线，去除两端空白并区分大小写。密码为 8–200 个字符。重名或保留账号名返回 409，额外角色字段及无效输入返回 422。 |
| POST /auth/login | 匿名 | username、password；返回令牌、过期时间和身份 |
| GET /auth/me | 已登录 | 当前用户与角色 |
| POST /auth/logout | 已登录 | 撤销当前令牌，204 |
| GET /knowledge | 已登录 | 当前图版本及节点/先修关系 |
| GET /learning-state | 学生 | 14 天知识状态与各认知维度摘要 |
| POST /tasks | 学生 | 必传 knowledge_id，按点创建任务返回 201，已发布课程续做返回 200 |
| GET /tasks/{task_id} | 所属学生 | 固定任务、公开题目和本人已提交反馈 |
| POST /tasks/{task_id}/attempts | 所属学生 | 程序判分、原子保存和幂等重放 |
| GET /history?limit=50&offset=0 | 学生 | 本人历史、累计作答 total 与累计正确 correct_total；包含停用题目标记；limit 最大 200 |
| GET /materials | 学生 | 本人未删除资料 |
| POST /materials | 学生 | 新文字资料，初始待确认，201 |
| PATCH /materials/{id} | 所属学生 | 修改知识点关联及确认状态 |
| DELETE /materials/{id} | 所属学生 | 清除当前业务字段原文并保留墓碑，204 |
| POST /admin/graphs | 维护者 | 校验并发布新图快照，201 |
| GET /admin/questions | 维护者 | 题目全部版本，含答案、解析和来源 |
| POST /admin/questions | 维护者 | 创建不可变内容版本，201 |
| POST /admin/questions/{key}/candidates | 维护者 | 手动录入候选并校验；不直接发布，201 |
| GET /admin/candidates | 维护者 | 候选及审核状态 |
| POST /admin/candidates/{id}/review | 维护者 | 批准/驳回；批准需核验内容与最终标签 |
| POST /admin/questions/{key}/retire | 维护者 | 停用版本并记录审计 |
| GET /admin/audit?limit=100 | 维护者 | 公共内容变更审计，limit 最大 200 |

`/health`、`/demo`、`/docs` 和 `/openapi.json` 不需要认证；它们不提供私人学习数据。其余权限由服务端逐请求验证，猜到另一学生的资源 ID 也返回 404。

## 2. 学习流程示例

登录：

```json
{"username":"student1","password":"demo-password"}
```

将返回令牌放入后续请求头。创建任务：

```json
{"mode":"diagnostic","knowledge_id":"linear"}
```

也可请求 `{"mode":"practice","knowledge_id":"linear","target_level":"remember"}`；指定知识点仍须满足先修条件。此示例适用于未发布课程且未选章节的旧演示库。

任务响应主要字段：

```json
{
  "id":"由服务端生成的任务 ID",
  "mode":"diagnostic",
  "graph_version":"ds-demo-v1",
  "policy_version":"baseline-0.1",
  "knowledge_id":"linear",
  "target_level":"remember",
  "status":"ready",
  "question_keys":["l1:v1","l2:v1","l3:v1"],
  "warnings":[],
  "reason":"基于知识状态与先修约束的解释",
  "questions":[
    {"key":"l1:v1","question_id":"l1","version":1,"knowledge_id":"linear","prompt":"线性结构中，元素之间的基本关系是？","options":["一对一","一对多","多对多"],"level":"remember","status":"published","dataset":"demo-seed"}
  ],
  "materials":[],
  "attempts":[]
}
```

上例省略时间、资料 ID、证据快照、其他题目和说明字段，完整结构以 OpenAPI 为准。`status=material_review` 表示只有资料可复习；`content_unavailable` 表示该目标无题也无已确认资料，两者都不是“关卡已完成”。少于 3 题将返回明确 warnings。

图谱练习与课程预设题的 `questions[].options` 已按本轮展示顺序排列，同一任务内固定。不要根据题库顺序推算学生看到的位置。

- 图谱的选项是字符串，建议提交 `selected` 原文。若用 `selected_option_id`，A、B 等按本轮展示顺序解释，返回的正确选项编号也按本轮顺序计算。
- 课程预设的选项带有稳定的 `id`。例如第一项可能是 `{"id":"C","text":"栈顶"}`，选中它应提交 `"C"`。用反馈的 `answer.option_id` 在同题选项中查找文本，不能用字母推算数组下标。

提交至 `POST /tasks/{id}/attempts`：

```json
{"question_key":"l1:v1","selected":"一对一","submission_id":"b7d3df34-6a21-42c1-91ad-b6e8bc920771"}
```

`submission_id` 在用户第一次点击时生成，**网络超时、响应丢失后的重试复用原值**。同一任务同题只接受首次答案；同键用于不同题/任务/选项返回 409。首次成功 `replayed=false`；重复成功返回同一作答记录且 `replayed=true`，不会增加历史条数或证据。错误选项不属于题目选项时返回 422。

提交响应包含 selected、correct、answer、explanation、题目版本和作答时间。之后可重新读取 `/learning-state`，或返回地图自主选择练习。历史保留同题重复练习，但规则窗口内每个稳定题目 ID 只计首次有效证据。

## 3. 资料

```json
{"title":"栈笔记","text":"后进先出，操作发生在栈顶。","knowledge_id":"stack"}
```

文字上限 20,000 字符、标题上限 80；空白正文无效。新资料总是 `confirmed=false`。确认或纠正关联：

```json
{"knowledge_id":"stack","confirmed":true}
```

直接粘贴来源为“粘贴文本第 1 段”；已确认来源现可分段检索并保留字符位置，文本型 PDF 抽取现通过 `POST /material-imports/pdf` 排队导入并保留页码，扫描件不支持 OCR。删除后历史任务的资料引用返回 `unavailable=true` 和原因；不再返回原文。取消或改变关联同样会阻止旧任务继续展示不匹配资料。

## 4. 维护与审核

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

## 5. 错误与兼容

业务错误统一为 `{"error":{"message":"可展示原因"}}`；输入错误额外带 fields（location、message、type），不回显密码或私人原文。OpenAPI 对 401/403/404/409/422/503 使用统一 ErrorView 响应定义。

| HTTP | 前端行为 |
| --- | --- |
| 401 | 会话无效，重新登录 |
| 403 | 角色不具备权限，不重试提交 |
| 404 | 资源不存在或不属于当前账号 |
| 409 | 幂等冲突、状态/版本变化或先修未满足；展示原因并刷新 |
| 422 | 修正输入，不自动循环重试 |
| 503 | 尚无知识结构，维护者需初始化或发布 |

数据库竞争、服务故障等非业务错误不应被前端当作成功；本原型尚未实现统一追踪 ID、故障告警及所有 5xx 的 JSON 错误模型。

Vue 现在通过上述接口创建新任务与作答；业务数据不再写入 localStorage。旧浏览器记录只有题目 ID、对错、时间，无法作为可信服务端作答导入，本次不自动读取、上传或删除它们。登录令牌与当前任务 ID 仅保留在当前标签页 sessionStorage。

## 6. 学习地图、检索与真实模型（2026-11-08）

路径均以 `/api/v1` 为前缀，须携带现有 Bearer 会话。结构以 OpenAPI 为准；完整业务及模型配置见 [学习空间实现](learning_space_implementation.md)。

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

新任务返回 202 表示已接收，不能作为模型成功；轮询 `/jobs/{id}` 直到 succeeded/failed。默认后端响应后执行，也支持独立 worker。mock `/jobs/{id}/run` 不接受真实任务。关键词检索不发外部请求；语义查询是有总预算的同步请求，前端对应超时为 65 秒。私人资料须逐份授权，不能只用请求中的 allow_external 绕过。

索引按批处理。每批选择片段和每次调用模型前都会重新读取授权与片段指纹，供应商返回可重试错误时也重新检查。若撤回已生效，后续批次跳过该私人片段，携带旧片段的整次重试终止。保存向量或解释前再核对一次。已经送达供应商的请求无法追回。

模型相关错误额外包含 `error.code`：403 consent_required、409 source_unavailable、413 scope_too_large、429 quota_exceeded、503 not_configured/disabled；无有效语义索引明确提示，不用关键词结果冒充。供应商或输出校验错误为 502；异步执行的错误记录在失败 job 中，返回可展示的脱敏原因。

## 2026-11-25 资料导入与服务配置更新

`POST /material-imports/pdf` 使用 multipart：file 为PDF、title可选（1–80字），成功返回202 queued。鉴权并选择学习范围后可用；文件超过20MB返回413，非法头返回422。使用本人 `POST /jobs/{id}/run` 领取真实抽取，成功返回 material_id/chunk_count/requires_confirmation；加密、无文本层、损坏或超过100页写入failed及明确原因。抽取结束删除任务中的临时PDF字节，来源片段保持待确认。上述手动领取为历史接口。当前启动脚本会启动 `import_worker`，导入与自动索引各有任务状态。

管理员 provider-settings 增加 live 模式。超时、重试、任务总预算和标注限额实际作用于真实适配器。服务地址、候选模型和密钥在后端配置，管理员通过 `generation_model` 切换实际模型。`model_name` 为旧版模拟标注保留。返回 `implementation=runtime-config`。个人默认 100 次/日，标注全局默认 200 次/日，按上海自然日预留重试调用额度。模型任务从创建时计算总预算，包含排队，超时不再开始外部调用。小测反馈失败提供 error_code 及规则建议，成绩先保存。

最终小测整卷提交后，服务端先保存评分和掌握事件，随后生成学习建议。评语使用该学生在本次交卷时间之前最近 20 条答题记录，不足 20 条取全部。预设练习、订正、诊断和此前的小测按题合并，按服务端时间从近到远选取。个人加练单独保存。时间相同的记录因无法确定先后顺序而排除。即使稍后才恢复生成，后续练习和试卷也不会进入这次反馈。

恢复进程每批最多选取 20 条未领取或领取已超过 30 分钟的待处理评语。未领取的可继续处理，超时领取的保留规则建议并记录 `interrupted`。已超时的出卷任务收到迟到的模型响应时，仍保留原来的中断状态。[小测课程回归](../../tests/integration/curriculum/test_final_test_jobs.py)


完整开发/运行边界见 [后端对齐记录](backend_alignment_20261125.md)。

## 资料worker补完（2026-11-26）

资料任务现可由`python -m aristotle_backend.import_worker`自动处理；原本人`POST /jobs/{id}/run`复用同一领取逻辑。任务冻结范围/图版本，抽取前后重查权限，完成/失败清理任务内原PDF。PDF在独立进程中受30秒墙钟/CPU限制；Linux限512MiB地址空间，macOS不宣称相同内存硬限制。运行60秒未完成和排队24小时过期任务标失败并要求重新上传。详见[实现与验证](worker_and_logs_20261126.md)。

## 408 课程先修门槛与重练（2026-11-26）

**解锁和掌握只前进。** 每个直接前驱各自曾经完成非空题集且当时按各题最近一次有效作答达到至少 2/3，或已通过该前驱最终小测。所有前驱分别达标后，后继永久解锁。同一学生、同一知识点保留首次取得的资格和小测通过证据。掌握后的错答只写入作答记录并参与事实统计，不降级、不重新上锁、不增加待订正任务或学习状态。课程批量／单点／详情返回最新答对题数、所需题数和先修资格。重练走 `POST /api/v1/tasks/{task_id}/retry-preset`。完成、解锁和最终小测掌握分别判定，详见[交接最新规则](backend_handoff_objects_408.md)。

## 2026-12-01 发布入口与输入错误

生产同源入口使用 `aristotle_backend.release:create_app`，根路径提供打包的 Vue 客户端，`/demo` 保留调试页；API 使用原路径与鉴权。维护者向 `POST /api/v1/admin/curriculum` 发布标准题时，若带时区的创建或更新时间换算到 UTC 后超出可表示年份，返回 HTTP 422。复现与两端边界见 [Issue #11](https://github.com/AbracaSora/Aristotle/issues/11)。

资料解释任务对模型回复分两步校验。先检查 JSON 字段类型，`insufficient_evidence` 只接受布尔值。再检查每个引用 ID 均来自本次所选来源且没有重复。声称证据充足时必须至少有一条引用。校验失败时，任务返回 `invalid_output`，学生端没有可展示的模型答案。[解释任务回归 A03–A04](../../tests/integration/test_cases.md#智能体运行时护栏)

## 管理台与资料删除

`GET /api/v1/admin/provider-settings` 返回表单 `settings`、配置状态 `generation` 和实际限制 `active_limits`、`final_test_limits`。其中 `generation.models` 是服务端允许的模型名，`generation.model` 是当前选择或后端默认值，`generation.configured` 只说明配置完整。管理员的调用统计来自 `GET /api/v1/admin/model-calls` 最近 100 条记录的 `external_calls`，一次重试也计入实际请求。禁用或配置无效时，限制字段为 null。

`PATCH /api/v1/admin/provider-settings` 可只发送 `{"generation_model":"glm-5.3-flash"}`。传 null 跟随后端默认值，省略则保留原选择。只改模型保留现行重试和时限。普通学生访问返回 403，提交名单外的模型名、密钥、服务地址或密钥文件路径返回 422。保存后返回新版本号并记录审计。变更不触发模型探测。密钥、路径和服务地址均不随响应返回。

平台发起生成时使用同一实例的选择。排队的组卷、解释、标注和新建报告任务记录服务与模型标识，执行前发现标识变化则停止。助手在相邻两轮查询间发现模型变更也会停止，学生可重新提问。已发出的请求无法撤回。BGE 向量索引使用独立配置。[本机示例](learning_space_implementation.md#模型服务配置)。

`DELETE /api/v1/materials/{material_id}` 仅接受资料所有者的请求。启用独立日志后，每次成功响应 204 前都已持久化删除意图并清除业务内容。记录失败返回 503，可重试。安装及重放操作见[部署与恢复](deployment.md#资料删除与恢复)。

管理员保存配置的 PATCH 回执也包含同一组 `active_limits`。页面先显示已保存的生效值，再刷新任务和审计列表。列表暂不可用时仍显示保存结果。

学习记录 `GET /api/v1/history` 的每条作答返回 `prompt`，取自 `question_key` 指向的实际题目版本。历史和停用题沿用该版本的题干，纠错仍使用版本键。

### 章节初诊与复测（2026-12-08）

正式课程发布后，每个含已发布知识点的开放章节出现在 `GET /scopes`。学生通过 `PATCH /learning-scope` 明确选择，浏览地图或进入预设练习不会改变选择。确认章节后，`GET /learning-context` 的 `initial_preview` 提供知识点数、预计段数和总题量；以建立轮次时的已发布题库为准。

`initial_completed` 表示当前章节是否完成初诊。复测期间该值保持为 true，`stage` 为 `retest`，`diagnostic` 返回进行中的复测。复测完成后恢复展示本章初诊，复测详情仍可按轮次 ID 查询。

`POST /diagnostics` 传 `{}` 创建章节初诊，传 `knowledge_id` 及可选 `target_level` 创建该点复测。复测要求本章已完成初诊。轮次返回 `kind`、实际 `question_count` 和缺题的 `missing` 组合。每个知识点在四个认知维度分别取最多三题。全章无题返回 409。已完成的知识点复测仅更新本轮涉及的证据；章节初诊只表示完成可出题的分段，正式掌握仍由知识点最终小测决定。

迁移 0004 保留旧轮次、作答和资料，只在旧蓝图覆盖全章且含多个知识点和维度时承认历史初诊。无法还原启动意图的轮次保留为历史测试。章节成员变动后使用新的初诊，原作答可从历史查看。

### 自主 AI 加练、订正与测试恢复（2026-12-08）

以下路径均以 /api/v1 为前缀。按 OpenAPI 可查看请求约束与响应字段。学生需要自己的登录会话，维护操作需要内容维护者会话。

| 操作 | 请求 | 前端如何使用结果 |
|---|---|---|
| 创建自主加练 | POST /knowledge-points/{id}/ai-practices，客户端生成 request_id，沿用当前知识点，学生仅需确认 question_count（默认 3，允许 1–20），无需传难度或认知维度 | 知识点解锁即可开始，包括固定题只做了 1/3 或尚未作答时。202 返回 practice_id；同一请求重放定位原记录。不同请求碰到同点在途加练返回 409，从历史继续或主动结束。 |
| 查进度和历史 | GET /ai-practices/{practice_id}；GET /knowledge-points/{id}/ai-practices?limit=20&offset=0 | 轮询 generating，ready 后用 questions 渲染。卷题带 AI 来源和审核标志。feedback 仅含已交题；列表提供状态、题数、已答数、答对数和创建时间。generation_failed 可以用新 request_id 重试。 |
| 逐题提交、退出 | POST /ai-practices/{id}/answers，传 question_key、selected_option_id、submission_id；POST /ai-practices/{id}/abandon | 每题提交后立即返回正确选项、对错和解析；同编号同内容可重放，最后一题后变为 completed。结束未交完的加练得到 abandoned，已交题仍可回看。加练记录独立保存；预设完成数、后继解锁、诊断证据与 mastered 都沿用各自的数据。 |
| 查看和订正错题 | GET /knowledge-points/{id}/progress-detail 的 correction_question_keys；POST /knowledge-points/{id}/corrections/{question_key} | 未掌握时按当前集合题序返回各题最近一次有效提交仍答错的版本。已掌握时待订正列表为空，仍可从原作答记录主动订正。点某题可领取单题任务，用原有 POST /tasks/{id}/attempts 提交。更新后的进度和剩余错题可再次查询。 |
| 中止知识点复测 | POST /diagnostics/{id}/cancel；原有 restart 接口继续可用 | 复测进行中，正式证据保留上次结果；本轮已答题数从 segments 读取。完成最后一段才更新正式证据。主动取消或因全部目标题退役而重建时，原轮次变为 superseded，返回 200，可回到地图自主选点。有可用题时重建返回 201。章节初诊仍须完成。 |
| 自主练习 | POST /tasks，必传 knowledge_id | 不指定知识点返回 422。不会替学生挑选其他知识点。 |
| 关闭未提交的最终卷 | 学生 POST /ai-tests/{id}/abandon；维护者 GET /admin/knowledge-points/{id}/open-tests，POST /admin/ai-tests/{id}/abandon 并传 reason | 维护者可定位阻碍集合换版的卷并逐份说明原因。状态为 abandoned 的卷保留版本和原因。管理端只列试卷摘要；已提交结果保留原有只读契约。 |
| 报告 AI 题错误 | POST /content-reports 保留 question_key、category、message。最终小测题另传 final_test_id，加练题另传 practice_sheet_id | 只允许报告本人已交的那一道题。管理端列表的 reported_question 给出该题的冻结内容，可 resolve 或 dismiss 并填写理由；原始判分和公共题库保持独立。 |
| 查轨迹和库存 | GET /learning-timeline?limit=12&offset=0；维护者 GET /admin/scopes/{id}/question-coverage | 轨迹返回 items、total、limit、offset。库存按知识点和认知维度给出每组可选题数、零题组、1–2 题组、至少 3 题组和本章蓝图题数。 |

新迁移为 0005_personal_papers。个人加练存于 practice_sheets，公共题报告、最终卷题报告和加练题报告共用原处置流程，数据库约束每份报告只绑定一种题源。最终小测工作进程同时消费个人加练生成任务；原有学生作答与试卷无须重新生成。
