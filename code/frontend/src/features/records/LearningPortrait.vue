<script setup lang="ts">
    import { ref } from "vue";
    import { NButton } from "naive-ui";
    import type { loadHistoryStats } from "./historyStats";

    const props = defineProps<{ stats: Awaited<ReturnType<typeof loadHistoryStats>> }>();
    const portrait = ref<ReturnType<typeof summarize>>();

    function summarize() {
        const { accuracy, total, correct, subjects } = props.stats;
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
            total,
            correct,
            percent: new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 }).format(
                correct / total,
            ),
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
            <h2>学习画像</h2>
            <NButton size="small" :disabled="!stats.total" @click="portrait = summarize()">
                {{ portrait ? "重新生成画像" : "为我生成画像" }}
            </NButton>
        </header>
        <div v-if="portrait" aria-live="polite">
            <p>
                累计作答 <b>{{ portrait.total }}</b> 次，答对 <b>{{ portrait.correct }}</b> 次，总正确率
                <b>{{ portrait.percent }}</b>。
            </p>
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
        <p v-else-if="!stats.total">完成第一次作答后即可生成学习画像。</p>
    </section>
</template>
<style scoped>
    .portrait {
        grid-column: 1/-1;
        border: 1px solid #d8e5dc;
        border-radius: 14px;
        background: #f7fbf8;
        padding: 16px 20px;
        color: #284638;
    }
    header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
    }
    h2 {
        font-size: 1rem;
        margin: 0;
    }
    p,
    dl {
        font-size: 0.92rem;
        line-height: 1.65;
        margin: 10px 0;
    }
    dl {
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
