import { levelLabels, type HistoryPage } from "../../types";
import outline from "../map/curriculum.json";
import type { CourseCall, Subject } from "../map/course";

export async function loadHistoryStats(first: HistoryPage, call: CourseCall, active: () => boolean) {
    // 统计维度与课程索引
    const counts = new Map(Object.values(levelLabels).map((label) => [label, 0]));
    const correct = new Map<string, number>();
    const subjects = new Map(outline.subjects.map((subject) => [subject.title, 0]));
    const subjectByPoint = new Map(
        outline.subjects.flatMap((subject) => subject.nodes.map((node) => [node.id, subject.title] as const)),
    );
    const chapterByPoint = new Map(outline.subjects.flatMap((s) => s.nodes.map((n) => [n.id, n.chapter] as const)));

    // 章节统计
    const breakdown = new Map<string, Map<string, { correct: number; total: number }>>();

    function addChapter(subject: string, chapter: string) {
        let chapters = breakdown.get(subject);
        if (!chapters) {
            chapters = new Map();
            breakdown.set(subject, chapters);
        }
        if (!chapters.has(chapter)) chapters.set(chapter, { correct: 0, total: 0 });
        return chapters.get(chapter)!;
    }

    for (const s of outline.subjects) for (const n of s.nodes) addChapter(s.title, n.chapter);

    // 合并分页作答记录
    const rows = new Map(first.items.map((row) => [row.id, row]));
    let offset = first.items.length;
    while (offset < first.total && active()) {
        const page = await call<HistoryPage>(`/history?limit=200&offset=${offset}`);
        if (!page.items.length) break;
        for (const row of page.items) rows.set(row.id, row);
        offset += page.items.length;
    }
    if (rows.size && active()) {
        const catalog = await call<Subject[]>("/subjects");
        for (const subject of catalog) {
            for (const chapter of subject.chapters) {
                addChapter(subject.name, chapter.name);
                for (const point of chapter.knowledge_points) {
                    subjectByPoint.set(point.id, subject.name);
                    chapterByPoint.set(point.id, chapter.name);
                }
            }
        }
    }
    const tasks = [...new Set([...rows.values()].map((row) => row.task_id))];
    const pointByTask = new Map<string, Map<string, string>>();
    for (let start = 0; start < tasks.length && active(); start += 4) {
        await Promise.all(
            tasks.slice(start, start + 4).map(async (id) => {
                const task = await call<{ knowledge_id: string; questions: { key: string; knowledge_id?: string }[] }>(
                    `/tasks/${encodeURIComponent(id)}`,
                );
                pointByTask.set(id, new Map(task.questions.map((q) => [q.key, q.knowledge_id || task.knowledge_id])));
            }),
        );
    }
    for (const row of rows.values()) {
        const level = levelLabels[row.level] || "未标注";
        const point = pointByTask.get(row.task_id)?.get(row.question_key) ?? "";
        const subject = subjectByPoint.get(point) ?? "未归类";
        const chapter = addChapter(subject, chapterByPoint.get(point) ?? "未归类");
        chapter.total++;
        if (row.correct) chapter.correct++;
        if (row.correct) correct.set(level, (correct.get(level) ?? 0) + 1);
        counts.set(level, (counts.get(level) ?? 0) + 1);
        subjects.set(subject, (subjects.get(subject) ?? 0) + 1);
    }
    const accuracy = Object.values(levelLabels).map((label) => {
        const total = counts.get(label) ?? 0;
        const hits = correct.get(label) ?? 0;
        return { label, correct: hits, total, rate: total ? hits / total : null };
    });
    const subjectAccuracy = [...breakdown].map(([name, groups]) => {
        const chapters = [...groups].map(([label, values]) => ({ label, ...values }));
        return {
            name,
            chapters,
            total: chapters.reduce((n, c) => n + c.total, 0),
            correct: chapters.reduce((n, c) => n + c.correct, 0),
        };
    });

    return {
        subjectAccuracy,
        correct: [...correct.values()].reduce((sum, count) => sum + count, 0),
        accuracy,
        levels: [...counts],
        subjects: [...subjects],
        total: rows.size,
    };
}
