import { expect, it } from "vitest";
import { directory, goal, subjectTitle, suggest, unlocks } from "../features/map/journey";
import type { CourseProgress } from "../features/map/course";

const a: CourseProgress = {
    knowledge_id: "a",
    total_count: 3,
    completed_count: 1,
    required_correct_count: 2,
    latest_correct_count: 0,
    status: "available",
    unlocked: true,
    ai_test_eligible: false,
    unmet_prerequisite_ids: [],
};
const b = { ...a, knowledge_id: "b" };
const locked = { ...b, unlocked: false };
const subject = {
    id: "data-structures",
    name: "data-structures",
    chapters: [
        {
            id: "c",
            name: "数据",
            knowledge_points: [
                { id: "a", name: "起点", description: "", prerequisite_ids: [] },
                { id: "b", name: "下一站", description: "", prerequisite_ids: ["a"] },
            ],
        },
    ],
};

it("优先继续最近的未完成练习，跳过锁定和无题项", () => {
    expect(suggest(["a", "b"], { a, b }, "b")).toEqual(b);
    expect(suggest(["a", "b"], { a, b: locked }, "b")).toEqual(a);
    expect(suggest(["a", "b"], { a: { ...a, total_count: 0 }, b: locked }, "")).toBeUndefined();
    expect(
        suggest(["a", "b"], { a: { ...a, completed_count: 3 }, b: { ...b, completed_count: 0 } }, "a")?.knowledge_id,
    ).toBe("b");
    expect(suggest(["a"], { a: { ...a, completed_count: 3, status: "mastered" } }, "")?.knowledge_id).toBe("a");
});

it("只展示后端确认的新解锁后继点", () => {
    const catalog = directory([subject]);
    const lesson = { catalog, location: catalog.get("a")!, before: { a, b: locked } };
    expect(unlocks(lesson, [a, b])).toEqual(["下一站"]);
    expect(unlocks(lesson, [a, locked])).toEqual([]);
    expect(unlocks({ ...lesson, before: { a, b } }, [a, b])).toEqual([]);
    expect(unlocks({ ...lesson, before: { a } }, [a, b])).toEqual([]);
});

it("区分做完、达标和掌握并保留发布名称", () => {
    expect(subjectTitle(subject)).toBe("数据结构");
    expect(subjectTitle({ ...subject, name: "算法基础" })).toBe("算法基础");
    expect(goal(a)).toContain("还剩 2 题");
    expect(goal({ ...a, total_count: 0 })).toContain("没有练习题");
    const complete = { ...a, completed_count: 3 };
    expect(goal(complete)).toContain("再订正 2 题");
    expect(goal({ ...complete, prerequisite_qualified: true })).toBe("已满足先修要求");
    expect(goal({ ...complete, latest_correct_count: 3 })).not.toContain("已掌握");
});
