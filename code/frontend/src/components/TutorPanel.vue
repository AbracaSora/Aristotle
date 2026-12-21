<script setup lang="ts">
    import { onMounted, onBeforeUnmount, ref, nextTick, watch } from "vue";
    import { MessagesSquare, ArrowUp, X } from "lucide-vue-next";
    import { NButton, NDrawer, NInput, NAlert, NCheckbox } from "naive-ui";
    import type { CourseCall, CoursePoint } from "../features/map/course";
    const props = defineProps<{ point: CoursePoint; call: CourseCall }>();
    type Focus = { round_id: string; question_key: string };
    type Reference = { title: string; location: string };
    type Reply = { answer: string; tool_trace?: string[]; references?: Reference[] };
    type Turn = { question: string; response: string; queries: string[]; references: Reference[] };
    const toolTitles: Record<string, string> = {
        knowledge_graph: "知识点关系",
        learning_statistics: "认知维度统计",
        learning_timeline: "作答时序",
        learning_progress: "学习进度",
        search_materials: "个人资料",
    };
    const open = ref(false),
        pending = ref(false),
        draft = ref(""),
        problem = ref(""),
        stats = ref(false),
        materials = ref(false);
    const focus = ref<Focus | null>(null),
        log = ref<HTMLElement>(),
        turns = ref<Turn[]>([]);
    let ticket = 0;
    let contextStart = 0;
    watch([stats, materials], ([s, m], [oldStats, oldMaterials]) => {
        if ((oldStats && !s) || (oldMaterials && !m)) contextStart = turns.value.length;
    });
    function reset() {
        ticket++;
        turns.value = [];
        pending.value = false;
        draft.value = "";
        problem.value = "";
        stats.value = false;
        materials.value = false;
        contextStart = 0;
    }
    function setQuestion(event: Event) {
        const detail = (event as CustomEvent<Focus | null>).detail;
        if (detail?.question_key !== focus.value?.question_key || detail?.round_id !== focus.value?.round_id) reset();
        focus.value = detail;
        open.value = !!detail;
    }
    onMounted(() => window.addEventListener?.("learning-question", setQuestion));
    onBeforeUnmount(() => {
        ticket++;
        window.removeEventListener?.("learning-question", setQuestion);
    });
    async function send() {
        const message = draft.value.trim();
        if (!message || pending.value) return;
        const current = ++ticket;
        pending.value = true;
        problem.value = "";
        try {
            const reply = await props.call<Reply>("/learning-assistant", "POST", {
                message,
                knowledge_id: props.point.id,
                ...focus.value,
                include_statistics: stats.value,
                include_materials: materials.value,
                exchanges: turns.value
                    .slice(contextStart)
                    .slice(-8)
                    .map(({ question, response }) => ({ question, response })),
            });
            if (current !== ticket) return;
            const references = reply.references ?? [];
            const queries = (reply.tool_trace ?? []).map((id) => toolTitles[id]).filter(Boolean);
            turns.value.push({ question: message, response: reply.answer, queries, references });
            // A previous source could have been revoked. Never replay its generated text.
            if (references.length) contextStart = turns.value.length;
            draft.value = "";
            await nextTick();
            if (log.value) log.value.scrollTop = log.value.scrollHeight;
        } catch (e) {
            if (current === ticket) problem.value = e instanceof Error ? e.message : "答疑失败，请重试。";
        } finally {
            if (current === ticket) pending.value = false;
        }
    }
</script>
<template>
    <button class="tutor-open" aria-label="打开学习助手" @click="open = true">
        <MessagesSquare :size="20" /><span>学习助手</span>
    </button>
    <NDrawer v-model:show="open" placement="right" :width="'min(410px,100vw)'" aria-label="学习助手">
        <section class="tutor">
            <header>
                <h2>{{ focus ? "本题答疑" : "学习助手" }}</h2>
                <NButton quaternary circle aria-label="关闭学习助手" @click="open = false"><X :size="18" /></NButton>
            </header>
            <p class="context">{{ point.name }}</p>
            <div ref="log" role="log" class="tutor-log">
                <p v-if="!turns.length">
                    可以问我概念、解题思路，或让我举个例子。聊天中的练习不计分，换题后会清空对话。
                </p>
                <template v-for="(turn, i) in turns" :key="i">
                    <p class="mine">{{ turn.question }}</p>
                    <p>{{ turn.response }}</p>
                    <div v-if="turn.queries.length" class="evidence">
                        <span>已查询 {{ turn.queries.join(" → ") }}</span>
                        <div v-for="(source, k) in turn.references" :key="k">
                            《{{ source.title }}》 · {{ source.location }}
                        </div>
                    </div>
                </template>
                <p v-if="pending" role="status">正在回答…</p>
            </div>
            <NAlert v-if="problem" type="warning">{{ problem }}</NAlert>
            <NCheckbox v-model:checked="stats" :disabled="pending">本次参考这个知识点的学习记录</NCheckbox>
            <NCheckbox v-model:checked="materials" :disabled="pending"
                >允许查阅本点及本章已授权解释的个人资料</NCheckbox
            >
            <form @submit.prevent="send">
                <NInput
                    v-model:value="draft"
                    type="textarea"
                    placeholder="输入你的问题"
                    :maxlength="4000"
                    :disabled="pending"
                    :autosize="{ minRows: 2, maxRows: 6 }"
                    aria-label="向学习助手提问"
                />
                <NButton
                    type="primary"
                    circle
                    attr-type="submit"
                    aria-label="发送提问"
                    :loading="pending"
                    :disabled="!draft.trim()"
                    ><ArrowUp :size="18"
                /></NButton>
            </form>
            <NButton
                v-if="focus || turns.length"
                text
                @click="
                    reset();
                    focus = null;
                "
                >清空对话，回到知识点</NButton
            >
        </section>
    </NDrawer>
</template>
<style scoped>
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
    .tutor header,
    .tutor form {
        display: flex;
        align-items: center;
        gap: 12px;
        justify-content: space-between;
    }
    .tutor h2,
    .context {
        margin: 0;
    }
    .context {
        font-weight: 600;
        color: #207358;
    }
    .tutor-log {
        min-height: 0;
        flex: 1;
        overflow: auto;
        white-space: pre-wrap;
        overflow-wrap: anywhere;
        font-size: 15px;
        line-height: 1.8;
    }
    .evidence {
        color: #46645b;
        font-size: 13px;
        line-height: 1.5;
        border-left: 2px solid #8bbaaa;
        padding-left: 10px;
        margin: -4px 0 16px;
        overflow-wrap: anywhere;
    }
    .mine {
        margin-left: 12%;
        background: #ebf6f0;
        border-radius: 14px;
        padding: 12px 16px;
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
