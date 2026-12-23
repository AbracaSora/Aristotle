"""Separate answer-volume statistics from latest-distinct-question performance."""

from collections import defaultdict

from .portrait_catalog import catalog_groups

LEVEL_LABELS = dict(
    zip(
        ("remember", "understand", "apply", "analyze", "evaluate", "create"),
        ("记忆", "理解", "应用", "分析", "评价", "创造"),
        strict=True,
    )
)


def counter(key, label):
    return {"id": key, "label": label, "total": 0, "correct": 0, "accuracy": None}


def group_counters(subjects, chapters):
    return {
        "dimensions": {k: counter(k, v) for k, v in LEVEL_LABELS.items()},
        "subjects": {k: counter(k, v) for k, v in subjects.items()},
        "chapters": {
            k: {**counter(k, c["name"]), "subject_id": c["subject_id"]} for k, c in chapters.items()
        },
    }


def row_groups(question, points):
    subject, chapter = points.get(question.knowledge_id, (("unknown", "未归类"), ("unknown", "未归类")))
    level = question.level if question.level in LEVEL_LABELS else "unknown"
    return (
        ("dimensions", level, LEVEL_LABELS.get(level, "未标注")),
        ("subjects", *subject),
        ("chapters", *chapter),
    )


def add_answer(groups, item, correct):
    category, key, label = item
    row = groups[category].setdefault(key, counter(key, label))
    row["total"] += 1
    row["correct"] += int(correct)
    row["accuracy"] = row["correct"] / row["total"]


def portrait_statistics(db, rows):
    subjects, chapters, points = catalog_groups(db)
    groups = group_counters(subjects, chapters)
    latest = {}
    for attempt, question in rows:
        latest[question.question_id] = (attempt, question)
        for item in row_groups(question, points):
            add_answer(groups, item, attempt.correct)
    strengths, needs = latest_performance(latest.values(), points)
    correct = sum(int(a.correct) for a, _ in rows)
    stats = {
        "total": len(rows),
        "correct": correct,
        "accuracy": correct / len(rows),
        "question_count": len(latest),
        **{k: list(v.values()) for k, v in groups.items()},
    }
    return stats, strengths, needs


def latest_performance(rows, points):
    groups: dict[str, dict] = defaultdict(dict)
    for attempt, question in rows:
        for item in row_groups(question, points):
            add_answer(groups, item, attempt.correct)
    return relative_findings([row for key, row in groups["dimensions"].items() if key != "unknown"])


def relative_findings(dimensions):
    maximum_rate = max((r["accuracy"] for r in dimensions), default=0)
    maximum_errors = max((r["total"] - r["correct"] for r in dimensions), default=0)
    needs = [
        {"kind": "dimensions", **r}
        for r in dimensions
        if maximum_errors and r["total"] - r["correct"] == maximum_errors
    ]
    return relative_strengths(dimensions, maximum_rate, needs), needs


def relative_strengths(dimensions, maximum_rate, needs):
    weak_ids = {r["id"] for r in needs}
    strengths = [
        {"kind": "dimensions", **r}
        for r in dimensions
        if r["correct"] and r["accuracy"] == maximum_rate and r["id"] not in weak_ids
    ]
    return strengths


def next_step(statistics, needs):
    if needs:
        labels = "、".join(r["label"] for r in needs)
        return f"回看{labels}维度中最近一次仍答错的题，再选一道同类题检验理解。"
    unseen = [r["label"] for r in statistics["dimensions"] if not r["total"]]
    if unseen:
        return f"可以试一道{unseen[0]}题，拓展练习范围。"
    return "可以尝试新的知识点，继续覆盖不同题型。"
