import { expect, test } from "@playwright/test";

test("地图用雾蓝和松绿色区分做完有错和全部正确", async ({ page }) => {
  await page.route("**/api/v1/progress", async route => {
    const response = await route.fetch();
    const rows = await response.json();
    for (const row of rows) {
      row.unlocked = true;
      row.status = row.knowledge_id === "stack" ? "completed" : "available";
      row.completed_count = row.total_count;
      row.latest_correct_count = row.knowledge_id === "stack" ? row.total_count : row.total_count - 1;
    }
    await route.fulfill({ response, json: rows });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
  await page.getByRole("button", { name: "data-structures", exact: true }).click();
  await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
  const surface = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img");
  await expect.poll(() => surface.evaluate(element => {
    const canvas = element as HTMLCanvasElement;
    const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    const colors = new Set<number>();
    for (let i = 0; i < pixels.length; i += 4) {
      const rgb = pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2];
      if (rgb === 0x8caabd || rgb === 0x40876c) colors.add(rgb);
    }
    return colors.size;
  })).toBe(2);
});
