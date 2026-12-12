<script setup lang="ts">
import { sourceLocation } from "./sourceLocation";
import { computed, defineAsyncComponent, onMounted, ref, watch } from "vue";
import {
  NConfigProvider,
  NDropdown,
  NButton,
  NTag,
  NAlert,
  NEmpty,
  NPopconfirm,
  NSelect,
  NInput,
  NCheckbox,
  zhCN,
} from "naive-ui";
import {
  Layers,
  LogOut,
  RefreshCw,
  PanelLeftOpen,
  PanelLeftClose,
} from "lucide-vue-next";
import HistoryStats from "./features/records/HistoryStats.vue";
import HistoryList from "./features/records/HistoryList.vue";
import CurriculumMap from "./features/map/CurriculumMap.vue";
import LoginPanel from "./components/LoginPanel.vue";
import PracticePage from "./features/practice/PracticePage.vue";
import MaterialDialog from "./components/MaterialDialog.vue";
import { useLearning } from "./useLearning";
import { useWorkflow } from "./useWorkflow";
import WorkflowWorkspace from "./components/WorkflowWorkspace.vue";
import MaterialImportPanel from "./components/MaterialImportPanel.vue";
import { useMessage } from "naive-ui";
import KnowledgeAiTestEntry from "./components/KnowledgeAiTestEntry.vue";
import SourceExplorer from "./components/SourceExplorer.vue";
import type { CourseProgress } from "./features/map/course";
const ManagementConsole = defineAsyncComponent(
  () => import("./components/ManagementConsole.vue"),
);
import { levelLabels } from "./types";
import type { Material, Task } from "./types";
const theme = {
  common: {
    primaryColor: "#208064",
    primaryColorHover: "#176b53",
    primaryColorPressed: "#125640",
    successColor: "#208064",
    borderRadius: "9px",
  },
};
const learning = useLearning();
const workflow = useWorkflow(learning);
const { scopes, context, timeline, reports, loading: flowLoading } = workflow;
const reportKey = ref(""),
  reportCategory = ref("answer"),
  reportText = ref("");
const {
  user,
  graph,
  state,
  history,
  materials,
  task,
  error,
  busy,
  submitting,
  mutating,
  pendingSubmission,
} = learning;
const page = ref("学习地图"),
  quizOpen = ref(false),
  materialOpen = ref(false);
const immersive = quizOpen;
const sidebarExpanded = ref(false);
function homePage() {
  return user.value?.role === "admin"
    ? "系统管理"
    : user.value?.role === "maintainer"
      ? "内容工作台"
      : "学习地图";
}
const knowledgeOptions = computed(() =>
  (graph.value?.nodes || []).map((node) => ({
    label: node.name,
    value: node.id,
  })),
);
function knowledgeName(id: string) {
  return graph.value?.nodes.find((node) => node.id === id)?.name || id;
}
async function start() {
  if (submitting.value || busy.value || flowLoading.value) return;
  if (!context.value?.selected_scope) {
    page.value = homePage();
    error.value = "请先选择学习范围。";
    return;
  }
  if (
    !context.value.diagnostic ||
    context.value.diagnostic.status === "active"
  ) {
    page.value = "学习安排";
    if (!context.value.diagnostic) await workflow.begin();
    const segment = context.value.diagnostic?.segments.find(
      (s) => s.status !== "completed",
    );
    if (segment) await openTask(segment.task_id);
    return;
  }
  await workflow.recommend();
  page.value = "学习安排";
}
async function openTask(id: string) {
  if (await workflow.open(id)) quizOpen.value = true;
}
async function nextStep() {
  page.value = "学习安排";
  quizOpen.value = false;
  if (await workflow.next()) quizOpen.value = true;
}
async function refreshAll() {
  await learning.refresh();
  await workflow.run(async () => {
    await workflow.reload();
    if (
      task.value?.scope_id === context.value?.selected_scope?.id &&
      task.value
    )
      learning.task.value = await learning.call(`/tasks/${task.value.id}`);
  });
}
const mapKnowledgeTarget = ref("");
const mapProgress = ref<CourseProgress>();
const openingPoint = ref(false);
const mapSegments = ref<Task[]>([]);
const mapReview = ref(false);
const pointTasks = computed(() => page.value === "学习地图" ? mapSegments.value : []);
const practiceTask = computed(() => {
  const parts = pointTasks.value;
  if (!parts.length) return task.value;
  const attempts = parts.flatMap(part => part.attempts);
  const complete = parts.every(part => part.lifecycle === "completed");
  return {
    ...parts[0],
    questions: parts.flatMap(part => part.questions),
    attempts,
    lifecycle: complete ? "completed" : "active",
    feedback: complete ? parts[parts.length - 1].feedback : null,
  };
});
function rememberSegment(updated: Task) {
  const i = mapSegments.value.findIndex(part => part.id === updated.id);
  if (i >= 0) mapSegments.value[i] = updated;
}
async function submitPractice(key: string, answer: string) {
  const owner = pointTasks.value.find(part => part.questions.some(q => q.key === key));
  if (owner && (task.value?.id !== owner.id || owner.lifecycle === "recommended")) {
    if (!await workflow.open(owner.id)) return;
  }
  await learning.submit(key, answer);
  if (owner && task.value?.id === owner.id) rememberSegment(task.value);
}
async function finishPractice() {
  const parts = pointTasks.value.length ? pointTasks.value : task.value ? [task.value] : [];
  for (const part of parts) {
    if (part.lifecycle === "completed") continue;
    const completed = await workflow.act("complete", part.id);
    if (completed) {
      rememberSegment(completed);
      continue;
    }
    // A lost response can leave a successfully finished task on the server.
    try {
      const saved = await learning.call<Task>(`/tasks/${part.id}`);
      if (saved.lifecycle !== "completed") return;
      learning.selectTask(saved);
      rememberSegment(saved);
      error.value = "";
    } catch { return; }
  }
}
const message = useMessage();
async function refreshMapProgress() {
  const id = mapKnowledgeTarget.value;
  const rows = await learning.call<CourseProgress[]>('/progress');
  if (id === mapKnowledgeTarget.value) mapProgress.value = rows.find(row => row.knowledge_id === id);
}
function returnToMap() {
  quizOpen.value = false;
  page.value = "学习地图";
}
async function openMapKnowledge(id: string, chapter: string, progress?: CourseProgress) {
  if (openingPoint.value || flowLoading.value) return;
  mapKnowledgeTarget.value = id;
  mapProgress.value = progress;
  if (progress) {
    page.value = "知识点学习";
    return;
  }
  openingPoint.value = true;
  try {
    if (context.value?.selected_scope?.id !== chapter && !await workflow.choose(chapter)) return;
    const newReview = context.value?.diagnostic?.status !== "active" && context.value?.initial_completed;
    if (context.value?.diagnostic?.status !== "active") {
      if (!await workflow.begin(context.value?.initial_completed ? id : undefined)) return;
    }
    const segments = context.value?.diagnostic?.segments.filter(s => s.knowledge_id === id) || [];
    if (segments.length) {
      const parts = await workflow.run(() => Promise.all(segments.map(segment =>
        learning.call<Task>(`/tasks/${segment.task_id}`))));
      if (!parts) return;
      const pendingPart = parts.find(part => learning.pendingFor(part.id));
      learning.selectTask(pendingPart ?? parts.find(part => part.lifecycle !== "completed") ?? parts[0]);
      mapSegments.value = parts;
      mapReview.value = parts.every(part => part.lifecycle === "completed");
      quizOpen.value = true;
      if (mapReview.value || newReview) message.info("本次为复习模式", { duration: 2500 });
    } else error.value = "当前测试没有这个知识点的题目。请在「当前学习安排」完成本轮测试。";
  } finally {
    openingPoint.value = false;
  }
}
async function chooseScope(id: string) {
  if (await workflow.choose(id)) quizOpen.value = false;
}
async function reportContent() {
  await workflow.run(async () => {
    await learning.call("/content-reports", "POST", {
      question_key: reportKey.value,
      category: reportCategory.value,
      message: reportText.value,
    });
    reportKey.value = "";
    reportText.value = "";
    await workflow.reload();
  });
}
async function add(title: string, text: string, knowledgeId: string) {
  if (await learning.addMaterial(title, text, knowledgeId))
    materialOpen.value = false;
}
async function externalConsent(material: Material, allowed: boolean) {
  await workflow.run(async () => {
    await learning.call(`/materials/${material.id}/external-consent`, "PATCH", { allowed });
    await learning.refresh();
  });
}
function updateAssociation(material: Material, id: string) {
  return learning.updateMaterial(material, id, false);
}
watch(
  () => user.value?.id,
  () => {
    quizOpen.value = false;
    materialOpen.value = false;
    sidebarExpanded.value = false;
    mapKnowledgeTarget.value = "";
    mapSegments.value = [];
    mapReview.value = false;
    page.value = homePage();
    if (user.value && location.hash === "#register") {
      window.history.replaceState(window.history.state, "", location.pathname + location.search);
    }
  },
);
onMounted(learning.restore);
</script>

<template>
  <NConfigProvider :theme-overrides="theme" :locale="zhCN">
    <template v-if="!user">
      <NAlert v-if="error" type="warning" class="login-error" role="alert">{{
        error
        }}</NAlert>
      <LoginPanel :loading="busy" @login="learning.login" @register="learning.register" @clear-error="error = ''" />
    </template>
    <div v-else class="shell" :class="{ 'immersive-study': immersive, 'sidebar-expanded': sidebarExpanded, 'student-shell': user.role === 'student' }">
      <aside v-if="!immersive" id="workspace-sidebar" class="sidebar">
        <a href="#" class="brand" aria-label="Aristotle 首页" title="Aristotle 首页" @click.prevent="page = homePage()"><span class="brand-icon">
            <Layers :size="23" />
          </span><span>Aristotle <span class="brand-number">408</span></span></a>
        <button type="button" class="sidebar-toggle" :aria-expanded="sidebarExpanded" aria-controls="workspace-sidebar"
          :title="sidebarExpanded ? '收起导航' : '展开导航'" :aria-label="sidebarExpanded ? '收起导航' : '展开导航'"
          @click="sidebarExpanded = !sidebarExpanded">
          <component :is="sidebarExpanded ? PanelLeftClose : PanelLeftOpen" :size="19" />
          <span v-if="sidebarExpanded">收起导航</span>
        </button>
        <nav v-if="user.role !== 'student'" id="primary-nav" aria-label="主导航">
          <button class="nav-link active" :aria-label="homePage()" :title="homePage()" @click="page = homePage()">
            <Layers :size="19" /><span>{{ homePage() }}</span>
          </button>
        </nav>

        <div class="profile">
            <NDropdown v-if="user.role === 'student'" trigger="click" placement="right-end" :node-props="() => ({ role: 'menuitem' })"
              :options="[{label:'学习记录',key:'history'}, {label:'退出登录',key:'logout'}]"
              @select="key => { if (key === 'history') { quizOpen = false; page = '学习记录'; } else learning.logout(); }">
              <button class="avatar student-avatar" type="button" aria-haspopup="menu" :aria-label="user.username + ' 的用户菜单'"
                :disabled="busy || submitting || mutating">{{ user.username[0]?.toUpperCase() }}</button>
            </NDropdown>
          <span v-else class="avatar" :title="user.username">{{ user.username[0]?.toUpperCase() }}</span>
          <div>
            <strong>{{ user.username }}</strong><small v-if="user.role !== 'student'">{{ user.role === "admin"
                  ? "系统管理员"
                  : "内容维护者"
            }}</small>
          </div>
          <NButton quaternary circle aria-label="退出登录" :disabled="busy || submitting || mutating"
            @click="learning.logout">
            <template #icon>
              <LogOut :size="16" />
            </template>
          </NButton>
        </div>
      </aside>
      <div class="workspace">
        <header v-if="!immersive" class="topbar">
          <span>学习空间 <span class="separator">/</span> {{ page }}</span>
          <div class="actions">
            <span>● &nbsp;
              {{ context?.selected_scope?.title || "尚未选择范围" }}</span>

            <NButton text size="small" :disabled="busy || submitting || mutating" @click="learning.logout">退出 / 切换账号
            </NButton>
          </div>
        </header>
        <main :aria-busy="busy || flowLoading ? 'true' : 'false'">
          <NAlert v-if="error" type="warning" class="notice" role="alert">{{
            error
            }}</NAlert>
              <KeepAlive><CurriculumMap v-if="!quizOpen && page === '学习地图' && user.role === 'student'" :call="learning.call" @start="openMapKnowledge" :key="user.id">
                <NButton @click="page = '学习安排'">当前学习安排</NButton>
              </CurriculumMap></KeepAlive>
    <PracticePage :point-practice="!!pointTasks.length" :review="!!pointTasks.length && mapReview" v-model:show="quizOpen" :task="practiceTask" :submitting="submitting" :loading="busy || flowLoading"
      :error="error" :pending="pendingSubmission" :call="learning.call" @submit="submitPractice"
      @back-map="returnToMap" @next-task="nextStep" @complete="finishPractice"
      @rebuild="
        async () => {
          quizOpen = false;
          if (await workflow.rebuild()) {
            if (pointTasks.length && context?.selected_scope) await openMapKnowledge(mapKnowledgeTarget, context.selected_scope.id);
            else quizOpen = true;
          }
        }
      " />
          <template v-if="!quizOpen && user.role !== 'student'">
            <ManagementConsole :key="user.id" :user="user" :call="learning.call" />
          </template>
          <template v-else-if="!quizOpen">
            <div v-if="!immersive && !['学习地图', '知识点学习'].includes(page)" class="heading">
              <div>
                <h1>
                  {{ page }}
                </h1>
              </div>
              <NButton secondary :loading="busy" @click="refreshAll"><template #icon>
                  <RefreshCw :size="15" />
                </template>刷新学习状态</NButton>
            </div>
            <NAlert v-if="!state && !immersive" type="info" class="notice">{{
              busy
                ? "正在读取学习数据…"
                : "尚未取得学习数据，请确认服务可用后刷新。"
            }}</NAlert>
            <template v-if="['知识点学习', '学习地图', '学习安排'].includes(page)">

              <NButton v-if="page === '学习安排'" @click="page = '学习地图'">返回学习地图</NButton>
              <section v-if="page === '知识点学习' && mapProgress" :key="mapKnowledgeTarget" aria-label="知识点答题">
                <header class="section-heading"><h1>{{ knowledgeName(mapKnowledgeTarget) }}</h1>
                  <NButton size="small" @click="returnToMap">返回学习地图</NButton>
                </header>
                <KnowledgeAiTestEntry :knowledge-id="mapKnowledgeTarget" :progress="mapProgress" :call="learning.call"
                  @changed="workflow.run(refreshMapProgress)" @back="returnToMap" />
                <SourceExplorer :knowledge-id="mapKnowledgeTarget" :knowledge-name="knowledgeName(mapKnowledgeTarget)" :call="learning.call" />
              </section>
              <WorkflowWorkspace v-if="page === '学习安排'" compact show-scope :knowledge-name="knowledgeName" :scopes="scopes" :context="context" :timeline="timeline"
                    :loading="flowLoading || busy" @choose="chooseScope" @diagnose="start()"
                    @recommend="workflow.recommend()" @open="openTask"
                    @action="(action, id) => workflow.act(action, id)" @next="nextStep" />
            </template>
            <template v-else-if="page === '我的资料'">
              <div class="section-heading">
                <NButton type="primary" :disabled="!graph || mutating" @click="materialOpen = true">添加文字讲义</NButton>
              </div>
              <MaterialImportPanel :call="learning.call" :nodes="graph?.nodes || []" :materials="materials"
                :disabled="!context?.selected_scope" @refresh="refreshAll" />
              <NEmpty v-if="!materials.length" description="还没有资料，添加一段笔记开始整理" class="empty" />
              <div class="cards">
                <article v-for="m in materials" :key="m.id" class="panel">
                  <NTag :type="m.confirmed ? 'success' : 'warning'">{{
                    m.confirmed ? "已确认关联" : "待确认关联"
                    }}</NTag>
                  <h3 class="material-title">{{ m.title }}</h3>
                  <p class="material-text">{{ m.text }}</p>
                  <NCheckbox :checked="!!m.external_processing_allowed"
                    :disabled="flowLoading || mutating || !m.confirmed"
                    @update:checked="allowed => externalConsent(m, allowed)">允许 AI 检索和解释这份讲义的已确认片段</NCheckbox>
                  <p class="muted">撤销授权后，引用这份讲义的 AI 解释将被清除。</p>
                  <template v-if="!m.chunks?.length"><label class="field">关联知识点
                      <NSelect :value="m.knowledge_id" :options="knowledgeOptions" :disabled="mutating" @update:value="
                        (id) => updateAssociation(m, String(id))
                      " />
                    </label>
                    <p class="muted">
                      <template v-if="sourceLocation(m.source_location)">来源：{{ sourceLocation(m.source_location) }}<br /></template>改变知识点后需要重新确认关联。
                    </p>
                  </template>
                  <div class="actions">
                    <NButton v-if="!m.chunks?.length" size="small" :disabled="mutating" @click="
                      learning.updateMaterial(m, m.knowledge_id, !m.confirmed)
                      ">{{ m.confirmed ? "取消关联" : "确认关联" }}</NButton>
                    <NPopconfirm @positive-click="
                      async () => {
                        await learning.removeMaterial(m.id);
                        await refreshAll();
                      }
                    "><template #trigger>
                        <NButton quaternary type="error" size="small" :disabled="mutating">删除</NButton>
                      </template>删除这份讲义及后续引用？</NPopconfirm>
                  </div>
                </article>
              </div>
            </template>
            <template v-else>
              <NButton size="small" @click="page = homePage()">返回学习地图</NButton>
              <HistoryStats :key="user.id" :history="history" :call="learning.call" />
              <h2>作答记录（{{ history.total }}）</h2>
              <section v-if="reportKey" class="panel">
                <h3>报告题目问题</h3>
                <p>{{ history.items.find(a => a.question_key === reportKey)?.prompt }}</p>
                <NSelect v-model:value="reportCategory" :options="[
                  { label: '答案问题', value: 'answer' },
                  { label: '解析问题', value: 'explanation' },
                  { label: '认知标签问题', value: 'label' },
                ]" />
                <NInput v-model:value="reportText" type="textarea" placeholder="说明你发现的问题" aria-label="问题说明" />
                <div class="actions">
                  <NButton type="primary" :disabled="!reportText.trim() || flowLoading" @click="reportContent">提交报告
                  </NButton>
                  <NButton @click="reportKey = ''">取消</NButton>
                </div>
              </section>
              <details v-if="reports.length" class="panel">
                <summary>我的问题报告 · {{ reports.length }} 项</summary>
                <p v-for="r in reports" :key="r.id">
                  {{ r.message
                  }}<br />处理结论：{{ r.resolution || "等待维护者复核" }}
                </p>
              </details>
              <HistoryList :history="history" :busy="busy" @report="reportKey = $event" @more="learning.loadMore" />
            </template>
          </template>
          <NButton v-if="!immersive" class="mobile-logout" secondary :disabled="busy || submitting || mutating" @click="learning.logout">
            退出 / 切换账号
          </NButton>
        </main>
      </div>
    </div>
    <MaterialDialog v-model:show="materialOpen" :nodes="graph?.nodes || []" :loading="mutating" :error="error"
      @save="add" />
  </NConfigProvider>
</template>

<style scoped>
.shell.immersive-study { min-height: 100dvh; background: #f7f8f5; }
.immersive-study .workspace { margin-left: 0; width: 100%; }
.immersive-study main { max-width: 1040px; margin: 0 auto; padding: 32px 28px 64px; }
@media (max-width: 600px) { .immersive-study main { padding: 16px 14px 40px; } }

.brand-number {
  font: inherit;
}

.brand>span:last-child {
  min-width: 0;
  white-space: nowrap;
}

.brand-icon {
  flex-shrink: 0;
}

.shell { --rail-width: 64px; }
.shell.sidebar-expanded { --rail-width: 244px; }
.sidebar { width: var(--rail-width); padding: 18px 8px 12px; overflow-y: auto; z-index: 5; }
.shell:not(.immersive-study) .workspace { margin-left: var(--rail-width); }
.sidebar .brand, .sidebar-toggle, .sidebar .nav-link { display: flex; justify-content: center; align-items: center; }
.sidebar .brand { margin: 0 0 12px; }
.sidebar-toggle, .sidebar .nav-link { width: 100%; min-height: 44px; padding: 8px; gap: 10px; border-radius: 8px; }
.sidebar-toggle { background: transparent; color: #526c62; cursor: pointer; border: 0; font: inherit; margin-bottom: 8px; }
.sidebar-toggle:hover { background: #eef6f1; }
.sidebar nav { margin: 0; }
.sidebar .profile { display: flex; flex-direction: column; margin-top: auto; gap: 6px; }
.shell:not(.sidebar-expanded) .sidebar :is(.brand > span:last-child, .nav-link span, .profile > div) { display: none; }
.sidebar-expanded .sidebar { padding-inline: 14px; }
.sidebar-expanded .sidebar :is(.brand, .nav-link, .sidebar-toggle) { justify-content: flex-start; }
.sidebar-expanded .sidebar :is(.brand > span:last-child, .nav-link span) { display: inline; }
.sidebar-expanded .profile { flex-direction: row; }

@media (max-width: 600px) {
  .shell:not(.immersive-study) .workspace { margin-left: 0; }
  .sidebar { width: 100%; padding: 6px 12px; flex-direction: row; align-items: center; gap: 6px; }
  .sidebar .brand, .sidebar-toggle { width: auto; margin: 0; }
  .sidebar nav { flex: 1; justify-content: flex-end; }
  .sidebar .nav-link { width: auto; flex-direction: row; }
  .sidebar .profile { display: none; }
  .sidebar-expanded .sidebar { flex-wrap: wrap; }
  .sidebar-expanded .sidebar nav { flex-basis: 100%; justify-content: flex-start; }
}
.student-avatar { cursor: pointer; border: 0; flex-shrink: 0; }
@media(max-width:600px){
  .student-shell .sidebar .profile { display:flex; margin:0 0 0 auto; padding:0; border:0; }
  .student-shell .sidebar .profile > div,.student-shell .sidebar .profile > .n-button { display:none; }
}
</style>
