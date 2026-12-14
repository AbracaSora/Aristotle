<script setup lang="ts">
import { computed, nextTick, onActivated, ref } from 'vue';
import { NButton, NAlert } from 'naive-ui';
import type { KnowledgeGraph, KnowledgeState, Scope } from '../../types';
import TerrainMap from './TerrainMap.vue';
import { flagColor, graphCorrectCounts, courseStates, courseState, type CourseCall, type Subject, type CourseProgress } from './course';

const props = defineProps<{call: CourseCall}>();
const emit = defineEmits<{start: [id: string, chapter: string, progress?: CourseProgress]}>();
const graphSubjects = ref<Subject[]>([]);
const publishedSubjects = ref<Subject[]>([]);
const usePublished = ref(false);
const subjects = computed(() => usePublished.value ? publishedSubjects.value : graphSubjects.value);
const courseProgress = ref<Record<string, CourseProgress>>({});
const progress = computed<Record<string, CourseProgress>>(() => usePublished.value ? courseProgress.value : {});
const subjectId = ref('');
const chapterId = ref('');
const loading = ref(true);
const error = ref('');
const subject = computed(() => subjects.value.find(item => item.id === subjectId.value));
const chapter = computed(() => subject.value?.chapters.find(item => item.id === chapterId.value));
const points = computed(() => chapter.value?.knowledge_points ?? []);
const locations = computed(() => new Map(subjects.value.flatMap(s => s.chapters.flatMap(c =>
  c.knowledge_points.map(p => [p.id, { subject: s, chapter: c, point: p }] as const)))));
const graphLocks = ref(new Map<string, string[]>());

const graphCorrect = ref<Record<string, number>>({});
const graphCompletion = ref<Record<string, { completed: number; total: number }>>({});

async function loadGraphCatalog() {
  const [graph, scopes, completion] = await Promise.all([
    props.call<KnowledgeGraph & { states: KnowledgeState[] }>('/knowledge-map'),
    props.call<{ items: Scope[] }>('/scopes'),
    props.call<typeof graphCompletion.value>('/curriculum-progress'),
  ]);
  graphCompletion.value = completion;
  graphCorrect.value = Object.values(completion).some(p => p.total > 0 && p.completed === p.total)
    ? await graphCorrectCounts(props.call) : {};
  const nodes = new Map(graph.nodes.map(node => [node.id, node]));
  const states = new Map(graph.states.map(state => [state.knowledge_id, state.status]));
  graphLocks.value = new Map(graph.nodes.map(node => [
    node.id, node.prerequisites.filter(id => states.get(id) !== 'provisional'),
  ]));
  const catalog = new Map<string, Subject>();
  for (const scope of scopes.items.filter(scope => scope.published)) {
    const points = scope.knowledge_ids.flatMap(id => {
      const node = nodes.get(id);
      return node ? [{ id, name: node.name, description: '', prerequisite_ids: node.prerequisites }] : [];
    });
    if (!points.length) continue;
    const parts = scope.title.split(' · ');
    const name = parts.length > 1 ? parts.shift()! : '学习章节';
    const subject: Subject = catalog.get(name) ?? { id: name, name, chapters: [] };
    subject.chapters.push({ id: scope.id, name: parts.join(' · '), knowledge_points: points });
    catalog.set(name, subject);
  }
  return [...catalog.values()];
}
function pointState(id: string) {
  const row = progress.value[id];
  if (usePublished.value) return row ? courseState(row) : courseStates.locked;
  return graphLocks.value.get(id)?.length === 0 ? courseStates.available : courseStates.locked;
}
async function locatePoint(id: string) {
  const location = locations.value.get(id);
  if (!location) return;
  subjectId.value = location.subject.id;
  chapterId.value = location.chapter.id;
  await nextTick();
  document.getElementById('map-point-' + id)?.focus();
}
const regions = computed(() => (subject.value?.chapters ?? []).map(c => ({
  id: c.id, title: c.name, description: c.knowledge_points.length + ' 个知识点',
})));
function pointColor(id: string) {
  const row = progress.value[id];
  if (usePublished.value) return flagColor(row?.completed_count ?? 0, row?.total_count ?? 0, row?.latest_correct_count ?? 0);
  const completion = graphCompletion.value[id];
  return flagColor(completion?.completed ?? 0, completion?.total ?? 0, graphCorrect.value[id] ?? 0);
}
const visibleNodes = computed(() => chapter.value ? points.value.map(p => ({
  id: p.id, title: p.name, description: pointState(p.id).label, locked: pointState(p.id) === courseStates.locked,
  color: pointColor(p.id),
})) : regions.value);
const edges = computed(() => {
  const visible = new Set(points.value.map(p => p.id));
  return points.value.flatMap(p => p.prerequisite_ids.filter(id => visible.has(id)).map(id => [id, p.id]));
});
function selectCatalog(published: boolean) {
  if (published !== usePublished.value) {
    subjectId.value = '';
    chapterId.value = '';
    usePublished.value = published;
  }
  if (!subject.value) {
    subjectId.value = (subjects.value.find(s => s.chapters.length) ?? subjects.value[0])?.id ?? '';
  }
  if (!chapter.value) chapterId.value = '';
}
async function load() {
  loading.value = true;
  error.value = '';
  try {
    const [graph, catalog, rows] = await Promise.all([
      loadGraphCatalog(), props.call<Subject[]>('/subjects'), props.call<CourseProgress[]>('/progress'),
    ]);
    graphSubjects.value = graph;
    publishedSubjects.value = catalog;
    courseProgress.value = Object.fromEntries(rows.map(p => [p.knowledge_id, p]));
    // A published chapter and its diagnostic scope have different IDs and progress.
    selectCatalog(!!catalog.length && (usePublished.value || !graph.length));
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '课程读取失败';
  } finally { loading.value = false; }
}
function select(id: string) {
  if (!chapter.value) chapterId.value = id;
  else if (pointState(id) !== courseStates.locked) emit('start', id, chapter.value.id, progress.value[id]);
  else void locatePoint(id);
}
onActivated(load);
</script>

<template>
  <section aria-label="408 课程地图">
    <header class="section-heading">
      <h1>{{ usePublished ? '预设练习与小测' : '学习地图' }}</h1>
      <div class="map-actions">
        <NButton v-if="!loading && graphSubjects.length && publishedSubjects.length"
          @click="selectCatalog(!usePublished)">{{ usePublished ? '返回连续答题' : '预设练习与小测' }}</NButton>
        <slot />
      </div>
    </header>
    <p v-if="loading" role="status">正在读取课程进度…</p>
    <NAlert v-else-if="error" type="warning">{{ error }} <NButton text @click="load">重新加载</NButton></NAlert>
    <p v-else-if="!subject">暂无可显示的学习章节。</p>
    <template v-else>
      <nav class="subject-tabs" aria-label="科目">
        <button v-for="s in subjects" :key="s.id" :class="{active: s.id === subjectId}"
          :aria-pressed="s.id === subjectId" @click="subjectId=s.id; chapterId=''">{{ s.name }}</button>
      </nav>
      <div class="map-breadcrumb">
        <NButton v-if="chapter" @click="chapterId=''">返回章节</NButton>
        <strong>{{ subject.name }} / {{ chapter?.name || '全部章节' }}</strong>
      </div>
      <p v-if="!subject.chapters.length">本科目暂无已发布章节。</p>
      <p v-else-if="chapter && !points.length">本章节暂无已发布知识点。</p>
      <TerrainMap v-else :key="usePublished ? 'course' : 'graph'" :subject-id="subject.id" :regions="regions" :nodes="visibleNodes" :focus-region="chapterId"
        :edges="edges" :overview="!chapter" @select="select" />
      <nav v-if="!chapter" class="subject-tabs" aria-label="选择章节">
        <button v-for="c in subject.chapters" :key="c.id" @click="select(c.id)">{{ c.name }}</button>
      </nav>
      <article v-else class="panel">
        <div v-for="p in points" :key="p.id" class="curriculum-node">
          <div><strong :id="'map-point-' + p.id" tabindex="-1">{{ p.name }}</strong><p>{{ pointState(p.id).label }} <template v-if="progress[p.id]">·
            已完成 {{ progress[p.id]?.completed_count ?? 0 }} / {{ progress[p.id]?.total_count ?? 0 }} 题</template></p>
            <div v-if="p.prerequisite_ids.length" class="prerequisites">
              <template v-for="id in p.prerequisite_ids" :key="id">
                <button type="button" @click="locatePoint(id)">
                  {{ (progress[p.id]?.unmet_prerequisite_ids ?? graphLocks.get(p.id))?.includes(id) ? '待达标先修' : '先修' }} ·
                  {{ locations.get(id)?.point.name ?? id }}
                  <span v-if="locations.get(id)?.chapter.id !== chapterId">（{{ locations.get(id)?.chapter.name }}）</span>
                </button>
              </template>
            </div>
          </div>
          <NButton :disabled="pointState(p.id) === courseStates.locked" @click="select(p.id)">进入学习</NButton>
        </div>
      </article>
    </template>
  </section>
</template>
<style scoped>
.map-actions{display:flex;flex-wrap:wrap;gap:8px}
.prerequisites button{background:transparent;border:0;color:#17634d;text-decoration:underline;padding:4px;cursor:pointer;font:inherit}.curriculum-node strong:focus{outline:2px solid #208064;outline-offset:4px}
.map-breadcrumb{display:flex;align-items:center;gap:20px;margin:12px 0}.subject-tabs{display:flex;gap:8px;overflow:auto;margin:22px 0}.subject-tabs button{padding:12px 20px;border:1px solid #dde4e1;border-radius:12px;background:white;white-space:nowrap;cursor:pointer;font:inherit}.subject-tabs button.active{background:#208064;color:white}.curriculum-node.selected{outline:2px solid #208064;border-radius:8px}.subject-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}.curriculum-node{display:flex;align-items:center;gap:14px;border-left:2px solid #dde4e1;padding:18px 8px}.curriculum-node>div{flex:1}.curriculum-node p{color:#687670;font-size:12px}.flag{border-radius:50%;background:#eef0f2;padding:10px}.curriculum-node[data-state=learning] .flag{background:#dbeafe;color:#1d4ed8}.curriculum-node[data-state=covered] .flag{background:#dcfce7;color:#15803d}.curriculum-node.locked{opacity:.5;filter:grayscale(1)}.curriculum-node.locked .flag{background:#e5e7eb;color:#6b7280}@media(max-width:900px){.subject-grid{grid-template-columns:1fr}}</style>
