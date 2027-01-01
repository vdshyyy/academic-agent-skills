# 10 秒端到端可复现 Demo（`examples/quick_demo`）

零外部数据依赖、固定随机种子（`seed=42`），一条命令完整跑通 4 个核心 Skill 的真实代码闭环：

```bash
python examples/quick_demo/run_demo.py
```

## 执行链路与产物（写入 `examples/quick_demo/out/`）

1. **`stat-clean`**（`skills/stat-clean/scripts/make_report.py`）：对注入哨兵值 `-999` 与负载相关缺失的合成脏表执行只读体检 → 输出 `out/clean_profile/数据描述报告.md`；
2. **`stat-test`**（`skills/stat-test/scripts/stat_suite.py compare2`）：对对照组 vs 优化策略执行 Welch $t$ 检验、Cohen's $d$、95% CI、$\text{BF}_{10}$ 与 Mann-Whitney $U$ 动态稳健性复核 → 输出 `out/stat_report.md`；
3. **`plot-editorial`**（`skills/plot-editorial/templates/01_timeseries/t5_decompose_balance_state.py`）：渲染 300 DPI `T5` 四格闭环图并通过 `audit_figure` 自动 QA（`qa_ok=True`）→ 输出 `out/fig_t5_dispatch.png`；
4. **`math-reviewer`**（`skills/math-reviewer/scripts/audit_paper.py`）：将真实计算指标冻结至 `out/frozen_numbers.json`（含 `context_keywords` 上下文窗口约束）并校验 `out/mini_paper.md` → 输出 **`PASS (P0=0)`**。

> 本 Demo 同时接入了仓库的 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)，每次 push 均在 Ubuntu 云端从零真实执行验证。
