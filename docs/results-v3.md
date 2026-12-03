# 结果 v3 · 2026-12-03

## 协议

- 仓库：`pallets/werkzeug`
- 题目：9 条候选，8 条通过验真（修复前失败、官方修复后通过）
- Agent 可见：base 快照 + issue 正文；**不可见** `test_patch` 与隐藏测试；禁止修改 `tests/`
- 工具：`list_files / read_file / grep / edit_file / write_file / run_tests / submit`
- 预算：最多 28 步，单次测试 180s
- 机制（v3）：**第 8 步仍未编辑时，强制 `tool_choice=edit_file`**
- 判定：Agent 补丁 + `test_patch` → `FAIL_TO_PASS` 全过 **且** 无新增回归
- 模型：`deepseek-flash`，temperature 0

## 结果

| 任务 | issue | 隐藏用例 | 结果 | 步数 | 输入 tokens |
|---|---|---:|---|---:|---:|
| werkzeug-3129 | #3127 | 1 | ✅ | 28 | 270,895 |
| werkzeug-2986 | #2985 | 1 | ✅ | 28 | 410,460 |
| werkzeug-2718 | #2717 | 1 | ✅ | 14 | 91,967 |
| werkzeug-2753 | #2751 | 1 | ✅ | 19 | 159,142 |
| werkzeug-2763 | #2761 | 18 | ✅ | 25 | 201,462 |
| werkzeug-2860 | #2834 | 1 | ✅ | 28 | 378,170 |
| werkzeug-2882 | #2881 | 3 | ❌ | 28 | 385,800 |
| werkzeug-3215 | 无（人工改写） | 1 | ✅ | 28 | 245,264 |

**7 / 8 = 87.5%**，95% CI 约 **53%–98%**；平均 **24.8 步**；总输入 **2.14M** tokens、输出 **70k**、**198** 次调用；**回归 0**。

## 两个失败模式

| 模式 | 任务 | 说明 |
|---|---|---|
| `under_specified` | werkzeug-2882 | issue 只提了 `no-transform` / `min-fresh` / 类型 stub，隐藏测试还覆盖了 `must_understand` —— Agent 没有渠道知道 |
| `no_edit`（已修） | werkzeug-3215 | v2 中 25 步只读不写；v3 强制编辑后 resolved |

## 机制对比（同一批题）

| 版本 | 机制 | 结果 |
|---|---|---|
| v1 | 第 5/12 步口头提醒 | 7/8 |
| v2 | 加回归检查 + token 统计 | 6/8（3215 退化为 no_edit） |
| v3 | 第 8 步强制 `edit_file` | 7/8，回归 0 |

v2→v3 的差异只有一条题，说明**行动约束**能救回"只读不写"，但对"部分修复"无效。

## 限制（写进简历前必须知道）

- n=8，置信区间 53%–98%，只能支撑"能跑通"，不能支撑"稳定 87%"
- 只覆盖 werkzeug 一个仓库，题目集中在 URL / HTTP / multipart
- `3215` 没有原始 issue，问题描述是人工改写的，难度可能偏低
- `2882` 欠定义，应在最终指标中单列或剔除
- 没有统计延迟与美元成本（只有 token）
- 每个配置只跑一次，没有方差
- 强制编辑是硬约束，理论上可能逼出无效编辑（本次未出现）

## 复现

```bash
# 环境：共享依赖目录，PYTHONPATH 指向各任务源码
python3 tools/run_agent.py data/tasks/werkzeug-3129.json \
  --max-steps 28 --work work/werkzeug-3129 \
  --python work/werkzeug-2718/.venv/bin/python
```

## 下一步

1. 扩到 20–30 条（flask / httpx，网络恢复后）
2. 任务构建阶段加"issue 覆盖检查"，自动剔除/标注欠定义题
3. 记录延迟与成本
4. v4：仓库地图 + 失败回灌，做同题配对对比
