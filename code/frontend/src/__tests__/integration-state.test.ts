import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createApiClient, ApiError } from "../api";
import { useLearning } from "../useLearning";
import { openPreset, type PresetTask } from "../features/map/course";
import { useSheetSubmit } from "../features/map/masterySheet";
import type { Attempt } from "../types";

function setupService() {
    const records: Attempt[] = [],
        bodies: any[] = [];
    const task: PresetTask = {
        id: "task-1",
        questions: ["l1:v1"].map((key) => ({
            key,
            stem: "测试题",
            options: [
                { id: "A", text: "甲" },
                { id: "B", text: "乙" },
            ],
        })),
        attempts: [],
        policy_version: "mastery-v4",
    };
    const service = {
        loseNextSubmission: false,
        failHistory: false,
        expire: false,
        denyUpdates: false,
        holdSecondLogin: null as Promise<void> | null,
        records,
        bodies,
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const path = String(input).replace("/api/v1", "").split("?")[0];
        const body = init?.body ? JSON.parse(String(init.body)) : {};
        const token = (init?.headers as Record<string, string>)?.Authorization;
        const other = token === "Bearer token-student2";
        const json = (data: unknown, status = 200) =>
            new Response(JSON.stringify(data), {
                status,
                headers: { "Content-Type": "application/json" },
            });
        if (path === "/auth/login") {
            if (body.username === "student2") await service.holdSecondLogin;
            return json({
                access_token: "token-" + body.username,
                user: { id: body.username, username: body.username, role: "student" },
                expires_at: 9999999999,
            });
        }
        if (path === "/auth/me") return json({ id: "student1", username: "student1", role: "student" });
        if (path === "/auth/logout") return new Response(null, { status: 204 });
        if (path === "/history" && service.expire) return json({ error: { message: "会话过期" } }, 401);
        if (path === "/history")
            return service.failHistory
                ? json({ error: { message: "统计不可用" } }, 503)
                : json({
                      items: other ? [] : records,
                      total: other ? 0 : records.length,
                      correct_total: other ? 0 : records.filter((a) => a.correct).length,
                      limit: 50,
                      offset: 0,
                  });
        if (path === "/materials" && !init?.body)
            return json({ items: other ? [] : [{ id: "material-1", explanation_allowed: false }] });
        if (path === "/materials/material-1/external-consent" && init?.method === "PATCH" && service.denyUpdates)
            return json({ error: { message: "保存失败" } }, 500);
        if (path === "/tasks")
            return json(
                {
                    ...task,
                    attempts: other ? [] : task.attempts,
                },
                201,
            );
        if (path === "/tasks/task-1/submit") {
            bodies.push(body.answers[0]);
            if (service.loseNextSubmission) {
                service.loseNextSubmission = false;
                throw new TypeError("connection lost");
            }
            const row: Attempt = {
                id: "attempt-1",
                task_id: task.id,
                question_key: body.answers[0].question_key,
                selected: body.answers[0].selected_option_id,
                submission_id: body.answers[0].submission_id,
                correct: true,
                created_at: 120,
                answer: "B",
                explanation: "服务端解析",
                level: "remember",
                question_version: 1,
                content_status: "published",
            };
            records.push(row);
            const feedback = { ...row, selected_option_id: row.selected, answer: { option_id: row.answer } };
            task.attempts.push(feedback);
            return json(task);
        }
        throw new Error("Unexpected request: " + path);
    });
    vi.stubGlobal("fetch", fetchMock);
    return service;
}

beforeEach(() => {
    const values = new Map<string, string>();
    vi.stubGlobal("sessionStorage", {
        getItem: (key: string) => values.get(key) ?? null,
        setItem: (key: string, value: string) => values.set(key, value),
        removeItem: (key: string) => values.delete(key),
    });
});

afterEach(() => vi.unstubAllGlobals());

async function practice(store: ReturnType<typeof useLearning>) {
    const task = { value: await openPreset(store.call, "linear") };
    const { pending, commit } = useSheetSubmit(store.call);
    const selected = { value: "" };
    return {
        task,
        selected,
        pending,
        async commit() {
            task.value = await commit(task.value, { "l1:v1": selected.value });
        },
    };
}

describe("学习 API 对接状态", () => {
    it("登录被拒时显示凭据错误，允许重新输入", async () => {
        setupService();
        vi.mocked(fetch).mockResolvedValueOnce(
            Response.json({ error: { message: "用户名或密码错误" } }, { status: 401 }),
        );
        const store = useLearning();
        expect(await store.login("student1", "wrong")).toBe(false);
        expect(store.error.value).toBe("用户名或密码错误");
        expect(store.user.value).toBeNull();
        expect(sessionStorage.getItem("aristotle-api-token")).toBeNull();
        expect(await store.login("student1", "password")).toBe(true);
        expect(store.error.value).toBe("");
    });
    it("登录成功后加载学习数据遇到 401 仍清除会话", async () => {
        setupService().expire = true;
        const store = useLearning();
        expect(await store.login("student1", "password")).toBe(false);
        expect(store.error.value).toBe("会话已失效，请重新登录。");
        expect(store.user.value).toBeNull();
        expect(sessionStorage.getItem("aristotle-api-token")).toBeNull();
    });
    it("网络中断后保留原提交编号和答案，成功前不本地判分", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        const answers = await practice(store);
        service.loseNextSubmission = true;
        vi.stubGlobal("crypto", { getRandomValues: crypto.getRandomValues.bind(crypto) });
        answers.selected.value = "B";
        await expect(answers.commit()).rejects.toThrow();
        expect(answers.task.value?.attempts).toHaveLength(0);
        expect(answers.selected.value).toBe("B");
        expect(answers.pending.value).toBeTruthy();
        answers.selected.value = "B";
        await answers.commit();
        expect(service.bodies[0].submission_id).toMatch(
            /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
        );
        expect(service.bodies[0].submission_id).toBe(service.bodies[1].submission_id);
        expect(answers.task.value?.attempts[0].explanation).toBe("服务端解析");
        expect(answers.pending.value).toBeUndefined();
        await store.refresh();
        expect(store.history.value.total).toBe(1);
    });
    it("结果不确定时不能替换成另一答案重试", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        const answers = await practice(store);
        service.loseNextSubmission = true;
        answers.selected.value = "A";
        await expect(answers.commit()).rejects.toThrow();
        answers.selected.value = "B";
        await expect(answers.commit()).rejects.toThrow("原答案");
        expect(service.bodies).toHaveLength(1);
    });
    it("登录、刷新历史及恢复会话都不预取旧图谱、学习状态或私人资料", async () => {
        setupService();
        const store = useLearning();
        await store.login("student1", "password");
        await store.refresh();
        await useLearning().restore();
        expect(vi.mocked(fetch).mock.calls.map(([url]) => String(url).replace("/api/v1", ""))).toEqual([
            "/auth/login",
            "/history?limit=50",
            "/history?limit=50",
            "/auth/me",
            "/history?limit=50",
        ]);
    });
    it("保存成功后统计故障仍保留已保存反馈", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        const answers = await practice(store);
        service.failHistory = true;
        answers.selected.value = "B";
        await answers.commit();
        expect(answers.task.value?.attempts).toHaveLength(1);
        expect(answers.pending.value).toBeUndefined();
        await store.refresh();
        expect(store.error.value).toContain("统计不可用");
        expect(answers.task.value.attempts[0].explanation).toBe("服务端解析");
    });
    it("账号切换开始时清空旧数据，不能显示旧账号的任务和资料", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        const answers = await practice(store);
        answers.selected.value = "B";
        await answers.commit();
        const list = () => store.call<{ items: { id: string }[] }>("/materials");
        expect((await list()).items).toHaveLength(1);
        const previous = list();
        let release!: () => void;
        service.holdSecondLogin = new Promise<void>((resolve) => {
            release = resolve;
        });
        const switching = store.login("student2", "password");
        expect(store.user.value).toBeNull();
        expect(store).not.toHaveProperty("materials");
        expect(store).not.toHaveProperty("task");
        await expect(previous).rejects.toThrow("会话已切换");
        release();
        await switching;
        expect((await practice(store)).task.value?.attempts).toHaveLength(0);
        expect(store.user.value?.username).toBe("student2");
        expect(store.history.value.total).toBe(0);
        expect((await list()).items).toHaveLength(0);
    });
    it("刷新时恢复会话和所属任务，已保存反馈从服务端读取", async () => {
        setupService();
        const first = useLearning();
        await first.login("student1", "password");
        const answers = await practice(first);
        answers.selected.value = "B";
        await answers.commit();
        const restored = useLearning();
        await restored.restore();
        expect(restored.user.value?.id).toBe("student1");
        expect(restored).not.toHaveProperty("task");
        const resumed = await practice(restored);
        expect(resumed.task.value?.attempts).toHaveLength(1);
        expect(resumed.task.value.attempts[0].question_key).toBe("l1:v1");
        expect(restored.history.value.total).toBe(1);
    });
    it("会话过期清除身份和业务数据", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        await practice(store);
        service.expire = true;
        await store.refresh();
        expect(store.user.value).toBeNull();
        expect(store).not.toHaveProperty("task");
        expect(sessionStorage.getItem("aristotle-api-token")).toBeNull();
        expect(store.error.value).toContain("重新登录");
    });
    it("资料问答授权失败后仍以服务端状态为准", async () => {
        const service = setupService(),
            store = useLearning();
        await store.login("student1", "password");
        service.denyUpdates = true;
        await expect(
            store.call("/materials/material-1/external-consent", "PATCH", { purpose: "explanation", allowed: true }),
        ).rejects.toThrow("保存失败");
        const data = await store.call<{ items: { explanation_allowed: boolean }[] }>("/materials");
        expect(data.items[0].explanation_allowed).toBe(false);
        expect(store.error.value).toContain("保存失败");
    });
});

describe("API 错误契约", () => {
    it("读取统一业务错误及字段原因", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn(
                async () =>
                    new Response(
                        JSON.stringify({
                            error: {
                                message: "输入校验失败",
                                fields: [{ message: "正文不能为空" }],
                            },
                        }),
                        { status: 422 },
                    ),
            ),
        );
        await expect(createApiClient().request("/material-imports/selected", "POST", {})).rejects.toThrow(
            "正文不能为空",
        );
    });
    it("将不可读响应作为错误，不伪装成成功", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn(async () => new Response("gateway failed", { status: 502 })),
        );
        await expect(createApiClient().request("/tasks")).rejects.toBeInstanceOf(ApiError);
    });
    it("退出的 204 响应不尝试读取 JSON", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn(async () => new Response(null, { status: 204 })),
        );
        await expect(createApiClient("token").request("/auth/logout", "POST")).resolves.toBeUndefined();
    });
});

it("保留上传 PDF 的表单及字节，由浏览器生成 multipart 边界", async () => {
    const form = new FormData();
    form.set("title", "自编测试讲义");
    form.set("file", new Blob(["%PDF-test"], { type: "application/pdf" }), "chapter.pdf");
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(Response.json({ id: "import" }));
    try {
        await createApiClient("session").request("/material-imports/pdf/selected", "POST", form);
        const request = fetch.mock.calls[0][1]!;
        expect(request.body).toBe(form);
        expect(new Headers(request.headers).has("Content-Type")).toBe(false);
        expect(new Headers(request.headers).get("Authorization")).toBe("Bearer session");
    } finally {
        fetch.mockRestore();
    }
});
