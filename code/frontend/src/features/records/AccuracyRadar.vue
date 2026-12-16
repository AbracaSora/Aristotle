<script setup lang="ts">
    import { computed } from "vue";

    const props = defineProps<{ values: { label: string; correct: number; total: number; rate: number | null }[] }>();

    function point(index: number, radius: number) {
        const angle = (index * 2 * Math.PI) / props.values.length - Math.PI / 2;
        return { x: 120 + radius * Math.cos(angle), y: 105 + radius * Math.sin(angle) };
    }

    function ring(radius: number) {
        return props.values
            .map((_, i) => {
                const p = point(i, radius);
                return p.x + "," + p.y;
            })
            .join(" ");
    }

    const axes = computed(() =>
        props.values.map((v, i) => ({
            ...v,
            end: point(i, 74),
            text: point(i, 95),
            dot: v.rate === null ? null : point(i, v.rate * 74),
        })),
    );
    const outline = computed(() =>
        axes.value.every((a) => a.dot) ? axes.value.map((a) => a.dot!.x + "," + a.dot!.y).join(" ") : "",
    );
    const segments = computed(() =>
        axes.value.flatMap((axis, i) => {
            const next = axes.value[(i + 1) % axes.value.length];
            return axis.dot && next.dot ? [{ from: axis.dot, to: next.dot }] : [];
        }),
    );
</script>

<template>
    <svg viewBox="0 0 240 212" role="img" aria-label="认知维度正确率雷达图，中心为 0%，外圈为 100%">
        <polygon v-for="r in [18.5, 37, 55.5, 74]" :key="r" :points="ring(r)" class="grid" />
        <line v-for="a in axes" :key="a.label" x1="120" y1="105" :x2="a.end.x" :y2="a.end.y" class="grid" />
        <polygon v-if="outline" :points="outline" class="area" />
        <line
            v-for="(s, i) in segments"
            :key="i"
            :x1="s.from.x"
            :y1="s.from.y"
            :x2="s.to.x"
            :y2="s.to.y"
            class="edge"
        />
        <g v-for="a in axes" :key="a.label">
            <circle v-if="a.dot" :cx="a.dot.x" :cy="a.dot.y" r="3.5" />
            <text :x="a.text.x" :y="a.text.y">{{ a.label }}</text>
        </g>
    </svg>
    <table>
        <thead>
            <tr>
                <th>维度</th>
                <th>答对 / 作答</th>
                <th>正确率</th>
            </tr>
        </thead>
        <tbody>
            <tr v-for="v in values" :key="v.label">
                <th scope="row">{{ v.label }}</th>
                <td>{{ v.correct }} / {{ v.total }}</td>
                <td>
                    {{
                        v.rate === null
                            ? "未作答"
                            : (v.rate * 100).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) + "%"
                    }}
                </td>
            </tr>
        </tbody>
    </table>
</template>

<style scoped>
    svg {
        display: block;
        width: min(100%, 240px);
        margin: 0 auto;
    }
    .grid {
        stroke: #d5e3dc;
        fill: none;
    }
    .area {
        fill: #38876c22;
    }
    .edge {
        stroke: #37846c;
        stroke-width: 2;
    }
    circle {
        fill: #236754;
    }
    text {
        text-anchor: middle;
        dominant-baseline: middle;
        fill: #415a4d;
        font-size: 12px;
    }
    table {
        width: 100%;
        border-collapse: collapse;
        font-size: 0.85rem;
        font-variant-numeric: tabular-nums;
    }
    th,
    td {
        padding: 3px 0;
        text-align: right;
    }
    th:first-child {
        text-align: left;
    }
    thead {
        color: #52675a;
        border-bottom: 1px solid #dde8e2;
    }
    tbody th {
        font-weight: 400;
    }
</style>
