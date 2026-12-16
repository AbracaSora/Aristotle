import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { expect, it } from "vitest";

const source = readFileSync("public/map-road-layout.js", "utf8");
const layout = runInNewContext(source + "\nMapRoadLayout");
const origin = { x: 0, y: 0 };

it.each([
    [160, 0],
    [-160, 0],
    [0, -100],
    [60, 80],
])("箭头从先修点指向后续点 (%i, %i)，不依赖屏幕方位", (x, y) => {
    const positions = new Map([
        ["a", origin],
        ["b", { x, y }],
    ]);
    const { routes } = layout.build([["a", "b"]], positions);
    const { angle } = layout.arrow(routes.get("a>b"), []);
    const length = Math.hypot(x, y);
    expect(Math.cos(angle)).toBeCloseTo(x / length);
    expect(Math.sin(angle)).toBeCloseTo(y / length);
});

it("中点被遮挡时沿曲线移至空位，并按局部切线确定方向", () => {
    const route = [origin, { x: 10, y: 0 }, { x: 20, y: 0 }, { x: 20, y: 10 }, { x: 20, y: 20 }];
    const label = { left: 0, top: -5, right: 30, bottom: 5 };
    expect(layout.arrow(route, [label])).toEqual({ x: 20, y: 10, angle: Math.PI / 2 });
});

it("重合点和全程被遮挡的路径不在文字上绘制箭头", () => {
    expect(layout.arrow([origin, origin, origin], [])).toBeNull();
    const route = [origin, { x: 10, y: 0 }, { x: 20, y: 0 }, { x: 30, y: 0 }];
    expect(layout.arrow(route, [{ left: 0, top: -5, right: 30, bottom: 5 }])).toBeNull();
});

it("箭头占用下方时名称换到上方，后续名称不会覆盖已用位置", () => {
    const occupied = [{ left: -10, right: 10, top: 20, bottom: 40 }];
    const size = { width: 80, height: 24 };
    expect(layout.placeLabel(origin, size, occupied)).toEqual({ dx: 0, dy: -58 });
    expect(layout.placeLabel(origin, size, occupied)).toEqual({ dx: 56, dy: -12 });
    expect(layout.placeLabel({ x: 300, y: 0 }, size, occupied)).toEqual({ dx: 0, dy: 20 });
});

it("无空位时保留旗帜和箭头，放大腾出空间后恢复名称", () => {
    const size = { width: 80, height: 24 };
    const blocked = [{ left: -100, right: 100, top: -100, bottom: 100 }];
    expect(layout.placeLabel(origin, size, blocked)).toBeNull();
    expect(layout.placeLabel(origin, size, [])).toEqual({ dx: 0, dy: 20 });
});
