# 结果 v5 · 2026-12-03

17 条真实 Issue（werkzeug 16 条 + flask 1 条），v3 机制（第 8 步强制编辑、28 步、回归检查）。

## 结果

| 任务 | issue | 用例 | 结果 | 步数 |
|---|---|---:|---|---:|
| werkzeug-2718 | 2717 | 1 | ✅ | 14 |
| werkzeug-3136 | 3121 | 1 | ✅ | 18 |
| werkzeug-2753 | 2751 | 1 | ✅ | 19 |
| werkzeug-2763 | 2761 | 18 | ✅ | 25 |
| werkzeug-3129 | 3127 | 1 | ✅ | 28 |
| werkzeug-2986 | 2985 | 1 | ✅ | 28 |
| werkzeug-2860 | 2834 | 1 | ✅ | 28 |
| werkzeug-3215 | 无（改写） | 1 | ✅ | 28 |
| werkzeug-3148 | 3142 | 2 | ✅ | 28 |
| werkzeug-3147 | 3146 | 1 | ✅ | 28 |
| flask-6096 | 无（改写） | 1 | ✅ | 28 |
| werkzeug-3218 | 3189 | 4 | ❌ | 19 |
| werkzeug-3110 | 3108 | 1 | ❌ | 26 |
| werkzeug-2882 | 2881 | 3 | ❌ | 28 |
| werkzeug-3109 | 3105 | 1 | ❌ | 28 |
| werkzeug-2559 | 2558 | 1 | ❌ | 28 |
| werkzeug-2338 | 1972 | 5 | ❌ | 28 |

**11 / 17 = 64.7%**，95% CI 约 **41%–83%**；平均 **25.2 步**；**4.85M** 输入 / **169k** 输出 tokens、**429** 次调用；**回归 1**。

## 失败分类

| 模式 | 任务 | 具体 |
|---|---|---|
| `under_specified` | 2882 | 隐藏测试覆盖 Issue 未提的 `must_understand` |
| `partial_fix` | 3218 | 修了用户名/密码，漏 `port=0` |
| `wrong_fix` | 3110 | 改动引入异常 |
| `regression` | 2338 | 目标用例通过，但弄挂 `test_append_slash_redirect` 的另一个参数化用例 |
| `tests_fail`（未细分） | 3109 / 2559 | 改了但测试仍不过 |

## 和 12 条版本对比

12 条时是 9/12 = 75%。扩到 17 条后掉到 64.7%——新加的题更难（老版本代码、multipart、WSGI），说明 12 条的 75% 偏乐观。**这正是扩数据集的意义：小样本会高估。**

## 限制

- 17 条仍小，CI 41–83
- 两个仓库，但 16/17 是 werkzeug
- 每配置单次运行，无方差
- 只有 token，没有延迟/美元成本
- 2338 的回归说明"改好目标、弄坏相邻"是真实风险，回归检查必须保留

## 复现

```bash
python3 tools/run_agent.py data/tasks/werkzeug-3129.json \
  --max-steps 28 --work work/werkzeug-3129 \
  --python work/werkzeug-2718/.venv/bin/python
```
