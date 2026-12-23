<script setup lang="ts">
    import { maskTutorNumbers } from "./tutorPrivacy";
    import ClearTutor from "./ClearTutor.vue";
    import AssistantWaiting from "./AssistantWaiting.vue";
    import LegacyQuestionChat from "./LegacyQuestionChat.vue";
    import { legacyTutor } from "./legacyTutor";
    import TutorSources from "./TutorSources.vue";
    import ReplyActions from "./ReplyActions.vue";
    import { useTutorChat, type Focus, type Turn } from "./useTutorChat";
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
    const props = defineProps<{ point: CoursePoint; call: CourseCall; history: Map<string, Turn[]> }>();
    const shortcuts = [
        { label: "解释概念", icon: BookOpen, message: "请用通俗的语言解释这个知识点的核心概念。" },
        { label: "举个例子", icon: Lightbulb, message: "请举一个具体的例子来说明这个知识点。" },
        { label: "梳理要点", icon: ListChecks, message: "请梳理这个知识点的复习要点。" },
        { label: "常见误区", icon: MessageCircleQuestion, message: "这个知识点有哪些常见误区？" },
    ];
    const open = ref(false);
    const focus = ref<Focus | null>(null);
    const input = ref<HTMLTextAreaElement>();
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
    const pointChat = reactive(useTutorChat(props.call, props.point.id, ref(null), props.history));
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
    function canEdit(turn: Turn, index: number) {
        const { turns, attempt, confirming, draft } = chat.value;
        if (attempt || confirming || draft) return false;
        return index === turns.length - 1 && !turn.hidden && !turn.notice?.blocked;
    }
    function edit(question: string) {
        chat.value.draft = question;
        input.value?.focus();
    }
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
                        v-if="!chat.confirming && !chat.pending && !chat.turns.length"
                        :items="shortcuts"
                        :disabled="chat.pending"
                        @select="chat.send(shortcuts[$event].message)"
                    />
                    <div v-for="(turn, i) in chat.turns" :key="i" class="reply">
                        <div class="bubble student">{{ maskTutorNumbers(turn.question) }}</div>
                        <div class="bubble assistant">
                            <p v-if="turn.notice?.blocked" role="status">{{ turn.response }}</p>
                            <AnswerMarkdown v-else :text="turn.response" />
                            <small v-if="turn.notice?.kind === 'redacted'" class="evidence">{{
                                turn.notice.message
                            }}</small>
                            <TutorSources
                                v-if="!turn.notice?.blocked"
                                :turn="turn"
                                :allowed="open && chat.materials"
                                :call="call"
                                :knowledge-id="point.id"
                            />
                        </div>
                        <ReplyActions :answer="turn.response" :editable="canEdit(turn, i)" @edit="edit(turn.question)">
                            <template v-if="i === chat.turns.length - 1 && !chat.attempt && !chat.confirming">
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
                            </template>
                        </ReplyActions>
                    </div>
                    <div v-if="chat.attempt" class="reply">
                        <div v-if="!chat.attempt.replace" class="bubble student">
                            {{ maskTutorNumbers(chat.attempt.message) }}
                        </div>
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
                    <p v-if="chat.confirming" class="confirm-note">
                        请核对「参考资料」中的授权。再次发送会消耗一次调用额度。
                    </p>
                    <PlatformHintAction
                        v-if="hint && !hint.text && !chat.confirming"
                        :hint="hint"
                        :pending="chat.pending"
                    />
                    <details class="permissions" :key="Number(chat.pending)">
                        <summary>
                            参考资料<span v-if="chat.stats || chat.materials">
                                · {{ Number(chat.stats) + Number(chat.materials) }}</span
                            >
                        </summary>
                        <div>
                            <NCheckbox
                                v-model:checked="chat.stats"
                                :disabled="chat.pending"
                                title="本次参考这个知识点的学习记录"
                                >学习记录</NCheckbox
                            >
                            <NCheckbox
                                v-model:checked="chat.materials"
                                :disabled="chat.pending"
                                title="允许查阅本点及本章已授权解释的个人资料"
                                >已授权的个人资料</NCheckbox
                            >
                            <NCheckbox v-if="chat.materials" v-model:checked="chat.external" :disabled="chat.pending"
                                >仅本次允许向外部向量服务发送检索词</NCheckbox
                            >
                        </div>
                    </details>
                    <div v-if="chat.confirming" class="confirm-actions">
                        <NButton size="small" @click="chat.confirming = false">取消</NButton>
                        <NButton size="small" type="primary" @click="chat.regenerate()">确认发送</NButton>
                    </div>
                    <div class="composer">
                        <textarea
                            ref="input"
                            aria-describedby="tutor-keys"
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
                    <small id="tutor-keys" class="input-help"
                        ><span>Enter 发送 · Shift+Enter 换行</span>
                        <span>AI 回答仅供参考</span>
                        <span v-if="chat.draft.length >= 3600" role="status"
                            >{{ chat.draft.length }} / 4000</span
                        ></small
                    >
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
    .clear-chat {
        margin-left: auto;
    }
    .turn-actions {
        margin-top: 10px;
        font-size: 14px;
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
        margin-bottom: 10px;
        font-size: 14px;
        color: #115945;
    }
    .permissions summary {
        width: fit-content;
        cursor: pointer;
        line-height: 28px;
    }
    .permissions > div {
        display: grid;
        gap: 6px;
        padding-top: 6px;
    }
    .input-help {
        flex-wrap: wrap;
        gap: 4px 8px;
        font-size: 12px;
        color: #63756e;
    }
    .permissions :deep(.n-checkbox__label) {
        font-size: 14px;
        color: #46645b;
    }
    .evidence {
        color: #46645b;
        font-size: 14px;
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
