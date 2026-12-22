import { expect, it } from "vitest";
import { directory, goal, subjectTitle, resumePoint, unlocks } from "../features/map/journey";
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

it("恢复最近的练习，跳过锁定、无题和已离开目录的知识点", () => {
    const catalog = directory([subject]);
    expect(resumePoint(catalog, { a, b }, "b")).toEqual(catalog.get("b"));
    expect(resumePoint(catalog, { a, b: locked }, "b")).toBeUndefined();
    expect(resumePoint(catalog, { a: { ...a, total_count: 0 } }, "a")).toBeUndefined();
    expect(resumePoint(catalog, { deleted: a }, "deleted")).toBeUndefined();
    expect(resumePoint(catalog, { a: { ...a, completed_count: 3, status: "mastered" } }, "a")).toEqual(
        catalog.get("a"),
    );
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
