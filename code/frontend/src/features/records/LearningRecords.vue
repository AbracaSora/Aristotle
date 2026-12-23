<script setup lang="ts">
    import { computed, onMounted, onUnmounted, ref } from "vue";
    import { NButton, NAlert, NTag } from "naive-ui";
    import { RefreshCw } from "lucide-vue-next";
    import { createRequestId } from "../../requestId";
    import { ApiError } from "../../api";
    import { pollIntervalMs, reportFailure } from "../../modelTasks";
    import { sourceLabel, reportReader } from "./roundPresentation";
    import type { CourseCall } from "../map/course";
    import RoundQuestion from "./RoundQuestion.vue";
    import type { Round, RoundQuestionData } from "./roundTypes";
    const props = defineProps<{ call: CourseCall }>();
    const emit = defineEmits<{
        report: [value: { round: Round; question: RoundQuestionData }];
        counts: [value: { total: number; attempt_count: number }];
    }>();
    const rows = ref<Round[]>([]),
        total = ref(0),
        attempts = ref(0),
        offset = ref(0);
    const error = ref(""),
        busy = ref(false),
        details = ref<Record<string, Round>>({});
    const expanded = ref(""),
        detailError = ref("");
    const report = ref<{ report: string; generated_at: number; data_cutoff: number } | null>(null);
    const reportError = ref(""),
        generating = ref(false),
        loadingReport = ref(true);
    const reportAction = computed(() => {
        if (generating.value) return "生成中…";
        if (pendingJob.value) return "继续查询报告";
        if (report.value) return "更新报告";
        return "生成报告";
    });
    function reportTime(seconds: number) {
        return new Date(seconds * 1000).toLocaleString("zh-CN", {
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            hour12: false,
        });
    }
    let active = true,
        sequence = 0,
        timer: ReturnType<typeof setTimeout> | undefined;
    let requestId = "";
    const pendingJob = ref("");
    function message(e: unknown) {
        return e instanceof Error ? e.message : "请求失败，请重试";
    }
    async function load(page = offset.value) {
        const token = ++sequence;
        busy.value = true;
        error.value = "";
        try {
            const data = await props.call<{ items: Round[]; total: number; attempt_count: number }>(
                `/learning-records?offset=${page}&limit=20`,
            );
            if (!active || token !== sequence) return;
            rows.value = data.items;
            total.value = data.total;
            attempts.value = data.attempt_count;
            offset.value = page;
            emit("counts", { total: data.total, attempt_count: data.attempt_count });
        } catch (e) {
            if (active && token === sequence) error.value = message(e);
        } finally {
            if (active && token === sequence) busy.value = false;
        }
    }
    async function expand(row: Round) {
        expanded.value = row.id;
        detailError.value = "";
        if (details.value[row.id]) return;
        try {
            const data = await props.call<Round>("/learning-records/" + encodeURIComponent(row.id));
            if (active) details.value[row.id] = data;
        } catch (e) {
            if (active) detailError.value = message(e);
        }
    }
    const reading = reportReader();
    async function readReport() {
        const isLatest = reading();
        loadingReport.value = true;
        try {
            const data = await props.call<{ report: typeof report.value; pending_job?: { id: string } }>(
                "/me/learning-report",
            );
            if (!active || !isLatest()) return;
            report.value = data.report;
            reportError.value = "";
            if (data.pending_job && !generating.value) {
                generating.value = true;
                await poll(data.pending_job.id);
            }
        } catch (e) {
            if (active && isLatest()) reportError.value = message(e);
        } finally {
            if (active && isLatest()) loadingReport.value = false;
        }
    }
    async function poll(id: string) {
        pendingJob.value = id;
        try {
            const job = await props.call<{ status: string; error_code?: string }>(
                "/me/learning-report/jobs/" + encodeURIComponent(id),
            );
            if (!active) return;
            if (job.status === "queued" || job.status === "running") {
                timer = setTimeout(() => void poll(id), pollIntervalMs.report);
                return;
            }
            pendingJob.value = "";
            requestId = "";
            if (job.status === "succeeded") await readReport();
            else reportError.value = reportFailure(job.error_code);
            generating.value = false;
        } catch (e) {
            if (!active) return;
            generating.value = false;
            if (e instanceof ApiError && [403, 404].includes(e.status)) {
                pendingJob.value = "";
                requestId = "";
                reportError.value = message(e);
            } else reportError.value = "暂时无法读取任务状态。可继续查询，无需重新生成。";
        }
    }
    async function generate() {
        if (generating.value || loadingReport.value) return;
        generating.value = true;
        reportError.value = "";
        reading();
        if (pendingJob.value) return poll(pendingJob.value);
        requestId ||= createRequestId();
        try {
            const job = await props.call<{ id: string }>("/me/learning-report", "POST", { request_id: requestId });
            if (active) await poll(job.id);
        } catch (e) {
            if (active) {
                generating.value = false;
                reportError.value = message(e);
            }
        }
    }
    onMounted(() => {
        void load();
        void readReport();
    });
    onUnmounted(() => {
        active = false;
        sequence++;
        clearTimeout(timer);
    });
</script>
<template>
    <div class="round-records">
        <section class="report-panel" aria-labelledby="report-heading">
            <header class="report-header">
                <div class="report-summary">
                    <h2 id="report-heading">整体学习报告</h2>
                    <small v-if="report" class="report-times">
                        <span>生成于 {{ reportTime(report.generated_at) }}</span>
                        <span>数据截至 {{ reportTime(report.data_cutoff) }}</span>
                    </small>
                    <small v-else-if="!reportError" role="status">{{
                        loadingReport ? "正在读取报告…" : generating ? "正在分析学习记录…" : "暂无已生成报告"
                    }}</small>
                </div>
                <NButton
                    type="primary"
                    :loading="generating"
                    :disabled="generating || loadingReport"
                    @click="generate"
                    >{{ reportAction }}</NButton
                >
            </header>
            <NAlert v-if="reportError" type="error" role="alert">
                <div class="report-retry">
                    <span>{{ reportError }}</span>
                    <NButton
                        v-if="!pendingJob"
                        text
                        :loading="loadingReport"
                        :disabled="loadingReport"
                        @click="readReport"
                    >
                        <template #icon><RefreshCw :size="15" /></template>
                        重新读取已有报告
                    </NButton>
                </div>
            </NAlert>
            <p v-if="report" class="report-text">{{ report.report }}</p>
        </section>
        <slot name="statistics" />
        <section class="round-panel">
            <h2 id="rounds-heading" tabindex="-1">分轮学习记录</h2>
            <p>共 {{ total }} 轮 · {{ attempts }} 次实际作答（含变式）</p>
            <NAlert v-if="error" type="error">{{ error }} <NButton @click="load()">重试</NButton></NAlert>
            <p v-if="busy">加载中…</p>
            <template v-if="!busy && !error">
                <slot v-if="!total" name="legacy"><p>暂无分轮记录</p></slot>
                <article v-for="row in rows" :key="row.id">
                    <button
                        class="round-toggle"
                        :aria-expanded="expanded === row.id"
                        @click="expanded === row.id ? (expanded = '') : expand(row)"
                    >
                        <strong
                            >{{ row.knowledge_name }} · {{ sourceLabel(row.source) }} · {{ row.correct }}/{{
                                row.total
                            }}
                            · {{ new Date(row.submitted_at * 1000).toLocaleString("zh-CN") }}</strong
                        ><span>{{ expanded === row.id ? "收起" : "查看题目" }}</span>
                    </button>
                    <div class="round-result">
                        <NTag
                            v-if="row.source === 'final_test'"
                            round
                            :bordered="false"
                            size="small"
                            :type="row.passed === true ? 'success' : row.passed === false ? 'warning' : 'default'"
                        >
                            {{ row.passed === true ? "已掌握" : row.passed === false ? "本卷未通过" : "暂无结果" }}
                        </NTag>
                        <span v-else-if="row.source === 'personal_practice'">已提交 {{ row.total }} 题</span>
                        <template v-else>
                            <span>独立答对 {{ row.corrections.independent_correct }}/{{ row.total }}</span>
                            <span v-if="row.corrections.required"
                                >已订正 {{ row.corrections.corrected }}/{{ row.corrections.required }}</span
                            >
                            <span v-if="row.corrections.optional_hint_total"
                                >提示补证 {{ row.corrections.hint_supplemented }}/{{
                                    row.corrections.optional_hint_total
                                }}</span
                            >
                        </template>
                    </div>
                    <div v-if="expanded === row.id">
                        <NAlert v-if="detailError" type="error"
                            >{{ detailError }} <NButton @click="expand(row)">重试详情</NButton></NAlert
                        >
                        <p v-else-if="!details[row.id]">正在读取题目…</p>
                        <RoundQuestion
                            v-for="q in details[row.id]?.questions || []"
                            :key="q.question_key"
                            :question="q"
                            @report="emit('report', { round: row, question: $event })"
                        />
                    </div>
                </article>
            </template>
            <NButton :disabled="busy || offset === 0" @click="load(offset - 20)">上一页</NButton>
            <NButton :disabled="busy || offset + 20 >= total" @click="load(offset + 20)">下一页</NButton>
        </section>
    </div>
</template>
<style scoped>
    .round-result {
        display: flex;
        flex-wrap: wrap;
        gap: 6px 18px;
        margin-top: 8px;
        font-size: 14px;
        color: #48655c;
        font-variant-numeric: tabular-nums;
    }
    .round-toggle {
        display: flex;
        justify-content: space-between;
        gap: 12px;
        border: 0;
        background: transparent;
        color: var(--ink);
        text-align: left;
        width: 100%;
        cursor: pointer;
        padding: 0;
    }
    .round-toggle strong {
        min-width: 0;
        overflow-wrap: anywhere;
    }
    .round-toggle span {
        flex-shrink: 0;
        color: var(--pine);
    }
    .report-panel,
    .round-panel {
        background: white;
        border: 1px solid var(--edge);
        border-radius: 18px;
        padding: 20px;
        min-width: 0;
        overflow-wrap: anywhere;
    }
    .round-records {
        display: grid;
        gap: 20px;
    }
    article {
        padding: 18px 0;
        border-bottom: 1px solid #e7eeeb;
    }
    .report-panel {
        display: grid;
        grid-template-columns: minmax(0, 1fr);
        gap: 16px;
        container-type: inline-size;
    }
    .report-header,
    .report-retry {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 12px 20px;
    }
    .report-summary {
        display: grid;
        gap: 4px;
    }
    .report-summary h2 {
        font-size: 21px;
        line-height: 1.4;
    }
    .report-times {
        display: flex;
        flex-wrap: wrap;
        gap: 2px 16px;
        font-variant-numeric: tabular-nums;
    }
    .report-retry .n-button {
        color: var(--pine);
        min-height: 24px;
    }
    .report-text {
        border-top: 1px solid var(--edge);
        padding-top: 16px;
        white-space: pre-wrap;
        line-height: 1.8;
        font-size: 16px;
    }
    @container (max-width: 560px) {
        .report-header {
            display: grid;
            grid-template-columns: 1fr auto;
            gap: 4px 8px;
        }
        .report-summary {
            display: contents;
        }
        .report-summary small {
            grid-row: 2;
            grid-column: 1 / -1;
        }
        .report-summary h2 {
            font-size: 18px;
            line-height: 34px;
        }
        .report-times {
            flex-direction: column;
        }
        .report-retry {
            gap: 8px;
        }
    }
</style>
