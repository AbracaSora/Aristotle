<script setup lang="ts">
    import { legacyTutor } from "../../components/legacyTutor";
    import { ref, inject, watchEffect } from "vue";
    import { NAlert, NButton } from "naive-ui";
    import { isConflict } from "../../api";
    import { retryLegacy, type CourseCall, type LegacyTask } from "./course";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import RoundSummary from "./RoundSummary.vue";
    import { usePresetAnswers } from "./usePresetAnswers";

    const props = defineProps<{
        initial: LegacyTask;
        knowledgeId: string;
        call: CourseCall;
        unlocked?: string[];
        syncing?: boolean;
    }>();
    const emit = defineEmits<{ changed: []; reload: []; back: []; results: [visible: boolean] }>();
    const { task, question, selected, feedback, pendingId, reset, commit } = usePresetAnswers(props.call);
    const busy = ref(false);
    const error = ref("");
    reset(props.initial);
    const slot = inject(legacyTutor, null);
    watchEffect((cleanup) => {
        const active = task.value;
        if (!slot || active?.policy_version !== "mastery-v3" || !question.value) return;
        const context = {
            knowledgeId: props.knowledgeId,
            taskId: active.id,
            question: question.value,
            feedback: feedback.value,
        };
        slot.value = context;
        cleanup(() => {
            if (slot.value === context) slot.value = undefined;
        });
    });

    async function run(repeat: boolean) {
        if (busy.value || !task.value) return;
        busy.value = true;
        error.value = "";
        try {
            if (repeat) {
                reset(await retryLegacy(props.call, task.value.id));
                emit("results", !question.value);
            } else if (await commit()) emit("changed");
        } catch (reason) {
            if (isConflict(reason)) {
                emit("changed");
                emit("reload");
            } else error.value = reason instanceof Error ? reason.message : "操作失败，请重试";
        } finally {
            busy.value = false;
        }
    }

    function advance() {
        feedback.value = undefined;
        selected.value = "";
        emit("results", !question.value);
        window.scrollTo(0, 0);
    }
</script>
<template>
    <template v-if="task">
        <NAlert v-if="error" type="warning">{{ error }}</NAlert>
        <div v-if="question" class="practice-session">
            <PracticeQuestion
                :key="question.key"
                preset
                v-model="selected"
                :question="question"
                :number="task.attempts.length + (feedback ? 0 : 1)"
                :answered="task.attempts.length"
                :total="task.questions.length"
                :disabled="busy || !!pendingId"
                :feedback="feedback"
            />
            <p v-if="feedback" role="status">
                {{ feedback.correct ? "答对了" : "答错了" }} · {{ feedback.explanation }}
            </p>
            <div class="legacy-actions">
                <NButton :disabled="busy" @click="emit('back')">返回学习地图</NButton>
                <NButton v-if="feedback" type="primary" @click="advance">{{
                    task.next_question_key ? "下一题" : "查看本轮结果"
                }}</NButton>
                <NButton v-else type="primary" :disabled="!selected" :loading="busy" @click="run(false)">{{
                    pendingId ? "重试原提交" : "提交本题"
                }}</NButton>
            </div>
        </div>
        <RoundSummary v-else :task="task" :busy="busy" :syncing="syncing" :unlocked="unlocked" @retry="run(true)">
            <NButton @click="emit('back')">返回学习地图</NButton>
        </RoundSummary>
    </template>
</template>
<style scoped>
    .legacy-actions {
        display: flex;
        justify-content: flex-end;
        gap: 12px;
        margin-top: 24px;
    }
</style>
