import { canPractice, type CoursePoint, type CourseProgress } from "./course";
import { goal, needsCorrection, suggest, type Lesson, type ProgressTable } from "./journey";

// 练习入口与提示
export function practiceAction(row?: CourseProgress) {
    if (!row || !canPractice(row)) return "";
    if (needsCorrection(row)) return "订正练习";
    if (row.status === "mastered") return "复习";
    return row.completed_count ? "继续学习" : "开始学习";
}

export function practiceHint(row?: CourseProgress) {
    if (!row || !canPractice(row) || row.completed_count < row.total_count) return "";
    if (row.prerequisite_qualified && row.status !== "mastered" && row.ai_test_eligible) {
        return "已满足先修要求，通过最终小测即可掌握";
    }
    return goal(row);
}

// 知识点推荐与地图标记
export function recommend(points: CoursePoint[], progress: ProgressTable, recent: string) {
    const candidates = points.filter((p) => {
        const row = progress[p.id];
        return row && (row.status !== "mastered" || needsCorrection(row));
    });
    const next = candidates.filter((p) => p.prerequisite_ids.includes(recent));
    const row = suggest(
        candidates.map((p) => p.id),
        progress,
        recent,
        next.map((p) => p.id),
    );
    return candidates.find((p) => p.id === row?.knowledge_id);
}

export function marker(id: string, progress: ProgressTable, recent: string) {
    if (needsCorrection(progress[id])) return "待订正";
    if (recent === id) return "上次学习";
    if (progress[id].completed_count) return "继续学习";
    return recent ? "推荐下一步" : "推荐起点";
}

// 先修标签与可达路径
export function prerequisiteTags(point: CoursePoint, progress: ProgressTable) {
    const row = progress[point.id];
    const unmet = new Set(row?.unmet_prerequisite_ids);
    return point.prerequisite_ids
        .filter((id) => canPractice(row) || unmet.has(id))
        .map((id) => ({ id, qualified: !unmet.has(id) && progress[id]?.prerequisite_qualified === true }));
}

// Follow only published dependencies the server still reports as unmet.
export function reachablePrerequisite(point: CoursePoint, catalog: Lesson["catalog"], progress: ProgressTable) {
    const queue = [point];
    const seen = new Set([point.id]);
    for (const current of queue) {
        const row = progress[current.id];
        if (!row?.total_count || canPractice(row)) continue;
        for (const id of row.unmet_prerequisite_ids ?? []) {
            if (seen.has(id) || !current.prerequisite_ids.includes(id)) continue;
            seen.add(id);
            const target = catalog.get(id);
            if (!target || !progress[id]?.total_count) continue;
            if (canPractice(progress[id])) return target;
            queue.push(target.point);
        }
    }
}

// 章节内的有向边始终从先修点指向后续点。
export function chapterEdges(points: CoursePoint[]) {
    const visible = new Set(points.map((p) => p.id));
    return points.flatMap((p) => p.prerequisite_ids.filter((id) => visible.has(id)).map((id) => [id, p.id]));
}
