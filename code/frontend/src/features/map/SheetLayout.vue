<script setup lang="ts">
    import { NButton } from "naive-ui";
    import { ChevronLeft, ChevronRight } from "lucide-vue-next";
    import type { CourseFeedback, CourseQuestion } from "./course";

    defineProps<{
        questions: CourseQuestion[];
        index: number;
        disabled: boolean;
        filled: Set<string>;
        feedback?: CourseFeedback;
        submitted?: boolean;
        targets?: string[];
        hint?: string;
        notice?: string;
    }>();
    defineEmits<{ move: [index: number] }>();
</script>
<template>
    <div class="sheet-actions" role="group" aria-label="试卷操作"><slot name="actions" /></div>
    <p v-if="hint" class="tip" role="status">{{ hint }}</p>
    <nav aria-label="本轮题号" class="sheet-index">
        <button
            v-for="(q, i) in questions"
            :key="q.key"
            type="button"
            :aria-current="i === index ? 'step' : undefined"
            :disabled="disabled"
            :aria-label="
                '第 ' +
                (i + 1) +
                ' 题，' +
                (submitted ? (targets?.includes(q.key) ? '可做变式' : '已交') : filled.has(q.key) ? '已答' : '未答')
            "
            :class="{
                selected: i === index,
                filled: filled.has(q.key),
                missed: submitted && targets?.includes(q.key),
            }"
            @click="$emit('move', i)"
        >
            {{ i + 1 }}
        </button>
        <span v-if="notice" role="status" class="save-status">{{ notice }}</span>
    </nav>
    <slot name="before" />
    <div class="question-stage">
        <NButton
            circle
            secondary
            type="primary"
            aria-label="上一题"
            title="上一题"
            :disabled="disabled || index === 0"
            @click="$emit('move', index - 1)"
        >
            <ChevronLeft :size="24" />
        </NButton>
        <div class="question-body">
            <slot />
        </div>
        <NButton
            circle
            secondary
            type="primary"
            aria-label="下一题"
            title="下一题"
            :disabled="disabled || index === questions.length - 1"
            @click="$emit('move', index + 1)"
        >
            <ChevronRight :size="24" />
        </NButton>
    </div>
    <p v-if="feedback" class="feedback">{{ feedback.correct ? "答对了" : "答错了" }} · {{ feedback.explanation }}</p>
</template>
<style scoped>
    .sheet-index {
        display: flex;
        gap: 6px;
        flex-wrap: wrap;
        margin-bottom: 20px;
    }
    .save-status {
        margin-left: auto;
        align-self: center;
        font-size: 14px;
        color: var(--quiet);
    }
    .sheet-index button {
        color: #455b56;
        border: 1px solid #d8e4de;
        background: white;
        min-width: 32px;
        height: 32px;
        border-radius: 9px;
        cursor: pointer;
    }
    .sheet-index .filled {
        background: #e1f1e9;
        color: #23604a;
    }
    .sheet-index .missed {
        background: #fff0d6;
        color: #984700;
    }
    .sheet-index .selected {
        outline: 2px solid #1d785d;
        outline-offset: 1px;
    }
    .sheet-actions {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 10px;
        justify-content: flex-end;
        margin-bottom: 20px;
    }
    :slotted(.sheet-hint) {
        margin-right: auto;
        color: var(--pine);
    }
    .question-stage {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr) auto;
        align-items: center;
        gap: 16px;
        margin-inline: max(-58px, -4vw);
    }
    .question-stage > .n-button {
        width: 42px;
        height: 42px;
    }
    @media (max-width: 700px) {
        .question-stage {
            margin-inline: 0;
            gap: 8px;
        }
        .question-body {
            grid-column: 1 / -1;
            grid-row: 1;
        }
        .question-stage > :last-child {
            grid-column: 3;
        }
    }
    .feedback,
    .tip {
        margin-block: 12px;
        line-height: 1.7;
        background: #f0f6f1;
        padding: 14px;
        border-radius: 10px;
    }
    .tip {
        color: #75521c;
        background: #fcf3e3;
    }
</style>
