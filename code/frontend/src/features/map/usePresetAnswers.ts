import { computed, ref } from "vue";
import { createRequestId } from "../../requestId";
import type { CourseCall, CourseFeedback, PresetTask } from "./course";

export function usePresetAnswers(call: CourseCall) {
    const task = ref<PresetTask>();
    const selected = ref("");
    const feedback = ref<CourseFeedback>();
    const question = computed(() => {
        const active = task.value;
        const key = feedback.value?.question_key ?? active?.next_question_key;
        return active?.questions.find((q) => q.key === key);
    });

    // 待提交答案的恢复与保存
    const pendingId = ref("");
    const pendingOption = ref("");

    // Each preset task belongs to one student and one version of a question set.
    function restorePending(active: PresetTask) {
        try {
            const key = "preset-pending:" + active.id;
            const saved = JSON.parse(sessionStorage.getItem(key) || "null");
            if (
                saved?.question === active.next_question_key &&
                typeof saved.id === "string" &&
                question.value?.options.some((o) => o.id === saved.option)
            ) {
                pendingOption.value = selected.value = saved.option;
                pendingId.value = saved.id;
            } else sessionStorage.removeItem(key);
        } catch {
            /* Storage can be unavailable. Keep retries in memory. */
        }
    }

    function savePending(id: string) {
        try {
            const key = "preset-pending:" + id;
            if (!pendingId.value) sessionStorage.removeItem(key);
            else
                sessionStorage.setItem(
                    key,
                    JSON.stringify({
                        question: question.value?.key,
                        option: selected.value,
                        id: pendingId.value,
                    }),
                );
        } catch {
            /* Storage can be unavailable. Keep retries in memory. */
        }
    }

    // 答案提交与回执校验
    async function commit() {
        const current = question.value;
        const active = task.value;
        if (feedback.value) return;
        if (!current || !active || !selected.value) return;
        if (pendingId.value && pendingOption.value !== selected.value) throw new Error("请使用原答案重试。");
        pendingOption.value = selected.value;
        pendingId.value ||= createRequestId();
        savePending(active.id);
        const result = await call<CourseFeedback & { attempt_id: string; selected_option_id: string }>(
            "/tasks/" + active.id + "/attempts",
            "POST",
            {
                question_key: current.key,
                selected_option_id: selected.value,
                submission_id: pendingId.value,
            },
        );
        if (
            result.question_key !== current.key ||
            result.selected_option_id !== selected.value ||
            !current.options.some((o) => o.id === result.answer.option_id)
        ) {
            throw new Error("答题结果与题目不匹配，请重试。");
        }
        active.attempts.push(result);
        const done = new Set(active.attempts.map((a) => a.question_key));
        active.next_question_key = active.questions.find((q) => !done.has(q.key))?.key ?? null;
        feedback.value = result;
        selected.value = result.selected_option_id;
        pendingId.value = "";
        savePending(active.id);
        return result;
    }
    function reset(active: PresetTask) {
        task.value = active;
        pendingId.value = "";
        pendingOption.value = "";
        selected.value = "";
        feedback.value = undefined;
        restorePending(active);
    }
    return { task, question, selected, feedback, pendingId, reset, commit };
}
