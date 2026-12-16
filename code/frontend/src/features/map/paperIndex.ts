import type { CourseCall, PaperRef } from "./course";

export const newPaper = "new";
export interface PaperEntry {
    id: string;
    number: number;
    previousVersion?: number;
}

// 服务端按版本倒序返回，偏移量必须计入失败记录。只读取摘要。
export async function* paperPages(call: CourseCall, path: string) {
    let offset = 0;
    let total = Infinity;
    while (offset < total) {
        const page = await call<{ items: PaperRef[]; total: number; offset: number }>(
            path + "?limit=100&offset=" + offset,
        );
        if (offset && total !== page.total) throw new Error("试卷列表已变化，请刷新");
        total = page.total;
        if (page.offset !== offset || (!page.items.length && offset < total)) throw new Error("试卷列表已变化，请刷新");
        offset += page.items.length;
        yield { items: page.items, more: offset < total };
    }
}

export function visiblePapers(rows: PaperRef[]) {
    const unique = new Map(rows.map((row) => [row.test_id, row]));
    return [...unique.values()]
        .filter((row) => row.status !== "generation_failed")
        .sort((a, b) => b.version - a.version);
}

// 卷号仅用于显示。读取详情、交卷始终使用原始 test_id。
export function paperNumbers(rows: PaperRef[]) {
    return new Map(rows.map((sheet, i) => [sheet.test_id, rows.length - i]));
}
