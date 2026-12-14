import { levelLabels, type HistoryPage, type Scope, type Task } from "../../types";
import type { CourseCall, Subject } from "../map/course";

export async function loadHistoryStats(first: HistoryPage, call: CourseCall, active: () => boolean) {
  const counts = new Map(Object.values(levelLabels).map(label => [label, 0]));
  const correct = new Map<string, number>();
  const subjects = new Map<string, number>();
  const subjectByPoint = new Map<string, string>();
  const chapterByPoint = new Map<string, string>();
  const breakdown = new Map<string, Map<string, {correct:number; total:number}>>();
  function addChapter(subject:string, chapter:string) {
    let chapters = breakdown.get(subject);
    if (!chapters) { chapters = new Map(); breakdown.set(subject, chapters); }
    if (!chapters.has(chapter)) chapters.set(chapter, {correct:0, total:0});
    return chapters.get(chapter)!;
  }
  const rows = new Map(first.items.map(row => [row.id, row]));
  let offset = first.items.length;
  while (offset < first.total && active()) {
    const page = await call<HistoryPage>(`/history?limit=200&offset=${offset}`);
    if (!page.items.length) break;
    for (const row of page.items) rows.set(row.id, row);
    offset += page.items.length;
  }
  if (rows.size && active()) {
    let catalog = await call<Subject[]>("/subjects");
    if (!catalog.length) catalog = scopeCatalog((await call<{items: Scope[]}>("/scopes")).items);
    for (const subject of catalog) {
      subjects.set(subject.name, 0);
      for (const chapter of subject.chapters) {
        addChapter(subject.name, chapter.name);
        for (const point of chapter.knowledge_points) {
          subjectByPoint.set(point.id, subject.name);
          chapterByPoint.set(point.id, chapter.name);
        }
      }
    }
  }
  const tasks = [...new Set([...rows.values()].map(row => row.task_id))];
  const pointByTask = new Map<string, Map<string, string>>();
  for (let start = 0; start < tasks.length && active(); start += 4) {
    await Promise.all(tasks.slice(start, start + 4).map(async id => {
      const task = await call<Task>(`/tasks/${encodeURIComponent(id)}`);
      pointByTask.set(id, new Map(task.questions.map(q =>
        [q.key, q.knowledge_id || task.knowledge_id])));
    }));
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
  const accuracy = Object.values(levelLabels).map(label => {
    const total = counts.get(label) ?? 0;
    const hits = correct.get(label) ?? 0;
    return { label, correct: hits, total, rate: total ? hits / total : null };
  });
  const subjectAccuracy = [...breakdown].map(([name, groups]) => {
    const chapters = [...groups].map(([label, values]) => ({label, ...values}));
    return { name, chapters, total: chapters.reduce((n,c) => n+c.total,0), correct: chapters.reduce((n,c) => n+c.correct,0) };
  });
  return { subjectAccuracy, correct: [...correct.values()].reduce((sum, count) => sum + count, 0), accuracy, levels: [...counts], subjects: [...subjects], total: rows.size };
}

function scopeCatalog(scopes: Scope[]): Subject[] {
  const catalog = new Map<string, Subject>();
  for (const scope of scopes.filter(item => item.published && item.knowledge_ids.length)) {
    const parts = scope.title.split(" · ");
    const name = parts.length > 1 ? parts.shift()! : "学习章节";
    const subject = catalog.get(name) ?? {id:name, name, chapters:[]};
    subject.chapters.push({id:scope.id, name:parts.join(" · "), knowledge_points:
      scope.knowledge_ids.map(id => ({id, name:id, description:"", prerequisite_ids:[]}))});
    catalog.set(name, subject);
  }
  return [...catalog.values()];
}
