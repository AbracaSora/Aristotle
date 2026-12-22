import { test, type Locator, type Page } from "@playwright/test";

const readingTime = { question: 5000, feedback: 4500, explanation: 8500 };

export async function readStep(target: Locator, kind: "question" | "feedback") {
    if (!test.info().config.metadata.studentDemo) return;
    await target.scrollIntoViewIfNeeded();
    await showCue(target.page(), kind === "question" ? "读题与选项" : "查看本题反馈", readingTime[kind]);
}

export async function explain(page: Page, message: string) {
    if (!test.info().config.metadata.studentDemo) return;
    console.log(message);
    await showCue(page, message, readingTime.explanation);
}

async function showCue(page: Page, message: string, duration: number) {
    await page.evaluate(
        ({ message, duration }) =>
            new Promise<void>((resolve) => {
                const panel = document.createElement("aside");
                panel.id = "student-demo-caption";
                panel.setAttribute("aria-label", "实机演示讲解");
                Object.assign(panel.style, {
                    position: "fixed",
                    top: "8px",
                    right: "8px",
                    zIndex: "2147483647",
                    maxWidth: "min(36em, 90vw)",
                    padding: "8px 12px",
                    borderRadius: "6px",
                    background: "#153d38",
                    color: "white",
                    font: "600 16px/1.5 system-ui, sans-serif",
                    boxShadow: "0 2px 8px #0003",
                });
                const pause = document.createElement("button");
                const next = document.createElement("button");
                pause.textContent = "暂停";
                next.textContent = "下一步";
                for (const button of [pause, next]) button.style.marginLeft = "8px";
                panel.append(message, pause, next);
                document.body.append(panel);
                let remaining = duration;
                let started = performance.now();
                const finish = () => {
                    window.clearTimeout(timer);
                    panel.remove();
                    resolve();
                };
                let timer: number | undefined = window.setTimeout(finish, remaining);
                pause.onclick = () => {
                    if (timer !== undefined) {
                        window.clearTimeout(timer);
                        timer = undefined;
                        remaining -= performance.now() - started;
                        pause.textContent = "继续";
                    } else {
                        started = performance.now();
                        timer = window.setTimeout(finish, remaining);
                        pause.textContent = "暂停";
                    }
                };
                next.onclick = finish;
            }),
        { message, duration },
    );
}
