import { levelLabels, type HistoryPage, type Task } from "../../types";
import outline from "../map/curriculum.json";
import type { CourseCall, Subject } from "../map/course";

export async function loadHistoryStats(first: HistoryPage, call: CourseCall, active: () => boolean) {
  const counts = new Map(Object.values(levelLabels).map(label => [label, 0]));
  const subjects = new Map(outline.subjects.map(subject => [subject.title, 0]));
  const subjectByPoint = new Map(outline.subjects.flatMap(subject =>
    subject.nodes.map(node => [node.id, subject.title] as const)));
  const rows = new Map(first.items.map(row => [row.id, row]));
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
        for (const point of chapter.knowledge_points) subjectByPoint.set(point.id, subject.name);
      }
    }
  }
  const tasks = [...new Set([...rows.values()].map(row => row.task_id))];
  const subjectByTask = new Map<string, Map<string, string>>();
  for (let start = 0; start < tasks.length && active(); start += 4) {
    await Promise.all(tasks.slice(start, start + 4).map(async id => {
      const task = await call<Task>(`/tasks/${encodeURIComponent(id)}`);
      subjectByTask.set(id, new Map(task.questions.map(q =>
        [q.key, subjectByPoint.get(q.knowledge_id || task.knowledge_id) ?? "未归类"])));
    }));
  }
  for (const row of rows.values()) {
    const level = levelLabels[row.level] || "未标注";
    const subject = subjectByTask.get(row.task_id)?.get(row.question_key) ?? "未归类";
    counts.set(level, (counts.get(level) ?? 0) + 1);
    subjects.set(subject, (subjects.get(subject) ?? 0) + 1);
  }
  return { levels: [...counts], subjects: [...subjects], total: rows.size };
}
