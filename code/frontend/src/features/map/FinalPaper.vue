<script setup lang="ts">
import QuestionAssistant from "../../components/QuestionAssistant.vue";
import { createRequestId } from "../../requestId";
import { computed, onMounted, onBeforeUnmount, ref } from "vue";
import { NButton, NAlert } from "naive-ui";
import type { CourseCall, CourseQuestion, CourseFeedback } from "./course";
interface PaperRef {test_id:string; version:number; status:string}
interface Paper extends PaperRef {
  questions:CourseQuestion[]; error:{message:string}|null;
  result:{score:number; passed:boolean; feedback:CourseFeedback[]; events:{event_id:string;type:"ai_test_submitted"|"knowledge_mastered";occurred_at:string}[]; learning_feedback:{summary:string;suggestions:string[];source:"ai"|"rule"}}|null;
}
const props = defineProps<{knowledgeId:string; eligible:boolean; assistantActive:boolean; call:CourseCall}>();
const emit = defineEmits<{changed:[]; back:[]}>();
const sheets=ref<PaperRef[]>([]), paper=ref<Paper>(), choices=ref<Record<string,string>>({});
const focusedKey = ref("");
const assistantQuestion = computed(() => paper.value?.questions.find(q => q.key === focusedKey.value) ?? paper.value?.questions[0]);
const nextOffset = ref(0), total = ref(0);
const events=computed(()=>Array.from(new Map((paper.value?.result?.events ?? []).map(e=>[e.event_id,e])).values()));
const busy=ref(false), error=ref(""), submission=ref(""), createId=ref("");
let timer: ReturnType<typeof setTimeout> | undefined;
let alive=true;
let detailRequest = 0;
const path='/knowledge-points/'+encodeURIComponent(props.knowledgeId)+'/ai-tests';
async function run(action:()=>Promise<void>) {
  if (busy.value) return;
  busy.value=true; error.value="";
  try { await action(); } catch(e) { if(alive) error.value=e instanceof Error?e.message:"小测读取失败"; }
  finally { busy.value=false; }
}
async function read(id:string) {
  clearTimeout(timer);
  const request = ++detailRequest;
  let result: Paper;
  try {
    result = await props.call<Paper>('/ai-tests/' + id);
  } catch (cause) {
    if (!alive || request !== detailRequest) return;
    if (paper.value?.status === "generating" && paper.value.test_id !== id) schedulePoll(paper.value.test_id);
    throw cause;
  }
  if (!alive || request !== detailRequest) return;
  if (paper.value?.test_id !== id) { choices.value={}; submission.value=""; }
  paper.value=result;
  sheets.value=[result,...sheets.value.filter(x=>x.test_id!==id)].sort((a,b)=>b.version-a.version);
  if (result.status === "generating") schedulePoll(id);
}
function schedulePoll(id: string) {
  timer = setTimeout(() => {
    if (!alive || paper.value?.test_id !== id) return;
    void read(id).catch(cause => {
      if (alive && paper.value?.test_id === id) {
        error.value = cause instanceof Error ? cause.message : "小测状态暂时无法读取";
      }
    });
  }, 1500);
}
async function listPage(offset: number) {
  const rows = await props.call<{ items: PaperRef[]; total: number; offset: number }>(
    path + '?limit=20&offset=' + offset);
  if (!alive) return;
  const byId = new Map((offset ? sheets.value : []).map(sheet => [sheet.test_id, sheet]));
  for (const sheet of rows.items) byId.set(sheet.test_id, sheet);
  if (paper.value && byId.has(paper.value.test_id)) byId.set(paper.value.test_id, paper.value);
  sheets.value = [...byId.values()].sort((a, b) => b.version - a.version);
  total.value = rows.total;
  nextOffset.value = rows.items.length ? rows.offset + rows.items.length : rows.total;
}
async function load() {
  // A failed page request or detail read must not reset the selected paper.
  if (paper.value) { await read(paper.value.test_id); return; }
  await listPage(0);
  if (alive && sheets.value.length) await read(sheets.value[0].test_id);
}
async function create() {
  await run(async()=>{
    createId.value ||=createRequestId();
    const row=await props.call<PaperRef>(path,'POST',{request_id:createId.value,rules:{question_count:5,pass_score:0.8}});
    await listPage(0); await read(row.test_id); createId.value="";
  });
}
async function submit() {
  const current=paper.value;
  if(!current || current.questions.some(q=>!choices.value[q.key])) return;
  await run(async()=>{
    submission.value ||= createRequestId();
    const result=await props.call<NonNullable<Paper['result']>>('/ai-tests/'+current.test_id+'/submit','POST',{
      submission_id:submission.value,answers:current.questions.map(q=>({question_key:q.key,selected_option_id:choices.value[q.key]})),
    });
    current.result=result; current.status='submitted'; submission.value=""; emit("changed"); await read(current.test_id);
  });
}
onMounted(()=>run(load));
onBeforeUnmount(()=>{alive=false;clearTimeout(timer);});
</script>
<template><section aria-label="最终小测">
  <h4>最终小测</h4>
  <QuestionAssistant v-if="assistantActive && assistantQuestion" :key="assistantQuestion.key + paper?.status"
    :stem="assistantQuestion.stem" :knowledge-id="knowledgeId" :options="assistantQuestion.options.map(o=>o.text)"
    :call="call" :correct="paper?.result?.feedback.find(f=>f.question_key===assistantQuestion?.key)?.correct" :explanation="paper?.result?.feedback.find(f=>f.question_key===assistantQuestion?.key)?.explanation" />
  <NAlert v-if="error" type="warning">{{error}} <NButton text :disabled="busy" @click="run(load)">刷新试卷</NButton></NAlert>
  <p v-if="paper?.status==='generating'" role="status">正在生成小测…</p>
  <p v-if="paper?.error">{{paper.error.message}}</p>
  <form v-if="paper?.status==='ready'" @submit.prevent="submit">
    <fieldset v-for="q in paper.questions" :key="q.key" @focusin="focusedKey=q.key" @pointerdown="focusedKey=q.key" :disabled="busy || !!submission">
      <legend>{{q.stem}}</legend><label v-for="o in q.options" :key="o.id">
        <input v-model="choices[q.key]" type="radio" :name="q.key" :value="o.id"> {{o.text}}</label>
    </fieldset>
    <NButton attr-type="submit" :loading="busy" :disabled="paper.questions.some(q=>!choices[q.key])">{{submission?'重试提交':'提交整卷'}}</NButton>
  </form>
  <template v-if="paper?.result"><NButton @click="emit('back')">返回学习地图</NButton><p role="status">{{paper.result.passed?'小测通过':'小测未通过'}} · {{Math.round(paper.result.score*100)}}%</p>
    <p>{{paper.result.learning_feedback.summary}}</p>
    <ul v-if="events.length" aria-label="本次学习记录"><li v-for="event in events" :key="event.event_id">
      {{event.type==="knowledge_mastered"?"已记录知识点掌握":"已保存整卷作答"}} ·
      <time :datetime="event.occurred_at">{{new Date(event.occurred_at).toLocaleString("zh-CN")}}</time>
    </li></ul><ul><li v-for="s in paper.result.learning_feedback.suggestions" :key="s">{{s}}</li></ul>
    <details v-for="(f,i) in paper.result.feedback" :key="f.question_key" @focusin="focusedKey=f.question_key" @pointerdown="focusedKey=f.question_key"><summary>第 {{i+1}} 题 · {{f.correct?'正确':'错误'}}</summary><p>{{paper.questions[i]?.stem}} · 正确选项 {{f.answer.option_id}}。{{f.explanation}}</p></details>
  </template>
  <NButton v-if="eligible && !sheets.some(s=>['generating','ready'].includes(s.status))" :loading="busy" @click="create">生成最终小测（5 题，80% 通过）</NButton>
  <nav v-if="sheets.length>1" aria-label="历史试卷"><NButton v-for="s in sheets" :key="s.test_id" :disabled="busy" @click="run(()=>read(s.test_id))" :aria-current="paper?.test_id === s.test_id ? 'true' : undefined">第 {{s.version}} 卷</NButton>
    <NButton v-if="nextOffset < total" :loading="busy" @click="run(()=>listPage(nextOffset))">加载更早试卷</NButton>
  </nav>
</section></template>
<style scoped>fieldset{border:0;padding:0;margin:12px 0}label{display:block;padding:5px 0}</style>
