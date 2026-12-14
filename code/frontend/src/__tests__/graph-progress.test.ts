import {describe, expect, it} from "vitest";
import {courseStates, graphCompletedState, flagColor, graphPointState, type GraphProgress} from "../features/map/course";

const root: GraphProgress = {
  total:3, completed:0, latest_correct_count:0, required_correct_count:2,
  prerequisite_qualified:false, unlocked:true, unmet_prerequisite_ids:[],
};

describe("图谱进度使用服务端资格", () => {
  it("初始无作答的根节点可学，缺失进度时不擅自解锁", () => {
    expect(graphPointState(root)).toBe(courseStates.available);
    expect(graphPointState()).toBe(courseStates.locked);
  });
  it("即便本点全部答对，也以服务端 unlocked 决定先修锁定", () => {
    expect(graphPointState({...root, completed:3, latest_correct_count:3, unlocked:false,
      unmet_prerequisite_ids:["prerequisite"]})).toBe(courseStates.locked);
  });
  it("部分完成和全部完成有错分别显示练习中与已完成", () => {
    expect(graphPointState({...root, completed:1})).toBe(courseStates.learning);
    expect(graphPointState({...root, completed:3, latest_correct_count:1})).toBe(graphCompletedState);
    expect(graphCompletedState.label).toBe("本点题目已完成");
  });
  it("旗帜区分未作答、部分完成、做完有错和全对", () => {
    expect(flagColor(0,3,0)).toBe("#fff9eb");
    expect(flagColor(2,3,2)).toBe("#e5bb68");
    expect(flagColor(3,3,2)).toBe("#8caabd");
    expect(flagColor(3,3,3)).toBe("#40876c");
  });
});
