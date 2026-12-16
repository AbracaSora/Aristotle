<script setup lang="ts">
    import { ref } from "vue";
    import { Sparkles } from "lucide-vue-next";
    import { NButton, NCollapseTransition } from "naive-ui";
    import type { loadHistoryStats } from "./historyStats";

    const props = defineProps<{ stats: Awaited<ReturnType<typeof loadHistoryStats>> }>();
    const portrait = ref<ReturnType<typeof summarize>>();

    function summarize() {
        const { accuracy, subjects } = props.stats;
        const practiced = accuracy.filter((a) => a.total > 0);
        const subjectCounts = subjects.filter(([name, count]) => name !== "未归类" && count > 0);
        const largest = Math.max(0, ...subjectCounts.map(([, count]) => count));
        const focus = subjectCounts.filter(([, count]) => count === largest).map(([name]) => name);
        const strongest = practiced.filter((a) => a.rate === Math.max(...practiced.map((v) => v.rate!)));
        const missed = Math.max(0, ...practiced.map((a) => a.total - a.correct));
        const review = practiced.filter((a) => a.total - a.correct === missed).map((a) => a.label);
        const unseen = accuracy.filter((a) => !a.total).map((a) => a.label);
        const next = missed
            ? `回看${review.join("、")}维度的错题，再选一道同类题检验理解。`
            : unseen.length
              ? `可以试一道${unseen[0]}题，拓展练习范围。`
              : "可以尝试新的知识点，继续覆盖不同题型。";
        return {
            generatedAt: new Date().toISOString(),
            focus: focus.length ? focus.join("、") + "（各 " + largest + " 次）" : "暂无科目归属",
            strongest: strongest.map((a) => `${a.label}（${a.correct}/${a.total}）`).join("、"),
            review: missed ? review.join("、") + "（各有 " + missed + " 次错误作答）" : "暂无已记录的错题",
            next,
        };
    }
</script>
<template>
    <section class="portrait" aria-label="学习画像">
        <header>
            <div>
                <span>总正确率</span
                ><strong>{{
                    stats.total
                        ? ((100 * stats.correct) / stats.total).toLocaleString("zh-CN", { maximumFractionDigits: 1 }) +
                          "%"
                        : "—"
                }}</strong>
            </div>
            <div>
                <span>累计作答</span><strong>{{ stats.total }}</strong>
            </div>
            <div>
                <span>答对次数</span><strong>{{ stats.correct }}</strong>
            </div>
            <div>
                <span>答错次数</span><strong>{{ stats.total - stats.correct }}</strong>
            </div>
            <NButton type="primary" secondary :disabled="!stats.total" @click="portrait = summarize()">
                <template #icon><Sparkles :size="17" /></template>
                {{ portrait ? "重新生成画像" : "为我生成画像" }}</NButton
            >
        </header>
        <NCollapseTransition :show="!!portrait">
            <div v-if="portrait" aria-live="polite">
                <dl>
                    <dt>练习最多的科目</dt>
                    <dd>{{ portrait.focus }}</dd>
                    <template v-if="portrait.strongest"
                        ><dt>正确率最高的维度</dt>
                        <dd>{{ portrait.strongest }}</dd></template
                    >
                    <dt>待巩固维度</dt>
                    <dd>{{ portrait.review }}</dd>
                    <dt>下一步练习</dt>
                    <dd>{{ portrait.next }}</dd>
                </dl>
                <small>本页预览 · {{ new Date(portrait.generatedAt).toLocaleString("zh-CN") }} 生成</small>
            </div>
        </NCollapseTransition>
    </section>
</template>
<style scoped>
    .portrait {
        grid-column: 1/-1;
        border: 1px solid #d5e7db;
        border-radius: 18px;
        background: linear-gradient(105deg, #e5f3ea, #f4faf5);
        padding: 22px 28px;
    }
    header {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 18px;
    }
    header div {
        flex: 1;
        min-width: 6em;
        color: var(--quiet);
        font-size: 14px;
    }
    header div + div {
        border-left: 1px solid #cddfd3;
        padding-left: clamp(12px, 3vw, 46px);
    }
    strong {
        display: block;
        color: var(--pine);
        font-size: 30px;
        line-height: 1.3;
        margin-top: 4px;
    }
    dl {
        font-size: 14px;
        line-height: 1.8;
        border-top: 1px solid #cddfd3;
        padding-top: 18px;
        margin: 18px 0 10px;
        display: grid;
        grid-template-columns: max-content 1fr;
        gap: 4px 14px;
    }
    dt,
    small {
        color: #52695c;
    }
    dd {
        margin: 0;
    }
</style>
