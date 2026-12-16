<script setup lang="ts">
    import { computed, ref, watch } from "vue";
    import { ChevronDown } from "lucide-vue-next";
    import { NButton, NSpin, NCollapseTransition } from "naive-ui";
    import LearningPortrait from "./LearningPortrait.vue";
    import AccuracyRadar from "./AccuracyRadar.vue";
    import { loadHistoryStats } from "./historyStats";
    import type { HistoryPage } from "../../types";
    import type { CourseCall } from "../map/course";

    const props = defineProps<{ history: HistoryPage; call: CourseCall }>();
    const retry = ref(0);
    const stats = ref<Awaited<ReturnType<typeof loadHistoryStats>>>();
    const error = ref(false);
    const colors = ["#236754", "#4e81ab", "#d89b51", "#8977ac", "#ae6271", "#769366", "#858b88"];

    watch(
        () => [props.history.total, props.history.items[0]?.id, retry.value],
        async (_, __, invalidate) => {
            let active = true;
            invalidate(() => {
                active = false;
            });
            stats.value = undefined;
            error.value = false;
            try {
                const result = await loadHistoryStats(props.history, props.call, () => active);
                if (active) stats.value = result;
            } catch {
                if (active) error.value = true;
            }
        },
        { immediate: true },
    );

    function rate(correct: number, total: number) {
        return total ? ((100 * correct) / total).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) + "%" : "未作答";
    }

    const ring = computed(() => {
        if (!stats.value?.total) return "#e7eeeb";
        let end = 0;
        const segments = stats.value.levels.map(([, count], i) => {
            const start = end;
            end += (100 * count) / stats.value!.total;
            return `${colors[i]} ${start}% ${end}%`;
        });
        return `conic-gradient(${segments.join(",")})`;
    });
    const expanded = ref<string>();
    const max = computed(() => Math.max(1, ...(stats.value?.subjectAccuracy.map((s) => s.total) ?? [])));
</script>
<template>
    <section class="analysis" aria-label="全部作答统计">
        <template v-if="stats">
            <LearningPortrait :stats="stats" />
            <template v-if="stats.total">
                <article>
                    <h2>认知标签分布</h2>
                    <div class="distribution">
                        <div class="ring" :style="{ background: ring }">
                            <div>
                                <strong>{{ stats.total }}</strong><small>作答次数</small>
                            </div>
                        </div>
                        <ul>
                            <li v-for="([label, count], i) in stats.levels" :key="label">
                                <i :style="{ background: colors[i] }" />{{ label }}<b>{{ count }}</b>
                            </li>
                        </ul>
                    </div>
                </article>
                <article>
                    <h2>各认知维度正确率</h2>
                    <div class="radar"><AccuracyRadar :values="stats.accuracy" /></div>
                </article>
                <article class="subject-breakdown">
                    <h2>科目与章节正确率</h2>
                    <div class="columns labels">
                        <span>科目</span><span>作答次数</span><span>答对 / 作答</span><span>正确率</span>
                    </div>
                    <div v-for="s in stats.subjectAccuracy" :key="s.name">
                        <button
                            class="columns"
                            :aria-expanded="expanded === s.name"
                            @click="expanded = expanded === s.name ? undefined : s.name"
                        >
                            <span><ChevronDown :size="16" />{{ s.name }}</span>
                            <span class="track"><i :style="{ width: (100 * s.total) / max + '%' }" /></span>
                            <span>{{ s.correct }} / {{ s.total }}</span>
                            <b>{{ rate(s.correct, s.total) }}</b>
                        </button>
                        <NCollapseTransition :show="expanded === s.name">
                            <div class="chapters">
                                <div v-for="c in s.chapters" :key="c.label" class="columns">
                                    <span>{{ c.label }}</span><span>{{ c.correct }} / {{ c.total }}</span
                                    ><span>{{ rate(c.correct, c.total) }}</span>
                                </div>
                            </div>
                        </NCollapseTransition>
                    </div>
                </article>
            </template>
        </template>
        <p v-else-if="error" role="alert">作答统计加载失败。<NButton text @click="retry++">重试</NButton></p>
        <p v-else role="status"><NSpin :size="16" /> 正在统计作答记录…</p>
    </section>
</template>
<style scoped>
    .analysis {
        display: grid;
        grid-template-columns: 2fr 3fr;
        gap: 18px;
        margin-bottom: 32px;
        font-variant-numeric: tabular-nums;
    }
    article {
        background: white;
        border: 1px solid var(--edge);
        border-radius: 18px;
        padding: 22px 26px;
        min-width: 0;
    }
    h2 {
        font-size: 18px;
    }
    .distribution,
    .radar {
        display: flex;
        align-items: center;
        gap: clamp(18px, 3vw, 42px);
        margin-top: 16px;
        min-height: 212px;
    }
    .radar :deep(svg) {
        width: 43%;
        max-width: 232px;
    }
    .radar :deep(table) {
        width: auto;
        flex: 1;
    }
    .ring {
        width: 44%;
        max-width: 164px;
        aspect-ratio: 1;
        border-radius: 50%;
        display: grid;
        place-items: center;
    }
    .ring div {
        border-radius: 50%;
        background: white;
        width: 78%;
        aspect-ratio: 1;
        display: grid;
        align-content: center;
        text-align: center;
    }
    strong {
        font-size: 28px;
        line-height: 1.2;
    }
    small,
    .labels {
        color: var(--quiet);
    }
    ul {
        margin: 0;
        padding: 0;
        flex: 1;
    }
    li {
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 14px;
        line-height: 34px;
    }
    li b {
        margin-left: auto;
    }
    .distribution i {
        width: 10px;
        height: 10px;
        border-radius: 50%;
    }
    .subject-breakdown,
    .analysis > p {
        grid-column: 1/-1;
    }
    .columns {
        display: grid;
        grid-template-columns: minmax(9em, 1fr) 2fr 1fr 1fr;
        align-items: center;
        gap: 16px;
        text-align: right;
        padding: 10px 12px;
        font-size: 14px;
    }
    .columns span:first-child {
        display: flex;
        align-items: center;
        gap: 8px;
        text-align: left;
        overflow-wrap: anywhere;
    }
    .labels {
        margin-top: 10px;
        font-size: 13px;
    }
    .labels span:nth-child(2) {
        text-align: left;
    }
    button {
        background: transparent;
        border: none;
        border-top: 1px solid var(--edge);
        width: 100%;
        color: inherit;
        font: inherit;
    }
    button:hover,
    button[aria-expanded="true"] {
        background: var(--mist);
    }
    button[aria-expanded="false"] svg {
        transform: rotate(-90deg);
    }
    .track {
        background: #eff4f1;
        border-radius: 6px;
        overflow: hidden;
    }
    .track i {
        display: block;
        height: 8px;
        background: #37846c;
        border-radius: 6px;
    }
    .chapters {
        background: var(--paper);
        color: var(--quiet);
    }
    .chapters span:first-child {
        grid-column: span 2;
        padding-left: 24px;
    }
    @media (max-width: 1040px) {
        .analysis {
            grid-template-columns: minmax(0, 1fr);
        }
    }
    @media (max-width: 600px) {
        .radar {
            flex-direction: column;
        }
        .radar :deep(table) {
            width: 100%;
        }
        .columns {
            grid-template-columns: 1fr 5em 5em;
            gap: 4px;
            padding-inline: 0;
        }
        .track,
        .labels span:nth-child(2) {
            display: none;
        }
        .chapters span:first-child {
            grid-column: auto;
        }
    }
</style>
