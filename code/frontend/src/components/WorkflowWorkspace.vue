<script setup lang="ts">
import { computed, ref } from "vue";
import { NButton, NTag, NAlert, NSelect } from "naive-ui";
import type { Scope, LearningContext, TimelineItem, Level } from "../types";
import { levelLabels, stateLabels } from "../types";
const props = defineProps<{
  knowledgeName?: (id: string) => string;
  scopes: Scope[];
  context: LearningContext | null;
  timeline: TimelineItem[];
  loading: boolean;
  compact?: boolean;
  showScope?: boolean;
  directPractice?: boolean;
}>();
const emit = defineEmits<{
  choose: [id: string];
  diagnose: [];
  recommend: [];
  open: [id: string];
  action: [action: string, id: string];
  next: [];
  materials: [];
}>();
const picked = ref<string | null>(null);
const current = computed(() => props.context?.current_task);
const segment = computed(() =>
  props.context?.diagnostic?.segments.find((s) => s.status !== "completed"),
);
const groupedSegments = computed(() => {
  const groups = new Map<Level, { level: Level; answered: number; questions: number; completed: boolean }>();
  for (const item of props.context?.diagnostic?.segments ?? []) {
    const group = groups.get(item.level) ?? { level: item.level, answered: 0, questions: 0, completed: true };
    group.answered += item.answered;
    group.questions += item.question_count;
    group.completed = group.completed && item.status === "completed";
    groups.set(item.level, group);
  }
  return [...groups.values()];
});
const labels: Record<string, string> = {
  recommended: "等待接受",
  accepted: "已接受",
  active: "进行中",
  completed: "已完成",
  skipped: "已跳过",
  superseded: "已更换",
};
</script>
<template>
  <section class="panel workflow-panel">
    <ol v-if="!compact" class="journey">
      <li :class="{ current: !context?.selected_scope }">01 选择范围</li>
      <li :class="{ current: context?.stage === 'diagnosis' }">02 初始诊断</li>
      <li :class="{ current: context?.stage === 'recommendation' }">
        03 学习安排
      </li>
      <li :class="{ current: context?.stage === 'activity' }">04 学习与练习</li>
      <li>05 反馈与复测</li>
    </ol>
    <div v-if="showScope || !compact" class="scope-bar">
      <label>学习范围</label>
      <NSelect id="map-scope" aria-label="学习范围" :value="picked || context?.selected_scope?.id" :options="scopes.map((s) => ({
        label: s.title + (s.published ? '' : '（尚未开放）'),
        value: s.id,
        disabled: !s.published,
      }))
        " @update:value="picked = $event" />
      <NButton :disabled="loading || !picked || picked === context?.selected_scope?.id"
        @click="picked && emit('choose', picked)">确认范围</NButton>
    </div>
    <p v-if="!context?.selected_scope">请选择学习范围。</p>
    <template v-if="context?.selected_scope">
      <p v-if="!directPractice && context.initial_completed">已完成 {{ context.selected_scope.title }} 的章节初诊。</p>
      <div v-if="!directPractice && !context.diagnostic" class="flow-focus">
        <h3>先了解起点</h3>
        <p v-if="context.initial_preview">{{context.selected_scope.title}} · {{context.initial_preview.point_count}} 个知识点，预计 {{context.initial_preview.segment_count}} 段、{{context.initial_preview.question_count}} 题。</p>
        <NButton type="primary" :loading="loading" :disabled="context.initial_preview?.question_count === 0" @click="emit('diagnose')">开始初始诊断</NButton>
        <p v-if="context.initial_preview?.question_count === 0">本章暂无已发布诊断题。</p>
      </div>
      <div v-else-if="!directPractice && context.diagnostic?.status === 'active'" class="flow-focus">
        <h3>
          {{ context.diagnostic.kind === "retest" ? "知识点复测" : context.diagnostic.kind === "legacy" ? "历史测试" : "章节初诊" }} · {{context.diagnostic.question_count}} 题 · {{ context.diagnostic.completed_segments }} /
          {{ context.diagnostic.segments.length }} 段
        </h3>
        <div class="tags">
          <NTag v-for="group in groupedSegments" :key="group.level"
            :type="group.completed ? 'success' : 'default'">{{ levelLabels[group.level] }} · {{
              group.answered }}/{{ group.questions }}</NTag>
        </div>
        <NButton v-if="segment" type="primary" :loading="loading" @click="emit('open', segment.task_id)">继续作答 · {{
          levelLabels[segment.level] }}</NButton>
      </div>
      <template v-else>
        <NAlert v-if="context.last_feedback" type="info" class="notice"><strong>上次反馈</strong> · {{
          context.last_feedback.message }}
          <p v-if="context.last_feedback.state">
            {{ context.last_feedback.state.name }}：{{
              stateLabels[context.last_feedback.state.status]
            }}
            · {{ context.last_feedback.state.evidence_count }} 道有效题
          </p>
        </NAlert>
        <div v-if="current" class="flow-focus">
          <div class="tags">
            <NTag type="success">{{
              current.activity === "material_review" ? "资料复习" : "短关卡练习"
              }}</NTag>
            <NTag>{{ labels[current.lifecycle || ""] }}</NTag>
          </div>
          <h3>
            {{ current.goal?.title }} ·
            {{ current.target_level ? levelLabels[current.target_level] : "按每题认知维度" }}：{{
              current.goal?.description
            }}
          </h3>
          <p>{{ current.reason }}</p>
          <ul class="evidence-facts">
            <li v-for="fact in current.evidence_facts" :key="fact">
              {{ fact }}
            </li>
          </ul>
          <ol class="task-plan">
            <li v-for="step in current.plan" :key="step.kind">
              {{ step.title }}{{ step.required ? "" : "（可选）" }}
            </li>
          </ol>
          <NAlert v-for="warning in current.warnings" :key="warning" type="warning" class="notice">{{ warning }}
          </NAlert>
          <p v-if="current.status === 'content_unavailable'" class="muted">
            当前内容不足，无法开始。可以跳过并等待维护者补充。
          </p>
          <div class="actions">
            <NButton type="primary" :disabled="current.status === 'content_unavailable'" :loading="loading"
              @click="emit('open', current.id)">{{
                current.lifecycle === "recommended"
                  ? "接受安排并开始"
                  : "继续本次学习"
              }}</NButton>
            <NButton :disabled="loading" @click="emit('action', 'replace', current.id)">换一项</NButton>
            <NButton text :disabled="loading" @click="emit('action', 'skip', current.id)">暂时跳过</NButton>
          </div>
        </div>
        <div v-else-if="!directPractice || context.initial_completed" class="flow-focus">
          <NButton type="primary" :loading="loading" @click="
            context.last_feedback?.next_action === 'retest'
              ? emit('next')
              : emit('recommend')
            ">{{
              context.last_feedback?.next_action === "retest"
                ? "开始复测"
                : "生成学习安排"
            }}</NButton>
        </div>
        <p v-else>从学习地图选择已解锁的知识点开始练习。</p>
      </template>
    </template>
    <details v-if="timeline.length" class="history-details">
      <summary>任务轨迹 · 最近 {{ timeline.length }} 项</summary>
      <p v-for="item in timeline.slice(0, 12)" :key="item.id">
        {{ item.goal.title }} · {{ levelLabels[item.goal.level] }} ·
        {{
          item.activity === "material_review"
            ? "资料复习"
            : item.activity === "diagnostic"
              ? "诊断"
              : "练习"
        }}
        · {{ labels[item.status] }}
        <span class="muted">{{
          new Date(item.created_at * 1000).toLocaleString("zh-CN")
          }}</span>
      </p>
    </details>
  </section>
</template>
