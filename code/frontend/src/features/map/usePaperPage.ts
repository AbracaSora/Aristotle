import { createRequestId } from "../../requestId";
import { onBeforeUnmount, ref, watch, type Ref } from "vue";

// 与知识点页面共用当前会话，浏览器后退和页面返回走同一条路径。
export function usePaperPage(showingResults: Ref<boolean>) {
    const paperOpen = ref(false);
    const entry = createRequestId();
    const selected = ref("");
    const listeners = new AbortController();

    function openPaper() {
        if (!selected.value || paperOpen.value) return;
        window.addEventListener("popstate", syncPage, { signal: listeners.signal });
        history.pushState({ ...history.state, lessonEntry: entry, finalPaper: selected.value }, "");
        paperOpen.value = true;
    }

    watch(selected, (id) => {
        if (!id || !paperOpen.value || history.state?.lessonEntry !== entry) return;
        history.replaceState({ ...history.state, finalPaper: id }, "");
    });

    function syncPage() {
        const state = history.state;
        paperOpen.value = showingResults.value && state?.lessonEntry === entry && state.finalPaper === selected.value;
    }

    onBeforeUnmount(() => listeners.abort());

    return { selected, paperOpen, openPaper, closePaper: () => history.back() };
}
