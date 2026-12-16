<script setup lang="ts">
    import { sourceLocation } from "../sourceLocation";
    import { computed, onBeforeUnmount, ref, watch } from "vue";
    import { encouragement } from "./encouragement";
    import { NButton, NDrawer, NSpin } from "naive-ui";
    import {
        Bot,
        X,
        Lightbulb,
        MessagesSquare,
        ArrowUp,
        BookOpen,
        ListPlus,
        MessageCircleQuestion,
    } from "lucide-vue-next";
    import type { Job } from "../types";
    import type { CourseCall } from "../features/map/course";

    const props = defineProps<{
        knowledgeId: string;
        stem: string;
        options: string[];
        call: CourseCall;
        chosen?: string;
        inline?: boolean;
        triggerLabel?: string;
        correct?: boolean;
        explanation?: string;
        attemptId?: string;
    }>();

    // 助手面板与对话记录
    const open = ref(false);
    const mobile = ref(false);
    const greeting = ref("");
    const draft = ref("");
    const messages = ref<HTMLElement>();
    type Source = { id: string; title: string; location: string };
    const turns = ref<{ question: string; answer: string; sources: Source[] }[]>([]);

    function openDialog() {
        if (!action.value) greeting.value = encouragement(props.correct, greeting.value);
        mobile.value = window.matchMedia("(max-width: 650px)").matches;
        open.value = true;
    }

    // 请求状态与来源引用
    const busy = ref(false);
    const response = ref("");
    const error = ref("");
    const action = ref("");
    const citations = ref<Source[]>([]);

    const conversation = computed(() => {
        const latest = { question: action.value, answer: response.value, sources: citations.value };
        return action.value ? [...turns.value, latest] : turns.value;
    });

    function scrollToLatest() {
        const log = messages.value;
        if (log) log.scrollTop = log.scrollHeight;
    }

    watch([conversation, busy, error], scrollToLatest, { flush: "post" });

    // 异步任务轮询
    let active = true;
    let timer: ReturnType<typeof setTimeout>;

    onBeforeUnmount(() => {
        active = false;
        clearTimeout(timer);
    });

    function display(job: Job, count = 0) {
        if (!active) return;
        if (job.status === "queued" || job.status === "running") {
            if (count >= 120) {
                fail("等待超时，请稍后重试。");
                return;
            }
            timer = setTimeout(async () => {
                try {
                    display(await props.call<Job>("/jobs/" + job.id), count + 1);
                } catch (e) {
                    fail(e);
                }
            }, 1000);
            return;
        }
        busy.value = false;
        if (job.status !== "succeeded") {
            fail(job.result.error || "生成失败，请重试。");
            return;
        }
        response.value = job.result.answer || "当前资料不足，请尝试其他题目。";
        citations.value = job.result.sources ?? [];
    }

    function fail(e: unknown) {
        if (!active) return;
        busy.value = false;
        error.value = e instanceof Error ? e.message : String(e);
    }

    // 快捷操作与提问内容
    type TutorAction = "hint" | "explain" | "similar" | "chat";

    const shortcuts = computed(() => {
        const followups =
            props.correct === undefined
                ? ["解释题意", "回顾相关概念"]
                : props.correct
                  ? ["换种解法", "拓展相关知识"]
                  : ["分析我的错误", "举个例子"];
        const answered = props.explanation !== undefined;
        return [
            { kind: answered ? "explain" : "hint", label: answered ? "解释本题" : "给我提示", icon: Lightbulb },
            { kind: "chat", label: followups[0], icon: MessageCircleQuestion },
            { kind: "chat", label: followups[1], icon: BookOpen },
            { kind: "similar", label: "出道类似题", icon: ListPlus },
        ] as const;
    });

    function tutorQuery(kind: TutorAction) {
        const prompts = {
            hint: "请用一个启发性问题提示解题的第一步，不要透露答案、正确选项或最终结论。",
            similar: "请用一道新的选择题举例说明同一解题方法。更换情境或数据，给出题干和选项，暂不展示答案。",
            chat:
                (props.explanation ? "结合题目回答学生追问。" : "只给思考线索，不透露选项、答案或最终结论。") +
                "学生提问：" +
                action.value,
            explain: "请解释本题的解题思路。",
        };
        const context = [prompts[kind], "原题：" + props.stem, props.options.join("；")];
        if (kind === "chat" && props.explanation) {
            if (props.chosen) context.push("学生选择：" + props.chosen);
            context.push("判题解析：" + props.explanation);
        }
        if (kind === "chat" && turns.value.length)
            context.push("上一轮：" + turns.value[turns.value.length - 1].answer);
        return Array.from(context.join("\n")).slice(0, 500).join("");
    }

    function archiveAnswer() {
        if (response.value) {
            if (turns.value.length >= 12) turns.value.shift();
            turns.value.push({ question: action.value, answer: response.value, sources: citations.value });
        }
    }

    // 发起提问
    async function ask(kind: TutorAction, preset?: string) {
        const question = preset ?? draft.value.trim();
        if (busy.value || !question) return;
        archiveAnswer();
        action.value = question;
        if (!preset) draft.value = "";
        response.value = "";
        error.value = "";
        citations.value = [];
        if (kind === "explain" && props.explanation) {
            response.value = props.explanation;
            return;
        }
        busy.value = true;
        try {
            const sources = await props.call<{
                items: { id: string; external_processing_allowed: boolean; source_type: string }[];
            }>("/retrieval/sources?knowledge_id=" + encodeURIComponent(props.knowledgeId));
            if (!active) return;
            const keys = sources.items
                .filter((s) => s.source_type === "public" && s.external_processing_allowed)
                .slice(0, 3)
                .map((s) => s.id);
            if (!keys.length) throw new Error("本知识点暂无可用于生成的公共资料。");
            const query = tutorQuery(kind);
            const job = await props.call<Job>("/explanations", "POST", {
                knowledge_id: props.knowledgeId,
                source_keys: keys,
                allow_external: true,
                query,
                ...(kind === "explain" && props.attemptId ? { attempt_id: props.attemptId } : {}),
            });
            display(job);
        } catch (e) {
            fail(e);
        }
    }
</script>
<template>
    <NButton
        :text="!!triggerLabel"
        :class="triggerLabel ? 'practice-help' : inline ? 'soft mentor' : 'assistant-toggle'"
        :aria-label="triggerLabel ? triggerLabel + '，打开本题助手' : '打开本题助手'"
        aria-haspopup="dialog"
        @click="openDialog"
    >
        <Bot v-if="!triggerLabel" :size="20" />
        <Lightbulb v-else-if="correct === undefined" :size="19" />
        <MessagesSquare v-else :size="19" />
        <span v-if="inline">{{ triggerLabel ?? (explanation === undefined ? "提示与提问" : "讲解与加练") }}</span>
    </NButton>
    <NDrawer
        v-model:show="open"
        :placement="mobile ? 'bottom' : 'right'"
        aria-label="本题助手"
        :width="mobile ? undefined : 'min(410px,95vw)'"
        height="79dvh"
        @after-enter="scrollToLatest"
    >
        <div class="assistant-dialog">
            <header>
                <strong>本题助手</strong>
                <NButton quaternary circle aria-label="关闭本题助手" @click="open = false"><X :size="18" /></NButton>
            </header>
            <div ref="messages" role="log" aria-label="本题对话" class="messages" tabindex="0">
                <p class="bubble tutor">{{ greeting }}</p>
                <div v-for="(turn, i) in conversation" :key="i" class="reply">
                    <div class="bubble student">{{ turn.question }}</div>
                    <div class="bubble tutor">
                        <p v-if="turn.answer">{{ turn.answer }}</p>
                        <p v-else-if="busy"><NSpin :size="14" /> 正在思考…</p>
                        <p v-else role="alert">{{ error }}</p>
                        <details v-if="turn.sources.length">
                            <summary>参考资料</summary>
                            <small v-for="s in turn.sources" :key="s.id">{{
                                [s.title, sourceLocation(s.location)].filter(Boolean).join(" · ")
                            }}</small>
                        </details>
                    </div>
                </div>
            </div>
            <form @submit.prevent="ask('chat')">
                <div class="shortcuts" role="group" aria-label="快捷提问">
                    <button
                        v-for="item in shortcuts"
                        :key="item.label"
                        type="button"
                        :disabled="busy"
                        @click="ask(item.kind, item.label)"
                    >
                        <component :is="item.icon" :size="16" aria-hidden="true" />
                        {{ item.label }}
                    </button>
                </div>
                <div class="composer">
                    <input v-model="draft" aria-label="自由提问" placeholder="问问这道题…" maxlength="220" />
                    <NButton
                        attr-type="submit"
                        type="primary"
                        circle
                        aria-label="发送"
                        :disabled="busy || !draft.trim()"
                        ><ArrowUp :size="20"
                    /></NButton>
                </div>
            </form>
        </div>
    </NDrawer>
</template>
<style scoped>
    .assistant-toggle {
        position: fixed;
        z-index: 12;
        right: 16px;
        bottom: max(20px, env(safe-area-inset-bottom));
        display: grid;
        place-items: center;
        width: 44px;
        height: 44px;
        border: 1px solid #b8d0c4;
        border-radius: 50%;
        background: #236853;
        color: white;
        box-shadow: 0 3px 12px #193f3529;
        cursor: pointer;
    }
</style>
<style scoped src="./questionAssistant.css"></style>
