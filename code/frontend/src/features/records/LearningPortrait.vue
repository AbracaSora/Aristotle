<script setup lang="ts">
import { ref, watch } from "vue";
import { NButton } from "naive-ui";
import type { loadHistoryStats } from "./historyStats";
import type { CourseCall } from "../map/course";
import { createRequestId } from "../../requestId";
import { generatePortrait, readPortrait, type LearningPortraitSnapshot, type PortraitMetric } from "./portrait";

const props = defineProps<{stats: Awaited<ReturnType<typeof loadHistoryStats>>; call: CourseCall}>();
const portrait = ref<LearningPortraitSnapshot | null>(null);
const loading = ref(false);
const generating = ref(false);
const error = ref("");
const retry = ref(0);
let requestId: string | undefined;
let generation = 0;
watch(() => [props.call, retry.value], async (_, __, invalidate) => {
  const version = ++generation;
  let active = true;
  invalidate(() => { active = false; generation++; });
  portrait.value = null;
  requestId = undefined;
  error.value = "";
  loading.value = true;
  generating.value = false;
  try {
    const result = await readPortrait(props.call);
    if (active && version === generation) portrait.value = result.portrait;
  } catch {
    if (active) error.value = "画像读取失败，请重试。";
  } finally { if (active) loading.value = false; }
}, {immediate:true});
async function generate() {
  if (generating.value) return;
  const version = generation;
  generating.value = true;
  error.value = "";
  requestId ??= createRequestId();
  try {
    const result = await generatePortrait(props.call, requestId);
    if (version === generation) { portrait.value = result.portrait; requestId = undefined; }
  } catch (reason) {
    if (version === generation) error.value = reason instanceof Error ? reason.message : "画像生成失败，请重试。";
  } finally { if (version === generation) generating.value = false; }
}
function percent(value: number) {
  return new Intl.NumberFormat("zh-CN", {style:"percent", maximumFractionDigits:1}).format(value);
}
function describe(items: PortraitMetric[]) {
  return items.map(item => `${item.label}（${item.correct}/${item.total} 道题）`).join("、");
}
</script>
<template>
  <section class="portrait" aria-label="学习画像">
    <header><h2>学习画像</h2><NButton size="small" :loading="generating" :disabled="loading || !stats.total" @click="generate">
      {{portrait ? '重新生成画像' : '为我生成画像'}}
    </NButton></header>
    <p v-if="error" role="alert">{{error}} <NButton v-if="!portrait" text @click="retry++">重新读取</NButton></p>
    <p v-if="loading" role="status">正在读取已保存的画像…</p>
    <div v-else-if="portrait" aria-live="polite">
      <p>累计有效作答 <b>{{portrait.statistics.total}}</b> 次，答对 <b>{{portrait.statistics.correct}}</b> 次，总正确率 <b>{{percent(portrait.statistics.accuracy)}}</b>。</p>
      <dl><dt>表现较好的项目</dt><dd>{{describe(portrait.strengths) || '暂无足够的答对证据'}}</dd>
        <dt>待巩固项目</dt><dd>{{describe(portrait.needs_practice) || '暂无已记录的待巩固项目'}}</dd>
        <dt>下一步练习</dt><dd>{{portrait.next_step}}</dd>
        <template v-if="portrait.preferences.length"><dt>主动选题偏好</dt><dd>{{portrait.preferences.join('、')}}</dd></template>
      </dl>
      <ul><li v-for="item in portrait.limitations" :key="item">{{item}}</li></ul>
      <small>{{new Date(portrait.generated_at).toLocaleString("zh-CN")}} 生成并保存 · {{portrait.window.question_count}} 道不同题目 · 新作答后可重新生成</small>
    </div>
    <p v-else-if="!stats.total">完成第一次作答后即可生成学习画像。</p>
    <p v-else>点击生成并保存基于全部有效作答的学习画像。</p>
  </section>
</template>
<style scoped>
.portrait{grid-column:1/-1;border:1px solid #d8e5dc;border-radius:14px;background:#f7fbf8;padding:16px 20px;color:#284638}
header{display:flex;align-items:center;justify-content:space-between;gap:12px}h2{font-size:1rem;margin:0}
p,dl{font-size:.92rem;line-height:1.65;margin:10px 0}dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px}
dt,small,ul{color:#52695c}dd{margin:0}ul{font-size:.82rem;padding-left:20px;line-height:1.7}
</style>
