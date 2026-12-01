# 交互原型入口

| 要检查的交互 | 入口与观察方法 |
|---|---|
| 当前 408 课程地图 | 运行前端后进入“学习地图”，逐层选择科目、章节、知识点。在详情查看直接前驱、预设完成和最终小测状态。[课程流程及启动入口](../../../README.md) |
| 地图视觉设计 | [地形地图 HTML 原型](../../../code/frontend/public/knowledge-map-prototype.html)可从本地浏览器打开。学生身份与课程进度需要在应用内检查。 |
| 旧版“栈”诊断交互 | [录屏及章节说明](../../media/README.md)展示理解诊断、应用任务、阅读与复测。该录屏对应早期诊断路径。 |
| 验证新版解锁行为 | [浏览器用例](../../../code/frontend/tests/e2e/course-progress.spec.ts)用同一学生先全错再订正，检查两个节点和最终小测反馈。 |

页面与 API 的业务边界见[架构](../architecture.md)和[用户故事](../../requirements/user_stories.md)。
