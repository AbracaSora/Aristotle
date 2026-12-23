import { describe, expect, it } from "vitest";
import { reportReader, sourceLabel } from "../features/records/roundPresentation";
describe("真实轮次来源", () => {
    it("区分首练、再次练习、复习及不同卷型", () => {
        expect(["first", "retry", "review", "practice", "personal_practice", "final_test"].map(sourceLabel)).toEqual([
            "首练",
            "再次练习",
            "复习",
            "练习",
            "个人加练",
            "小测",
        ]);
        expect(sourceLabel("unknown")).toBe("unknown");
    });
});
it("只有最近发出的读取可更新报告和错误提示", () => {
    const read = reportReader(),
        first = read();
    expect(first()).toBe(true);
    const second = read();
    expect(first()).toBe(false);
    expect(second()).toBe(true);
});
