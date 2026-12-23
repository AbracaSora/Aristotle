<script setup lang="ts">
    import { computed, ref, watch, onMounted, onBeforeUnmount } from "vue";
    import { Lightbulb, ChevronLeft, BookOpen, Sparkles } from "lucide-vue-next";
    import { NButton, NAlert, NModal } from "naive-ui";
    import { retryPreset, type CourseCall, type CourseProgress, type PresetTask } from "./course";
    import QualificationSummary from "./QualificationSummary.vue";
    import { useQualification } from "./qualification";
    import RoundSummary from "./RoundSummary.vue";
    import { usePlatformHint } from "../../components/platformHint";
    import SheetLayout from "./SheetLayout.vue";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import PersonalPractice from "./PersonalPractice.vue";
    import { usePracticeDraft } from "./practiceDraft";
    import { useSheetSubmit, questionContext, restoredChoices, practicePosition } from "./masterySheet";
    import { isConflict } from "../../api";
    const props = defineProps<{
        account: string;
        initial: PresetTask;
        knowledgeId: string;
        call: CourseCall;
        progress?: CourseProgress;
        unlocked?: string[];
        syncing?: boolean;
    }>();
    const emit = defineEmits<{ drill: []; changed: []; results: [value: boolean]; back: [] }>();
    const task = ref(props.initial);
    const { choices, notice, recovering, save, select, reload, wait, dirty } = usePracticeDraft(props.call, task);
    const position = practicePosition(props.account, props.knowledgeId);
    const index = ref(position.restore(task.value));
    const busy = ref(false);
    const error = ref("");
    const variantOpen = ref(false);
    const submitted = computed(() => task.value.attempts.length === task.value.questions.length);
    const reviewing = ref(false);
    const summary = computed(() => submitted.value && !reviewing.value);
    function showReview(value: boolean) {
        questionContext(null);
        reviewing.value = value;
        window.scrollTo(0, 0);
    }
    const question = computed(() => task.value.questions[index.value]);
    watch(
        [() => task.value.id, () => question.value?.key, submitted],
        ([id, key, done]) => position.remember(id, done ? undefined : key),
        { immediate: true },
    );
    const feedback = computed(() => task.value.attempts.find((a) => a.question_key === question.value?.key));
    const { detail, detailFailed, loadDetail, clearDetail } = useQualification(props.call, props.knowledgeId);
    const targets = computed(() => {
        const keys = new Set([
            ...(detail.value?.correction_question_keys ?? []),
            ...(detail.value?.supplemental_question_keys ?? []),
        ]);
        return task.value.questions.filter((q) => keys.has(q.key)).map((q) => q.key);
    });
    const { pending, commit } = useSheetSubmit(props.call);
    async function refresh() {
        emit("changed");
        await loadDetail();
    }
    watch(summary, (visible) => emit("results", visible), { immediate: true });
    watch(
        () => props.progress?.status,
        (status) => {
            if (status === "mastered" && submitted.value) void loadDetail();
        },
    );
    if (submitted.value) void run(refresh);
    watch(
        submitted,
        (done) => {
            if (done && recovering.value) void refresh();
        },
        { flush: "sync" },
    );
    watch(index, () => {
        variantOpen.value = false;
        notice.value = "";
        questionContext(null);
    });
    const sheet = ref<HTMLElement>();
    function openQuestion() {
        if (sheet.value?.getClientRects().length && question.value) {
            questionContext("task:" + task.value.id, question.value.key);
        }
    }
    onMounted(() => window.addEventListener("learning-open-question", openQuestion));
    onBeforeUnmount(() => {
        window.removeEventListener("learning-open-question", openQuestion);
        questionContext(null);
    });
    const hint = usePlatformHint(
        props.call,
        () => {
            if (submitted.value || !question.value || variantOpen.value) return;
            if (pending.value || recovering.value) return;
            return { kind: "task", id: task.value.id, key: question.value.key };
        },
        busy,
        syncConflict,
    );
    async function syncConflict(message: string) {
        error.value = message;
        try {
            await wait();
            await reload();
            pending.value = undefined;
        } catch {
            error.value = message + " 未能同步答卷，请重新进入知识点。";
        }
    }
    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        notice.value = "";
        try {
            await wait();
            await action();
        } catch (cause) {
            if (isConflict(cause)) await syncConflict(cause.message);
            error.value ||= cause instanceof Error ? cause.message : "操作失败，请重试";
        } finally {
            busy.value = false;
        }
    }
    async function openDrill() {
        if (dirty()) await save();
        emit("drill");
    }
    async function pause() {
        if (!submitted.value) await save();
        emit("back");
    }
    async function move(to: number) {
        if (!submitted.value && !pending.value && dirty()) await save();
        index.value = to;
    }
    async function submit() {
        if (!pending.value) await save();
        task.value = await commit(task.value, choices.value);
        notice.value = "";
        showReview(false);
        await refresh();
    }
    async function retry() {
        if (
            !submitted.value &&
            Object.keys(choices.value).length &&
            !window.confirm("重开将结束当前练习，未提交的选择不会计分。确认重开？")
        )
            return;
        task.value = await retryPreset(props.call, task.value.id);
        choices.value = restoredChoices(task.value);
        index.value = 0;
        pending.value = undefined;
        variantOpen.value = false;
        clearDetail();
        showReview(false);
        emit("changed");
    }
</script>
<template>
    <RoundSummary v-if="summary" :task="task" :busy="busy" :syncing="syncing" :unlocked="unlocked" @retry="run(retry)">
        <NAlert v-if="error" type="warning">{{ error }}</NAlert>
        <div class="result-options">
            <p v-if="targets.length">
                本卷有 <strong>{{ targets.length }}</strong> 题可做变式
            </p>
            <NButton type="primary" secondary :disabled="busy" @click="showReview(true)">
                <template #icon><BookOpen :size="17" /></template>回看试卷
            </NButton>
        </div>
        <QualificationSummary v-if="detail" :detail="detail" :task-id="task.id" />
        <p v-else-if="detailFailed" role="alert">
            学习资格暂时无法加载。 <NButton text type="primary" @click="loadDetail">重新查询</NButton>
        </p>
        <p v-else role="status">正在查询学习资格…</p>
    </RoundSummary>
    <section v-else ref="sheet" class="practice-session mastery">
        <SheetLayout
            :feedback="feedback"
            :questions="task.questions"
            :index="index"
            :disabled="busy || !!pending"
            :filled="new Set(Object.keys(choices))"
            :submitted="submitted"
            :targets="targets"
            :hint="hint?.text"
            :notice="!submitted && !error ? notice : ''"
            @move="(i) => run(() => move(i))"
        >
            <template #actions>
                <div v-if="!submitted" class="sheet-hint practice-tools">
                    <NButton
                        text
                        type="primary"
                        title="使用提示后，本题不计入独立答对"
                        :loading="hint?.loading"
                        :disabled="busy || !hint || !!hint.text"
                        @click="hint?.request()"
                    >
                        <template #icon><Lightbulb :size="17" /></template>{{ hint?.text ? "已获取提示" : "平台提示" }}
                    </NButton>
                    <NButton text type="primary" :disabled="busy || recovering || !!pending" @click="run(openDrill)">
                        <template #icon><Sparkles :size="17" /></template>AI 加练
                    </NButton>
                </div>
                <NButton v-if="submitted" class="sheet-hint" text :disabled="busy" @click="showReview(false)">
                    <template #icon><ChevronLeft :size="18" /></template>返回本轮结果
                </NButton>
                <NButton :disabled="busy || !!pending" @click="run(retry)">整卷重开</NButton>
                <NButton v-if="!submitted" :disabled="busy || !!pending" @click="run(pause)">保存并暂停</NButton>
                <NButton v-if="!submitted" :disabled="busy || !!pending" @click="run(save)">保存草稿</NButton>
                <NButton
                    v-if="!submitted"
                    type="primary"
                    :disabled="busy || task.questions.some((q) => !choices[q.key])"
                    @click="run(submit)"
                    >{{ pending ? "重试原交卷" : "整卷提交" }}</NButton
                >
                <NButton
                    v-if="submitted && targets.includes(question.key)"
                    type="primary"
                    :disabled="busy"
                    @click="variantOpen = true"
                >
                    <template #icon><Sparkles :size="17" /></template>
                    {{ feedback?.correct ? "独立补证变式" : "错题变式" }}
                </NButton>
            </template>
            <template #before>
                <NAlert v-if="hint?.error && !error" type="warning">{{ hint.error }}</NAlert>
                <NAlert v-if="error" type="warning">{{ error }}</NAlert>
                <p v-if="submitted">
                    本卷答对 {{ task.attempts.filter((a) => a.correct).length }} / {{ task.questions.length }}；独立答对
                    {{ detail?.independent_correct_count ?? "待刷新" }}
                </p>
            </template>
            <PracticeQuestion
                v-if="question"
                :model-value="choices[question.key]"
                @update:model-value="(value) => value && select(question.key, value)"
                preset
                :question="question"
                :number="index + 1"
                :answered="submitted ? task.attempts.length : Object.keys(choices).length"
                :total="task.questions.length"
                :disabled="busy || recovering || !!pending || submitted"
                :feedback="feedback"
            />
        </SheetLayout>
        <NModal
            v-model:show="variantOpen"
            preset="card"
            :title="feedback?.correct ? '独立补证变式' : '错题变式'"
            :style="{ width: 'min(760px, 92vw)' }"
            :content-style="{ maxHeight: '72vh', overflowY: 'auto' }"
            :bordered="false"
        >
            <PersonalPractice
                class="practice-stage"
                :key="task.id + question.key"
                :call="call"
                :knowledge-id="knowledgeId"
                :task-id="task.id"
                :question-key="question.key"
                @changed="run(refresh)"
                @abandoned="variantOpen = false"
            />
        </NModal>
    </section>
</template>
<style scoped>
    .result-options {
        display: grid;
        justify-items: center;
        gap: 12px;
        color: var(--pine);
        font-size: 16px;
    }
    .practice-tools {
        display: flex;
        gap: 16px;
        align-items: center;
        margin-right: auto;
    }
</style>
