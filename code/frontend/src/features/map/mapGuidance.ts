import { canPractice, type CoursePoint, type CourseProgress } from "./course";
import { goal, needsCorrection, type Lesson, type ProgressTable } from "./journey";

// 练习入口与提示
export function practiceAction(row?: CourseProgress) {
    if (!row || !canPractice(row)) return "";
    if (needsCorrection(row)) return "订正练习";
    if (row.status === "mastered") return "复习";
    return row.completed_count ? "继续学习" : "开始学习";
}

export function practiceHint(row?: CourseProgress) {
    if (!row || !canPractice(row) || row.completed_count < row.total_count) return "";
    if (row.status === "mastered") return "";
    if (row.ai_test_eligible) {
        if (row.prerequisite_qualified === false) return "可参加小测，独立通过即可满足先修要求";
        return "已取得小测资格，通过最终小测即可掌握";
    }
    if (needsCorrection(row)) return row.prerequisite_qualified ? "先修已达标，订正错题后可参加小测" : goal(row);
    return "";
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
