---
name: plot-sci
description: >-
  顶刊科研多面板拼版与经典统计学诊断绘图 skill（Nature / Science / IEEE / 中文核心标准）。
  纯 Python Matplotlib + SciPy + Statsmodels 离线可跑，共享 viz-shared 统一配色引擎（默认 A 撞色鲜明，次选 B 杂志陶青，备选 C NPG / D Lancet / E Okabe-Ito / F 撞色沉稳）。
  内置 8 套高频学术与统计学模板：非等比 a/b/c/d 多面板组合、分组检验+自动显著性括号、回归诊断四联图（残差/Q-Q/Scale-Location/Cook距离）、Bland-Altman 一致性图、Kaplan-Meier 生存曲线+风险表+Log-rank检验、效应量-显著性火山图、Gardner-Altman 配对估算双联图、灰度印刷友好多曲线误差带。
  Use when 用户需要期刊投稿级多面板复合图（严格单/双栏毫米宽、无主标题归图注、a/b/c/d 粗体面板标、灰度双编码）或经典统计学诊断图（Q-Q图/残差诊断/Bland-Altman/生存曲线KM/火山图/配对估算/显著性检验括号）。
  Do NOT use for 杂志叙事风常规统计单图（优先 plot-editorial）、机器学习评估/SHAP/泰勒图（用 plot-ml）、多元降维/Mantel/三元图（用 plot-multivar）、桑基/和弦/UpSet网络（用 plot-network）、流程框架/样本流失/因果DAG/伪代码框（用 plot-diagram）或解析数学难题（用 plot-wolfram）。
---

# Sci Paper Viz Skill（顶刊多面板拼版与经典统计诊断）

面向 **Nature / Science / IEEE / 中文核心期刊投稿与数模论文** 的专业学术绘图工作流。区别于 `plot-editorial` 的杂志大标题叙事风，本 Skill 严格遵循国际顶刊出版规范：
- **精确栏宽**：Nature 单栏 `89 mm` / 1.5 栏 `135 mm` / 双栏 `183 mm`（同步支持 Science / IEEE / 中文核心宽度）。
- **无图内大主标题**：正文图注归 Word / LaTeX，图内只留精炼坐标轴与粗体小写面板标 `a, b, c, d`。
- **共享配色体系**：复用 `../viz-shared/viz_core.py`，默认 **A `contrast_vivid`（撞色鲜明）**，次选 **B `editorial`（杂志陶青）**，内置 **C `npg` / D `lancet` / E `okabe_ito` / F `contrast_calm`** 一键切换。
- **灰度印刷安全**：关键对比曲线叠加「颜色 + 线型 + 标记」双/三编码，支持一键导出 `_grayscale.png` 复核黑白印刷可读性。
- **单指标排序柱状图编码原则**：非“Top-K 突出 vs 退灰”或分类映射的排序柱状图，统一用 `vc.sequential_bar_colors(values, gradient="blue_teal")` 做单套渐变（全库仅保留 4 套：主力 `blue_teal` 蓝青、`pomegranate` 石榴红；备选 `ink_gray` 烟墨灰、`forest_gold` 绿黄）；同一张拼图的多面板若均用渐变，统一使用同一种渐变，不做多渐变混拼。
- **零外挂依赖 + 双通道质检**：纯 Matplotlib / SciPy / Statsmodels 100% 离线运行，导出前自动执行 `audit_figure`（缺字、裁切、刻度重叠拦截）并输出 300 DPI PNG + 文字可编辑 PDF/SVG。

---

## 一、与其它画图 Skill 的分流边界

| 场景 | 使用哪个 Skill |
|---|---|
| 期刊投稿多面板拼版（a/b/c/d）、回归诊断、Bland-Altman、KM 生存曲线、火山图、配对估算、显著性括号 | **本 Skill (`plot-sci`)** |
| 常规单图统计（时序、散点回归、排名条形、热图、云雨/山脊/森林图）且希望杂志叙事风 | `plot-editorial` |
| 机器学习模型评估（ROC/PR、混淆矩阵、泰勒图、SHAP、PDP、消融龙卷风） | `plot-ml` |
| 多元统计与高阶关联（PCA 置信椭圆、聚类热图、Mantel 网络热图、三元图、SEM） | `plot-multivar` |
| 关系流向与集合（桑基图、和弦图、UpSet 图、共现社区网络） | `plot-network` |
| 解析数学难题（奇点/渐近线/隐函数/3D 曲面/ODE 相图） | `plot-wolfram` |
| 样本清洗队列流失 / 分层管道架构 / 纯理论因果 DAG / 步骤卡片 / 伪代码框 | `plot-diagram` |

---

## 二、标准工作流（4 步）

1. **锁定栏宽与色卡**：
   - 单图或双面板：`journal_figsize("nature", "single")` 或 `"1.5col"`；
   - 3–4 面板复合图：`journal_figsize("nature", "double", height_ratio=0.58)`；
   - 默认 `PALETTE = "contrast_vivid"`（A 撞色鲜明）；需要克制杂志感切 `"editorial"`（B），需要经典期刊切 `"npg"`（C）/ `"lancet"`（D）/ `"okabe_ito"`（E）/ `"contrast_calm"`（F）。
2. **调用共享底座 `../viz-shared/viz_core.py`**：
   ```python
   import sys
   from pathlib import Path
   sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "viz-shared"))
   import viz_core as vc

   ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh")
   # ... 绘图 + vc.style_sci_axes(ax, ctx) + vc.add_panel_label(ax, "a", ctx) ...
   report = vc.save_pub_fig(fig, "outputs/fig1", formats=("png", "pdf"), dpi=300, grayscale_preview=True, ctx=ctx)
   ```
3. **模板只读不覆盖**：从 `templates/` 复制最接近的模板到用户任务目录，替换为真实数据与统计计算（所有 p 值、CI、$R^2$、风险人数必须由代码算出，严禁编造）。
4. **程序自检 + 读图复核**：确认 `report["qa"]["status"] == "PASS"` 后，必须实际打开导出的 PNG（及多曲线的 `_grayscale.png`），确认无文字重叠、无非法超界刻度、中英文符号与图注一致。

---

## 三、8 套精选模板速查表（`templates/`）

> **⚡ 高频诊断图免改代码快车道（`../viz-shared/plot_cli.py`）**：回归四联诊断（`reg-diag`）与 Kaplan-Meier 生存曲线（`km`）可直接用真实 CSV 一行命令出图：
> ```bash
> python ../viz-shared/plot_cli.py reg-diag --csv data.csv --y y --x x1,x2 --out out/fig_regdiag --strict-qa
> python ../viz-shared/plot_cli.py km --csv survival.csv --time time --event event --group arm --out out/fig_km --strict-qa
> ```

| 模板文件 | 图型名称 | 核心统计/排版特性 | 典型场景 |
|---|---|---|---|
| `s1_multipanel_asymmetric.py` | 顶刊非等比多面板组合（a/b/c/d） | `GridSpec` 非等比双栏（183mm）布局 + 统一色系跨面板证据链 | Nature/SCI 主图、数模综合结果主图 |
| `s2_anova_posthoc_brackets.py` | 分组统计检验与显著性括号图 | 半小提琴/箱线 + 原始抖动点 + Kruskal/Mann-Whitney 自动 p 值与星号括号 | 多组实验对照、消融显著性验证 |
| `s3_regression_diagnostics_4panel.py` | 统计学回归诊断四联图 | Residuals vs Fitted、Normal Q-Q、Scale-Location、Leverage + Cook 距离等值线 | OLS/GLM 回归假设检验与强影响点识别 |
| `s4_bland_altman_agreement.py` | Bland-Altman 一致性分析图 | 均值差 Bias + ±1.96 SD 一致性界限 + 95% CI 阴影带 + 右侧差值边际分布 | 两种测量/模型方法一致性评估 |
| `s5_kaplan_meier_risktable.py` | Kaplan-Meier 生存曲线 + 风险表 | 纯 SciPy/NumPy 精确 KM 阶梯 + Greenwood 95% CI + 删失标 + 底部 Risk Table + Log-rank p | 生存分析、设备可靠性/寿命、留存曲线 |
| `s6_volcano_effect_significance.py` | 效应量–显著性火山图 | $-\log_{10}(p)$ vs Effect/Log2FC + 双阈值虚线 + 上调/下调/不显著三色 + Top 防重叠标注 | 高通量筛选、多特征显著效应识别 |
| `s7_paired_estimation_plot.py` | Gardner-Altman 配对估算双联图 | 左栏前后配对斜率连线 + 右栏 Bootstrap 均值差核密度分布与 95% CI | 实验前后配对对照（顶刊强推替代柱状图） |
| `s8_grayscale_safe_multiline.py` | 黑白/灰度印刷友好多曲线误差带 | 颜色 + 线型 + 标记三重编码 + 95% CI 阴影 + 自动输出灰度审核预览 | 期刊黑白印刷、多算法对比主曲线 |


## 四、高密度 / 多类别 / 脏数据防崩铁律

1. **入图前先过 `vc.sanitize_dataframe(df, group_col=..., value_cols=...)`**：自动合并尾空格裂组、剔除重复行、识别 `n < 10` 极小样本组（禁止画裸箱线/小提琴，必须叠加原始散点）与 `> 5×IQR` 极端离群点。
2. **极端异常值防压扁**：当存在数量级离群点（如百分制里混入 `999`）时，禁止直接线性拉伸把主体压成扁饼；必须先核实是否录入错误，确为真实极值时改用**截断 Y 轴 / 对数坐标 / 主体放缩 + 顶部箭头标注离群值**。
3. **多曲线上限（`s8`）**：单面板曲线原则上 **≤ 6 条**；超过 6 条（如 30 城时序）严禁硬塞同轴贴满右端标签，必须改用分面小多图，或仅高亮 2–3 条焦点曲线 + 其余退淡灰。
4. **自由文本碰撞 QA**：`vc.audit_figure(fig)` 自动检查全图 `TEXT_OVERLAP` 与有效刻度重叠，零告警再交付。
