<script setup lang="ts">
    import { computed, ref, watch } from "vue";
    import ReviewDisclosure from "../../components/ReviewDisclosure.vue";
    import { NButton, NSpin } from "naive-ui";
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
    const max = computed(() => Math.max(1, ...(stats.value?.subjects.map(([, n]) => n) ?? [])));
</script>
<template>
    <section class="stats" aria-label="全部作答统计">
        <template v-if="stats">
            <LearningPortrait :stats="stats" />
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
                <h2>各科目作答次数</h2>
                <ul class="bars">
                    <li v-for="[label, count] in stats.subjects" :key="label">
                        <span>{{ label }}</span>
                        <div class="track"><i :style="{ width: (100 * count) / max + '%' }" /></div>
                        <b>{{ count }}</b>
                    </li>
                </ul>
            </article>
            <article>
                <h2>科目与章节正确率</h2>
                <ReviewDisclosure
                    v-for="s in stats.subjectAccuracy"
                    :key="s.name"
                    :title="`${s.name} · ${rate(s.correct, s.total)}（${s.correct}/${s.total}）`"
                >
                    <ul>
                        <li v-for="c in s.chapters" :key="c.label">
                            {{ c.label }} <b>{{ rate(c.correct, c.total) }}（{{ c.correct }}/{{ c.total }}）</b>
                        </li>
                    </ul>
                </ReviewDisclosure>
            </article>
            <article>
                <h2>各认知维度正确率</h2>
                <AccuracyRadar :values="stats.accuracy" />
            </article>
        </template>
        <p v-else-if="error" role="alert">作答统计加载失败。<NButton text @click="retry++">重试</NButton></p>
        <p v-else role="status"><NSpin :size="16" /> 正在统计作答记录…</p>
    </section>
</template>
<style scoped>
    .stats {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr));
        gap: 16px;
        margin-bottom: 18px;
    }
    article {
        background: white;
        border: 1px solid #dde8e2;
        border-radius: 14px;
        padding: 18px 20px;
    }
    h2 {
        font-size: 1rem;
        margin: 0 0 16px;
    }
    .distribution {
        display: flex;
        align-items: center;
        gap: 20px;
    }
    .ring {
        width: 112px;
        aspect-ratio: 1;
        flex: none;
        border-radius: 50%;
        display: grid;
        place-items: center;
    }
    .ring div {
        border-radius: 50%;
        background: white;
        width: 75%;
        aspect-ratio: 1;
        display: grid;
        align-content: center;
        text-align: center;
    }
    strong {
        font-size: 1.45rem;
    }
    small {
        color: #586a62;
    }
    ul {
        margin: 0;
        padding: 0;
        list-style: none;
        flex: 1;
    }
    li {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 0.85rem;
        margin: 5px 0;
    }
    li > b {
        margin-left: auto;
        font-variant-numeric: tabular-nums;
    }
    .distribution i {
        width: 9px;
        height: 9px;
        border-radius: 50%;
    }
    .bars li {
        display: grid;
        grid-template-columns: minmax(5em, auto) 1fr 3ch;
        gap: 8px;
        margin: 12px 0;
    }
    .track {
        background: #eff4f1;
        border-radius: 4px;
        overflow: hidden;
    }
    .track i {
        display: block;
        height: 9px;
        background: #37846c;
    }
</style>
