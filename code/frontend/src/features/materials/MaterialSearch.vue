<script setup lang="ts">
    import { computed, nextTick, ref, watch } from "vue";
    import { ChevronDown, Layers, Sparkles, BookOpenText, Search, ArrowUpRight, Send, Pencil } from "lucide-vue-next";
    import MaterialAnswer from "./MaterialAnswer.vue";
    import MaterialSources from "./MaterialSources.vue";
    import type { CourseCall } from "../map/course";
    import { recommendedSources, type SourceHit, type Catalog, type Job } from "./materials";
    import { questionHistory, type QuestionTurn } from "./questionHistory";
    import { useQuestionConsent } from "./useQuestionConsent";
    import { isConflict } from "../../api";
    const props = defineProps<{ account: string; call: CourseCall; catalog: Catalog; revision: number; jobs: Job[] }>();
    const emit = defineEmits<{ asked: [job: Job]; records: []; invalidated: [] }>();
    const scope = ref(""),
        query = ref(""),
        mode = ref("keyword"),
        external = ref(false),
        consent = useQuestionConsent(props.account),
        error = ref(""),
        busy = ref(false);
    const hits = ref<SourceHit[]>([]);
    const selected = ref<string[]>([]);
    const searched = ref(false);
    const question = ref<HTMLTextAreaElement>();
    const turns = ref<QuestionTurn[]>([]);
    const outgoing = ref<QuestionTurn>();
    const displayed = computed(() => (outgoing.value ? [...turns.value, outgoing.value] : turns.value));
    const draftText = computed({
        get: () => (outgoing.value ? "" : query.value),
        set: (value: string) => {
            if (outgoing.value) resetResults();
            query.value = value;
        },
    });
    const latest = ref("");
    const restored = ref(false);
    const partial = ref(false);
    const draft = ref<{ text: string; scope: string; mode: string; turns: QuestionTurn[] }>();
    function resume(jobs: Job[], id: string) {
        if (busy.value) return false;
        const history = questionHistory(jobs, id);
        const last = history.turns[history.turns.length - 1];
        if (!last) return false;
        if (query.value) draft.value = { text: query.value, scope: scope.value, mode: mode.value, turns: turns.value };
        latest.value = "";
        turns.value = history.turns;
        restored.value = true;
        partial.value = history.partial;
        mode.value = "keyword";
        resetResults();
        scope.value = last.scope;
        query.value = "";
        void nextTick(() => thread.value?.lastElementChild?.scrollIntoView({ block: "start" }));
        return true;
    }
    defineExpose({ resume });
    function restoreDraft() {
        const saved = draft.value;
        if (!saved || busy.value) return;
        turns.value = saved.turns;
        mode.value = saved.mode;
        ask(saved.scope, saved.text);
        draft.value = undefined;
        restored.value = false;
    }
    const jobsById = computed(() => new Map(props.jobs.map((job) => [job.id, job])));
    watch(jobsById, (jobs) => {
        const revoked = (turn: QuestionTurn) => jobs.get(turn.id)?.query === null;
        if (turns.value.some(revoked)) {
            turns.value = turns.value.filter((turn) => !revoked(turn));
        }
        if (draft.value?.turns.some(revoked)) draft.value = undefined;
    });
    const thread = ref<HTMLElement>();
    watch(
        () => props.revision,
        () => {
            draft.value = undefined;
            outgoing.value = undefined;
            turns.value = [];
        },
    );
    function startOver() {
        restored.value = false;
        turns.value = [];
        ask(scope.value, "");
    }
    const examples = computed(() =>
        Object.entries(props.catalog.points)
            .filter(([, name]) => name.length <= 16)
            .slice(0, 2)
            .map(([id, name], i) => ({ id, text: i ? "请举例说明" + name + "。" : name + "有哪些要点？" })),
    );
    const all = computed(() => scope.value === "all");
    const canSearch = computed(
        () => !!scope.value && !!query.value.trim() && (mode.value === "keyword" || external.value),
    );
    function ask(id: string, text: string) {
        if (busy.value) return;
        scope.value = id;
        query.value = text;
        void nextTick(() => question.value?.focus());
    }
    function resetResults() {
        outgoing.value = undefined;
        hits.value = [];
        selected.value = [];
        searched.value = false;
        error.value = "";
    }
    watch([scope, query, mode, () => props.revision], resetResults);
    const pending = computed(() => searched.value && !all.value);
    const sourcePanel = ref<HTMLElement>();
    const canSend = computed(() => consent.value && selected.value.length > 0 && selected.value.length <= 6);
    function editQuestion() {
        resetResults();
        void nextTick(() => question.value?.focus());
    }

    async function retrieve() {
        const request = {
            knowledge_id: all.value ? null : scope.value,
            query: query.value,
            mode: mode.value,
            allow_external_query: mode.value !== "keyword" && external.value,
            limit: 6,
        };
        const result = await props.call<{ items: typeof hits.value }>("/retrieval/search", "POST", request);
        return result.items;
    }

    async function prepareSources(revision: number) {
        if (!all.value) outgoing.value = makeTurn();
        const [results] = await Promise.all([retrieve(), outgoing.value ? launchBubble() : undefined]);
        if (revision !== props.revision) return;
        if (!all.value && !results.length) return appendTurn();
        hits.value = results;
        selected.value = all.value ? [] : recommendedSources(results);
        searched.value = true;
        await nextTick();
        const target = all.value ? sourcePanel.value : thread.value?.lastElementChild;
        target?.scrollIntoView({ block: "start" });
    }

    async function refreshSources(reason: string, revision: number) {
        // Only a local keyword search can be repeated without sending another external query.
        const turn = outgoing.value;
        resetResults();
        emit("invalidated");
        error.value = reason + " 请重新匹配来源。";
        if (mode.value !== "keyword") return;
        try {
            const results = await retrieve();
            if (revision !== props.revision || !results.length) return;
            hits.value = results;
            searched.value = true;
            outgoing.value = turn;
            error.value = reason + " 来源已刷新，请重新选择。";
        } catch {
            if (revision === props.revision) error.value = reason + " 刷新失败，请重新匹配来源。";
        }
    }

    async function submit() {
        if (busy.value || !(pending.value ? canSend.value : canSearch.value)) return;
        busy.value = true;
        error.value = "";
        const revision = props.revision;
        try {
            if (pending.value) await explain(revision);
            else await prepareSources(revision);
        } catch (e) {
            if (revision !== props.revision) return;
            if (outgoing.value && pending.value) {
                outgoing.value.sources = undefined;
                if (isConflict(e)) return await refreshSources(e.message, revision);
            } else outgoing.value = undefined;
            error.value = String(e);
        } finally {
            busy.value = false;
        }
    }

    async function explain(revision: number) {
        if (!scope.value || all.value || !selected.value.length || selected.value.length > 6) return;
        if (!consent.value || !outgoing.value) return;
        const chosen = hits.value.filter((hit) => selected.value.includes(hit.id));
        outgoing.value.sources = chosen.map(({ title, location }) => ({ title, location }));
        const job = await props.call<Job>("/explanations", "POST", {
            knowledge_id: scope.value,
            query: query.value,
            source_keys: chosen.map((hit) => hit.id),
            previous_job_id: [...turns.value].reverse().find((turn) => !turn.noMatches)?.id,
            allow_external: consent.value,
        });
        if (revision !== props.revision) return;
        appendTurn(job);
    }

    let localTurn = 0;
    function makeTurn(): QuestionTurn {
        const key = "local:" + ++localTurn;
        return { id: key, localKey: key, text: query.value, scope: scope.value };
    }
    function appendTurn(job?: Job) {
        const turn = outgoing.value;
        if (!turn) return;
        if (job) turn.id = job.id;
        else turn.noMatches = true;
        latest.value = turn.id;
        turns.value = [...turns.value.slice(-49), turn];
        outgoing.value = undefined;
        if (job) emit("asked", job);
        query.value = "";
    }

    async function launchBubble() {
        const input = question.value;
        if (!input) return;
        const from = input.getBoundingClientRect();
        const inset = getComputedStyle(input);
        const x = from.left + parseFloat(inset.paddingLeft);
        const y = from.top + parseFloat(inset.paddingTop);
        await nextTick();
        const row = thread.value?.lastElementChild;
        const bubble = row?.querySelector<HTMLElement>(".user-bubble");
        if (!row || !bubble || !bubble.offsetWidth) return;
        row.scrollIntoView({ block: "start", behavior: "instant" });
        if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        const to = bubble.getBoundingClientRect();
        const style = getComputedStyle(bubble);
        const dx = x - to.left - parseFloat(style.paddingLeft);
        const dy = y - to.top - parseFloat(style.paddingTop);
        const flight = bubble.animate(
            [
                {
                    transform: `translate(${dx}px, ${dy}px)`,
                    backgroundColor: "transparent",
                    borderRadius: "4px",
                    zIndex: 2,
                },
                {
                    transform: "translate(0, 0)",
                    backgroundColor: style.backgroundColor,
                    borderRadius: style.borderRadius,
                    zIndex: 2,
                },
            ],
            { id: "question-flight", duration: 420, easing: "cubic-bezier(.22,.72,.25,1)" },
        );
        await flight.finished.catch(() => undefined);
    }
</script>
<template>
    <div class="qa" :class="{ intro: !searched && !displayed.length }">
        <header v-if="!searched && !displayed.length">
            <span class="book-mark" aria-hidden="true"><BookOpenText :size="28" :stroke-width="1.7" /></span>
            <h2>想从资料里了解什么？</h2>
            <p>结合个人笔记和公共资料回答，并标注出处。</p>
            <div class="suggestions" v-if="!query && !scope && examples.length">
                <span class="mat-hint"><Sparkles :size="16" aria-hidden="true" />试着问</span>
                <button v-for="{ id, text } in examples" :key="id" type="button" @click="ask(id, text)">
                    {{ text }}<ArrowUpRight :size="15" />
                </button>
            </div>
        </header>
        <div v-if="displayed.length" ref="thread" class="thread">
            <div class="thread-actions">
                <button v-if="restored" type="button" class="mat-link back" @click="emit('records')">返回记录</button>
                <button v-if="draft && !query" type="button" class="mat-link" :disabled="busy" @click="restoreDraft">
                    恢复草稿
                </button>
                <button type="button" class="mat-link" :disabled="busy" @click="startOver">新问题</button>
            </div>
            <p v-if="restored && partial" class="mat-hint">仅显示仍可读取的问答。</p>
            <article
                v-for="turn in displayed"
                :key="turn.localKey ?? turn.id"
                class="turn"
                :class="{ fresh: turn.id === latest }"
            >
                <div class="question-group">
                    <p class="user-bubble" aria-label="我的问题">{{ turn.text }}</p>
                    <button
                        v-if="turn === outgoing && !busy"
                        class="mat-link edit-question"
                        type="button"
                        @click="editQuestion"
                    >
                        <Pencil :size="14" />修改问题
                    </button>
                    <details v-if="turn.sources?.length" class="chosen mat-hint">
                        <summary>已选 {{ turn.sources.length }} 条来源</summary>
                        <p v-for="(source, i) in turn.sources" :key="i">
                            {{ [source.title, source.location].filter(Boolean).join(" · ") }}
                        </p>
                    </details>
                </div>
                <template v-if="turn === outgoing">
                    <div v-if="busy" class="thinking" role="status">{{ pending ? "正在发送…" : "正在匹配来源…" }}</div>
                </template>
                <MaterialAnswer
                    v-else
                    :no-matches="turn.noMatches"
                    :job="jobsById.get(turn.id)"
                    @revise="ask(turn.scope, turn.text)"
                />
            </article>
        </div>
        <div v-if="pending" v-show="!busy" class="mat-blocks pending">
            <MaterialSources :hits="hits" :all="false" :busy="busy" v-model="selected" />
        </div>
        <div v-if="all && searched" ref="sourcePanel" class="results">
            <MaterialSources :hits="hits" :all="true" :busy="busy" v-model="selected" />
        </div>
        <form class="mat-stack" @submit.prevent="submit()">
            <p role="alert" v-if="error">{{ error }}</p>
            <div class="composer">
                <textarea
                    ref="question"
                    v-model="draftText"
                    aria-label="问题或关键词"
                    :placeholder="
                        outgoing
                            ? ''
                            : turns.length
                              ? '输入下一个问题，每次仅使用本次所选资料'
                              : '例如，栈和队列有什么区别？'
                    "
                    maxlength="500"
                    :rows="turns.length ? 2 : 3"
                    :disabled="busy"
                    @keydown.ctrl.enter.prevent="submit()"
                    @keydown.meta.enter.prevent="submit()"
                />
                <div class="toolbar">
                    <div class="picker scope">
                        <Layers :size="16" aria-hidden="true" />
                        <select v-model="scope" aria-label="检索范围" :disabled="busy">
                            <option disabled value="">选择章节或知识点</option>
                            <option value="all">全部资料（仅检索）</option>
                            <optgroup label="章节">
                                <option v-for="(c, id) in catalog.chapters" :key="id" :value="'chapter:' + id">
                                    {{ c.name }}
                                </option>
                            </optgroup>
                            <optgroup label="知识点">
                                <option v-for="(name, id) in catalog.points" :key="id" :value="id">{{ name }}</option>
                            </optgroup>
                        </select>
                        <ChevronDown :size="14" aria-hidden="true" />
                    </div>
                    <div class="picker mode">
                        <Search :size="16" aria-hidden="true" />
                        <select v-model="mode" aria-label="检索方式" :disabled="busy">
                            <option value="keyword">本地关键词</option>
                            <option value="semantic">语义检索</option>
                            <option value="hybrid">混合检索</option>
                        </select>
                        <ChevronDown :size="14" aria-hidden="true" />
                    </div>
                    <span class="mat-hint">{{ draftText.length }} / 500</span>
                    <button
                        v-if="pending"
                        :aria-busy="busy"
                        type="submit"
                        class="mat-btn primary"
                        :disabled="busy || !canSend"
                    >
                        <Send :size="17" />{{ busy ? "发送中…" : "发送" }}
                    </button>
                    <button v-else class="mat-btn primary" type="submit" :disabled="busy || !canSearch">
                        <Search :size="17" />{{ busy ? "查找中…" : all ? "检索资料" : "匹配来源" }}
                    </button>
                </div>
            </div>
            <div class="send-info">
                <label class="mat-check mat-hint">
                    <input v-model="consent" type="checkbox" />
                    允许将问题和所选片段发送给问答模型（本机记住）
                </label>
            </div>
            <div v-if="mode !== 'keyword'" class="send-info">
                <label class="mat-check mat-hint">
                    <input v-model="external" type="checkbox" :disabled="busy" />允许将查询发送给向量服务
                </label>
            </div>
            <p v-if="query.trim() && !scope" class="mat-hint">请选择章节或知识点。只想查资料时，选择「全部资料」。</p>
        </form>
    </div>
</template>
<style scoped src="./material-search.css"></style>
