import { shallowRef } from "vue";
import { requireMasteryTask, type CourseCall, type PresetTask } from "./course";
import { createRequestId } from "../../requestId";

export function sheetSubmission(task: PresetTask, choices: Record<string, string>) {
    if (task.questions.some((q) => !choices[q.key])) throw new Error("请完成本轮全部题目");
    return {
        draft_revision: task.draft_revision ?? 0,
        answers: task.questions.map((q) => ({
            question_key: q.key,
            selected_option_id: choices[q.key],
            submission_id: createRequestId(),
        })),
    };
}

export function useSheetSubmit(call: CourseCall) {
    const pending = shallowRef<ReturnType<typeof sheetSubmission>>();
    async function commit(task: PresetTask, choices: Record<string, string>) {
        requireMasteryTask(task);
        pending.value ??= sheetSubmission(task, choices);
        const answers = pending.value.answers;
        if (answers.some((a) => choices[a.question_key] !== a.selected_option_id))
            throw new Error("请使用原答案重试交卷。");
        const result = requireMasteryTask(await call<PresetTask>(`/tasks/${task.id}/submit`, "POST", pending.value));
        const keys = new Set(result.attempts.map((a) => a.question_key));
        if (
            result.id !== task.id ||
            result.attempts.length !== answers.length ||
            answers.some((a) => !keys.has(a.question_key))
        )
            throw new Error("答题结果与题目不匹配，请重试原交卷。");
        pending.value = undefined;
        return result;
    }
    return { pending, commit };
}

export function questionContext(round: string | null, key?: string) {
    if (typeof window === "undefined" || typeof window.dispatchEvent !== "function") return;
    window.dispatchEvent(
        new CustomEvent("learning-question", { detail: round && key ? { round_id: round, question_key: key } : null }),
    );
}

export function restoredChoices(task: PresetTask) {
    const choices: Record<string, string> = { ...task.draft_answers };
    for (const a of task.attempts) if (a.selected_option_id) choices[a.question_key] = a.selected_option_id;
    return choices;
}

// 每个账号和知识点仅保留最近一卷的位置，答案以服务端草稿为准。
export function practicePosition(account: string, knowledgeId: string) {
    const storageKey = "aristotle:practice-position:" + JSON.stringify([account, knowledgeId]);
    function restore(task: PresetTask) {
        if (task.attempts.length) return 0;
        const firstBlank = task.questions.findIndex((q) => !task.draft_answers?.[q.key]);
        const fallback = Math.max(0, firstBlank);
        if (!account) return fallback;
        try {
            const saved = localStorage.getItem(storageKey);
            const index = task.questions.findIndex((q) => JSON.stringify([task.id, q.key]) === saved);
            return index < 0 ? fallback : index;
        } catch {
            return fallback;
        }
    }
    function remember(taskId: string, questionKey?: string) {
        if (!account) return;
        try {
            if (questionKey) localStorage.setItem(storageKey, JSON.stringify([taskId, questionKey]));
            else localStorage.removeItem(storageKey);
        } catch {
            // 浏览器禁止存储时仍可按草稿续做。
        }
    }
    return { restore, remember };
}
