import base64
import time
from typing import Literal
from uuid import uuid4

from fastapi import Depends, File, Form, Request, UploadFile
from sqlalchemy import select, update

from .api_access import RequestSession, student_session
from .db import (
    Annotation,
    Material,
    Question,
    ServiceJob,
    SourceChunk,
)
from .flow_schemas import (
    ChunkChoice,
    ImportInput,
    ModelJobInput,
)
from .flow_support import chunks_view, job_view, provider_settings
from .import_jobs import enqueue_context, expire_import, run_import
from .job_lifecycle import interrupt, overdue
from .material_imports import MAX_PDF_BYTES
from .material_targets import (
    Target,
    TargetChoice,
    catalog,
    material_targets,
    normalize_targets,
    require_targets,
)
from .mineru_client import ENGINE, token
from .schemas import CandidateInput
from .workflow import (
    reject,
)


def checked_view(db, job):
    now = time.time()
    if overdue(job, now):
        db.refresh(job, with_for_update=True)
        if overdue(job, now):
            if job.kind == "import":
                expire_import(job)
            else:
                interrupt(job, "任务过期，请检查后重新申请。")
        db.commit()
    return _personal_job(job)


def _personal_job(job):
    data = job_view(job)
    if job.kind == "live_explanation":
        data["query"] = job.params.get("query")
        data["selected_sources"] = job.params.get("selected_sources", [])
        data["previous_job_id"] = job.params.get("previous_job_id")
    return data


def pdf_parser(parser: Literal["local", "mineru"] = Form("local"), allow_mineru: bool = Form(False)):
    if parser == "mineru" and not allow_mineru:
        reject(422, "请先授权 MinerU 解析")
    if parser == "mineru" and not token():
        reject(503, "当前未配置 MinerU，请使用本地解析")
    if parser == "local" and allow_mineru:
        reject(422, "仅在线解析可授权发送 PDF")
    return {"parser": parser, "allow_mineru": allow_mineru}


def pdf_permissions(
    embedding_allowed: bool = Form(False),
    explanation_allowed: bool = Form(False),
    practice_allowed: bool = Form(False),
):
    return dict(
        embedding_allowed=embedding_allowed,
        explanation_allowed=explanation_allowed,
        practice_allowed=practice_allowed,
    )


def pdf_options(
    target: Target | None = Form(None),
    targets: list[Target] | None = Form(None),
    parser=Depends(pdf_parser),
    permissions=Depends(pdf_permissions),
):
    try:
        selected = normalize_targets(target, targets) if target is not None or targets is not None else None
        if parser["parser"] == "mineru" and not selected:
            reject(422, "MinerU 需要显式选择资料范围")
    except ValueError as exc:
        reject(422, str(exc))
    return selected, {**parser, **permissions}


def text_selection(body, required):
    selected = None
    if body.target is not None or body.targets is not None:
        try:
            selected = normalize_targets(body.target, body.targets)
        except ValueError as exc:
            reject(422, str(exc))
    elif required:
        reject(422, "请至少选择一个章节或知识点")
    if selected and (body.source_type != "text" or body.scenario != "normal"):
        reject(422, "个人资料只支持真实导入")
    if body.source_type == "text" and not body.text.strip():
        reject(422, "正文不能为空")
    return selected


def install(app, dependencies, services):
    get_db = dependencies.get_db
    current_user = dependencies.current_user
    student = dependencies.student
    state_of, graph_of, task_view, owned, audit_record = services

    @app.get("/api/v1/material-targets", tags=["资料流程"])
    def targets(user=Depends(student), db=Depends(get_db)):
        points, chapters = catalog(db)
        return {"chapters": chapters, "points": points, "mineru_available": bool(token())}

    @app.patch("/api/v1/materials/{material_id}/target", tags=["资料流程"])
    def retarget(material_id: str, body: TargetChoice, ctx=Depends(student_session)):
        from .retrieval import invalidate_material_index

        db = ctx.db
        material = db.scalar(
            select(Material)
            .where(Material.id == material_id, Material.user_id == ctx.user.id, Material.deleted.is_(False))
            .with_for_update()
        )
        if not material:
            reject(404, "资料不存在")
        if not material_targets(material):
            reject(409, "原有资料请按片段修改关联")
        selected = normalize_targets(body.target, body.targets)
        point = require_targets(db, selected)
        if set(material_targets(material)) != set(selected):
            invalidate_material_index(db, material.id)
            material.rag_target = selected[0]
            material.rag_targets, material.knowledge_id = selected, point
            material.processing_revision += 1
            material.embedding_allowed = material.explanation_allowed = material.practice_allowed = False
            material.external_processing_allowed = False
            db.execute(
                update(SourceChunk).where(SourceChunk.material_id == material.id).values(knowledge_id=point)
            )
            db.commit()
        return {"id": material_id, "target": material.rag_target, "targets": material_targets(material)}

    @app.post("/api/v1/material-imports/selected", status_code=202, tags=["资料流程"])
    @app.post("/api/v1/material-imports", status_code=202, tags=["资料流程"])
    def create_import(body: ImportInput, request: Request, user=Depends(student), db=Depends(get_db)):
        selected = text_selection(body, request.url.path.endswith("/selected"))
        job = ServiceJob(
            id=str(uuid4()),
            user_id=user.id,
            kind="import",
            status="queued",
            params={**body.model_dump(), **enqueue_context(db, user, selected)},
            result={"implementation": "mock" if body.source_type == "pdf_mock" else "text-split"},
            created_at=request.app.state.clock(),
        )
        db.add(job)
        db.commit()
        return job_view(job)

    @app.post("/api/v1/material-imports/pdf/selected", status_code=202, tags=["资料流程"])
    @app.post("/api/v1/material-imports/pdf", status_code=202, tags=["资料流程"])
    async def import_pdf(
        file: UploadFile = File(...),
        title: str = Form("PDF 资料", min_length=1, max_length=80),
        options=Depends(pdf_options),
        ctx=Depends(student_session),
    ):
        target, settings = options
        if ctx.request.url.path.endswith("/selected") and not target:
            reject(422, "请至少选择一个章节或知识点")
        try:
            data = await file.read(MAX_PDF_BYTES + 1)
        finally:
            await file.close()
        if len(data) > MAX_PDF_BYTES:
            reject(413, "PDF 超过 20 MB 限制")
        if not data.startswith(b"%PDF-"):
            reject(422, "文件不是有效 PDF")
        job = ServiceJob(
            id=str(uuid4()),
            user_id=ctx.user.id,
            kind="import",
            status="queued",
            params={
                **enqueue_context(ctx.db, ctx.user, target),
                **settings,
                "source_type": "pdf",
                "title": title,
                "pdf_base64": base64.b64encode(data).decode("ascii"),
                "scenario": "normal",
            },
            result={"implementation": ENGINE if settings["parser"] == "mineru" else "pypdf-text"},
            created_at=ctx.request.app.state.clock(),
        )
        ctx.db.add(job)
        ctx.db.commit()
        return job_view(job)

    @app.get("/api/v1/jobs", tags=["任务状态"])
    def own_jobs(user=Depends(student), db=Depends(get_db)):
        return {
            "items": [
                checked_view(db, j)
                for j in db.scalars(
                    select(ServiceJob)
                    .where(
                        ServiceJob.user_id == user.id,
                        ServiceJob.kind.in_(("import", "live_index", "live_explanation")),
                    )
                    .order_by(ServiceJob.created_at.desc())
                    .limit(50)
                )
            ]
        }

    @app.get("/api/v1/jobs/{job_id}", tags=["任务状态"])
    def get_job(job_id: str, user=Depends(current_user), db=Depends(get_db)):
        job = owned(db, ServiceJob, job_id, user)
        if job.kind in ("learning_report", "final_generation_failure"):
            reject(404, "任务不存在")
        return checked_view(db, job)

    @app.post("/api/v1/jobs/{job_id}/run", tags=["任务状态"])
    def run_job(job_id: str, request: Request, user=Depends(current_user), db=Depends(get_db)):
        job = owned(db, ServiceJob, job_id, user)
        if job.kind not in ("import", "annotation"):
            reject(409, "真实模型任务由 worker 或 model-jobs dispatch 处理，不能作为 mock 运行")
        if job.kind == "annotation" and user.role != "maintainer":
            reject(403, "标注任务需要内容维护者权限")
        if job.kind == "import":
            if job.params.get("parser") == "mineru":
                reject(409, "MinerU 任务由后台自动处理")
            run_import(request.app.state.sessions, job.id, include_mock=True)
            db.expire_all()
            return job_view(owned(db, ServiceJob, job_id, user))
        if job.status != "queued":
            return job_view(job)
        changed = db.execute(
            update(ServiceJob)
            .where(ServiceJob.id == job.id, ServiceJob.status == "queued")
            .values(status="running")
        )
        if changed.rowcount != 1:
            db.rollback()
            db.refresh(job)
            return job_view(job)
        db.commit()
        return complete_mock_job(RequestSession(request, user, db), job, audit_record)

    @app.post("/api/v1/jobs/{job_id}/retry", status_code=202, tags=["任务状态"])
    def retry_job(job_id: str, request: Request, user=Depends(current_user), db=Depends(get_db)):
        old = owned(db, ServiceJob, job_id, user)
        if old.kind not in ("import", "annotation"):
            reject(409, "请通过 model-jobs retry 显式重试真实模型任务")
        if old.kind == "annotation" and user.role != "maintainer":
            reject(403, "标注任务需要内容维护者权限")
        if old.status != "failed" or not old.result.get("retryable"):
            reject(409, "该任务不能自动重试，请修正输入或人工处理")
        # Annotation retry uses the same quota reservation path as a new call.
        if old.kind == "annotation":
            return dependencies.annotation_job(
                old.params["question_key"],
                ModelJobInput(**{k: old.params[k] for k in ("scenario", "suggested_level")}),
                RequestSession(request, user, db),
            )
        new = ServiceJob(
            id=str(uuid4()),
            user_id=user.id,
            kind=old.kind,
            status="queued",
            params=old.params,
            result={},
            created_at=request.app.state.clock(),
        )
        db.add(new)
        db.commit()
        return job_view(new)

    @app.patch("/api/v1/materials/{material_id}/chunks/{chunk_id}", tags=["资料流程"])
    def confirm_chunk(material_id: str, chunk_id: str, body: ChunkChoice, ctx=Depends(student_session)):
        from .retrieval import invalidate_material_index

        material = ctx.db.scalar(
            select(Material)
            .where(Material.id == material_id, Material.user_id == ctx.user.id)
            .with_for_update()
        )
        if not material:
            reject(404, "资料不存在")
        if material_targets(material):
            reject(409, "请按整份资料修改检索范围")
        chunk = ctx.db.get(SourceChunk, chunk_id)
        if material.deleted or not chunk or chunk.material_id != material.id:
            reject(404, "片段不存在")
        if body.knowledge_id not in {n["id"] for n in graph_of(ctx.db).nodes}:
            reject(422, "知识点不存在")
        chunk.knowledge_id, chunk.status = body.knowledge_id, body.status
        invalidate_material_index(ctx.db, material.id)
        ctx.db.flush()
        material.confirmed = any(c["status"] == "confirmed" for c in chunks_view(ctx.db, material))
        ctx.db.commit()
        return {"material_id": material.id, "chunks": chunks_view(ctx.db, material)}


def mock_annotation_error(q, settings, scenario):
    error = None
    if settings["mode"] == "disabled":
        error = "模型服务已禁用，已发布内容的学习不受影响"
    elif not q or q.status not in ("draft", "pending_review"):
        error = "题目版本已发布或停用，不能写入候选"
    elif scenario != "normal":
        error = {
            "timeout": "模拟超时预算到达",
            "rate_limited": "模拟外部限流",
            "invalid_output": "模拟模型输出不符合结构",
            "stale_version": "模拟返回旧题版本",
        }[scenario]
    return error


def mock_metadata(settings, job):
    metadata = {
        "implementation": "mock",
        "model": "mock-bloom-v1",
        "prompt_version": "bloom-prompt-0.1",
        "rule_version": "bloom-0.1",
        "provider_revision": settings["revision"],
        "real_external_calls": 0,
        "quota_reserved": job.result.get("quota_reserved", 1),
        "token_usage": None,
        "simulated_budget_seconds": min(
            settings["total_budget_seconds"], settings["timeout_seconds"] * (settings["retries"] + 1)
        ),
    }
    return metadata


def store_mock_candidate(db, job, q, request):
    payload = CandidateInput(
        question_id=q.question_id,
        question_version=q.version,
        primary_level=job.params["suggested_level"],
        rationale="这是样例候选理由，需审核者结合具体解题过程修改与核验。",
        confidence=0.55,
        ambiguity_note="mock 候选，不代表模型真实判断",
    )
    annotation = Annotation(
        id=str(uuid4()),
        question_key=q.key,
        payload=payload.model_dump(mode="json"),
        provider="mock-bloom-v1",
        rule_version="bloom-0.1",
        created_at=request.app.state.clock(),
    )
    db.add(annotation)
    q.status = "pending_review"
    return annotation


def complete_mock_job(ctx, job, audit_record):
    request, user, db = ctx.request, ctx.user, ctx.db
    settings = provider_settings(db)
    scenario = job.params["scenario"]
    q = db.get(Question, job.params["question_key"])
    error = mock_annotation_error(q, settings, scenario)
    metadata = mock_metadata(settings, job)
    if error:
        job.status, job.result = (
            "failed",
            {**metadata, "error": error, "retryable": scenario in ("timeout", "rate_limited")},
        )
    else:
        annotation = store_mock_candidate(db, job, q, request)
        job.status, job.result = (
            "succeeded",
            {**metadata, "candidate_id": annotation.id, "requires_review": True},
        )
        db.add(audit_record(user, "mock_annotation_candidate", annotation.id, request.app.state.clock()))
    db.commit()
    return job_view(job)
