import { expect, test, type Page } from "@playwright/test";

async function openHistory(page: Page) {
  await page.goto("/");
  await page.getByRole("button",{name:/进入学习空间/}).click();
  await page.getByRole("link",{name:"Aristotle 首页"}).click();
  await page.getByRole("button", { name: "预设练习与小测", exact: true }).click();
  await page.getByRole("button",{name:"data-structures",exact:true}).click();
  await page.getByRole("button",{name:"线性结构与栈",exact:true}).click();
  await page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础",{exact:true})}).getByRole("button",{name:"进入学习"}).click();
  return page.getByRole("region",{name:"最终小测"});
}

test("翻页保留正在查看的试卷，可以打开第二页的旧卷", async ({page}) => {
  const sheets=Array.from({length:21},(_,i)=>({test_id:"history-"+(21-i),version:21-i,status:"generation_failed"}));
  const offsets:number[]=[];
  await page.route("**/knowledge-points/*/ai-tests?*",async route=>{
    const offset=Number(new URL(route.request().url()).searchParams.get("offset"));
    offsets.push(offset);
    await route.fulfill({json:{items:sheets.slice(offset,offset+20),total:21,limit:20,offset}});
  });
  await page.route("**/api/v1/ai-tests/history-*", async route=>{
    const row=sheets.find(s=>route.request().url().endsWith("/"+s.test_id))!;
    await route.fulfill({json:{...row,questions:[],result:null,error:{message:"历史记录 "+row.version}}});
  });
  const paper = await openHistory(page);
  await paper.getByRole("button",{name:"第 5 卷",exact:true}).click();
  await paper.getByRole("button",{name:"加载更早试卷"}).click();
  await expect(paper.getByText("历史记录 5",{exact:true})).toBeVisible();
  await paper.getByRole("button",{name:"第 1 卷",exact:true}).click();
  await expect(paper.getByText("历史记录 1",{exact:true})).toBeVisible();
  await expect(paper.getByRole("button",{name:"加载更早试卷"})).toHaveCount(0);
  expect(offsets).toContain(20);
});

function gate() {
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  return { wait, release };
}

for (const switchPaper of [false, true]) {
  test(switchPaper ? "切到旧卷后迟到的生成结果不抢回焦点" : "历史页仍在加载时新卷就绪会自动显示", async ({ page }) => {
    const olderPage = gate();
    const detailPoll = gate();
    const pollStarted = gate();
    const listStarted = gate();
    const sheets = Array.from({ length: 21 }, (_, i) => ({
      test_id: "paper-" + (21 - i), version: 21 - i, status: i ? "generation_failed" : "generating",
    }));
    let reads = 0;
    await page.route("**/knowledge-points/*/ai-tests?*", async route => {
      const offset = Number(new URL(route.request().url()).searchParams.get("offset"));
      if (offset) {
        listStarted.release();
        await olderPage.wait;
      }
      await route.fulfill({ json: { items: sheets.slice(offset, offset + 20), offset, total: 21 } });
    });
    await page.route("**/api/v1/ai-tests/paper-*", async route => {
      const row = sheets.find(sheet => route.request().url().endsWith("/" + sheet.test_id))!;
      let status = row.status;
      if (row.version === 21 && ++reads > 1) {
        pollStarted.release();
        await detailPoll.wait;
        status = "ready";
      }
      await route.fulfill({ json: { ...row, status, questions: [], result: null, error: null } });
    });
    const paper = await openHistory(page);
    await expect(paper.getByRole("status")).toContainText("正在生成");
    try {
      if (switchPaper) {
        await pollStarted.wait;
        await paper.getByRole("button", { name: "第 5 卷", exact: true }).click({ timeout: 5500 });
        const returned = page.waitForResponse(response => response.url().endsWith("/ai-tests/paper-21"));
        detailPoll.release();
        await (await returned).finished();
        await page.evaluate(() => new Promise<void>(done => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
        await expect(paper.getByRole("button", { name: "第 5 卷", exact: true })).toHaveAttribute("aria-current", "true");
        await expect(paper.getByRole("button", { name: "提交整卷" })).toHaveCount(0);
      } else {
        await paper.getByRole("button", { name: "加载更早试卷" }).click();
        await listStarted.wait;
        detailPoll.release();
        await expect(paper.getByRole("button", { name: "提交整卷" })).toBeVisible({ timeout: 8000 });
        olderPage.release();
        await expect(paper.getByRole("button", { name: "第 1 卷", exact: true })).toBeVisible();
        await expect(paper.getByRole("button", { name: "第 21 卷", exact: true })).toHaveAttribute("aria-current", "true");
      }
    } finally {
      olderPage.release();
      detailPoll.release();
    }
  });
}
