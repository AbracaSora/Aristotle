import { describe, expect, it, vi } from "vitest";
import { generatePortrait, readPortrait } from "./portrait";
import type { CourseCall } from "../map/course";

describe("学习画像快照接口", () => {
  it("读取不触发生成，生成重试沿用请求编号", async () => {
    const call = vi.fn(async () => ({portrait:null}));
    const api = call as CourseCall;
    expect(await readPortrait(api)).toEqual({portrait:null});
    await generatePortrait(api, "request-1");
    await generatePortrait(api, "request-1");
    expect(call.mock.calls).toEqual([
      ["/me/learning-portrait"],
      ["/me/learning-portrait", "POST", {request_id:"request-1"}],
      ["/me/learning-portrait", "POST", {request_id:"request-1"}],
    ]);
  });
});
