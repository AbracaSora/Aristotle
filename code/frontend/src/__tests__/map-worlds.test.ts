import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { afterEach, expect, it, vi } from "vitest";

const code = readFileSync("public/map-worlds.js", "utf8");

function bitmap(size = 512) {
    return { width: size, height: size, close: vi.fn() };
}

afterEach(() => {
    vi.useRealTimers();
});

function input(seed: string, dpr = 1) {
    return { seed, dpr, graph: { nodes: [] } };
}

function setup() {
    vi.useFakeTimers();
    const workers: RenderWorker[] = [];
    class RenderWorker {
        constructor() {
            workers.push(this);
        }
        terminate = vi.fn();
        postMessage = vi.fn();
        onmessage!: (event: { data: object }) => void;
        onerror!: (event: { message: string; preventDefault: () => void }) => void;
        finish(size?: number) {
            const layer = bitmap(size);
            this.onmessage({ data: { layer, geometry: { sites: [] } } });
            return layer;
        }
    }
    const show = vi.fn();
    const body = { setAttribute: vi.fn(), removeAttribute: vi.fn(), dataset: { renderer: "" } };
    const window = { addEventListener: vi.fn() };
    const worlds = runInNewContext(code + "\nMapWorlds.create()", {
        Worker: RenderWorker,
        document: { body, createElement: () => bitmap() },
        window,
        console: { warn: vi.fn() },
        MapEngine: { renderWorld: () => ({}) },
        setTimeout,
        clearTimeout,
    });
    const load = (seed: string, callback = show) => worlds.load(input(seed), callback);
    const dispose = () => window.addEventListener.mock.calls[0][1]({ persisted: false });
    return { workers, load, show, body, dispose, worlds };
}

it("快速切换时结束旧任务，丢弃迟到的位图，同一科目只响应最后一次选择", () => {
    const { load, workers, show, body } = setup();
    load("a");
    load("b");
    const latest = vi.fn();
    load("b", latest);
    expect(workers).toHaveLength(2);
    expect(workers[0].terminate).toHaveBeenCalledOnce();
    expect(workers[0].finish().close).toHaveBeenCalledOnce();
    expect(body.removeAttribute).not.toHaveBeenCalled();
    workers[1].finish();
    expect(latest).toHaveBeenCalledOnce();
    expect(show).not.toHaveBeenCalled();
});

it("命中缓存后更新淘汰顺序，关闭页面时回收位图和正在计算的任务", () => {
    const { load, workers, dispose } = setup();
    const layers = ["a", "b", "c", "d", "a", "e"].map((seed) => {
        const count = workers.length;
        load(seed);
        return workers[count]?.finish();
    });
    expect(workers).toHaveLength(5);
    expect(layers[1].close).toHaveBeenCalledOnce();
    expect(layers[0].close).not.toHaveBeenCalled();
    load("f");
    dispose();
    expect(workers[5].terminate).toHaveBeenCalledOnce();
    expect(layers[0].close).toHaveBeenCalledOnce();
});

it("大图超过像素上限时提前回收旧图", () => {
    const { load, workers } = setup();
    load("a");
    const first = workers[0].finish(3000);
    load("b");
    workers[1].finish(3000);
    expect(first.close).toHaveBeenCalledOnce();
});

it("后台绘制异常时标记降级并恢复地图交互", () => {
    const { load, workers, body, show } = setup();
    load("a");
    workers[0].onerror({ message: "worker unavailable", preventDefault: vi.fn() });
    expect(body.dataset.renderer).toBe("fallback");
    expect(body.removeAttribute).toHaveBeenCalledWith("aria-busy");
    expect(show).toHaveBeenCalledOnce();
});

it("两倍像素比下四科高清底图可以同时命中，像素预算仍有上限", () => {
    const { worlds, workers, show, body } = setup();
    const layers = ["a", "b", "c", "d"].map((seed, i) => {
        worlds.load(input(seed, 2), show);
        return workers[i].finish(3100);
    });
    for (const seed of ["a", "b", "c", "d"]) worlds.load(input(seed, 2), show);
    expect(workers).toHaveLength(4);
    expect(body.setAttribute).toHaveBeenCalledTimes(4);
    expect(layers.every((layer) => !layer.close.mock.calls.length)).toBe(true);
    worlds.load(input("d", 1.9), show);
    workers[4].finish(4000);
    expect(layers[0].close).toHaveBeenCalledOnce();
});

it("仅回收位图时保留地形和章节，改变像素比也复用原有地形", () => {
    const { worlds, workers, show, load } = setup();
    load("a");
    workers[0].finish(3000);
    const first = show.mock.calls[0][0];
    load("b");
    workers[1].finish(3000);
    load("a");
    expect(workers[2].postMessage.mock.calls[0][0].geometry).toBe(first.geometry);
    workers[2].finish();
    expect(show.mock.calls[2][0].chapters).toBe(first.chapters);
    worlds.load(input("a", 2), show);
    expect(workers[3].postMessage.mock.calls[0][0].geometry).toBe(first.geometry);
});

it("预加载按顺序运行，不显示忙碌提示，点击正在预加载的科目复用任务", () => {
    const { worlds, workers, show, body } = setup();
    worlds.load(input("a"), show, [input("b"), input("c")]);
    workers[0].finish();
    vi.advanceTimersByTime(80);
    expect(workers).toHaveLength(2);
    workers[1].finish();
    vi.advanceTimersByTime(80);
    expect(body.setAttribute).toHaveBeenCalledTimes(1);
    expect(show).toHaveBeenCalledOnce();
    const select = vi.fn();
    worlds.load(input("c"), select);
    expect(workers).toHaveLength(3);
    workers[2].finish();
    expect(select).toHaveBeenCalledOnce();
    worlds.load(input("b"), show);
    expect(show).toHaveBeenCalledTimes(2);
});

it("预加载超限不淘汰当前画面，关闭页面不会再启动排队任务", () => {
    const { worlds, workers, show, dispose } = setup();
    worlds.load(input("a"), show, [input("b"), input("c")]);
    const active = workers[0].finish(3000);
    vi.advanceTimersByTime(80);
    expect(workers[1].finish(3000).close).toHaveBeenCalledOnce();
    expect(active.close).not.toHaveBeenCalled();
    dispose();
    vi.runAllTimers();
    expect(workers).toHaveLength(2);
});

it("预加载异常不阻塞当前科目，手动切换仍能重新加载", () => {
    const { worlds, workers, show, body } = setup();
    worlds.load(input("a"), show, [input("b")]);
    workers[0].finish();
    vi.advanceTimersByTime(80);
    workers[1].onerror({ message: "failed", preventDefault: vi.fn() });
    expect(body.dataset.renderer).toBe("");
    expect(show).toHaveBeenCalledOnce();
    worlds.load(input("b"), show);
    workers[2].finish();
    expect(show).toHaveBeenCalledTimes(2);
});
