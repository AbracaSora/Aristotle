import { nextTick } from "vue";

// Let the browser capture both rendered Vue states, including changes in layout.
export function changeView(update: () => void) {
    if (
        typeof document === "undefined" ||
        !document.startViewTransition ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
        update();
        return nextTick();
    }
    const transition = document.startViewTransition(() => {
        update();
        return nextTick();
    });
    return transition.updateCallbackDone;
}
