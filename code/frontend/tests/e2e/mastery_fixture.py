"""Opt-in mastery-v4 content for the disposable Playwright database only."""

import csv

from aristotle_backend.resource_seed import (
    PROJECT_ROOT,
    _load_bundle,
    publish_resource_catalog,
    store_resource_graph,
    store_resources,
)


def sample_question(index, row):
    return dict(
        id=f"demo-basics-{index}",
        version=1,
        knowledge_point_id="DS-basics",
        stem=row["stem"],
        options=dict(A=row["correct"], B=row["distractor1"], C=row["distractor2"]),
        answer="A",
        explanation=row["explanation"],
        source_type="authored",
        review_status="pending",
        secondary_knowledge_point_ids=[],
        cognitive_level_candidate=row["level"],
        year=None,
        original_question_number=None,
        source_url=None,
    )


def mastery_fixture(db):
    bundle = _load_bundle(PROJECT_ROOT / "resource")
    point = next(p for p in bundle.points if p["id"] == "DS-basics")
    point.update(final_blueprint=dict(remember=2, understand=2, apply=2, analyze=2), preset_version=2)
    bundle.questions = [q for q in bundle.questions if q["knowledge_point_id"] != point["id"]]
    path = PROJECT_ROOT / "tests/fixtures/learning-basics.tsv"
    with path.open(encoding="utf-8", newline="") as source:
        rows = csv.DictReader(source, delimiter="\t")
        bundle.questions.extend(sample_question(i, row) for i, row in enumerate(rows))
    version = "demo-basics-four-dimensions-v1"
    store_resource_graph(db, version, bundle.graph)
    store_resources(db, bundle)
    db.flush()
    publish_resource_catalog(db, version, bundle)
    db.commit()
