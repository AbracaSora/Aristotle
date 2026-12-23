import { expect, it } from "vitest";
import { maskTutorNumbers } from "../components/tutorPrivacy";

it("遮盖多个号码和全角字符，保留原文排版和公式", () => {
    expect(maskTutorNumbers("Ｘ² ＝ ２，＋８６　１３８－００００－００００ 和 11010119900101001X")).toBe(
        "Ｘ² ＝ ２，[隐私已隐藏] 和 [隐私已隐藏]",
    );
    expect(maskTutorNumbers("栈 138 0000 0001")).toBe("栈 [隐私已隐藏]");
});
it("保留普通数字和更长的数字序列", () => {
    const text = "408 2026 0138000000009 O(n²)";
    expect(maskTutorNumbers(text)).toBe(text);
});
