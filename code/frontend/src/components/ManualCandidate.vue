<script setup lang="ts">
    import { ref } from "vue";
    import { NButton, NInput, NInputNumber, NSelect } from "naive-ui";
    import { levelLabels, type Level } from "../types";
    import type { CourseCall } from "../features/map/course";

    const props = defineProps<{
        question: { key: string; question_id: string; version: number };
        call: CourseCall;
        disabled: boolean;
    }>();
    const emit = defineEmits<{ saved: [] }>();
    const level = ref<Level | null>(null);
    const confidence = ref<number | null>(null);
    const rationale = ref("");
    const saving = ref(false);
    const message = ref("");
    const levels = Object.entries(levelLabels).map(([value, label]) => ({ value, label }));

    async function submit() {
        if (props.disabled || saving.value || !level.value || confidence.value === null || !rationale.value.trim())
            return;
        saving.value = true;
        try {
            const q = props.question;
            const receipt = await props.call<{ notice: string }>(
                `/admin/questions/${encodeURIComponent(q.key)}/candidates`,
                "POST",
                {
                    question_id: q.question_id,
                    question_version: q.version,
                    primary_level: level.value,
                    confidence: confidence.value,
                    rationale: rationale.value.trim(),
                },
            );
            message.value = receipt.notice;
            rationale.value = "";
            emit("saved");
        } catch (error) {
            message.value = error instanceof Error ? error.message : "提交失败，请重试。";
        } finally {
            saving.value = false;
        }
    }
</script>

<template>
    <details>
        <summary>手动录入候选标签</summary>
        <fieldset :disabled="disabled || saving">
            <NSelect v-model:value="level" aria-label="候选认知层级" placeholder="选择认知层级" :options="levels" />
            <NInputNumber
                v-model:value="confidence"
                aria-label="置信度"
                placeholder="置信度（0 至 1）"
                :min="0"
                :max="1"
                :step="0.1"
            />
            <NInput v-model:value="rationale" aria-label="标注理由" placeholder="标注理由" :maxlength="3000" />
            <NButton
                :disabled="disabled || saving || !level || confidence === null || !rationale.trim()"
                @click="submit"
                >提交候选审核</NButton
            >
        </fieldset>
        <p role="status">{{ message }}</p>
    </details>
</template>
