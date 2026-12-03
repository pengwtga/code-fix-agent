# 02 · MVP 与四周计划

## 一句话

用 4 周做出一个**单 Agent 的代码修复闭环 + 一套自建评测**,跑出可复现的数字,并写清楚每个设计值多少。

## 评测协议(先定死,再写代码)

```
输入: repo 快照 + problem_statement
Agent: 最多 N 步,允许 read/list/grep/edit/run_test/submit
输出: 一个 unified diff(补丁)
判分: 打补丁 + 打 test_patch → 跑 fail_to_pass & pass_to_pass
     全部通过 = resolved
指标: resolve rate / 平均步数 / 平均 token / 平均成本 / 平均耗时 / 失败分类
```

**不做的事**(第一版):
- 不做多 Agent(协调开销会吃掉收益,而且讲不清)
- 不做全仓库索引/向量检索(先用 grep + 目录树)
- 不做微调
- 不追求高分,追求"每个数字都能解释"

## 任务格式

`data/tasks/*.json`:

```json
{
  "id": "httpx-3442",
  "repo": "encode/httpx",
  "base_commit": "9f1c...",
  "problem_statement": "用户报告的 bug 原文……",
  "test_patch": "diff --git a/tests/... b/tests/...",
  "gold_patch": "diff --git a/httpx/... b/httpx/...",
  "fail_to_pass": ["tests/test_...py::test_..."],
  "pass_to_pass": ["tests/test_...py::test_..."],
  "meta": {"pr": 3442, "merged_at": "2024-12-04"}
}
```

## 四周

### W1 · 评测先行(不写 Agent)

- 选定 2–3 个纯 Python 仓库(候选:`pallets/werkzeug`、`pallets/flask`、`encode/httpx`)
- 跑采集器,拿到候选 PR
- 手工验真 **10 条**(base 上打 test_patch 必须失败,gold 必须通过)
- 产出:`data/tasks/*.json` + `docs/eval-protocol.md`
- **验收**:10 条任务可一键复跑,结果稳定

### W2 · Agent 最小闭环

- 手写循环(不用 LangGraph):`plan → tool call → observe → 再决策`
- 工具:`list_files` / `read_file` / `grep` / `edit_file` / `run_test` / `submit`
- 预算:最多 20 步、单命令 60s、总 token 上限
- **验收**:在 10 条任务上跑出第一版 resolve rate(哪怕只有 20%)

### W3 · 上下文与稳定性

- 仓库地图(目录树 + 文件摘要),替代"把文件全塞进去"
- 测试失败回灌:只回传失败的断言 + 相关栈帧
- 失败恢复:补丁冲突 / 测试超时 / 模型胡改
- **验收**:resolve rate 相对 W2 有可归因提升(附对比表)

### W4 · 消融与输出

- 消融:仓库地图 vs 无、失败回灌 vs 无、20 步 vs 8 步、单文件 vs 多文件
- 写 `README`(架构图 + 结果表 + 一键复现)
- 写技术博客:为什么不用多 Agent / 上下文怎么裁 / 评测怎么防作弊
- **验收**:陌生人按 README 能在 30 分钟内复现你的数字

## 失败分类(必须记)

| 类别 | 含义 |
|---|---|
| `not_found` | 没定位到相关文件 |
| `wrong_fix` | 改了但测试不过 |
| `regression` | 改好了新测试,弄挂了旧测试 |
| `budget` | 步数/时间/token 用尽 |
| `env` | 环境问题(不是 Agent 的错,单独剔除) |

没有失败分类,就没有优化方向。

## 风险

1. **数据难产**:真实 PR 里同时改源码 + 测试的比例不高,可能采不满 30 条 → 先按 10 条做,不够再换仓库。
2. **环境漂移**:老 PR 的依赖装不上 → 只取近 12–18 个月的 PR,锁定依赖版本。
3. **任务太难**:首版 resolve rate 可能低于 20% → 先按 diff 大小排序,从最小的开始。
