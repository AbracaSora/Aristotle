import type { Level } from "../../types";

// 课程目录与进度类型
export type CourseCall = <T>(path: string, method?: string, body?: unknown, signal?: AbortSignal) => Promise<T>;

export interface CoursePoint {
    id: string;
    name: string;
    description: string;
    prerequisite_ids: string[];
}

export interface Chapter {
    id: string;
    name: string;
    knowledge_points: CoursePoint[];
}

export interface Subject {
    id: string;
    name: string;
    chapters: Chapter[];
}

export interface CourseProgress {
    knowledge_id: string;
    status: "available" | "completed" | "mastered" | "locked";
    unlocked: boolean;
    total_count: number;
    completed_count: number;
    latest_correct_count: number;
    required_correct_count: number;
    prerequisite_qualified?: boolean;
    unmet_prerequisite_ids: string[];
    ai_test_eligible: boolean;
}

// 旗帜颜色与状态文案
export function flagColor(completed: number, total: number, correct: number) {
    if (completed <= 0) return "#fff9eb";
    if (total <= 0 || completed < total) return "#e5bb68";
    return correct === total ? "#40876c" : "#8caabd";
}

export const courseStates = {
    unavailable: { label: "暂无可用练习", color: "#777d80" },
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

// 练习资格与地图数据
export function canPractice(row?: CourseProgress) {
    return !!row?.unlocked && row.total_count > 0 && row.status !== "locked";
}

export async function readCourseMap(call: CourseCall) {
    const [catalog, rows] = await Promise.all([call<Subject[]>("/subjects"), call<CourseProgress[]>("/progress")]);
    return { catalog, progress: Object.fromEntries(rows.map((p) => [p.knowledge_id, p])) };
}

// 预设题与作答回执
export interface CourseQuestion {
    key: string;
    stem: string;
    bloom_level?: Level | null;
    options: { id: string; text: string }[];
}

export interface CourseFeedback {
    selected_option_id?: string;
    attempt_id?: string;
    question_key: string;
    correct: boolean;
    answer: { option_id: string };
    explanation: string;
}

export interface PresetTask {
    policy_version?: string;
    stage?: string | null;
    draft_answers?: Record<string, string>;
    draft_revision?: number;
    id: string;
    questions: CourseQuestion[];
    attempts: CourseFeedback[];
}

export function requireMasteryTask(task: PresetTask) {
    if (task?.policy_version !== "mastery-v4") {
        throw new Error("当前练习版本不受支持，请返回地图并联系课程管理员更新题库。");
    }
    if (!task.questions?.length || !Array.isArray(task.attempts)) {
        throw new Error("当前知识点暂无预设练习，请返回地图刷新课程。");
    }
    return task;
}

export interface LegacyTask extends PresetTask {
    policy_version: "mastery-v3";
    next_question_key: string | null;
}

function requireLegacy(task: PresetTask): LegacyTask {
    if (task?.policy_version !== "mastery-v3" || !task.id || !task.questions?.length || !Array.isArray(task.attempts))
        throw new Error("旧版练习数据异常，请重新加载。");
    const done = new Set(task.attempts.map((a) => a.question_key));
    const next = task.questions.find((q) => !done.has(q.key))?.key ?? null;
    if (!("next_question_key" in task) || task.next_question_key !== next)
        throw new Error("练习续做位置异常，请重新加载。");
    return task as LegacyTask;
}

export async function retryLegacy(call: CourseCall, id: string) {
    return requireLegacy(await requestRetry(call, id));
}

export async function openPreset(call: CourseCall, knowledgeId: string) {
    const task = await call<PresetTask>("/tasks", "POST", { mode: "practice", knowledge_id: knowledgeId });
    if (task?.policy_version !== "mastery-v3") return requireMasteryTask(task);
    const old = requireLegacy(task);
    return old.next_question_key === null ? retryLegacy(call, old.id) : old;
}

// 试卷摘要与试卷详情
export interface PaperRef {
    passed?: boolean | null;
    test_id: string;
    version: number;
    status: string;
}

export interface Paper extends PaperRef {
    rules?: { pass_score: number; question_count: number } | null;
    questions: CourseQuestion[];
    error: { message: string } | null;
    result: {
        score: number;
        passed: boolean;
        feedback: CourseFeedback[];
        events: { event_id: string; type: "ai_test_submitted" | "knowledge_mastered"; occurred_at: string }[];
        learning_feedback: { summary: string; suggestions: string[]; source: "ai" | "rule" };
    } | null;
}

export async function retryPreset(call: CourseCall, taskId: string) {
    return requireMasteryTask(await requestRetry(call, taskId));
}

function requestRetry(call: CourseCall, taskId: string) {
    return call<PresetTask>("/tasks/" + taskId + "/retry-preset", "POST");
}
