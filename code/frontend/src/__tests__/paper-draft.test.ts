import { afterEach, expect, it, vi } from "vitest";
import { readDraft, usePaperDraft, validDraft } from "../features/map/paperDraft";
import type { Paper } from "../features/map/course";

const sheet: Paper = {
    test_id: "test",
    version: 1,
    status: "ready",
    error: null,
    result: null,
    questions: ["first", "second"].map((key) => ({ key, stem: key, options: [{ id: "A", text: "甲" }] })),
};

afterEach(() => {
    vi.unstubAllGlobals();
});

it("草稿按账号、试卷和版本隔离，交卷后清除", () => {
    const db = new Map<string, string>();
    vi.stubGlobal("localStorage", {
        getItem: db.get.bind(db),
        setItem: db.set.bind(db),
        removeItem: db.delete.bind(db),
    });
    const draft = usePaperDraft("one");
    draft.restore(sheet);
    draft.choices.value.first = "A";
    draft.index.value = 1;
    expect(readDraft("two", sheet)).toBeUndefined();
    expect(readDraft("one", { ...sheet, version: 2 })).toBeUndefined();
    expect(readDraft("one", { ...sheet, test_id: "other" })).toBeUndefined();
    expect(readDraft("one", { ...sheet, status: "submitted" })).toBeUndefined();
    const resume = usePaperDraft("one");
    resume.restore(sheet);
    expect(resume.choices.value).toEqual({ first: "A" });
    expect(resume.index.value).toBe(1);
    resume.clear(sheet);
    expect(db.size).toBe(0);
});

it("无效题号回到首题，仅恢复匹配的选项", () => {
    expect(validDraft(sheet, { index: 5, choices: { first: "A", second: "X", third: "A" } })).toEqual({
        index: 0,
        choices: { first: "A" },
    });
    vi.stubGlobal("localStorage", { getItem: () => "{bad" });
    expect(readDraft("one", sheet)).toBeUndefined();
});

it("本地存储不可用时保留当前作答并明确提示", () => {
    vi.stubGlobal("localStorage", undefined);
    const draft = usePaperDraft("one");
    draft.restore(sheet);
    draft.choices.value.first = "A";
    expect(draft.warning.value).toContain("无法保存");
    expect(draft.choices.value.first).toBe("A");
});
