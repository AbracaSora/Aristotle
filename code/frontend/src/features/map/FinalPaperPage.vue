<script setup lang="ts">
    import { computed, ref, onMounted, watch } from "vue";
    import { ArrowLeft, ArrowRight } from "lucide-vue-next";
    import { NButton, NModal } from "naive-ui";
    import type { CourseCall, Paper } from "./course";
    import PracticeQuestion from "./PracticeQuestion.vue";
    import QuestionAssistant from "../../components/QuestionAssistant.vue";
    import ReviewDisclosure from "../../components/ReviewDisclosure.vue";
    const props = defineProps<{
        paper: Paper;
        knowledgeId: string;
        call: CourseCall;
        busy: boolean;
        retry: boolean;
        direct: boolean;
        displayNumber?: number;
    }>();
    const emit = defineEmits<{ submit: []; back: [] }>();

    // 当前卷的题号和选择由父组件保留，翻题不提交答案。
    const index = defineModel<number>("index", { required: true });
    const choices = defineModel<Record<string, string>>("choices", { required: true });
    const answered = computed(() => props.paper.questions.filter((q) => choices.value[q.key]).length);

    const total = computed(() => props.paper.questions.length);
    const current = computed(() => props.paper.questions[index.value]);
    const firstMissing = computed(() => props.paper.questions.findIndex((q) => !choices.value[q.key]));
    const confirming = ref(false);
    function confirmSubmit() {
        confirming.value = false;
        if (!props.busy && firstMissing.value < 0) emit("submit");
    }

    function option(key: string, id?: string) {
        const q = props.paper.questions.find((q) => q.key === key);
        const text = q?.options.find((o) => o.id === id)?.text;
        return text ? id + "　" + text : id || "未记录";
    }

    const last = computed(() => index.value === total.value - 1);

    // 进入小测、切换题目和交卷后，将焦点移到新内容。
    const stage = ref<HTMLElement>();
    const title = ref<HTMLElement>();
    function focusPage() {
        const target = props.paper.result ? title.value : stage.value;
        target?.focus({ preventScroll: true });
        window.scrollTo(0, 0);
    }
    onMounted(focusPage);
    watch([index, () => props.paper.status], focusPage, { flush: "post" });

    // 交卷后才提供逐题解析和追问。
    const focusedKey = ref("");
    const assistantQuestion = computed(
        () => props.paper.questions.find((q) => q.key === focusedKey.value) ?? props.paper.questions[0],
    );
    const feedback = computed(() =>
        props.paper.result?.feedback.find((f) => f.question_key === assistantQuestion.value?.key),
    );
    const events = computed(() =>
        Array.from(new Map((props.paper?.result?.events ?? []).map((e) => [e.event_id, e])).values()),
    );
</script>
<template>
    <header v-if="paper.result">
        <h2 ref="title" tabindex="-1">
            小测结果<span v-if="displayNumber"> · 第 {{ displayNumber }} 卷</span>
        </h2>
        <QuestionAssistant
            inline
            v-if="assistantQuestion"
            trigger-label="追问解析"
            :key="assistantQuestion.key"
            :chosen="assistantQuestion.options.find((o) => o.id === feedback?.selected_option_id)?.text"
            :stem="assistantQuestion.stem"
            :knowledge-id="knowledgeId"
            :options="assistantQuestion.options.map((o) => o.text)"
            :call="call"
            :correct="feedback?.correct"
            :explanation="feedback?.explanation"
        />
    </header>
    <div v-if="paper.status === 'ready' && current" ref="stage" tabindex="-1" class="practice-stage">
        <div class="practice-session">
            <nav class="paper-numbers" aria-label="小测题号">
                <NButton
                    v-for="(q, i) in paper.questions"
                    :key="q.key"
                    circle
                    :type="index === i ? 'primary' : 'default'"
                    :class="{ answered: choices[q.key] && i !== index }"
                    :aria-current="index === i ? 'step' : undefined"
                    :aria-label="'第 ' + (i + 1) + ' 题，' + (choices[q.key] ? '已答' : '未答')"
                    :disabled="busy"
                    @click="index = i"
                    >{{ i + 1 }}</NButton
                >
            </nav>
            <PracticeQuestion
                :key="current.key"
                v-model="choices[current.key]"
                :question="current"
                :number="index + 1"
                :answered="answered"
                :total="total"
                :disabled="busy || retry"
            />
            <footer class="study-controls">
                <NButton :disabled="busy || index === 0" @click="index--"><ArrowLeft :size="17" />上一题</NButton>
                <NButton
                    v-if="!last"
                    :type="firstMissing >= 0 ? 'primary' : 'default'"
                    :class="{ solid: firstMissing >= 0 }"
                    :disabled="busy"
                    @click="index++"
                >
                    下一题 <ArrowRight :size="17" />
                </NButton>
                <NButton
                    v-if="last && firstMissing >= 0 && firstMissing !== index"
                    class="solid"
                    type="primary"
                    :disabled="busy"
                    @click="index = firstMissing"
                    >补答第 {{ firstMissing + 1 }} 题</NButton
                >
                <NButton
                    v-else-if="last || firstMissing < 0"
                    class="solid"
                    type="primary"
                    :disabled="firstMissing >= 0 || busy"
                    :loading="busy"
                    @click="retry ? emit('submit') : (confirming = true)"
                    >{{ retry ? "重试提交" : "提交整卷" }}</NButton
                >
            </footer>
            <NModal
                v-model:show="confirming"
                preset="dialog"
                title="确认提交试卷？"
                positive-text="确认交卷"
                negative-text="继续检查"
                :show-icon="false"
                @positive-click="confirmSubmit"
                @negative-click="confirming = false"
            >
                已完成全部 {{ total }} 道题。交卷后无法修改答案或重新作答。
            </NModal>
        </div>
    </div>
    <template v-if="paper?.result">
        <p role="status">
            {{ paper.result.passed ? "小测通过" : "小测未通过" }} · {{ Math.round(paper.result.score * 100) }}%
        </p>
        <p>{{ paper.result.learning_feedback.summary }}</p>
        <ul v-if="events.length" aria-label="本次学习记录">
            <li v-for="event in events" :key="event.event_id">
                {{ event.type === "knowledge_mastered" ? "已记录知识点掌握" : "已保存整卷作答" }} ·
                <time :datetime="event.occurred_at">{{ new Date(event.occurred_at).toLocaleString("zh-CN") }}</time>
            </li>
        </ul>
        <ul>
            <li v-for="s in paper.result.learning_feedback.suggestions" :key="s">{{ s }}</li>
        </ul>
        <ReviewDisclosure
            v-for="(f, i) in paper.result.feedback"
            :key="paper.test_id + ':' + f.question_key"
            :title="`第 ${i + 1} 题 · ${f.correct ? '正确' : '错误'}`"
            @focusin="focusedKey = f.question_key"
            @pointerdown="focusedKey = f.question_key"
        >
            <p>{{ paper.questions.find((q) => q.key === f.question_key)?.stem }}</p>
            <div class="review-answers">
                <p :class="{ mistake: !f.correct }">你的答案　{{ option(f.question_key, f.selected_option_id) }}</p>
                <p>正确答案　{{ option(f.question_key, f.answer.option_id) }}</p>
            </div>
            <p><strong>解析</strong>　{{ f.explanation }}</p>
        </ReviewDisclosure>
        <NButton v-if="!direct" type="primary" @click="emit('back')">返回学习地图</NButton>
    </template>
</template>
<style scoped>
    .paper-numbers {
        display: flex;
        gap: 12px;
        justify-content: center;
        margin: 0 0 20px;
    }
    .paper-numbers .answered {
        background: #e4f3ea;
        color: #11624d;
        font-weight: 700;
    }
    .review-answers {
        color: var(--pine);
        margin: 14px 0;
    }
    .review-answers .mistake {
        color: #a33624;
    }
    header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        flex-wrap: wrap;
    }
    h2 {
        font-size: 22px;
        scroll-margin-top: 130px;
        outline: none;
    }
    header {
        margin-bottom: 22px;
    }
    .study-controls .n-button:first-child {
        min-height: 46px;
    }
</style>
