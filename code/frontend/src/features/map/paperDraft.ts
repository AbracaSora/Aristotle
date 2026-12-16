import { computed, ref, watch } from "vue";
import { draftStatus } from "./paperState";
import type { Paper, PaperRef } from "./course";

interface Draft {
    total?: number;
    index: number;
    choices: Record<string, string>;
}

function key(account: string, sheet: PaperRef) {
    return "aristotle:paper:" + JSON.stringify([account, sheet.test_id, sheet.version]);
}

export function readDraft(account: string, sheet: PaperRef): Draft | undefined {
    if (!account || sheet.status !== "ready") return;
    try {
        const raw = localStorage.getItem(key(account, sheet));
        if (!raw) return;
        const saved = JSON.parse(raw);
        if (!Number.isSafeInteger(saved?.index) || saved.index < 0) return;
        if (!saved.choices || typeof saved.choices !== "object" || Array.isArray(saved.choices)) return;
        return saved;
    } catch {
        return;
    }
}

export function validDraft(sheet: Paper, saved?: Draft): Draft {
    const choices: Record<string, string> = {};
    if (!saved) return { index: 0, choices };
    for (const q of sheet.questions) {
        const choice = saved.choices[q.key];
        if (q.options.some((o) => o.id === choice)) choices[q.key] = choice;
    }
    return { index: saved.index < sheet.questions.length ? saved.index : 0, choices };
}

// 仅在用户修改答案或题号时写入，不让初始化覆盖原草稿。
export function usePaperDraft(account: string) {
    const index = ref(0);
    const choices = ref<Record<string, string>>({});
    const warning = ref("");
    const started = computed(() => draftStatus({ index: index.value, choices: choices.value }).started);
    let storageKey = "";
    let total = 0;

    function restore(sheet: Paper) {
        const id = key(account, sheet);
        if (id === storageKey) return;
        storageKey = "";
        total = sheet.questions.length;
        const saved = validDraft(sheet, readDraft(account, sheet));
        index.value = saved.index;
        choices.value = saved.choices;
        warning.value = "";
        if (account) storageKey = id;
    }

    function clear(sheet: PaperRef) {
        const id = key(account, sheet);
        if (storageKey === id) storageKey = "";
        try {
            localStorage.removeItem(id);
        } catch {
            warning.value = "当前浏览器无法清除本地草稿。";
        }
    }

    watch(
        [index, choices],
        () => {
            if (!storageKey) return;
            try {
                localStorage.setItem(storageKey, JSON.stringify({ total, index: index.value, choices: choices.value }));
                warning.value = "";
            } catch {
                warning.value = "浏览器无法保存草稿，离开页面后作答可能丢失。";
            }
        },
        { deep: true, flush: "sync" },
    );

    return { index, choices, started, warning, restore, clear };
}
