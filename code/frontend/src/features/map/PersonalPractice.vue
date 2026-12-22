<script setup lang="ts">
    import { pollIntervalMs } from "../../modelTasks";
    import { ref, computed, onBeforeUnmount, onMounted, watch } from "vue";
    import { NButton, NAlert } from "naive-ui";
    import type { CourseCall, CourseQuestion, CourseFeedback } from "./course";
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
    const props = defineProps<{ call: CourseCall; knowledgeId: string; taskId?: string; questionKey?: string }>();
    const emit = defineEmits<{ changed: [] }>();
    const row = ref<Practice>();
    const checked = ref(false);
    const selected = ref("");
    const index = ref(0);
    const busy = ref(false);
    const error = ref("");
    const hint = ref("");
    const count = ref(3);
    const question = computed(() => row.value?.questions[index.value]);
    const feedback = computed(() => row.value?.feedback.find((a) => a.question_key === question.value?.key));
    let requestId = "";
    let pending: { question_key: string; selected_option_id: string; submission_id: string } | undefined;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const base = `/knowledge-points/${encodeURIComponent(props.knowledgeId)}/ai-practices`;
    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        try {
            await action();
        } catch (cause) {
            if (alive) error.value = cause instanceof Error ? cause.message : "加练操作失败，请重试";
        } finally {
            busy.value = false;
        }
    }
    async function read(id: string) {
        clearTimeout(timer);
        const result = await props.call<Practice>(`/ai-practices/${id}`);
        if (!alive) return;
        if (row.value?.practice_id !== result.practice_id) {
            index.value = 0;
            selected.value = "";
            hint.value = "";
            pending = undefined;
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
    async function create() {
        if (row.value?.status === "completed") requestId = "";
        requestId ||= createRequestId();
        const path = props.taskId
            ? `/tasks/${props.taskId}/corrections/${encodeURIComponent(props.questionKey!)}`
            : base;
        const result = await props.call<{ practice_id: string }>(path, "POST", {
            request_id: requestId,
            ...(!props.taskId ? { question_count: count.value } : {}),
        });
        await read(result.practice_id);
    }
    async function resume() {
        const path = props.taskId
            ? `/tasks/${props.taskId}/corrections/${encodeURIComponent(props.questionKey!)}`
            : base;
        const result = await props.call<{ items: { practice_id: string; status: string }[] }>(path);
        const active = result.items.find((r) => r.status === "ready" || r.status === "generating");
        if (active) await read(active.practice_id);
        checked.value = true;
    }
    async function submit() {
        if (!question.value || !row.value) return;
        pending ||= {
            question_key: question.value.key,
            selected_option_id: selected.value,
            submission_id: createRequestId(),
        };
        await props.call(`/ai-practices/${row.value.practice_id}/answers`, "POST", pending);
        pending = undefined;
        await read(row.value.practice_id);
        emit("changed");
    }
    async function requestHint() {
        const result = await props.call<{ hint: string }>(
            `/ai-practices/${row.value!.practice_id}/hints/${encodeURIComponent(question.value!.key)}`,
            "POST",
        );
        hint.value = result.hint;
    }
    async function abandon() {
        await props.call(`/ai-practices/${row.value!.practice_id}/abandon`, "POST");
        clearTimeout(timer);
        row.value = undefined;
        requestId = "";
        pending = undefined;
        questionContext(null);
    }
    watch(index, () => {
        selected.value = "";
        hint.value = "";
        questionContext(null);
    });
    onMounted(() => void run(resume));
    onBeforeUnmount(() => {
        alive = false;
        clearTimeout(timer);
        questionContext(null);
    });
</script>
<template>
    <section class="drill">
        <h3>{{ taskId ? "原题变式" : "个人 AI 加练" }}</h3>
        <NButton v-if="!row && !checked && error" :disabled="busy" @click="run(resume)">继续已有练习</NButton>
        <NAlert v-if="error" type="warning"
            >{{ error }} <NButton v-if="row" text @click="run(() => read(row!.practice_id))">刷新状态</NButton></NAlert
        >
        <template v-if="!row || ['completed', 'generation_failed', 'abandoned'].includes(row.status)">
            <label v-if="!taskId"
                >题数 <input v-model.number="count" type="number" min="1" max="20" :disabled="!!requestId"
            /></label>
            <NButton :disabled="busy" @click="run(create)">申请{{ taskId ? "变式" : "加练" }}</NButton></template
        >
        <p v-if="row?.status === 'generating'" role="status">正在生成题目…</p>
        <template v-if="question && row?.status !== 'generating'">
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
            <p v-if="hint">{{ hint }}</p>
            <div class="study-controls">
                <NButton :disabled="busy || !!pending || index === 0" @click="index--">上一题</NButton>
                <NButton :disabled="busy || !!pending || index === row!.questions.length - 1" @click="index++"
                    >下一题</NButton
                >
                <NButton v-if="!taskId" @click="questionContext('practice:' + row!.practice_id, question.key)"
                    >问助手</NButton
                >
                <NButton
                    v-if="!taskId && !feedback && row?.status === 'ready'"
                    :disabled="busy || !!pending"
                    @click="run(requestHint)"
                    >平台提示</NButton
                >
                <NButton
                    v-if="!feedback && row?.status === 'ready'"
                    :disabled="busy || !selected"
                    @click="run(submit)"
                    >{{ pending ? "重试原提交" : "提交本题" }}</NButton
                >
            </div></template
        >
        <NButton
            v-if="row && ['ready', 'generating'].includes(row.status)"
            :disabled="busy || !!pending"
            @click="run(abandon)"
            >结束本轮{{ taskId ? "变式" : "加练" }}</NButton
        >
    </section>
</template>
<style scoped>
    .drill {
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
