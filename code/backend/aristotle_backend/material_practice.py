"""Ephemeral personal-practice context; never persist private excerpts on a paper."""

from .adaptive_history import point_portrait
from .db import CurriculumPoint
from .providers import ProviderFailure
from .retrieval import keyword_search
from .source_units import SourceScope


def practice_context(db, row):
    if row.rules.get("correction_task_id"):
        return {}
    portrait = point_portrait(db, row.user_id, row.knowledge_id)
    try:
        return retrieve(db, row, portrait)
    except (ProviderFailure, TimeoutError):
        return {"portrait": portrait, "material_sources": [], "retrieval_status": "unavailable"}


def retrieve(db, row, portrait):
    point = db.get(CurriculumPoint, row.knowledge_id)
    scope = SourceScope(db, row.user_id, row.knowledge_id, purpose="practice")
    units = {k: u for k, u in scope.authorized().items() if u.material_id}
    query = point.data.get("name", row.knowledge_id) if point else row.knowledge_id
    selected = keyword_search(list(units.values()), query, 6)
    return {
        "portrait": portrait,
        "material_sources": [
            {
                "id": item["id"],
                "title": item["title"],
                "location": item["location"],
                "text": item["text"],
                "content_hash": units[item["id"]].content_hash,
                "revision": units[item["id"]].revision,
            }
            for item in selected
        ],
    }


def validate_context(db, row, context, *, lock=True):
    scope = SourceScope(db, row.user_id, row.knowledge_id, purpose="practice")
    current = scope.authorized(lock=lock)
    for source in context.get("material_sources", []):
        unit = current.get(source["id"])
        if not unit or unit.content_hash != source["content_hash"] or unit.revision != source["revision"]:
            raise ProviderFailure("source_unavailable", "资料授权、关联或内容已改变，请重新生成")
