/* Deterministic road geometry. Dependency data is never modified. */
(function (root) {
    const TAU = Math.PI * 2;

    // 道路端点与曲线
    function ports(edges, positions) {
        const junctions = new Map();
        edges.forEach(([a, b]) => {
            for (const [id, other] of [
                [a, b],
                [b, a],
            ]) {
                const p = positions.get(id),
                    q = positions.get(other);
                if (!junctions.has(id)) junctions.set(id, []);
                junctions.get(id).push({ key: a + ">" + b, angle: (Math.atan2(q.y - p.y, q.x - p.x) + TAU) % TAU });
            }
        });
        const result = new Map();
        junctions.forEach((items, id) => {
            items.sort((a, b) => a.angle - b.angle);
            let cut = 0,
                gap = -1;
            items.forEach((item, i) => {
                const next = items[(i + 1) % items.length].angle + (i === items.length - 1 ? TAU : 0);
                if (next - item.angle > gap) {
                    gap = next - item.angle;
                    cut = (i + 1) % items.length;
                }
            });
            const ordered = items.slice(cut).concat(items.slice(0, cut));
            const angles = ordered.map((item, i) => item.angle + (i && item.angle < ordered[0].angle ? TAU : 0));
            const minimum = Math.min(Math.PI / 9, TAU / (items.length + 1));
            const adjusted = [...angles];
            for (let i = 1; i < adjusted.length; i++) adjusted[i] = Math.max(adjusted[i], adjusted[i - 1] + minimum);
            const shift = adjusted.reduce((sum, a, i) => sum + a - angles[i], 0) / adjusted.length;
            ordered.forEach((item, i) => result.set(id + "|" + item.key, adjusted[i] - shift));
        });
        return result;
    }

    function curve(a, b, positions, angles) {
        const key = a + ">" + b,
            p = positions.get(a),
            q = positions.get(b);
        const start = angles.get(a + "|" + key),
            end = angles.get(b + "|" + key);
        const length = Math.hypot(q.x - p.x, q.y - p.y),
            radius = Math.min(8, length * 0.04),
            handle = Math.min(160, length * 0.32);
        const p0 = { x: p.x + Math.cos(start) * radius, y: p.y + Math.sin(start) * radius };
        const p1 = { x: p.x + Math.cos(start) * handle, y: p.y + Math.sin(start) * handle };
        const p2 = { x: q.x + Math.cos(end) * handle, y: q.y + Math.sin(end) * handle };
        const p3 = { x: q.x + Math.cos(end) * radius, y: q.y + Math.sin(end) * radius };
        const points = [];
        for (let i = 0; i <= 64; i++) {
            const t = i / 64,
                u = 1 - t;
            points.push({
                x: u * u * u * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t * t * t * p3.x,
                y: u * u * u * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t * t * t * p3.y,
            });
        }
        return points;
    }

    const orientation = (a, b, c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);

    // 交叉检测与路径构建
    function crosses(a, b) {
        for (let i = 1; i < a.length; i++)
            for (let j = 1; j < b.length; j++) {
                if (
                    orientation(a[i - 1], a[i], b[j - 1]) * orientation(a[i - 1], a[i], b[j]) < 0 &&
                    orientation(b[j - 1], b[j], a[i - 1]) * orientation(b[j - 1], b[j], a[i]) < 0
                )
                    return true;
            }
        return false;
    }

    function build(edges, positions, { avoidCrossings = true } = {}) {
        const angles = ports(edges, positions),
            routes = new Map(),
            hidden = [];
        edges.forEach(([a, b]) => {
            const points = curve(a, b, positions, angles);
            if (avoidCrossings && [...routes.values()].some((other) => crosses(points, other))) {
                hidden.push([a, b]);
                return;
            }
            routes.set(a + ">" + b, points);
        });
        return { routes, hidden };
    }

    // 箭头与标签避让
    function covers(box, { x, y }) {
        return x >= box.left && x <= box.right && y >= box.top && y <= box.bottom;
    }

    // The samples run from prerequisite to dependent, regardless of screen direction.
    function arrow(route, obstacles) {
        const middle = Math.floor((route.length - 1) / 2);
        for (let offset = 0; offset < route.length - 2; offset++) {
            const step = Math.ceil(offset / 2);
            const i = middle + (offset % 2 ? step : -step);
            const { x, y } = route[i];
            if (obstacles.some((box) => covers(box, route[i]))) continue;
            const dx = route[i + 1].x - route[i - 1].x;
            const dy = route[i + 1].y - route[i - 1].y;
            if (dx || dy) return { x, y, angle: Math.atan2(dy, dx) };
        }
        return null;
    }

    function placeLabel(point, size, occupied) {
        const { width, height } = size;
        const above = -34 - height;
        const candidates = [
            [0, 20],
            [0, above],
            [-width / 5, above],
            [width / 5, above],
            [width / 2 + 16, -height / 2],
            [-width / 2 - 16, -height / 2],
            [width / 3, 20],
            [-width / 3, 20],
            [width / 3, above],
            [-width / 3, above],
        ];
        for (const [dx, dy] of candidates) {
            const left = point.x + dx - width / 2,
                top = point.y + dy;
            const right = left + width,
                bottom = top + height;
            if (occupied.some((b) => right > b.left && left < b.right && bottom > b.top && top < b.bottom)) continue;
            occupied.push({ left: left - 2, right: right + 2, top: top - 2, bottom: bottom + 2 });
            return { dx, dy };
        }
        return null;
    }

    root.MapRoadLayout = { build, crosses, ports, arrow, placeLabel };
})(globalThis);
