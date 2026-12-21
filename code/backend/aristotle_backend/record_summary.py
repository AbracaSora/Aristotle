"""Adaptive temporal aggregation preserves every answer count, including early history."""

import json
from collections import defaultdict
from datetime import datetime, timezone

LIMIT = 200000


def period(item, grain):
    if grain == "round":
        return item["round_id"]
    value = datetime.fromtimestamp(item["submitted_at"], timezone.utc)
    return value.strftime("%Y-%m" if grain == "month" else "%Y") if grain != "all" else "all"


def aggregate(events, grain):
    groups = defaultdict(list)
    for item in events:
        key = (period(item, grain), item["knowledge_id"], item["level"], item["source"], item["hinted"])
        groups[key].append(item)
    rows = []
    for key, items in sorted(groups.items(), key=str):
        timestamps = [i["submitted_at"] for i in items]
        rows.append(
            {
                "period": key[0],
                "knowledge_id": key[1],
                "level": key[2],
                "source": key[3],
                "hinted": key[4],
                "scope": items[0]["scope"],
                "knowledge_name": items[0].get("knowledge_name", key[1]),
                "total": len(items),
                "correct": sum(i["correct"] for i in items),
                "first_at": min(timestamps),
                "last_at": max(timestamps),
            }
        )
    return sorted(rows, key=lambda row: (row["first_at"], str(row)))


def bounded_timeline(events):
    if len(json.dumps(events, ensure_ascii=False)) <= LIMIT:
        return {"timeline": events, "time_granularity": "answer"}
    for grain in ("round", "month", "year", "all"):
        rows = aggregate(events, grain)
        if len(json.dumps(rows, ensure_ascii=False)) <= LIMIT:
            return {"timeline": rows, "time_granularity": grain}
    # Compact columnar encoding retains point/dimension/source/hint distinctions and all counts.
    columns = list(rows[0])
    return {
        "timeline_columns": columns,
        "timeline": [[r[k] for k in columns] for r in rows],
        "time_granularity": "all",
        "aggregation_notice": "历史已聚合，不能据此推断轮次趋势",
    }
