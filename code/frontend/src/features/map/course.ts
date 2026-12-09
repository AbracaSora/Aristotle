import type { Level, HistoryPage, Task } from "../../types";

export type CourseCall = <T>(path: string, method?: string, body?: unknown) => Promise<T>;

export interface CoursePoint { id: string; name: string; description: string; prerequisite_ids: string[] }
export interface Chapter { id: string; name: string; knowledge_points: CoursePoint[] }
export interface Subject { id: string; name: string; chapters: Chapter[] }

export interface CourseProgress {
  knowledge_id: string;
  status: "available" | "completed" | "mastered" | "locked";
  unlocked: boolean;
  total_count: number;
  completed_count: number;
  latest_correct_count: number;
  required_correct_count: number;
  unmet_prerequisite_ids: string[];
  ai_test_eligible: boolean;
}

export function flagColor(completed: number, total: number, correct: number) {
  if (completed <= 0) return "#fff9eb";
  if (total <= 0 || completed < total) return "#e5bb68";
  return correct === total ? "#40876c" : "#8caabd";
}

// Graph progress provides completion totals only. History is newest first.
export async function graphCorrectCounts(call: CourseCall) {
  const latest = new Map<string, HistoryPage["items"][number]>();
  let offset = 0;
  while (true) {
    const page = await call<HistoryPage>(`/history?limit=200&offset=${offset}`);
    for (const attempt of page.items) {
      if (attempt.content_status !== "published") continue;
      const id = attempt.question_key.replace(/:v\d+$/, "");
      const previous = latest.get(id);
      if (!previous || attempt.question_version > previous.question_version) latest.set(id, attempt);
    }
    offset += page.items.length;
    if (!page.items.length || offset >= page.total) break;
  }
  const correctKeys = new Set([...latest.values()].filter(a => a.correct).map(a => a.question_key));
  const taskIds = [...new Set([...latest.values()].filter(a => a.correct).map(a => a.task_id))];
  const counts: Record<string, number> = {};
  for (let i = 0; i < taskIds.length; i += 4) {
    const tasks = await Promise.all(taskIds.slice(i, i + 4).map(id => call<Task>(`/tasks/${encodeURIComponent(id)}`)));
    for (const task of tasks) {
      for (const q of task.questions) {
        if (!correctKeys.delete(q.key)) continue;
        const point = q.knowledge_id || task.knowledge_id;
        counts[point] = (counts[point] ?? 0) + 1;
      }
    }
  }
  return counts;
}

export const courseStates = {
  locked: { label: "先修待达标", color: "#777d80" },
  available: { label: "可学习", color: "#fff9eb" },
  learning: { label: "练习中", color: "#3976b9" },
  completed: { label: "预设题已完成", color: "#268052" },
  mastered: { label: "已掌握", color: "#8255aa" },
};

export function courseState(progress?: CourseProgress) {
  if (!progress?.unlocked) return courseStates.locked;
  if (progress.status === "available" && progress.completed_count) return courseStates.learning;
  return courseStates[progress.status];
}

export function courseLabel(progress?: CourseProgress) {
  return progress ? courseState(progress).label : "进度待加载";
}

export interface CourseQuestion {
  key: string; stem: string; bloom_level?: Level | null; options: {id: string; text: string}[];
}
export interface CourseFeedback {
  question_key: string; correct: boolean; answer: {option_id: string}; explanation: string;
}
