import { it, expect, vi, afterEach } from "vitest";
import { useLearning } from "../useLearning";
import { openPreset, readCourseMap, type PaperRef } from "../features/map/course";
import { paperAction, paperState, draftStatus } from "../features/map/paperState";
import { newPaper, visiblePapers } from "../features/map/paperIndex";

afterEach(() => vi.unstubAllGlobals());

it("选择知识点前只加载课程，明确开始练习才创建任务", async () => {
    const call = vi
        .fn()
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce([])
        .mockResolvedValueOnce({ id: "t", questions: [{ key: "q" }], policy_version: "mastery-v4", attempts: [] });
    await readCourseMap(call);
    expect(call.mock.calls).toEqual([["/subjects"], ["/progress"]]);
    await openPreset(call, "linear");
    expect(call).toHaveBeenLastCalledWith("/tasks", "POST", { knowledge_id: "linear", mode: "practice" });
});
it("阅读介绍或恢复会话不能恢复旧诊断或创建作答证据", () => {
    const session = useLearning();
    for (const name of ["requestTask", "selectTask", "submit", "task", "pendingSubmission"])
        expect(session).not.toHaveProperty(name);
});
it("切换知识点只替换试卷列表，不混用旧卷或删除历史", () => {
    const first = paperState([ready], true);
    const other = paperState([previous], true);
    expect(first.preferred).toBe(ready.test_id);
    expect(other.entry(ready.test_id)).toBeUndefined();
    expect(first.entry(ready.test_id)?.number).toBe(1);
    expect(other.entry(previous.test_id)?.number).toBe(1);
});
it("加载任务失败时不回退到诊断或另开一个任务", async () => {
    const call = vi.fn().mockRejectedValue(new Error("读取失败"));
    await expect(openPreset(call, "linear")).rejects.toThrow("读取失败");
    expect(call).toHaveBeenCalledTimes(1);
});
it("切换会话后丢弃旧请求结果", async () => {
    let finish!: (response: Response) => void;
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockImplementationOnce(
                () =>
                    new Promise((resolve) => {
                        finish = resolve;
                    }),
            )
            .mockResolvedValueOnce(new Response(null, { status: 204 })),
    );
    const session = useLearning();
    const pending = session.call("/progress");
    await session.logout();
    finish(Response.json([{ knowledge_id: "old" }]));
    await expect(pending).rejects.toThrow("会话已切换");
});

const previous: PaperRef = { test_id: "previous", version: 4, status: "submitted", passed: false };
const ready: PaperRef = { test_id: "current", version: 5, status: "ready" };
it.each(["generating", "ready"])("地图和结果页统一优先进行中的卷 %s", (status) => {
    const state = paperState([{ ...ready, status }, previous], true);
    expect(state.active?.test_id).toBe(state.preferred);
    expect(state.canCreate).toBe(false);
    expect(state.entry(newPaper)).toBeUndefined();
    expect(state.entry(previous.test_id)).toEqual({ id: "previous", number: 1 });
    expect(paperAction(state.active).button).toBe(status === "ready" ? "开始小测" : "查看进度");
});
it("草稿、只读结果和失效卷的操作一致", () => {
    expect(paperAction(ready, draftStatus({ index: 1, choices: {} }).started).button).toBe("继续小测");
    expect(paperAction(previous, true).button).toBe("查看结果");
    expect(paperAction({ ...ready, status: "abandoned" }).button).toBe("");
    expect(draftStatus({ index: 0, choices: { q: "B" }, total: 3 }).label).toBe("已答 1/3");
});
it("未通过可新增，已通过、无资格或列表未确认均不能新增", () => {
    const rows = visiblePapers([{ ...ready, status: "generation_failed" }, previous]);
    expect(paperState(rows, true).entry(newPaper)).toEqual({ id: newPaper, number: 2, previousVersion: 4 });
    expect(paperState(rows, false).canCreate).toBe(false);
    expect(paperState(rows, true, true).canCreate).toBe(false);
    expect(paperState([{ ...previous, passed: true }], false).canCreate).toBe(false);
    // 旧版本的通过记录不能覆盖当前版本的服务端资格。
    expect(paperState([{ ...previous, passed: true }], true).canCreate).toBe(true);
});

// 扫描生产源码，防止未挂载的旧任务入口在后续修改中重新出现。
it("预设练习和小测各自只有一个挂载点与写入入口", () => {
    const sources = import.meta.glob<string>(["../**/*.vue", "../**/*.ts", "!../__tests__/**"], {
        query: "?raw",
        import: "default",
        eager: true,
    });
    function owners(pattern: RegExp) {
        return Object.entries(sources).flatMap(([name, source]) => Array.from(source.matchAll(pattern), () => name));
    }
    const map = "../features/map/";
    expect(owners(/<LessonSpace\b/g)).toEqual(["../App.vue"]);
    expect(owners(/<PresetPractice\b/g)).toEqual([map + "LessonSpace.vue"]);
    expect(owners(/<FinalPaper\b/g)).toEqual([map + "LessonSpace.vue"]);
    expect(owners(/["'`]\/tasks["'`]\s*,\s*["']POST["']/g)).toEqual([map + "course.ts"]);
    expect(owners(/\/retry-preset\b/g)).toEqual([map + "course.ts"]);
    expect(owners(/\/attempts["'`]\s*,\s*["']POST["']/g)).toEqual([map + "usePresetAnswers.ts"]);
    expect([...new Set(owners(/next_question_key/g))].sort()).toEqual(
        ["LegacyPractice.vue", "course.ts", "usePresetAnswers.ts"].map((file) => map + file),
    );
    expect(owners(/<LegacyPractice\b/g)).toEqual([map + "PresetPractice.vue"]);
    expect(owners(/<LegacyQuestionChat\b/g)).toEqual(["../components/TutorPanel.vue"]);
    expect(owners(/<MasteryPractice\b/g)).toEqual([map + "PresetPractice.vue"]);
    expect(owners(/<TutorPanel\b/g)).toEqual(["../App.vue"]);
    expect(owners(/QuestionAssistant|presetTutor/g)).toEqual([]);
    expect(owners(/\/ai-tests["'`]/g)).toEqual([map + "paperState.ts"]);
    expect(owners(/\/diagnostics\b/g)).toEqual([]);
});
