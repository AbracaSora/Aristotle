<script setup lang="ts">
    import { NAlert } from "naive-ui";
    import { computed, ref, onUnmounted, watch } from "vue";
    import PdfParserOptions from "./PdfParserOptions.vue";
    import MaterialTargets from "./MaterialTargets.vue";
    import { ChevronDown, FileText, FileUp, ShieldCheck, UploadCloud, X } from "lucide-vue-next";
    import type { CourseCall } from "../map/course";
    import {
        importFailure,
        waitForImport,
        type Job,
        importMaterial,
        purposes,
        permissionInfo,
        validatePdf,
        type Catalog,
        type PdfParser,
    } from "./materials";

    const props = defineProps<{ call: CourseCall; catalog: Catalog; busy: boolean }>();
    const emit = defineEmits<{ submitted: []; failed: [] }>();
    const mode = ref<"text" | "pdf">("text");
    const title = ref("");
    const text = ref("");
    const targets = ref<string[]>([]);
    const permissions = ref(defaultPermissions());
    const expanded = ref(false);
    const enabledCount = computed(() => purposes.filter((p) => permissions.value[p]).length);
    const file = ref<File>();
    const picker = ref<HTMLInputElement>();
    const over = ref(false);
    const error = ref("");
    const sending = defineModel<boolean>("sending", { required: true });
    const pending = ref<Job>();
    const locked = computed(() => sending.value || !!pending.value);
    const parser = ref<PdfParser>("local");
    const allowMineru = ref(false);
    const available = computed(() => props.catalog.mineru_available === true);
    const needsConsent = computed(() => parser.value === "mineru" && !allowMineru.value);
    function resetParser() {
        parser.value = "local";
        allowMineru.value = false;
    }
    defineExpose({ resetParser });
    watch([mode, available], resetParser);
    watch([file, parser], () => {
        allowMineru.value = false;
    });
    const controller = new AbortController();
    onUnmounted(() => controller.abort());
    const fileError = ref("");
    function changeSource(next: "text" | "pdf") {
        if (mode.value === next) return;
        mode.value = next;
        permissions.value = defaultPermissions();
        error.value = "";
        fileError.value = "";
        over.value = false;
    }
    function defaultPermissions() {
        return { embedding: false, explanation: false, practice: false };
    }
    function choose(files?: FileList | null) {
        over.value = false;
        if (!files?.length || locked.value) return;
        error.value = "";
        fileError.value = "";
        if (file.value) permissions.value = defaultPermissions();
        file.value = undefined;
        try {
            if (files.length !== 1) throw new Error("每次只能上传一个 PDF。");
            validatePdf(files[0]);
            file.value = files[0];
        } catch (e) {
            fileError.value = e instanceof Error ? e.message : String(e);
        }
        if (picker.value) picker.value.value = "";
    }
    function submitDraft() {
        if (!title.value.trim()) throw new Error("请填写资料标题。");
        const pdf = mode.value === "pdf";
        if (pdf && !file.value) throw new Error("请选择一个 PDF 文件。");
        return importMaterial(props.call, {
            title: title.value.trim(),
            targets: targets.value,
            permissions: permissions.value,
            text: pdf ? "" : text.value,
            parser: parser.value,
            allowMineru: available.value && allowMineru.value,
            file: pdf ? file.value : undefined,
        });
    }
    function complete() {
        if (mode.value === "pdf") file.value = undefined;
        else text.value = "";
        title.value = "";
        targets.value = [];
        permissions.value = defaultPermissions();
        emit("submitted");
    }
    async function upload() {
        if (sending.value || props.busy) return;
        sending.value = true;
        error.value = "";
        try {
            pending.value ??= await submitDraft();
            const job = await waitForImport(props.call, pending.value, controller.signal);
            pending.value = undefined;
            if (job.status === "succeeded") complete();
            else {
                error.value = importFailure(job);
                emit("failed");
            }
        } catch (e) {
            error.value = e instanceof Error ? e.message : String(e);
        } finally {
            allowMineru.value = false;
            sending.value = false;
        }
    }
</script>
<template>
    <form @submit.prevent="upload">
        <section class="mat-stack">
            <label class="mat-field"
                ><span class="mat-row">资料标题 <span class="mat-hint">最多 80 字符</span></span>
                <input
                    v-model="title"
                    autofocus
                    placeholder="例如，栈与队列复习笔记"
                    maxlength="80"
                    :disabled="locked"
                />
            </label>
            <div class="mat-field">
                <div class="mat-row">
                    <div class="source-mode" role="group" aria-label="导入方式">
                        <button
                            type="button"
                            :disabled="locked"
                            :aria-pressed="mode === 'text'"
                            @click="changeSource('text')"
                        >
                            <FileText :size="18" />粘贴文本
                        </button>
                        <button
                            type="button"
                            :disabled="locked"
                            :aria-pressed="mode === 'pdf'"
                            @click="changeSource('pdf')"
                        >
                            <FileUp :size="18" />上传 PDF
                        </button>
                    </div>
                    <span class="mat-hint">文本与 PDF 需分开导入</span>
                </div>
                <template v-if="mode === 'text'">
                    <textarea
                        v-model="text"
                        aria-label="正文"
                        aria-describedby="text-limit"
                        placeholder="在这里粘贴笔记或讲义正文…"
                        maxlength="20000"
                        :disabled="locked"
                    />
                </template>
                <template v-else>
                    <input
                        ref="picker"
                        type="file"
                        hidden
                        aria-label="PDF 文件"
                        accept=".pdf,application/pdf"
                        :disabled="locked"
                        @change="choose(picker?.files)"
                    />
                    <button
                        type="button"
                        class="dropzone"
                        :class="{ over, picked: !!file }"
                        :disabled="locked"
                        aria-describedby="pdf-limit"
                        @click="picker?.click()"
                        @dragover.prevent="over = true"
                        @dragleave="over = false"
                        @drop.prevent="choose($event.dataTransfer?.files)"
                    >
                        <FileText v-if="file" :size="20" /><UploadCloud v-else :size="30" />
                        {{ file?.name || "拖放 PDF 到这里，或点击选择文件" }}
                        <span v-if="file" class="mat-hint">{{ (file.size / 1048576).toFixed(2) }} MiB · 点击更换</span>
                    </button>
                    <NAlert v-if="fileError" type="error" role="alert">{{ fileError }}</NAlert>
                    <div class="mat-row">
                        <span id="pdf-limit" class="mat-hint">限 1 个 PDF，最多 20 MiB、100 页</span>
                        <button
                            v-if="file"
                            type="button"
                            class="mat-btn"
                            :disabled="locked"
                            @click="
                                file = undefined;
                                permissions = defaultPermissions();
                            "
                        >
                            <X :size="16" />移除
                        </button>
                    </div>
                    <PdfParserOptions
                        v-model:parser="parser"
                        v-model:allow-mineru="allowMineru"
                        :available="available"
                        :locked="locked"
                        :has-file="!!file"
                    />
                </template>
                <div class="mat-row permission-line">
                    <button
                        type="button"
                        class="permission-toggle"
                        :aria-expanded="expanded"
                        aria-controls="import-grants"
                        @click="expanded = !expanded"
                    >
                        <ShieldCheck :size="16" />资料使用授权
                        <span>{{ enabledCount ? "已开 " + enabledCount + " 项" : "均关闭" }}</span>
                        <ChevronDown :size="15" />
                    </button>
                    <span v-if="mode === 'text'" id="text-limit" class="mat-hint text-count"
                        >{{ text.length.toLocaleString() }} / 20,000 字符</span
                    >
                </div>
                <div v-show="expanded" id="import-grants" class="permissions" role="group" aria-label="资料使用授权">
                    <label v-for="p in purposes" :key="p" class="mat-check" :title="permissionInfo[p].help">
                        <input
                            type="checkbox"
                            v-model="permissions[p]"
                            :disabled="locked"
                            :aria-description="permissionInfo[p].help"
                        />
                        {{ permissionInfo[p].name }}
                    </label>
                </div>
            </div>
            <MaterialTargets v-model="targets" :catalog="catalog" :disabled="locked" />
            <NAlert v-if="error" type="error" role="alert">{{ error }}</NAlert>
            <button type="submit" class="mat-btn primary" :disabled="busy || sending || (!pending && needsConsent)">
                {{ sending ? "正在导入…" : pending ? "查询进度" : "导入" }}
            </button>
        </section>
    </form>
</template>
<style scoped>
    .permission-line {
        gap: 6px;
    }
    .permission-toggle {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 0;
        min-height: 32px;
        font-size: 14px;
        color: var(--pine);
        background: transparent;
        border: 0;
    }
    .permission-toggle span {
        font-weight: 400;
        color: var(--quiet);
    }
    .permission-toggle[aria-expanded="true"] svg:last-child {
        transform: rotate(180deg);
    }
    .materials button[type="submit"] {
        justify-self: end;
        min-width: 120px;
    }
    .permissions .mat-check {
        align-items: center;
        gap: 8px;
        min-height: 32px;
        width: fit-content;
        font-size: 14px;
        font-weight: 400;
    }
    .permissions .mat-check input {
        width: 16px;
        height: 16px;
        margin: 0;
    }
    .source-mode {
        display: flex;
        border-radius: 10px;
        background: #eef2eb;
        padding: 3px;
    }
    .source-mode button,
    .dropzone {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        color: var(--pine);
        background: none;
        border: 1px solid transparent;
        min-height: 38px;
        border-radius: 8px;
        padding: 5px 12px;
        font-weight: 600;
    }
    .source-mode [aria-pressed="true"] {
        background: white;
        border-color: #b6cfc1;
        box-shadow: 0 1px 3px #17392d16;
    }
    .text-count {
        margin-left: auto;
        font-size: 14px;
    }
    textarea,
    .dropzone {
        min-height: 148px;
    }
    .dropzone {
        flex-direction: column;
        background: #f6faf5;
        border: 2px dashed #8db3a1;
        border-radius: 10px;
        overflow-wrap: anywhere;
        min-width: 0;
    }
    .dropzone.picked {
        flex-direction: row;
        flex-wrap: wrap;
        min-height: 48px;
        border: 1px solid #aec5b9;
        justify-content: flex-start;
    }
    .dropzone:hover,
    .dropzone.over {
        background: var(--mist);
        border-color: var(--pine);
    }
    @media (max-width: 450px) {
        .materials button[type="submit"] {
            width: 100%;
        }
        .source-mode {
            width: 100%;
        }
        .source-mode button {
            flex: 1;
            padding-inline: 2px;
        }
    }
</style>
