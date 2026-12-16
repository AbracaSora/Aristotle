import type { PaperEntry } from "./paperIndex";
import { canPractice, type CourseProgress, type Subject, type Chapter, type CoursePoint } from "./course";

// 课程索引与学习位置
export type ProgressTable = Record<string, CourseProgress>;

export function directory(subjects: Subject[]) {
    return new Map(
        subjects.flatMap((subject) =>
            subject.chapters.flatMap((chapter) =>
                chapter.knowledge_points.map((point) => [point.id, { subject, chapter, point }] as const),
            ),
        ),
    );
}

export interface Lesson {
    paperEntry?: PaperEntry;
    location: { subject: Subject; chapter: Chapter; point: CoursePoint };
    before: ProgressTable;
    catalog: ReturnType<typeof directory>;
}

// 解锁与订正条件
export function unlocks(lesson: Lesson, rows: CourseProgress[]) {
    return rows
        .filter((row) => lesson.before[row.knowledge_id]?.unlocked === false && canPractice(row))
        .flatMap((row) => {
            const point = lesson.catalog.get(row.knowledge_id)?.point;
            return point?.prerequisite_ids.includes(lesson.location.point.id) ? [point.name] : [];
        });
}

export function needsCorrection(row: CourseProgress) {
    return (
        row.completed_count >= row.total_count &&
        row.prerequisite_qualified === false &&
        row.latest_correct_count < row.required_correct_count
    );
}

// 推荐顺序与练习目标
export function suggest(ids: string[], progress: ProgressTable, recent: string, next: string[] = []) {
    const candidates = ids.map((id) => progress[id]).filter((row) => canPractice(row));
    const partial = candidates.filter(
        (row) => needsCorrection(row) || (row.completed_count > 0 && row.completed_count < row.total_count),
    );
    return (
        partial.find((row) => row.knowledge_id === recent) ??
        partial[0] ??
        candidates.find((row) => !row.completed_count && next.includes(row.knowledge_id)) ??
        candidates.find((row) => !row.completed_count) ??
        candidates.find((row) => row.status !== "mastered") ??
        candidates[0]
    );
}

export function goal(row: CourseProgress) {
    const remaining = Math.max(0, row.total_count - row.completed_count);
    const missing = Math.max(0, row.required_correct_count - row.latest_correct_count);
    if (!row.total_count) return "暂时没有练习题";
    if (remaining) return `还剩 ${remaining} 题，完成全部练习且答对至少 ${row.required_correct_count} 题可满足先修要求`;
    if (row.prerequisite_qualified) return "已满足先修要求";
    return missing ? `再订正 ${missing} 题可满足先修要求` : "查看最新课程进度";
}

// 科目显示名称
const names: Record<string, string> = {
    "computer-networks": "计算机网络",
    "computer-organization": "计算机组成原理",
    "data-structures": "数据结构",
    "operating-systems": "操作系统",
};

export function subjectTitle(subject: Subject) {
    return subject.name === subject.id ? (names[subject.id] ?? subject.name) : subject.name;
}
