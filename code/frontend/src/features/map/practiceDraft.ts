import { ref, type Ref } from "vue";
import { requireMasteryTask, type CourseCall, type PresetTask } from "./course";
import { restoredChoices } from "./masterySheet";
import { ApiError } from "../../api";

export function usePracticeDraft(call: CourseCall, task: Ref<PresetTask>) {
    const choices = ref(restoredChoices(task.value));
    const notice = ref("");
    const recovering = ref(false);
    let writing: Promise<void> | undefined;

    function dirty() {
        return Object.entries(choices.value).some(([key, value]) => task.value.draft_answers?.[key] !== value);
    }
    async function reload() {
        recovering.value = true;
        try {
            task.value = requireMasteryTask(await call<PresetTask>(`/tasks/${task.value.id}`));
            choices.value = restoredChoices(task.value);
        } catch {
            throw new Error("草稿冲突且重读失败，请重新进入知识点。");
        } finally {
            recovering.value = false;
        }
    }
    async function flush() {
        notice.value = "正在保存草稿…";
        try {
            // Coalesce edits made in flight, always using the last acknowledged revision.
            while (dirty()) {
                const answers = { ...choices.value };
                const saved = await call<PresetTask>(`/tasks/${task.value.id}/draft`, "PUT", {
                    answers,
                    revision: task.value.draft_revision ?? 0,
                });
                task.value = requireMasteryTask(saved);
                if (Object.entries(answers).every(([k, v]) => choices.value[k] === v)) break;
            }
            notice.value = "草稿已保存";
        } catch (cause) {
            notice.value = "";
            if (!(cause instanceof ApiError && cause.status === 409)) throw cause;
            await reload();
            throw new Error("草稿已在其他窗口更新，已恢复最新选择，请核对后继续。");
        }
    }
    function save() {
        writing ??= flush().finally(() => {
            writing = undefined;
        });
        return writing;
    }
    function select(key: string, value: string) {
        choices.value[key] = value;
        if (writing) return;
        void save().catch((cause) => {
            notice.value = cause instanceof Error ? cause.message : "草稿未保存，请重试。";
        });
    }
    return { choices, notice, recovering, save, select, reload, dirty, wait: () => writing };
}
