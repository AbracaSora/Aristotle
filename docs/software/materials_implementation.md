# E 批个人资料与加练实现

业务依据为 backend_implementation_plan.md E 批及 backend_api.md 的多选关联、自动索引与个人加练授权原文。

## 上传与关联契约

- 新严格入口 `POST /api/v1/material-imports/selected`（JSON 文本）与 `POST /api/v1/material-imports/pdf/selected`（PDF multipart）必须手选至少一个范围。`targets` 为章节/点数组；PDF 重复传同名 `targets` 字段。单值 `target` 仍可用，不能与 `targets` 同传。任一目录目标无效则整次拒绝。
- 原 `/material-imports`、`/material-imports/pdf` 保留历史无目标、按范围提候选再确认的兼容行为；显式空 `targets` 仍拒绝。旧 `/materials` 不变。手选导入不调用分类模型。
- 文本不超过 20,000 字符；PDF 不超过 20 MiB / 100 页，本地解析继续由受限子进程执行，保留页/段。保留单份正文/片段，`rag_targets` 保存去重后的显式关联，`rag_target` 保存首个目标以阻止旧学习任务引用私人检索资料。
- `PATCH /materials/{id}/target` 原子替换目标集合；重复或重排不撤权，实际改变时撤销三种许可、递增 processing_revision、清理索引和解释。只移除章不会移除另行明确选中的点。列表返回 targets 和三种许可。

## 分用途许可与自动索引

- 上传支持 `embedding_allowed`、`explanation_allowed`、`practice_allowed`，默认均关闭。`PATCH /materials/{id}/external-consent` 可传 `purpose: embedding|explanation|practice` 与 allowed，仅调整指定用途。旧 allowed 接口保留历史外发授权，永不授予个人加练许可。MinerU 整份 PDF 授权独立于三种用途。
- 已获 embedding 许可的导入完成后自动创建单文件 `live_index` 任务；首次事后授权同样排队。导入成功与索引结果分开。`python -m aristotle_backend.import_worker` 消费导入及单文件索引，model_jobs worker 也能消费已排队索引。索引未完成或模型未配置不删除原文，关键词检索始终本地可用。
- 自动任务限定本人单文件，每批 8 片段，不受手动范围索引 200 片段限制。按片段 ID、内容摘要、模型 namespace 复用有效向量。每批外发、重试、写回复核权限、范围、内容和 processing_revision；撤销后再授权也不能复活旧上下文。无许可不外发。
- 迁移 0008_material_scopes 接续 0007_material_target，仅扩展材料表。保留旧资料及外发授权的 embedding/explanation 语义，不迁移为加练许可。该批验证时未在业务库执行迁移。后续本机升级和保留行数见 [联调记录](learning_integration_check.md)。

## 个人加练调用契约

`material_practice.practice_context(db,row)` 返回请求临时附加字段：`portrait`（本点结构化画像）和 `material_sources`（最多六条本人、本点及所属章、已授权用于加练的关键词相关片段，含 content_hash 与 revision）。无资料时数组为空，可按知识点示例继续。变式（rules.correction_task_id 存在）返回空字典。

调用方只在普通个人加练生成时合并请求，不持久化到 generation_context；外发及每次重试前调用 `validate_context(db,row,context,lock=False)`，写回前默认 `lock=True`。授权/范围/内容/版本改变抛出 `ProviderFailure(source_unavailable)`，调用方丢弃结果后重建无资料或当前授权上下文。模块不向普通卷、变式、小测或公共题库写入片段。

## 定向验证证据

所有测试使用独立 SQLite 临时库、合成夹具及 httpx.MockTransport；未调用真实模型，没有使用用户业务记录。

- `env -u ARISTOTLE_TEST_DATABASE_URL PYTHON_DOTENV_DISABLED=1 .venv/bin/python -m pytest tests/integration/test_pdf_import.py tests/integration/test_model_assistance.py tests/integration/curriculum/test_material_rag.py -q`：49 passed。
- 同环境执行 `tests/integration/curriculum/test_material_scopes.py`：5 passed；覆盖多章/多点并集及去重、重排不撤权、移除章保留点、空集合/目标冲突/失效目标、跨账号、三用途隔离、画像及变式排除、撤销重授使旧上下文失效、205 片段分 26 批且不发送其他文件、有效索引复用、单次205片段授权查询不超过8条SQL、首批撤权后零后续外发和零旧向量保存、严格PDF多目标上传、通用job白名单隔离。
- 全套护栏、完整覆盖和 PostgreSQL 由本批总验收另记；本记录不宣称真实模型、生产迁移或人工验收已通过。

性能复核后：`tests/integration/test_model_assistance.py tests/integration/curriculum/test_material_scopes.py` 合并 33 passed；新增测试独立 5 passed。source_units 每轮只计算一次目标集合，由一次本人资料/片段 JOIN 新鲜读取许可；单文件范围下推 SQL，后续每批、重试与写回仍重新查询。

授权细化复核：重复授予/撤销同一有效许可不递增资料版本、不新增索引任务。显式某用途变更保留其他用途；撤销 practice 不删除向量或解释，撤销 explanation 仅清解释，撤销 embedding 仅清向量，旧聚合撤销清两者。测试确认其他用途变更前后 205 个有效向量保持不变。原 MinerU 授权/服务配置状态码仍分别为 422/503。通用 job run/retry 仅允许 import/annotation，专用学习报告和最终生成失败回执不被改写。

静态复核：本批生产文件结构指标 TH-01/02/03/04/05/06/07 无超限；Ruff 通过，三个新增业务模块 mypy 定向通过。迁移 downgrade 对多范围及无法由旧聚合许可表达的数据拒绝有损回退。
