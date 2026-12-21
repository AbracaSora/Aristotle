"""Purpose-specific material consent updates and legacy authorization compatibility."""

from sqlalchemy import delete

from .db import SourceEmbedding
from .material_index import queue_material_index
from .retrieval import invalidate_material_explanations, invalidate_material_index


def consent_changed(material, body):
    legacy = material.external_processing_allowed
    if body.purpose:
        current = getattr(material, body.purpose + "_allowed")
        if body.purpose in ("embedding", "explanation"):
            current = current or legacy
        return bool(current) != body.allowed
    return any(
        bool(getattr(material, p + "_allowed") or legacy) != body.allowed
        for p in ("embedding", "explanation")
    )


def apply_consent(db, material, body):
    if not consent_changed(material, body):
        return
    material.processing_revision += 1
    if body.purpose and material.external_processing_allowed:
        material.embedding_allowed = material.explanation_allowed = True
    material.external_processing_allowed = False
    if body.purpose:
        setattr(material, body.purpose + "_allowed", body.allowed)
    else:
        material.external_processing_allowed = body.allowed
        material.embedding_allowed = material.explanation_allowed = False
    if not body.allowed:
        revoke_derivatives(db, material.id, body.purpose)
    if material.embedding_allowed or material.external_processing_allowed:
        queue_material_index(db, material)


def revoke_derivatives(db, material_id, purpose):
    if purpose is None:
        invalidate_material_index(db, material_id)
    elif purpose == "embedding":
        db.execute(delete(SourceEmbedding).where(SourceEmbedding.material_id == material_id))
    elif purpose == "explanation":
        invalidate_material_explanations(db, material_id)


def consent_view(material):
    return {
        "id": material.id,
        "external_processing_allowed": material.external_processing_allowed,
        "embedding_allowed": material.embedding_allowed,
        "explanation_allowed": material.explanation_allowed,
        "practice_allowed": material.practice_allowed,
    }
