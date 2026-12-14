import { expect, test } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

test("全部答错仍锁定，订正两题解锁，最终小测通过才显示掌握", async ({page})=>{
  await page.goto("/");
  await page.getByRole("textbox",{name:"账号"}).fill("student2");
  await page.getByRole("textbox",{name:"密码"}).fill("demo-password");
  await page.getByRole("button",{name:/进入学习空间/}).click();
  async function map(firstVisit = false) {
    await page.getByRole("link",{name:"Aristotle 首页"}).click();
    if (firstVisit) {
      await page.getByRole("button", { name: "预设练习与小测", exact: true }).click();
    }
    await page.getByRole("button",{name:"data-structures",exact:true}).click();
    await page.getByRole("button",{name:"线性结构与栈",exact:true}).click();
  }
  const root=page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础",{exact:true})});
  const child=page.locator(".curriculum-node").filter({has:page.getByText("栈的概念",{exact:true})});
  const scopeChanges: string[] = [];
  page.on("request", request => {
    if (request.method() === "PATCH" && request.url().endsWith("/learning-scope")) scopeChanges.push(request.url());
  });
  await map(true);
  await page.getByRole("button",{name:"返回章节"}).click();
  await page.getByRole("button",{name:"栈操作",exact:true}).click();
  const ops=page.locator(".curriculum-node").filter({has:page.getByText("栈操作与分析",{exact:true})});
  await expect(ops.getByRole("button",{name:"进入学习"})).toBeDisabled();
  await ops.getByRole("button",{name:/待达标先修.*栈的概念.*线性结构与栈/}).click();
  await expect(child.locator("strong")).toBeFocused();
  await expect(child.getByRole("button",{name:"进入学习"})).toBeDisabled();
  await child.getByRole("button",{name:/待达标先修.*线性结构基础/}).click();
  await expect(root.locator("strong")).toBeFocused();
  const canvas = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img");
  // The root is the only available flag in this chapter. Tap its painted face.
  const flag = await canvas.evaluate(element => {
    const surface = element as HTMLCanvasElement;
    const pixels = surface.getContext("2d")!.getImageData(0, 0, surface.width, surface.height).data;
    for (let i = 0; i < pixels.length; i += 4) {
      if (pixels[i] === 255 && pixels[i+1] === 249 && pixels[i+2] === 235) {
        return { x: ((i/4) % surface.width + 0.5) * surface.clientWidth / surface.width,
          y: (Math.floor(i/4 / surface.width) + 0.5) * surface.clientHeight / surface.height };
      }
    }
    throw new Error("可学习旗帜未绘制");
  });
  await canvas.click({ position: flag });
  await expect(page.getByRole("button", { name: "返回学习地图" })).toBeVisible();
  expect(scopeChanges).toHaveLength(0);
  const entry=page.getByRole("region",{name:"课程掌握进度"});
  const practice=entry.getByRole("region",{name:"课程预设练习"});
  await expect(practice.locator("legend")).toBeVisible();
  const correctIds:string[]=[];
  for(let i=0;i<3;i++){
    // The published three baseline linear questions all have A as their correct option.
    await readStep(practice.locator("legend"), "question");
    await practice.getByRole("radio").nth(1).check();
    await practice.getByRole("button",{name:"提交本题"}).click();
    await expect(practice.getByRole("status")).toContainText("答错了");
    await expect(practice.getByRole("status")).not.toContainText("本题考查");
    await expect(practice.getByText(`本轮已答 ${i+1} / 3 题`)).toBeVisible();
    await practice.getByRole("button", {name:"打开本题助手"}).click();
    const assistant = page.getByRole("dialog", {name:"本题助手"});
    await expect(assistant.getByRole("button", {name:"解释上一题"})).toHaveCount(0);
    if (i < 2) {
      await expect(assistant.getByRole("button", {name:"解释本题"})).toHaveCount(0);
      await expect(assistant.getByRole("button", {name:"帮我讲个题（提示）"})).toBeVisible();
    } else {
      await assistant.getByRole("button", {name:"解释本题"}).click();
      await expect(assistant.locator(".reply p")).not.toBeEmpty();
    }
    await assistant.getByRole("button", {name:"关闭本题助手"}).click();
    await readStep(practice.getByRole("status"), "feedback");
    const match=(await practice.getByRole("status").innerText()).match(/正确选项 ([A-H])/);
    expect(match).toBeTruthy();
    correctIds.push(match![1]);
  }
  await expect(entry.getByText(/各题最近一次答对 0 道/)).toBeVisible();
  await explain(page, "三道预设题全部完成，最近答对数仍是零。");
  await practice.getByRole("button",{name:"返回学习地图"}).click();
  await expect(child.getByRole("button",{name:"进入学习"})).toBeDisabled();
  await explain(page, "回到地图：先修正确率不足，后继知识点仍然锁定。");
  await root.getByRole("button",{name:"进入学习"}).click();
  await expect(page.getByText("本次为复习模式", {exact:true})).toBeVisible();
  await expect(practice.getByText("本轮已答 0 / 3 题")).toBeVisible();
  for(const [i,id] of correctIds.slice(0,2).entries()){
    await readStep(practice.locator("legend"), "question");
    await practice.getByRole("radio").nth(id.charCodeAt(0)-65).check();
    await practice.getByRole("button",{name:"提交本题"}).click();
    await expect(practice.getByText(`本轮已答 ${i+1} / 3 题`)).toBeVisible();
    await readStep(practice.getByRole("status"), "feedback");
  }
  await map();
  await expect(child.getByRole("button",{name:"进入学习"})).toBeEnabled();
  await explain(page, "订正两题后，前驱达到 2/3，后继「栈的概念」已经解锁。");
  await root.getByRole("button",{name:"进入学习"}).click();
  await expect(practice.getByText("本轮已答 2 / 3 题")).toBeVisible();
  await expect(entry.getByRole("heading",{name:"课程进度 · 预设题已完成"})).toBeVisible();
  await explain(page, "达到先修门槛后还可以参加最终小测。本场演示使用受控模型出卷。");
  await entry.getByRole("button",{name:/生成最终小测/}).click();
  const paper=entry.getByRole("region",{name:"最终小测"});
  await paper.getByRole("group").first().waitFor();
  for(const field of await paper.getByRole("group").all()){
    await readStep(field, "question");
    await field.getByRole("radio").first().check();
  }
  await paper.getByRole("button",{name:"提交整卷"}).click();
  await expect(entry.getByRole("heading",{name:"课程进度 · 已掌握"})).toBeVisible();
  await explain(page, "最终小测通过，当前知识点才显示「已掌握」。");
  await expect(paper.getByRole("status")).toContainText("小测通过");
});
