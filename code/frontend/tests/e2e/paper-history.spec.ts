import { expect, test } from "@playwright/test";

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
  await page.goto("/");
  await page.getByRole("button",{name:/进入学习空间/}).click();
  await page.getByRole("button",{name:"学习地图",exact:true}).first().click();
  await page.getByRole("button",{name:"data-structures",exact:true}).click();
  await page.getByRole("button",{name:"线性结构与栈",exact:true}).click();
  await page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础",{exact:true})}).getByRole("button",{name:"进入学习"}).click();
  const paper=page.getByRole("region",{name:"最终小测"});
  await paper.getByRole("button",{name:"第 5 卷",exact:true}).click();
  await paper.getByRole("button",{name:"加载更早试卷"}).click();
  await expect(paper.getByText("历史记录 5",{exact:true})).toBeVisible();
  await paper.getByRole("button",{name:"第 1 卷",exact:true}).click();
  await expect(paper.getByText("历史记录 1",{exact:true})).toBeVisible();
  await expect(paper.getByRole("button",{name:"加载更早试卷"})).toHaveCount(0);
  expect(offsets).toContain(20);
});
