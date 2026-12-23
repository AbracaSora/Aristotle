<script setup lang="ts">
    import { computed, ref, watch } from "vue";
    import { NDrawer, NDrawerContent, NEmpty } from "naive-ui";
    import { Ellipsis, ChevronRight, FileText, MessagesSquare, ChevronDown, X } from "lucide-vue-next";
    import AnswerMarkdown from "../../components/markdown/AnswerMarkdown.vue";
    import MaterialCitations from "./MaterialCitations.vue";
    import { statusLabels, jobStatus, type Catalog, type Material, type Job } from "./materials";
    import { recordRows } from "./materialRecords";

    const props = defineProps<{ jobs: Job[]; materials: Material[]; catalog: Catalog; busy: boolean }>();
    const emit = defineEmits<{ resume: [id: string] }>();
    const kind = ref("");
    const status = ref("");
    const selected = ref("");
    const rows = computed(() =>
        recordRows(props.jobs, {
            titles: new Map(props.materials.map((m) => [m.id, m.title])),
            catalog: props.catalog,
        }),
    );
    const filtered = computed(() =>
        rows.value.filter(
            (row) =>
                (!kind.value || (row.question ? "qa" : "material") === kind.value) &&
                (!status.value || row.status === status.value),
        ),
    );
    const current = computed(() => rows.value.find((row) => row.job.id === selected.value));
    watch(current, (row) => {
        if (!row) selected.value = "";
    });
    function reset() {
        kind.value = "";
        status.value = "";
    }
    function shortDate(date: Date) {
        return date.toLocaleDateString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit" });
    }
    function fullTime(time?: number) {
        return time == null ? "—" : new Date(time * 1000).toLocaleString("zh-CN", { hour12: false });
    }
</script>
<template>
    <section class="records">
        <div class="mat-row heading-row">
            <h2>
                处理记录<span class="mat-count">{{ filtered.length }}</span>
            </h2>
            <div class="filters">
                <label
                    ><select v-model="kind" aria-label="任务类型">
                        <option value="">全部类型</option>
                        <option value="material">资料处理</option>
                        <option value="qa">资料问答</option></select
                    ><ChevronDown :size="15" aria-hidden="true"
                /></label>
                <label
                    ><select v-model="status" aria-label="任务状态">
                        <option value="">全部状态</option>
                        <option v-for="(name, key) in statusLabels" :key="key" :value="key">{{ name }}</option></select
                    ><ChevronDown :size="15" aria-hidden="true"
                /></label>
            </div>
        </div>
        <NEmpty
            v-if="!filtered.length"
            class="empty"
            :description="busy ? '正在读取记录…' : kind || status ? '没有符合条件的记录' : '暂无处理记录'"
        >
            <template #extra><button v-if="kind || status" class="mat-link" @click="reset">清除筛选</button></template>
        </NEmpty>
        <template v-else>
            <div class="line labels" aria-hidden="true">
                <span>任务</span><span>处理结果</span><span>状态</span><span>时间</span>
            </div>
            <ul>
                <li v-for="row in filtered" :key="row.job.id">
                    <button
                        type="button"
                        class="line task"
                        :aria-haspopup="row.resume ? undefined : 'dialog'"
                        :title="row.resume ? '返回这轮问答' : '查看任务详情'"
                        @click="row.resume ? emit('resume', row.job.id) : (selected = row.job.id)"
                    >
                        <span class="identity">
                            <component :is="row.question ? MessagesSquare : FileText" :size="20" aria-hidden="true" />
                            <span class="name"
                                ><strong :title="row.title">{{ row.title }}</strong>
                                <small v-if="row.title !== row.kind">{{ row.kind }}</small></span
                            >
                        </span>
                        <span class="outcome">
                            <span>{{ row.summary }}</span>
                            <small v-if="row.hint" :class="{ problem: row.status === 'failed' }">{{ row.hint }}</small>
                        </span>
                        <span class="state" :class="row.status">{{
                            row.index && row.status === "failed" ? "检索失败" : jobStatus(row.index ?? row.job)
                        }}</span>
                        <time v-if="row.date" :datetime="row.date.toISOString()"
                            >{{ shortDate(row.date) }}
                            {{
                                row.date.toLocaleTimeString("zh-CN", {
                                    hour: "2-digit",
                                    minute: "2-digit",
                                    hour12: false,
                                })
                            }}</time
                        >
                        <ChevronRight v-if="!row.resume" class="go" :size="17" aria-hidden="true" />
                    </button>
                    <button
                        v-if="row.resume"
                        class="more"
                        type="button"
                        aria-haspopup="dialog"
                        :aria-label="'查看任务详情 · ' + row.title"
                        @click="selected = row.job.id"
                    >
                        <Ellipsis :size="18" />
                    </button>
                </li>
            </ul>
        </template>
    </section>
    <NDrawer
        :show="!!current"
        placement="right"
        width="min(560px, 100vw)"
        aria-label="任务详情"
        @update:show="
            (show) => {
                if (!show) selected = '';
            }
        "
    >
        <NDrawerContent v-if="current" class="record-sheet" :native-scrollbar="true">
            <template #header
                >任务详情<button class="close" aria-label="关闭详情" @click="selected = ''"><X :size="20" /></button
            ></template>
            <article class="record-details" :key="current.job.id">
                <div class="meta">
                    {{ current.kind }} · {{ fullTime(current.job.created_at)
                    }}<span class="state" :class="current.job.status">{{ jobStatus(current.job) }}</span>
                </div>
                <h2>{{ current.title }}</h2>
                <section>
                    <h3>{{ current.question ? "回答内容" : "处理结果" }}</h3>
                    <p v-if="current.result.insufficient_evidence" class="warning">资料依据不足</p>
                    <AnswerMarkdown
                        v-if="current.question && current.job.status === 'succeeded'"
                        :text="current.text"
                    />
                    <p v-else :class="{ problem: current.job.status === 'failed' }">{{ current.text }}</p>
                    <p v-if="current.skipped">已跳过空白页 · {{ current.skipped }}</p>
                    <p v-if="current.notice" class="mat-hint">{{ current.notice }}</p>
                </section>
                <section v-if="current.index">
                    <h3 :class="{ problem: current.reason }">{{ current.hint }}</h3>
                    <p v-if="current.reason">{{ current.reason }}</p>
                    <p class="mat-hint">{{ fullTime(current.index.created_at) }} · {{ jobStatus(current.index) }}</p>
                </section>
                <section>
                    <h3>来源</h3>
                    <MaterialCitations :labels="current.refs" :result="current.result" />
                </section>
                <footer class="mat-hint">
                    <p>任务编号 · {{ current.job.id }}</p>
                    <p v-if="current.index">语义检索任务编号 · {{ current.index.id }}</p>
                </footer>
            </article>
        </NDrawerContent>
    </NDrawer>
</template>
<style scoped src="./material-records.css"></style>
