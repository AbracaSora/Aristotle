<script setup lang="ts">
    import { computed, ref, onMounted, onBeforeUnmount } from "vue";
    import { NButton, NSelect } from "naive-ui";
    import type { CourseCall, PaperRef } from "./course";

    import { readDraft } from "./paperDraft";
    import { generateLabel, paperAction, paperPath, paperState, draftStatus } from "./paperState";
    import { newPaper, paperPages, visiblePapers, type PaperEntry } from "./paperIndex";

    const props = defineProps<{
        account: string;
        knowledgeId: string;
        call: CourseCall;
        completed: boolean;
        eligible: boolean;
    }>();
    const emit = defineEmits<{ enter: [entry: PaperEntry] }>();

    // 展开时只读试卷摘要，不创建练习任务。
    const selected = ref<string | null>(null);
    const sheets = ref<PaperRef[]>([]);
    const loading = ref(false);
    const error = ref("");
    let alive = true;

    const placeholder = computed(() => {
        if (!props.completed) return "完成预设练习后开放";
        if (loading.value) return "正在读取试卷…";
        return "暂无可用试卷";
    });
    const state = computed(() => paperState(sheets.value, props.eligible, loading.value));
    const options = computed(() => {
        const existing = sheets.value.flatMap((sheet) => {
            const draft = draftStatus(readDraft(props.account, sheet));
            const action = paperAction(sheet, draft.started);
            if (!action.button) return [];
            const status = sheet.status === "ready" ? draft.label : action.label;
            return [
                {
                    value: sheet.test_id,
                    label: `第 ${state.value.numbers.get(sheet.test_id)} 卷 · ${status}`,
                    button: action.button,
                },
            ];
        });
        if (state.value.canCreate) existing.push({ value: newPaper, label: "新增小测", button: generateLabel });
        return existing;
    });
    const buttonText = computed(() => options.value.find((item) => item.value === selected.value)?.button);
    const blocked = computed(() => (selected.value ? state.value.reason : ""));

    async function load() {
        if (loading.value || !props.completed) return;
        loading.value = true;
        error.value = "";
        try {
            const path = paperPath(props.knowledgeId);
            const rows: PaperRef[] = [];
            for await (const page of paperPages(props.call, path)) {
                if (!alive) return;
                rows.push(...page.items);
            }
            sheets.value = visiblePapers(rows);
            selected.value = paperState(sheets.value, props.eligible).preferred ?? null;
        } catch {
            error.value = "试卷读取失败";
        } finally {
            loading.value = false;
        }
    }

    function enter() {
        const id = selected.value;
        if (!id || loading.value || error.value) return;
        const entry = state.value.entry(id);
        if (entry) emit("enter", entry);
    }

    onMounted(load);
    onBeforeUnmount(() => {
        alive = false;
    });
</script>
<template>
    <div class="map-paper-entry">
        <NSelect
            v-model:value="selected"
            :options="options"
            :loading="loading"
            :disabled="!completed || loading || !!error"
            :placeholder="placeholder"
            aria-label="选择小测试卷"
        />
        <NButton type="primary" :disabled="!buttonText || loading || !!error" @click="enter">{{
            buttonText || "进入小测"
        }}</NButton>
        <span v-if="blocked" class="paper-more" role="status">{{ blocked }}</span>
        <div v-if="error" class="paper-more">
            <span role="alert">{{ error }}</span>
            <NButton text :loading="loading" @click="load">重试</NButton>
        </div>
    </div>
</template>
<style scoped>
    .map-paper-entry {
        display: grid;
        grid-template-columns: minmax(0, 1fr) auto;
        align-items: center;
        gap: 10px;
    }
    .prerequisites + .map-paper-entry {
        margin-top: 14px;
    }
    .paper-more {
        grid-column: 1 / -1;
        display: flex;
        gap: 10px;
    }
</style>
