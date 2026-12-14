import { expect, test, type Page } from "@playwright/test";

test("学生可以从登录进入诊断并看到可追溯的学习安排", async ({ page }) => {
  await page.goto("/");

  await page.getByRole("textbox", { name: "账号" }).fill("student1");
  await page.getByRole("textbox", { name: "密码" }).fill("demo-password");
  await page.getByRole("button", { name: /进入学习空间/ }).click();

  await expect(page.getByRole("region", {name:"408 课程地图"})).toBeVisible();
  await page.getByRole("button",{name:"当前学习安排"}).click();
  const scope = page.locator("#map-scope");
  await scope.click();
  await page.getByText("data-structures · 线性结构与栈", { exact: true }).click();
  await page.getByRole("button", { name: "确认范围" }).click();

  await page.getByRole("button", { name: "开始初始诊断", exact:true }).click();
  const practice = page.getByRole("region", {name:"独立答题页面"});
  await expect(practice.getByRole("heading", {name:"线性结构基础",exact:true})).toBeVisible();

  // The demo seed has three questions per segment. Select the first option so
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
    }
  }

  await page.getByRole("button", { name: "完成并查看结果", exact: true }).click();
  await expect(page.getByText("本段诊断已完成", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "继续下一段诊断" }).click();
  await expect(practice.getByRole("heading", {name:"栈的概念",exact:true})).toBeVisible();
  await expect(practice.getByLabel("答题进度")).toHaveText("1 / 3");
  await expect(practice.getByText("回看任务资料（可选）")).toHaveCount(0);
  await practice.getByRole("button", {name:"返回学习空间"}).click();
  await expect(practice).toBeHidden();
  await page.getByRole("link",{name:"Aristotle 首页"}).click();
  await page.getByRole("button", { name: "预设练习与小测", exact: true }).click();
  await page.getByRole("button", {name:"data-structures", exact:true}).click();
  await page.getByRole("button", {name:"线性结构与栈", exact:true}).click();
  const canvas = page.frameLocator('iframe[title="科目随机地形知识地图"]').getByRole("img", {name:"知识点及其先修关系图"});
  await expect(canvas).toBeVisible();
  await expect(page.locator(".curriculum-node")).toHaveCount(2);
  const successor = page.locator(".curriculum-node").filter({has:page.getByText("栈的概念", {exact:true})});
  await expect(successor.getByRole("button",{name:"进入学习"})).toBeEnabled();
  await canvas.hover();
  await page.mouse.wheel(0, -220);
  await canvas.dblclick();
  await page.screenshot({path:"../../.local/learning-map.png",fullPage:true});
  const root = page.locator(".curriculum-node").filter({has:page.getByText("线性结构基础", {exact:true})});
  const scopeChanges: string[] = [];
  page.on("request", request => {
    if (request.method() === "PATCH" && request.url().endsWith("/learning-scope")) {
      scopeChanges.push(request.postData() || "");
    }
  });
  await root.getByRole("button").click();
  await expect(page.getByRole("region", {name:"课程掌握进度"})).toBeVisible();
  expect(scopeChanges).toEqual([]);
});

test("同时有已发布课程时，默认进入连续答题并能从原章节续做", async ({ page }) => {
  await checkContinuousPractice(page);
});

test("只有知识图谱时，点击知识点进入该点答题，反馈可返回原章节", async ({ page }) => {
  for (const path of ["subjects", "progress"]) {
    await page.route("**/api/v1/" + path, route => route.fulfill({ json: [] }));
  }
  await checkContinuousPractice(page);
});

async function checkContinuousPractice(page: Page) {
  const username = "地图_" + Date.now();
  const password = crypto.randomUUID();
  const response = await page.request.post("/api/v1/auth/register", { data: { username, password } });
  expect(response.ok()).toBeTruthy();
  await page.goto("/");
  await page.getByLabel("账号", { exact: true }).fill(username);
  await page.getByLabel("密码", { exact: true }).fill(password);
  await page.getByRole("button", { name: "进入学习空间", exact: true }).click();
  await page.getByRole("button", { name: "线性结构与栈", exact: true }).click();
  const point = page.locator(".curriculum-node").filter({ has: page.getByText("线性结构基础", { exact: true }) });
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
  await page.getByRole("button", {name:"线性结构与栈", exact:true}).click();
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
  await expect(quiz.locator(".quiz-top")).toContainText("1 / 3");
  await quiz.locator(".answers .n-radio").first().click();
  await quiz.getByRole("button", { name: "提交答案" }).click();
  await quiz.getByRole("button", { name: "返回学习空间" }).click();
  await point.getByRole("button", { name: "进入学习" }).click();
  await expect(quiz.locator(".quiz-top")).toContainText("2 / 3");
  await quiz.getByRole("button", {name:"返回学习空间"}).click();

  const stack = page.locator(".curriculum-node").filter({has:page.getByText("栈的概念",{exact:true})});
  await stack.getByRole("button",{name:"进入学习"}).click();
  const attempts: {taskId: string; key: string}[] = [];
  const displayedStems: string[] = [];
  page.on("request", r => {
    const match = r.url().match(/tasks\/([^/]+)\/attempts$/);
    if (match && r.method() === "POST") {
      attempts.push({taskId: match[1], key: r.postDataJSON().question_key});
    }
  });
  for (let i = 0; i < 6; i++) {
    await expect(quiz.locator(".quiz-top")).toHaveText(`${i + 1} / 6`);
    displayedStems.push((await quiz.locator(".question").innerText()).trim());
    await quiz.locator(".answers .n-radio").first().click();
    await quiz.getByRole("button",{name:"提交答案"}).click();
    if (i === 2) {
      await expect(quiz.locator(".feedback")).toBeVisible();
      await quiz.getByRole("button",{name:"返回学习空间"}).click();
      await stack.getByRole("button",{name:"进入学习"}).click();
    } else {
      await quiz.getByRole("button",{name:i < 5 ? "下一题" : "完成并查看结果"}).click();
    }
  }
  const taskIds = [...new Set(attempts.map(a => a.taskId))];
  expect(taskIds).toHaveLength(2);
  expect(new Set(attempts.map(a => a.key)).size).toBe(6);
  expect(new Set(displayedStems).size).toBe(6);
  const login = await page.request.post("/api/v1/auth/login", {data: {username, password}});
  expect(login.ok()).toBeTruthy();
  const headers = {Authorization: "Bearer " + (await login.json()).access_token};
  for (const [segment, id] of taskIds.entries()) {
    const response = await page.request.get("/api/v1/tasks/" + id, {headers});
    expect(response.ok()).toBeTruthy();
    const task = await response.json();
    expect(task.knowledge_id).toBe("stack");
    expect(task.questions).toHaveLength(3);
    const start = segment * 3;
    expect(attempts.slice(start, start + 3)).toEqual(
      task.questions.map((q: {key: string}) => ({taskId: id, key: q.key})),
    );
    expect(displayedStems.slice(start, start + 3)).toEqual(
      task.questions.map((q: {prompt: string}) => q.prompt),
    );
  }
  await expect(quiz.getByRole("heading",{name:"知识点练习已完成"})).toBeVisible();
}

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
  await page.getByRole("button", { name: "预设练习与小测", exact: true }).click();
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
