<script setup lang="ts">
    import { pollIntervalMs } from "../../modelTasks";
    import MaterialSearch from "./MaterialSearch.vue";
    import { NSelect } from "naive-ui";
    import { computed, onUnmounted, ref, onMounted } from "vue";
    import type { CourseCall } from "../map/course";
    import {
        jobError,
        jobLabel,
        citations,
        importMaterial,
        purposes,
        type Purpose,
        type Material,
        type Catalog,
        type Job,
    } from "./materials";
    const props = defineProps<{ call: CourseCall }>();
    const catalog = ref<Catalog>({ chapters: {}, points: {} }),
        materials = ref<Material[]>([]),
        jobs = ref<Job[]>([]),
        error = ref(""),
        busy = ref(false);
    const title = ref(""),
        text = ref(""),
        targets = ref<string[]>([]),
        file = ref<File>();
    const fileInput = ref<HTMLInputElement>();
    const permissions = ref<Record<Purpose, boolean>>({ embedding: false, explanation: false, practice: false });
    const labels = {
        embedding: "允许文字片段外发以建立向量索引",
        explanation: "允许片段外发用于问答",
        practice: "允许相关片段外发用于个人加练",
    };
    async function run(fn: () => Promise<void>) {
        busy.value = true;
        error.value = "";
        try {
            await fn();
        } catch (e) {
            error.value = String(e);
        } finally {
            busy.value = false;
        }
    }
    async function refresh() {
        materials.value = (await props.call<{ items: Material[] }>("/materials")).items;
        jobs.value = (await props.call<{ items: Job[] }>("/jobs")).items;
    }
    onMounted(() =>
        run(async () => {
            catalog.value = await props.call<Catalog>("/material-targets");
            await refresh();
        }),
    );
    function upload() {
        void run(async () => {
            await importMaterial(props.call, {
                title: title.value,
                text: text.value,
                targets: targets.value,
                file: file.value,
                permissions: permissions.value,
            });
            text.value = "";
            title.value = "";
            targets.value = [];
            file.value = undefined;
            fileInput.value && (fileInput.value.value = "");
            permissions.value = { embedding: false, explanation: false, practice: false };
            await refresh();
            revision.value++;
        });
    }
    function choose(e: Event) {
        file.value = (e.target as HTMLInputElement).files?.[0];
    }
    function consent(m: Material, p: Purpose, e: Event) {
        const control = e.target as HTMLInputElement;
        const allowed = control.checked;
        control.checked = !allowed;
        void run(async () => {
            await props.call("/materials/" + m.id + "/external-consent", "PATCH", { purpose: p, allowed });
            await refresh();
            revision.value++;
        });
    }
    function remove(m: Material) {
        if (confirm("确认删除资料及派生索引？"))
            void run(async () => {
                await props.call("/materials/" + m.id, "DELETE");
                await refresh();
                revision.value++;
            });
    }
    const editing = ref("");
    const editTargets = ref<string[]>([]),
        revision = ref(0);
    const options = computed(() => [
        ...Object.entries(catalog.value.chapters).map(([id, c]) => ({ label: c.name, value: "chapter:" + id })),
        ...Object.entries(catalog.value.points).map(([id, name]) => ({ label: name, value: "point:" + id })),
    ]);
    const timer = setInterval(() => {
        if (!busy.value && jobs.value.some((j) => ["queued", "running"].includes(j.status))) void run(refresh);
    }, pollIntervalMs.materials);
    onUnmounted(() => clearInterval(timer));
    function resultText(result: unknown) {
        if (!result || typeof result !== "object") return "";
        const r = result as Record<string, unknown>;
        return String(
            r.answer || r.explanation || r.summary || (r.material_id ? "资料已保存，片段数：" + r.chunk_count : ""),
        );
    }
    function errorText(error: unknown) {
        if (typeof error === "string") return error;
        if (error && typeof error === "object")
            return String((error as Record<string, unknown>).message || "任务未完成，请重试");
        return "";
    }

    function save() {
        void run(async () => {
            if (!editTargets.value.length) throw new Error("至少选择一个关联");
            await props.call("/materials/" + editing.value + "/target", "PATCH", { targets: editTargets.value });
            editing.value = "";
            await refresh();
            revision.value++;
        });
    }
</script>
<template>
    <section class="materials">
        <p role="alert" v-if="error">{{ error }}</p>
        <p>本地提取文字，手动关联章节与知识点。文本最多 2 万字，PDF 最多 20 MiB、100 页。仅按下方授权发送资料。</p>
        <form @submit.prevent="upload">
            <h2>导入资料</h2>
            <label>标题<input v-model="title" required maxlength="80" /></label
            ><label>正文<textarea v-model="text" maxlength="20000" :disabled="!!file" /></label
            ><label>PDF<input ref="fileInput" type="file" accept=".pdf" @change="choose" /></label>
            <label
                >手选关联章节与知识点<NSelect
                    v-model:value="targets"
                    multiple
                    filterable
                    :options="options"
                    placeholder="搜索并选择关联"
            /></label>
            <label v-for="p in purposes" :key="p"
                ><input type="checkbox" v-model="permissions[p]" />{{ labels[p] }}</label
            ><button type="submit" :disabled="busy">导入</button>
        </form>
        <h2>我的资料</h2>
        <button @click="run(refresh)" :disabled="busy">刷新资料与任务</button>
        <p>授权向量化后自动排队；索引失败保留原文。修改关联撤销三种许可、清除索引与解释。</p>
        <article v-for="m in materials" :key="m.id">
            <h3>{{ m.title }}</h3>
            <p>
                {{
                    m.targets?.map((t) => options.find((o) => o.value === t)?.label ?? t).join("、") ||
                    "历史资料 · " + m.knowledge_id
                }}
            </p>
            <details>
                <summary>查看原文与片段</summary>
                <p>{{ m.text }}</p>
                <p v-for="c in m.chunks" :key="c.id">{{ c.location }} {{ c.text }}</p>
            </details>
            <label v-for="p in purposes" :key="p"
                ><input
                    type="checkbox"
                    :checked="!!m[(p + '_allowed') as keyof Material]"
                    :disabled="busy"
                    @change="consent(m, p, $event)"
                />{{ labels[p] }}</label
            ><button
                v-if="m.targets?.length"
                @click="
                    editing = m.id;
                    editTargets = [...m.targets];
                "
            >
                修改关联</button
            ><NSelect
                v-if="editing === m.id"
                v-model:value="editTargets"
                multiple
                filterable
                :options="options"
            /><button v-if="editing === m.id" @click="save" :disabled="busy">保存关联并撤销许可</button
            ><button @click="remove(m)" :disabled="busy">删除</button>
        </article>
        <MaterialSearch :call="call" :catalog="catalog" :revision="revision" @changed="run(refresh)" />
        <h2>导入、索引与问答记录</h2>
        <article v-for="j in jobs" :key="j.id">
            <strong>{{ jobLabel(j) }}</strong>
            <p>{{ resultText(j.result) }}</p>
            <p v-for="citation in citations(j.result)" :key="citation">出处：{{ citation }}</p>
            <p>{{ errorText(jobError(j)) }}</p>
        </article>
    </section>
</template>
<style scoped>
    .materials {
        max-width: 1000px;
        margin: auto;
        padding: 24px;
    }
    article,
    form,
    fieldset {
        padding: 18px;
        margin: 16px 0;
        border: 1px solid #d5d9ce;
        border-radius: 16px;
        background: #fffdf7;
    }
    label {
        display: block;
        margin: 10px 0;
    }
    input:not([type="checkbox"]),
    textarea {
        margin-top: 6px;
        display: block;
        width: 100%;
        box-sizing: border-box;
        border: 1px solid #cfded5;
        border-radius: 9px;
        padding: 9px 12px;
        background: white;
        color: #17392d;
        font: inherit;
    }
    button {
        cursor: pointer;
    }
    form button {
        background: #17694e;
        color: white;
    }
    input[type="checkbox"] {
        accent-color: #17694e;
        margin-right: 8px;
    }
    textarea {
        display: block;
        width: 95%;
        min-height: 100px;
    }
    button {
        margin: 5px;
        padding: 9px 16px;
        border-radius: 18px;
        border: 1px solid #a6b49b;
        background: #eef1e7;
    }
    pre,
    p {
        white-space: pre-wrap;
        overflow-wrap: anywhere;
    }
</style>
