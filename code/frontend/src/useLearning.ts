import { ref } from "vue";
import { ApiError, createApiClient } from "./api";
import type { HistoryPage, KnowledgeGraph, LearningState, LoginResult, Material, User } from "./types";

// 会话存储
const TOKEN_KEY = "aristotle-api-token";
function readStorage(key: string) {
    try {
        return sessionStorage.getItem(key);
    } catch {
        return null;
    }
}

function writeStorage(key: string, value: string | null) {
    try {
        if (value === null) sessionStorage.removeItem(key);
        else sessionStorage.setItem(key, value);
    } catch {
        /* The in-memory session can still be used. */
    }
}

export function useLearning() {
    // 账号与学习数据
    const user = ref<User | null>(null);
    const graph = ref<KnowledgeGraph | null>(null);
    const state = ref<LearningState | null>(null);
    const history = ref<HistoryPage>({
        items: [],
        total: 0,
        correct_total: 0,
        limit: 50,
        offset: 0,
    });
    const materials = ref<Material[]>([]);

    // 请求状态
    const error = ref("");
    const busy = ref(false);
    const mutating = ref(false);

    // 会话版本与请求上下文
    let epoch = 0;
    let api = createApiClient();
    const capture = () => ({ epoch, api, user: user.value });
    const current = (context: ReturnType<typeof capture>) => context.epoch === epoch;

    // 会话清理与错误处理
    function clearData() {
        graph.value = null;
        state.value = null;
        materials.value = [];
        history.value = {
            items: [],
            total: 0,
            correct_total: 0,
            limit: 50,
            offset: 0,
        };
    }

    function clearSession() {
        epoch++;
        user.value = null;
        api = createApiClient();
        writeStorage(TOKEN_KEY, null);
        clearData();
    }

    function report(reason: unknown, context = capture()) {
        if (!current(context)) return;
        if (reason instanceof ApiError && reason.status === 401) {
            clearSession();
            error.value = "会话已失效，请重新登录。";
        } else error.value = reason instanceof Error ? reason.message : "操作失败，请重试。";
    }

    function reportError(reason: unknown) {
        report(reason);
    }

    // 带会话校验的接口调用
    async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
        const context = capture();
        try {
            const value = await context.api.request<T>(path, method, body);
            if (!current(context)) throw new Error("会话已切换，请重新操作。");
            return value;
        } catch (reason) {
            report(reason, context);
            throw reason;
        }
    }

    // 学习数据加载与会话恢复
    async function hydrate(context = capture()) {
        if (context.user?.role !== "student") return;
        const [nextGraph, nextState, nextHistory, nextMaterials] = await Promise.all([
            context.api.request<KnowledgeGraph>("/knowledge"),
            context.api.request<LearningState>("/learning-state"),
            context.api.request<HistoryPage>("/history?limit=50"),
            context.api.request<{ items: Material[] }>("/materials"),
        ]);
        if (!current(context)) return;
        graph.value = nextGraph;
        state.value = nextState;
        history.value = nextHistory;
        materials.value = nextMaterials.items;
    }

    async function restore() {
        const token = readStorage(TOKEN_KEY);
        if (!token) return;
        busy.value = true;
        api = createApiClient(token);
        const context = capture();
        try {
            const restoredUser = await context.api.request<User>("/auth/me");
            if (!current(context)) return;
            user.value = restoredUser;
            await hydrate();
        } catch (reason) {
            report(reason, context);
        } finally {
            busy.value = false;
        }
    }

    // 登录、注册与退出
    async function authenticate(action: "login" | "register", username: string, password: string) {
        if (busy.value) return false;
        busy.value = true;
        clearSession();
        error.value = "";
        const context = capture();
        try {
            const result = await context.api.request<LoginResult>(`/auth/${action}`, "POST", { username, password });
            if (!current(context)) return false;
            api = createApiClient(result.access_token);
            user.value = result.user;
            writeStorage(TOKEN_KEY, result.access_token);
            await hydrate();
            return true;
        } catch (reason) {
            if (!current(context)) return false;
            if (!user.value && reason instanceof ApiError && reason.status === 401) {
                error.value = reason.message;
            } else {
                report(reason, context);
            }
            return false;
        } finally {
            busy.value = false;
        }
    }

    async function logout() {
        if (busy.value || mutating.value) return false;
        busy.value = true;
        error.value = "";
        const context = capture();
        try {
            await context.api.request("/auth/logout", "POST");
            clearSession();
            return true;
        } catch (reason) {
            report(reason, context);
            return !user.value;
        } finally {
            busy.value = false;
        }
    }

    // 刷新学习数据
    async function refresh() {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        const context = capture();
        try {
            await hydrate(context);
        } catch (reason) {
            report(reason, context);
        } finally {
            busy.value = false;
        }
    }

    async function addMaterial(title: string, text: string, knowledgeId: string) {
        if (mutating.value) return false;
        mutating.value = true;
        error.value = "";
        const context = capture();
        try {
            const row = await context.api.request<Material>("/materials", "POST", {
                title,
                text,
                knowledge_id: knowledgeId,
            });
            if (!current(context)) return false;
            materials.value = [...materials.value, row];
            return true;
        } catch (reason) {
            report(reason, context);
            return false;
        } finally {
            mutating.value = false;
        }
    }

    async function updateMaterial(material: Material, knowledgeId: string, confirmed: boolean) {
        if (mutating.value) return;
        mutating.value = true;
        error.value = "";
        const context = capture();
        try {
            const row = await context.api.request<Material>(`/materials/${material.id}`, "PATCH", {
                knowledge_id: knowledgeId,
                confirmed,
            });
            if (!current(context)) return;
            materials.value = materials.value.map((m) => (m.id === row.id ? row : m));
        } catch (reason) {
            report(reason, context);
        } finally {
            mutating.value = false;
        }
    }

    async function removeMaterial(id: string) {
        if (mutating.value) return;
        mutating.value = true;
        error.value = "";
        const context = capture();
        try {
            await context.api.request(`/materials/${id}`, "DELETE");
            if (!current(context)) return;
            materials.value = materials.value.filter((m) => m.id !== id);
        } catch (reason) {
            report(reason, context);
        } finally {
            mutating.value = false;
        }
    }

    // 作答历史分页
    async function loadMore() {
        if (busy.value) return;
        busy.value = true;
        error.value = "";
        const context = capture();
        try {
            const next = await context.api.request<HistoryPage>(
                `/history?limit=50&offset=${history.value.items.length}`,
            );
            if (current(context))
                history.value = {
                    ...next,
                    items: [
                        ...history.value.items,
                        ...next.items.filter((a) => !history.value.items.some((old) => old.id === a.id)),
                    ],
                };
        } catch (reason) {
            report(reason, context);
        } finally {
            busy.value = false;
        }
    }

    return {
        call,
        user,
        graph,
        state,
        history,
        materials,
        error,
        busy,
        mutating,
        restore,
        login: (name: string, password: string) => authenticate("login", name, password),
        register: (name: string, password: string) => authenticate("register", name, password),
        logout,
        refresh,
        addMaterial,
        updateMaterial,
        removeMaterial,
        loadMore,
        reportError,
    };
}
