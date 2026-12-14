import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {describe, expect, it} from "vitest";

interface Rect {x:number; y:number; width:number; height:number}
interface Item {id:string; x:number; y:number; metrics:{width:number; height:number}}
interface Flag extends Item {scale:number; label:Rect|null; touch:Rect}
const scope: {MapNodeLayout?: {
  layout:(items:Item[], view:{width:number;height:number;zoom:number}) => Flag[];
  hit:(nodes:Flag[], x:number,y:number) => string|null;
}} = {};
runInNewContext(readFileSync(new URL("../../public/map-node-layout.js", import.meta.url), "utf8"), scope);
const api = scope.MapNodeLayout!;
const item = (id:string, x:number, y:number):Item => ({id,x,y,metrics:{width:114,height:30}});
const view = {width:352,height:480,zoom:.24};

describe("窄屏地图标注与触达", () => {
  it("稀疏短标签达到12px，并以最小44px范围接收旗帜点击", () => {
    const [flag] = api.layout([item("root",180,160)], view);
    expect(flag.scale * 16).toBe(12);
    expect(flag.touch.width).toBeGreaterThanOrEqual(44);
    expect(flag.touch.height).toBeGreaterThanOrEqual(44);
    expect(api.hit([flag],flag.x,flag.y)).toBe("root");
    expect(api.hit([flag],flag.label!.x+2,flag.label!.y+2)).toBe("root");
  });
  it("边缘标签保持完整，点击内移后的实际标签仍找到原节点", () => {
    const flags = api.layout([item("edge",10,475)],view);
    const box = flags[0].label!;
    expect(box).not.toBeNull();
    expect(box.x).toBeGreaterThanOrEqual(6);
    expect(box.y).toBeGreaterThanOrEqual(6);
    expect(box.x+box.width).toBeLessThanOrEqual(view.width-6);
    expect(box.y+box.height).toBeLessThanOrEqual(view.height-6);
    expect(api.hit(flags,box.x+box.width/2,box.y+box.height/2)).toBe("edge");
  });
  it("密集节点不强行放大或盖住标签，重叠触区不任意选第一个", () => {
    const flags = api.layout([item("a",150,150),item("b",162,150)],view);
    expect(flags.every(flag => flag.scale<.75 && flag.label===null)).toBe(true);
    expect(api.hit(flags,156,150)).toBeNull();
  });
  it("缩放拉开节点后重新显示清晰标签并恢复独立点击", () => {
    const flags = api.layout([item("a",70,150),item("b",280,150)], {...view,zoom:.9});
    expect(flags.every(flag => flag.label!==null)).toBe(true);
    expect(api.hit(flags,70,150)).toBe("a");
    expect(api.hit(flags,280,150)).toBe("b");
  });
});
