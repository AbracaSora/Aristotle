<script setup lang="ts">
import { createRequestId } from "../../requestId";
import { levelLabels, levelDescriptions } from "../../types";
import QuestionAssistant from "../../components/QuestionAssistant.vue";
import SourceExplorer from "../../components/SourceExplorer.vue";
import { computed, onMounted, ref } from "vue";
import { NButton, NAlert, useMessage } from "naive-ui";
import type { CourseCall, CourseQuestion, CourseFeedback } from "./course";

interface PresetTask {
  id: string; questions: CourseQuestion[]; attempts: CourseFeedback[]; next_question_key: string | null;
}
const props = defineProps<{knowledgeId: string; call: CourseCall; assistantActive: boolean}>();
const emit = defineEmits<{changed: []; materials:[]; back:[]}>();
const task = ref<PresetTask>();
const message = useMessage();
const selected = ref("");
const pendingId = ref("");
const busy = ref(false);
const error = ref("");
const question = computed(() => task.value?.questions.find(q => q.key === task.value?.next_question_key));
const feedback = ref<CourseFeedback & {attempt_id:string}>();
const answeredQuestion = computed(() => task.value?.questions.find(q => q.key === feedback.value?.question_key));
const showSources=ref(false);
const assistantQuestion = computed(() => question.value ?? answeredQuestion.value);

async function run(action: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true;
  error.value = "";
  try { await action(); } catch (e) { error.value = e instanceof Error ? e.message : "练习读取失败，请重试"; }
  finally { busy.value = false; }
}
async function open(repeat: boolean) {
  await run(async () => {
    const current = repeat && task.value ? task.value : await props.call<PresetTask>(
      '/tasks', 'POST', {mode:'practice', knowledge_id:props.knowledgeId},
    );
    if (current.questions.length && !current.next_question_key) {
      task.value = await props.call<PresetTask>('/tasks/' + current.id + '/retry-preset', 'POST');
      message.info("本次为复习模式", { duration: 2500 });
    } else {
      task.value = current;
    }
    selected.value = ""; pendingId.value = ""; feedback.value = undefined;
  });
}
async function submit() {
  const current = question.value;
  const active = task.value;
  if (!current || !active || !selected.value) return;
  await run(async () => {
    pendingId.value ||= createRequestId();
    const result = await props.call<CourseFeedback & {attempt_id:string}>('/tasks/' + active.id + '/attempts','POST',{
      question_key:current.key, selected_option_id:selected.value, submission_id:pendingId.value,
    });
    active.attempts.push(result);
    const done = new Set(active.attempts.map(a => a.question_key));
    active.next_question_key = active.questions.find(q => !done.has(q.key))?.key ?? null;
    feedback.value = result; showSources.value=false;
    selected.value = ""; pendingId.value = ""; emit("changed");
  });
}
onMounted(() => open(false));
</script>
<template>
  <section aria-label="课程预设练习">
    <NAlert v-if="error" type="warning">{{ error }}</NAlert>
    <p v-if="!task && busy" role="status">正在读取题目…</p>
    <NButton v-else-if="!task" @click="open(false)">重新加载题目</NButton>
    <template v-else>
      <QuestionAssistant v-if="assistantActive && assistantQuestion" :key="assistantQuestion.key + (feedback ? '-answered' : '')"
        :knowledge-id="knowledgeId" :stem="assistantQuestion.stem" :options="assistantQuestion.options.map(o=>o.text)"
        :explanation="feedback?.explanation" :attempt-id="feedback?.attempt_id" :previous-stem="question && feedback ? answeredQuestion?.stem : undefined" :call="call" />
      <p>本轮已答 {{task.attempts.length}} / {{task.questions.length}} 题</p>
      <p v-if="feedback" role="status">{{feedback.correct ? '答对了' : '答错了'}} · 正确选项 {{feedback.answer.option_id}}。{{feedback.explanation}}
        <span v-if="answeredQuestion?.bloom_level">本题考查{{levelLabels[answeredQuestion.bloom_level]}}：{{levelDescriptions[answeredQuestion.bloom_level]}}。</span>
      </p>
      <NButton v-if="feedback" text @click="showSources=!showSources">查看本题资料与解释</NButton>
      <SourceExplorer v-if="feedback && showSources" :key="feedback.attempt_id" :knowledge-id="knowledgeId"
        :knowledge-name="answeredQuestion?.stem || knowledgeId"
        :attempt-id="feedback.attempt_id" :call="call" @materials="$emit('materials')"/>
      <form v-if="question" @submit.prevent="submit">
        <fieldset :disabled="busy || !!pendingId"><legend>{{question.stem}}</legend>
          <p v-if="question.bloom_level">认知目标 · {{levelLabels[question.bloom_level]}}：{{levelDescriptions[question.bloom_level]}}。</p>
          <label v-for="o in question.options" :key="o.id"><input v-model="selected" type="radio" name="preset-option" :value="o.id"/> {{o.text}}</label>
        </fieldset>
        <NButton attr-type="submit" :disabled="!selected" :loading="busy">{{pendingId ? '重试提交' : '提交本题'}}</NButton>
      </form>
      <div v-else><h3>本轮练习已完成</h3><p>本轮成绩，答对 {{task.attempts.filter(a => a.correct).length}} / {{task.questions.length}} 题。</p>
        <NButton type="primary" @click="emit('back')">返回学习地图</NButton>
        <NButton :loading="busy" @click="open(true)">重新练习并更新各题结果</NButton>
      </div>
    </template>
  </section>
</template>
<style scoped>
fieldset{border:0;margin:0;padding:0}legend{font-weight:600;margin:8px 0}label{display:block;padding:6px 0}
</style>
