# 学习规则的单元测试用例

## 新版小测按知识点配题

| 编号 | 操作 | 预期 |
|---|---|---|
| U13 | 依次设总数为 5、6、7、8、9、10、11。记忆 1、理解 1、应用 2，其余分配给分析 | 仅 6 至 10 通过，四维数量原样保留 |
| U14 | 缺少维度、含负数、布尔值或全部为零。再试 0、2、2、2 | 前四组拒绝，最后一组通过，可按知识点不考某个维度 |
| U15 | 新版卷带有较低的旧及格线，答错一题 | 仍判未通过，不能拼接多份试卷取得掌握 |

[蓝图校验与判分](../integration/curriculum/test_adaptive_final.py)直接测试模型方法，并用接口检查服务端按已发布蓝图出卷。测试路径沿用课程发布模块。可运行 `uv run pytest -q tests/integration/curriculum/test_adaptive_final.py`。

## 通用请求参数

U01–U12 只验证通用参数。新版实际题量和掌握规则见上表。测试对象是最终小测创建请求 `CreateTest.rules` 所用的 `Rules` 模型。每个用例从独立对象开始。题量字段要求严格整数，允许 1 至 20 题，含端点。测试同时覆盖相邻越界值、典型值和容易被隐式转换的类型。

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
|---|---|---|---|---|---|---|
| U01 | 最少题量 | 及格线 0.8 | 构造规则，读取题量 | 1 | 返回整数 1 | 高 |
| U02 | 典型题量 | 同 U01 | 构造并读取 | 10 | 返回整数 10 | 中 |
| U03 | 最多题量 | 同 U01 | 构造并读取 | 20 | 返回整数 20 | 高 |
| U04 | 低于下界一题 | 同 U01 | 构造规则 | 0 | 抛出 ValidationError | 高 |
| U05 | 超过上界一题 | 同 U01 | 构造规则 | 21 | 抛出 ValidationError | 高 |
| U06 | 负题量 | 同 U01 | 构造规则 | -1 | 抛出 ValidationError | 中 |
| U07 | 布尔值 | 同 U01 | 构造规则 | true | 抛出 ValidationError | 高 |
| U08 | 数字字符串 | 同 U01 | 构造规则 | "3" | 抛出 ValidationError | 中 |
| U09 | 小数题量 | 同 U01 | 构造规则 | 2.5 | 抛出 ValidationError | 中 |
| U10 | 及格线下界 | 题量为 3 | 构造规则，读取比例 | 0 | 接受 0 | 高 |
| U11 | 常用及格线 | 题量为 3 | 构造并读取 | 0.8 | 返回 0.8 | 高 |
| U12 | 及格线上界 | 题量为 3 | 构造并读取 | 1 | 接受 1 | 高 |

执行 `uv run pytest -q tests/unit/test_final_test_rules.py`。U01–U03、U04–U09、U10–U12 分别对应[测试代码](test_final_test_rules.py)中的三个参数化函数。这里验证出卷配置，实际判卷和学习状态由[集成及浏览器用例](../integration/test_cases.md)覆盖。

## 诊断证据与点内选题

下列用例按学习规则组织。运行 `uv run pytest -q tests/unit/test_policy.py` 可逐项核对。[规则测试代码](test_policy.py)

| 编号 | 输入与操作 | 可观察的预期结果 | 对应测试函数 |
|---|---|---|---|
| D01 | 同一道题先错后对，第二次来自修订版，另有两道不同题答对。计算诊断状态。 | 有效证据 3 题，正确率 2/3，状态为 `needs_review`。 | `test_first_wrong_answer_cannot_be_erased_by_repetition_or_question_revision` |
| D02 | 在窗口起点前一秒、恰好窗口起点、未来一秒和窗口内各放一条作答。 | 只有起点和窗口内的两题计入，状态为 `insufficient`。 | `test_window_boundary_and_future_records` |
| R01 | 同一知识点有两道未做题、两道已做题，其中一道刚重做过。请求本点三道练习题。 | 先取两道未做题，第三道取最近一次作答时间较早的题。 | `test_practice_sorts_unseen_then_oldest_using_each_questions_latest_attempt` |
