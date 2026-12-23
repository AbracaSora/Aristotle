<script setup lang="ts">
    import { computed, ref, watch } from "vue";
    import { ChartNoAxesCombined } from "lucide-vue-next";
    import { NButton, NSkeleton } from "naive-ui";
    import { levelLabels, type Level } from "../../types";
    import type { CourseCall } from "./course";

    interface Dimension {
        level: Level;
        correct: number;
        total: number;
        accuracy: number | null;
        weak: boolean;
    }
    interface Portrait {
        knowledge_id: string;
        threshold: number;
        dimensions: Dimension[];
    }
    const props = defineProps<{ knowledgeId: string; call: CourseCall }>();
    const data = ref<Portrait>();
    const failed = ref(false);
    const revision = ref(0);
    watch(
        [() => props.knowledgeId, revision],
        async ([id], _, cleanup) => {
            const controller = new AbortController();
            cleanup(() => controller.abort());
            data.value = undefined;
            failed.value = false;
            try {
                const result = await props.call<Portrait>(
                    "/knowledge-points/" + encodeURIComponent(id) + "/portrait",
                    "GET",
                    undefined,
                    controller.signal,
                );
                if (controller.signal.aborted) return;
                if (result.knowledge_id !== id || result.dimensions.length !== 4) throw new Error("画像数据不完整");
                data.value = result;
            } catch {
                if (!controller.signal.aborted) failed.value = true;
            }
        },
        { immediate: true },
    );
    const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
    const axes = [
        [0, -1],
        [1, 0],
        [0, 1],
        [-1, 0],
    ] as const;
    const rows = computed(() =>
        (data.value?.dimensions ?? []).map((item, i) => {
            const [x, y] = axes[i];
            const radius = 70 * (item.accuracy ?? 0);
            return { ...item, label: levelLabels[item.level], x: x * radius, y: y * radius, lx: x * 94, ly: y * 89 };
        }),
    );
    const measured = computed(() => rows.value.filter((r) => r.accuracy !== null));
    function diamond(r: number) {
        return axes.map(([x, y]) => [x * r, y * r].join(",")).join(" ");
    }
</script>

<template>
    <section aria-label="知识点画像" class="point-portrait">
        <div class="portrait-heading">
            <h2><ChartNoAxesCombined :size="19" />知识点画像</h2>
            <span v-if="data && measured.length">加权正确率 · 达标线 {{ percent.format(data.threshold) }}</span>
        </div>
        <div v-if="failed" role="alert">
            画像暂时无法加载，仍可开始练习。 <NButton text type="primary" @click="revision++">重试</NButton>
        </div>
        <NSkeleton v-else-if="!data" text :repeat="2" />
        <div v-else-if="!measured.length">完成练习后，可查看记忆、理解、应用和分析四个维度的表现。</div>
        <div v-else class="overview">
            <svg viewBox="-120 -104 240 208" aria-hidden="true">
                <polygon v-for="r in [70, 52.5, 35, 17.5]" :key="r" :points="diamond(r)" fill="none" stroke="#d6e3dc" />
                <path d="M-70 0H70 M0 -70V70" stroke="#d6e3dc" />
                <polygon :points="diamond(70 * data.threshold)" stroke="#648978" stroke-dasharray="3 3" fill="none" />
                <polygon
                    v-if="measured.length === 4"
                    :points="rows.map((r) => r.x + ',' + r.y).join(' ')"
                    fill="#20806429"
                    stroke="#197457"
                    stroke-width="2"
                    stroke-linejoin="round"
                />
                <circle
                    v-for="r in measured"
                    :key="r.level"
                    :cx="r.x"
                    :cy="r.y"
                    r="4"
                    stroke="white"
                    :fill="r.weak ? '#b86a20' : '#197457'"
                />
                <text
                    v-for="r in rows"
                    :key="r.level"
                    :x="r.lx"
                    :y="r.ly"
                    text-anchor="middle"
                    dominant-baseline="central"
                    font-size="14"
                    fill="currentColor"
                >
                    {{ r.label }}
                </text>
            </svg>
            <div>
                <div class="metric legend">
                    <span>维度</span><span>答对 / 作答</span><span>加权正确率</span><span>状态</span>
                </div>
                <div class="metric" v-for="r in rows" :key="r.level">
                    <strong>{{ r.label }}</strong><span>{{ r.correct }} / {{ r.total }}</span>
                    <b>{{ r.accuracy === null ? "—" : percent.format(r.accuracy) }}</b>
                    <span v-if="r.accuracy === null">未作答</span>
                    <span v-else :class="r.weak ? 'weak' : 'met'">{{ r.weak ? "需加强" : "达标" }}</span>
                </div>
            </div>
        </div>
        <small v-if="measured.length">近期作答权重更高，变式和使用平台提示后答对的题目权重较低。</small>
    </section>
</template>
<style scoped>
    .point-portrait {
        margin-top: 26px;
        padding-top: 22px;
        border-top: 1px solid var(--edge);
        color: var(--quiet);
    }
    .portrait-heading,
    h2 {
        display: flex;
        align-items: center;
        gap: 9px;
    }
    .portrait-heading {
        justify-content: space-between;
        margin-bottom: 12px;
        font-size: 14px;
        flex-wrap: wrap;
    }
    h2 {
        font-size: 18px;
        color: var(--pine);
    }
    .overview {
        display: grid;
        grid-template-columns: 34% 1fr;
        align-items: center;
        gap: 5%;
    }
    .overview > svg {
        width: 100%;
        max-width: 245px;
        justify-self: center;
    }
    .metric {
        display: grid;
        grid-template-columns: 1fr 1.4fr 1.4fr 1fr;
        text-align: right;
        align-items: center;
        min-height: 42px;
        font-size: 15px;
        font-variant-numeric: tabular-nums;
    }
    .metric + .metric {
        border-top: 1px solid var(--edge);
    }
    .metric > :first-child {
        text-align: left;
    }
    .legend,
    small {
        font-size: 13px;
    }
    .legend {
        min-height: 32px;
    }
    strong,
    b {
        color: var(--ink);
        font-size: 16px;
    }
    .met,
    .weak {
        justify-self: end;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 13px;
        color: var(--pine);
        background: var(--mist);
    }
    .weak {
        color: #92490d;
        background: #fcf0db;
    }
    small {
        display: block;
        margin-top: 12px;
    }
    @media (max-width: 820px) {
        .overview {
            grid-template-columns: 1fr;
            gap: 8px;
        }
    }
</style>
