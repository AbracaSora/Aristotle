import { describe, it, expect, vi } from "vitest";
import { canPractice, openPreset, readCourseMap, type CourseProgress } from "../features/map/course";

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
    const task = { id: "t", questions: [{ key: "q", stem: "栈", options: [] }], attempts: [], next_question_key: "q" };
    it("地图只读取正式目录和课程进度，点击直接进入预设任务", async () => {
        const call = vi
            .fn()
            .mockResolvedValueOnce([{ id: "ds" }])
            .mockResolvedValueOnce([row])
            .mockResolvedValueOnce(task);
        const map = await readCourseMap(call);
        expect(canPractice(map.progress.stack)).toBe(true);
        expect(await openPreset(call, row.knowledge_id)).toEqual({ task, review: false });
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
    it("拒绝旧任务结构，不拼接诊断题", async () => {
        const call = vi.fn().mockResolvedValue({ questions: [{ key: "other" }] });
        await expect(openPreset(call, "stack")).rejects.toThrow("暂无预设练习");
        expect(call).toHaveBeenCalledTimes(1);
    });
    it("完成后通过同一个知识点的预设重练接口复习", async () => {
        const call = vi.fn().mockResolvedValue(task);
        expect(await openPreset(call, "stack", { ...task, next_question_key: null })).toEqual({ task, review: true });
        expect(call.mock.calls).toEqual([["/tasks/t/retry-preset", "POST"]]);
        expect(canPractice({ ...row, status: "mastered" })).toBe(true);
    });
});
