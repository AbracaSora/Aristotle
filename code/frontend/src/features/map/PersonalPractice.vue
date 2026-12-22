<script setup lang="ts">
    import { isConflict } from "../../api";
    import { pollIntervalMs } from "../../modelTasks";
    import { ref, shallowRef, computed, onBeforeUnmount, onMounted, watch } from "vue";
    import { NButton, NAlert, NSpin } from "naive-ui";
    import type { CourseCall, CourseQuestion, CourseFeedback } from "./course";
    import { usePlatformHint } from "../../components/platformHint";
    import SheetLayout from "./SheetLayout.vue";
    import { ArrowLeft } from "lucide-vue-next";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import { createRequestId } from "../../requestId";
    import { questionContext } from "./masterySheet";
    interface Practice {
        practice_id: string;
        status: string;
        questions: CourseQuestion[];
        feedback: CourseFeedback[];
        error?: { message: string } | null;
    }
    const props = defineProps<{
        call: CourseCall;
        knowledgeId: string;
        taskId?: string;
        questionKey?: string;
        fromPractice?: boolean;
    }>();
    const emit = defineEmits<{ changed: []; abandoned: []; back: []; ready: [] }>();
    const row = ref<Practice>();
    const checked = ref(false);
    const choices = ref<Record<string, string>>({});
    const selected = computed({
        get: () => feedback.value?.selected_option_id ?? choices.value[question.value?.key ?? ""] ?? "",
        set: (value: string) => {
            if (question.value) choices.value[question.value.key] = value;
        },
    });
    const index = ref(0);
    const busy = ref(false);
    const error = ref("");
    const count = ref(3);
    const resumed = ref(false);
    const question = computed(() => row.value?.questions[index.value]);
    const feedback = computed(() => row.value?.feedback.find((a) => a.question_key === question.value?.key));
    let requestId = "";
    const pending = shallowRef<{ question_key: string; selected_option_id: string; submission_id: string }>();
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const path = props.taskId
        ? `/tasks/${props.taskId}/corrections/${encodeURIComponent(props.questionKey!)}`
        : `/knowledge-points/${encodeURIComponent(props.knowledgeId)}/ai-practices`;
    const hint = usePlatformHint(
        props.call,
        () => {
            if (props.taskId || row.value?.status !== "ready" || feedback.value) return;
            if (question.value && !pending.value)
                return { kind: "practice", id: row.value.practice_id, key: question.value.key };
        },
        busy,
        syncConflict,
    );
    async function syncConflict(message: string) {
        error.value = message;
        pending.value = undefined;
        emit("changed");
        try {
            if (row.value) await read(row.value.practice_id);
            else await resume(false);
        } catch {
            error.value = message + " 未能同步进度，请刷新状态。";
        }
    }
    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        try {
            await action();
        } catch (cause) {
            if (!alive) return;
            if (isConflict(cause)) await syncConflict(cause.message);
            else error.value = cause instanceof Error ? cause.message : "加练操作失败，请重试";
        } finally {
            busy.value = false;
        }
    }
    async function read(id: string) {
        clearTimeout(timer);
        const result = await props.call<Practice>(`/ai-practices/${id}`);
        if (!alive) return;
        if (row.value?.practice_id !== result.practice_id) {
            const answered = new Set(result.feedback.map((a) => a.question_key));
            index.value = Math.max(
                0,
                result.questions.findIndex((q) => !answered.has(q.key)),
            );
            choices.value = {};
            pending.value = undefined;
            questionContext(null);
        }
        row.value = result;
        if (["completed", "abandoned"].includes(result.status)) requestId = "";
        if (result.status === "generating") timer = setTimeout(() => void run(() => read(id)), pollIntervalMs.paper);
        if (result.status === "generation_failed") {
            error.value = result.error?.message || "出题失败，请重新申请";
            requestId = "";
        }
    }
    const generating = computed(
        () => !error.value && (row.value?.status === "generating" || (props.taskId && !row.value)),
    );
    async function create() {
        if (row.value?.status === "completed") requestId = "";
        if (props.taskId) row.value = undefined;
        requestId ||= createRequestId();
        resumed.value = false;
        let result: { practice_id: string };
        try {
            result = await props.call(path, "POST", {
                request_id: requestId,
                ...(!props.taskId ? { question_count: count.value } : {}),
            });
        } catch (cause) {
            if (!isConflict(cause)) throw cause;
            if (!alive) return;
            requestId = "";
            row.value = undefined;
            checked.value = false;
            await syncConflict(cause.message);
            resumed.value = !!row.value;
            if (resumed.value) error.value = "";
            return;
        }
        if (alive) await read(result.practice_id);
    }
    async function resume(createMissing = true) {
        const result = await props.call<{ items: { practice_id: string; status: string }[] }>(path);
        if (!alive) return;
        const active = result.items.find((r) => r.status === "ready" || r.status === "generating");
        if (active) await read(active.practice_id);
        else if (props.taskId && createMissing) await create();
        checked.value = true;
    }
    async function submit() {
        if (!question.value || !row.value) return;
        pending.value ||= {
            question_key: question.value.key,
            selected_option_id: selected.value,
            submission_id: createRequestId(),
        };
        await props.call(`/ai-practices/${row.value.practice_id}/answers`, "POST", pending.value);
        pending.value = undefined;
        await read(row.value.practice_id);
        emit("changed");
    }

    async function abandon() {
        await props.call(`/ai-practices/${row.value!.practice_id}/abandon`, "POST");
        clearTimeout(timer);
        row.value = undefined;
        requestId = "";
        pending.value = undefined;
        questionContext(null);
        if (props.taskId) emit("abandoned");
    }
    watch(index, () => {
        questionContext(null);
    });
    const sheet = computed(() => !props.taskId && question.value && ["ready", "completed"].includes(row.value!.status));
    function restart() {
        questionContext(null);
        row.value = undefined;
    }
    function openQuestion() {
        if (sheet.value && row.value && question.value)
            questionContext("practice:" + row.value.practice_id, question.value.key);
    }
    onMounted(async () => {
        await run(resume);
        if (!alive || props.taskId) return;
        window.addEventListener("learning-open-question", openQuestion);
        emit("ready");
    });
    onBeforeUnmount(() => {
        window.removeEventListener("learning-open-question", openQuestion);
        alive = false;
        clearTimeout(timer);
        questionContext(null);
    });
</script>
<template>
    <section class="drill" :class="{ 'practice-session': sheet }">
        <NSpin v-if="fromPractice && !checked && !error && !sheet" description="正在读取加练进度…" />
        <h3 v-else-if="!taskId && !sheet">个人 AI 加练</h3>
        <p
            v-if="resumed && (row?.status === 'ready' || row?.status === 'generating')"
            role="status"
            class="practice-note"
        >
            已有进行中的加练，已恢复本轮进度。
        </p>
        <NAlert v-if="error" type="warning">
            {{ error }}
            <NButton v-if="!row && (taskId || !checked)" text :disabled="busy" @click="run(resume)">重试</NButton>
            <NButton
                v-else-if="row && row.status !== 'generation_failed'"
                text
                :disabled="busy"
                @click="run(() => read(row!.practice_id))"
                >刷新状态</NButton
            >
        </NAlert>
        <div v-if="generating" class="generating" role="status">
            <NSpin size="large" />
            <span>{{ taskId ? "正在生成变式…" : "正在生成题目…" }}</span>
        </div>
        <template v-else-if="!taskId && checked && !sheet">
            <p class="practice-note">出题时可能参考你已授权用于加练的相关资料。未授权也可正常练习。</p>
            <label>题数 <input v-model.number="count" type="number" min="1" max="20" :disabled="!!requestId" /></label>
            <NButton :disabled="busy || !checked" @click="run(create)">申请加练</NButton>
        </template>
        <NButton
            v-else-if="taskId && (row?.status === 'generation_failed' || row?.status === 'abandoned')"
            :disabled="busy"
            @click="run(create)"
            >重新生成变式</NButton
        >
        <SheetLayout
            v-if="sheet && row && question"
            :questions="row.questions"
            :filled="new Set(row.feedback.map((answer) => answer.question_key))"
            :index="index"
            :feedback="feedback"
            :hint="hint?.text"
            :disabled="busy || !!pending"
            @move="index = $event"
        >
            <template #actions>
                <NButton v-if="row.status === 'ready'" :disabled="busy || !!pending" @click="run(abandon)"
                    >结束本轮加练</NButton
                >
                <NButton :disabled="busy || !!pending" @click="emit('back')"
                    ><template #icon><ArrowLeft :size="16" /></template>返回</NButton
                >
                <NButton
                    v-if="!feedback && row.status === 'ready'"
                    type="primary"
                    :disabled="busy || !selected"
                    @click="run(submit)"
                    >{{ pending ? "重试原提交" : "提交本题" }}</NButton
                >
                <NButton v-if="row.status === 'completed'" type="primary" @click="restart">再次加练</NButton>
            </template>
            <PracticeQuestion
                preset
                v-model="selected"
                :question="question"
                :number="index + 1"
                :answered="row.feedback.length"
                :total="row.questions.length"
                :disabled="busy || !!pending || row.status !== 'ready'"
                :feedback="feedback"
            />
        </SheetLayout>
        <template v-else-if="taskId && question && row?.status !== 'generating'">
            <PracticeQuestion
                v-model="selected"
                :question="question"
                :number="index + 1"
                :answered="row!.feedback.length"
                :total="row!.questions.length"
                :disabled="busy || !!pending || row?.status !== 'ready'"
                :feedback="feedback"
            />
            <p v-if="feedback">{{ feedback.correct ? "答对了" : "答错了" }} · {{ feedback.explanation }}</p>

            <div class="study-controls">
                <NButton
                    v-if="taskId && row?.status === 'ready'"
                    quaternary
                    class="end-variant"
                    :disabled="busy || !!pending"
                    @click="run(abandon)"
                    >结束本轮变式</NButton
                >
                <NButton
                    v-if="!feedback && row?.status === 'ready'"
                    :disabled="busy || !selected"
                    @click="run(submit)"
                    type="primary"
                    >{{ pending ? "重试原提交" : "提交本题" }}</NButton
                >
                <NButton
                    v-if="taskId && row?.status === 'completed' && feedback && !feedback.correct"
                    :disabled="busy"
                    @click="run(create)"
                    >再做一道变式</NButton
                >
            </div></template
        >
        <NButton v-if="row?.status === 'generating'" :disabled="busy || !!pending" @click="run(abandon)"
            >结束本轮{{ taskId ? "变式" : "加练" }}</NButton
        >
        <button v-if="!taskId && !sheet" type="button" class="lesson-back" @click="emit('back')">
            <ArrowLeft :size="16" />{{ fromPractice ? "返回练习" : "返回知识点简介" }}
        </button>
    </section>
</template>
<style scoped>
    .drill .practice-note {
        color: var(--quiet);
        font-size: 14px;
        margin: 8px 0 16px;
        line-height: 1.65;
    }
    .generating {
        display: grid;
        justify-items: center;
        align-content: center;
        gap: 16px;
        min-height: 200px;
        color: var(--pine);
    }
    .drill.practice-stage .study-controls {
        position: sticky;
        bottom: 0;
        display: flex;
        align-items: center;
        justify-content: flex-end;
        gap: 16px;
        margin-top: 16px;
        padding: 16px 0 4px;
        border-top: 1px solid #d8e4de;
        background: var(--n-color, white);
    }
    .drill.practice-stage .study-controls:empty {
        display: none;
    }
    .drill.practice-stage .study-controls .n-button {
        min-width: 112px;
        height: 40px;
        border-radius: 10px;
    }
    .end-variant {
        margin-right: auto;
    }
    .drill.practice-stage {
        padding: 0;
        margin: 0;
        border: 0;
    }
    .drill:not(.practice-session):not(.practice-stage) {
        border-top: 1px solid #d8e4de;
        padding: 18px 0;
        margin-top: 12px;
        line-height: 1.7;
    }
    h3 {
        font-size: 16px;
        margin: 0 0 10px;
    }
    input {
        width: 66px;
        padding: 6px;
        border: 1px solid #c6d6d1;
        border-radius: 7px;
        margin-inline: 8px;
    }
</style>
