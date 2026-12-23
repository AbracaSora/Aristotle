<script setup lang="ts">
    import ClearTutor from "./ClearTutor.vue";
    import AssistantWaiting from "./AssistantWaiting.vue";
    import LegacyQuestionChat from "./LegacyQuestionChat.vue";
    import { legacyTutor } from "./legacyTutor";
    import TutorExcerpt from "./TutorExcerpt.vue";
    import { useTutorChat, type Focus } from "./useTutorChat";
    import PlatformHintAction from "./PlatformHintAction.vue";
    import { platformHint } from "./platformHint";
    import AssistantShortcuts from "./AssistantShortcuts.vue";
    import AnswerMarkdown from "./markdown/AnswerMarkdown.vue";
    import { computed, reactive, inject, onMounted, onBeforeUnmount, ref, watch } from "vue";
    import {
        MessagesSquare,
        Square,
        RotateCcw,
        ArrowUp,
        X,
        BookOpen,
        Lightbulb,
        ListChecks,
        MessageCircleQuestion,
    } from "lucide-vue-next";
    import { NRadioGroup, NRadioButton, NButton, NDrawer, NCheckbox } from "naive-ui";
    import type { CourseCall, CoursePoint } from "../features/map/course";
    const props = defineProps<{ point: CoursePoint; call: CourseCall }>();
    const shortcuts = [
        { label: "解释概念", icon: BookOpen, message: "请用通俗的语言解释这个知识点的核心概念。" },
        { label: "举个例子", icon: Lightbulb, message: "请举一个具体的例子来说明这个知识点。" },
        { label: "梳理要点", icon: ListChecks, message: "请梳理这个知识点的复习要点。" },
        { label: "常见误区", icon: MessageCircleQuestion, message: "这个知识点有哪些常见误区？" },
    ];
    const open = ref(false);
    const focus = ref<Focus | null>(null);
    const log = ref<HTMLElement>();
    const topic = ref("question");
    const legacySlot = inject(legacyTutor, null);
    const legacy = computed(() => (legacySlot?.value?.knowledgeId === props.point.id ? legacySlot.value : undefined));
    const legacyActive = computed(() => !!legacy.value && topic.value === "question");
    watch(legacy, () => {
        open.value = false;
        topic.value = "question";
        focus.value = null;
    });
    const inQuestion = computed(() => !!focus.value && topic.value === "question");
    const hintSlot = inject(platformHint, null);
    const hint = computed(() => {
        const item = hintSlot?.value;
        if (!inQuestion.value || !item) return;
        if (item.round === focus.value?.round_id && item.key === focus.value.question_key) return item;
    });
    const questionChat = reactive(useTutorChat(props.call, props.point.id, focus));
    const pointChat = reactive(useTutorChat(props.call, props.point.id, ref(null)));
    const chat = computed(() => (inQuestion.value ? questionChat : pointChat));
    watch([open, topic], () => {
        for (const session of [pointChat, questionChat]) {
            session.external = false;
            session.confirming = false;
        }
    });
    function openTutor() {
        if (!legacy.value && !focus.value) window.dispatchEvent(new Event("learning-open-question"));
        open.value = true;
    }
    function setQuestion(event: Event) {
        const detail = (event as CustomEvent<Focus | null>).detail;
        if (detail?.question_key !== focus.value?.question_key || detail?.round_id !== focus.value?.round_id)
            questionChat.reset();
        focus.value = detail;
        topic.value = "question";
        open.value = !!detail;
    }
    onMounted(() => window.addEventListener?.("learning-question", setQuestion));
    onBeforeUnmount(() => {
        window.removeEventListener?.("learning-question", setQuestion);
    });
    watch(
        [
            () => chat.value.attempt,
            () => chat.value.pending,
            topic,
            open,
            () => chat.value.confirming,
            () => hint.value?.text,
        ],
        () => {
            if (log.value) log.value.scrollTop = log.value.scrollHeight;
        },
        { flush: "post" },
    );
    function onEnter(event: KeyboardEvent) {
        if (event.isComposing || chat.value.confirming) return;
        event.preventDefault();
        void chat.value.send();
    }
</script>
<template>
    <button class="tutor-open" aria-label="打开学习助手" @click="openTutor">
        <MessagesSquare :size="20" /><span>学习助手</span>
    </button>
    <NDrawer
        v-model:show="open"
        placement="right"
        display-directive="show"
        class="tutor-drawer"
        resizable
        :default-width="410"
        :min-width="360"
        :max-width="820"
        style="max-width: 100vw"
        aria-label="学习助手"
    >
        <section class="tutor">
            <header>
                <NRadioGroup v-if="focus || legacy" size="small" v-model:value="topic" aria-label="学习助手范围">
                    <NRadioButton value="question">本题答疑</NRadioButton>
                    <NRadioButton value="point">知识点</NRadioButton>
                </NRadioGroup>
                <h2 v-else>学习助手</h2>
                <ClearTutor
                    v-if="open && !legacyActive && (chat.turns.length || chat.attempt || chat.draft)"
                    :key="topic"
                    @clear="chat.reset()"
                />
                <NButton quaternary circle aria-label="关闭学习助手" @click="open = false"><X :size="18" /></NButton>
            </header>
            <LegacyQuestionChat
                v-if="legacy"
                v-show="legacyActive"
                :key="JSON.stringify([legacy.taskId, legacy.question.key, !!legacy.feedback])"
                :context="legacy"
                :call="call"
            />
            <div v-if="!legacyActive" :key="inQuestion ? 'question' : 'point'" class="assistant-dialog">
                <div ref="log" role="log" aria-label="学习助手对话" class="messages" tabindex="0">
                    <p class="bubble assistant">
                        {{ inQuestion ? "这道题，想从哪一步开始？" : "关于「" + point.name + "」，你想了解什么？" }}
                    </p>
                    <AssistantShortcuts
                        v-if="!chat.confirming"
                        :items="shortcuts"
                        :disabled="chat.pending"
                        @select="chat.send(shortcuts[$event].message)"
                    />
                    <div v-for="(turn, i) in chat.turns" :key="i" class="reply">
                        <div class="bubble student">{{ turn.question }}</div>
                        <div class="bubble assistant">
                            <p v-if="turn.notice?.blocked" role="status">{{ turn.response }}</p>
                            <AnswerMarkdown v-else :text="turn.response" />
                            <small v-if="turn.notice?.kind === 'redacted'" class="evidence">{{
                                turn.notice.message
                            }}</small>
                            <small v-for="(mode, j) in turn.retrieval" :key="j" class="evidence">{{ mode }}</small>
                            <small class="evidence"
                                >{{ turn.access }}<br />
                                {{ turn.queries.length ? "已查询 " + turn.queries.join(" → ") : "未返回工具查询记录" }}
                            </small>
                            <details v-if="turn.references.length">
                                <summary>参考资料</summary>
                                <div
                                    v-for="(source, k) in turn.references"
                                    :key="source.reference_id || k"
                                    class="source"
                                >
                                    <small>《{{ source.title }}》 · {{ source.location }}</small>
                                    <TutorExcerpt
                                        v-if="open && chat.materials && source.reference_id"
                                        :call="call"
                                        :knowledge-id="point.id"
                                        :reference-id="source.reference_id"
                                    />
                                </div>
                            </details>
                        </div>
                        <div
                            v-if="i === chat.turns.length - 1 && !chat.attempt && !chat.confirming"
                            class="turn-actions"
                        >
                            <NButton
                                v-if="turn.notice?.kind === 'privacy'"
                                size="small"
                                secondary
                                type="primary"
                                @click="chat.regenerate"
                                >隐藏号码后重发</NButton
                            >
                            <NButton
                                v-else-if="!turn.notice?.blocked"
                                size="small"
                                text
                                type="primary"
                                @click="chat.confirming = true"
                            >
                                <template #icon><RotateCcw :size="14" /></template>重新生成
                            </NButton>
                        </div>
                    </div>
                    <div v-if="chat.attempt" class="reply">
                        <div v-if="!chat.attempt.replace" class="bubble student">{{ chat.attempt.message }}</div>
                        <div class="bubble assistant">
                            <AssistantWaiting v-if="chat.pending" :since="chat.started" />
                            <template v-else>
                                <p role="alert">{{ chat.problem }}</p>
                                <small class="evidence">重试会按当前授权重发原问题，可能再次消耗额度。</small>
                            </template>
                        </div>
                        <NButton
                            v-if="!chat.pending"
                            class="turn-actions"
                            text
                            type="primary"
                            size="small"
                            @click="chat.retry()"
                            >重试</NButton
                        >
                    </div>
                    <div v-if="hint?.text" class="bubble assistant platform-result" role="status">
                        <strong><Lightbulb :size="16" />本题提示</strong>
                        <AnswerMarkdown :text="hint.text" />
                    </div>
                </div>
                <form @submit.prevent="!chat.confirming && chat.send()">
                    <p v-if="chat.confirming" class="confirm-note">请核对下方授权。再次发送会消耗一次调用额度。</p>
                    <PlatformHintAction
                        v-if="hint && !hint.text && !chat.confirming"
                        :hint="hint"
                        :pending="chat.pending"
                    />
                    <div class="permissions">
                        <small>勾选后允许查询，实际调用见回答下方。知识点关系不含成绩。</small>
                        <NCheckbox v-model:checked="chat.stats" :disabled="chat.pending"
                            >本次参考这个知识点的学习记录</NCheckbox
                        >
                        <NCheckbox v-model:checked="chat.materials" :disabled="chat.pending"
                            >允许查阅本点及本章已授权解释的个人资料</NCheckbox
                        >
                        <NCheckbox v-if="chat.materials" v-model:checked="chat.external" :disabled="chat.pending"
                            >仅本次允许向外部向量服务发送检索词</NCheckbox
                        >
                    </div>
                    <div v-if="chat.confirming" class="confirm-actions">
                        <NButton size="small" @click="chat.confirming = false">取消</NButton>
                        <NButton size="small" type="primary" @click="chat.regenerate()">确认发送</NButton>
                    </div>
                    <div class="composer">
                        <textarea
                            v-model="chat.draft"
                            rows="1"
                            :placeholder="inQuestion ? '问问这道题…' : '问问这个知识点…'"
                            maxlength="4000"
                            :disabled="chat.pending || chat.confirming"
                            aria-label="向学习助手提问"
                            @keydown.enter.exact="onEnter"
                        />
                        <NButton
                            v-if="chat.pending"
                            circle
                            type="primary"
                            aria-label="停止等待"
                            title="停止等待"
                            @click="chat.stop"
                            ><Square :size="14" fill="currentColor"
                        /></NButton>
                        <NButton
                            v-else
                            type="primary"
                            circle
                            attr-type="submit"
                            aria-label="发送提问"
                            :disabled="chat.confirming || !chat.draft.trim()"
                        >
                            <ArrowUp :size="20" />
                        </NButton>
                    </div>
                </form>
            </div>
        </section>
    </NDrawer>
</template>
<style scoped src="./questionAssistant.css"></style>
<style scoped>
    .platform-result {
        margin-top: 16px;
    }
    .platform-result strong {
        display: flex;
        align-items: center;
        gap: 6px;
        color: #115945;
        margin-bottom: 6px;
    }
    .tutor-open {
        position: fixed;
        right: 22px;
        bottom: 24px;
        border: none;
        border-radius: 24px;
        z-index: 22;
        padding: 13px 18px;
        color: white;
        background: #18684e;
        display: flex;
        gap: 8px;
        align-items: center;
        box-shadow: 0 6px 24px #163f3030;
        cursor: pointer;
    }
    .tutor {
        padding: 22px;
        box-sizing: border-box;
        height: 100%;
        display: flex;
        flex-direction: column;
        gap: 14px;
        color: #203e36;
    }
    .tutor header {
        display: flex;
        align-items: center;
        gap: 12px;
        justify-content: space-between;
    }
    .tutor h2 {
        margin: 0;
    }
    .clear-chat {
        margin-left: auto;
    }
    .turn-actions,
    .source {
        margin-top: 10px;
        font-size: 13px;
    }
    .confirm-note {
        color: #315b4e;
        font-size: 14px;
        margin-bottom: 10px;
    }
    .confirm-actions {
        display: flex;
        justify-content: flex-end;
        gap: 10px;
    }
    .permissions {
        display: grid;
        gap: 6px;
        margin-bottom: 12px;
    }
    .permissions small {
        font-size: 12px;
        color: #46645b;
    }
    .permissions :deep(.n-checkbox__label) {
        font-size: 13px;
        color: #46645b;
    }
    .evidence {
        color: #46645b;
        font-size: 13px;
        margin-top: 8px;
    }
    @media (max-width: 800px) {
        .tutor-open {
            right: 12px;
            bottom: calc(86px + env(safe-area-inset-bottom));
            padding: 12px;
        }
        .tutor-open span {
            display: none;
        }
    }
</style>
<style>
    .tutor-drawer.n-drawer .n-drawer__resize-trigger {
        width: 12px;
        transform: translateX(-50%);
        display: grid;
        place-items: center;
        z-index: 1;
        background: transparent;
    }
    .tutor-drawer .n-drawer__resize-trigger::after {
        content: "";
        width: 4px;
        height: 44px;
        border-radius: 4px;
        background: #abc9be;
    }
    .tutor-drawer .n-drawer__resize-trigger:is(:hover, .n-drawer__resize-trigger--hover)::after {
        background: #14634d;
    }
</style>
