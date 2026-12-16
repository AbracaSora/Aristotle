import { expect, it } from "vitest";
import { directory } from "../features/map/journey";
import {
    marker,
    practiceAction,
    practiceHint,
    prerequisiteTags,
    reachablePrerequisite,
    recommend,
} from "../features/map/mapGuidance";
import type { CourseProgress } from "../features/map/course";

const row: CourseProgress = {
    knowledge_id: "a",
    status: "available",
    unlocked: true,
    total_count: 3,
    completed_count: 0,
    latest_correct_count: 0,
    required_correct_count: 2,
    prerequisite_qualified: false,
    ai_test_eligible: false,
    unmet_prerequisite_ids: [],
};
const a = { id: "a", name: "起点", description: "", prerequisite_ids: [] };
const b = { ...a, id: "b", prerequisite_ids: ["a"] };
const c = { ...a, id: "c", prerequisite_ids: ["b"] };
const catalog = directory([
    {
        id: "ds",
        name: "数据结构",
        chapters: [
            { id: "one", name: "第一章", knowledge_points: [a] },
            { id: "two", name: "第二章", knowledge_points: [b, c] },
        ],
    },
]);
const partial = { ...row, completed_count: 1 };
const passed: CourseProgress = {
    ...row,
    status: "mastered",
    completed_count: 3,
    latest_correct_count: 1,
    ai_test_eligible: true,
};
const qualified = { ...passed, latest_correct_count: 2, prerequisite_qualified: true };
const locked: CourseProgress = {
    ...row,
    knowledge_id: "b",
    status: "locked",
    unlocked: false,
    unmet_prerequisite_ids: ["a"],
};

it("地图未做完时不展示剩余题数和先修门槛", () => {
    expect(practiceHint(row)).toBe("");
    expect(practiceHint({ ...partial, completed_count: 2, latest_correct_count: 2 })).toBe("");
});

it("小测通过仍可待订正，先修达标后才转为复习", () => {
    expect(practiceAction(passed)).toBe("订正练习");
    expect(practiceHint(passed)).toContain("再订正 1 题");
    expect(marker("a", { a: passed }, "a")).toBe("待订正");
    expect(recommend([a], { a: passed }, "")).toBe(a);
    expect(practiceAction(qualified)).toBe("复习");
    expect(recommend([a], { a: qualified }, "a")).toBeUndefined();
    expect(practiceHint({ ...qualified, status: "completed" })).toContain("通过最终小测");
});

it("初次使用、恢复进度和已完成先修时的推荐不同", () => {
    expect(practiceAction(row)).toBe("开始学习");
    expect(marker("a", { a: row }, "")).toBe("推荐起点");
    expect(practiceAction(partial)).toBe("继续学习");
    expect(marker("a", { a: partial }, "a")).toBe("上次学习");
    expect(marker("a", { a: partial }, "")).toBe("继续学习");
    const rows = { a: row, b: { ...partial, knowledge_id: "b" }, c: { ...row, knowledge_id: "c" } };
    expect(recommend([a, b, c], rows, "")).toBe(b);
    expect(recommend([a, b, c], { ...rows, b: { ...qualified, knowledge_id: "b" } }, "b")).toBe(c);
    expect(marker("c", rows, "b")).toBe("推荐下一步");
});

it("沿未达标先修跨章找到可练习点，优先推荐直接可练的前驱", () => {
    const rows = { a: row, b: locked, c: { ...locked, knowledge_id: "c", unmet_prerequisite_ids: ["b"] } };
    expect(reachablePrerequisite(c, catalog, rows)).toEqual(catalog.get("a"));
    expect(reachablePrerequisite(c, catalog, { ...rows, b: partial })).toEqual(catalog.get("b"));
    expect(
        reachablePrerequisite(c, catalog, { ...rows, c: { ...rows.c, unmet_prerequisite_ids: [] } }),
    ).toBeUndefined();
    expect(reachablePrerequisite(a, catalog, rows)).toBeUndefined();
});

it("缺失、无题、异常依赖和循环不可创建练习或引导到不存在的点", () => {
    const empty = { ...row, total_count: 0 };
    expect(practiceAction(empty)).toBe("");
    expect(practiceHint(locked)).toBe("");
    expect(practiceAction()).toBe("");
    expect(recommend([a, b, c], { a: empty, b: locked }, "")).toBeUndefined();
    expect(reachablePrerequisite(b, catalog, { a: empty, b: locked })).toBeUndefined();
    const cycle = { ...a, prerequisite_ids: ["b", "missing"] };
    const missing = { ...locked, knowledge_id: "a", unmet_prerequisite_ids: ["b", "missing", "c"] };
    expect(reachablePrerequisite(cycle, catalog, { a: missing, b: locked, c: row })).toBeUndefined();
});

it("已开放显示全部先修，未解锁只显示服务端确认未达标的先修", () => {
    const point = { ...c, prerequisite_ids: ["a", "b"] };
    const rows = { a: qualified, b: passed, c: row };
    expect(prerequisiteTags(a, rows)).toEqual([]);
    expect(prerequisiteTags(point, rows)).toEqual([
        { id: "a", qualified: true },
        { id: "b", qualified: false },
    ]);
    expect(prerequisiteTags(point, { ...rows, c: { ...locked, unmet_prerequisite_ids: ["b", "x"] } })).toEqual([
        { id: "b", qualified: false },
    ]);
    expect(prerequisiteTags(point, {})).toEqual([]);
});
