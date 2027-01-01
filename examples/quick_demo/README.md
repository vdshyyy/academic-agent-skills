# 端到端全链路可复现 Demo（`examples/quick_demo`）

零外部数据依赖、固定随机种子（默认 `seed=42`，支持 `--seed <N>`），一条命令用**同一份数据 + 结构化 JSON 交接**（零重复计算、零写死统计结论），完整跑通 **6 大核心 Skill**（含真实原生 OMML Word `.docx` 与 `.pptx` 成品生成及审计）：

```bash
# 基础 4 阶段（仅需 Python 科学栈；若已安装 office-word/node_modules 与 python-pptx 则自动跑满 6 阶段）
python examples/quick_demo/run_demo.py

# 强制校验全部 6 阶段（含真实 Word OMML .docx + PPTX 成品，CI 默认启用）
python examples/quick_demo/run_demo.py --require-office

# 切换随机种子验证清洗 → 统计 JSON → 绘图 → Word/PPT → 审计全链路联动更新
python examples/quick_demo/run_demo.py --seed 2026 --require-office
```

## 单数据源结构化贯通链路（写入 `examples/quick_demo/out/`）

0. **生成同一份脏数据**：`out/raw_experiment.csv`（注入 `-999` 哨兵值、分类首尾空白分裂、完全重复行、高负载依赖缺失）；
1. **`stat-clean`**（`make_report.py` + `clean_data.py --sentinels -999 --drop-duplicates --add-missing-flag daily_cost_yuan`）：体检 + 可控清洗 → 输出净表 `out/cleaned/raw_experiment_cleaned.csv`、`清洗日志.md` 与复检报告；
2. **`stat-test`**（`stat_suite.py compare2 --json-out out/stat_result.json`）：直接读取净表，输出 Markdown 报告与严格结构化 JSON `out/stat_result.json`；
3. **`viz-shared/plot_cli.py`**（`raincloud --stats out/stat_result.json --strict-qa`）：零改模板源码，直接消费净表 + `stat_result.json` 生成 300 DPI 半边云雨图 → `out/fig_cost_comparison.png`（硬断言 `QA: PASS`，0 FAIL / 0 WARN）；
4. **`math-reviewer`**（`audit_paper.py`）：直读 `stat_result.json` 导出 `out/frozen_numbers.json` 与 `out/mini_paper.md`，执行 P0 级数值、正负号、防倍乘单位、子句上下文与跨处冲突审计；
5. **`office-word`**（`new_doc.js`）：生成含**原生 Word OMML 公式**、标准三线表与嵌入 300 DPI 图的真实 `out/demo_paper.docx`，再由 `audit_paper.py` 直接对 `.docx` 复核（OMML > 0、0 公式源码泄露、4/4 冻结数值通过）；
6. **`office-ppt-free`**（`pptx_build.py`）：生成嵌入同一组统计指标与图表的真实 3 页 `out/demo_slides.pptx`，由 `python-pptx` 验证页数、文字与嵌入图片完整可读。
