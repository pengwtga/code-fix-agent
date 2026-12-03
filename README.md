# code-fix-agent

一个能修真实 Bug 的代码修复 Agent，以及一套可复现的评测。

目标不是做万能编程助手，而是回答一个问题：**在真实仓库、真实 Issue、隐藏测试的约束下，单 Agent 的修复成功率是多少，失败在哪，哪一类失败可以被工程手段消掉。**

---

## 结果

17 条真实 Issue（werkzeug 16 条 + flask 1 条），隐藏测试判定：

| 指标 | 值 |
|---|---|
| Resolved | **11 / 17 = 64.7%**（95% CI 约 41%–83%） |
| 回归 | **1**（1 条弄坏相邻参数化用例） |
| 平均步数 | 25.2 |
| Token | 4.85M 输入 / 169k 输出 |
| 模型调用 | 429 次 |

失败被分成五类：

| 模式 | 数量 | 含义 | 改进方向 |
|---|---:|---|---|
| `under_specified` | 1 | 隐藏测试考了 Issue 未描述的行为 | 数据侧：覆盖检查 |
| `partial_fix` | 1 | 改对一部分，漏掉边界（`port=0`） | Agent 侧：逐条对照需求 |
| `wrong_fix` | 1 | 改法引入异常 | Agent 侧：提交前自测 |
| `regression` | 1 | 目标用例通过，但弄挂相邻用例 | 回归检查必须保留 |
| `tests_fail` | 2 | 改了但测试仍不过 | 待细分 |

---

## 为什么这个数字可信

不是"跑了几条题"，是每条题都通过了**验真**：

```
base + test_patch          → 测试必须失败（复现了 bug）
base + test_patch + gold   → 测试必须通过（官方修复有效）
```

不满足就丢弃。采集器从 200+ 个 merged PR 里筛出候选，验真后只留下 17 条；被淘汰的包括：

- 测试在修复前就通过（不构成题）
- 只改源码、没改测试（没有裁判）
- 依赖 IPv6 live server，本机跑不起来（环境不合格）

评测时：

- Agent **看不到** `test_patch` 和隐藏测试
- Agent **不能修改** `tests/`
- 提交的补丁与官方修复独立生成，不会泄漏答案
- 额外跑一遍改动测试文件的其余用例，检测回归

---

## 架构

```
GitHub PR ──► 候选采集 ──► 本地验真 ──► task.json（17 条）
                                            │
                                     Agent（最多 28 步）
                                            │
                                      read / grep / edit
                                      run_tests / submit
                                            │
                                       unified diff
                                            │
              base + test_patch + patch ──► pytest ──► resolved?
                                            │
                                     回归检查（基线失败集对比）
```

### 关键设计

1. **隐藏测试后置注入**：Agent 工作区永远只有 base 快照，测试补丁在评测阶段才打上。
2. **行动约束**：第 8 步仍未编辑文件时，强制 `tool_choice=edit_file`。这把 `no_edit` 失败从 1/8 降到 0。
3. **回归检查**：先跑基线拿到"本来就失败"的集合，再对比补丁后的失败集，多出来的才算改坏。
4. **共享环境**：每个仓库一个 venv，用 `PYTHONPATH` 指向不同任务的源码，避免每题装依赖（也曾是最大的时间瓶颈）。
5. **补丁生成**：基于文件快照 diff，自动排除 `tests/` 与临时脚本，只保留源码改动。

---

## 快速开始

```bash
cd code-fix-agent

# 1. 模型 key（不要提交）
echo 'DEEPSEEK_API_KEY=sk-...' > .env

# 2. 共享环境（一个仓库一次）
uv venv work/env-werkzeug --python 3.12
VIRTUAL_ENV=$PWD/work/env-werkzeug uv pip install \
  pytest pytest-xprocess ephemeral-port-reserve markupsafe

# 3. 跑一条任务
python3 tools/run_agent.py data/tasks/werkzeug-3129.json \
  --max-steps 28 --work work/werkzeug-3129 \
  --python work/env-werkzeug/bin/python
```

### 采集与验真

```bash
export GITHUB_TOKEN=ghp_xxx          # 未登录 60 次/小时
python3 tools/collect_candidates.py --repo pallets/werkzeug --limit 10
python3 tools/validate_task.py data/tasks/werkzeug-3129.json \
  --python work/env-werkzeug/bin/python
```

---

## 目录

```
code-fix-agent/
├── docs/
│   ├── 01-concepts.md          # 任务是什么、数据从哪来、测试怎么当裁判
│   ├── 02-mvp.md               # 四周计划与评测协议
│   ├── results-v4.md           # 17 条完整结果
│   ├── resume-bullets.md       # 简历写法（中英）+ 面试讲法
│   └── blog-outline.md         # 技术博客骨架
├── tools/
│   ├── collect_candidates.py   # 从真实 PR 捞候选
│   ├── validate_task.py        # 验真：修复前失败、修复后通过
│   ├── prepare_env.py          # 准备可复用环境
│   └── run_agent.py            # Agent 循环 + 评测
├── data/
│   ├── tasks/                  # 验真通过的任务
│   ├── candidates/             # 候选
│   └── results.jsonl           # 每次运行的逐条结果
└── work/                       # 任务工作区（不进版本库）
```

---

## 限制

- 样本小（17 条），置信区间 47%–91%，只能支撑"能跑通"，不能支撑"稳定 64.7%"
- 只覆盖一个仓库，题目集中在 URL / HTTP / multipart
- 一条题（3215）没有原始 Issue，问题描述是人工改写的
- 一条题（2882）欠定义，严格口径应单列
- 每个配置只跑一次，没有方差
- 只统计 token，没有延迟与美元成本

这些限制写在这里，也写在简历材料的注意事项里——**先于面试官发现自己的问题，比被问出来强。**

---

## 下一步

1. 扩到 20–30 条（flask / httpx）
2. 任务构建阶段自动做"Issue 覆盖检查"
3. v4：仓库地图 + 需求清单，同题配对对比 v3 vs v4
4. 记录延迟与成本
