<script setup lang="ts">
import { sourceLocation } from "../../sourceLocation";
import { computed, ref, watch } from "vue";
import { NButton, NAlert, NRadio, NRadioGroup } from "naive-ui";
import { Check } from "lucide-vue-next";
import type { PendingSubmission, Task } from "../../types";
import QuestionAssistant from "../../components/QuestionAssistant.vue";
import SourceExplorer from "../../components/SourceExplorer.vue";
const props = defineProps<{
  show: boolean;
  review?: boolean;
  pointPractice?: boolean;
  task: Task | null;
  submitting: boolean;
  loading: boolean;
  error: string;
  pending: PendingSubmission | null;
  call?: <T>(path: string, method?: string, body?: unknown) => Promise<T>;
}>();
const emit = defineEmits<{
  "update:show": [show: boolean];
  submit: [key: string, answer: string];
  nextTask: [];
  backMap: [];
  complete: [];
  rebuild: [];
  materials: [];
}>();
const index = ref(0),
  selected = ref<string | null>(null),
  finished = ref(false);
const explanationOpen = ref(false);
const drafts = new Map<string, string>();
const question = computed(() => props.task?.questions[index.value]);
const reviewAnswers = ref<Record<string, string>>({});
const savedAnswer = computed(() => props.task?.attempts.find(a => a.question_key === question.value?.key));
const feedback = computed(() => {
  const saved = savedAnswer.value;
  if (!props.review || !saved) return saved;
  const answer = reviewAnswers.value[saved.question_key];
  return answer ? { ...saved, selected: answer, correct: answer === saved.answer } : undefined;
});
function reviewKey() { return "aristotle-review:" + props.task?.id; }
function submitAnswer() {
  if (!selected.value || !question.value) return;
  if (!props.review) return emit("submit", question.value.key, selected.value);
  reviewAnswers.value[question.value.key] = selected.value;
  localStorage.setItem(reviewKey(), JSON.stringify(reviewAnswers.value));
}
const uncertain = computed(
  () =>
    (props.pointPractice || props.pending?.taskId === props.task?.id) &&
    props.pending?.questionKey === question.value?.key,
);
const score = computed(
  () => props.task?.attempts.filter((a) => a.correct).length || 0,
);
const firstMissing = computed(() => props.task?.questions.findIndex(q => props.review
  ? !reviewAnswers.value[q.key]
  : !props.task?.attempts.some(a => a.question_key === q.key)) ?? -1);
function currentSelection() {
  if (uncertain.value) return props.pending?.selected ?? null;
  return feedback.value?.selected || (!props.review && drafts.get(question.value?.key || "")) || null;
}
function initialize() {
  if (props.review) {
    try { reviewAnswers.value = JSON.parse(localStorage.getItem(reviewKey()) || "{}") || {}; }
    catch { reviewAnswers.value = {}; }
    if (props.task?.questions.every(q => reviewAnswers.value[q.key])) {
      reviewAnswers.value = {};
      localStorage.removeItem(reviewKey());
    }
  }
  const pendingIndex = !props.review && props.pending
    ? props.task?.questions.findIndex(q => q.key === props.pending?.questionKey) ?? -1 : -1;
  const first = pendingIndex >= 0 ? pendingIndex : firstMissing.value;
  finished.value = false;
  index.value = first >= 0 ? first : Math.max(0, (props.task?.questions.length ?? 1) - 1);
  selected.value = currentSelection();
}
watch(
  () => props.show,
  (open) => {
    if (open) initialize();
  },
);
watch(
  () => props.task?.id,
  () => {
    if (props.show) initialize();
  },
);
watch(
  () => question.value?.key,
  (_, previous) => {
    if (previous && selected.value) drafts.set(previous, selected.value);
    explanationOpen.value = false;
    selected.value = currentSelection();
  },
);
function next() {
  if (firstMissing.value >= 0) {
    index.value = index.value + 1 < (props.task?.questions.length ?? 0) ? index.value + 1 : firstMissing.value;
  } else if (props.review) {
    finished.value = true;
  } else {
    emit("complete");
  }
}
</script>

<template>
  <section v-if="show" class="practice-page" aria-label="独立答题页面">
    <header class="section-heading"><div class="practice-heading"><h1>{{ task?.goal?.title || '答题练习' }}</h1></div><NButton size="small" quaternary :disabled="submitting || loading" @click="emit('update:show', false)">返回学习空间</NButton></header>
    <template v-if="task">
      <NAlert v-if="error" type="warning" class="notice" role="alert">{{
        error
      }}</NAlert>
      <div v-if="pointPractice && !review && task.lifecycle === 'completed'" class="completion">
        <h2>知识点练习已完成</h2>
        <p>答对 {{ score }} / {{ task.questions.length }} 题。</p>
        <NButton type="primary" @click="emit('backMap')">返回学习地图</NButton>
      </div>
      <template v-else-if="!review && task.lifecycle === 'completed' && task.feedback">
        <div class="completion">
          <Check :size="38" />
          <h2>
            {{
              task.activity === "diagnostic"
                ? (task.assessment_kind === "retest" ? "本段复测已完成" : "本段诊断已完成")
                : task.activity === "material_review"
                  ? "复习已记录"
                  : "本次学习已完成"
            }}
          </h2>
          <p>{{ task.feedback.message }}</p>
          <p v-if="task.feedback.answered">
            本段答对 {{ task.feedback.correct }} /
            {{ task.feedback.answered }} 题。
          </p>
          <p v-if="task.feedback.state">
            {{ task.feedback.state.name }} ·
            {{ task.feedback.state.evidence_count }} 道题参与评估
          </p>
          <div class="actions completion-actions">
            <NButton @click="emit('backMap')">返回学习地图</NButton>
            <NButton type="primary" :loading="loading" :disabled="loading" @click="emit('nextTask')">{{
              task.feedback.next_action === "diagnostic_next"
                ? (task.assessment_kind === "retest" ? "继续下一段复测" : "继续下一段诊断")
                : task.feedback.next_action === "retest"
                  ? "开始复测"
                  : task.feedback.next_action === "chapter_initial" ? "开始章节初诊" : "查看下一步安排"
            }}</NButton>

          </div>
        </div>
      </template>
      <template v-else-if="!task.questions.length">
        <NAlert type="info" class="notice">{{ task.reason }}</NAlert>
        <article v-for="r in task.resources" :key="r.id" class="task-material">
          <p v-if="r.unavailable">{{ r.reason }}</p>
          <template v-else>
            <h3>{{ r.title }}</h3>
            <p class="material-text">{{ r.text }}</p>
            <p v-if="sourceLocation(r.location)" class="muted">{{ sourceLocation(r.location) }}</p>
          </template>
        </article>
        <NButton v-if="task.status === 'material_review'" type="primary" :loading="loading" @click="emit('complete')">
          已完成复习，查看反馈
        </NButton>
      </template>
      <div v-else-if="review && finished" class="completion">
        <h2>本次复习已完成</h2>
        <p>答对 {{ task.attempts.filter(a => reviewAnswers[a.question_key] === a.answer).length }} / {{ task.questions.length }} 题。</p>
        <NButton type="primary" @click="emit('backMap')">返回学习地图</NButton>
      </div>
      <template v-else-if="question">
        <QuestionAssistant v-if="call" :key="question.key + (feedback ? '-answered' : '')" :stem="question.prompt"
          :knowledge-id="question.knowledge_id" :options="question.options" :call="call"
          :correct="feedback?.correct" :explanation="feedback?.explanation" :attempt-id="feedback?.id" />
        <p class="quiz-top" aria-label="答题进度">{{ index + 1 }} / {{ task.questions.length }}</p>
        <div v-if="task.questions.length > 1" class="actions"><NButton v-for="(item, i) in task.questions" :key="item.key" :type="i === index ? 'primary' : 'default'" :disabled="submitting || loading || !!pending" @click="index = i">{{ i + 1 }}</NButton></div><h2 class="question">{{ question.prompt }}</h2>
        <NAlert v-if="question.status !== 'published' && !feedback" type="warning" class="notice">
          此版本已停用，请重建诊断或更换任务，原作答保留。<NButton text @click="emit('rebuild')">重建 / 更换任务</NButton>
        </NAlert>
        <NRadioGroup v-model:value="selected" :disabled="!!feedback ||
          submitting ||
          uncertain ||
          question.status !== 'published'
          " class="answers" aria-label="选择答案">
          <NRadio v-for="option in question.options" :key="option" :value="option">{{ option }}</NRadio>
        </NRadioGroup>
        <NAlert v-if="feedback" class="feedback" :type="feedback.correct ? 'success' : 'warning'" :title="feedback.correct ? '回答正确' : '正确答案：' + feedback.answer
          ">{{ feedback.explanation }}</NAlert>
        <p v-if="uncertain && !feedback" class="muted">
          提交未确认，请点击「重试保存」。
        </p>
        <div class="dialog-actions">
          <NButton v-if="!feedback" type="primary" :disabled="loading || !selected || question.status !== 'published'"
            :loading="submitting" @click="submitAnswer">{{ uncertain ? "重试保存" :
              "提交答案" }}</NButton>
          <NButton v-else type="primary" :disabled="loading || submitting" :loading="loading" @click="next">{{
            firstMissing < 0 ? "完成并查看结果" : "下一题"
          }}</NButton>
        </div>
        <details v-if="feedback && call" :open="explanationOpen" class="history-details"
          @toggle="explanationOpen = ($event.target as HTMLDetailsElement).open">
          <summary>相关资料</summary>
          <SourceExplorer v-if="explanationOpen" :key="feedback.id" :knowledge-id="question.knowledge_id"
            :knowledge-name="task.goal?.title || question.knowledge_id" :attempt-id="feedback.id" :call="call"
            @materials="emit('update:show', false); emit('materials')" />
        </details>
      </template>
    </template>
  </section>
</template>

<style scoped>
.practice-page { max-width: 1000px; margin: 0 auto; padding: 16px 0 32px; }
.section-heading { margin-bottom: 18px; gap: 12px; }
.practice-heading { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
.practice-heading h1 { font-size: 22px; line-height: 1.4; margin: 0; }
.practice-page > p { margin: 24px 0; }
.history-details { margin: 28px 0; }
.quiz-top { margin: 16px 0 12px; font-size: 13px; }
.actions { flex-wrap: wrap; gap: 14px; margin: 12px 0 24px; }
.question { margin: 28px 0 36px; line-height: 1.85; }
.answers { gap: 22px; }
.answers :deep(.n-radio) { padding: 20px 18px; }
.quiz-source { margin-top: 32px; }
.feedback { margin-top: 32px; }
.dialog-actions { margin-top: 44px; }
@media (max-width: 600px) {
  .section-heading { margin-bottom: 16px; align-items: center; }
  .practice-heading { gap: 6px; }
  .practice-heading h1 { font-size: 19px; }
  .question { margin: 30px 0; }
  .answers { gap: 18px; }
}
</style>
