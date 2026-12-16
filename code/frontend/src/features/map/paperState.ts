import type { PaperRef } from "./course";
import { newPaper, paperNumbers, type PaperEntry } from "./paperIndex";

export const generateLabel = "生成并开始";
export function paperPath(knowledgeId: string) {
    return "/knowledge-points/" + encodeURIComponent(knowledgeId) + "/ai-tests";
}

// 两个入口共享试卷状态、可执行操作和文案。历史列表也展示已失效卷。
export function paperAction(sheet?: PaperRef, started = false) {
    switch (sheet?.status) {
        case "generating":
            return { label: "生成中", button: "查看进度", active: true };
        case "ready":
            return { label: "可作答", button: started ? "继续小测" : "开始小测", active: true };
        case "submitted":
            return { label: "已提交", button: "查看结果", active: false };
        default:
            return { label: "已失效", button: "", active: false };
    }
}

export function draftStatus(saved?: { choices: Record<string, string>; index: number; total?: number }) {
    const count = Object.keys(saved?.choices ?? {}).length;
    const started = !!(count || saved?.index);
    let label = started ? "进行中" : "未作答";
    if (count && saved?.total && Number.isSafeInteger(saved.total) && count <= saved.total) {
        label = "已答 " + count + "/" + saved.total;
    }
    return { started, label };
}

// 接收按版本降序排列的有效摘要。未完整加载时不能推断没有进行中的卷。
export function paperState(rows: PaperRef[], eligible: boolean, loading = false) {
    const active = rows.find((row) => paperAction(row).active);
    const submitted = rows.find((row) => row.status === "submitted");
    // 历史可能包含旧版课程已通过的试卷。当前课程的出卷资格以进度接口为准。
    const canCreate = eligible && !active && !loading;
    const preferred = active?.test_id ?? (canCreate ? newPaper : submitted?.test_id);
    const numbers = paperNumbers(rows);
    function entry(id: string): PaperEntry | undefined {
        if (id === newPaper) {
            if (!canCreate) return;
            return { id, number: rows.length + 1, previousVersion: rows[0]?.version ?? 0 };
        }
        const sheet = rows.find((row) => row.test_id === id);
        const number = numbers.get(id);
        if (number && paperAction(sheet).button) return { id, number };
    }
    let reason = "";
    if (active) reason = "完成当前卷后才能新增小测。";
    else if (!eligible && submitted) reason = "已通过小测，不能再次出卷。";
    return { active, preferred, canCreate, numbers, entry, reason };
}
