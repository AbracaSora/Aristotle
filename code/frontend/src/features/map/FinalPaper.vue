<script setup lang="ts">
    import { pollIntervalMs } from "../../modelTasks";
    import { isConflict } from "../../api";
    import { usePaperDraft } from "./paperDraft";
    import FinalPaperPage from "./FinalPaperPage.vue";
    import { ChevronDown } from "lucide-vue-next";
    import { createRequestId } from "../../requestId";
    import { computed, onMounted, onBeforeUnmount, ref, watch } from "vue";
    import { NButton, NAlert, NSpin } from "naive-ui";
    import type { CourseCall, Paper, PaperRef } from "./course";
    import { generateLabel, paperAction, paperPath, paperState } from "./paperState";
    import { newPaper, paperPages, visiblePapers, type PaperEntry } from "./paperIndex";

    const props = defineProps<{
        account: string;
        knowledgeId: string;
        entry?: PaperEntry;
        eligible: boolean;
        opened: boolean;
        call: CourseCall;
    }>();
    const emit = defineEmits<{ changed: []; back: []; open: []; selected: [id: string] }>();

    // 试卷列表与作答状态
    const sheets = ref<PaperRef[]>([]);
    const generationError = ref("");
    const visibleCount = ref(20);
    const indexing = ref(false);
    const indexFailed = ref(false);
    const error = ref("");
    const justPassed = ref(false);
    const state = computed(() =>
        paperState(
            sheets.value,
            props.eligible && !justPassed.value,
            indexing.value || indexFailed.value || !!error.value,
        ),
    );
    const activeSheet = computed(() => state.value.active);
    const numbers = computed(() =>
        indexing.value || indexFailed.value ? new Map<string, number>() : state.value.numbers,
    );
    const more = computed(() => indexing.value || sheets.value.length > visibleCount.value);
    function label(sheet: PaperRef) {
        const number = props.entry?.number ?? numbers.value.get(sheet.test_id);
        return !number ? "试卷" : `第 ${number} 卷`;
    }
    const paper = ref<Paper>();
    watch(
        () => paper.value?.test_id,
        (id) => emit("selected", id ?? ""),
    );
    const hasHistory = computed(() => more.value || sheets.value.length > (paper.value ? 1 : 0));

    // 切换历史卷后仍能继续未交的试卷
    const {
        index: questionIndex,
        choices: draft,
        started: hasDraft,
        restore,
        clear,
        warning,
    } = usePaperDraft(props.account);

    const action = computed(() => paperAction(paper.value, hasDraft.value));

    // 请求状态与轮询控制
    const busy = ref(false);
    const conflict = ref("");
    const syncingConflict = ref(false);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let alive = true;
    let detailRequest = 0;
    let indexRequest = 0;
    const creating = computed(() => (props.entry?.id === newPaper || !!createId.value) && busy.value && !paper.value);
    const path = paperPath(props.knowledgeId);

    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        conflict.value = "";
        try {
            await action();
        } catch (e) {
            if (!alive) return;
            if (isConflict(e)) {
                conflict.value = e.message.includes("submission_id") ? "这份小测的提交状态已变化。" : e.message;
                try {
                    await syncPaper();
                } catch {
                    error.value = "未能同步最新试卷，请刷新后再操作。";
                }
            } else error.value = e instanceof Error ? e.message : "小测读取失败";
        } finally {
            busy.value = false;
        }
    }

    // 试卷详情与生成进度
    async function read(id: string) {
        clearTimeout(timer);
        const request = ++detailRequest;
        let result: Paper;
        try {
            result = await props.call<Paper>("/ai-tests/" + encodeURIComponent(id));
        } catch (cause) {
            if (!alive || request !== detailRequest) return;
            if (paper.value?.status === "generating" && paper.value.test_id !== id) schedulePoll(paper.value.test_id);
            throw cause;
        }
        if (!alive || request !== detailRequest) return;
        if (result.test_id !== id) throw new Error("试卷编号不匹配，请返回地图重新选择。");
        if (result.status === "ready") restore(result);
        if (result.status === "submitted" || result.status === "abandoned") clear(result);
        const others = sheets.value.filter((x) => x.test_id !== id);
        if (result.status === "generation_failed") {
            createdId = "";
            generationError.value = result.error?.message || "请稍后重试。";
            paper.value = undefined;
            sheets.value = others;
            return;
        }
        generationError.value = "";
        paper.value = result;
        sheets.value = [result, ...others].sort((a, b) => b.version - a.version);
        if (createdId === id && result.status !== "generating") createdId = "";
        if (result.status === "generating") schedulePoll(id);
    }
    function schedulePoll(id: string) {
        timer = setTimeout(() => {
            if (!alive || paper.value?.test_id !== id) return;
            void read(id).catch((cause) => {
                if (alive && paper.value?.test_id === id) {
                    error.value = cause instanceof Error ? cause.message : "小测状态暂时无法读取";
                }
            });
        }, pollIntervalMs.paper);
    }

    // 先显示最新卷，后台补齐更早的摘要后再给出连续卷号。
    async function listPapers() {
        const request = ++indexRequest;
        const pages = paperPages(props.call, path);
        const first = await pages.next();
        if (!alive || request !== indexRequest || first.done) return;
        indexFailed.value = false;
        sheets.value = visiblePapers(first.value.items);
        indexing.value = first.value.more;
        if (!indexing.value) return;
        const rest = loadOlder(pages, request);
        if (!sheets.value.length) await rest;
        else void rest;
    }

    async function loadOlder(pages: ReturnType<typeof paperPages>, request: number) {
        try {
            for await (const page of pages) {
                if (!alive || request !== indexRequest) return;
                sheets.value = visiblePapers([...page.items, ...sheets.value]);
            }
        } catch {
            if (alive && request === indexRequest) indexFailed.value = true;
        } finally {
            if (request === indexRequest) indexing.value = false;
        }
    }
    async function loadActive() {
        if (activeSheet.value) await read(activeSheet.value.test_id);
    }
    async function load() {
        if (syncingConflict.value) return syncPaper();
        // A failed page request or detail read must not reset the selected paper.
        if (paper.value) return read(paper.value.test_id);
        if (props.entry?.id === newPaper || createId.value || createdId) return generate();
        if (props.entry) return read(props.entry.id);
        await loadLatest();
    }
    async function loadLatest() {
        await listPapers();
        if (alive && sheets.value.length) await read(activeSheet.value?.test_id ?? sheets.value[0].test_id);
    }

    // 生成请求重试沿用请求编号。拿到试卷 ID 后只刷新该卷。
    const submission = ref("");
    let submittedAnswers: { question_key: string; selected_option_id: string }[] | undefined;
    const createId = ref("");
    let createdId = "";
    async function syncPaper() {
        // Never use load() for conflict recovery: a new-paper entry may issue another POST.
        syncingConflict.value = true;
        emit("changed");
        const id = paper.value?.test_id || createdId;
        if (id) await read(id);
        else await loadLatest();
        if (submission.value && paper.value?.status === "submitted") {
            conflict.value = "该试卷已提交，已为你同步最新结果。";
        }
        submission.value = "";
        submittedAnswers = undefined;
        createId.value = "";
        syncingConflict.value = false;
    }
    async function generate() {
        if (createdId) return read(createdId);
        if (!state.value.canCreate) throw new Error("当前不能新增小测，请返回地图查看试卷");
        generationError.value = "";
        paper.value = undefined;
        createId.value ||= createRequestId();
        if (!props.opened) {
            emit("selected", newPaper);
            emit("open");
        }
        const row = await props.call<PaperRef>(path, "POST", {
            request_id: createId.value,
            rules: { question_count: 5, pass_score: 0.8 },
        });
        if (!alive) return;
        const previous = props.entry?.previousVersion ?? sheets.value[0]?.version ?? 0;
        if (!row.test_id || row.version < previous || row.status === "submitted") {
            createId.value = "";
            throw new Error("未取得新试卷，请返回地图刷新后再试。");
        }
        createdId = row.test_id;
        createId.value = "";
        await read(createdId);
    }

    async function submit() {
        const current = paper.value;
        if (!current || current.questions.some((q) => !draft.value[q.key])) return;
        await run(async () => {
            submission.value ||= createRequestId();
            submittedAnswers ||= current.questions.map((q) => ({
                question_key: q.key,
                selected_option_id: draft.value[q.key],
            }));
            const result = await props.call<NonNullable<Paper["result"]>>(
                "/ai-tests/" + current.test_id + "/submit",
                "POST",
                {
                    submission_id: submission.value,
                    answers: submittedAnswers,
                },
            );
            clear(current);
            current.result = result;
            current.status = "submitted";
            justPassed.value = result.passed;
            submission.value = "";
            submittedAnswers = undefined;
            emit("changed");
            await read(current.test_id);
        });
    }
    async function abandon() {
        if (!paper.value || submission.value) return;
        await props.call(`/ai-tests/${paper.value.test_id}/abandon`, "POST");
        clear(paper.value);
        paper.value = undefined;
        await listPapers();
        emit("changed");
        await generate();
    }
    onMounted(() => run(load));
    const generating = computed(
        () => props.opened && !error.value && (creating.value || paper.value?.status === "generating"),
    );
    onBeforeUnmount(() => {
        alive = false;
        clearTimeout(timer);
    });
</script>
<template>
    <section aria-label="最终小测" :class="{ 'lesson-results': opened && paper?.result }">
        <header v-if="!opened" class="paper-heading">
            <div>
                <h4 id="paper-title" tabindex="-1">最终小测</h4>
                <p v-if="!eligible && !sheets.length">达到本知识点的小测资格后可参加</p>
                <p v-else-if="paper?.result">{{ label(paper) }} · {{ paper.result.passed ? "已通过" : "未通过" }}</p>
                <p v-else-if="paper?.rules">
                    共 {{ paper.rules.question_count }} 题，通过线 {{ Math.round(paper.rules.pass_score * 100) }}%
                </p>
                <p v-else>按本知识点试卷规则作答，交卷后查看成绩</p>
            </div>
            <div class="paper-actions">
                <NButton
                    v-if="paper?.status === 'ready' || paper?.result"
                    :disabled="busy"
                    :type="paper.result && state.canCreate ? 'default' : 'primary'"
                    @click="emit('open')"
                >
                    {{ action.button }}
                </NButton>
                <p v-if="paper?.status === 'generating'" class="paper-pending" role="status">
                    <NSpin :size="16" /> 正在生成小测… <NButton text @click="emit('open')">{{ action.button }}</NButton>
                </p>
                <NButton
                    v-else-if="activeSheet && activeSheet.test_id !== paper?.test_id"
                    type="primary"
                    :disabled="busy"
                    @click="run(loadActive)"
                    >返回{{ label(activeSheet) }}</NButton
                >
                <NButton
                    v-else-if="state.canCreate"
                    type="primary"
                    class="solid"
                    :loading="busy"
                    @click="run(generate)"
                    >{{ generateLabel }}</NButton
                >
            </div>
        </header>
        <div v-if="generating" role="status" class="generating-paper">
            <NSpin size="large" />
            <h2>正在生成小测…</h2>
            <span>生成完成后将自动进入第一题</span>
        </div>
        <p v-else-if="opened && !paper && busy" role="status">正在读取试卷…</p>
        <NAlert v-if="indexFailed && !opened" type="warning">
            历史试卷未加载完整，暂不显示卷号。
            <NButton text :disabled="busy" @click="run(listPapers)">重试</NButton>
        </NAlert>
        <NAlert v-if="conflict" type="warning">
            {{ conflict }}
            <NButton v-if="opened && !paper && !error && state.canCreate" text :disabled="busy" @click="run(generate)">
                重新申请小测
            </NButton>
        </NAlert>
        <NAlert v-if="error" type="warning"
            >{{ error }} <NButton text :disabled="busy" @click="run(load)">刷新试卷</NButton></NAlert
        >
        <NAlert v-if="generationError" type="warning" title="小测生成失败">
            <span>{{ generationError }}</span>
            <NButton v-if="opened && state.canCreate" text type="primary" :disabled="busy" @click="run(generate)"
                >重新生成小测</NButton
            >
        </NAlert>
        <NAlert v-else-if="paper?.status === 'abandoned'" type="warning" :title="`${label(paper)}${action.label}`">
            <span>{{ paper.error?.message || "此卷没有可作答的题目。" }}</span>
        </NAlert>
        <NAlert v-if="warning && opened" type="warning">{{ warning }}</NAlert>
        <NButton
            v-if="opened && paper?.status === 'ready'"
            :disabled="busy || syncingConflict || !!submission"
            @click="run(abandon)"
            >放弃本卷并重开</NButton
        >
        <FinalPaperPage
            v-if="opened && paper && (paper.status === 'ready' || paper.result)"
            :paper="paper"
            :direct="!!entry"
            :display-number="entry?.number ?? numbers.get(paper.test_id)"
            :knowledge-id="knowledgeId"
            :call="call"
            v-model:choices="draft"
            v-model:index="questionIndex"
            :busy="busy || syncingConflict"
            :retry="!!submission"
            @submit="submit"
            @back="emit('back')"
        />
        <details v-if="!opened && hasHistory" class="paper-history">
            <summary>历史试卷 <ChevronDown :size="15" class="disclosure-arrow" /></summary>
            <nav aria-label="历史试卷">
                <NButton
                    v-for="s in sheets.slice(0, visibleCount)"
                    :key="s.test_id"
                    :disabled="busy"
                    @click="run(() => read(s.test_id))"
                    :aria-current="paper?.test_id === s.test_id ? 'true' : undefined"
                    >{{ label(s) }} · {{ paperAction(s).label }}</NButton
                >
                <NButton v-if="more" :loading="busy" @click="visibleCount += 20">加载更早试卷</NButton>
            </nav>
        </details>
        <slot v-if="!generating" />
    </section>
</template>

<style scoped>
    .generating-paper {
        display: grid;
        min-height: 52vh;
        place-content: center;
        justify-items: center;
        gap: 16px;
        color: var(--quiet);
    }
    .generating-paper h2 {
        font-size: 22px;
        color: var(--ink);
    }
    .paper-actions {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
        align-items: center;
    }
</style>
