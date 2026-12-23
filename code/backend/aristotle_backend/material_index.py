"""Durable single-document indexing, independent of import success."""

import time
from uuid import uuid4

from .db import Material, ServiceJob
from .job_lifecycle import task_window
from .providers import ProviderFailure, task_config
from .retrieval import index_document


def queue_material_index(db, material):
    if not (material.embedding_allowed or material.external_processing_allowed):
        return None
    now = time.time()
    params, result, status = index_configuration(db, now)
    job = ServiceJob(
        id=str(uuid4()),
        user_id=material.user_id,
        kind="live_index",
        status=status,
        params={
            "material_id": material.id,
            "revision": material.processing_revision,
            **params,
        },
        result=result,
        created_at=now,
    )
    db.add(job)
    db.flush()
    return job


def run_material_index(db, job, transport):
    material = db.get(Material, job.params["material_id"], populate_existing=True)
    if not material or material.deleted or material.user_id != job.user_id:
        raise ProviderFailure("source_unavailable", "资料已删除或不可用")
    allowed = material.embedding_allowed or material.external_processing_allowed
    if material.processing_revision != job.params["revision"] or not allowed:
        raise ProviderFailure("source_unavailable", "资料授权或关联已改变")
    return index_document(db, job.user_id, material.id, transport)


def index_configuration(db, now):
    result: dict = {"implementation": "openai-compatible"}
    try:
        cfg = task_config(db, "embedding")
        return {"provider_namespace": cfg.namespace, **task_window(now, cfg)}, result, "queued"
    except ProviderFailure as exc:
        result.update(error_code=exc.code, error="索引配置无效；原文与关键词检索仍可用", retryable=False)
        return {}, result, "failed"
