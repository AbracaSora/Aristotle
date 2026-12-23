import { reactive, ref } from "vue";
import { ApiError, createApiClient, isConflict } from "./api";
import { withStatusRetry } from "./modelTasks";
import type { HistoryPage, LoginResult, User } from "./types";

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
    const history = ref<HistoryPage>({
        items: [],
        total: 0,
        correct_total: 0,
        limit: 50,
        offset: 0,
    });

    // 请求状态
    const error = ref("");
    const busy = ref(false);

    // 会话版本与请求上下文
    let epoch = 0;
    let api = createApiClient();
    const capture = () => ({ epoch, api, user: user.value });
    const current = (context: ReturnType<typeof capture>) => context.epoch === epoch;

    // 会话清理与错误处理
    function clearData() {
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
    async function call<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
        const context = capture();
        try {
            const value = await withStatusRetry(
                path,
                method,
                () => context.api.request<T>(path, method, body, signal),
                () => current(context),
            );
            if (!current(context)) throw new Error("会话已切换，请重新操作。");
            return value;
        } catch (reason) {
            // These panels show their own retryable errors. Expired sessions still need global handling.
            const local =
                path === "/learning-assistant" ||
                path.startsWith("/learning-assistant/references/") ||
                /^\/knowledge-points\/[^/]+\/(portrait|progress-detail)$/.test(path);
            const expired = reason instanceof ApiError && reason.status === 401;
            const conflict =
                isConflict(reason) &&
                (/^\/(tasks|ai-practices|ai-tests|materials|explanations)(\/|$)/.test(path) ||
                    /^\/knowledge-points\/[^/]+\/ai-(tests|practices)$/.test(path));
            if (!signal?.aborted && !conflict && (!local || expired)) report(reason, context);
            throw reason;
        }
    }

    // 学习数据加载与会话恢复
    async function loadHistory(context = capture()) {
        if (context.user?.role !== "student") return;
        const next = await context.api.request<HistoryPage>("/history?limit=50");
        if (current(context)) history.value = next;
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
            await loadHistory();
        } catch (reason) {
            report(reason, context);
        } finally {
            busy.value = false;
        }
    }

    const loginDeadlines = reactive(new Map<string, number>());
    // 登录、注册与退出
    async function authenticate(action: "login" | "register", username: string, password: string) {
        if (busy.value) return false;
        for (const [name, until] of loginDeadlines) if (until <= Date.now()) loginDeadlines.delete(name);
        if (action === "login" && loginDeadlines.has(username)) return false;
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
            await loadHistory();
            return true;
        } catch (reason) {
            if (!current(context)) return false;
            if (action === "login" && reason instanceof ApiError && reason.retryAfter) {
                loginDeadlines.set(username, Date.now() + reason.retryAfter * 1000);
            } else if (!user.value && reason instanceof ApiError && reason.status === 401) error.value = reason.message;
            else report(reason, context);
            return false;
        } finally {
            busy.value = false;
        }
    }

    async function logout() {
        if (busy.value) return false;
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
            await loadHistory(context);
        } catch (reason) {
            report(reason, context);
        } finally {
            busy.value = false;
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
        history,
        error,
        busy,
        restore,
        loginDeadlines,
        login: (name: string, password: string) => authenticate("login", name, password),
        register: (name: string, password: string) => authenticate("register", name, password),
        logout,
        refresh,
        loadMore,
        reportError,
    };
}
