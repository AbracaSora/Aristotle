<script setup lang="ts">
    import { ref } from "vue";
    import { NAlert, NButton, NCheckbox, NInput, NSelect } from "naive-ui";
    import { levelLabels, type Level } from "../types";

    const props = defineProps<{
        candidate: {
            id: string;
            question_key: string;
            needs_attention: boolean;
            provider: string;
            rule_version: string;
            candidate: {
                primary_level: Level;
                question_version: number;
                rationale: string;
                confidence: number;
                ambiguity_note: string;
            };
        };
        question?: { prompt: string; answer: string; explanation: string; options: string[] };
        busy: boolean;
    }>();
    const emit = defineEmits<{
        review: [
            body: {
                decision: "approve" | "reject";
                reason: string;
                final_level: Level | null;
                content_verified: boolean;
            },
        ];
    }>();
    const finalLevel = ref(props.candidate.candidate.primary_level);
    const reason = ref("");
    const verified = ref(false);
    const levels = Object.entries(levelLabels).map(([value, label]) => ({ value, label }));

    function submit(decision: "approve" | "reject") {
        emit("review", {
            decision,
            reason: reason.value.trim(),
            final_level: decision === "approve" ? finalLevel.value : null,
            content_verified: verified.value,
        });
    }
</script>
<template>
    <article class="source-chunk" :aria-label="candidate.question_key">
        <h3>{{ candidate.question_key }} · 候选标签：{{ levelLabels[candidate.candidate.primary_level] }}</h3>
        <NAlert v-if="candidate.needs_attention" type="warning">重点复核：低置信度或存在歧义</NAlert>
        <p v-if="question">{{ question.prompt }}</p>
        <ol v-if="question">
            <li v-for="option in question.options" :key="option">{{ option }}</li>
        </ol>
        <p v-if="question">标准答案：{{ question.answer }}<br />解析：{{ question.explanation }}</p>
        <p>
            {{ candidate.candidate.rationale }} · 置信度 {{ candidate.candidate.confidence }}<br />{{
                candidate.candidate.ambiguity_note
            }}
        </p>
        <p class="muted">
            {{ candidate.provider }} · {{ candidate.rule_version }} · 题目 v{{ candidate.candidate.question_version }}
        </p>
        <label class="field">最终认知活动<NSelect v-model:value="finalLevel" :options="levels" /></label>
        <label class="field">审核理由<NInput v-model:value="reason" type="textarea" /></label>
        <NCheckbox v-model:checked="verified">已核验本题题干、选项、答案和解析</NCheckbox>
        <div class="actions">
            <NButton
                type="primary"
                :disabled="busy || !question || !verified || !reason.trim()"
                @click="submit('approve')"
            >
                {{ finalLevel === candidate.candidate.primary_level ? "采纳候选并发布" : "按修改后的标签发布" }}
            </NButton>
            <NButton :disabled="busy || !reason.trim()" @click="submit('reject')">驳回候选</NButton>
        </div>
    </article>
</template>
