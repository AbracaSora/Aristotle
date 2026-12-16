// Per-iframe cache. Geometry survives bitmap eviction and display density changes.
(() => {
    // 缓存键与位图预算
    const maxSubjects = 4;
    const keyOf = ({ seed, graph, cells, detail }) => JSON.stringify([seed, graph.nodes, cells, detail]);
    // Four demo subjects cover ~9.46M pixels at 1x. Bound resident RGBA layers to 64–160 MiB.
    const pixelBudget = (dpr = 1) => Math.min(40, Math.max(16, 10 * dpr * dpr)) * 1024 * 1024;

    // 缓存更新与资源释放
    function release(world) {
        world.layer?.close?.();
        world.layer = null;
    }

    function touch(cache, key, world) {
        cache.delete(key);
        cache.set(key, world);
    }

    function store(cache, job, result) {
        const { key, input } = job;
        const world = cache.get(key) ?? { ...result, chapters: new Map(), layer: null };
        release(world);
        world.layer = result.layer;
        world.dpr = input.dpr;
        touch(cache, key, world);
        if (cache.size > maxSubjects) {
            const oldest = cache.keys().next().value;
            release(cache.get(oldest));
            cache.delete(oldest);
        }
        trimLayers(cache, job, world);
        return world;
    }

    function trimLayers(cache, job, world) {
        let free = pixelBudget(job.input.dpr);
        for (const { layer } of cache.values()) {
            if (layer) free -= layer.width * layer.height;
        }
        // Speculative work must never evict the visible map.
        if (!job.show && free < 0) return release(world);
        for (const entry of cache.values()) {
            if (free >= 0 || entry === world) break;
            if (!entry.layer) continue;
            free += entry.layer.width * entry.layer.height;
            release(entry);
        }
    }

    // 地图加载队列
    function create() {
        const cache = new Map();
        let current;
        let timer;
        let queue = [];

        function cancel() {
            if (!current) return;
            current.worker?.terminate();
            clearTimeout(current.timeout);
            current = undefined;
        }

        function needsPreload(input) {
            const world = cache.get(keyOf(input));
            // A released layer at this density already exceeded our budget. Do not retry in a loop.
            return world ? world.dpr !== input.dpr : cache.size < maxSubjects;
        }

        function schedule() {
            clearTimeout(timer);
            if (current) return;
            const input = queue.find(needsPreload);
            if (input) timer = setTimeout(() => start(input), 80);
        }

        function present(show, world) {
            show(world);
            document.body.removeAttribute("aria-busy");
        }

        function complete(job, result) {
            if (current !== job) return result.layer.close?.();
            cancel();
            const world = store(cache, job, result);
            if (job.show) present(job.show, world);
            schedule();
        }

        function fallback(job, reason) {
            if (job !== current) return;
            queue = [];
            if (!job.show) {
                console.warn("地图预加载失败，停止本轮预加载", reason);
                return cancel();
            }
            console.warn("地图后台绘制不可用，改用前台绘制", reason);
            document.body.dataset.renderer = "fallback";
            const layer = document.createElement("canvas");
            const world = MapEngine.renderWorld(job.input, layer);
            complete(job, { ...world, layer });
        }

        // 后台渲染与降级
        function start(input, show) {
            const key = keyOf(input);
            const job = { key, show, input: { ...input, geometry: cache.get(key)?.geometry } };
            current = job;
            try {
                const worker = new Worker("./map-world-worker.js");
                job.worker = worker;
                worker.onmessage = (event) => complete(job, event.data);
                worker.onerror = (event) => {
                    event.preventDefault();
                    fallback(job, event.message);
                };
                job.timeout = setTimeout(() => fallback(job, "绘制超时"), 10000);
                worker.postMessage(job.input);
            } catch (error) {
                fallback(job, error);
            }
        }

        // 科目切换与预加载
        function load(input, show, peers = []) {
            clearTimeout(timer);
            queue = peers.slice(0, maxSubjects - 1);
            const key = keyOf(input);
            if (current?.key === key && current.input.dpr === input.dpr) {
                current.show = show;
                document.body.setAttribute("aria-busy", "true");
                return;
            }
            const world = cache.get(key);
            if (world?.layer && world.dpr === input.dpr) {
                if (current && (current.show || !queue.some((item) => keyOf(item) === current.key))) cancel();
                touch(cache, key, world);
                present(show, world);
                return schedule();
            }
            cancel();
            document.body.setAttribute("aria-busy", "true");
            start(input, show);
        }

        window.addEventListener("pagehide", (event) => {
            if (event.persisted) return;
            clearTimeout(timer);
            cancel();
            queue = [];
            for (const world of cache.values()) release(world);
            cache.clear();
        });

        return { load };
    }

    globalThis.MapWorlds = { create };
})();
