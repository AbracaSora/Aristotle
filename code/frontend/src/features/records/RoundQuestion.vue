<script setup lang="ts">
    import { NButton } from "naive-ui";
    import type { RoundQuestionData } from "./roundTypes";
    defineProps<{ question: RoundQuestionData }>();
    const emit = defineEmits<{ report: [question: RoundQuestionData] }>();
</script>
<template>
    <details class="question">
        <summary>
            {{ question.prompt }} · {{ question.correct ? "答对" : "答错" }} ·
            {{ question.hinted ? "使用提示" : "独立作答" }}
        </summary>
        <p v-for="option in question.options" :key="option.id">{{ option.id }}. {{ option.text }}</p>
        <p>
            所选：{{ question.selected_option_id || question.selected_text || "未记录" }} · 正确答案：{{
                question.answer?.option_id || "未记录"
            }}
        </p>
        <p>{{ question.explanation }}</p>
        <NButton size="small" @click="emit('report', question)">反馈题目</NButton>
        <div v-for="(variant, i) in question.variants" :key="i">
            <p>第 {{ i + 1 }} 次变式</p>
            <RoundQuestion :question="variant" @report="emit('report', $event)" />
        </div>
    </details>
</template>
<style scoped>
    .question {
        margin: 12px 0;
        padding: 16px;
        background: #f5f8f6;
        border-radius: 12px;
    }
    summary {
        cursor: pointer;
        white-space: pre-wrap;
    }
    p {
        white-space: pre-wrap;
    }
</style>
