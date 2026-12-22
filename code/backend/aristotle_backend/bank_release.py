"""Explicitly release the bundled 408 bank. Source review and course availability are distinct."""

import argparse
import json
import time
from collections import Counter
from dataclasses import replace

from sqlalchemy import select

from .config import database_url
from .curriculum_publication import lock_catalog, publish_curriculum
from .db import CurriculumPoint, Question, SystemSetting, open_database
from .practice_bank import bundled_practice
from .providers import fingerprint
from .publication_access import readiness
from .question_rows import by_key
from .resource_seed import question_record, resource_publication, version_key

DATASET = "408-course-v1"
RECEIPT = "bank-release:" + DATASET


def load_bank():
    bank = bundled_practice()
    # Freeze separate revisions from the same study material in the development catalog.
    points = [dict(p, preset_version=p["preset_version"] + 1) for p in bank.points]
    questions = [dict(q, version=q["version"] + 1) for q in bank.questions]
    if len(points) != 203 or len(questions) != 4872:
        raise ValueError("本期正式题包必须覆盖 203 个知识点和 4872 道题")
    return replace(bank, points=points, questions=questions, supplemental=[])


def release_id(bank):
    return fingerprint([DATASET, bank.manifest["subjects"], bank.graph["nodes"], bank.points, bank.questions])


def preflight(db, bank, digest):
    if digest != release_id(bank):
        raise ValueError("题包摘要已变更，请重新核对")
    lock_catalog(db)
    receipt = db.get(SystemSetting, RECEIPT)
    if receipt and receipt.data["digest"] != digest:
        raise ValueError("已发布的题包不可覆盖，请发布新版本")
    current = set(db.scalars(select(CurriculumPoint.id)))
    if current and current != {p["id"] for p in bank.points}:
        raise ValueError("现有课程目录与本题包不同，拒绝自动替换")


def stage_questions(db, questions):
    existing = by_key(db, Question, [version_key(q) for q in questions])
    for item in questions:
        key = version_key(item)
        title = f"408 课程题库 · {item['id']} · {item['source_type']} · {item['review_status']}（待人工审核）"
        new = question_record(key, item, DATASET, title)
        if key not in existing:
            db.add(new)
        elif any(getattr(existing[key], c.name) != getattr(new, c.name) for c in Question.__table__.columns):
            raise ValueError(f"已有题目版本冲突或已下架，拒绝覆盖：{key}")
    db.flush()
    return len(questions) - len(existing)


def summary(bank, digest):
    counts = Counter(q["source_type"] for q in bank.questions)
    return {
        "dataset": DATASET,
        "digest": digest,
        "points": len(bank.points),
        "questions": len(bank.questions),
        "pending_review": sum(q["review_status"] == "pending_review" for q in bank.questions),
        "sources": dict(counts),
    }


def publish(db, bank, digest):
    """Caller owns the transaction. All checks must pass before activating this release."""
    preflight(db, bank, digest)
    inserted = stage_questions(db, bank.questions)
    body = resource_publication(db, DATASET + "-" + digest[:16], bank)
    for subject in body.subjects:
        subject.description = "408 计算机学科专业基础"
    publish_curriculum(db, body)
    result = readiness(db)
    if result["ready_count"] != len(bank.points) or not all(
        r["all_allocations_ready"] for r in result["items"]
    ):
        raise ValueError("题池不足以支持全部组卷，拒绝发布")
    data = summary(bank, digest)
    if not db.get(SystemSetting, RECEIPT):
        db.add(SystemSetting(key=RECEIPT, data={**data, "released_at": time.time()}))
    return {**data, "inserted": inserted, "ready": result["ready_count"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="查看 408 题包，显式指定已核对的摘要才会发布")
    parser.add_argument("--apply", metavar="DIGEST", help="发布指定题包，保留待人工审核来源")
    args = parser.parse_args(argv)
    bank = load_bank()
    digest = release_id(bank)
    if args.apply is None:
        print(json.dumps(summary(bank, digest), ensure_ascii=False))
        return
    if args.apply != digest:
        parser.error("题包摘要不匹配，未连接数据库")
    engine, sessions = open_database(database_url())
    try:
        with sessions() as db, db.begin():
            result = publish(db, bank, digest)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
