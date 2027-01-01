# 10 秒单份数据结构化贯通 Demo（`examples/quick_demo`）

零外部数据依赖、固定随机种子（默认 `seed=42`，支持 `--seed <N>`），一条命令用**同一份数据 + 结构化 JSON 交接**（零重复计算、零写死统计结论），完整跑通 4 个核心 Skill 的真实代码闭环：

```bash
python examples/quick_demo/run_demo.py
# 修改随机种子，可验证清洗、统计 JSON、图表标注与论文冻结数值全部联动更新：
python examples/quick_demo/run_demo.py --seed 2026
```

## 单数据源结构化贯通链路（写入 `examples/quick_demo/out/`）

0. **生成同一份脏数据**：`out/raw_experiment.csv`（注入 `-999` 哨兵值、分类首尾空白分裂、完全重复行、高负载依赖缺失）；
1. **`stat-clean`**（`make_report.py` + `clean_data.py`）：
   - 只读体检输出 `out/clean_profile/数据描述报告.md`（检出 `-999`、空白分裂、重复行与 `拒绝 MCAR`）；
   - 执行可控清洗（`--sentinels -999 --add-missing-flag daily_cost_yuan`）输出净表 `out/cleaned/raw_experiment_cleaned.csv`、`清洗日志.md` 与复检报告；
2. **`stat-test`**（`stat_suite.py compare2 --json-out out/stat_result.json`）：直接读取净表，输出 Markdown 报告 `out/stat_report.md` 与严格结构化 JSON `out/stat_result.json`（含均值、Welch $t$、Cohen's $d$ 及 95% CI、Mann-Whitney $U$ 与动态一致性判定）；
3. **`plot-editorial`**（`editorial_viz.py`）：直接消费净表 + `out/stat_result.json` 绘制 300 DPI 半边云雨对比图 → `out/fig_cost_comparison.png`，并硬断言自动 QA **0 FAIL 且 0 WARN**；
4. **`math-reviewer`**（`audit_paper.py`）：直接从 `out/stat_result.json` 导出 `out/frozen_numbers.json` 与动态一致性的 `out/mini_paper.md`，执行 P0 级数值、正负号、单位与子句上下文强一致性审计 → 输出 **`PASS (P0=0)`**。

> 本 Demo 同时接入仓库的 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)，每次 push 均在 Ubuntu 与 Windows 双平台云端以两组随机种子真跑验证。
