<script setup lang="ts">
import { onBeforeUnmount, ref } from "vue";
import { Bot, X } from "lucide-vue-next";
import type { Job } from "../types";
import type { CourseCall } from "../features/map/course";

const props = defineProps<{
  knowledgeId: string; stem: string; options: string[]; call: CourseCall;
  explanation?: string; attemptId?: string; previousStem?: string;
}>();
const dialog = ref<HTMLDialogElement>();
const busy = ref(false);
const response = ref("");
const sourceStem = ref("");
const error = ref("");
const action = ref("");
const citations = ref<{id:string; title:string; location:string}[]>([]);
let active = true;
let timer: ReturnType<typeof setTimeout>;
onBeforeUnmount(() => { active = false; clearTimeout(timer); });

function display(job: Job, count = 0) {
  if (!active) return;
  if (job.status === "queued" || job.status === "running") {
    if (count >= 120) { fail("等待超时，请稍后重试。"); return; }
    timer = setTimeout(async () => {
      try { display(await props.call<Job>("/jobs/" + job.id), count + 1); }
      catch (e) { fail(e); }
    }, 1000);
    return;
  }
  busy.value = false;
  if (job.status !== "succeeded") { fail(job.result.error || "生成失败，请重试。"); return; }
  response.value = job.result.answer || "当前资料不足，请尝试其他题目。";
  citations.value = job.result.sources ?? [];
}
function fail(e: unknown) {
  if (!active) return;
  busy.value = false;
  error.value = e instanceof Error ? e.message : String(e);
}
async function ask(kind: "hint" | "explain" | "similar") {
  if (busy.value) return;
  action.value = {hint:"给我提示", explain:"解释本题", similar:"AI 生成类似题"}[kind];
  sourceStem.value = kind === "explain" ? props.previousStem || props.stem : props.stem;
  response.value = ""; error.value = ""; citations.value = [];
  if (kind === "explain" && props.explanation) {
    response.value = props.explanation;
    return;
  }
  busy.value = true;
  try {
    const sources = await props.call<{items:{id:string; external_processing_allowed:boolean; source_type:string}[]}>(
      "/retrieval/sources?knowledge_id=" + encodeURIComponent(props.knowledgeId));
    if (!active) return;
    const keys = sources.items.filter(s => s.source_type === "public" && s.external_processing_allowed).slice(0,3).map(s=>s.id);
    if (!keys.length) throw new Error("本知识点暂无可用于生成的公共资料。");
    const prompt = kind === "hint" ? "请用一个启发性问题提示解题的第一步，不要透露答案、正确选项或最终结论。"
      : kind === "similar" ? "请用一道新的选择题举例说明同一解题方法。更换情境或数据，给出题干和选项，暂不展示答案。"
      : "请解释本题的解题思路。";
    const query = Array.from(prompt + "\n原题：" + props.stem + "\n" + props.options.join("；")).slice(0,500).join("");
    const job = await props.call<Job>("/explanations","POST",{
      knowledge_id: props.knowledgeId, source_keys: keys, allow_external: true, query,
      ...(kind === "explain" && props.attemptId ? {attempt_id:props.attemptId} : {}),
    });
    display(job);
  } catch (e) { fail(e); }
}
</script>
<template>
  <button class="assistant-toggle" type="button" aria-label="打开本题助手" aria-haspopup="dialog" @click="dialog?.showModal()"><Bot :size="22"/></button>
  <dialog ref="dialog" class="assistant-dialog" aria-label="本题助手" @click="($event.target === dialog) && dialog?.close()">
    <header><strong>本题助手</strong><button aria-label="关闭本题助手" @click="dialog?.close()"><X :size="18"/></button></header>
    <p class="stem">{{ stem }}</p>
    <div class="choices">
      <button v-if="explanation === undefined || previousStem" :disabled="busy" @click="ask('hint')">给我提示</button>
      <button v-if="explanation !== undefined" :disabled="busy" @click="ask('explain')">{{ previousStem ? "解释上一题" : "解释本题" }}</button>
      <button :disabled="busy" @click="ask('similar')">AI 生成类似题</button>
    </div>
    <div v-if="action" class="reply" aria-live="polite"><strong>{{ action }}</strong><p v-if="sourceStem !== stem" class="stem">{{ sourceStem }}</p>
      <p v-if="busy">正在生成…</p><p v-else-if="error" role="alert">{{ error }}</p><p v-else>{{ response }}</p>
      <small v-for="s in citations" :key="s.id">{{s.title}} · {{s.location}}</small>
    </div>
  </dialog>
</template>
<style scoped>
.assistant-toggle{position:fixed;z-index:12;right:16px;top:46%;display:grid;place-items:center;width:44px;height:44px;border:1px solid #b8d0c4;border-radius:50%;background:#236853;color:white;box-shadow:0 3px 12px #193f3529;cursor:pointer}
.assistant-dialog{position:fixed;inset:auto 16px 12vh auto;width:min(360px,calc(100vw - 32px));max-height:76dvh;box-sizing:border-box;margin:0;padding:18px;border:1px solid #c8d8ce;border-radius:16px;background:#fbfdf9;color:#244437;box-shadow:0 14px 48px #193f3533;overflow:auto}
.assistant-dialog::backdrop{background:#183e321c}.assistant-dialog header{display:flex;align-items:center;justify-content:space-between}.assistant-dialog button{cursor:pointer;background:#edf5ef;color:#265842;border:1px solid #c4d8c9;border-radius:8px;padding:6px 10px}.assistant-dialog header button{display:grid;place-items:center}.choices{display:flex;gap:8px;flex-wrap:wrap}.stem{font-size:.9rem;color:#50685b}.reply{margin-top:16px;border-top:1px solid #d7e2da;padding-top:12px}.reply p{white-space:pre-wrap;line-height:1.65}.reply small{display:block}
</style>
