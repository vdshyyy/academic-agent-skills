---
name: stat-test
description: 科研统计推断全流程（stat_suite.py 10 大子命令：compare2/paired/anova/rm-anova/corr/crosstab/regress/logistic/ts-diag/power）：前提诊断、Welch/GG/HC3/同时 CI、ADF+KPSS+Ljung-Box 时序诊断、有符号效应量与 OR 95% CI、退化边界保护、SHA-256 JSON 交接与规范论文汇报。Invoke when 做假设检验、两组/配对/多组/重复测量对比、相关、卡方/Fisher、线性/Logistic回归、时间序列平稳性/白噪声诊断或功效分析。Do NOT use for 预测模型比较（stat-ml）、问卷量表（stat-survey）、研究设计核对（stat-research）、脏表清洗（stat-clean）、诊断绘图（plot-sci）或数模全流程（math-modeler）。
license: MIT (adapted from K-Dense-AI/scientific-agent-skills for Python 3.10+ & Chinese academic workflow)
---

# stat-test — 规范统计推断、假设诊断与论文级汇报

> **上下游边界**：拿到原始脏表先走 `stat-clean`（体检 + 可控清洗）；**本技能负责中间最核心的统计推断与假设检验**；画顶刊诊断图（残差四联图 / 显著性括号 / 配对估算 / 火山图 / KM 生存）转 `plot-sci`；写进 Word 报告转 `office-word`。重算力全贝叶斯 MCMC（如 `PyMC`）建议在独立虚拟环境或云端 Notebook 运行，避免污染基础统计环境。

## 一、推荐开源运行栈

- **Python 3.10+** + **`pingouin >= 0.5`** + **`statsmodels`** + **`scipy`** + `pandas` / `numpy`
- **`pingouin` 关键避坑**：
  - 列名为 `p_val`、`cohen_d`、`CI95`、`p_unc`（不要写旧版 `p-val` / `cohen-d`）；
  - `pg.ttest` 的 `cohen_d` 返回**绝对值**，且 `correction='auto'` 按样本量是否相等而非方差齐性决定是否用 Welch——**双样本均数对比默认显式设 `correction=True`（预指定 Welch t 检验）并手动保留有符号效应量**；
  - `pg.ttest` 的 `power` 列是事后观测功效（observed power），**严禁用它解释无显著性结果**，应改做敏感性分析（最小可检出效应量 MDE）。

---

## 二、铁律：先定估计量与前提诊断，再报效应量 + 区间

1. **绝不只报一个 `p < 0.05`**：任何检验结果必须同时给出 **检验统计量 + 自由度 + 精确 p 值 + 有符号效应量（如 Cohen's $d$ / Hedges' $g$ / $\eta_p^2$ / $r$ / $R^2$）+ 95% 置信区间 + 样本量 $n$**。
2. **数值诊断不能代替设计审查**：Shapiro-Wilk / Levene 检验的“未拒绝”只表示未发现强烈违背证据，**绝不是“满足正态/齐性假设”的证明**；大样本（$n > 5000$）下 Shapiro 极易误报显著，应结合 Q-Q 图与偏度/峰度综合判断。
3. **预设主分析，违背假设有标准兜底**：
   - 两组独立比较：优先预指定 **Welch t 检验**（不依赖等方差假设）；强偏态/序数数据用 **Mann-Whitney U + Rank-Biserial $r$**；
   - 多组独立比较：方差不齐直接用 **Welch ANOVA + Games-Howell 事后两两比较**；非参用 **Kruskal-Wallis + Dunn/Conover 校正**；
   - 多元线性回归：先跑 Koenker 稳健 **Breusch-Pagan** 异方差检验 + **VIF** 共线诊断 +（仅有序数据时）**Durbin-Watson**；存在异方差时报告 **HC3 稳健标准误**，不要机械删掉控制变量。
4. **多重比较必须校正**：探索性多组两两对比或批量检验须标明校正方式（Tukey HSD / Games-Howell / Holm / Benjamini-Hochberg FDR）。

---

## 三、内置脚本直接开跑

设技能目录 `ST="<SKILLS_DIR>/stat-test"`（单文件零安装脚本直跑设计，便于跨环境独立调用）：

### 1. 一键全流程 CLI：`scripts/stat_suite.py`（10 大子命令 + 自动假设诊断 + 效应量/OR/时序诊断 + Markdown 三线表 + `--json-out`）
> **跨模块交接铁律**：凡是下游还要画图（`plot-editorial` / `plot-sci`）或写入论文冻结账本（`results/frozen_numbers.json`），**务必加 `--json-out <path>`** 导出严格结构化 JSON，下游直接读取该 JSON，严禁手抄或从 Markdown 正则反抠数值、严禁重复计算。

```bash
# 两组独立比较（正态/方差诊断 + Welch t + 有符号 Cohen's d & 95% CI + Mann-Whitney + BF10）
python "$ST/scripts/stat_suite.py" compare2 data.csv --value 得分 --group 组别 --out results/stat_report.md --json-out results/stat_result.json

# 配对样本前后测比较（配对 t 全精度 95% CI + Cohen's dz + Wilcoxon，直连 plot_cli.py dumbbell）
python "$ST/scripts/stat_suite.py" paired data.csv --pre 前测 --post 后测 --out results/paired_report.md --json-out results/paired_result.json

# 多组独立比较（Welch ANOVA + 预指定 Games-Howell 同时 95% CI + 偏 η² + Kruskal-Wallis）
python "$ST/scripts/stat_suite.py" anova data.csv --value 得分 --group 方案 --out results/anova_report.md --json-out results/anova_result.json

# 同一受试者同一水平的多条有效记录按均值合并。先检查报告和 JSON 的 warnings、duplicate_cells，核实重复测量设计。
# 单因素重复测量 ANOVA（Mauchly 球形度 + Greenhouse-Geisser 校正 + 偏 η² + Friedman + Bonferroni 事后）
python "$ST/scripts/stat_suite.py" rm-anova long.csv --value 得分 --within 时点 --subject 受试者ID --out results/rm_report.md --json-out results/rm_result.json

# 双变量相关分析（Pearson r + Fisher z 95% CI + Spearman ρ）
python "$ST/scripts/stat_suite.py" corr data.csv --x 投入 --y 产出 --out results/corr_report.md --json-out results/corr_result.json

# 分类变量列联表独立性检验（Pearson χ² + 2×2 Fisher 精确 / R×C 蒙特卡洛精确 + Cramér's V & OR）
python "$ST/scripts/stat_suite.py" crosstab data.csv --row 干预组 --col 是否有效 --out results/crosstab_report.md --json-out results/crosstab_result.json

# 多元线性回归与诊断（OLS + HC3 稳健标准误 + Koenker BP + VIF + 分类自变量自动哑变量，直连 plot_cli.py forest）
python "$ST/scripts/stat_suite.py" regress data.csv --y 综合得分 --x 年龄,性别,月收入 [--categorical 组别] --out results/reg_report.md --json-out results/reg_result.json

# JSON 的 metrics_scope 为 in_sample，ROC-AUC 和 Brier 仅反映样本内拟合。泛化评估使用独立测试集或交叉验证折外预测。
# 二分类 Logistic 回归（OR + 95% CI + Wald/LR p + McFadden 伪 R² + ROC-AUC + Brier + 分类自变量，直连 plot_cli.py forest OR 森林图）
python "$ST/scripts/stat_suite.py" logistic data.csv --y 是否复发 --x 年龄,性别,指标A [--categorical 分期] --out results/logit_report.md --json-out results/logit_result.json

# 时间序列平稳性与自相关诊断（ADF + KPSS 双检 + 一阶差分复检与 Δy_t ACF/PACF + Ljung-Box + 不等间隔检测）
python "$ST/scripts/stat_suite.py" ts-diag series.csv --value 销量 --time 日期 --out results/ts_report.md --json-out results/ts_result.json

# 先验样本量与敏感性功效分析（t 检验 / ANOVA）
python "$ST/scripts/stat_suite.py" power --test ttest --effect 0.5 --power 0.8 --json-out results/power_result.json
python "$ST/scripts/stat_suite.py" power --test ttest --n 50 --power 0.8   # 反推最小可检出效应量 MDE
```

### 2. Python 模块化前提诊断：`scripts/assumption_checks.py`
在自定义分析脚本中可直接导入：
- `comprehensive_assumption_check(df, value_col, group_col, plot=False)` — 分组离群点 + Shapiro 正态 + Levene 方差齐性；
- `check_regression_diagnostics(ols_model, plot=False, ordered=False)` — 残差正态 + Koenker BP 异方差 + VIF + DW。

---

## 四、检验选型速查表

| 研究问题 | 满足参数前提 | 方差不齐 / 轻度偏态 | 严重非正态 / 有序量表 | 必报效应量 |
|---|---|---|---|---|
| 两组独立均值比较 | 独立 t 检验 | **Welch t（默认推荐）** | Mann-Whitney U | 有符号 Cohen's $d$ / Hedges' $g$ / $r_{rb}$ |
| 两配对前后测比较 | 配对 t 检验 | 配对差值 Bootstrap | Wilcoxon 符号秩 | $d_z$ + 差值 95% CI |
| $\ge 3$ 组独立比较 | One-way ANOVA + Tukey | **Welch ANOVA + Games-Howell** | Kruskal-Wallis + Holm | $\eta_p^2$ / $\omega^2$ / $\varepsilon^2$ |
| 重复测量 / 混合设计 | RM/Mixed ANOVA（GG 校正） | 线性混合效应模型 LMM | Friedman 检验 | $\eta_p^2$ |
| 两连续变量关联 | Pearson $r$ | 偏相关 `pg.partial_corr` | Spearman $\rho$ / Kendall $\tau$ | $r$ / $\rho$ + 95% CI |
| 两分类变量关联 | Pearson $\chi^2$ | 期望频数 <5 用 Fisher 精确 | Fisher 精确检验 | Cramér's $V$ / OR + 95% CI |
| 连续因变量多因素预测 | OLS 回归 | **OLS + HC3 稳健标准误** | 分位数回归 / GLM | 调整 $R^2$、标准化 $\beta$、VIF |
| 单变量时间序列诊断 | **ADF + KPSS 双检 + Ljung-Box** | 差分 $d=1$ 复检 / `--regression ct` | 检查结构断点 / 非参数趋势检验 | $Q(L)$、ACF/PACF 与建议 $d$ |

---

## 五、按需参考分卷（遇到细项再读，不要一次全读）
- 检验选型决策树与特殊设计（重复测量/嵌套/生存） → `references/test_selection_guide.md`
- 各类前提假设、诊断边界与违背处理细则 → `references/assumptions_and_diagnostics.md`
- 效应量公式、区间计算与功效/敏感性分析指南 → `references/effect_sizes_and_power.md`
- 学术论文（APA / 期刊三线表）规范统计汇报模板 → `references/reporting_standards.md`
