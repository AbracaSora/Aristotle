import { test, type Page } from "@playwright/test";

// Only the live demonstration pauses. The same actions and assertions run in ordinary E2E.
export async function explain(page: Page, message: string) {
  if (!test.info().config.metadata.studentDemo) return;
  console.log(message);
  await page.evaluate(text => {
    const caption = document.createElement("aside");
    caption.id = "student-demo-caption";
    caption.textContent = text;
    Object.assign(caption.style, {
      position: "fixed", top: "10px", left: "50%", transform: "translateX(-50%)",
      zIndex: "2147483647", pointerEvents: "none", padding: "10px 20px", borderRadius: "6px",
      maxWidth: "90vw", width: "max-content", background: "#153d38", color: "white",
      font: "600 18px/1.5 system-ui, sans-serif", boxShadow: "0 2px 8px #0003",
    });
    document.body.append(caption);
  }, message);
  await page.waitForTimeout(3200);
  await page.locator("#student-demo-caption").evaluate(element => element.remove());
}
