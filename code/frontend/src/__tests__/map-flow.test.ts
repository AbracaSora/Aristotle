import { createRenderer, type Component, h } from "vue";
import { afterEach, expect, it, vi } from "vitest";

// Exercise the actual App and persistent map lifecycle without a browser server.
vi.mock("naive-ui", () => {
    const passthrough = {
        setup:
            (_: unknown, { slots }: any) =>
            () =>
                h("div", slots.default?.()),
    };
    return Object.fromEntries([
        ...[
            "NConfigProvider",
            "NLayout",
            "NLayoutSider",
            "NDropdown",
            "NButton",
            "NTag",
            "NAlert",
            "NEmpty",
            "NPopconfirm",
            "NSelect",
            "NInput",
            "NCheckbox",
            "NForm",
            "NFormItem",

            "NProgress",
            "NRadio",
            "NRadioGroup",
            "NRadioButton",
            "NUpload",
            "NCard",
            "NSpin",
            "NSpace",
            "NDivider",
            "NInputNumber",
            "NSwitch",
            "NTabs",
            "NTabPane",
            "NTab",
            "NSkeleton",
            "NDrawer",
            "NDrawerContent",
            "NNumberAnimation",
            "NCollapseTransition",
        ].map((key) => [key, passthrough]),
        ["NModal", { render: () => null }],
        ["zhCN", {}],
        ["useMessage", () => ({ info: vi.fn() })],
    ]);
});
vi.mock("../components/LoginPanel.vue", () => ({ default: { render: () => null } }));
vi.mock("../features/map/TerrainMap.vue", () => ({ default: { render: () => null } }));
const appModule = import.meta.glob<{ default: Component }>("../App.vue");

function node(text = "") {
    return {
        text,
        children: [] as Host[],
        props: {} as Record<string, any>,
        style: { display: "" },
        parent: null as Host | null,
        focus: vi.fn(),
        querySelector: vi.fn(),
        addEventListener: vi.fn(),
        setAttribute: vi.fn(),
        removeAttribute: vi.fn(),
    };
}

interface Host {
    text: string;
    children: Host[];
    props: Record<string, any>;
    parent: Host | null;
}

function detach(el: Host) {
    if (el.parent) el.parent.children = el.parent.children.filter((n) => n !== el);
}

const renderer = createRenderer<Host, Host>({
    createElement: () => node(),
    createComment: () => node(),
    createText: node,
    insert(el, parent, anchor) {
        detach(el);
        el.parent = parent;
        parent.children.splice(anchor ? parent.children.indexOf(anchor) : parent.children.length, 0, el);
    },
    insertStaticContent(html, parent, anchor) {
        const child = node(html);
        child.parent = parent;
        parent.children.splice(anchor ? parent.children.indexOf(anchor) : parent.children.length, 0, child);
        return [child, child];
    },
    remove: detach,
    parentNode: (el) => el.parent,
    nextSibling: (el) => el.parent?.children[el.parent.children.indexOf(el) + 1] ?? null,
    patchProp: (el, k, _, v) => {
        el.props[k] = v;
    },
    setText: (el, v) => {
        el.text = v;
    },
    setElementText: (el, v) => {
        el.text = v;
        el.children = [];
    },
});

function label(el: Host): string {
    return el.text + el.children.map(label).join("");
}

function flat(el: Host): Host[] {
    return [el, ...el.children.flatMap(flat)];
}

afterEach(() => vi.unstubAllGlobals());

it("学生从地图打开预设题时不提前加载小测，返回时保留章节，不恢复旧诊断", async () => {
    const paths: string[] = [];
    vi.stubGlobal("window", {
        scrollTo: vi.fn(),
        innerWidth: 1366,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        matchMedia: () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }),
    });
    const point = { id: "stack", name: "栈的概念", prerequisite_ids: [] };
    const data: Record<string, unknown> = {
        "/auth/me": { id: "s", username: "lin", role: "student" },
        "/history": { items: [], total: 0 },
        "/subjects": [
            { id: "ds", name: "数据结构", chapters: [{ id: "chapter", name: "栈与队列", knowledge_points: [point] }] },
        ],
        "/progress": [
            {
                knowledge_id: "stack",
                unlocked: true,
                total_count: 3,
                status: "available",
                ai_test_eligible: false,
                completed_count: 0,
            },
        ],
        "/tasks": {
            id: "t",
            questions: [{ key: "q", stem: "栈从哪端弹出？", options: [] }],
            attempts: [],
            policy_version: "mastery-v4",
        },
        "/knowledge-points/stack/ai-tests": { items: [], total: 0, offset: 0 },
    };
    vi.stubGlobal("sessionStorage", {
        getItem: (k: string) => (k.includes("token") ? "token" : k.includes("api-task") ? "old" : null),
    });
    vi.stubGlobal("location", { hash: "" });
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
        const path = url.split("?")[0].replace("/api/v1", "");
        paths.push(path);
        if (path === "/tasks")
            expect(JSON.parse(String(init.body))).toEqual({ mode: "practice", knowledge_id: "stack" });
        return Response.json(data[path] ?? {});
    });
    const root = node();
    const app = renderer.createApp((await appModule["../App.vue"]()).default);
    app.mount(root);

    async function click(text: string) {
        await vi.dynamicImportSettled();
        const item = await vi.waitFor(() => {
            const el = flat(root).find(
                (n) => n.props.onClick && (label(n).trim() === text || n.props["aria-label"] === text),
            );
            if (!el) throw new Error(text + " not found: " + label(root));
            return el;
        });
        item.props.onClick();
    }
    try {
        await vi.waitFor(() => expect(label(root)).toContain("lin"));
        await click("栈与队列");
        expect(label(root)).not.toMatch(/预设练习与小测|当前学习安排/);
        const map = flat(root).find((n) => n.props.class === "atlas")!;
        expect(label(map)).not.toMatch(/上次的练习|建议从这里开始|巩固知识|继续学习/);
        await click("开始学习");
        await vi.waitFor(() => expect(label(root)).toContain("栈像一叠盘子"));
        expect(paths).not.toContain("/tasks");
        await click("开始练习");
        await vi.waitFor(() => expect(label(root)).toContain("栈从哪端弹出？"));
        expect(map.props.hidden).toBe(true);
        expect(flat(root).some((n) => n.props["aria-label"] === "最终小测")).toBe(false);
        expect(paths).not.toContain("/knowledge-points/stack/ai-tests");
        for (const path of ["/knowledge", "/learning-state", "/materials"]) expect(paths).not.toContain(path);
        await click("保存并暂停");
        await vi.waitFor(() => expect(map.props.hidden).toBe(false));
        expect(flat(root)).toContain(map);
        expect(label(map)).toContain("开始学习");
        expect(paths.filter((p) => !(p in data))).toEqual([]);
        expect(paths.filter((p) => p === "/progress")).toHaveLength(2);
    } finally {
        app.unmount();
    }
});

const lessonModule = import.meta.glob<{ default: Component }>("../features/map/LessonSpace.vue");

function practiceFixture() {
    const point = { id: "stack", name: "栈的概念", prerequisite_ids: [] };
    const row = {
        knowledge_id: "stack",
        unlocked: true,
        total_count: 2,
        status: "available",
        ai_test_eligible: false,
        required_correct_count: 2,
        completed_count: 0,
        latest_correct_count: 0,
    };
    const location = { point, chapter: { name: "栈与队列" }, subject: { id: "ds", name: "数据结构" } };
    const options = [
        { id: "A", text: "栈顶" },
        { id: "B", text: "栈底" },
    ];
    const questions = [
        { key: "q", stem: "从哪端弹出？", options },
        { key: "q2", stem: "从哪端压入？", options },
    ];
    const lesson = { location, before: { stack: row }, catalog: new Map([["stack", location]]) };
    const sent: string[] = [];
    const sheet = { id: "t", questions, attempts: [], policy_version: "mastery-v4" };
    const call = async (path: string, _method: string, body: any) => {
        if (path === "/tasks") return sheet;
        if (path === "/tasks/t/retry-preset") return { ...sheet, id: "retry" };
        if (path === "/tasks/t/draft")
            return { ...sheet, draft_answers: body.answers, draft_revision: body.revision + 1 };
        if (path === "/progress") return [row];
        if (path.endsWith("/ai-tests")) return { items: [], total: 0, offset: 0 };
        if (path !== "/tasks/t/submit") throw new Error(path);
        sent.push(body.answers[0].submission_id);
        return {
            ...sheet,
            attempts: body.answers.map((answer: { question_key: string }) => ({
                ...answer,
                question_key: sent.length === 1 ? "unexpected" : answer.question_key,
                correct: false,
                answer: { option_id: "A" },
                explanation: "在栈顶操作",
            })),
        };
    };
    return { lesson, call, sent };
}

async function selectChoice(root: Host) {
    const options = flat(root).filter((n) => n.props.name === "preset-option");
    expect(options).toHaveLength(2);
    options[1].props["onUpdate:modelValue"]("B");
    await vi.waitFor(() => expect(label(root)).toContain("草稿已保存"));
}

it("整卷异常回执不切题，重试后先汇总，回看保留原题与解释", async () => {
    const { lesson, call, sent } = practiceFixture();
    const root = node();
    vi.stubGlobal("sessionStorage", { getItem: () => null, setItem: vi.fn(), removeItem: vi.fn() });
    vi.stubGlobal("window", { scrollTo: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn() });
    const component = (await lessonModule["../features/map/LessonSpace.vue"]()).default;
    const app = renderer.createApp(component, { lesson, call, account: "student" });
    app.mount(root);
    const advance = async (text: string) => {
        const button = flat(root).find((n) => n.props.onClick && label(n).trim() === text);
        expect(button).toBeDefined();
        await button!.props.onClick();
    };
    try {
        await advance("开始练习");
        await vi.waitFor(() => expect(label(root)).toContain("从哪端弹出"));
        await selectChoice(root);
        await advance("2");
        await vi.waitFor(() => expect(label(root)).toContain("从哪端压入"));
        await selectChoice(root);
        await advance("整卷提交");
        expect(label(root)).toContain("答题结果与题目不匹配");
        expect(label(root)).toContain("从哪端压入");
        await advance("重试原交卷");
        expect(sent).toHaveLength(2);
        expect(sent[1]).toEqual(sent[0]);
        expect(label(root)).toContain("待复习 2 题");
        expect(label(root)).not.toMatch(/从哪端弹出|从哪端压入|在栈顶操作/);
        await advance("回看试卷");
        await vi.waitFor(() => expect(label(root)).toContain("在栈顶操作"));
        expect(label(root)).toContain("你的选择");
        await advance("返回本轮结果");
        await advance("重新练习");
        await vi.waitFor(() => expect(label(root)).toContain("本轮已答 0 / 2 题"));
        expect(label(root)).not.toMatch(/各题最近一次答对|最终小测/);
    } finally {
        app.unmount();
    }
});

it("四科课程的每个知识点都有独立导读", async () => {
    const { default: catalog } = await import("../features/map/curriculum.json");
    const { default: copy } = await import("../features/map/pointIntros.json");
    const summaries = catalog.subjects.flatMap((subject) =>
        subject.nodes.map((point) => copy[point.title as keyof typeof copy]),
    );
    expect(summaries.every((summary) => summary?.trim().length > 0)).toBe(true);
    expect(new Set(summaries).size).toBe(summaries.length);
});
