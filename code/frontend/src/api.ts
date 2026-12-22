export class ApiError extends Error {
    constructor(
        public readonly status: number,
        message: string,
        public readonly retryAfter?: number,
    ) {
        super(message);
    }
}

export function isConflict(reason: unknown): reason is ApiError {
    return reason instanceof ApiError && reason.status === 409;
}

function retrySeconds(response: Response) {
    if (response.status !== 429) return;
    const raw = response.headers?.get("Retry-After");
    if (!raw || !/^\d+$/.test(raw)) return;
    const seconds = Number(raw);
    if (Number.isSafeInteger(seconds * 1000) && seconds > 0) return seconds;
}

export function requestTimeout(path: string, method: string, upload = false) {
    if (upload) return 120000;
    if (
        method === "POST" &&
        (path === "/learning-assistant" ||
            path === "/retrieval/search" ||
            path.includes("/hints/") ||
            path.endsWith("/submit") ||
            /^\/jobs\/[^/]+\/run$/.test(path) ||
            /\/ai-(tests|practices)$/.test(path))
    )
        return 75000;
    return 15000;
}

export function createApiClient(token = "", base = import.meta.env.VITE_API_BASE_URL || "/api/v1") {
    return {
        async request<T>(path: string, method = "GET", body?: unknown, signal?: AbortSignal): Promise<T> {
            let response: Response;
            let data: any;
            const controller = new AbortController();
            const abort = () => controller.abort();
            if (signal?.aborted) abort();
            else signal?.addEventListener("abort", abort, { once: true });
            const timeout = setTimeout(
                () => controller.abort(),
                requestTimeout(path, method, body instanceof FormData),
            );
            const form = body instanceof FormData;
            try {
                response = await fetch(base + path, {
                    method,
                    keepalive: method === "PUT" && path.endsWith("/draft"),
                    headers: {
                        ...(body === undefined || form ? {} : { "Content-Type": "application/json" }),
                        ...(token ? { Authorization: `Bearer ${token}` } : {}),
                    },
                    ...(body === undefined ? {} : { body: form ? body : JSON.stringify(body) }),
                    signal: controller.signal,
                });
                if (response.status === 204) return undefined as T;
                try {
                    data = await response.json();
                } catch (error) {
                    if (controller.signal.aborted) throw error;
                    throw new ApiError(
                        response.ok ? 502 : response.status,
                        "服务返回了无法读取的响应，请稍后重试。",
                        retrySeconds(response),
                    );
                }
            } catch (reason) {
                if (signal?.aborted) throw signal.reason;
                if (reason instanceof ApiError) throw reason;
                if (controller.signal.aborted || (reason instanceof DOMException && reason.name === "AbortError")) {
                    throw new ApiError(408, "学习服务响应超时，请稍后重试。");
                }
                throw new ApiError(0, "无法连接学习服务，请检查连接后重试。");
            } finally {
                signal?.removeEventListener("abort", abort);
                clearTimeout(timeout);
            }
            if (!response.ok) {
                const fields = data?.error?.fields
                    ?.map((field: { message: string; location?: (string | number)[] }) =>
                        [field.location?.filter((part) => part !== "body").join("."), field.message]
                            .filter(Boolean)
                            .join("："),
                    )
                    .join("；");
                throw new ApiError(
                    response.status,
                    [data?.error?.message || `请求失败（${response.status}）`, fields].filter(Boolean).join("："),
                    retrySeconds(response),
                );
            }
            return data as T;
        },
    };
}
