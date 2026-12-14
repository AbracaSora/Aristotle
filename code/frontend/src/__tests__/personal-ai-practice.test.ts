import { describe, expect, it, vi, afterEach } from "vitest";
import { effectScope, reactive } from "vue";
import type { CourseCall } from "../features/map/course";
import { PRACTICE_POLL_LIMIT, usePersonalAiPractice, type PersonalPractice } from "../features/map/usePersonalAiPractice";

const makePaper = (id = "p1", status: PersonalPractice["status"] = "ready"): PersonalPractice => ({
  practice_id: id, knowledge_id: "root", status, question_count: 2, answered: 0, correct: 0,
  created_at: "2026-12-14T01:00:00Z", error: null, feedback: [], questions: [
    {key:"q1",stem:"第1题",options:[{id:"A",text:"甲"},{id:"B",text:"乙"}]},
    {key:"q2",stem:"第2题",options:[{id:"A",text:"甲"},{id:"B",text:"乙"}]},
  ],
});
const settle = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };
function mount(call: CourseCall) {
  const options = reactive({knowledgeId: "root", unlocked: true, call});
  const scope = effectScope();
  const state = scope.run(() => usePersonalAiPractice(options))!;
  return {options, scope, state};
}
afterEach(() => { vi.useRealTimers(); });

describe("个人AI加练状态", () => {
  it("生成请求失去响应时复用请求编号，提交重试保持原题原答案", async () => {
    let createCount = 0, answerCount = 0;
    const creates: any[] = [], answers: any[] = [];
    const row = makePaper();
    const call: CourseCall = async (path, method, body) => {
      if (path.includes("?limit")) return {items:[],total:0,offset:0} as any;
      if (method === "POST" && path.endsWith("/ai-practices")) {
        creates.push(JSON.parse(JSON.stringify(body)));
        if (++createCount === 1) throw new Error("网络中断");
        return row as any;
      }
      if (path.endsWith("/answers")) {
        answers.push(JSON.parse(JSON.stringify(body)));
        if (++answerCount === 1) throw new Error("响应丢失");
        return {question_key:"q1",correct:true,answer:{option_id:"A"},explanation:"解析"} as any;
      }
      return row as any;
    };
    const {scope,state} = mount(call);
    await settle(); await state.create();
    expect(state.error.value).toBe("网络中断");
    await state.create(); expect(creates[0]).toEqual(creates[1]);
    state.selected.value = "A"; await state.submit();
    expect(state.pending.value?.selected_option_id).toBe("A");
    state.selected.value = "B"; await state.submit();
    expect(answers[0]).toEqual(answers[1]);
    expect(state.feedback.value?.correct).toBe(true);
    expect(state.paper.value?.answered).toBe(1);
    state.next(); expect(state.question.value?.key).toBe("q2");
    scope.stop();
  });

  it("刷新恢复已答反馈和下一题，并清除已确认的挂起提交", async () => {
    const row = makePaper();
    const call: CourseCall = async (path, method) => {
      if (path.includes("?limit")) return {items:[row],total:1,offset:0} as any;
      if (method === "POST") {
        row.feedback.push({question_key:"q1",correct:false,answer:{option_id:"B"},explanation:"反馈"});
        row.answered = 1; throw new Error("返回断线");
      }
      return structuredClone(row) as any;
    };
    const {scope,state} = mount(call); await settle();
    state.selected.value = "A"; await state.submit();
    await state.refresh();
    expect(state.pending.value).toBeUndefined();
    expect(state.feedback.value?.explanation).toBe("反馈");
    scope.stop();
    const second = mount(call); await settle();
    expect(second.state.question.value?.key).toBe("q2");
    expect(second.state.paper.value?.answered).toBe(1); second.scope.stop();
  });

  it("生成轮询次数有上限，失败后显示错误并可人工恢复", async () => {
    vi.useFakeTimers();
    const row = makePaper("p1", "generating");
    let reads = 0;
    const call: CourseCall = async path => {
      if (path.includes("?limit")) return {items:[row],total:1,offset:0} as any;
      reads++; return structuredClone(row) as any;
    };
    const {scope,state} = mount(call); await settle();
    await vi.advanceTimersByTimeAsync(1500 * (PRACTICE_POLL_LIMIT + 3));
    expect(reads).toBe(PRACTICE_POLL_LIMIT + 1);
    expect(state.error.value).toContain("暂停自动刷新");
    row.status = "generation_failed"; row.error = {message:"生成服务不可用"};
    await state.refresh(); expect(state.paper.value?.error?.message).toBe("生成服务不可用");
    expect(vi.getTimerCount()).toBe(0); scope.stop();
  });

  it("知识点或会话切换会取消旧响应，卸载停止轮询", async () => {
    vi.useFakeTimers();
    let release: ((value: any) => void) | undefined;
    const oldCall: CourseCall = async path => {
      if (path.includes("?limit")) return {items:[makePaper()],total:1,offset:0} as any;
      return await new Promise(resolve => { release = resolve; }) as any;
    };
    const {scope,state,options} = mount(oldCall); await settle();
    options.knowledgeId = "other";
    options.call = async () => ({items:[],total:0,offset:0}) as any;
    await settle(); release?.(makePaper("old", "generating")); await settle();
    expect(state.paper.value).toBeUndefined();
    expect(state.history.value).toHaveLength(0);
    expect(vi.getTimerCount()).toBe(0); scope.stop();
  });

  it("历史分页不重复、结束本轮保留历史且解除新建限制", async () => {
    const row = makePaper();
    const call: CourseCall = async (path, method) => {
      if (path.includes("?limit")) return {items:[row],total:1,offset:0} as any;
      if (method === "POST") row.status = "abandoned";
      return structuredClone(row) as any;
    };
    const {scope,state} = mount(call); await settle();
    expect(state.active.value?.practice_id).toBe("p1");
    await state.more(); expect(state.history.value).toHaveLength(1);
    await state.abandon();
    expect(state.paper.value?.status).toBe("abandoned"); expect(state.active.value).toBeUndefined();
    scope.stop();
  });
});

it("切到旧加练后，迟到的轮询错误不污染当前历史", async () => {
  vi.useFakeTimers();
  const latest = makePaper("latest", "generating");
  const older = makePaper("older", "completed");
  let rejectOld: ((cause: Error) => void) | undefined;
  let reads = 0;
  const call: CourseCall = async path => {
    if (path.includes("?limit")) return {items:[latest,older],total:2,offset:0} as any;
    if (path.endsWith("/older")) return structuredClone(older) as any;
    if (++reads === 1) return structuredClone(latest) as any;
    return new Promise((_, reject) => { rejectOld = reject; }) as any;
  };
  const {scope,state} = mount(call); await settle();
  await vi.advanceTimersByTimeAsync(1500);
  await state.open("older");
  rejectOld?.(new Error("旧轮询断线")); await settle();
  expect(state.paper.value?.practice_id).toBe("older");
  expect(state.error.value).toBe(""); expect(vi.getTimerCount()).toBe(0);
  scope.stop();
});

it("重叠历史页中的旧摘要不会覆盖已就绪的当前加练", async () => {
  const row = makePaper("latest", "ready");
  const stale = {...row, status:"generating"};
  const call: CourseCall = async path => {
    if (path.includes("?limit")) return {items:[stale],total:2,offset:0} as any;
    return structuredClone(row) as any;
  };
  const {scope,state} = mount(call); await settle();
  await state.more();
  expect(state.history.value).toHaveLength(1);
  expect(state.active.value?.status).toBe("ready"); scope.stop();
});
