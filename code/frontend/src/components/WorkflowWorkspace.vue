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
const encouragement = computed(() => {
  const context = props.context;
  if (!context?.selected_scope) return "先选择一个学习范围，今天只完成一个小步骤。";
  if (context.diagnostic?.status === "active") {
    const completed = context.diagnostic.completed_segments;
    return completed
      ? `已经完成 ${completed} 段诊断，继续收集下一组证据。`
      : "先完成这一小段诊断，系统会据此安排下一步。";
  }
  if (current.value?.lifecycle === "recommended") {
    return "这项安排只需要几分钟，完成后就能看到更具体的反馈。";
  }
  if (current.value?.lifecycle === "active") {
    return "按自己的节奏完成当前任务；遇到困难可以查看资料或更换安排。";
  }
  if (context.last_feedback?.state?.status === "provisional") {
    return `你已经为${context.last_feedback.state.name}积累了多题证据，可以继续尝试新的认知活动。`;
  }
  return "准备好后生成下一项学习安排，系统会说明推荐依据。";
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
    <div v-if="!compact" class="section-heading">
      <div>
        <h2>从诊断到学习，再用证据检验</h2>
      </div>
      <NTag type="success">规则编排 · 演示内容</NTag>
    </div>
    <NAlert type="success" class="motivation" role="status">{{ encouragement }}</NAlert>
    <ol v-if="!compact" class="journey">
      <li :class="{ current: !context?.selected_scope }">01 选择范围</li>
      <li :class="{ current: context?.stage === 'diagnosis' }">02 初始诊断</li>
      <li :class="{ current: context?.stage === 'recommendation' }">
        03 学习安排
      </li>
      <li :class="{ current: context?.stage === 'activity' }">04 学习与练习</li>
      <li>05 反馈与复测</li>
    </ol>
    <div v-if="!compact" class="scope-bar">
      <label>学习范围</label>
      <NSelect aria-label="学习范围" :value="picked || context?.selected_scope?.id" :options="scopes.map((s) => ({
        label: s.title + (s.published ? '' : '（尚未开放）'),
        value: s.id,
        disabled: !s.published,
      }))
        " @update:value="picked = $event" />
      <NButton :disabled="loading || !picked || picked === context?.selected_scope?.id"
        @click="picked && emit('choose', picked)">确认范围</NButton>
    </div>
    <p class="muted">
      {{
        context?.selected_scope?.description ||
        "请选择已开放范围开始。切换范围保留已有作答和私人资料。"
      }}
    </p>
    <template v-if="context?.selected_scope">
      <p v-if="context.initial_completed">已完成 {{ context.selected_scope.title }} 的章节初诊。</p>
      <details v-if="context.diagnostic?.missing?.length">
        <summary>本轮缺题的知识点与认知维度（{{ context.diagnostic.missing.length }} 项）</summary>
        <ul><li v-for="item in context.diagnostic.missing" :key="item.knowledge_id + item.level">
          {{ knowledgeName?.(item.knowledge_id) || item.knowledge_id }} · {{ levelLabels[item.level] }}
        </li></ul>
      </details>
      <div v-if="!context.diagnostic" class="flow-focus">
        <h3>先了解起点</h3>
        <p v-if="context.initial_preview">{{context.selected_scope.title}} · {{context.initial_preview.point_count}} 个知识点，预计 {{context.initial_preview.segment_count}} 段、{{context.initial_preview.question_count}} 题。按当前已发布题库计算。</p>
        <p>
          按知识点和认知维度分段收集证据。诊断阶段可以探测先修尚未满足的知识点，之后的学习安排会遵循先修关系。
        </p>
        <NButton type="primary" :loading="loading" :disabled="context.initial_preview?.question_count === 0" @click="emit('diagnose')">开始初始诊断</NButton>
        <p v-if="context.initial_preview?.question_count === 0">本章暂无已发布诊断题。</p>
        <NButton text @click="emit('materials')">先整理自己的讲义</NButton>
      </div>
      <div v-else-if="context.diagnostic.status === 'active'" class="flow-focus">
        <h3>
          {{ context.diagnostic.kind === "retest" ? "知识点复测" : context.diagnostic.kind === "legacy" ? "历史测试" : "章节初诊" }} · {{context.diagnostic.question_count}} 题 · {{ context.diagnostic.completed_segments }} /
          {{ context.diagnostic.segments.length }} 段
        </h3>
        <div class="tags">
          <NTag v-for="group in groupedSegments" :key="group.level"
            :type="group.completed ? 'success' : 'default'">{{ levelLabels[group.level] }} · {{
              group.answered }}/{{ group.questions }}</NTag>
        </div>
        <p class="muted">{{ context.diagnostic.notice }}</p>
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
            {{ levelLabels[current.target_level] }}：{{
              current.goal?.description
            }}
          </h3>
          <p>{{ current.reason }}</p>
          <ul class="evidence-facts">
            <li v-for="fact in current.evidence_facts" :key="fact">
              {{ fact }}
            </li>
          </ul>
          <details class="provenance">
            <summary>查看推荐依据与来源</summary>
            <p>策略版本：{{ current.policy_version }}</p>
            <p>
              编排：{{ current.implementation?.orchestration || "规则基线" }} ·
              内容：{{ current.implementation?.content || "演示内容" }} ·
              模型：{{ current.implementation?.llm || "未调用模型" }}
            </p>
            <p class="muted">推荐理由和上方证据事实来自当前账号的学习记录；题目与资料会显示各自的版本或来源位置。</p>
          </details>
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
        <div v-else class="flow-focus">
          <h3>
            {{
              context.last_feedback?.next_action === "retest"
                ? "复习之后，用作答证据检验"
                : "看看下一步适合学什么"
            }}
          </h3>
          <p>
            依据薄弱知识、证据缺口、认知活动和先修关系，给出可解释的安排。推荐后由你选择接受、更换或跳过。
          </p>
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
