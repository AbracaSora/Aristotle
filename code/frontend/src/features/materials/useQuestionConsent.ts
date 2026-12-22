import { computed, onUnmounted, ref } from "vue";
import { useMessage } from "naive-ui";

export function useQuestionConsent(account: string) {
    const key = "aristotle:question-consent:" + account;
    const consent = ref(false);
    const message = useMessage();
    function read() {
        try {
            consent.value = localStorage.getItem(key) === "1";
        } catch {
            consent.value = false;
        }
    }
    read();
    function sync(event: StorageEvent) {
        if (event.key === key || event.key === null) read();
    }
    window.addEventListener("storage", sync);
    onUnmounted(() => window.removeEventListener("storage", sync));
    return computed({
        get: () => consent.value,
        set(allowed: boolean) {
            consent.value = allowed;
            try {
                if (allowed) localStorage.setItem(key, "1");
                else localStorage.removeItem(key);
            } catch {
                message.warning("浏览器未能保存问答许可，请在下次进入时核对。");
            }
        },
    });
}
