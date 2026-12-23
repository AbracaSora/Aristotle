<script setup lang="ts">
    import { computed } from "vue";
    import AnswerMarkdown from "../../components/markdown/AnswerMarkdown.vue";
    import { citations, jobError, type Job } from "./materials";
    import MaterialCitations from "./MaterialCitations.vue";
    const props = defineProps<{ job?: Job; noMatches?: boolean }>();
    defineEmits<{ revise: [] }>();
    const result = computed(() => {
        const value = props.job?.result;
        return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
    });
    const failure = computed(() => {
        if (!props.job) return "当前记录已不可用，请重新查找来源。";
        const reason = jobError(props.job);
        if (typeof reason === "string") return reason;
        if (reason && typeof reason === "object" && "message" in reason) return String(reason.message);
        return props.job.status === "cancelled" ? "问答已取消。" : "未能生成回答，请重新确认来源。";
    });
</script>
<template>
    <section class="mat-stack" aria-label="本次回答" aria-live="polite">
        <AnswerMarkdown v-if="noMatches" text="没有找到相关资料。试试换个关键词，或调整检索范围。" />
        <div v-else-if="job && ['queued', 'running'].includes(job.status)" class="thinking" role="status">
            {{ job.status === "queued" ? "问题已提交，正在排队…" : "正在根据所选资料生成回答…" }}
        </div>
        <template v-else-if="job?.status === 'succeeded' && typeof result.answer === 'string'">
            <AnswerMarkdown :text="result.answer" />
            <span v-if="result.insufficient_evidence" class="mat-hint">资料依据不足</span>
            <MaterialCitations :labels="citations(result)" :result="result" />
        </template>
        <template v-else>
            <p role="alert">{{ failure }}</p>
            <button type="button" class="mat-link" @click="$emit('revise')">重新编辑问题</button>
        </template>
    </section>
</template>
