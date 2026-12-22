import { afterEach, expect, it, vi } from "vitest";
import { ApiError, createApiClient, requestTimeout } from "../api";
import { withStatusRetry, reportFailure } from "../modelTasks";

afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
});

it("等待同步模型响应的上限覆盖服务端预算，异步任务按单个接口等待", () => {
    for (const path of ["/learning-assistant", "/retrieval/search", "/tasks/a/hints/b", "/jobs/a/run"]) {
        expect(requestTimeout(path, "POST")).toBeGreaterThan(65_000);
    }
    expect(requestTimeout("/me/learning-report/jobs/a", "GET")).toBe(15_000);
    expect(requestTimeout("/me/learning-report", "POST")).toBe(15_000);
});

it("报告、加练、资料、小测只重查同一个状态，限制次数", async () => {
    vi.useFakeTimers();
    for (const path of ["/me/learning-report/jobs/a", "/ai-tests/a", "/ai-practices/a", "/jobs/a", "/jobs"]) {
        const read = vi.fn().mockRejectedValue(new ApiError(408, "超时"));
        const result = expect(withStatusRetry(path, "GET", read, () => true)).rejects.toThrow("超时");
        await vi.runAllTimersAsync();
        await result;
        expect(read).toHaveBeenCalledTimes(3);
    }
});

it("不自动重发生成、提交、无权限请求或已切换会话的读取", async () => {
    for (const [method, status, active] of [
        ["POST", 503, true],
        ["GET", 403, true],
        ["GET", 408, false],
    ] as const) {
        const read = vi.fn().mockRejectedValue(new ApiError(status, "停止"));
        await expect(withStatusRetry("/jobs/id", method, read, () => active)).rejects.toThrow("停止");
        expect(read).toHaveBeenCalledTimes(1);
    }
    expect(reportFailure("timeout")).toContain("超时");
    expect(reportFailure("interrupted")).toContain("中断");
    expect(reportFailure("not-public")).not.toContain("not-public");
});

it("收到响应头后仍限制读取正文的时间", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
        "fetch",
        vi.fn(async (_url, options) => ({
            status: 200,
            ok: true,
            json: () =>
                new Promise((_resolve, reject) => {
                    options.signal.addEventListener("abort", () => reject(new Error("interrupted")));
                }),
        })),
    );
    const call = createApiClient("", "/api").request("/jobs/slow");
    const failure = expect(call).rejects.toMatchObject({ status: 408 });
    await vi.advanceTimersByTimeAsync(15001);
    await failure;
});
