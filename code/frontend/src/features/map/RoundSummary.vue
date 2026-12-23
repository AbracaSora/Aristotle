<script setup lang="ts">
    import { computed } from "vue";
    import { NButton, NProgress, NNumberAnimation } from "naive-ui";
    import { RotateCcw, UnlockKeyhole } from "lucide-vue-next";
    import type { PresetTask } from "./course";

    const props = defineProps<{
        task: PresetTask;
        busy: boolean;
        unlocked?: string[];
        syncing?: boolean;
    }>();
    defineEmits<{ retry: [] }>();

    const correct = computed(() => props.task.attempts.filter((answer) => answer.correct).length);
    const incorrect = computed(() => props.task.attempts.length - correct.value);
    const percentage = computed(() => Math.round((100 * correct.value) / props.task.questions.length));
    const reduceMotion =
        typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
</script>
<template>
    <section class="round-summary">
        <header>
            <h2>本轮练习已完成</h2>
            <NButton text class="retry-round" :disabled="busy" @click="$emit('retry')">
                <RotateCcw :size="16" />重新练习
            </NButton>
        </header>
        <div class="score-block">
            <NProgress
                type="circle"
                :percentage="percentage"
                :stroke-width="5"
                color="#208064"
                rail-color="#e5efe9"
                :processing="false"
                aria-label="本轮正确率"
            >
                <div class="round-score">
                    <strong
                        ><span v-if="reduceMotion">{{ percentage }}</span
                        ><NNumberAnimation v-else :to="percentage" :duration="450" />%</strong
                    >
                    <span>正确率</span>
                </div>
            </NProgress>
            <p class="round-counts">答对 {{ correct }} 题　·　待复习 {{ incorrect }} 题</p>
            <p class="progress-note">正确率按本轮答对题数计算。完成练习后，需通过最终小测才计入已掌握。</p>
            <p v-if="!syncing && unlocked?.length" class="new-unlocks">
                <UnlockKeyhole :size="16" /> 新解锁 · {{ unlocked.join("、") }}
            </p>
            <slot />
        </div>
    </section>
</template>

<style scoped>
    .progress-note {
        margin: 0;
        color: #46645b;
        font-size: 14px;
        text-align: center;
    }
    .round-score strong {
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
    }
    .round-summary .score-block {
        gap: 14px;
        padding: 18px 0 0;
    }
    .round-summary .round-score strong {
        font-size: 34px;
    }
    .round-summary .score-block .n-progress {
        width: 144px;
    }
</style>
