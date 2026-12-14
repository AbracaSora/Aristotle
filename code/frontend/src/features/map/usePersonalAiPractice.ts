import { computed, onScopeDispose, ref, watch } from "vue";
import { createRequestId } from "../../requestId";
import type { CourseCall, CourseFeedback, CourseQuestion } from "./course";

export interface PersonalPracticeSummary {
  practice_id: string; knowledge_id: string;
  status: "generating" | "ready" | "completed" | "generation_failed" | "abandoned";
  question_count: number; answered: number; correct: number; created_at: string;
}
export interface PersonalPractice extends PersonalPracticeSummary {
  questions: CourseQuestion[]; feedback: CourseFeedback[]; error: {message: string} | null;
}
interface Options { knowledgeId: string; unlocked: boolean; call: CourseCall }
interface PendingAnswer {question_key: string; selected_option_id: string; submission_id: string}
export const PRACTICE_POLL_LIMIT = 20;

export function usePersonalAiPractice(options: Options) {
  const paper = ref<PersonalPractice>();
  const history = ref<PersonalPracticeSummary[]>([]);
  const selected = ref(""), currentKey = ref(""), error = ref(""), busy = ref(false);
  const createId = ref(""), pending = ref<PendingAnswer>();
  const offset = ref(0), total = ref(0);
  let epoch = 0, readVersion = 0, polls = 0, disposed = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const active = computed(() => history.value.find(p => ["ready", "generating"].includes(p.status)));
  const question = computed(() => paper.value?.questions.find(q => q.key === currentKey.value));
  const feedback = computed(() => paper.value?.feedback.find(f => f.question_key === currentKey.value));
  const unanswered = computed(() => paper.value?.questions.filter(q => !paper.value?.feedback.some(f => f.question_key === q.key)) ?? []);
  const base = () => "/knowledge-points/" + encodeURIComponent(options.knowledgeId) + "/ai-practices";
  const valid = (token: number) => !disposed && token === epoch;
  function cancel() { clearTimeout(timer); readVersion++; }
  function remember(row: PersonalPracticeSummary) {
    history.value = [row, ...history.value.filter(p => p.practice_id !== row.practice_id)]
      .sort((a, b) => b.created_at.localeCompare(a.created_at));
  }
  async function run(action: (token: number) => Promise<void>) {
    if (busy.value || !options.unlocked) return;
    const token = epoch;
    busy.value = true; error.value = "";
    try { await action(token); }
    catch (cause) { if (valid(token)) error.value = cause instanceof Error ? cause.message : "加练读取失败，请重试"; }
    finally { if (valid(token)) busy.value = false; }
  }
  function schedule(id: string, token: number) {
    if (polls >= PRACTICE_POLL_LIMIT) {
      error.value = "生成仍在进行，已暂停自动刷新；请稍后刷新加练。";
      return;
    }
    timer = setTimeout(() => {
      if (!valid(token) || paper.value?.practice_id !== id) return;
      polls++;
      void read(id, token).catch(cause => {
        if (valid(token)) error.value = cause instanceof Error ? cause.message : "状态读取失败，请刷新加练";
      });
    }, 1500);
  }
  async function read(id: string, token: number) {
    cancel();
    const version = readVersion;
    let result: PersonalPractice;
    try { result = await options.call<PersonalPractice>("/ai-practices/" + id); }
    catch (cause) {
      if (!valid(token) || version !== readVersion) return;
      throw cause;
    }
    if (!valid(token) || version !== readVersion) return;
    if (paper.value?.practice_id !== id) { selected.value = ""; pending.value = undefined; currentKey.value = ""; }
    if (pending.value && result.feedback.some(f => f.question_key === pending.value?.question_key)) {
      pending.value = undefined; selected.value = "";
    }
    createId.value = "";
    paper.value = result; remember(result);
    if (!result.questions.some(q => q.key === currentKey.value)) {
      currentKey.value = result.questions.find(q => !result.feedback.some(f => f.question_key === q.key))?.key
        ?? result.questions[0]?.key ?? "";
    }
    if (result.status === "generating") schedule(id, token);
  }
  async function list(token: number, pageOffset = 0) {
    const result = await options.call<{items: PersonalPracticeSummary[]; total: number; offset: number}>(
      base() + "?limit=20&offset=" + pageOffset);
    if (!valid(token)) return;
    const rows = new Map((pageOffset ? history.value : []).map(row => [row.practice_id, row]));
    result.items.forEach(row => rows.set(row.practice_id,
      paper.value?.practice_id === row.practice_id ? paper.value : row));
    history.value = [...rows.values()]; total.value = result.total;
    offset.value = result.items.length ? result.offset + result.items.length : result.total;
  }
  async function load(token: number) {
    polls = 0;
    if (paper.value) { await read(paper.value.practice_id, token); return; }
    await list(token);
    const row = active.value ?? history.value[0];
    if (valid(token) && row) await read(row.practice_id, token);
  }
  const refresh = () => run(load);
  const more = () => run(token => list(token, offset.value));
  const open = (id: string) => run(async token => { polls = 0; await read(id, token); });
  const create = () => run(async token => {
    createId.value ||= createRequestId();
    const result = await options.call<PersonalPracticeSummary>(base(), "POST", {
      request_id: createId.value, question_count: 3,
    });
    if (!valid(token)) return;
    createId.value = ""; polls = 0; remember(result);
    await read(result.practice_id, token);
  });
  const submit = () => run(async token => {
    const current = paper.value, q = question.value;
    if (!current || !q || !selected.value || feedback.value) return;
    pending.value ??= {question_key: q.key, selected_option_id: selected.value, submission_id: createRequestId()};
    const result = await options.call<CourseFeedback>("/ai-practices/" + current.practice_id + "/answers", "POST", pending.value);
    if (!valid(token) || paper.value?.practice_id !== current.practice_id) return;
    current.feedback = [...current.feedback.filter(f => f.question_key !== result.question_key), result];
    current.answered = current.feedback.length; current.correct = current.feedback.filter(f => f.correct).length;
    if (current.answered === current.questions.length) current.status = "completed";
    pending.value = undefined; selected.value = ""; remember(current);
  });
  const abandon = () => run(async token => {
    if (!paper.value) return;
    const id = paper.value.practice_id;
    await options.call("/ai-practices/" + id + "/abandon", "POST");
    if (!valid(token)) return;
    cancel(); await read(id, token);
  });
  function next() { currentKey.value = unanswered.value[0]?.key ?? ""; selected.value = ""; }
  watch(() => [options.knowledgeId, options.call, options.unlocked], () => {
    epoch++; cancel(); paper.value = undefined; history.value = [];
    selected.value = ""; currentKey.value = ""; error.value = ""; busy.value = false;
    pending.value = undefined; createId.value = ""; offset.value = 0; total.value = 0;
    if (options.unlocked) void refresh();
  }, {immediate: true});
  onScopeDispose(() => { disposed = true; epoch++; cancel(); });
  return {paper, history, question, feedback, selected, pending, createId, busy, error, active, offset, total,
    unanswered, create, submit, next, open, refresh, more, abandon};
}
