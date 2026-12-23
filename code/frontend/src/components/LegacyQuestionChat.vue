<script setup lang="ts">
    import { maskTutorNumbers } from "./tutorPrivacy";
    import { computed, nextTick, onBeforeUnmount, ref } from "vue";
    import { NButton, NCheckbox } from "naive-ui";
    import { ArrowUp, Lightbulb, ListPlus } from "lucide-vue-next";
    import type { CourseCall } from "../features/map/course";
    import { explainLegacy, type LegacyContext } from "./legacyTutor";
    import { pollIntervalMs } from "../modelTasks";
    import type { Job } from "../types";
    import ReplyActions from "./ReplyActions.vue";
    import AssistantWaiting from "./AssistantWaiting.vue";
    import AnswerMarkdown from "./markdown/AnswerMarkdown.vue";
    import AssistantShortcuts from "./AssistantShortcuts.vue";

    const props = defineProps<{ context: LegacyContext; call: CourseCall }>();
    const actions = computed(() => [
        { label: props.context.feedback ? "追问解析" : "获取提示", icon: Lightbulb },
        { label: "出道类似题", icon: ListPlus },
    ]);
    const input = ref<HTMLInputElement>();
    const draft = ref("");
    const allowed = ref(false);
    const busy = ref(false);
    const started = ref(0);
    const log = ref<HTMLElement>();
    const turns = ref<{ message: string; answer: string; sources: { title: string; location: string }[] }[]>([]);
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    onBeforeUnmount(() => {
        controller.abort();
        clearTimeout(timer);
    });
    function scroll() {
        void nextTick(() => {
            if (log.value) log.value.scrollTop = log.value.scrollHeight;
        });
    }
    function fail(reason: unknown) {
        if (signal.aborted) return;
        turns.value[turns.value.length - 1].answer =
            reason instanceof Error ? reason.message : "生成失败，请稍后重试。";
        busy.value = false;
        scroll();
    }
    function display(job: Job) {
        if (signal.aborted) return;
        if (job.status === "queued" || job.status === "running") {
            timer = setTimeout(
                () =>
                    props
                        .call<Job>("/jobs/" + encodeURIComponent(job.id), "GET", undefined, signal)
                        .then(display)
                        .catch(fail),
                pollIntervalMs.explanation,
            );
            return;
        }
        if (job.status !== "succeeded") return fail(new Error(job.result?.error || "生成失败，请稍后重试。"));
        const turn = turns.value[turns.value.length - 1];
        turn.answer = job.result.answer || "暂无足够资料回答这个问题。";
        turn.sources = job.result.sources ?? [];
        busy.value = false;
        scroll();
    }
    async function send(message: string) {
        if (!allowed.value || busy.value || !message.trim()) return;
        started.value = Date.now();
        busy.value = true;
        allowed.value = false;
        if (message === draft.value) draft.value = "";
        turns.value = [...turns.value.slice(-11), { message, answer: "", sources: [] }];
        scroll();
        try {
            display(await explainLegacy(props.call, props.context, message.trim(), signal));
        } catch (error) {
            fail(error);
        }
    }
</script>
<template>
    <div class="assistant-dialog">
        <div class="messages" ref="log" role="log" aria-label="本题答疑">
            <p class="bubble assistant">这道题，想从哪一步开始？</p>
            <AssistantShortcuts :items="actions" :disabled="busy || !allowed" @select="send(actions[$event].label)" />
            <template v-for="(turn, i) in turns" :key="i">
                <div class="bubble student">{{ maskTutorNumbers(turn.message) }}</div>
                <div class="bubble assistant">
                    <AnswerMarkdown v-if="turn.answer" :text="maskTutorNumbers(turn.answer)" />
                    <AssistantWaiting v-else :since="started" />
                    <details v-if="turn.sources.length">
                        <summary>参考资料</summary>
                        <small v-for="(source, j) in turn.sources" :key="j"
                            >[{{ j + 1 }}] {{ source.title }} · {{ source.location }}</small
                        >
                    </details>
                </div>
                <ReplyActions
                    v-if="turn.answer"
                    :answer="maskTutorNumbers(turn.answer)"
                    :editable="i === turns.length - 1 && !busy && !draft"
                    @edit="
                        draft = turn.message;
                        input?.focus();
                    "
                />
            </template>
        </div>
        <form @submit.prevent="send(draft)">
            <NCheckbox v-model:checked="allowed" :disabled="busy"
                >允许本次将题目、提问、相关作答和公共资料发给模型</NCheckbox
            >
            <div class="composer" style="margin-top: 12px">
                <input ref="input" v-model="draft" maxlength="240" aria-label="本题提问" placeholder="问问这道题…" />
                <NButton
                    circle
                    type="primary"
                    attr-type="submit"
                    aria-label="发送提问"
                    :disabled="busy || !allowed || !draft.trim()"
                    ><ArrowUp :size="20"
                /></NButton>
            </div>
            <small class="input-help"
                >Enter 发送<span v-if="draft.length >= 210" role="status">{{ draft.length }} / 240</span></small
            >
        </form>
    </div>
</template>
<style scoped src="./questionAssistant.css"></style>
