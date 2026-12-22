"""Read-only, per-turn retrieval for authorized private notes."""

from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session

from .providers import ModelContext, ProviderFailure, embed, provider_config
from .retrieval import keyword_search, rank_results, valid_entries, vector_scores
from .source_units import SourceScope, unchanged

# Candidate cutoffs for citation, independent of the general search UI and learning scores.
MIN_VECTOR = 0.55
MIN_KEYWORD = 0.5
TERMS = {
    "lifo": "栈",
    "fifo": "先进先出",
    "lru": "最近最少使用",
    "tlb": "快表",
    "dma": "直接存储器访问",
    "round robin": "时间片轮转",
}


def query_text(query):
    term = TERMS.get(query.strip().casefold())
    return f"{query} {term}" if term else query


def private_notes(context):
    access = SourceScope(context.db, context.user_id, context.point)
    return {k: u for k, u in access.authorized().items() if u.material_id}


def local_service(cfg):
    return cfg.local and urlsplit(cfg.base_url).hostname in {"127.0.0.1", "localhost", "::1"}


@dataclass(frozen=True)
class Notes:
    db: Session
    user_id: str
    point: str
    validate: Callable


@dataclass
class TutorSearch:
    allow_external: bool = False
    transport: httpx.BaseTransport | None = None
    deadline: float | None = None
    trace: list[dict[str, str]] = field(default_factory=list, init=False)

    def scores(self, context, query, sources):
        eligible = {key: u for key, u in sources.items() if u.embedding_allowed}
        if not eligible:
            return {}, "no_index"
        cfg = provider_config("embedding")
        if not cfg.configured:
            return {}, "not_configured"
        if not self.allow_external and not local_service(cfg):
            return {}, "query_consent"
        rows = valid_entries(context.db, context.user_id, cfg, eligible)
        if not rows:
            return {}, "no_index"
        if self.deadline is not None:
            context.db.info["model_deadline"] = self.deadline
        model = ModelContext(context.db, context.user_id, self.transport, cfg.namespace)
        vectors, _ = embed(model, [query_text(query)], validate_sources=context.validate)
        return match_vectors(context.db, rows, vectors[0])

    def lookup(self, context, query):
        before = private_notes(context)
        try:
            scores, reason = self.scores(context, query, before)
        except ProviderFailure as exc:
            if exc.code in {"source_unavailable", "forbidden", "settings_changed"}:
                raise
            scores, reason = {}, exc.code
        context.validate()
        current = private_notes(context)
        live = {k: current[k] for k, u in before.items() if unchanged(u, current)}
        matches = keyword_search(live.values(), query, len(live))
        lexical = [hit for hit in matches if hit["score"] >= MIN_KEYWORD]
        if reason:
            self.trace.append({"mode": "keyword", "reason": reason})
            return [live[row["id"]] for row in lexical[:3]]
        self.trace.append({"mode": "hybrid"})
        return merge_hits(scores, live, lexical)


def match_vectors(db, rows, vector):
    matching = [row for row in rows if row.dimensions == len(vector)]
    if not matching:
        return {}, "no_index"
    return vector_scores(db, matching, vector, 3), None


def vector_candidates(scores, live, words):
    return {
        k: score
        for k, score in scores.items()
        if k in live and live[k].embedding_allowed and (score >= MIN_VECTOR or k in words)
    }


def merge_hits(scores, live, lexical):
    words = {row["id"]: row["score"] for row in lexical}
    ranked = rank_results(vector_candidates(scores, live, words), live, live, words)
    # Notes awaiting an index or authorized for explanations only retain lexical recall.
    # A weaker semantic neighbor alone is insufficient to cite a second note.
    combined = {u.key: score for i, (score, u) in enumerate(ranked) if i == 0 or u.key in words}
    for key, value in words.items():
        combined.setdefault(key, value)
    order = sorted(combined, key=lambda k: (-combined[k], k))
    return [live[k] for k in order[:3]]
