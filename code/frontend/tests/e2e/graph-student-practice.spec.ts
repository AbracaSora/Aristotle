import { expect, test, type Locator } from "@playwright/test";
import { explain, readStep } from "./fixtures/student-demo";

async function expectVisibleFlags(surface: Locator) {
  // Verify the painted flag faces, not just the canvas element's visibility.
  await expect.poll(() => surface.evaluate(element => {
    const canvas = element as HTMLCanvasElement;
    const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data;
    const colors = new Set<number>();
    for (let i = 0; i < pixels.length; i += 4) {
      const rgb = pixels[i] * 65536 + pixels[i + 1] * 256 + pixels[i + 2];
      if (rgb === 0x40876c || rgb === 0xfff9eb) colors.add(rgb);
    }
    return colors.size;
  })).toBe(2);
}

test("学生点地图直接练习，本题助手按作答状态提供提示与解析", async ({ page }) => {
  await page.setViewportSize({width:1440,height:1000});
  const username = "助手_" + Date.now();
  await page.request.post("/api/v1/auth/register", {data:{username,password:"demo-password"}});
  await page.goto("/");
  await page.getByRole("textbox", { name: "账号" }).fill(username);
  await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
  await page.getByRole("button", { name: /进入学习空间/ }).click();

  await expect(page.getByRole("region", {name:"408 课程地图"})).toBeVisible();
  await expect(page.getByRole("button", {name:"开始初始诊断"})).toHaveCount(0);
  await page.getByRole("button", {name:"线性结构与栈（演示章）", exact:true}).click();
  await expect(page.locator(".topbar")).not.toContainText("尚未选择范围");
  const initialPoint = page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础", {exact:true})});
  await initialPoint.getByRole("button", {name:"进入学习"}).click();
  const practice = page.getByRole("region", {name:"独立答题页面"});
  await expect(practice.getByRole("heading", {name:"线性结构基础",exact:true})).toBeVisible();

  // The root knowledge point has three questions. Select the first option so
  // this test remains independent of the answer key while exercising the real
  // submit, feedback, and next-question transitions.
  await practice.getByRole("button", {name:"打开本题助手"}).click();
  const assistant = page.getByRole("dialog", {name:"本题助手"});
  await expect(assistant.getByRole("button", {name:"帮我讲个题（提示）"})).toBeVisible();
  await expect(assistant.getByRole("button", {name:"解释本题"})).toHaveCount(0);
  await expect(assistant.getByRole("button", {name:"生成一道题目"})).toBeEnabled();
  const firstStem = await practice.locator(".question").innerText();
  await page.route("**/api/v1/retrieval/sources?*", route => route.fulfill({json:{items:[
    {id:"public-guide",source_type:"public",external_processing_allowed:true},
  ]}}));
  await page.route("**/api/v1/explanations", route => {
    const request = route.request().postDataJSON();
    expect(request.query).toContain(firstStem);
    expect(request.source_keys).toEqual(["public-guide"]);
    const answer = request.query.includes("新的选择题") ? "类似题：给定另一组元素，分析其关系。" : "先判断元素之间有几个直接前驱。";
    return route.fulfill({json:{id:"assistant-test",status:"succeeded",result:{answer,sources:[]}}});
  });
  await assistant.getByRole("button", {name:"帮我讲个题（提示）"}).click();
  await expect(assistant.locator(".reply").last()).toContainText("先判断元素");
  await assistant.getByRole("button", {name:"生成一道题目"}).click();
  await expect(assistant.locator(".reply").last()).toContainText("类似题：");
  await assistant.getByRole("textbox", {name:"自由提问"}).fill("能提示第一步吗？");
  await assistant.getByRole("button", {name:"发送"}).click();
  await expect(assistant.locator(".reply").last()).toContainText("能提示第一步吗？");
  await expect(assistant.locator(".reply").last()).toContainText("先判断元素");
  await page.keyboard.press("Escape");
  for (let question = 0; question < 3; question += 1) {
    await page.locator(".answers .n-radio").first().click();
    await page.getByRole("button", { name: "提交答案" }).click();
    await expect(practice.locator(".feedback")).toContainText(/回答正确|正确答案/);
    if (question === 0) {
      await practice.getByRole("button", {name:"打开本题助手"}).click();
      await assistant.getByRole("button", {name:"解释本题"}).click();
      await expect(assistant.locator(".reply p").last()).not.toBeEmpty();
      await expect(assistant.getByRole("button", {name:"帮我讲个题（提示）"})).toHaveCount(0);
      await assistant.getByRole("button", {name:"关闭本题助手"}).click();
    }
    if (question < 2) {
      await page.getByRole("button", { name: "下一题" }).click();
      if (question === 0) {
        await practice.getByRole("button", {name:"打开本题助手"}).click();
        await expect(assistant.getByRole("button", {name:"帮我讲个题（提示）"})).toBeVisible();
        await expect(assistant.getByRole("button", {name:"解释本题"})).toHaveCount(0);
        await expect(assistant.locator(".reply")).toHaveCount(0);
        await expect(assistant.locator(".stem")).not.toHaveText(firstStem);
        await assistant.getByRole("button", {name:"关闭本题助手"}).click();
      }
    }
  }

  await page.getByRole("button", { name: "完成并查看结果", exact: true }).click();
  await expect(page.getByText("知识点练习已完成", { exact: true })).toBeVisible();
  await practice.getByRole("button", {name:"返回学习地图"}).click();
  await expect(practice).toBeHidden();
  const canvas = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img", {name:"知识点及其先修关系图"});
  await expect(canvas).toBeVisible();
  await expect(page.locator(".curriculum-node")).toHaveCount(2);
  const successor = page.locator(".curriculum-node").filter({has:page.getByText("栈的概念", {exact:true})});
  await expect(successor.getByRole("button",{name:"进入学习"})).toBeEnabled();
  await expect(initialPoint).toContainText("本点题目已完成");
  await expect(initialPoint).not.toContainText("预设题");
  await canvas.hover();
  await page.mouse.wheel(0, -220);
  await canvas.dblclick();
  await expectVisibleFlags(canvas);
  await page.screenshot({path:"../../.local/learning-map.png",fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await expect(canvas).toBeVisible();
  await expect(page.getByRole("region", {name:"408 课程地图"})).toBeInViewport();
  await expectVisibleFlags(canvas);
  await page.screenshot({path:"../../.local/learning-map-mobile.png",fullPage:true});
  await canvas.dblclick();
  await expectVisibleFlags(canvas);
  await page.setViewportSize({width:844,height:390});
  await expectVisibleFlags(canvas);
  await page.setViewportSize({width:1440,height:1000});
  await expectVisibleFlags(canvas);
  const bounds = (await canvas.boundingBox())!;
  await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
  await page.mouse.down();
  await page.mouse.move(bounds.x + bounds.width / 2 + 24, bounds.y + bounds.height / 2 + 16, {steps:4});
  await page.mouse.up();
  await expect(canvas).toHaveCSS("cursor", "grab");
  await expectVisibleFlags(canvas);
  const scopeChanges: string[] = [];
  page.on("request", request => {
    if (request.method() === "PATCH" && request.url().endsWith("/learning-scope")) {
      scopeChanges.push(request.postData() || "");
    }
  });
  await page.setViewportSize({width:390,height:844});
  await expectVisibleFlags(canvas);
  const flag = await canvas.evaluate(element => {
    const surface = element as HTMLCanvasElement;
    const pixels = surface.getContext("2d")!.getImageData(0, 0, surface.width, surface.height).data;
    for (let i = 0; i < pixels.length; i += 4) {
      if (pixels[i] !== 64 || pixels[i+1] !== 135 || pixels[i+2] !== 108) continue;
      return {x:((i/4)%surface.width+.5)*surface.clientWidth/surface.width,
        y:(Math.floor(i/4/surface.width)+.5)*surface.clientHeight/surface.height};
    }
    throw new Error("绿色旗面未在手机画布中绘制");
  });
  await canvas.click({position:flag});
  await expect(practice.getByLabel("答题进度")).toHaveText("1 / 3");
  expect(scopeChanges).toEqual([]);
});

test("只有知识图谱时，点击知识点进入该点答题，反馈可返回原章节", async ({ page }) => {
  const username = "地图_" + Date.now();
  const password = crypto.randomUUID();
  const response = await page.request.post("/api/v1/auth/register", { data: { username, password } });
  expect(response.ok()).toBeTruthy();
  await page.goto("/");
  await page.getByLabel("账号", { exact: true }).fill(username);
  await page.getByLabel("密码", { exact: true }).fill(password);
  await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
  await page.getByRole("button", { name: "线性结构与栈（演示章）", exact: true }).click();
  const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
  await explain(page, "点击已解锁知识点直接练习，每次作答均由后端保存。中途退出可以继续。" );
  await point.getByRole("button", { name: "进入学习" }).click();
  const quiz = page.getByRole("region", { name: "独立答题页面" });
  await expect(quiz.getByRole("heading", { name: "线性结构基础", exact: true })).toBeVisible();
  const submissions: string[] = [];
  await page.route("**/tasks/*/attempts", async route => {
    submissions.push(route.request().postDataJSON().submission_id);
    if (submissions.length === 1) return route.abort("internetdisconnected");
    return route.continue();
  });
  await quiz.getByRole("button", { name: "2", exact: true }).click();
  await quiz.locator(".answers").getByText("0", {exact:true}).click();
  await quiz.getByRole("button", {name:"提交答案"}).click();
  await expect(quiz.getByRole("button", {name:"重试保存"})).toBeVisible();
  await quiz.getByRole("button", {name:"返回学习空间"}).click();
  await page.reload();
  await page.getByRole("button", {name:"线性结构与栈（演示章）", exact:true}).click();
  await point.getByRole("button", {name:"进入学习"}).click();
  await expect(quiz.locator(".quiz-top")).toHaveText("2 / 3");
  await expect(quiz.getByRole("radio", {name:"0", exact:true})).toBeChecked();
  await quiz.getByRole("button", {name:"重试保存"}).click();
  await expect(quiz.locator(".feedback")).toBeVisible();
  expect(submissions).toHaveLength(2);
  expect(submissions[1]).toBe(submissions[0]);
  for (const [number, answer] of [["1", "一对一"], ["3", "连续存储空间"]]) {
    await quiz.getByRole("button", {name:number, exact:true}).click();
    await quiz.locator(".answers").getByText(answer, {exact:true}).click();
    await quiz.getByRole("button", {name:"提交答案"}).click();
    await expect(quiz.locator(".feedback")).toBeVisible();
  }
  const finish = quiz.getByRole("button", {name:"完成并查看结果"});
  await page.route("**/tasks/*/actions", route => route.abort("internetdisconnected"), {times:1});
  await finish.click();
  await expect(finish).toBeEnabled();
  await finish.click();
  await quiz.getByRole("button", { name: "返回学习地图" }).click();
  await expect(point).toBeVisible();
  await point.getByRole("button", { name: "进入学习" }).click();
  await expect(page.getByText("本次为复习模式", {exact:true})).toBeVisible();
  await explain(page, "完成后重新进入本知识点，开始可保存的复习；离开后重进继续本轮。" );
  await expect(quiz.locator(".quiz-top")).toContainText("1 / 3");
  await quiz.locator(".answers .n-radio").first().click();
  await quiz.getByRole("button", { name: "提交答案" }).click();
  await quiz.getByRole("button", { name: "返回学习空间" }).click();
  await point.getByRole("button", { name: "进入学习" }).click();
  await expect(quiz.locator(".quiz-top")).toContainText("2 / 3");
  await quiz.getByRole("button", {name:"返回学习空间"}).click();

  const stack = page.locator(".curriculum-node").filter({has:page.getByText("栈的概念",{exact:true})});
  await stack.getByRole("button",{name:"进入学习"}).click();
  const total = Number((await quiz.locator(".quiz-top").innerText()).split("/")[1]);
  const taskIds = new Set<string>();
  page.on("request", r => {
    const match = r.url().match(/tasks\/([^/]+)\/attempts$/);
    if (match && r.method() === "POST") taskIds.add(match[1]);
  });
  for (let i = 0; i < total; i++) {
    await readStep(quiz.locator(".question"), "question");
    await expect(quiz.locator(".quiz-top")).toHaveText(`${i + 1} / ${total}`);
    await quiz.locator(".answers .n-radio").first().click();
    await quiz.getByRole("button",{name:"提交答案"}).click();
    if (i === 2) {
      await expect(quiz.locator(".feedback")).toBeVisible();
      await quiz.getByRole("button",{name:"返回学习空间"}).click();
      await stack.getByRole("button",{name:"进入学习"}).click();
    } else {
      await quiz.getByRole("button",{name:i < total - 1 ? "下一题" : "完成并查看结果"}).click();
    }
  }
  expect(taskIds.size).toBe(1);
  await expect(quiz.getByRole("heading",{name:"知识点练习已完成"})).toBeVisible();
});
