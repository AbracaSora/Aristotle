import { ApiError } from "./api";

// Refresh cadence only. The API owns job deadlines and terminal states.
export const pollIntervalMs = {
    explanation: 1000,
    materialImport: 1200,
    paper: 1500,
    report: 2000,
    materials: 3000,
} as const;

// Only re-read authorized job status. Never replay POSTs or follow a previous session.
const statusPath = /^\/(?:me\/learning-report\/jobs|jobs|ai-tests|ai-practices)\/[^/?]+$/;
const transient = (error: unknown) =>
    error instanceof ApiError && ([0, 408, 429].includes(error.status) || error.status >= 500);

export async function withStatusRetry<T>(
    path: string,
    method: string,
    read: () => Promise<T>,
    current: () => boolean,
): Promise<T> {
    if (method !== "GET" || (path !== "/jobs" && !statusPath.test(path))) return read();
    for (let attempt = 0; ; attempt++) {
        try {
            return await read();
        } catch (error) {
            if (!transient(error) || attempt >= 2 || !current()) throw error;
            await new Promise((resolve) => setTimeout(resolve, 800 * (attempt + 1)));
            if (!current()) throw error;
        }
    }
}

const failures: Record<string, string> = {
    timeout: "生成报告超时。作答和已有报告均已保留，可稍后重新生成。",
    interrupted: "报告任务已中断。作答和已有报告均已保留，可重新生成。",
    provider_quota_exhausted: "模型服务的免费额度已用完。已有报告仍可查看。",
    quota_exceeded: "今日调用次数已用完，已有报告仍可查看。",
    disabled: "模型服务已禁用，请联系管理员。",
    settings_changed: "生成期间模型配置已更新，请重新生成。",
    rate_limited: "模型服务繁忙，请稍后重新生成。",
    network_error: "连接模型服务时中断，未自动再次生成。已有报告仍可查看。",
    not_configured: "尚未配置生成服务，请联系管理员。",
    invalid_config: "生成服务配置无效，请联系管理员。",
    unavailable: "模型服务暂不可用，请稍后重新生成。",
    invalid_output: "报告内容未通过校验，已保留上次成功的报告。",
};
export function reportFailure(code?: string) {
    return (code && failures[code]) || "报告未生成，请稍后重试。已有报告仍可查看。";
}
