import { expect, test } from "@playwright/test";
import path from "node:path";
import { readFile } from "node:fs/promises";

test("PDF 经确认和授权后解释可追溯至原页，删除后停止检索", async ({page}, info) => {
  const title="线性序列的前驱";
  await page.goto("/");
  await page.getByRole("textbox",{name:"账号"}).fill("pdf-reader");
  await page.getByRole("textbox",{name:"密码"}).fill("demo-password");
  await page.getByRole("button",{name:/进入学习空间/}).click();
  await page.getByRole("button",{name:"当前学习安排"}).click();
  await page.locator("#map-scope").click();
  await page.locator(".n-base-select-option").filter({hasText:"data-structures · 线性结构与栈"}).click();
  const changed=page.waitForResponse(r=>r.url().endsWith("/learning-scope")&&r.request().method()==="PATCH");
  await page.getByRole("button",{name:"确认范围"}).click();
  expect((await changed).ok()).toBeTruthy();
  // The private material-management UI is WIP. Prepare the fixture through its API.
  const token=await page.evaluate(()=>sessionStorage.getItem("aristotle-api-token"));
  const headers={Authorization:"Bearer "+token};
  const pdf=await readFile(path.join(path.dirname(info.file),"fixtures","linear-notes.pdf"));
  const upload=await page.request.post("/api/v1/material-imports/pdf",{headers,multipart:{
    title,file:{name:"linear-notes.pdf",mimeType:"application/pdf",buffer:pdf},
  }});
  expect(upload.ok()).toBeTruthy();
  const job=await upload.json();
  await expect.poll(async()=> (await (await page.request.get("/api/v1/jobs/"+job.id,{headers})).json()).status).toBe("succeeded");
  const list=await (await page.request.get("/api/v1/materials",{headers})).json();
  const material=list.items.find((item:{title:string})=>item.title===title);
  const chunk=material.chunks[0];
  const materialPath="/api/v1/materials/"+material.id;
  expect((await page.request.patch(materialPath+"/chunks/"+chunk.id,{headers,data:{
    knowledge_id:chunk.knowledge_id,status:"confirmed",
  }})).ok()).toBeTruthy();
  async function sources() {
    await page.getByRole("link",{name:"Aristotle 首页"}).click();
    await page.getByRole("button",{name:"data-structures",exact:true}).click();
    await page.getByRole("button",{name:"线性结构与栈",exact:true}).click();
    await page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础",{exact:true})}).getByRole("button").click();
    const sources=page.getByRole("region",{name:"相关资料与模型解释"});
    await sources.getByRole("textbox",{name:"资料检索问题"}).fill("predecessor");
    const response=page.waitForResponse(r=>r.url().includes("/retrieval/search")&&r.request().method()==="POST");
    await sources.getByRole("button",{name:"查找",exact:true}).click();
    expect((await response).ok()).toBeTruthy();
    return sources;
  }
  const explorer=await sources();
  const hit=explorer.locator(".source-hit").filter({hasText:title});
  await hit.locator("summary").click();
  await expect(hit).toContainText("第 1 页");
  await expect(hit.locator(".source-quote")).toContainText("one immediate predecessor");
  await expect(hit.getByRole("checkbox")).toBeDisabled();
  expect((await page.request.patch(materialPath+"/external-consent",{headers,data:{allowed:true}})).ok()).toBeTruthy();
  const allowed=await sources();
  const explain=allowed.getByRole("button",{name:"解释所选资料"});
  await expect(explain).toBeEnabled();
  // A transient status read must resume polling the same job without sending the PDF twice.
  let statusReads = 0;
  let explanations = 0;
  page.on("request", request => {
    if (request.method() === "POST" && request.url().endsWith("/explanations")) explanations++;
  });
  await page.route(/\/api\/v1\/jobs\/[^/]+$/, async route => {
    if (++statusReads === 1) await route.fulfill({ status: 503, json: { error: { message: "暂时无法查询" } } });
    else await route.continue();
  });
  await explain.click();
  const citation=allowed.locator(".answer-citation").filter({hasText:title});
  await citation.locator("summary").click();
  expect(statusReads).toBeGreaterThan(1);
  expect(explanations).toBe(1);
  await expect(citation).toContainText("第 1 页");
  await expect(citation.locator(".source-quote")).toContainText("one immediate predecessor");
  expect((await page.request.delete(materialPath,{headers})).ok()).toBeTruthy();
  const after=await sources();
  await expect(after.locator(".source-hit").filter({hasText:title})).toHaveCount(0);
});
