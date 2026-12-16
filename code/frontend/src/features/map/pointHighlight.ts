import { onBeforeUnmount } from "vue";
import { animate } from "popmotion";

export function usePointHighlight() {
    let cancel: (() => void) | undefined;

    function clear() {
        cancel?.();
        cancel = undefined;
    }

    function highlight(card: HTMLElement) {
        clear();
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        const fade = animate({
            from: "#ffe19a",
            to: getComputedStyle(card).backgroundColor,
            duration: 900,
            onUpdate: (color) => {
                card.style.backgroundColor = color;
            },
            onComplete: () => {
                card.style.removeProperty("background-color");
                cancel = undefined;
            },
        });
        cancel = () => {
            fade.stop();
            card.style.removeProperty("background-color");
        };
    }

    onBeforeUnmount(clear);
    return { highlight, clear };
}
