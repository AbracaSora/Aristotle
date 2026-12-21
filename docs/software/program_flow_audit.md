# Aristotle 全程序流程核查 · 2026-12-08

> 本文保留当时的评审记录。2026-12-17 已撤销主动推荐，现行学习流程见[学生端交接](student_backend_handoff.md)。

核查对象是本地 master 的 d26cf8d 加当前工作区的章节初诊调整。本文用学生要完成的事串联页面、服务端、数据库和后续反馈。后半部列出可独立认领的修改项、验收动作和逐接口索引。

[学生路径](#学生路径) · [状态与计算](#状态与计算) · [资料与模型](#资料与模型) · [维护与运行](#维护与运行) · [缺口及验收清单](#缺口及验收清单) · [验证记录](#验证记录) · [接口索引](#接口索引)

## 后端处理结果

下文的 15 项是修复前的核查记录。下表对应本轮后端落地状态。接口参数和状态码见[后端对接说明](backend_api.md#自主-ai-加练订正与测试恢复2026-12-08)。

| 原编号 | 后端交付 | 对接或验收归属 |
|---|---|---|
| 01、02、05 | 无题复测可退出，重建也能恢复推荐；进行中的复测保留上次已完成证据；显式推荐目标与已有任务冲突时返回 409 | 前端可提供主动结束按钮，并用分段已答数显示本轮进度 |
| 03 | 节点解锁即能生成个人 AI 加练卷、逐题提交、查看解析和历史，成绩独立 | 需在知识点详情接入自主加练入口 |
| 04 | 当前集合的错题键、单题订正任务、最近作答更新已有接口 | 前端从具体前驱列出可订正题 |
| 06、07 | 学生和维护者可结束在途最终卷；个人卷已交题可举报，维护者可核查该题并回填结论 | 前端接入弃卷、卷内报告及维护操作 |
| 08、09、11 | 草稿属于前端状态；累计统计、题源和标签由现有 API 提供 | 卷面未交选项、展示字段和切账号清理交给前端 |
| 10、12 | 轨迹接口支持分页和总数；OpenAPI 已更新 PDF 能力与现行解释入口 | 前端将轨迹展示与分页对齐 |
| 13、14、15 | 库升级和内容发布分别管理；已提供分章题库覆盖接口 | 内容负责人审核并发布题目；前端持续集成接入浏览器回归 |

复查后的 OpenAPI 收录 81 个路径。本地 PostgreSQL 已升至 0005，原有 29 张业务表的 149 行记录在升级前后逐表比对一致。下列学生路径及接口清单保留最初走查时的结果，可对照上表复验。

## 学生路径

学生面对的学习内容层级是“408 科目 → 章节 → 知识点”。代码和接口中使用的 curriculum 指这套知识结构、先修关系和配套题集；学生从章节开始初诊，在知识点上练习和记录掌握度。

系统有两条可以分别开始的学习路径。408 知识地图允许学生直接走“知识点 → 预设练习 → 订正 → 最终小测”。学习中心走“选择章节 → 分段初诊 → 推荐练习或资料 → 反馈 → 必要时复测”。两条路径共享学生、知识点、公共题目版本和有效作答；各自的完成条件不同。

| 学生的具体操作 | 页面和数据去向 | 持久化结果、返回与中断 |
|---|---|---|
| 注册、登录、刷新、退出 | LoginPanel → auth/register 或 login → User、LoginSession；useLearning 在本标签页保存会话令牌，恢复时读取 me | 自助注册创建学生。令牌摘要入库，8 小时有效。退出撤销会话，过期要求重新认证；重新登录后从服务端读取已有进度。管理角色另走工作台。 |
| 第一次打开地图，查找要学的知识点 | 学习地图读取 subjects、progress，把科目、章节、知识点、先修关系与本人的进度合并；点击地形或文字列表进入章节 | 切换科目或地图章节只改变浏览位置。锁定节点列出未达标前驱，含跨章定位。进入可学节点后，学习中心打开该点详情；查看节点本身不改变初诊章节。 |
| 确定本次初诊章节 | 在选章控件确认 → PATCH learning-scope → LearnerProfile 引用一个已发布 LearningScope → 重新读取 learning-context | 切换章节保留以前的轮次、提交及历史。回到原章可接续；未发布范围拒绝选择。进入地图某个知识点不会自行建立单点初诊。 |
| 初诊前了解工作量，开始初诊 | 后端按该章成员和四类认知活动预估知识点数、分段数、题数；POST diagnostics 冻结 selection、blueprint 和分段 Task | 先按知识点再按认知维度成段，每组从已发布题中最多选 3 道，优先未做或最久未做的稳定题号。整章无题拒绝建卷，部分缺题列出未覆盖组合。每次答题不会重排下一题。 |
| 接受一段题，答一题，中途退出，再回来 | PracticePage → tasks/id/actions、attempts；TaskQuestion 约束题目归属，Attempt 记录提交 ID、题版本、选项、对错、时间 | 后端重新判定题目有效性并按冻结题目答案判分。普通练习逐题反馈；请求丢响应可用同一提交 ID 重试。服务端保存已交题，可从学习中心继续未完成段。 |
| 完成初诊并看下一步 | 各段交够有效答案后点完成 → TaskProgress 更新，全部段完成才关闭 DiagnosticRound；再请求 recommendations | 初诊完成表示已完成本章生成的段。界面仍列缺题维度；初诊结果不直接授予课程 mastered。旧轮次只有范围能证明覆盖本章时才可用于章节门槛。 |
| 接受、跳过、更换推荐 | 服务端读取当前章节、有效作答、先修、题源和资料，保存 Task.decision、evidence_snapshot 和 TaskProgress；学生可查看理由、目标和计划 | 接受进入练习或阅读，更换产生替代安排，跳过结束本项；内容不足会提示。章节存在未完测试时挡住新推荐。点“下一步”按反馈继续下一段、复测或请求推荐。 |
| 看资料后再测同一知识点 | material_review 完成后，反馈携带 knowledge_id 和 target_level → 建立 retest → 在该目标优先分配不同题 | 阅读完成只改变任务状态。复测使用独立的作答证据窗口，旧作答留在历史。开始、停用、重建与取消方面见清单 01、02。 |
| 自选知识点做预设、订正前驱错题 | KnowledgeAiTestEntry → PresetPractice → POST tasks；按学生、集合和版本绑定 PresetTask，完成后 retry-preset 开新练习 | 下次打开能继续该集合任务。答错也算这题已做；重练更新该题最近一次的结果。地图显示最近答对数、应达标数和不足的前驱。回到具体错题见清单 04。 |
| 想让 AI 当场多出几道题练手 | 节点详情当前绑定预设练习和 FinalPaper 两个组件；常规推荐从已发布题库取题 | 交接稿已提到日常 AI 变式练习。学生自主发起、生成专属练习、提交后反馈的整条路径缺失，见清单 03。 |
| 验证是否掌握，查看往次试卷 | 已解锁且做完非空预设集后 → FinalPaper 创建个人小测 → 轮询 → 学生选完整卷后一次提交 → 获取逐题反馈、总分、事件；历史按版本翻页 | 页面当前传 5 题、通过线 0.8。生成时保存规则和示例快照；失败可新建版本；未通过可重测，通过后关闭新建。重放不重复记分。未交的选项只在页面内存，详见 08。 |
| 回看做题记录、追问解释、举报错误 | HistoryList 按页取 history；已交作答可关联资料解释；选题目问题类型并提交 content-reports → 维护者处置 → 学生查看结果 | 公共题已退役时，历史保留版本和停用原因。任务轨迹按 TaskProgress 查询，最终小测另存个人卷历史。不同历史入口的边界见 07、10。 |

实现入口：[页面编排](../../code/frontend/src/App.vue) · [章节和推荐的前端调用（历史版本）](https://github.com/AbracaSora/Aristotle/blob/d26cf8d194809e00158e0df169408e945aeb4c0f/code/frontend/src/useWorkflow.ts) · [地图与前驱导航](../../code/frontend/src/features/map/CurriculumMap.vue) · [学习流程路由](../../code/backend/aristotle_backend/learning_routes.py) · [课程路由](../../code/backend/aristotle_backend/curriculum_routes.py)。

## 状态与计算

| 问题 | 计算粒度与事实来源 | 规则与用户可见后果 |
|---|---|---|
| 当前学哪里？ | 用户 → LearnerProfile.scope_id → LearningScope.knowledge_ids | 选章是持久化偏好。地图选中的点和科目是页面位置。章节成员发生变更时，发布流程会使受影响的进行中轮次及相关任务失效。 |
| 是否做过章节初诊？ | 用户 × 章节 × 轮次；DiagnosticRound.selection、blueprint、status 和各段进度 | active → completed 或 superseded。当前章节成员与已完成初诊匹配才通过门槛。点的 retest 不填充章节初诊标志。切章、系统重建和题目退役应分别处理。 |
| 系统对能力有什么证据？ | 用户 × 知识点，细分记忆、理解、应用、分析；使用已发布题目的有效 Attempt | 最近 14 天、每个稳定题号首次有效作答；对应轮次可截短窗口。点上少于 3 个不同题号为证据不足；达到 3 题、正确率至少 80% 且先修均为初步掌握才给 provisional，否则待巩固。维度有自己的题数、正确率和最后作答时间；维度够 3 题表示有多题证据。 |
| 课程知识点学到哪里？ | 用户 × 知识点 × 当前预设集合及其版本 | 0 题完成为 new，部分为 learning，全做完为 covered；该集合有已通过的最终小测且仍满足完成条件为 mastered。空集合不算完成。地图摘要同时折叠出 locked、available、completed、mastered，页面结合已做题数显示练习中。 |
| 哪些后继能进入？ | 每个直接前驱分别检查历史达标和小测通过记录 | 每个直接前驱各自曾经完成非空题集且当时按各题最近一次有效作答达到至少 2/3，或已通过该前驱最终小测。所有前驱分别达标后，后继永久解锁。 3 题首次全错只算完成。订正两题后取得资格，随后再次答错不撤销。 |
| 最近正确率与累计正确率为何不同？ | progress-detail 汇总当前预设题所有有效提交，同时统计每个版本的最近结果 | 累计准确率 = 历次答对数÷历次提交数，用于统计；首次达标时按各题最近一次结果判断，之后正确数仍如实统计。诊断窗口内首次有效结果用于学习证据。诊断若答的是当前预设题，也可计入预设完成；最终 AI 卷的答案保存在 FinalTest，不进入预设分母。 |
| 下一项安排怎样选？ | 章节内目标、可用认知题、近期作答、课程前驱门槛及个人资料 | 优先需要巩固，再补证据，再复习；同类目标考虑有题的维度缺口、近期练习和拓扑顺序。理解有多题支持而应用不足可转应用；连续应用困难且有合适来源可转阅读理解材料。选择结果随任务保存，不能凭一份阅读记录增加能力证据。 |
| 为什么小测重试没有重复发卷或重复判分？ | FinalTest 固定用户、知识点、集合版本、卷版本、request_id、规则、题目和答案快照 | generating → ready 或 generation_failed，ready → submitted。创建和提交分别有幂等 ID。服务端按正确题数÷总题数与本卷阈值比较，先保存判分，再生成辅助评语；模型反馈失败保留规则建议及分数。 |
| 一个“完成”会写哪些地方？ | 普通提交写 Attempt；分段完成写 TaskProgress、必要时更新 DiagnosticRound；小测写 FinalTest.result；资料阅读只动任务 | 课程进度和诊断状态从对应记录计算。UI 刷新地图、任务或历史是重新读取，不是第二次记分。注销、切章、退役、集合换版与新开复测各有独立的失效范围。 |

计算依据：[规则引擎](../../code/core_engine/aristotle_core/policy.py) · [轮次身份](../../code/backend/aristotle_backend/round_selection.py) · [证据窗口和学习安排](../../code/backend/aristotle_backend/workflow.py) · [课程聚合](../../code/backend/aristotle_backend/curriculum.py) · [不可变试卷与判分](../../code/backend/aristotle_backend/final_papers.py)。

## 资料与模型

| 操作 | 输入 → 处理 → 保存 | 谁能看到、怎样恢复 |
|---|---|---|
| 学生粘贴文本、上传文本型 PDF | 标题、正文或文件 → 导入任务 → 分页或分段抽取 → 名称匹配推荐知识点 → Material、SourceChunk；单份 PDF 上限 20 MB、100 页 | 学生在导入列表查看状态。空文本、扫描件、加密或超限分别报错。真实 PDF 的暂存数据清理后，失败恢复通常需要重新上传。 |
| 学生复核和更正片段 | 查看片段及页码/段号 → 选知识点 → pending、confirmed 或 rejected | 只有已确认关联进入个人学习资料。改关联、撤回确认与允许外发是不同操作。个人导入不会改公共课程图。 |
| 检索知识点相关资料 | 汇合公共 LearningResource 与本人已确认片段；关键词按词项匹配，语义使用当前模型命名空间与有效向量，混合模式组合两者分数 | 关键词可在本地使用。语义查询要同意外发查询；建立私人片段索引还须该资料授权。无有效索引会提示建立；模型、文本或权限变化后需重新校验。结果返回来源 ID、正文及定位信息。 |
| 用资料解释已交题或知识点 | SourceExplorer → 选引用片段、单次同意 → explanations → ServiceJob → 模型 → 校验回答及引用 → 带来源的结果 | 作答上下文取自本人的已交记录。模型任务排队、运行、成功或失败可查询；失败保留原题解析和学习进度。索引和解释都不会写 Attempt。 |
| 撤回外部处理或删除讲义 | 撤回授权使相关索引/派生结果失效；删除先登记独立删除日志，再清除在线资料及派生数据 | 历史任务能说明来源已删除。恢复数据库备份后重放删除日志，避免把已删除的资料重新提供给用户。 |
| 三种生成用途 | 内容维护者发起题目标注，产出待审候选；学生请求基于资料的解释，产出有引用的文本；最终小测 worker 按例题出私有新卷 | 标注经维护者核验才用于公共发布。动态小测题标记 AI 生成、未人工审核，不自动进入公共题库。小测判分由程序执行。embedding 用于查找相近片段。 |

依据：[导入](../../code/backend/aristotle_backend/import_jobs.py) · [来源与撤回](../../code/backend/aristotle_backend/assistance_routes.py) · [检索](../../code/backend/aristotle_backend/retrieval.py) · [模型任务](../../code/backend/aristotle_backend/model_jobs.py) · [最终出题](../../code/backend/aristotle_backend/final_generation.py) · [删除重放](../../code/backend/aristotle_backend/deletion_journal.py)。

## 维护与运行

| 操作者与操作 | 数据和状态 | 关键边界与验收 |
|---|---|---|
| 维护者建题、修订、发起认知标注 | 题干、选项、答案、解析、来源、知识点 → Question 的具体版本 → 模型标注任务或显式模拟任务 → Annotation 候选 | 题目变更生成新版本；候选绑定题目、规则、模型和理由。低置信度或歧义提示重点复核。学生只能分到有效的已发布公共题。 |
| 维护者核验、批准、修标签或驳回 | CandidateReview 显示原题、候选、理由、歧义、置信度；确认核验、选择最终主标签、填理由 → Review、题目状态和 Audit | 驳回保留审核轨迹。退役后停止新分配，旧记录可追溯。若题目属于预设集，要发布替代集合才能恢复预设练习；正在进行的小测又会限制换版，见 06。 |
| 维护者发课程包 | CurriculumPublisher 校验输入、预览并二次确认 → admin/curriculum → 图、科目、章节、知识点、标准题、预设快照、标签和章节学习范围 | 后端在事务内校验引用、先修环、已发布题、题目内容、集合版本和在途小测。拒绝的包不替换现用课程。演示导入与正式内容发布有不同来源标记。 |
| 学生报告，维护者处理 | 学生已做的公共题版本 → ContentReport.open → 解决、驳回或停用并记录理由 → 学生查看处置 | 维护端可据此停用问题版本。个人最终卷的题目未进入公共 Question/Attempt 流，见 07。 |
| 管理员调配置、管理角色、查审计 | provider-settings 读取当前有效限额，保存带修订号的配置；实际网关读取配置，记录 ModelCall 用量和耗时。角色变更撤销被更改用户的会话并写审计 | 维护者负责题目和发布，管理员负责配置与账号。服务地址和密钥由后端环境提供；客户端看模型状态、有效限制和任务结果。 |
| 服务、队列、存储、发布 | Vue 构建产物由 release 入口同源提供。API 使用 PostgreSQL；向量存储与关系数据同库。导入、模型辅助、最终小测各有独立消费进程。迁移管理结构，SQLite 另用于测试与独立删除日志 | 队列必须有对应消费者才能从排队推进；worker 认领、检查上下文、提交结果并处理超时/中断。发布验收应同时验证迁移、页面、消费者、备份恢复、删除重放和 HTTPS。health 反映服务和配置，不能替代实际跑一项后台任务。 |

依据：[维护工作台](../../code/frontend/src/components/ManagementConsole.vue) · [课程发布](../../code/backend/aristotle_backend/curriculum_publication.py) · [服务配置](../../code/backend/aristotle_backend/system_routes.py) · [部署手册](deployment.md)。

## 缺口及验收清单

按影响划分。“阻断”指已经能走入且学生无法自行恢复的路径。“功能差额”对照需求文字和可见入口。“体验改进”单列，因为它会新增产品行为。每项的最后一列可以直接用于验收。

| 编号 / 性质 | 用户实际遇到什么 | 根因或设计依据 | 修改后的验收动作 |
|---|---|---|---|
| 01 阻断 · 复测无题 | 已完成章初诊，开启“栈·应用”复测，在该维度题目全部下架后重建返回 409；请求推荐也返回 409，本章一直显示复测中 | [重建与推荐](../../code/backend/aristotle_backend/learning_routes.py#L145)共享活动轮次门槛。重建失败回滚，原轮次仍 active，界面只有重建。 | 让缺题的复测能安全终止并返回已有章计划。用“所有题退役、有替代题、另一章仍可用”三种情况验证，保留已交记录。 |
| 02 状态口径 · 未答先降 | 栈应用初诊 3/3，点击开始复测，一题未答就从“3 题支持”变成“0 题、证据不足”；历史仍有原来的 9 次提交 | [证据窗口](../../code/backend/aristotle_backend/workflow.py#L57)从 active 轮次创建时刻切断旧证据，学习状态展示只读当前窗口。 | 分开展示“上次已完成评估”和“本轮收集进度”；验证开卷、答一题、退出、重建和交卷的前后值。何时用新证据更新正式展示是产品决策。 |
| 03 功能差额 · 学生主动 AI 练习 | 学生想选“栈”，让系统再出几道新题并给反馈。当前只有固定预设练习和达标后的最终卷 | [408 交接稿](backend_handoff_objects_408.md#L152)提到日常 AI 变式练习，并规定它不能直接赋予 mastered。[节点组件（历史版本）](https://github.com/AbracaSora/Aristotle/blob/d26cf8d194809e00158e0df169408e945aeb4c0f/code/frontend/src/components/KnowledgeAiTestEntry.vue)只有两个出入口。 | 为日常变式明确发起时机、目标、题量、反馈、历史和失败重试；做完练习不会因这张练习卷取得最终小测的通过事件。是否影响诊断证据须有独立规则。 |
| 04 功能差额 · 定位订正题 | 后继提示具体哪个前驱待达标，进入前驱只看到完成数、答对数和整组重练。历史可逐条翻，节点页不能直接列出“当前需订正的题” | [用户故事 S2](../requirements/user_stories.md#L8)明确说到“应订正哪几题”。[预设界面](../../code/frontend/src/features/map/PresetPractice.vue#L53)只处理下一题和整组重练。 | 前驱 3 题全错，能从锁定理由定位至这 3 题；订正 2 题后剩余列表和后继状态同步刷新，再次答错也能看见变化。 |
| 05 接口错位 · 指定目标被忽略 | 同一学生同一章，先请求“线性结构·理解”，再明确请求“栈·应用”，两次均返回 201、同一任务 ID、线性结构·理解 | [推荐路由](../../code/backend/aristotle_backend/learning_routes.py#L165)先复用本章待处理任务，只核验该旧任务仍解锁。普通页面目前请求下一项通用推荐，针对知识点或认知目标的调用方会收到错目标。 | 对无目标的“继续”保持幂等。显式指定不同目标时，响应匹配新目标，或明确返回旧任务冲突并提供处理动作。分别验证换知识点、只换认知维度。 |
| 06 运营阻断 · 学生弃卷阻止换版 | 学生卷为 ready、一直未交，维护者给该点发布新版预设集合返回 422；同一包在学生交卷后返回 200 | [发布校验](../../code/backend/aristotle_backend/curriculum_publication.py#L87)保护在途卷；ready 卷没有放弃、过期或管理员结单入口。单个学生可延迟该知识点换版。 | 在保留旧卷、分数与归属的前提下，明确弃卷或换版策略；验证旧卷未交、多人持卷、正常交卷、旧卷历史可查。 |
| 07 功能差额 · AI 错题无法进入纠错流程 | 学生交完个人最终卷想报告某题答案问题。个人卷详情能看解析，统一历史仍只有原先的 5 条预设作答；用本人刚交的卷题报告返回 404 | [报告服务](../../code/backend/aristotle_backend/content_routes.py#L85)只认公共题 Attempt；[卷内判分](../../code/backend/aristotle_backend/final_papers.py#L138)存 FinalTest.result。卷页没有报告入口。 | 从已交卷逐题反馈提交问题，记录试卷版本和题键，让维护者可处理。保持私人试卷可见边界及冻结成绩，明确纠正后是否重新计分。 |
| 08 体验改进 · 最终卷未交答案无法续填 | 同一学生刷新能找回原卷；已选但未交的选项会清空 | [FinalPaper](../../code/frontend/src/features/map/FinalPaper.vue#L12)只将 choices 保存在组件内，整卷交完才持久化。 | 若需要续答，同一用户同一卷刷新后恢复草稿；切用户、切卷不串答案，草稿不参与判分。 |
| 09 功能差额 · 标签与学习统计只接了一部分 | 节点展示预设完成数、最近答对数和认知维度；课程标签字典、当前集合累计尝试数与累计准确率没有在该详情消费 | [交接分工](backend_handoff_objects_408.md#L288)要求前端统计与标签映射。[课程接口](../../code/backend/aristotle_backend/curriculum_routes.py#L69)提供 tags 和 progress-detail，节点组件只拿批量摘要。最终卷页面也没有展示每题的 AI 来源、审核标志和 Bloom 字段。 | 用三题多次订正的账号验证“累计正确率”和“最近答对数”并列且分母明确；用带内容标签、Bloom 标签的题核对中文标签和题源。 |
| 10 显示差错 · 轨迹计数大于条目数 | 学生看到“最近 N 项”，展开后至多显示 12 项，无法继续查看这份轨迹中的第 13 项 | [接口](../../code/backend/aristotle_backend/learning_routes.py#L218)取最近 100 项，[页面（历史版本）](https://github.com/AbracaSora/Aristotle/blob/d26cf8d194809e00158e0df169408e945aeb4c0f/code/frontend/src/components/WorkflowWorkspace.vue#L218)显示数组总数但只渲染前 12 项。普通作答历史有自己的分页。 | 至少构造 13 个任务，对齐计数、列表和翻页，保留任务与单题作答的区别。 |
| 11 会话状态 · 纠错草稿 | 在同一页面切换登录账号时，父组件重置答题弹层、地图目标等字段，未一并清除报告题键、类别和说明草稿 | [App 会话切换](../../code/frontend/src/App.vue#L170)与[报告表单](../../code/frontend/src/App.vue#L351)。这是浏览器表单局部状态；服务端另行校验报告归属。 | 清除或按用户隔离尚未提交的报告。验证退出、会话过期、切换账号及本人发出报告后的表单。 |
| 12 接口交接差错 · 解释和 PDF 能力说明 | 从公开契约读到“PDF 仍为占位”；按旧的任务解释地址调用会得到 501，而学生页面的资料解释使用另一条已实现的接口 | [应用描述](../../code/backend/aristotle_backend/app.py#L81)、[旧路由](../../code/backend/aristotle_backend/learning_routes.py#L211)、[现行入口（历史版本）](https://github.com/AbracaSora/Aristotle/blob/d26cf8d194809e00158e0df169408e945aeb4c0f/code/frontend/src/components/SourceExplorer.vue#L66)。capabilities 的静态文案同样不能用来判定实际内容发布和恢复演练情况。 | 契约标出旧接口的用途和替代地址；按发布说明能走通真实文本 PDF → 确认来源 → 创建解释任务。 |
| 13 验收环境 · 408 知识结构与题库 | 本机配置指向的业务库已到 0004，包含 19 个学习题版本、18 次作答、2 个开放范围。408 科目、章节、知识点、标准题和个人最终小测表均为 0 行 | 本轮在只读事务查库。仓库资源包可显式导入演示内容；[资源导入](../../code/backend/aristotle_backend/resource_seed.py#L124)把来源标为本地演示、未完成人工审核。自动化测试另外加载了一套科目、章节、知识点和题目样例。 | 试用环境先发布审核通过的 408 章节、知识点和预设题，并启动后台任务进程；用全新账号走完地图、前驱解锁和最终卷。分别验收数据库迁移和学习内容发布。 |
| 14 内容差额 · 长初诊仍缺证据 | 24 个章节的随仓资源按当前蓝图组卷，每章 10–54 题。“网络层”18 个知识点、54 题，72 个维度组合中仍有 31 个零题，达到 3 题的组合数为 0 | 见下节实算。当前按“知识点 × 维度”各取最多三题，扩章会增加总题数；大量组合各有一两题，整卷长和单维度证据足是两个指标。 | 内容维护清单同时显示章节总题数、零题组合、1–2 题组合和达到 3 题组合；按试用章节补内容。若要限制首次时长，应另定先测哪些维度及后续补测流程。 |
| 15 持续验证 · 浏览器回归未纳入前端 CI | 前端工作流执行类型检查、单测和构建。登录、PDF、解锁、发布、卷历史等 11 个浏览器场景需要另外执行 | [前端 CI](../../.github/workflows/frontend.yml)和[浏览器用例](../../code/frontend/tests/e2e)。本次在独立 Linux Chromium 中执行全部场景。 | 发布检查能给出端到端结果，失败保留场景、版本和 trace；核心路径另按需求覆盖移动视口、Safari、Edge 和键盘操作。 |

**处理顺序。** 先恢复学生与维护者会卡住的路径（01、06）并隔离跨账号表单（11）；再修会得出错误结论或错误任务的状态（02、05）；用户可直接感知的新增能力按 03、04、07 排入开发。13、14 决定可用哪些章节做真实试用，可以与代码修复并行推进。

## 验证记录

| 证据 | 本轮结果 | 适用范围 |
|---|---|---|
| 后端全部测试 | 282 通过，1 项针对 PostgreSQL 的测试在默认环境跳过 | 规则、API、权限与版本、任务恢复、供应商响应边界、发布和工程工具 |
| 单独 PostgreSQL 集成套件 | 244 通过 | 专用测试数据库，每例独立 schema，包含 PostgreSQL/向量扩展相关检查 |
| 前端单测、正式构建 | 21 通过，Vue 类型检查与 Vite 构建成功 | 客户端会话、任务流程、布局及编译 |
| 浏览器 | 11 通过 | Linux Chromium、构建后的前端、隔离 API 和数据库。包括注册、章初诊、推荐→阅读→复测、订正解锁→最终小测、PDF 解释删除、审核、发布、模型设置、历史卷分页与竞态。模型使用夹具响应；课程发布的成功分支在其浏览器用例中使用拦截响应，数据库提交由后端发布用例验证。 |
| 额外对照 | 同一章两个显式目标返回同一任务；未答先切证据窗口；退完题后重建和推荐双双 409；ready 个人卷阻止换版；最终卷题报告 404 | 使用正常服务入口、临时数据库和测试账号，模型响应采用测试夹具。具体前后值见 01、02、05、06、07。 |
| 资源量 | 650 道预设来源题、9 道诊断补充题、203 个知识点 × 4 个认知维度，共 812 组。零题 312 组，1–2 题 482 组，至少 3 题 18 组 | 读取 resource 的四科原始题及 supplemental_diagnostics，按导入用的主知识点与候选认知标签分组，每组按蓝图上限 3 题截取。它衡量仓库演示包的库存。 |
| 业务库 | 当前连接的 PostgreSQL 只读核对，迁移版本 0004_diagnostic_selection | 见 13；本次未向该库导入题目、创建账号或调用收费模型。 |

[后端用例](../../tests/integration) · [规则用例](../../tests/unit) · [浏览器用例](../../code/frontend/tests/e2e) · [蓝图计算](../../code/backend/aristotle_backend/diagnostic.py#L23)。

### 需求到验收走查

| 原验收场景 | 对应链路及测试入口 | 本轮对照结果 |
|---|---|---|
| AC-01 首次学习 | 注册 → 选范围 → 无讲义做初诊 → 完成关卡 → 看下一步。[注册](../../code/frontend/tests/e2e/registration.spec.ts)、[学习流程](../../code/frontend/tests/e2e/learning-flow.spec.ts) | 浏览器主路径通过。真实用户的完成率和耗时需使用同一任务卡采集。 |
| AC-02 个人讲义 | 上传 PDF → 手工确认关联 → 关键词查找 → 授权解释 → 查看页码 → 删除。[浏览器](../../code/frontend/tests/e2e/material-source.spec.ts)、[抽取与重试](../../tests/integration/test_pdf_import.py) | 来源与删除经过端到端验证；语义相关性属于内容评测，和 HTTP 成功是两项验收。 |
| AC-03 标注与修订 | 建题 → 候选标注 → 批准或修订 → 新题版再次审核。[模型任务](../../tests/integration/test_model_assistance.py)、[候选审核界面](../../code/frontend/tests/e2e/content-review.spec.ts) | 流程和输出校验有回归。用于正式学习的每题仍需人工核验答案、解析和标签。 |
| AC-04 认知建议 | 对比理解表现相近但应用表现不同的两个学生；阅读不增加证据；复测后进入下一项。[推荐闭环](../../tests/integration/test_design_flow.py)、[浏览器](https://github.com/AbracaSora/Aristotle/blob/ef5d800/code/frontend/tests/e2e/recommendation-journey.spec.ts) | 通用推荐主路径通过；显式指定另一目标、已经开始的复测及退役边界见 01、02、05。 |
| AC-05 内容不足 | 候选少于三题、某维度零题、全章无题、已分配题后续退役。[设计流程](../../tests/integration/test_design_flow.py)、[资源导入](../../tests/integration/test_resource_seed.py) | 已有提示和重建；整组退役阻断与库存实算见 01、14。 |
| AC-06 外部失败 | 模型限流、超时、非法响应、配置失效、候选不能发布、判分成功而评语失败。[适配器边界](../../tests/integration/test_provider_boundaries.py)、[小测任务](../../tests/integration/curriculum/test_final_test_jobs.py) | 使用受控响应覆盖异常路径。真实供应商出题质量、时延与配额应使用授权的测试集另行计量。 |
| AC-07 重试与归属 | 普通题提交超时重放、整卷重复创建/交卷、切换用户、作答及资料归属校验。[普通接口](../../tests/integration/test_api.py)、[最终卷](../../tests/integration/curriculum/test_final_tests.py)、[客户端会话](../../code/frontend/src/__tests__/integration-state.test.ts) | 状态写入有幂等保护；客户端报告草稿的生命周期见 11。 |
| AC-08 内容纠错 | 学生报告已做公共题，维护者处理并停用，学生再看历史。[纠错与退役](../../tests/integration/test_design_flow.py) | 公共题已有处理闭环。小测动态题属于另一种对象，需要独立的纠错关联，见 07。 |
| AC-09 知识结构维护 | 旧图编辑或正式课程包 → 引用与先修检查 → 发布版本 → 校验范围、预设集和既有进度。[课程发布](../../tests/integration/curriculum/test_publication.py)、[发布界面](../../code/frontend/tests/e2e/course-publication.spec.ts) | 有版本与引用校验；未交卷长期阻止预设换版见 06。 |
| 408 补充契约 | 固定预设、跨章先修、最近作答 2/3、最终小测、统计和交卷反馈。[进度](../../tests/integration/curriculum/test_progress.py)、[浏览器课程链路](../../code/frontend/tests/e2e/course-progress.spec.ts)、[历史试卷](../../code/frontend/tests/e2e/paper-history.spec.ts) | 课程主链通过；自选变式练习、按题订正、题源和统计展示分别见 03、04、09。 |

### 容易被页面名称掩盖的边界

- **关卡状态与题量。** 单个任务可从 recommended 进入 accepted 或 active，再进入 completed；跳过为 skipped，被替代为 superseded。诊断段不能跳过或更换，普通任务接受、开始、完成时会重新核对先修。首次作答保存与结束本段是两次操作，因此题已答完而段未完成可以同时成立。
- **RAG 的排序与授权。** 关键词将中文按单字、字母数字按词项拆分后，计算命中查询词项的比例。语义检索在允许外发且索引有效的来源里做向量相似度排序，混合模式对向量候选使用 0.8 × 向量分数 + 0.2 × 关键词分数；返回前再次核对来源。检索分数不进入学生掌握度。
- **学习记忆与模型上下文。** 用户的作答、当前集合、任务快照和试卷存在业务库。反馈模型可使用本人限定范围的已提交历史；资料解释只取本次允许的片段及可用作答。界面能恢复学习位置、作答记录和后台任务，靠的是这些业务对象及其版本。
- **演示、兼容与正式入口。** 正式 Vue 入口使用构建产物；开发环境另有静态 /demo。当前 App 挂载 PracticePage；仓库另有 QuizDialog、DemoPractice 和本地演示 JSON，不能仅凭同名组件或示例数据认定正式入口已经接通。课程发布写入课程结构并同步诊断章节，旧独立知识图编辑有自己的校验。
- **交付证据。** 源码质量及历史扫描见[质量报告](code_quality.md)，人工与自动检查的记录见[评审文档](code_review.md)。历史扫描的行数与缺陷数对应各自提交；本轮新证据是上述回归、业务探针和库存计算。

### 团队验收分工

| 组内检查 | 对照指标与交付 |
|---|---|
| 学生可用性 | 用首次使用者验证选章、答题、找到下一步。需求目标是至少 10 名目标用户、80% 在 10 分钟内完成；记录在哪一段退出、是否能解释“证据不足”和“预设已完成”。 |
| 教学与模型质量 | 对正式题集双人核验答案、来源、标签；标注一致率及分类型召回、检索相关性、引用支持度、生成试题的唯一正确答案分别判定。个人学习进步另用前后测评价。 |
| 工程验收 | 区分 API 成功率、判分/推荐 P95、PDF 排队与抽取时间、模型延迟/调用预算。备份后从独立库恢复并重放删除，记录实测 RPO/RTO；生产验收要覆盖正式域名、HTTPS、备份保留和三个消费者。 |
| 课程交付 | 测试设计和已修缺陷有仓库记录。交叉用户测试表保留给实际外组填写，正式部署按目标机验证。开放题“评价/创造”、评分量规与人工反馈属于已暂缓的 P1。 |

依据：[非功能验收指标](../requirements/nonfunctional_spec.md) · [课程交付记录](../retrospection/2026-12-delivery.md) · [互测表](../../tests/Aristotle_agent_demo_user_test.md)。

### 逐章初诊库存

列名中的“组”指一个知识点的一种认知维度。“蓝图题数”是所有非空组各取最多三题后的本章合计。

| 科目 | 章 | 点数 | 蓝图题数 | 0 题组 | 1–2 题组 | 至少 3 题组 |
|---|---|---:|---:|---:|---:|---:|
| 数据结构 | 1 · 基本概念 | 4 | 13 | 5 | 10 | 1 |
| 数据结构 | 2 · 线性表 | 5 | 20 | 7 | 13 | 0 |
| 数据结构 | 3 · 栈、队列和数组 | 8 | 30 | 14 | 14 | 4 |
| 数据结构 | 4 · 树和二叉树 | 11 | 35 | 18 | 25 | 1 |
| 数据结构 | 5 · 图 | 10 | 33 | 13 | 27 | 0 |
| 数据结构 | 6 · 查找 | 13 | 42 | 20 | 32 | 0 |
| 数据结构 | 7 · 排序 | 13 | 42 | 18 | 34 | 0 |
| 计算机组成原理 | 1 · 计算机系统概述 | 3 | 10 | 5 | 6 | 1 |
| 计算机组成原理 | 2 · 数据的表示和运算 | 7 | 24 | 13 | 13 | 2 |
| 计算机组成原理 | 3 · 存储器层次结构 | 9 | 29 | 14 | 22 | 0 |
| 计算机组成原理 | 4 · 指令系统 | 6 | 18 | 9 | 15 | 0 |
| 计算机组成原理 | 5 · 中央处理器 | 9 | 29 | 15 | 19 | 2 |
| 计算机组成原理 | 6 · 总线和输入输出系统 | 6 | 18 | 7 | 17 | 0 |
| 操作系统 | 1 · 操作系统基础 | 10 | 30 | 14 | 26 | 0 |
| 操作系统 | 2 · 进程管理 | 12 | 41 | 20 | 26 | 2 |
| 操作系统 | 3 · 内存管理 | 8 | 25 | 13 | 18 | 1 |
| 操作系统 | 4 · 文件管理 | 7 | 21 | 8 | 20 | 0 |
| 操作系统 | 5 · 输入输出管理 | 9 | 29 | 11 | 24 | 1 |
| 计算机网络 | 1 · 计算机网络概述 | 4 | 12 | 9 | 6 | 1 |
| 计算机网络 | 2 · 物理层 | 6 | 20 | 10 | 14 | 0 |
| 计算机网络 | 3 · 数据链路层 | 14 | 43 | 20 | 35 | 1 |
| 计算机网络 | 4 · 网络层 | 18 | 54 | 31 | 41 | 0 |
| 计算机网络 | 5 · 传输层 | 6 | 18 | 9 | 15 | 0 |
| 计算机网络 | 6 · 应用层 | 5 | 16 | 9 | 10 | 1 |

## 数据表与所有权

下面列出 ORM 的全部物理业务表。诊断证据和地图上的解锁状态按读请求计算；认领任务、历史决策、版本化题目、作答与最终卷才是持久化事实。

| 表 | 主键 | 负责的数据 |
|---|---|---|
| users | id | 账号身份和当前角色 |
| login_sessions | token_hash | 令牌摘要、用户、到期时间；退出与改角色负责撤销 |
| graphs | sequence | 带版本的知识结构与节点依赖 |
| questions | key | 可判分的公共题目版本，含审核发布状态 |
| annotations | id | 绑定题版本的模型/人工候选、依据和元数据 |
| reviews | id | 每次候选处理的操作者、决定与理由 |
| tasks | id | 分配给某学生的任务，冻结图版本、决策与证据摘要 |
| task_questions | task_id, question_key | 任务分配的题目版本范围 |
| attempts | id | 普通题有效作答，也是预设进度与诊断证据的原始来源 |
| materials | id | 本人的私人资料、关联与授权 |
| audit | id | 管理与重要处置操作的事实记录 |
| learning_scopes | id | 发布章节与可诊断知识点范围 |
| learner_profiles | user_id | 学生选中的当前范围 |
| diagnostic_rounds | id | 本人所在章的整轮、用途、目标与固定蓝图 |
| task_progress | task_id | 任务与轮次关联、接受/跳过/完成等阶段、反馈 |
| learning_resources | id | 可被学习计划和检索引用的公共资料 |
| source_chunks | id | 个人材料分段与页码、候选关联和确认状态 |
| service_jobs | id | 导入、标注、解释、索引等工作项及处理结果 |
| content_reports | id | 学生对公共已答题目的报告与维护者处置 |
| system_settings | key | 版本化配置、课程标签字典、退役处置等系统记录 |
| source_embeddings | id | 向量与来源、使用者范围和模型命名空间 |
| model_calls | id | 供应商调用的模型、用途、耗时与用量记录 |
| curriculum_subjects | id | 科目目录 |
| curriculum_chapters | id | 隶属科目的章节 |
| curriculum_points | id | 课程知识点、章节归属和现行预设集 |
| preset_sets | id, version | 按集合 ID 和版本冻结预设题范围 |
| standard_questions | key | 408 标准题的不可变版本快照 |
| preset_tasks | user_id, preset_set_id, preset_set_version | 每个学生与当前预设版本的练习任务绑定 |
| final_tests | id | 个人试卷、规则与生成上下文、整卷答案、判分和反馈 |

## 接口索引

从临时数据库构造运行时应用，与仓库 OpenAPI 对比了路径和方法。77 项操作、71 条路径完全匹配。下列链接直达实现；框架文档页、静态 Vue 和旧版 /demo 页面另由应用入口提供。角色仍需满足各操作的对象归属、发布状态及版本校验。

### 运行状态

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/health](../../code/backend/aristotle_backend/session_routes.py#L71) | 公开 |

### 会话

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/auth/login](../../code/backend/aristotle_backend/session_routes.py#L98) | 公开 |
| POST | [/api/v1/auth/register](../../code/backend/aristotle_backend/session_routes.py#L108) | 公开 |
| GET | [/api/v1/auth/me](../../code/backend/aristotle_backend/session_routes.py#L128) | 已登录，按处理器过滤 |
| POST | [/api/v1/auth/logout](../../code/backend/aristotle_backend/session_routes.py#L132) | 已登录，按处理器过滤 |

### 学习

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/knowledge](../../code/backend/aristotle_backend/task_routes.py#L53) | 已登录，按处理器过滤 |
| GET | [/api/v1/learning-state](../../code/backend/aristotle_backend/task_routes.py#L58) | 学生 |
| GET | [/api/v1/curriculum-progress](../../code/backend/aristotle_backend/task_routes.py#L69) | 学生 |
| POST | [/api/v1/tasks](../../code/backend/aristotle_backend/task_routes.py#L85) | 学生 |
| GET | [/api/v1/tasks/{task_id}](../../code/backend/aristotle_backend/task_routes.py#L110) | 学生 |
| POST | [/api/v1/tasks/{task_id}/attempts](../../code/backend/aristotle_backend/task_routes.py#L114) | 学生 |
| GET | [/api/v1/history](../../code/backend/aristotle_backend/task_routes.py#L177) | 学生 |

### 个人资料

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/materials](../../code/backend/aristotle_backend/legacy_content_routes.py#L43) | 学生 |
| POST | [/api/v1/materials](../../code/backend/aristotle_backend/legacy_content_routes.py#L50) | 学生 |
| PATCH | [/api/v1/materials/{material_id}](../../code/backend/aristotle_backend/legacy_content_routes.py#L59) | 学生 |
| DELETE | [/api/v1/materials/{material_id}](../../code/backend/aristotle_backend/legacy_content_routes.py#L78) | 学生 |

### 内容维护

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/admin/graphs](../../code/backend/aristotle_backend/legacy_content_routes.py#L89) | 内容维护者 |
| GET | [/api/v1/admin/questions](../../code/backend/aristotle_backend/legacy_content_routes.py#L109) | 内容维护者 |
| POST | [/api/v1/admin/questions](../../code/backend/aristotle_backend/legacy_content_routes.py#L118) | 内容维护者 |
| POST | [/api/v1/admin/questions/{question_key}/candidates](../../code/backend/aristotle_backend/legacy_content_routes.py#L131) | 内容维护者 |
| GET | [/api/v1/admin/candidates](../../code/backend/aristotle_backend/legacy_content_routes.py#L165) | 内容维护者 |
| POST | [/api/v1/admin/candidates/{candidate_id}/review](../../code/backend/aristotle_backend/legacy_content_routes.py#L196) | 内容维护者 |
| POST | [/api/v1/admin/questions/{question_key}/retire](../../code/backend/aristotle_backend/legacy_content_routes.py#L234) | 内容维护者 |
| GET | [/api/v1/admin/audit](../../code/backend/aristotle_backend/legacy_content_routes.py#L256) | 已登录，按处理器过滤 |

### 408 课程

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/tasks/{task_id}/retry-preset](../../code/backend/aristotle_backend/curriculum_routes.py#L54) | 学生 |
| GET | [/api/v1/subjects](../../code/backend/aristotle_backend/curriculum_routes.py#L66) | 学生 |
| GET | [/api/v1/tags](../../code/backend/aristotle_backend/curriculum_routes.py#L70) | 学生 |
| GET | [/api/v1/knowledge-points/{knowledge_id}/questions](../../code/backend/aristotle_backend/curriculum_routes.py#L104) | 学生 |

### 408 内容维护

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/admin/curriculum](../../code/backend/aristotle_backend/curriculum_routes.py#L75) | 内容维护者 |
| GET | [/api/v1/admin/standard-questions/{question_key}](../../code/backend/aristotle_backend/curriculum_routes.py#L93) | 内容维护者 |

### 408 学习进度

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/knowledge-points/{knowledge_id}/progress](../../code/backend/aristotle_backend/curriculum_routes.py#L112) | 学生 |
| GET | [/api/v1/knowledge-points/{knowledge_id}/progress-detail](../../code/backend/aristotle_backend/curriculum_routes.py#L121) | 学生 |
| GET | [/api/v1/progress](../../code/backend/aristotle_backend/curriculum_routes.py#L130) | 学生 |

### 408 最终小测

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/knowledge-points/{knowledge_id}/ai-tests](../../code/backend/aristotle_backend/curriculum_routes.py#L150) | 学生 |
| GET | [/api/v1/knowledge-points/{knowledge_id}/ai-tests](../../code/backend/aristotle_backend/curriculum_routes.py#L176) | 学生 |
| GET | [/api/v1/ai-tests/{test_id}](../../code/backend/aristotle_backend/curriculum_routes.py#L197) | 学生 |
| POST | [/api/v1/ai-tests/{test_id}/submit](../../code/backend/aristotle_backend/curriculum_routes.py#L201) | 学生 |

### 内容流程

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/admin/questions/{question_key}/annotation-jobs](../../code/backend/aristotle_backend/content_routes.py#L36) | 内容维护者 |
| GET | [/api/v1/admin/jobs](../../code/backend/aristotle_backend/content_routes.py#L72) | 已登录，按处理器过滤 |

### 内容纠错

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/content-reports](../../code/backend/aristotle_backend/content_routes.py#L86) | 学生 |
| GET | [/api/v1/content-reports](../../code/backend/aristotle_backend/content_routes.py#L117) | 学生 |
| GET | [/api/v1/admin/content-reports](../../code/backend/aristotle_backend/content_routes.py#L126) | 内容维护者 |
| POST | [/api/v1/admin/content-reports/{report_id}/resolve](../../code/backend/aristotle_backend/content_routes.py#L135) | 内容维护者 |

### 学习流程

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/capabilities](../../code/backend/aristotle_backend/learning_routes.py#L49) | 已登录，按处理器过滤 |
| GET | [/api/v1/scopes](../../code/backend/aristotle_backend/learning_routes.py#L78) | 已登录，按处理器过滤 |
| PATCH | [/api/v1/learning-scope](../../code/backend/aristotle_backend/learning_routes.py#L82) | 学生 |
| GET | [/api/v1/learning-context](../../code/backend/aristotle_backend/learning_routes.py#L99) | 学生 |
| POST | [/api/v1/diagnostics](../../code/backend/aristotle_backend/learning_routes.py#L129) | 学生 |
| GET | [/api/v1/diagnostics/{round_id}](../../code/backend/aristotle_backend/learning_routes.py#L141) | 学生 |
| POST | [/api/v1/diagnostics/{round_id}/restart](../../code/backend/aristotle_backend/learning_routes.py#L145) | 学生 |
| POST | [/api/v1/recommendations](../../code/backend/aristotle_backend/learning_routes.py#L165) | 学生 |
| POST | [/api/v1/tasks/{task_id}/actions](../../code/backend/aristotle_backend/learning_routes.py#L193) | 学生 |
| POST | [/api/v1/tasks/{task_id}/explanation](../../code/backend/aristotle_backend/learning_routes.py#L213) | 学生 |
| GET | [/api/v1/learning-timeline](../../code/backend/aristotle_backend/learning_routes.py#L218) | 学生 |

### 资料流程

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/material-imports](../../code/backend/aristotle_backend/material_routes.py#L36) | 学生 |
| POST | [/api/v1/material-imports/pdf](../../code/backend/aristotle_backend/material_routes.py#L54) | 学生 |
| PATCH | [/api/v1/materials/{material_id}/chunks/{chunk_id}](../../code/backend/aristotle_backend/material_routes.py#L163) | 学生 |

### 任务状态

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/jobs](../../code/backend/aristotle_backend/material_routes.py#L88) | 学生 |
| GET | [/api/v1/jobs/{job_id}](../../code/backend/aristotle_backend/material_routes.py#L105) | 已登录，按处理器过滤 |
| POST | [/api/v1/jobs/{job_id}/run](../../code/backend/aristotle_backend/material_routes.py#L109) | 已登录，按处理器过滤 |
| POST | [/api/v1/jobs/{job_id}/retry](../../code/backend/aristotle_backend/material_routes.py#L134) | 已登录，按处理器过滤 |

### 系统管理

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/admin/provider-settings](../../code/backend/aristotle_backend/system_routes.py#L41) | 管理员 |
| PATCH | [/api/v1/admin/provider-settings](../../code/backend/aristotle_backend/system_routes.py#L50) | 管理员 |
| POST | [/api/v1/admin/providers/live](../../code/backend/aristotle_backend/system_routes.py#L64) | 管理员 |
| GET | [/api/v1/admin/users](../../code/backend/aristotle_backend/system_routes.py#L78) | 管理员 |
| PATCH | [/api/v1/admin/users/{user_id}/role](../../code/backend/aristotle_backend/system_routes.py#L84) | 管理员 |

### 知识地图

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/knowledge-map](../../code/backend/aristotle_backend/assistance_routes.py#L92) | 学生 |

### 模型服务

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/model-status](../../code/backend/aristotle_backend/assistance_routes.py#L108) | 已登录，按处理器过滤 |
| POST | [/api/v1/model-jobs/{job_id}/dispatch](../../code/backend/aristotle_backend/assistance_routes.py#L229) | 已登录，按处理器过滤 |
| GET | [/api/v1/admin/model-calls](../../code/backend/aristotle_backend/assistance_routes.py#L247) | 已登录，按处理器过滤 |
| POST | [/api/v1/model-jobs/{job_id}/retry](../../code/backend/aristotle_backend/assistance_routes.py#L269) | 已登录，按处理器过滤 |

### 资料检索

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| GET | [/api/v1/retrieval/sources](../../code/backend/aristotle_backend/assistance_routes.py#L129) | 学生 |
| POST | [/api/v1/retrieval/search](../../code/backend/aristotle_backend/assistance_routes.py#L135) | 学生 |
| POST | [/api/v1/retrieval/index](../../code/backend/aristotle_backend/assistance_routes.py#L144) | 学生 |

### 资料权限

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| PATCH | [/api/v1/materials/{material_id}/external-consent](../../code/backend/aristotle_backend/assistance_routes.py#L160) | 学生 |

### 辅助解释

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/explanations](../../code/backend/aristotle_backend/assistance_routes.py#L184) | 学生 |

### 模型标注

| 方法 | 路径与处理函数 | 入口身份 |
|---|---|---|
| POST | [/api/v1/admin/questions/{question_key}/model-annotations](../../code/backend/aristotle_backend/assistance_routes.py#L210) | 内容维护者 |
