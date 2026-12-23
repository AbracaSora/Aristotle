<script setup lang="ts">
    import { pollIntervalMs } from "../../modelTasks";
    import { isConflict } from "../../api";
    import WorkspaceTabs from "../../components/WorkspaceTabs.vue";
    import MaterialSearch from "./MaterialSearch.vue";
    import MaterialLibrary from "./MaterialLibrary.vue";
    import { onUnmounted, ref, onMounted } from "vue";
    import { NEmpty, useMessage } from "naive-ui";
    import type { CourseCall } from "../map/course";
    import { Library, MessagesSquare, History, RefreshCw, Plus, X } from "lucide-vue-next";
    import MaterialImport from "./MaterialImport.vue";
    import MaterialRecords from "./MaterialRecords.vue";
    import { type Purpose, type Material, type Catalog, type Job } from "./materials";
    import "./materials.css";
    const tabs = [
        { title: "资料库", icon: Library },
        { title: "资料问答", icon: MessagesSquare },
        { title: "记录", icon: History },
    ];
    const active = ref(0);
    const toast = useMessage();
    const editor = ref<HTMLDialogElement>();
    const importForm = ref<InstanceType<typeof MaterialImport>>();
    const sending = ref(false);
    const ready = ref(false);
    function imported() {
        editor.value?.close();
        toast.success("资料导入成功。", { duration: 3000 });
        revision.value++;
        void run(refresh);
    }
    const search = ref<InstanceType<typeof MaterialSearch>>();
    function resume(id: string) {
        void run(async () => {
            await refreshJobs();
            if (active.value !== 2) return;
            if (!search.value?.resume(jobs.value, id)) {
                toast.warning("暂时无法恢复这轮问答，请稍后重试或查看任务详情。");
                return;
            }
            switchTab(1);
        });
    }
    function switchTab(index: number) {
        active.value = index;
        document.getElementById("materials-tab-" + index)?.focus();
    }
    const props = defineProps<{ account: string; call: CourseCall }>();
    const catalog = ref<Catalog>({ chapters: {}, points: {} }),
        materials = ref<Material[]>([]),
        jobs = ref<Job[]>([]),
        error = ref(""),
        busy = ref(false);
    async function run(fn: () => Promise<void>) {
        busy.value = true;
        error.value = "";
        try {
            await fn();
        } catch (e) {
            error.value = String(e);
            if (isConflict(e)) {
                revision.value++;
                try {
                    await refresh();
                    if (!materials.value.some((m) => m.id === editing.value)) editing.value = "";
                } catch {
                    error.value += " 同步失败，请刷新资料与任务。";
                }
            }
        } finally {
            busy.value = false;
        }
    }
    async function refresh() {
        await Promise.all([refreshMaterials(), refreshJobs()]);
    }
    async function refreshMaterials() {
        materials.value = (await props.call<{ items: Material[] }>("/materials")).items;
        ready.value = true;
    }
    async function refreshJobs() {
        jobs.value = (await props.call<{ items: Job[] }>("/jobs")).items;
    }
    function reload() {
        void run(async () => {
            catalog.value = await props.call<Catalog>("/material-targets");
            await refresh();
        });
    }
    onMounted(reload);
    function trackAnswer(job: Job) {
        jobs.value = [job, ...jobs.value.filter((item) => item.id !== job.id)].slice(0, 50);
        void run(refreshJobs);
    }
    function consent(m: Material, p: Purpose, e: Event) {
        const control = e.target as HTMLInputElement;
        const allowed = control.checked;
        control.checked = !allowed;
        void run(async () => {
            await props.call("/materials/" + m.id + "/external-consent", "PATCH", { purpose: p, allowed });
            revision.value++;
            await refresh();
        });
    }
    const removing = ref(false);
    function remove(m: Material) {
        if (busy.value || editing.value !== m.id) return;
        void run(async () => {
            removing.value = true;
            try {
                await props.call("/materials/" + m.id, "DELETE");
            } catch (e) {
                const reason = e instanceof Error ? e.message : String(e);
                toast.error("删除失败，" + reason, { duration: 4000 });
                if (isConflict(e)) throw e;
                return;
            } finally {
                removing.value = false;
            }
            editing.value = "";
            materials.value = materials.value.filter((row) => row.id !== m.id);
            toast.success("资料已删除。", { duration: 3000 });
            revision.value++;
            await refresh();
        });
    }
    const editing = ref("");
    const revision = ref(0);
    const timer = setInterval(() => {
        if (!sending.value && !busy.value && jobs.value.some((j) => ["queued", "running"].includes(j.status)))
            void run(refresh);
    }, pollIntervalMs.materials);
    onUnmounted(() => clearInterval(timer));
    function save(id: string, targets: string[]) {
        void run(async () => {
            if (!targets.length) throw new Error("至少选择一个关联");
            await props.call("/materials/" + id + "/target", "PATCH", { targets });
            editing.value = "";
            revision.value++;
            await refresh();
        });
    }
</script>
<template>
    <section class="materials" :class="{ asking: active === 1 }">
        <div class="mat-nav">
            <WorkspaceTabs prefix="materials" label="我的资料" :tabs="tabs" :active="active" @select="switchTab" />
            <button
                class="mat-refresh"
                type="button"
                aria-label="刷新资料与任务"
                title="刷新资料与任务"
                :disabled="busy"
                @click="reload"
            >
                <RefreshCw :size="18" /><span>刷新</span>
            </button>
        </div>
        <p role="alert" v-if="error">{{ error }}</p>
        <div
            v-show="active === 0"
            role="tabpanel"
            id="materials-panel-0"
            aria-labelledby="materials-tab-0"
            class="mat-blocks"
        >
            <div v-if="ready" class="mat-row">
                <h2>
                    全部资料 <span class="mat-count">{{ materials.length }}</span>
                </h2>
                <button type="button" class="mat-btn primary" aria-haspopup="dialog" @click="editor?.showModal()">
                    <Plus :size="18" />导入资料
                </button>
            </div>
            <dialog
                ref="editor"
                id="import-editor"
                @close="importForm?.resetParser()"
                aria-labelledby="import-heading"
                @cancel="sending && $event.preventDefault()"
                @click.self="!sending && editor?.close()"
            >
                <div class="import-sheet">
                    <header class="mat-row">
                        <h2 id="import-heading">导入资料</h2>
                        <button
                            type="button"
                            class="mat-link"
                            aria-label="关闭导入"
                            :disabled="sending"
                            @click="editor?.close()"
                        >
                            <X :size="21" />
                        </button>
                    </header>
                    <MaterialImport
                        ref="importForm"
                        v-model:sending="sending"
                        :call="call"
                        :busy="busy"
                        :catalog="catalog"
                        @submitted="imported"
                        @failed="run(refreshJobs)"
                    />
                </div>
            </dialog>
            <MaterialLibrary
                v-if="materials.length"
                v-model:editing="editing"
                :removing="removing"
                :error="error"
                :catalog="catalog"
                :materials="materials"
                :busy="busy"
                @consent="consent"
                @save="save"
                @remove="remove"
            />
            <template v-else-if="!error">
                <p v-if="busy || !ready" class="mat-hint">正在读取资料…</p>
                <p
                    v-else-if="jobs.some((j) => j.kind === 'import' && ['running', 'queued'].includes(j.status))"
                    class="mat-hint"
                >
                    正在处理资料，完成后会自动显示。
                </p>
                <NEmpty
                    v-else
                    class="library-empty"
                    size="huge"
                    description="暂无资料"
                    :theme-overrides="{ textColor: 'var(--quiet)', iconColor: '#89a99b' }"
                />
            </template>
        </div>
        <div v-show="active === 1" role="tabpanel" id="materials-panel-1" aria-labelledby="materials-tab-1">
            <MaterialSearch
                ref="search"
                :account="account"
                @records="switchTab(2)"
                :call="call"
                :catalog="catalog"
                :revision="revision"
                :jobs="jobs"
                @asked="trackAnswer"
                @invalidated="run(refresh)"
            />
        </div>
        <div v-show="active === 2" role="tabpanel" id="materials-panel-2" aria-labelledby="materials-tab-2">
            <MaterialRecords @resume="resume" :jobs="jobs" :materials="materials" :catalog="catalog" :busy="busy" />
        </div>
    </section>
</template>
<style scoped src="./material-import-dialog.css"></style>
<style scoped>
    .library-empty {
        padding-block: clamp(48px, 12vh, 128px);
    }
    .mat-nav,
    .mat-nav button {
        display: flex;
        align-items: center;
    }
    .mat-nav {
        justify-content: space-between;
        padding-inline: clamp(0px, 4vw - 16px, 32px);
        border-bottom: 1px solid #cbdcd2;
        margin-bottom: 24px;
    }
    .mat-nav button {
        min-height: 48px;
        gap: 8px;
        background: none;
        border: 0;
        color: #455e56;
        justify-content: center;
        padding: 0 16px;
        font-weight: 600;
    }
    .mat-refresh {
        flex: none;
    }
    .mat-refresh:hover {
        color: var(--pine);
    }
    .materials > p {
        margin-bottom: 24px;
        padding: 12px 16px;
        border-radius: 10px;
        background: #ffede5;
    }
    @media (max-width: 600px) {
        .mat-nav button {
            padding: 0 8px;
            gap: 5px;
        }
        .mat-refresh span {
            display: none;
        }
        .mat-nav .mat-refresh {
            width: 44px;
        }
    }
</style>
