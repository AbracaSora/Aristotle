import { maskTutorNumbers } from "./tutorPrivacy";
import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from "vue";
import { ApiError } from "../api";
import type { CourseCall } from "../features/map/course";

export type Focus = { round_id: string; question_key: string };
type Reference = { title: string; location: string; reference_id?: string };
type Notice = { kind: string; blocked: boolean; message: string };
type Retrieval = { mode: string; reason?: string };
interface Reply {
    answer: string;
    tool_trace?: string[];
    references?: Reference[];
    retrieval_trace?: Retrieval[];
    notice?: Notice;
}
export type Turn = ReturnType<typeof makeTurn>;
type Request = { message: string; replace: boolean; redact: boolean; typed: boolean };
const tools: Record<string, string> = {
    knowledge_graph: "知识点关系",
    learning_statistics: "认知维度统计",
    learning_timeline: "作答时序",
    learning_progress: "学习进度",
    search_materials: "个人资料",
};
const reasons: Record<string, string> = {
    query_consent: "未授权外部查询",
    not_configured: "未配置向量服务",
    no_index: "暂无可用索引",
    unavailable: "向量服务暂不可用",
};

function retrievalLabel({ mode, reason }: Retrieval) {
    if (mode === "hybrid") return "混合检索";
    if (mode !== "keyword") return "";
    return reason && reasons[reason] ? "关键词检索（" + reasons[reason] + "）" : "关键词检索";
}

function accessLabel(stats: boolean, materials: boolean) {
    const scope = [stats && "学习记录", materials && "个人资料"].filter(Boolean);
    return scope.length ? "已授权：" + scope.join("、") : "未授权学习记录或个人资料";
}

function makeTurn(request: Request, reply: Reply, access: { label: string; personal: boolean }) {
    const notice = reply.notice;
    const response = maskTutorNumbers(reply.answer);
    const masked = maskTutorNumbers(request.message) !== request.message || response !== reply.answer;
    const redacted = request.redact || notice?.kind === "redacted";
    return {
        question: request.message,
        response,
        access: access.label,
        personal: access.personal,
        notice,
        hidden: redacted || masked,
        redacted,
        queries: (reply.tool_trace ?? []).map((id) => tools[id]).filter(Boolean),
        retrieval: (reply.retrieval_trace ?? []).map(retrievalLabel).filter(Boolean),
        references: notice?.blocked || notice?.kind === "no_evidence" ? [] : (reply.references ?? []),
    };
}

function exchanges(turns: Turn[], start: number, replace: boolean) {
    const end = turns.length - Number(replace);
    // Never replay an answer containing a possibly revoked source.
    for (let i = end - 1; i >= start; i--) {
        if (turns[i].references.length) {
            start = i + 1;
            break;
        }
    }
    return turns
        .slice(start, end)
        .filter((t) => !t.notice?.blocked && !t.hidden && !t.references.length)
        .slice(-8)
        .map(({ question, response }) => ({ question, response }));
}

export function useTutorChat(
    call: CourseCall,
    knowledgeId: string,
    focus: Ref<Focus | null>,
    history?: Map<string, Turn[]>,
) {
    const turns = ref<Turn[]>(history?.get(knowledgeId)?.slice() ?? []);
    const draft = ref("");
    const stats = ref(false);
    const materials = ref(false);
    const external = ref(false);
    const started = ref(0);
    const problem = ref("");
    const active = shallowRef<AbortController>();
    const pending = computed(() => !!active.value);
    const attempt = ref<Request>();
    const confirming = ref(false);
    // Restored turns are for display only. Never replay them under a new permission scope.
    let contextStart = turns.value.length;
    function remember() {
        if (!history) return;
        history.delete(knowledgeId);
        const safe = turns.value
            .filter((t) => !t.hidden && !t.notice?.blocked && !t.references.length && !t.personal)
            .slice(-8);
        if (!safe.length) return;
        history.set(knowledgeId, safe);
        if (history.size > 12) history.delete(history.keys().next().value!);
    }

    watch(
        [stats, materials],
        ([s, m], [oldStats, oldMaterials]) => {
            if ((oldStats && !s) || (oldMaterials && !m)) contextStart = turns.value.length;
            if (!m) external.value = false;
        },
        { flush: "sync" },
    );

    function stop() {
        active.value?.abort();
        active.value = undefined;
        problem.value = "已停止等待，服务端可能仍在生成。";
    }
    function reset() {
        stop();
        attempt.value = undefined;
        history?.delete(knowledgeId);
        turns.value = [];
        draft.value = "";
        problem.value = "";
        confirming.value = false;
        stats.value = materials.value = external.value = false;
        contextStart = 0;
    }
    onBeforeUnmount(stop);

    function payload(request: Request) {
        return {
            message: request.message,
            knowledge_id: knowledgeId,
            ...focus.value,
            include_statistics: stats.value,
            include_materials: materials.value,
            include_reference_ids: materials.value,
            allow_external_query: materials.value && external.value,
            redact_private: request.redact,
            exchanges: exchanges(turns.value, contextStart, request.replace),
        };
    }
    function commit(request: Request, reply: Reply, access: { label: string; personal: boolean }) {
        const turn = makeTurn(request, reply, access);
        if (request.replace) turns.value.pop();
        turns.value.push(turn);
        remember();
        if (request.typed && draft.value.trim() === request.message) draft.value = "";
        attempt.value = undefined;
    }
    async function execute(request: Request) {
        if (pending.value || !request.message) return;
        const controller = new AbortController();
        started.value = Date.now();
        active.value = controller;
        attempt.value = request;
        problem.value = "";
        confirming.value = false;
        const body = payload(request);
        const access = {
            label: accessLabel(body.include_statistics, body.include_materials),
            personal: body.include_statistics || body.include_materials,
        };
        external.value = false;
        try {
            const reply = await call<Reply>("/learning-assistant", "POST", body, controller.signal);
            if (!controller.signal.aborted) commit(request, reply, access);
        } catch (e) {
            if (controller.signal.aborted) return;
            if (e instanceof ApiError && (e.status === 408 || e.status === 504)) {
                problem.value = "回答超时，服务端可能仍在生成。";
            } else problem.value = e instanceof Error ? e.message : "答疑失败，请重试。";
        } finally {
            if (active.value === controller) active.value = undefined;
        }
    }
    function send(shortcut?: string) {
        return execute({
            message: shortcut ?? draft.value.trim(),
            replace: false,
            redact: false,
            typed: shortcut === undefined,
        });
    }
    function regenerate() {
        const last = turns.value[turns.value.length - 1];
        if (!last || (last.notice?.blocked && last.notice.kind !== "privacy")) return;
        return execute({
            message: last.question,
            replace: true,
            redact: last.redacted || last.notice?.kind === "privacy",
            typed: false,
        });
    }
    function retry() {
        if (attempt.value) return execute(attempt.value);
    }
    return {
        turns,
        draft,
        stats,
        materials,
        external,
        started,
        pending,
        attempt,
        problem,
        confirming,
        send,
        stop,
        reset,
        regenerate,
        retry,
    };
}
