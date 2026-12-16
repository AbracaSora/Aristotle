<script setup lang="ts">
    import { ref } from "vue";
    import { NEmpty, NButton, NCollapseTransition } from "naive-ui";
    import { Check, X, ChevronDown, ChevronUp } from "lucide-vue-next";
    import { levelLabels, type HistoryPage } from "../../types";

    defineProps<{ history: HistoryPage; busy: boolean }>();
    const emit = defineEmits<{ report: [key: string]; more: [] }>();

    const expanded = ref<string>();
    const reporting = ref<string>();

    const timestamp = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" });
</script>
<template>
    <NEmpty v-if="!history.items.length" description="完成第一道题后，记录会出现在这里" class="empty" />
    <section v-else class="attempts">
        <article v-for="a in history.items" :key="a.id" class="history-row">
            <button
                class="attempt"
                :aria-label="'查看本次作答 ' + (a.correct ? '回答正确 ' : '需要巩固 ') + a.prompt"
                :aria-expanded="expanded === a.id"
                @click="expanded = expanded === a.id ? undefined : a.id"
            >
                <span class="result" :class="{ miss: !a.correct }" :title="a.correct ? '回答正确' : '需要巩固'">
                    <component :is="a.correct ? Check : X" :size="16" />
                </span>
                <span class="prompt">{{ a.prompt || "题干暂不可用" }}</span>
                <small v-if="a.content_status === 'retired'">已停用</small>
                <component :is="expanded === a.id ? ChevronUp : ChevronDown" :size="18" />
            </button>
            <NCollapseTransition :show="expanded === a.id">
                <div class="review">
                    <small
                        >{{ timestamp.format(a.created_at * 1000) }} · {{ levelLabels[a.level] || "未标注"
                        }}{{ a.content_status === "retired" ? " · 仅供回顾" : "" }}</small
                    >
                    <p v-if="a.retirement_reason">停用原因：{{ a.retirement_reason }}</p>
                    <p>你的选项：{{ a.selected }}</p>
                    <p>正确答案：{{ a.answer }}</p>
                    <p>{{ a.explanation }}</p>
                    <NButton
                        text
                        size="small"
                        @click="
                            reporting = a.id;
                            emit('report', a.question_key);
                        "
                        >报告答案 / 解析 / 标签问题</NButton
                    >
                    <slot v-if="reporting === a.id" name="report" />
                </div>
            </NCollapseTransition>
        </article>
        <NButton v-if="history.items.length < history.total" block secondary :loading="busy" @click="emit('more')"
            >加载更多记录</NButton
        >
    </section>
</template>
<style scoped>
    .attempts {
        margin: 14px 0 24px;
        background: white;
        border: 1px solid var(--edge);
        border-radius: 18px;
        overflow: hidden;
    }
    .history-row + .history-row {
        border-top: 1px solid var(--edge);
    }
    .attempt {
        display: flex;
        align-items: center;
        gap: 12px;
        text-align: left;
        width: 100%;
        background: transparent;
        border: none;
        color: var(--ink);
        padding: 14px 20px;
        font: inherit;
        outline-offset: -4px;
    }
    .attempt:hover,
    .attempt[aria-expanded="true"] {
        background: #f4faf6;
    }
    .result {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex: 0 0 24px;
        height: 24px;
        border-radius: 50%;
        background: var(--mist);
        color: var(--pine);
    }
    .miss {
        color: #935717;
        background: #fff1dd;
    }
    .prompt {
        flex: 1;
        min-width: 0;
        overflow-wrap: anywhere;
    }
    .attempt[aria-expanded="false"] .prompt {
        white-space: nowrap;
        text-overflow: ellipsis;
        overflow: hidden;
    }
    .attempt > svg {
        flex: none;
        color: var(--quiet);
    }
    .review {
        padding: 12px 24px 20px 56px;
        font-size: 14px;
        line-height: 1.9;
        overflow-wrap: anywhere;
    }
    .review .n-button {
        margin-top: 12px;
        color: var(--quiet);
    }
</style>
