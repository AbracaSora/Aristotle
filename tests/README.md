# Aristotle 测试

[地图自主选点](../code/frontend/tests/e2e/map-journey.spec.ts)覆盖完成后不派题、主动复习及按需查看画像。[接口回归](integration/test_design_flow.py)覆盖撤销旧路由、必传目标及历史记录隔离。

[在 IDE 一键运行与查看 HTML 测试报告](run_checks.md)

在 GitHub 打开 **Code → tests** 即可浏览测试用例文档和后端测试代码。查看某次提交实际执行的检查，打开 [Actions](https://github.com/AbracaSora/Aristotle/actions)，按提交号找到对应运行。已复现的缺陷及修复记录放在 [Issues](https://github.com/AbracaSora/Aristotle/issues)。

## 测试用例与记录

| 想核对什么 | 从哪里看 |
|---|---|
| 如何用等价类和边界值设计单元用例 | [最终小测参数用例 U01–U12](unit/test_cases.md) 与 [三个参数化测试函数](unit/test_final_test_rules.py)。12 行对应两个字段的 12 组输入。 |
| 如何验证接口和学生操作流程 | [集成示例 I01–I05、浏览器场景 E01–E03](integration/test_cases.md)。每项列出前置条件、输入、预期及对应脚本。 |
| 一次修复如何证明有效 | [质量报告](../docs/software/code_quality.md)列出复现与修复后的表现。[评审记录](../docs/software/code_review.md)中 SM-39 至 SM-43 对应跨章先修、课程练习、诊断复测与推荐。 |
| 外组学生实际使用后的反馈 | [跨组互测任务和记录表](Aristotle_agent_demo_user_test.md)。现场观察、参与者反馈及复测证据待外组填写。 |

[诊断与组卷的边界用例 D01–R01](unit/test_cases.md#诊断证据与点内选题) · [智能体运行时护栏 A01–A06](integration/test_cases.md#智能体运行时护栏)

## 从学习行为找到断言

| 业务问题 | 自动化证据 |
|---|---|
| 同一题重复作答能否增加独立证据？三题、十四天和正确率如何影响诊断？ | [规则单测](unit/test_policy.py)。其中 80% 的断言对应诊断状态 `provisional`。 |
| 后继何时解锁？何时显示课程“已掌握”？ | [先修与进度测试](integration/curriculum/test_progress.py)核对首次达标与多前驱判定。[不回退测试](integration/curriculum/test_earned_progress.py)覆盖小测通过、整卷提交、历史订正及换版。[学生端浏览器测试](../code/frontend/tests/e2e/course-progress.spec.ts)从三题全错走到订正解锁，再到最终小测通过。 |
| 跨章先修会否让诊断失败？第三轮会不会把旧题算成新题？ | [资源集成测试](integration/test_resource_seed.py)遍历四科 24 章，再以“栈”的理解和应用题核对各轮新题数和重复提示。 |
| 做完前六题，第七题会不会被漏掉？ | [点内选题集成测试](integration/test_design_flow.py)中的 `test_practice_and_replacement_rank_by_student_history_across_diagnostic_rounds` 核对推荐顺序、换题排除和学生间隔离。 |
| 学生能否在浏览器完成诊断、查到授权资料的原页？ | [诊断流程](../code/frontend/tests/e2e/learning-flow.spec.ts)和 [PDF 资料流程](../code/frontend/tests/e2e/material-source.spec.ts)。浏览器测试使用独立临时库和受控模型响应。 |

| 维护者和管理员的操作 | 自动化证据 |
|---|---|
| 逐题核验理由和确认状态是否互相隔离？课程包被拒绝后能否原地修订？ | [候选审核](../code/frontend/tests/e2e/content-review.spec.ts)使用真实发布接口。[课程发布页面](../code/frontend/tests/e2e/course-publication.spec.ts)覆盖真实拒绝与受控成功响应，实际持久化和版本校验见下表的课程发布测试。 |
| 试卷超过 20 份时能否翻页并保留所选试卷？ | [历史试卷](../code/frontend/tests/e2e/paper-history.spec.ts)提供 21 份受控记录，依次查看两页的试卷详情。 |
| 管理员能否看见实际请求数和保存后的生效限制？ | [模型设置页面](../code/frontend/tests/e2e/model-settings.spec.ts)提供受控调用记录，并通过真实接口保存超时。[管理员接口](integration/test_admin_model_limits.py)核对环境配置、已保存的限制与禁用状态。 |
| 恢复旧备份会不会让已删除的个人资料重新出现？ | [删除日志回归](integration/test_deletion_journal.py)覆盖授权、重复删除、日志异常及跨页重放。[PostgreSQL 恢复演练](../scripts/rehearse_postgres_restore.py)删除源库后从旧备份恢复，核对资料删除和五张表的行摘要。 |

### 课程接口测试按业务查找

| 被测行为 | 可执行脚本 |
|---|---|
| 前驱最近作答、订正解锁、重锁、练习恢复及学生隔离 | [学生进度](integration/curriculum/test_progress.py) |
| 课程发布校验、题目版本变更、历史保留及公开字段 | [课程发布](integration/curriculum/test_publication.py) |
| 开卷权限、幂等交卷、答案校验、成绩与反馈 | [最终小测](integration/curriculum/test_final_tests.py) |
| 异步出卷、评语领取、超时恢复与迟到响应 | [小测后台任务](integration/curriculum/test_final_test_jobs.py) |

四组测试共用[自编课程和模拟模型](integration/curriculum/conftest.py)及[学生操作请求](integration/curriculum/helpers.py)。例如从仓库根目录运行 `uv run pytest -q tests/integration/curriculum/test_progress.py -k latest_answers`，即可单独复验 I03。

## 如何运行

在仓库根目录执行下列命令。pytest 会按参数展开用例，一个测试函数可以产生多项结果。

| 命令 | 实际执行范围 |
|---|---|
| `uv run pytest --collect-only -q` | 列出 Python 用例及参数，供核对收集范围。 |
| `uv run pytest -q tests/unit` | 诊断和点内选题规则、出卷参数、质量护栏等单元测试。 |
| `uv run pytest -q tests/integration` | 课程、账号、资料、模型适配、迁移和部署等集成测试。默认使用临时 SQLite；PostgreSQL 验证使用独立测试库。 |
| `npm --prefix code/frontend test` | 前端类型检查及 [Vitest](../code/frontend/src/__tests__) 状态、流程和布局测试。 |
| `npm --prefix code/frontend run test:e2e` | [Playwright](../code/frontend/tests/e2e) 启动前后端并操作浏览器。需要可用的浏览器及本机端口。 |

[后端 CI](../.github/workflows/backend.yml) 在严格护栏中跑 Python 套件，再用 PostgreSQL 单独跑集成测试，两次运行有重合。[前端 CI](../.github/workflows/frontend.yml) 运行 Vitest 和构建。Playwright 场景另行执行。

## 参考资料

- 课程给出了用例表字段，要求至少 10 个用例，涵盖等价类、边界值和场景法，并指定单元与集成测试目录。[测试用例与第 11 周检查要求](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part4test.md#L622-L651)
- HealthAssistant 按模块列出输入、预期及交互断言。A01–A06 沿用这种写法，检查模型调用次数、任务结果及学生状态。[课程示例用例文档](https://github.com/bettermorn/AIAgent/blob/main/code/IndustryAgent/HealthAssistant/HealthAssistant-测试用例.md)
- 课程仓库模板给出了单元测试、集成测试和用户测试材料的目录位置。[仓库结构模板](https://github.com/bettermorn/IntelligentSWEPractice/blob/b6aa86e6e9ac4c414bd84302e6ee0fdff2af07a2/courseware/pages/part5deploy.md#L2097-L2126)
- 查看一次自动检查的触发提交、任务和各步骤输出，可参照 [GitHub Actions 运行记录说明](https://docs.github.com/en/actions/how-tos/monitor-workflows/view-workflow-run-history)。
- TCMRxAgent 的运行时护栏依次检查输入、候选和生成结果。Aristotle 在资料外发前检查授权，标注候选进入人工审核，生成解释返回前检查证据标志和引用。[参考代码](https://github.com/bettermorn/TCMRxAgent/blob/main/agent/tcmagent/core/guardrails.py) · [本项目模型任务](../code/backend/aristotle_backend/model_jobs.py)
