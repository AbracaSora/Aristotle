// Shared by the standalone preview and the embedded map worker.
(() => {
    // 随机种子与噪声
    const TAU = Math.PI * 2;

    function hashString(str) {
        let h = 2166136261;
        for (let i = 0; i < str.length; i++) {
            h ^= str.charCodeAt(i);
            h = Math.imul(h, 16777619);
        }
        return h >>> 0;
    }

    function randFactory(seed) {
        let a = hashString(seed) || 1;
        return () => {
            a = (Math.imul(a, 1664525) + 1013904223) >>> 0;
            return a / 4294967296;
        };
    }

    function clamp(v, a, b) {
        return Math.max(a, Math.min(b, v));
    }

    function lerp(a, b, t) {
        return a + (b - a) * t;
    }

    function smooth(t) {
        return t * t * (3 - 2 * t);
    }

    function noise2(x, y, seed) {
        const xi = Math.floor(x),
            yi = Math.floor(y),
            xf = x - xi,
            yf = y - yi;
        const h = (ix, iy) => {
            let n = hashString(seed + ":" + ix + ":" + iy);
            return (n % 10000) / 10000;
        };
        const a = h(xi, yi),
            b = h(xi + 1, yi),
            c = h(xi, yi + 1),
            d = h(xi + 1, yi + 1);
        const u = smooth(xf),
            v = smooth(yf);
        return lerp(lerp(a, b, u), lerp(c, d, u), v);
    }

    function fract(v) {
        return v - Math.floor(v);
    }

    // 多边形与网格计算
    function pointInPolygon(x, y, polygon) {
        let inside = false;
        for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
            const a = polygon[i],
                b = polygon[j];
            if (a.y > y !== b.y > y && x < ((b.x - a.x) * (y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
        }
        return inside;
    }

    function clipCell(poly, nx, ny, mx, my) {
        const out = [];
        const inside = (p) => (p.x - mx) * nx + (p.y - my) * ny <= 0;
        for (let i = 0; i < poly.length; i++) {
            const a = poly[i],
                b = poly[(i + 1) % poly.length],
                ia = inside(a),
                ib = inside(b);
            if (ia) out.push(a);
            if (ia !== ib) {
                const da = (a.x - mx) * nx + (a.y - my) * ny,
                    db = (b.x - mx) * nx + (b.y - my) * ny,
                    t = da / (da - db);
                out.push({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
            }
        }
        return out;
    }

    function buildDelaunayMesh(sites, width, height) {
        const pad = Math.max(width, height) * 8,
            superSites = [
                { x: width / 2 - pad, y: height / 2 + pad },
                { x: width / 2, y: height / 2 - pad },
                { x: width / 2 + pad, y: height / 2 + pad },
            ];
        const points = superSites.concat(sites);
        const circumcircle = (tri) => {
            const a = points[tri[0]],
                b = points[tri[1]],
                c = points[tri[2]],
                d = 2 * (a.x * (b.y - c.y) + b.x * (c.y - a.y) + c.x * (a.y - b.y));
            if (Math.abs(d) < 1e-9) return { x: 0, y: 0, r2: -1 };
            const ax = a.x * a.x + a.y * a.y,
                bx = b.x * b.x + b.y * b.y,
                cx = c.x * c.x + c.y * c.y,
                x = (ax * (b.y - c.y) + bx * (c.y - a.y) + cx * (a.y - b.y)) / d,
                y = (ax * (c.x - b.x) + bx * (a.x - c.x) + cx * (b.x - a.x)) / d;
            return { x, y, r2: (x - a.x) ** 2 + (y - a.y) ** 2 };
        };
        let triangles = [[0, 1, 2]];
        sites.forEach((_, siteIndex) => {
            const pointIndex = siteIndex + 3,
                p = points[pointIndex],
                bad = triangles.filter((tri) => {
                    const circle = circumcircle(tri);
                    return circle.r2 >= 0 && (p.x - circle.x) ** 2 + (p.y - circle.y) ** 2 <= circle.r2 + 1e-7;
                });
            const edgeCounts = new Map();
            bad.forEach((tri) =>
                [
                    [tri[0], tri[1]],
                    [tri[1], tri[2]],
                    [tri[2], tri[0]],
                ].forEach((edge) => {
                    const key = edge[0] < edge[1] ? edge.join(":") : [edge[1], edge[0]].join(":");
                    const record = edgeCounts.get(key) || { edge, count: 0 };
                    record.count++;
                    edgeCounts.set(key, record);
                }),
            );
            triangles = triangles.filter((tri) => !bad.includes(tri));
            edgeCounts.forEach((record) => {
                if (record.count === 1) triangles.push([record.edge[0], record.edge[1], pointIndex]);
            });
        });
        triangles = triangles.filter((tri) => tri.every((index) => index >= 3));
        const neighbors = sites.map(() => new Set());
        const centers = triangles.map(circumcircle);
        triangles.forEach((tri) => {
            for (let i = 0; i < 3; i++)
                for (let j = i + 1; j < 3; j++) {
                    const a = tri[i] - 3,
                        b = tri[j] - 3;
                    neighbors[a].add(b);
                    neighbors[b].add(a);
                }
        });
        const polygons = sites.map(() => []);
        triangles.forEach((tri, i) => tri.forEach((index) => polygons[index - 3].push(centers[i])));
        const cells = sites.map((site, i) => {
            const poly = polygons[i]
                .sort((a, b) => Math.atan2(a.y - site.y, a.x - site.x) - Math.atan2(b.y - site.y, b.x - site.x))
                .map((p) => ({ x: clamp(p.x, 0, width), y: clamp(p.y, 0, height) }));
            return {
                site,
                poly:
                    poly.length > 2
                        ? poly
                        : [
                              { x: site.x - 2, y: site.y - 2 },
                              { x: site.x + 2, y: site.y - 2 },
                              { x: site.x + 2, y: site.y + 2 },
                              { x: site.x - 2, y: site.y + 2 },
                          ],
            };
        });
        return { cells, neighbors };
    }

    function buildAdjacency(sites, width, height, useGridCells, gridCols, gridRows) {
        const neighbors = sites.map(() => new Set());
        if (useGridCells) {
            sites.forEach((site, i) => {
                const col = i % gridCols,
                    row = Math.floor(i / gridCols);
                for (let dy = -1; dy <= 1; dy++)
                    for (let dx = -1; dx <= 1; dx++) {
                        if (!dx && !dy) continue;
                        const nc = col + dx,
                            nr = row + dy;
                        if (nc >= 0 && nc < gridCols && nr >= 0 && nr < gridRows) neighbors[i].add(nr * gridCols + nc);
                    }
            });
            return neighbors;
        }
        const bucketSize = Math.max(24, Math.sqrt((width * height) / Math.max(1, sites.length)) * 2.5);
        const buckets = new Map();
        const key = (x, y) => Math.floor(x / bucketSize) + ":" + Math.floor(y / bucketSize);
        sites.forEach((site, i) => {
            const k = key(site.x, site.y);
            if (!buckets.has(k)) buckets.set(k, []);
            buckets.get(k).push(i);
        });
        sites.forEach((site, i) => {
            const bx = Math.floor(site.x / bucketSize),
                by = Math.floor(site.y / bucketSize),
                candidates = [];
            for (let dy = -2; dy <= 2; dy++)
                for (let dx = -2; dx <= 2; dx++)
                    (buckets.get(bx + dx + ":" + (by + dy)) || []).forEach((j) => {
                        if (j !== i) candidates.push(j);
                    });
            candidates.sort(
                (a, b) =>
                    Math.hypot(sites[a].x - site.x, sites[a].y - site.y) -
                    Math.hypot(sites[b].x - site.x, sites[b].y - site.y),
            );
            candidates.slice(0, 8).forEach((j) => {
                neighbors[i].add(j);
                neighbors[j].add(i);
            });
        });
        return neighbors;
    }

    // 图谱解析与布局
    function parseGraph(raw) {
        const data = JSON.parse(raw);
        if (!data || !Array.isArray(data.nodes) || !Array.isArray(data.edges))
            throw new Error("需要包含 nodes 和 edges 数组。");
        const ids = new Set();
        const nodes = data.nodes.map((n, i) => {
            if (!n || !n.id || ids.has(n.id))
                throw new Error("节点 id 必须存在且唯一（第 " + (i + 1) + " 个节点有问题）。");
            ids.add(n.id);
            const type = String(n.type || "知识点");
            const fallbackDifficulty = type === "终点" ? 5 : type === "主峰" ? 4 : type === "关隘" ? 3 : 2;
            return {
                locked: n.locked === true,
                id: String(n.id),
                label: String(n.label || n.id),
                type,
                difficulty: clamp(Number(n.difficulty) || fallbackDifficulty, 1, 5),
                description: String(n.description || "暂未填写学习目标。"),
            };
        });
        const edges = data.edges.map((e, i) => {
            if (!Array.isArray(e) || e.length !== 2 || !ids.has(e[0]) || !ids.has(e[1]) || e[0] === e[1])
                throw new Error("第 " + (i + 1) + " 条边无效。");
            return [String(e[0]), String(e[1])];
        });
        const indegree = new Map(nodes.map((n) => [n.id, 0]));
        const out = new Map(nodes.map((n) => [n.id, []]));
        edges.forEach(([a, b]) => {
            indegree.set(b, indegree.get(b) + 1);
            out.get(a).push(b);
        });
        const q = nodes.filter((n) => indegree.get(n.id) === 0).map((n) => n.id);
        let seen = 0;
        while (q.length) {
            const id = q.shift();
            seen++;
            out.get(id).forEach((next) => {
                indegree.set(next, indegree.get(next) - 1);
                if (indegree.get(next) === 0) q.push(next);
            });
        }
        if (seen !== nodes.length) throw new Error("检测到环路：输入必须是 DAG。");
        const incoming = new Map(nodes.map((n) => [n.id, []]));
        edges.forEach(([a, b]) => incoming.get(b).push(a));
        return { nodes, edges, out, incoming };
    }

    function layoutGraph(graph, width, height, seed) {
        // Compact topological bands: depth determines order, not unbounded world size.
        const rank = new Map();
        const visit = (id) => {
            if (rank.has(id)) return rank.get(id);
            const parents = graph.incoming.get(id);
            const r = parents.length ? Math.max(...parents.map(visit)) + 1 : 0;
            rank.set(id, r);
            return r;
        };
        graph.nodes.forEach((n) => visit(n.id));
        const layers = [];
        graph.nodes.forEach((n) => (layers[rank.get(n.id)] ||= []).push(n.id));
        const order = new Map();
        layers.forEach((ids) => ids.forEach((id, i) => order.set(id, i)));
        // Barycentric sweeps keep related branches together without changing edges.
        for (let pass = 0; pass < 8; pass++) {
            const sequence = pass % 2 ? [...layers].reverse() : layers;
            sequence.forEach((ids) => {
                const score = (id) => {
                    const links = (pass % 2 ? graph.out : graph.incoming).get(id);
                    return links.length
                        ? links.reduce((sum, k) => sum + order.get(k), 0) / links.length
                        : order.get(id);
                };
                ids.sort((a, b) => score(a) - score(b) || a.localeCompare(b));
                ids.forEach((id, i) => order.set(id, i));
            });
        }
        const count = graph.nodes.length;
        width = Math.max(1600, Math.sqrt(count) * 720);
        height = width * 0.76;
        const random = randFactory(seed + ":settlements");
        const pos = new Map();
        // Best-candidate blue-noise sampling: no rows and no repeated spacing.
        // The same analytic coast constrains both settlement and terrain generation.
        const ordered = layers.flat();
        ordered.forEach((id) => {
            let best = null,
                bestScore = -Infinity;
            for (let attempt = 0; attempt < 700; attempt++) {
                const x = width * (0.08 + random() * 0.84),
                    y = height * (0.08 + random() * 0.84);
                const land = islandField(x, y, width, height, seed);
                if (land < 0.38) continue;
                let distance = Infinity;
                for (const p of pos.values()) distance = Math.min(distance, Math.hypot(x - p.x, (y - p.y) * 1.35));
                const parents = graph.incoming
                    .get(id)
                    .map((k) => pos.get(k))
                    .filter(Boolean);
                const proximity = parents.length
                    ? parents.reduce((v, p) => v + Math.hypot(x - p.x, y - p.y), 0) / parents.length
                    : 0;
                const score = (Number.isFinite(distance) ? distance : 0) - proximity * 0.12;
                if (score > bestScore) {
                    bestScore = score;
                    best = { x, y, rank: rank.get(id) };
                }
            }
            pos.set(id, best || { x: width / 2, y: height / 2, rank: rank.get(id) });
        });
        const routes = new Map(),
            overviewEdges = [];
        const orientation = (a, b, c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
        const intersects = (a, b, c, d) =>
            orientation(a, b, c) * orientation(a, b, d) < 0 && orientation(c, d, a) * orientation(c, d, b) < 0;
        // All dependencies stay in graph.edges. The overview is a non-crossing subset;
        // selecting a node shows its complete direct dependency star instead.
        const sorted = [...graph.edges].sort(
            ([a, b], [c, d]) =>
                Math.hypot(pos.get(a).x - pos.get(b).x, pos.get(a).y - pos.get(b).y) -
                Math.hypot(pos.get(c).x - pos.get(d).x, pos.get(c).y - pos.get(d).y),
        );
        sorted.forEach(([a, b]) => {
            const p = pos.get(a),
                q = pos.get(b);
            routes.set(a + ">" + b, [p, q]);
            const blocked = overviewEdges.some(
                ([c, d]) => a !== c && a !== d && b !== c && b !== d && intersects(p, q, pos.get(c), pos.get(d)),
            );
            if (!blocked) overviewEdges.push([a, b]);
        });
        return { pos, layers, maxRank: layers.length - 1, routes, overviewEdges, width, height };
    }

    // 地形生成
    // A continuous radial coastline with broad bays and peninsulas, independent of nodes.
    function islandField(x, y, width, height, seed) {
        const nx = (x - width * 0.5) / (width * 0.43),
            ny = (y - height * 0.5) / (height * 0.42);
        const angle = Math.atan2(ny, nx),
            phase = (hashString(seed) % 628) / 100;
        const coast =
            0.87 +
            0.095 * Math.sin(3 * angle + phase) +
            0.065 * Math.cos(5 * angle - phase) +
            0.025 * Math.sin(9 * angle + 0.7);
        return clamp((coast - Math.hypot(nx, ny)) * 2.5, 0, 1);
    }

    function buildTerrain(width, height, detail, seed, requestedCellCount, anchors = []) {
        const random = randFactory(seed + ":terrain");
        const cx = width * 0.5,
            cy = height * 0.5,
            rx = width * 0.49,
            ry = height * 0.405;
        const gaussian = (x, y, gx, gy, sx, sy, strength) =>
            strength * Math.exp(-(((x - gx) / sx) ** 2 + ((y - gy) / sy) ** 2) * 1.35);
        const segmentInfluence = (x, y, ax, ay, bx, by, width, strength) => {
            const dx = bx - ax,
                dy = by - ay,
                t = clamp(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1);
            const px = ax + dx * t,
                py = ay + dy * t;
            return strength * Math.exp(-((x - px) ** 2 + (y - py) ** 2) / (width * width));
        };
        const heightAt = (x, y) => {
            const nx = (x - cx) / rx,
                ny = (y - cy) / ry;
            const coastNoise = (noise2(x / 260, y / 230, seed + ":coast-field") - 0.5) * 0.25;
            const coastDistance = Math.pow(Math.abs(nx), 2.25) + Math.pow(Math.abs(ny), 2.25) + coastNoise;
            const edge = clamp(1 - Math.pow(Math.max(0, coastDistance), 0.62), 0, 1);
            const left = gaussian(x, y, width * 0.22, height * 0.51, width * 0.3, height * 0.31, 0.45);
            const core = gaussian(x, y, width * 0.52, height * 0.48, width * 0.36, height * 0.3, 0.38);
            const right = gaussian(x, y, width * 0.79, height * 0.53, width * 0.3, height * 0.32, 0.48);
            const plateauWest = gaussian(x, y, width * 0.18, height * 0.3, width * 0.18, height * 0.16, 0.22);
            const plateauEast = gaussian(x, y, width * 0.82, height * 0.68, width * 0.2, height * 0.18, 0.2);
            const basinCenter = gaussian(x, y, width * 0.55, height * 0.56, width * 0.19, height * 0.14, 0.2);
            const basinSouth = gaussian(x, y, width * 0.42, height * 0.78, width * 0.17, height * 0.11, 0.16);
            const ridgeWest = segmentInfluence(
                x,
                y,
                width * 0.12,
                height * 0.25,
                width * 0.42,
                height * 0.72,
                width * 0.055,
                0.34,
            );
            const ridgeCentral = segmentInfluence(
                x,
                y,
                width * 0.35,
                height * 0.72,
                width * 0.54,
                height * 0.18,
                width * 0.05,
                0.31,
            );
            const ridgeEast = segmentInfluence(
                x,
                y,
                width * 0.56,
                height * 0.76,
                width * 0.9,
                height * 0.27,
                width * 0.055,
                0.36,
            );
            const ridgeNorth = segmentInfluence(
                x,
                y,
                width * 0.28,
                height * 0.24,
                width * 0.73,
                height * 0.2,
                width * 0.045,
                0.2,
            );
            const troughNorthWest = gaussian(x, y, width * 0.35, height * 0.12, width * 0.18, height * 0.08, 0.34);
            const troughNorthEast = gaussian(x, y, width * 0.78, height * 0.2, width * 0.15, height * 0.1, 0.28);
            const troughSouthWest = gaussian(x, y, width * 0.24, height * 0.86, width * 0.18, height * 0.09, 0.3);
            const troughSouthEast = gaussian(x, y, width * 0.7, height * 0.88, width * 0.22, height * 0.08, 0.3);
            const lowFrequency =
                noise2(x / 190, y / 190, seed + ":heightmap") * 0.16 + noise2(x / 72, y / 72, seed + ":detail") * 0.1;
            const relief = noise2(x / 28, y / 28, seed + ":relief") * 0.09;
            const land = islandField(x, y, width, height, seed);
            return clamp(
                land *
                    0.62 *
                    (0.23 +
                        left +
                        core +
                        right +
                        plateauWest +
                        plateauEast +
                        ridgeWest +
                        ridgeCentral +
                        ridgeEast +
                        ridgeNorth +
                        lowFrequency +
                        relief -
                        basinCenter -
                        basinSouth -
                        troughNorthWest -
                        troughNorthEast -
                        troughSouthWest -
                        troughSouthEast),
                0,
                1,
            );
        };
        const isLandPoint = (x, y) => heightAt(x, y) >= 0.13;
        const moistureAt = (x, y) =>
            clamp(
                0.28 +
                    noise2(x / 210, y / 210, seed + ":moisture") * 0.5 +
                    noise2(x / 70, y / 70, seed + ":rainfall") * 0.22 +
                    (1 - Math.abs(y / height - 0.5) * 1.7) * 0.12,
                0,
                1,
            );
        const island = [];
        const angularLobe = (angle, center, width, strength) => {
            let d = Math.atan2(Math.sin(angle - center), Math.cos(angle - center));
            return strength * Math.exp(-(d * d) / (width * width));
        };
        for (let i = 0; i < 300; i++) {
            const a = (i / 300) * TAU;
            const coastNoise =
                noise2(Math.cos(a) * 2.35, Math.sin(a) * 2.35, seed + ":coast") * 0.18 +
                noise2(Math.cos(a) * 7.5, Math.sin(a) * 7.5, seed + ":coast-detail") * 0.09;
            const rawShape =
                0.84 +
                coastNoise +
                0.12 * Math.sin(2 * a + 0.4) +
                0.075 * Math.sin(3 * a - 1.1) +
                0.045 * Math.sin(9 * a + 1.8) +
                angularLobe(a, 2.45, 0.33, 0.25) +
                angularLobe(a, -0.65, 0.4, 0.2) +
                angularLobe(a, 0.18, 0.24, 0.16) +
                angularLobe(a, -2.7, 0.2, 0.13) -
                angularLobe(a, -2.05, 0.34, 0.22) -
                angularLobe(a, 1.18, 0.28, 0.2) -
                angularLobe(a, -0.05, 0.18, 0.12);
            const shape = clamp(rawShape, 0.58, 0.995);
            island.push({ x: cx + Math.cos(a) * rx * shape, y: cy + Math.sin(a) * ry * shape });
        }
        const sites = [];
        const siteCount = clamp(Number(requestedCellCount) || 1160, 100, 22000);
        const useGridCells = siteCount > 5000;
        const gridCols = useGridCells ? Math.ceil(Math.sqrt((siteCount * width) / height)) : 0;
        const gridRows = useGridCells ? Math.ceil(siteCount / gridCols) : 0;
        for (let i = 0; i < siteCount; i++) {
            let x, y;
            if (useGridCells) {
                const col = i % gridCols,
                    row = Math.floor(i / gridCols),
                    cw = width / gridCols,
                    ch = height / gridRows;
                x = (col + 0.2 + random() * 0.6) * cw;
                y = (row + 0.2 + random() * 0.6) * ch;
            } else {
                x = width * (0.025 + random() * 0.95);
                y = height * (0.025 + random() * 0.95);
            }
            const h = heightAt(x, y);
            sites.push({ x, y, h, moisture: moistureAt(x, y) });
        }
        const mesh = useGridCells
            ? {
                  cells: sites.map((site, i) => {
                      const col = i % gridCols,
                          row = Math.floor(i / gridCols),
                          cw = width / gridCols,
                          ch = height / gridRows;
                      return {
                          site,
                          poly: [
                              { x: col * cw, y: row * ch },
                              { x: (col + 1) * cw, y: row * ch },
                              { x: (col + 1) * cw, y: (row + 1) * ch },
                              { x: col * cw, y: (row + 1) * ch },
                          ],
                      };
                  }),
                  neighbors: buildAdjacency(sites, width, height, true, gridCols, gridRows),
              }
            : buildDelaunayMesh(sites, width, height);
        const { cells, neighbors } = mesh;
        const landSites = sites.filter((site) => site.h >= 0.13 && isLandPoint(site.x, site.y));
        const siteIndex = new Map(sites.map((site, i) => [site, i]));
        const flowTo = sites.map(() => -1);
        sites.forEach((site, i) => {
            if (!isLandPoint(site.x, site.y)) return;
            let best = -1,
                bestScore = site.h;
            neighbors[i].forEach((j) => {
                if (sites[j].h < bestScore) {
                    bestScore = sites[j].h;
                    best = j;
                }
            });
            flowTo[i] = best;
        });
        const accumulation = sites.map(() => 1);
        sites
            .slice()
            .sort((a, b) => b.h - a.h)
            .forEach((site) => {
                const i = siteIndex.get(site),
                    next = flowTo[i];
                if (next >= 0) accumulation[next] += accumulation[i];
            });
        const isInterior = (site) =>
            site.x > width * 0.08 && site.x < width * 0.92 && site.y > height * 0.08 && site.y < height * 0.92;
        const riverSources = landSites
            .filter((site) => {
                const i = siteIndex.get(site);
                const hasHigherNeighbor = [...neighbors[i]].some((j) => sites[j].h > site.h + 0.035);
                return (
                    isInterior(site) &&
                    site.h > 0.42 &&
                    hasHigherNeighbor &&
                    accumulation[i] >= Math.max(4, siteCount / 2400)
                );
            })
            .sort((a, b) => accumulation[siteIndex.get(b)] - accumulation[siteIndex.get(a)]);
        const rivers = [];
        const usedSources = [];
        riverSources.forEach((source) => {
            if (
                rivers.length >= 24 + detail * 6 ||
                usedSources.some((other) => Math.hypot(other.x - source.x, other.y - source.y) < 55)
            )
                return;
            usedSources.push(source);
            const path = [];
            let current = siteIndex.get(source);
            for (let step = 0; current >= 0 && step < 220; step++) {
                const site = sites[current];
                if (!isLandPoint(site.x, site.y) || site.h < 0.16) break;
                path.push({ x: site.x, y: site.y });
                current = flowTo[current];
            }
            if (path.length >= 6) rivers.push(path);
        });
        function snapHighPoint(x, y, radius) {
            const startInside = isLandPoint(x, y);
            let best = { x, y, v: startInside ? heightAt(x, y) : -1 };
            for (let i = 0; i < 42; i++) {
                const a = random() * TAU,
                    r = Math.sqrt(random()) * radius,
                    px = clamp(x + Math.cos(a) * r, 25, width - 25),
                    py = clamp(y + Math.sin(a) * r, 25, height - 25),
                    v = isLandPoint(px, py) ? heightAt(px, py) : -1;
                if (v > best.v) best = { x: px, y: py, v };
            }
            return best;
        }
        function routeBetween(start, end) {
            const nearest = (point) =>
                sites.reduce(
                    (best, site, i) =>
                        Math.hypot(site.x - point.x, site.y - point.y) < best.distance
                            ? { i, distance: Math.hypot(site.x - point.x, site.y - point.y) }
                            : best,
                    { i: 0, distance: Infinity },
                ).i;
            const startIndex = nearest(start),
                endIndex = nearest(end),
                open = [startIndex],
                cameFrom = new Map(),
                g = new Map([[startIndex, 0]]),
                f = new Map([
                    [
                        startIndex,
                        Math.hypot(sites[startIndex].x - sites[endIndex].x, sites[startIndex].y - sites[endIndex].y),
                    ],
                ]);
            while (open.length) {
                open.sort((a, b) => f.get(a) - f.get(b));
                const current = open.shift();
                if (current === endIndex) {
                    const path = [];
                    let node = current;
                    while (node !== undefined) {
                        path.push({ x: sites[node].x, y: sites[node].y });
                        node = cameFrom.get(node);
                    }
                    path.reverse();
                    if (path.length === 1)
                        return [
                            { x: start.x, y: start.y },
                            { x: end.x, y: end.y },
                        ];
                    path[0] = { x: start.x, y: start.y };
                    path[path.length - 1] = { x: end.x, y: end.y };
                    return path;
                }
                neighbors[current].forEach((next) => {
                    const slope = Math.abs(sites[next].h - sites[current].h);
                    const mountainPenalty = Math.max(0, sites[next].h - 0.64) * 9;
                    const water = isLandPoint(sites[next].x, sites[next].y) && sites[next].h >= 0.13 ? 0 : 12;
                    const tentative =
                        g.get(current) +
                        Math.hypot(sites[next].x - sites[current].x, sites[next].y - sites[current].y) *
                            (1 + slope * 5 + mountainPenalty) +
                        water;
                    if (tentative < (g.get(next) ?? Infinity)) {
                        cameFrom.set(next, current);
                        g.set(next, tentative);
                        f.set(
                            next,
                            tentative +
                                Math.hypot(sites[next].x - sites[endIndex].x, sites[endIndex].y - sites[next].y),
                        );
                        if (!open.includes(next)) open.push(next);
                    }
                });
            }
            return [
                { x: start.x, y: start.y },
                { x: end.x, y: end.y },
            ];
        }
        return {
            island,
            rivers,
            cells,
            sites,
            neighbors,
            flowTo,
            accumulation,
            routeBetween,
            seed,
            detail,
            heightAt,
            moistureAt,
            snapHighPoint,
            isLandPoint,
        };
    }

    // 共边的两个端点顺序相反时，也要生成同一个键。
    function terrainEdgeKey(a, b) {
        const start = `${a.x.toFixed(2)},${a.y.toFixed(2)}`;
        const end = `${b.x.toFixed(2)},${b.y.toFixed(2)}`;
        return start < end ? `${start}|${end}` : `${end}|${start}`;
    }

    function drawTerrain(ctx, state) {
        const colorForSite = (site) => {
            const v = site.h,
                m = site.moisture;
            const stops = [
                [0.13, [205, 194, 151]],
                [0.22, [161, 181, 135]],
                [0.4, [126, 158, 121]],
                [0.62, [143, 155, 126]],
                [0.8, [166, 161, 143]],
                [1, [219, 218, 203]],
            ];
            const index = Math.max(
                1,
                stops.findIndex(([h]) => v <= h),
            );
            const [lo, a] = stops[index - 1],
                [hi, b] = stops[index];
            const t = clamp((v - lo) / (hi - lo), 0, 1);
            return a.map((n, i) => Math.round(n + (b[i] - n) * t + (m - 0.5) * 8));
        };
        // Political regions use the existing Voronoi land cells. Chapter capitals
        // are seeds; shared cell edges become country borders, never graph roads.
        const capitals = state.overview ? state.graph.nodes.map((n) => state.layout.pos.get(n.id)) : [];
        const palette = ["#e6c779", "#a4c98c", "#c7a8c8", "#8dbfc9", "#dca58c", "#c6cb87", "#9daed2", "#d5b784"];
        const owners = new Map();
        const borderEdges = new Map();
        if (capitals.length)
            state.terrain.cells.forEach(({ site, poly }) => {
                let owner = 0,
                    best = Infinity;
                capitals.forEach((p, i) => {
                    const d = (site.x - p.x) ** 2 + (site.y - p.y) ** 2;
                    if (d < best) {
                        best = d;
                        owner = i;
                    }
                });
                owners.set(site, owner);
                poly.forEach((a, i) => {
                    const b = poly[(i + 1) % poly.length];
                    const key = terrainEdgeKey(a, b);
                    const old = borderEdges.get(key);
                    if (old) {
                        old.boundary = old.owner !== owner;
                    } else borderEdges.set(key, { a, b, owner, boundary: false });
                });
            });
        const coastline = new Map();
        state.terrain.cells.forEach(({ site, poly }) => {
            poly.forEach((a, i) => {
                const b = poly[(i + 1) % poly.length];
                const key = terrainEdgeKey(a, b);
                if (coastline.has(key)) coastline.delete(key);
                else coastline.set(key, { a, b });
            });
        });
        const coastPath = new Path2D();
        coastline.forEach(({ a, b }) => {
            coastPath.moveTo(a.x, a.y);
            coastPath.lineTo(b.x, b.y);
        });
        ctx.lineJoin = "round";
        ctx.lineCap = "round";
        for (const [width, color] of [
            [35, "rgba(112,179,175,.09)"],
            [19, "rgba(142,203,188,.16)"],
            [8, "rgba(193,214,183,.45)"],
        ]) {
            ctx.lineWidth = width;
            ctx.strokeStyle = color;
            ctx.stroke(coastPath);
        }
        ctx.globalAlpha = 0.96;
        state.terrain.cells.forEach(({ site, poly }) => {
            const c = colorForSite(site);
            ctx.fillStyle = `rgb(${c[0]},${c[1]},${c[2]})`;
            ctx.beginPath();
            poly.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
            ctx.closePath();
            ctx.fill();
            ctx.strokeStyle = "rgba(110,132,108,.025)";
            ctx.lineWidth = 0.42;
            ctx.stroke();
        });
        ctx.globalAlpha = 1;
        if (capitals.length) {
            ctx.globalAlpha = 0.18;
            state.terrain.cells.forEach(({ site, poly }) => {
                if (!owners.has(site)) return;
                ctx.fillStyle = palette[owners.get(site) % palette.length];
                ctx.beginPath();
                poly.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
                ctx.closePath();
                ctx.fill();
            });
            ctx.globalAlpha = 1;
            ctx.strokeStyle = "rgba(79,83,63,.65)";
            ctx.lineWidth = 2;
            ctx.setLineDash([9, 6]);
            borderEdges.forEach((edge) => {
                if (!edge.boundary) return;
                ctx.beginPath();
                ctx.moveTo(edge.a.x, edge.a.y);
                ctx.lineTo(edge.b.x, edge.b.y);
                ctx.stroke();
            });
            ctx.setLineDash([]);
        }
        ctx.strokeStyle = "rgba(233,220,175,.85)";
        ctx.lineWidth = 2;
        ctx.stroke(coastPath);
        ctx.save();
        ctx.globalCompositeOperation = "screen";
        ctx.lineCap = "round";
        state.terrain.rivers.forEach((river, i) => {
            const major = i % 3 === 0;
            ctx.strokeStyle = major ? "rgba(52, 128, 170, .72)" : "rgba(70, 155, 190, .5)";
            ctx.lineWidth = major ? 2.6 : 1.35;
            ctx.beginPath();
            ctx.moveTo(river[0].x, river[0].y);
            for (let j = 1; j < river.length; j++) {
                const prev = river[j - 1],
                    p = river[j];
                ctx.quadraticCurveTo(prev.x, prev.y, (prev.x + p.x) / 2, (prev.y + p.y) / 2);
            }
            ctx.stroke();
        });
        ctx.restore();
    }

    // 地图准备与渲染入口
    // Keep only the terrain needed for another rasterization. Rivers already stop at the coast.
    function prepareWorld({ graph, seed, detail, cells }) {
        const layout = layoutGraph(graph, 0, 0, seed);
        const terrain = buildTerrain(layout.width, layout.height, detail, seed, Math.max(cells, 2600));
        const land = terrain.cells.filter(({ site }) => terrain.isLandPoint(site.x, site.y));
        return {
            layout,
            sites: land.map((cell) => cell.site),
            terrain: { cells: land.filter(({ site }) => site.h >= 0.13), rivers: terrain.rivers },
        };
    }

    function renderWorld(input, surface) {
        const { graph, overview, dpr } = input;
        const geometry = input.geometry ?? prepareWorld(input);
        const { layout, terrain, sites } = geometry;
        const { width, height } = layout;
        const scale = Math.min(dpr, 4096 / Math.max(width, height));
        surface.width = Math.ceil(width * scale);
        surface.height = Math.ceil(height * scale);
        const ctx = surface.getContext("2d");
        ctx.scale(surface.width / width, surface.height / height);
        drawTerrain(ctx, { graph, layout, terrain, overview });
        return { graph, layout, sites, geometry };
    }

    globalThis.MapEngine = { clamp, parseGraph, renderWorld };
})();
