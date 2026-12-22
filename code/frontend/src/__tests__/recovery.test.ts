import { ref } from "vue";
import { it, expect, vi, afterEach } from "vitest";
import { ApiError, createApiClient } from "../api";
import { usePracticeDraft } from "../features/map/practiceDraft";
import type { PresetTask } from "../features/map/course";

afterEach(() => vi.unstubAllGlobals());

it.each(["-1", "1.5", "abc", "0", "99999999999999999999"])("无效等待秒数 %s 保留错误文案，不锁定账号", async (raw) => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            new Response(JSON.stringify({ error: { message: "稍后登录" } }), {
                status: 429,
                headers: { "Retry-After": raw },
            }),
        ),
    );
    await expect(createApiClient().request("/auth/login", "POST")).rejects.toMatchObject({
        message: "稍后登录",
        retryAfter: undefined,
    });
});

const initial: PresetTask = {
    id: "sheet",
    draft_revision: 3,
    questions: [{ key: "q", stem: "题", options: [] }],
    attempts: [],
    policy_version: "mastery-v4",
};
it("断线保留最新选择，手动保存沿用最后确认的版本", async () => {
    const call = vi
        .fn()
        .mockRejectedValueOnce(new ApiError(0, "连接失败"))
        .mockResolvedValueOnce({ ...initial, draft_revision: 4, draft_answers: { q: "A" } });
    const writer = usePracticeDraft(call, ref(initial));
    writer.select("q", "A");
    await expect(writer.wait()).rejects.toThrow("连接失败");
    expect(writer.dirty()).toBe(true);
    await writer.save();
    expect(call).toHaveBeenLastCalledWith("/tasks/sheet/draft", "PUT", { answers: { q: "A" }, revision: 3 });
    expect(writer.dirty()).toBe(false);
    expect(writer.notice.value).toBe("草稿已保存");
});
it("冲突重读失败不覆盖选择，不重发旧草稿", async () => {
    const call = vi.fn().mockRejectedValueOnce(new ApiError(409, "冲突")).mockRejectedValueOnce(new Error("断线"));
    const writer = usePracticeDraft(call, ref(initial));
    writer.select("q", "B");
    await expect(writer.wait()).rejects.toThrow("重读失败");
    expect(writer.choices.value).toEqual({ q: "B" });
    expect(call).toHaveBeenCalledTimes(2);
    expect(writer.recovering.value).toBe(false);
});
