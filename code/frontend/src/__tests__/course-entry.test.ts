import { describe, it, expect, vi } from "vitest";
import { canPractice, openPreset, retryPreset, readCourseMap, type CourseProgress } from "../features/map/course";

describe("知识点统一入口", () => {
    const row: CourseProgress = {
        knowledge_id: "stack",
        unlocked: true,
        status: "available",
        total_count: 3,
        completed_count: 0,
        latest_correct_count: 0,
        required_correct_count: 2,
        unmet_prerequisite_ids: [],
        ai_test_eligible: false,
    };
    const task = {
        id: "t",
        questions: [{ key: "q", stem: "栈", options: [] }],
        attempts: [],
        policy_version: "mastery-v4",
    };
    it("地图只读取正式目录和课程进度，点击直接进入预设任务", async () => {
        const call = vi
            .fn()
            .mockResolvedValueOnce([{ id: "ds" }])
            .mockResolvedValueOnce([row])
            .mockResolvedValueOnce(task);
        const map = await readCourseMap(call);
        expect(canPractice(map.progress.stack)).toBe(true);
        expect(await openPreset(call, row.knowledge_id)).toEqual(task);
        expect(call.mock.calls).toEqual([
            ["/subjects"],
            ["/progress"],
            ["/tasks", "POST", { mode: "practice", knowledge_id: "stack" }],
        ]);
    });
    it("无课程、无进度、锁定、无题时都不启动诊断", async () => {
        const call = vi.fn().mockResolvedValue([]);
        expect((await readCourseMap(call)).catalog).toEqual([]);
        expect(call).toHaveBeenCalledTimes(2);
        expect(canPractice(undefined)).toBe(false);
        expect(canPractice({ ...row, unlocked: false, status: "locked" })).toBe(false);
        expect(canPractice({ ...row, total_count: 0 })).toBe(false);
    });
    it("新版不依赖下一题字段，也不会自动重开", async () => {
        const sheet = { id: task.id, questions: task.questions, attempts: [], policy_version: "mastery-v4" };
        const call = vi.fn().mockResolvedValue(sheet);
        expect(await openPreset(call, "stack")).toEqual(sheet);
        expect(call.mock.calls[0][0]).toBe("/tasks");
        expect(call).toHaveBeenCalledTimes(1);
    });
    it("新版空卷和未知版本都不能开始", async () => {
        for (const policy_version of ["mastery-v4", "mastery-v5", "mastery-v2", undefined]) {
            const questions = policy_version === "mastery-v4" ? [] : task.questions;
            const call = vi
                .fn()
                .mockResolvedValue({ policy_version, questions, attempts: [], id: task.id, next_question_key: "q" });
            await expect(openPreset(call, "stack")).rejects.toThrow(
                policy_version === "mastery-v4" ? "暂无预设练习" : "版本不受支持",
            );
            expect(call).toHaveBeenCalledTimes(1);
        }
    });
    it("旧卷按下一题续做，缺失或无效题号不可重开", async () => {
        const old = { ...task, policy_version: "mastery-v3" };
        const resumed = { ...old, next_question_key: "q" };
        const call = vi
            .fn()
            .mockResolvedValueOnce(resumed)
            .mockResolvedValueOnce(old)
            .mockResolvedValueOnce({ ...old, next_question_key: "missing" });
        expect(await openPreset(call, "stack")).toEqual(resumed);
        await expect(openPreset(call, "stack")).rejects.toThrow("续做");
        await expect(openPreset(call, "stack")).rejects.toThrow("续做");
        expect(call).toHaveBeenCalledTimes(3);
    });
    it("旧卷已全部作答才进入复习，复习卷可从未答题继续", async () => {
        const base = { ...task, policy_version: "mastery-v3", questions: [...task.questions, { key: "q2" }] };
        const partial = { ...base, attempts: [{ question_key: "q" }], next_question_key: "q2" };
        const finished = { ...base, attempts: [...partial.attempts, { question_key: "q2" }], next_question_key: null };
        const call = vi
            .fn()
            .mockResolvedValueOnce(finished)
            .mockResolvedValueOnce({ ...partial, id: "review" });
        expect(await openPreset(call, "stack")).toMatchObject({ id: "review", next_question_key: "q2" });
        expect(call.mock.calls[1]).toEqual(["/tasks/t/retry-preset", "POST"]);
        const incomplete = vi.fn().mockResolvedValue({ ...partial, next_question_key: null });
        await expect(openPreset(incomplete, "stack")).rejects.toThrow("续做");
        expect(incomplete).toHaveBeenCalledTimes(1);
    });
    it("拒绝旧任务结构，不拼接诊断题", async () => {
        const call = vi.fn().mockResolvedValue({ questions: [{ key: "other" }] });
        await expect(openPreset(call, "stack")).rejects.toThrow("版本不受支持");
        expect(call).toHaveBeenCalledTimes(1);
    });
    it("重开收到旧版时不进入逐题流程", async () => {
        const call = vi.fn().mockResolvedValue({ ...task, policy_version: "mastery-v2" });
        await expect(retryPreset(call, task.id)).rejects.toThrow("版本不受支持");
        expect(call).toHaveBeenCalledTimes(1);
    });
    it("完成后通过同一个知识点的预设重练接口复习", async () => {
        const call = vi.fn().mockResolvedValue(task);
        expect(await retryPreset(call, task.id)).toEqual(task);
        expect(call.mock.calls).toEqual([["/tasks/t/retry-preset", "POST"]]);
        expect(canPractice({ ...row, status: "mastered" })).toBe(true);
    });
});
