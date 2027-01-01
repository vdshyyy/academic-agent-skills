---
name: plot-ml
description: >-
  机器学习模型评估与可解释性（XAI）科研绘图 skill（纯 Python Matplotlib + SciPy + Scikit-Learn 离线可跑，原生兼容 shap 数组）。
  共享 viz-shared 统一配色引擎（默认 A 撞色鲜明，次选 B 杂志陶青，备选 C NPG / D Lancet / E Okabe-Ito / F 撞色沉稳）。
  内置 10 套高频 ML 评估与解释模板：多模型 ROC+PR 双联曲线（含 95% CI）、归一化混淆矩阵+概率校准曲线（Brier/ECE）、真实-预测密度散点与残差分布、泰勒图（Taylor Diagram）、学习曲线与超参验证曲线、SHAP 全局归因（重要性条形 + Beeswarm 蜂群）、SHAP 依赖阈值与 1D PDP/ICE 偏依赖、消融实验与敏感性龙卷风图（Tornado）、2D PDP 双变量交互等高线、SHAP 特征交互作用矩阵双联。
  Use when 用户需要绘制分类/回归模型对比、ROC/PR 曲线、混淆矩阵、校准曲线、泰勒图、学习/验证曲线、SHAP 蜂群/依赖/交互矩阵、1D/2D PDP 与 ICE 偏依赖、消融实验或敏感性龙卷风图。
  Do NOT use for 常规杂志风统计单图（用 plot-editorial）、经典统计学检验与拼版（回归诊断/Bland-Altman/KM 生存/火山图用 plot-sci）、多元降维与 Mantel/三元图（用 plot-multivar）、桑基/和弦/UpSet 网络（用 plot-network）、流程框架/因果DAG/伪代码框（用 plot-diagram）或解析数学图（用 plot-wolfram）。
---

# ML Eval & XAI Viz Skill（机器学习评估与可解释性绘图）

面向 **机器学习实验、预测类数学建模与顶刊论文** 的专项可视化工作流。所有模板共享 `../viz-shared/viz_core.py`：
- **配色体系**：默认 **A `contrast_vivid`（撞色鲜明）**，次选 **B `editorial`（杂志陶青）**，支持一键切换 **C `npg` / D `lancet` / E `okabe_ito` / F `contrast_calm`**。
- **排序渐变体系**：全库仅保留 4 套渐变（主力：`blue_teal` 蓝青、`pomegranate` 石榴红；备选：`ink_gray` 烟墨灰、`forest_gold` 绿黄），单向排序柱状图统一用 `vc.sequential_bar_colors(..., gradient="blue_teal")`；同一张多面板拼图（含龙卷风图）统一用同一种渐变，龙卷风两翼以同系「浅填充带边 vs 实心」区分正负方向，不做多渐变混拼。
- **纯 Python 离线零外挂**：基于 Matplotlib + NumPy + SciPy + Scikit-Learn 即可跑通全部 10 套模板；SHAP 模板直接接收二维 `shap_values` / 三维 `shap_interaction_values` 与 `X` 矩阵（装了 `shap` 库可直接传入，未装也能用内置树归因/特征贡献直接出图）。
- **指标真实计算 + 自动质检**：所有 AUC、AP、Brier Score、ECE、$R^2$、RMSE、cRMSE、Bootstrap CI 必须由真实预测结果算出，导出前自动执行 `audit_figure` 拦截缺字、裁切与刻度重叠，输出 300 DPI PNG + 文字可编辑 PDF/SVG。

---

## 一、与其它画图 Skill 的分流边界

| 场景 | 使用哪个 Skill |
|---|---|
| ROC/PR、混淆矩阵、校准曲线、真实-预测对比、泰勒图、学习/验证曲线、SHAP、PDP/ICE、消融/敏感性龙卷风 | **本 Skill (`plot-ml`)** |
| 常规统计单图（时序、回归散点、排名、热图、云雨/山脊/森林图）杂志叙事风 | `plot-editorial` |
| 顶刊多面板拼版（a/b/c/d）、OLS 回归诊断四联、Bland-Altman、KM 生存、火山图、配对估算 | `plot-sci` |
| 多元统计（PCA/PCoA 置信椭圆、层次聚类热图、Mantel 网络热图、三元图、SEM） | `plot-multivar` |
| 关系流向与集合（桑基图、和弦图、UpSet 图、共现网络） | `plot-network` |

---

## 二、10 套精选模板速查表（`templates/`）

| 模板文件 | 图型名称 | 核心统计/视觉特性 | 适用场景 |
|---|---|---|---|
| `ml1_roc_pr_combo.py` | 多模型 ROC + PR 双联曲线 | 多模型对比 + Bootstrap 95% CI 阴影 + AUC/AP 图例 + PR 等 F1 参考线 | 二分类/不平衡分类多模型对比 |
| `ml2_confusion_calibration.py` | 归一化混淆矩阵 + 概率校准曲线 | 频数/占比双标热图 + Reliability Diagram + 预测概率直方图 + Brier/ECE | 分类器细粒度误判与置信度校准 |
| `ml3_regression_parity_residual.py` | 真实-预测密度散点 + 双边际分布 | 1:1 线 + ±10% 误差带 + KDE 密度着色 + 上/右双边际分布 + $R^2$/RMSE/MAE | 回归模型拟合精度与误差偏倚诊断 |
| `ml4_taylor_diagram.py` | 泰勒图（Taylor Diagram） | 极坐标同图展示相关系数 $r$、标准差 $\sigma$、中心化 RMSE 等值弧 + 观测星标 | 多回归/预测模型综合表现对比（气象/环境/数模顶刊高频） |
| `ml5_learning_validation_curve.py` | 学习曲线 + 超参数验证曲线双联 | 真实 `sklearn` 交叉验证训练/验证 ±1 SD 带 + 最优超参竖线 + 过拟合间隙 | 样本量评估、欠拟合/过拟合与调参论证 |
| `ml6_shap_beeswarm_bar.py` | SHAP 全局归因双联图 | 左栏平均 $\|SHAP\|$ 重要性条形 + 右栏 Beeswarm 特征高低值渐变蜂群散点 | 全局特征重要性与正负方向解释 |
| `ml7_shap_dependence_pdp.py` | SHAP 依赖阈值 + 1D PDP/ICE 双联 | 左栏单特征 SHAP 散点 + LOWESS 拐点 + 交互着色；右栏 ICE 个体线 + 粗 PDP 均值 | 单变量非线性效应、阈值拐点与异质性 |
| `ml8_ablation_tornado_sensitivity.py` | 消融实验 + 参数敏感性龙卷风图 | 左栏逐模块移除跌落对比；右栏单因素 ±20% 扰动双向排序龙卷风 | 论文消融实验（Ablation）与鲁棒性敏感性分析 |
| `ml9_2d_pdp_interaction_contour.py` | 2D PDP 双变量交互等高线 | 二维偏依赖填充等高线 + 协同阈值十字标注 + 上/右 1D 边际主效应 + 样本分位 Rug | 双特征联合非线性协同效应与阈值识别 |
| `ml10_shap_interaction_matrix.py` | SHAP 特征交互作用矩阵双联 | 左栏下三角主效应/交互强度矩阵（右上内嵌色条）；右栏 Top 8 强交互特征对渐变排榜 | 全局成对特征交互强度量化与排序 |

---

## 三、标准调用方式

> **⚡ 高频 ML 图免改代码快车道（`../viz-shared/plot_cli.py`）**：多模型 ROC+PR（`roc-pr`）与敏感性龙卷风（`tornado`）可直接用真实 CSV 一行命令出图：
> ```bash
> python ../viz-shared/plot_cli.py roc-pr --csv preds.csv --y-true y --score-cols XGBoost,Logistic --out out/fig_rocpr --strict-qa
> python ../viz-shared/plot_cli.py tornado --csv sens.csv --label param --low low --high high --baseline 100 --out out/fig_tornado --strict-qa
> ```

模板只读不覆盖，始终复制到任务目录并替换真实预测/特征数据：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "viz-shared"))
import viz_core as vc

ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh")  # A 撞色鲜明；可切 "B"/"C"/"D"/"E"/"F"
# ... 绘图 + vc.style_sci_axes(ax, ctx) + vc.add_panel_label(ax, "a", ctx) ...
report = vc.save_pub_fig(fig, "outputs/ml_fig", formats=("png", "pdf"), dpi=300, ctx=ctx)
```


## 四、高特征维度 / 不平衡数据防崩铁律

1. **多特征 SHAP / 消融 / 龙卷风（> 15 个特征）**：先用 `vc.aggregate_long_tail(df, feat_col, imp_col, top_k=15, mode="mean")` 校验尾部方差——尾部差异小则合并为「**其余 N 项均值**」留在底部（绝不把非加总重要度盲目求和反超 Top 1）；尾部差异大则调用 `vc.adaptive_figsize(n_features)` 动态撑高画布。
2. **超长中文特征名**：优先自动换行或适度精简括号单位至副标题，并给左侧留足边距（`bbox_inches="tight"` 保护不裁切）。
3. **极度不平衡分类（正例率 < 10%）**：`ml1` 必须同时呈现 **ROC + PR 双联** 并在 PR 面板画出正例基线虚线，严禁只放看似很高（AUC > 0.9）的孤立 ROC 误导结论。
4. **自由文本碰撞 QA**：`vc.audit_figure(fig)` 自动校验 `TEXT_OVERLAP`，确保双联图与 Beeswarm 零遮挡。
