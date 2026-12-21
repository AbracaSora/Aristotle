<script setup lang="ts">
    import MasteryPractice from "./MasteryPractice.vue";
    import { changeView } from "./viewChange";
    import { usePresetAnswers } from "./usePresetAnswers";
    import QuestionAssistant from "../../components/QuestionAssistant.vue";
    import { onMounted, nextTick, ref } from "vue";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import RoundSummary from "./RoundSummary.vue";
    import { ArrowRight, CircleCheck, CircleAlert } from "lucide-vue-next";
    import { NButton, NAlert, NCollapseTransition, NSkeleton, useMessage } from "naive-ui";
    import { openPreset, type CourseProgress, type CourseCall } from "./course";

    const props = defineProps<{
        knowledgeId: string;
        call: CourseCall;
        progress?: CourseProgress;
        unlocked?: string[];
        syncing?: boolean;
    }>();
    const emit = defineEmits<{ adaptive: [value: boolean]; changed: []; back: []; results: [visible: boolean] }>();

    // 当前练习与答题状态
    const { task, question, selected, feedback, pendingId, reset, commit } = usePresetAnswers(props.call);
    const message = useMessage();
    const stage = ref<HTMLElement>();

    // 题目切换与选项反馈
    async function advance() {
        const answer = feedback.value;
        if (!answer) return;
        await changeView(() => {
            if (answer !== feedback.value) return;
            feedback.value = undefined;
            selected.value = "";
            if (!task.value?.next_question_key) emit("results", true);
        });
        if (!stage.value) return;
        stage.value.focus({ preventScroll: true });
        window.scrollTo(0, 0);
    }

    async function focusFeedback() {
        await nextTick();
        const verdict = stage.value?.querySelector<HTMLElement>(".verdict");
        if (!verdict) return;
        verdict.focus({ preventScroll: true });
        // 等折叠面板展开后再定位，避免解析被底部操作栏挡住。
        const transitions = verdict.parentElement?.getAnimations() ?? [];
        await Promise.allSettled(transitions.map((transition) => transition.finished));
        if (verdict.matches(":focus")) verdict.scrollIntoView({ block: "nearest", behavior: "instant" });
    }

    // 练习加载与错误处理
    const busy = ref(false);
    const error = ref("");

    async function run(action: () => Promise<void>) {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        try {
            await action();
        } catch (e) {
            error.value = e instanceof Error ? e.message : "练习读取失败，请重试";
        } finally {
            busy.value = false;
        }
    }

    async function open(repeat: boolean) {
        await run(async () => {
            const result = await openPreset(props.call, props.knowledgeId, repeat ? task.value : undefined);
            reset(result.task);
            emit("adaptive", result.task.policy_version === "mastery-v4");
            emit("results", false);
            if (result.review) message.info("本次为复习模式", { duration: 2500 });
        });
    }

    async function submit() {
        await run(async () => {
            if (!(await commit())) return;
            emit("changed");
            void focusFeedback();
        });
    }

    onMounted(() => open(false));
</script>
<template>
    <section ref="stage" tabindex="-1" class="practice-stage" aria-label="课程预设练习">
        <NAlert v-if="error" type="warning">{{ error }}</NAlert>
        <div v-if="!task && busy" role="status">
            正在读取题目…
            <NSkeleton :repeat="4" height="48px" :sharp="false" style="margin-top: 12px" />
        </div>
        <NButton v-else-if="!task" @click="open(false)">重新加载题目</NButton>
        <MasteryPractice
            v-else-if="task.policy_version === 'mastery-v4'"
            :initial="task"
            :call="call"
            :knowledge-id="knowledgeId"
            @changed="emit('changed')"
            @results="emit('results', $event)"
            @back="emit('back')"
        />
        <template v-else>
            <div v-if="question" class="practice-session" :key="task.id + question.key">
                <form id="preset-answer" @submit.prevent="submit">
                    <PracticeQuestion
                        preset
                        v-model="selected"
                        :question="question"
                        :number="task.questions.indexOf(question) + 1"
                        :answered="task.attempts.length"
                        :total="task.questions.length"
                        :disabled="busy || !!pendingId"
                        :feedback="feedback"
                    />
                </form>
                <NCollapseTransition :show="!!feedback">
                    <div
                        v-if="feedback"
                        tabindex="-1"
                        role="status"
                        class="verdict"
                        :class="{ miss: !feedback.correct }"
                    >
                        <component :is="feedback.correct ? CircleCheck : CircleAlert" :size="22" aria-hidden="true" />
                        <div>
                            <strong>{{ feedback.correct ? "答对了！" : "答错了" }}</strong>
                            <span v-if="!feedback.correct">你选了 {{ feedback.selected_option_id }}，</span>
                            <span>正确选项 {{ feedback.answer.option_id }}</span>
                            <p v-if="feedback.explanation">{{ feedback.explanation }}</p>
                        </div>
                    </div>
                </NCollapseTransition>
                <div class="study-controls">
                    <QuestionAssistant
                        inline
                        :trigger-label="feedback ? '追问解析' : '获取提示'"
                        :key="question.key"
                        :knowledge-id="knowledgeId"
                        :stem="question.stem"
                        :options="question.options.map((o) => o.text)"
                        :chosen="question.options.find((o) => o.id === feedback?.selected_option_id)?.text"
                        :correct="feedback?.correct"
                        :explanation="feedback?.explanation"
                        :attempt-id="feedback?.attempt_id"
                        :call="call"
                    />
                    <NButton v-if="feedback" type="primary" class="solid" @click="advance">
                        {{ task.next_question_key ? "下一题" : "查看本轮结果" }} <ArrowRight :size="17" />
                    </NButton>
                    <NButton
                        v-else
                        form="preset-answer"
                        attr-type="submit"
                        type="primary"
                        class="solid"
                        :loading="busy"
                        :disabled="!selected || busy"
                    >
                        {{ busy ? "提交中…" : pendingId ? "重试提交" : "提交本题" }}
                        <ArrowRight v-if="!busy" :size="17" />
                    </NButton>
                </div>
            </div>
            <RoundSummary
                v-else
                :task="task"
                :busy="busy"
                :progress="progress"
                :syncing="syncing"
                :unlocked="unlocked"
                @back="emit('back')"
                @retry="open(true)"
            />
        </template>
    </section>
</template>
