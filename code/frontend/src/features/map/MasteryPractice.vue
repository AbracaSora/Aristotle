<script setup lang="ts">
    import { computed, ref, watch, onBeforeUnmount } from "vue";
    import { NButton, NAlert } from "naive-ui";
    import { retryPreset, type CourseCall, type PresetTask } from "./course";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import PersonalPractice from "./PersonalPractice.vue";
    import { sheetSubmission, questionContext, restoredChoices } from "./masterySheet";
    import { ApiError } from "../../api";
    const props = defineProps<{ initial: PresetTask; knowledgeId: string; call: CourseCall }>();
    const emit = defineEmits<{ changed: []; results: [value: boolean]; back: [] }>();
    const task = ref(props.initial);
    const choices = ref(restoredChoices(task.value));
    const index = ref(0);
    const busy = ref(false);
    const error = ref("");
    const notice = ref("");
    const hint = ref("");
    const variant = ref("");
    const submitted = computed(() => task.value.attempts.length === task.value.questions.length);
    const question = computed(() => task.value.questions[index.value]);
    const feedback = computed(() => task.value.attempts.find((a) => a.question_key === question.value?.key));
    const detail = ref<{
        independent_correct_count?: number;
        correction_question_keys: string[];
        supplemental_question_keys: string[];
    }>();
    const targets = computed(() => [
        ...(detail.value?.correction_question_keys ?? []),
        ...(detail.value?.supplemental_question_keys ?? []),
    ]);
    let pending: ReturnType<typeof sheetSubmission> | undefined;
    async function refresh() {
        detail.value = await props.call(`/knowledge-points/${encodeURIComponent(props.knowledgeId)}/progress-detail`);
        emit("changed");
    }
    watch(
        submitted,
        (value) => {
            emit("results", value);
            if (value) void run(refresh);
        },
        { immediate: true },
    );
    watch(index, () => {
        variant.value = "";
        notice.value = "";
        hint.value = "";
        questionContext(null);
    });
    onBeforeUnmount(() => questionContext(null));
    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        notice.value = "";
        try {
            await action();
        } catch (cause) {
            if (cause instanceof ApiError && cause.status === 409) {
                try {
                    task.value = await props.call(`/tasks/${task.value.id}`);
                    choices.value = restoredChoices(task.value);
                    pending = undefined;
                } catch {
                    error.value = "草稿冲突且重读失败，请重新进入知识点。";
                }
            }
            error.value ||= cause instanceof Error ? cause.message : "操作失败，请重试";
        } finally {
            busy.value = false;
        }
    }
    async function pause() {
        if (!submitted.value) await save();
        emit("back");
    }
    async function save() {
        task.value = await props.call(`/tasks/${task.value.id}/draft`, "PUT", {
            answers: choices.value,
            revision: task.value.draft_revision ?? 0,
        });
        notice.value = "草稿已保存";
    }
    async function move(to: number) {
        if (
            !submitted.value &&
            !pending &&
            Object.keys(choices.value).some((k) => task.value.draft_answers?.[k] !== choices.value[k])
        )
            await save();
        index.value = to;
    }
    async function submit() {
        if (!pending) {
            await save();
            pending = sheetSubmission(task.value, choices.value);
        }
        task.value = await props.call(`/tasks/${task.value.id}/submit`, "POST", pending);
        pending = undefined;
        notice.value = "";
        questionContext(null);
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
        pending = undefined;
        variant.value = "";
        hint.value = "";
        detail.value = undefined;
        questionContext(null);
        emit("results", false);
        emit("changed");
    }
    async function requestHint() {
        const row = await props.call<{ hint: string }>(
            `/tasks/${task.value.id}/hints/${encodeURIComponent(question.value.key)}`,
            "POST",
        );
        hint.value = row.hint;
    }
</script>
<template>
    <section class="practice-session mastery">
        <nav aria-label="本轮题号" class="sheet-index">
            <button
                v-for="(q, i) in task.questions"
                :key="q.key"
                type="button"
                :aria-current="i === index ? 'step' : undefined"
                :disabled="busy || !!pending"
                :aria-label="
                    '第 ' +
                    (i + 1) +
                    ' 题，' +
                    (submitted ? (targets.includes(q.key) ? '可做变式' : '已交') : choices[q.key] ? '已答' : '未答')
                "
                :class="{
                    selected: i === index,
                    filled: !!choices[q.key],
                    missed: submitted && targets.includes(q.key),
                }"
                @click="run(() => move(i))"
            >
                {{ i + 1 }}
            </button>
        </nav>
        <p v-if="notice && !submitted" role="status">{{ notice }}</p>
        <NAlert v-if="error" type="warning">{{ error }}</NAlert>
        <p v-if="submitted">
            本卷答对 {{ task.attempts.filter((a) => a.correct).length }} / {{ task.questions.length }}；独立答对
            {{ detail?.independent_correct_count ?? "待刷新" }}
        </p>
        <PracticeQuestion
            v-if="question"
            v-model="choices[question.key]"
            preset
            :question="question"
            :number="index + 1"
            :answered="submitted ? task.attempts.length : Object.keys(choices).length"
            :total="task.questions.length"
            :disabled="busy || !!pending || submitted"
            :feedback="feedback"
        />
        <p v-if="feedback" class="feedback">
            {{ feedback.correct ? "答对了" : "答错了" }} · {{ feedback.explanation }}
        </p>
        <p v-if="submitted && targets.length" class="tip">
            橙色题号可做变式。错题全部订正后可参加小测，提示后答对的题可另做变式补足独立作答记录。
        </p>
        <p v-if="hint">{{ hint }}</p>
        <div class="study-controls">
            <NButton :disabled="busy || index === 0" @click="run(() => move(index - 1))">上一题</NButton>
            <NButton
                :disabled="busy || index === task.questions.length - 1"
                type="primary"
                @click="run(() => move(index + 1))"
                >下一题</NButton
            >
            <NButton :disabled="busy" @click="questionContext('task:' + task.id, question.key)">问助手</NButton>
            <NButton v-if="!submitted" :disabled="busy || !!pending" @click="run(requestHint)">平台提示</NButton>
            <NButton v-if="!submitted" :disabled="busy || !!pending" @click="run(save)">保存草稿</NButton>
            <NButton
                v-if="!submitted"
                type="primary"
                :disabled="busy || task.questions.some((q) => !choices[q.key])"
                @click="run(submit)"
                >{{ pending ? "重试原交卷" : "整卷提交" }}</NButton
            >
            <NButton :disabled="busy || !!pending" @click="run(retry)">整卷重开</NButton>
            <NButton :disabled="busy || !!pending" @click="run(pause)">{{
                submitted ? "返回地图" : "保存并暂停"
            }}</NButton>
        </div>
        <NButton v-if="submitted && targets.includes(question.key)" :disabled="busy" @click="variant = question.key">{{
            feedback?.correct ? "独立补证变式" : "错题变式"
        }}</NButton>
        <PersonalPractice
            v-if="variant"
            :key="task.id + variant"
            :call="call"
            :knowledge-id="knowledgeId"
            :task-id="task.id"
            :question-key="variant"
            @changed="run(refresh)"
        />
        <PersonalPractice :call="call" :knowledge-id="knowledgeId" />
    </section>
</template>
<style scoped>
    .sheet-index {
        display: flex;
        gap: 6px;
        flex-wrap: wrap;
        margin-bottom: 20px;
    }
    .sheet-index button {
        color: #455b56;
        border: 1px solid #d8e4de;
        background: white;
        min-width: 32px;
        height: 32px;
        border-radius: 9px;
        cursor: pointer;
    }
    .sheet-index .filled {
        background: #e1f1e9;
        color: #23604a;
    }
    .sheet-index .missed {
        background: #fff0d6;
        color: #984700;
    }
    .sheet-index .selected {
        outline: 2px solid #1d785d;
        outline-offset: 1px;
    }
    .mastery :deep(.study-controls) {
        display: flex;
        flex-wrap: wrap;
        justify-content: flex-start;
        gap: 10px;
        position: static;
        view-transition-name: none;
        margin-top: 12px;
    }
    .feedback,
    .tip {
        line-height: 1.7;
        background: #f0f6f1;
        padding: 14px;
        border-radius: 10px;
    }
    .tip {
        color: #75521c;
        background: #fcf3e3;
    }
</style>
