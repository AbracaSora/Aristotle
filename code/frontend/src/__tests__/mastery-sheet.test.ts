import { describe, expect, it } from "vitest";
import { sheetSubmission, restoredChoices } from "../features/map/masterySheet";
import type { PresetTask } from "../features/map/course";
const task: PresetTask = {
    id: "round",
    questions: [{ key: "q1:v1", stem: "题目", options: [{ id: "A", text: "甲" }] }],
    attempts: [],
    next_question_key: "q1:v1",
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
