# 结果 v1 · 2026-12-02

## 协议

- 代码库：`pallets/werkzeug`（8 条）、`pallets/flask`（1 条，环境未跑通，未计入）
- 每题：base 快照 + issue 正文；Agent 不可见隐藏测试，不可改 `tests/`
- 判定：Agent 补丁 + `test_patch` → 跑 `FAIL_TO_PASS`，全过才算 resolved
- 预算：最多 22–25 步，单测 180s
- 模型：`deepseek-flash`，temperature 0

## 结果

| 任务 | Bug | 结果 | 步数 | 备注 |
|---|---|---|---|---|
| werkzeug-3129 | `WWW-Authenticate` 尾部空格 | ✅ | 18 | |
| werkzeug-2986 | `str(request.headers)` 为空 | ✅ | 20 | |
| werkzeug-2718 | Basic Auth base64 padding | ✅ | 16 | |
| werkzeug-2753 | qvalue 解析 | ✅ | 22 | |
| werkzeug-2763 | multipart 换行解析 | ✅ | 22 | 18 个参数化用例全过 |
| werkzeug-2860 | 重复斜杠重定向 | ✅ | 25 | 首次 22 步未编辑，加 nudge 后通过 |
| werkzeug-3215 | `Map.build()` 总是绝对 URL | ✅ | 25 | 首次未编辑，加 nudge 后通过 |
| werkzeug-2882 | CacheControl 指令 | ❌ | 20 | 部分修复：改了 2/3，漏 `must_understand` |

**7 / 8 = 87.5%**，95% 置信区间约 **53%–98%**（样本太小，不能当稳定结论）。
平均步数 **21**。

## 关键观察

1. **三条首次失败的共同原因不是"改错"，是"没改"**：22 步全在读文件，补丁为空。
   在第 5、12 步注入"你还没编辑过任何文件"的提醒后，其中 2 条直接通过。
   → 对 harness 来说，**步数预算和行动激励比模型能力更先成为瓶颈**。
2. **唯一真失败是部分修复**：`2882` 正确改了 `no_transform` 和 `min_fresh`，但没加 `must_understand`。
   属于"只修了看得见的两条，没覆盖第三条需求"。
3. 成功的补丁普遍比官方修复更大（模型倾向重构），但隐藏测试仍通过。

## 限制（写进简历前必须知道）

- n=8，置信区间极宽（53%–98%），只能说明"能跑通"，不能说明"稳定 87%"
- 只验了 `FAIL_TO_PASS`，**没验 `PASS_TO_PASS`**（回归未检查）
- 没有 token / 成本 / 延迟统计
- 只有单次运行，没有方差
- 只覆盖 werkzeug 一个仓库，题目偏 URL/routing/http 解析
- flask 任务因 `pytest<9` 装不上（PyPI 不可用）被排除
- 3215 无关联 issue，问题描述是人工改写的，难度可能偏低

## 复现

```bash
# 任务已验真，环境用共享依赖目录
python3 tools/run_agent.py data/tasks/werkzeug-3129.json \
  --max-steps 22 --work work/werkzeug-3129 \
  --python work/werkzeug-2718/.venv/bin/python
```

## 下一步

1. 补 `PASS_TO_PASS`：跑改动测试文件的其余用例，检测"改坏"
2. 记录 token / 成本 / 延迟
3. 补 flask 与 httpx 任务（恢复网络后）
4. v2：仓库地图 + 失败回灌，做配对对比（同一批题，v1 vs v2）
