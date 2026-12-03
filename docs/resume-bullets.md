# 简历写法 · code-fix-agent

> 原则：**能讲清 + 有数字 + 有边界**。这个项目你亲手做过，所以每条都要能撑住追问。

## 中文（推荐 2–3 条，放项目经历第一位）

- **从 0 搭建代码修复 Agent 与评测流水线**：从 200+ 个 merged PR 中采集、验真 17 条真实 Issue（隐藏测试判定，修复前必失败、官方修复后必通过）；单 Agent 解决 **11/17 = 64.7%**（95% CI 41–83%），**回归 1**，平均 25 步。
- **定位并消除"只读不写"失败模式**：Agent 第 8 步仍未编辑时强制 `edit_file`，该模式从 1/8 降到 0；建立失败分类（欠定义 / 部分修复 / 错误修复 / 回归），把数据问题与 Agent 问题分开。
- **评测工程化**：共享 venv + `PYTHONPATH` 复用环境，避免每题重复装依赖；补丁基于文件快照 diff 生成，自动排除测试文件与临时脚本；隐藏测试仅在评测阶段注入，杜绝泄题。

## English

- Built a code-fixing agent with a reproducible benchmark: **12 real GitHub issues** harvested and validated (tests must fail before the fix and pass after); resolved **11/17 (64.7%, 95% CI 41–83%)** with **zero regressions** in 24 steps on average.
- Diagnosed and removed the "no-edit" failure mode with a forced-edit constraint at step 8; categorized remaining failures into **under-specified / partial-fix / wrong-fix** to separate data problems from agent problems.
- Engineered the harness: shared venv + `PYTHONPATH` per repo, snapshot-based patch generation, and hidden-test injection at evaluation time.

## 60 秒口述

> 这是一个代码修复 Agent 和它的评测。数据不是造的，是从 werkzeug 的真实 bug-fix PR 里挖的：每条题都要通过验真——把测试补丁打到修复前的代码上，必须失败；再打官方修复，必须通过。200+ 个 PR 最后留下 17 条。
>
> Agent 只看得到 Issue 和代码库，看不到隐藏测试，也不能改测试。它自己读文件、改代码、跑测试，最多 28 步。
>
> 结果是 11/17 解决，回归 1。但我觉得更有价值的是失败分类：一条是题目本身欠定义，隐藏测试考了 Issue 没提的行为；一条是漏了 `port=0` 的边界；一条是改法引入了异常。这三类失败对应三种不同的修法——数据清洗、需求覆盖、提交前自测。
>
> 中间最大的工程发现是：Agent 失败的一半不是"不会改"，而是"只读不写"。我在第 8 步强制它编辑，这类失败就没了。

## 15 个必背追问

| 追问 | 回答要点 |
|---|---|
| 为什么只有 17 条？ | 验真成本高；17 条够做工程验证，不够做排行榜。CI 41–83 我认。 |
| 64.7% 可信吗？ | 单次不可信；我报 CI 和逐条结果，且同题配对对比才下结论。 |
| 怎么防泄题？ | 隐藏测试评测时才注入；Agent 不能改 `tests/`；补丁独立生成。 |
| 为什么不用多 Agent？ | 协调开销会吃掉收益，而且 17 条上单 Agent 已够；先用数据证明再上。 |
| 强制编辑会不会乱改？ | 会逼出无效编辑，但补丁要过测试；本次 17 条没有因强制编辑产生回归。 |
| 为什么选 werkzeug？ | 纯 Python、依赖轻、测试快、Issue 规范；换仓库要换环境配方。 |
| 和 Claude Code 有什么区别？ | 它是产品，我是可复现的实验装置：数据验真、隐藏测试、失败分类。 |
| 成本多少？ | 17 条约 3M 输入 token；单条几美分级别（按模型定价换算）。 |
| 扩到 100 条预期多少？ | 不知道；但可以按仓库/题型分层报告，而不是一个总数。 |
| 最难的一条？ | 2882，因为隐藏测试覆盖了 Issue 未提的行为——这条我标了欠定义。 |
| 你的指标怎么定义？ | resolved = FAIL_TO_PASS 全过 且 无新增回归；逐条等权。 |
| 基线是什么？ | 单次无工具直接回答；以及 v3 自身（配对对比）。 |
| 环境怎么保证一致？ | base commit + 共享 venv + 锁 pytest 版本；记录 Python/pytest 版本。 |
| 为什么第 8 步？ | 观察到的分水岭：大多数成功任务在前 8 步内已开始编辑；再晚基本是无效探索。 |
| 这个项目能用到生产吗？ | 不能，它是评测装置；生产要接真实仓库、权限、审计，是另一层工作。 |

## 不能说的话

- ❌ "成功率 64.7%"（不带 CI、不说样本量）
- ❌ "生产可用" / "SOTA"
- ❌ "解决了代码修复问题"
- ❌ 把 17 条说成"大规模评测"

## 如果面试官要看代码

给这三个文件就够，按顺序：

1. `tools/validate_task.py` —— 验真（最能证明你懂评测）
2. `tools/run_agent.py` —— 循环、工具、补丁、回归检查
3. `docs/results-v4.md` —— 结果与失败分类

代码量不大（约 1,000 行），但每一行你都能讲清为什么。
