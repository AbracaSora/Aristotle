import { afterEach, describe, expect, it, vi } from "vitest";
import { sheetSubmission, restoredChoices, practicePosition } from "../features/map/masterySheet";
import type { PresetTask } from "../features/map/course";
const task: PresetTask = {
    id: "round",
    questions: [{ key: "q1:v1", stem: "题目", options: [{ id: "A", text: "甲" }] }],
    attempts: [],
    policy_version: "mastery-v4",
    draft_revision: 3,
};
describe("mastery whole sheet", () => {
    it("requires every question before creating submission IDs", () => {
        expect(() => sheetSubmission(task, {})).toThrow("全部题目");
    });
    it("captures revision and choices for exact replay", () => {
        const choices = { "q1:v1": "A" };
        const payload = sheetSubmission(task, choices);
        choices["q1:v1"] = "B";
        expect(payload.draft_revision).toBe(3);
        expect(payload.answers[0].selected_option_id).toBe("A");
        expect(payload.answers[0].submission_id).toBeTruthy();
    });
});
it("重读已提交的卷使用已交选项，优先于旧草稿", () => {
    const saved = {
        ...task,
        draft_answers: { "q1:v1": "B" },
        attempts: [
            {
                question_key: "q1:v1",
                selected_option_id: "A",
                answer: { option_id: "A" },
                correct: true,
                explanation: "自编解析",
            },
        ],
    };
    expect(restoredChoices(saved)).toEqual({ "q1:v1": "A" });
    expect(saved.draft_answers["q1:v1"]).toBe("B");
});

describe("普通卷续做位置", () => {
    const draft = {
        ...task,
        questions: ["first", "blank", "last"].map((key) => ({ ...task.questions[0], key })),
        draft_answers: { first: "A", last: "A" },
    };
    afterEach(() => {
        vi.unstubAllGlobals();
    });
    it("优先恢复同卷题目，跨账号、知识点或换卷时定位首个空题", () => {
        const entries = new Map<string, string>();
        vi.stubGlobal("localStorage", {
            getItem: (key: string) => entries.get(key),
            setItem: (key: string, value: string) => entries.set(key, value),
            removeItem: (key: string) => entries.delete(key),
        });
        const position = practicePosition("student", "point");
        position.remember(task.id, "last");
        expect(position.restore(draft)).toBe(2);
        expect(position.restore({ ...draft, id: "new" })).toBe(1);
        expect(practicePosition("other", "point").restore(draft)).toBe(1);
        expect(practicePosition("student", "other").restore(draft)).toBe(1);
        position.remember(task.id);
        expect(position.restore(draft)).toBe(1);
    });
    it("存储不可用时按草稿恢复，全答完时从第一题检查", () => {
        vi.stubGlobal("localStorage", undefined);
        const position = practicePosition("student", "point");
        position.remember(task.id, "last");
        expect(position.restore(draft)).toBe(1);
        expect(position.restore({ ...draft, draft_answers: { ...draft.draft_answers, blank: "A" } })).toBe(0);
    });
});
