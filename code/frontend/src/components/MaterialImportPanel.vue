<script setup lang="ts">
    import { pollIntervalMs } from "../modelTasks";
    import { sourceLocation } from "../sourceLocation";
    import { ref, onMounted, watch, onBeforeUnmount } from "vue";
    import { NButton, NInput, NSelect, NAlert, NTag } from "naive-ui";
    import type { Job, KnowledgeNode, Material, SourceChunk } from "../types";

    const props = defineProps<{
        call: <T>(path: string, method?: string, body?: unknown) => Promise<T>;
        nodes: KnowledgeNode[];
        materials: Material[];
        disabled: boolean;
    }>();
    const importStatus: Record<string, string> = {
        queued: "等待导入",
        running: "正在导入",
        succeeded: "已导入",
        failed: "导入失败",
    };
    const emit = defineEmits<{ refresh: [] }>();

    // 导入表单与任务列表
    const title = ref("我的学习讲义");
    const text = ref("");
    const source = ref("text");
    const file = ref<File | null>(null);
    const job = ref<Job | null>(null);
    const error = ref("");
    const busy = ref(false);
    const jobs = ref<Job[]>([]);

    // 加载与创建导入任务
    async function loadJobs() {
        jobs.value = (await props.call<{ items: Job[] }>("/jobs")).items.filter((j) => j.kind === "import");
    }

    onMounted(() => run(loadJobs));

    async function run(operation: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        try {
            await operation();
            if (operation !== loadJobs) await loadJobs();
        } catch (reason) {
            error.value = reason instanceof Error ? reason.message : "操作失败，请重试。";
        } finally {
            busy.value = false;
        }
    }

    async function create() {
        await run(async () => {
            if (source.value === "pdf") {
                if (!file.value || file.value.size > 20 * 1024 * 1024)
                    throw new Error("请选择不超过 20 MB 的文本型 PDF。");
                const form = new FormData();
                form.set("file", file.value);
                form.set("title", title.value);
                job.value = await props.call<Job>("/material-imports/pdf", "POST", form);
            } else {
                job.value = await props.call<Job>("/material-imports", "POST", {
                    source_type: "text",
                    title: title.value,
                    text: text.value,
                    scenario: "normal",
                });
            }
        });
    }

    // 任务轮询与取消
    let timer: ReturnType<typeof setTimeout> | undefined;
    let ticket = 0;

    function stopPolling() {
        ++ticket;
        clearTimeout(timer);
    }

    async function poll(id: string, current: number) {
        try {
            const row = await props.call<Job>("/jobs/" + id);
            if (current !== ticket) return;
            job.value = row;
            if (row.status === "succeeded" || row.status === "failed") {
                emit("refresh");
                await loadJobs();
            } else timer = setTimeout(() => poll(id, current), pollIntervalMs.materialImport);
        } catch (e) {
            if (current === ticket) error.value = e instanceof Error ? e.message : "任务状态读取失败";
        }
    }

    watch(
        () => job.value?.id,
        (id) => {
            stopPolling();
            if (id && ["queued", "running"].includes(job.value!.status)) void poll(id, ticket);
        },
    );

    onBeforeUnmount(stopPolling);

    // 重试与分块处理
    async function retry() {
        await run(async () => {
            job.value = await props.call<Job>(`/jobs/${job.value!.id}/retry`, "POST");
        });
    }

    async function chunk(m: Material, c: SourceChunk, status: string, id = c.knowledge_id) {
        await run(async () => {
            await props.call(`/materials/${m.id}/chunks/${c.id}`, "PATCH", {
                knowledge_id: id,
                status,
            });
            emit("refresh");
        });
    }
</script>
<template>
    <section class="panel import-panel">
        <h2>导入讲义</h2>
        <p v-if="source === 'pdf'">请选择含可复制文字的未加密 PDF，最多 100 页、20 MB。</p>
        <NAlert v-if="error" type="warning" class="notice" role="alert">{{ error }}</NAlert>
        <div class="scope-bar">
            <NSelect
                aria-label="资料类型"
                v-model:value="source"
                :options="[
                    { label: '文字讲义', value: 'text' },
                    { label: '文本型 PDF', value: 'pdf' },
                ]"
            /><NInput :input-props="{ 'aria-label': '讲义标题' }" v-model:value="title" placeholder="讲义标题" />
        </div>
        <NInput
            v-if="source === 'text'"
            v-model:value="text"
            type="textarea"
            :rows="4"
            placeholder="粘贴正文，空行分段"
            :input-props="{ 'aria-label': '讲义正文' }"
        /><input
            v-else
            type="file"
            aria-label="文本型 PDF"
            accept=".pdf,application/pdf"
            @change="file = ($event.target as HTMLInputElement).files?.[0] ?? null"
        />
        <div class="actions">
            <NButton
                type="primary"
                :loading="busy"
                :disabled="disabled || !title.trim() || (source === 'text' ? !text.trim() : !file)"
                @click="create"
                >导入讲义</NButton
            >
        </div>
        <div v-if="job" class="flow-focus">
            <NTag>{{ importStatus[job.status] || "待查看" }}</NTag>
            <p v-if="job.result.error" role="alert">{{ job.result.error }}</p>
            <NButton
                v-if="['queued', 'running'].includes(job.status)"
                :loading="busy"
                @click="
                    stopPolling();
                    poll(job.id, ticket);
                "
                >刷新导入状态</NButton
            ><NButton v-if="job.status === 'failed' && job.result.retryable" :loading="busy" @click="retry"
                >重新导入</NButton
            >
        </div>
        <details v-if="jobs.length" class="history-details">
            <summary>导入记录 · 最近 {{ jobs.length }} 项（刷新后可继续）</summary>
            <p v-for="j in jobs" :key="j.id">
                {{ importStatus[j.status] || "待查看" }}
                <time v-if="j.created_at">{{ new Date(j.created_at * 1000).toLocaleString("zh-CN") }}</time>
                <NButton text size="small" @click="job = j">查看 / 继续</NButton>
            </p>
        </details>
    </section>
    <section v-for="m in materials.filter((m) => m.chunks?.length)" :key="m.id" class="panel chunk-panel">
        <h3>{{ m.title }} · 片段确认</h3>
        <article v-for="(c, index) in m.chunks" :key="c.id" class="source-chunk">
            <NTag :type="c.status === 'confirmed' ? 'success' : 'warning'">{{
                c.status === "confirmed" ? "已确认" : c.status === "rejected" ? "已排除" : "待确认"
            }}</NTag><span v-if="sourceLocation(c.location)" class="muted"> {{ sourceLocation(c.location) }}</span>
            <p class="material-text">{{ c.text }}</p>
            <NSelect
                :aria-label="`片段 ${index + 1} 关联知识点`"
                :value="c.knowledge_id"
                :options="nodes.map((n) => ({ label: n.name, value: n.id }))"
                :disabled="busy"
                @update:value="(id) => chunk(m, c, 'pending', id)"
            />
            <div class="actions">
                <NButton
                    size="small"
                    :disabled="busy"
                    @click="chunk(m, c, c.status === 'confirmed' ? 'pending' : 'confirmed')"
                    >{{ c.status === "confirmed" ? "取消确认" : "确认关联" }}</NButton><NButton
                    text
                    size="small"
                    :disabled="busy"
                    @click="chunk(m, c, 'rejected')"
                    >排除此片段</NButton
                >
            </div>
        </article>
    </section>
</template>
