import type { PresetTask } from "./course";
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
