---
name: plot-multivar
description: >-
  多元统计、降维聚类与高阶相关性复合图科研绘图 skill（纯 Python Matplotlib + SciPy + Scikit-Learn 离线可跑，零小众包依赖）。
  共享 viz-shared 统一配色与渐变引擎（默认 A 撞色鲜明，次选 B 杂志陶青，备选 C NPG / D Lancet / E Okabe-Ito / F 撞色沉稳；单向排序渐变统一用 4 套锁定渐变）。
  内置 9 套顶刊高频多元统计模板：PCA/PCoA 双标图（95% 置信椭圆 + 边际密度 + 载荷箭头）、分层聚类热图（Clustermap 树状图 + 分组色带）、Mantel 检验网络相关热图、双指标对角分割三角热图（气泡 + 色块 + FDR 星号）、三元成分图（Ternary Plot）、因子/PCA 碎石图 + 载荷热图双联、结构方程/中介效应路径与效应分解图（SEM）、RDA 冗余分析三标图（置换检验 R²）、分组散点矩阵 + 无缝上三角相关热图组合（Pairs + Corr）。
  Use when 用户需要绘制 PCA/PCoA/RDA 降维置信椭圆双标或三标图、分层聚类热图 Clustermap、Mantel 检验网络热图、双变量三角相关矩阵、散点矩阵+相关热图组合、三元成分图、碎石图与因子载荷矩阵、带实测系数/R²的结构方程 SEM 路径或中介效应分解图。
  Do NOT use for 常规杂志风统计单图（用 plot-editorial）、经典单变量/回归诊断/生存分析/多面板拼版（用 plot-sci）、机器学习 ROC/SHAP/泰勒图（用 plot-ml）、桑基/和弦/UpSet/共现网络（用 plot-network）、无实测系数的纯理论因果 DAG/概率图模型/分层管道/伪代码框（用 plot-diagram）或解析数学难题（用 plot-wolfram）。
---

# Multivariate & High-Order Correlation Viz Skill（多元统计、降维与高阶关联）

面向 **多元统计分析、生态/社科/经管实证、综合评价类数学建模与顶刊论文** 的专项可视化工作流。全部模板共享 `../viz-shared/viz_core.py`：
- **配色体系**：默认 **A `contrast_vivid`（撞色鲜明）**，次选 **B `editorial`（杂志陶青）**，支持一键切换 **C `npg` / D `lancet` / E `okabe_ito` / F `contrast_calm`**。
- **排序渐变体系**：全库仅保留 4 套单渐变（主力：`blue_teal` 蓝青、`pomegranate` 石榴红；备选：`ink_gray` 烟墨灰、`forest_gold` 绿黄），同一张拼图若多处用渐变则统一为同一种，不做多渐变混拼。
- **纯 Python 离线零外挂**：无需安装 `mpltern`、`PyComplexHeatmap`、`scikit-bio`、`linkET`，全部由 NumPy / SciPy / Scikit-Learn / Matplotlib 精确数学投影与统计检验实现，导出前自动执行 `audit_figure` 拦截缺字、裁切与刻度重叠，输出 300 DPI PNG + 可编辑 PDF/SVG。

---

## 一、与其它画图 Skill 的分流边界

| 场景 | 使用哪个 Skill |
|---|---|
| PCA/PCoA 置信椭圆双标图、层次聚类热图、Mantel 网络相关热图、双指标对角三角热图、三元图、碎石+载荷、SEM 路径/中介效应 | **本 Skill (`plot-multivar`)** |
| 常规统计单图（折线、普通相关下三角热图、散点、云雨、山脊、森林图）杂志叙事风 | `plot-editorial` |
| 顶刊多面板拼版（a/b/c/d）、OLS 回归诊断四联、Bland-Altman、KM 生存、火山图、配对估算 | `plot-sci` |
| 机器学习评估（ROC/PR、混淆矩阵、泰勒图、学习曲线、SHAP、PDP/ICE、消融/龙卷风） | `plot-ml` |
| 关系流向与集合（桑基图、和弦图、UpSet 图、共现社区网络、矩形树图） | `plot-network` |

---

## 二、9 套精选模板速查表（`templates/`）

| 模板文件 | 图型名称 | 核心统计/视觉特性 | 适用场景 |
|---|---|---|---|
| `mv1_pca_biplot_ellipse.py` | PCA 双标图（数据聚集/均值椭圆 + 边际 + 载荷） | 区分 95% 正态数据聚集椭圆（`kind="data"`）与 Hotelling $T^2$ 总体均值置信椭圆（`kind="mean"`）+ 上/右分组 KDE 边际密度 + 载荷箭头 | 降维聚类分组区分度与主驱动变量解释 |
| `mv2_clustermap_annotated.py` | 分层聚类热图（Clustermap） | `scipy.cluster.hierarchy` 行/列双向树状图 + 顶部分组注释色带 + 0 居中发散热图（类 `PyComplexHeatmap`） | 高维多特征样本分群与共表达模式 |
| `mv3_mantel_network_heatmap.py` | Mantel 检验网络相关热图 | 右上三角环境相关色块/面积矩阵 + 左下角响应因子弧线连接（线宽=Mantel $r$，线色=显著性 $p$） | 多环境变量与多响应指标联动机制（顶刊高频） |
| `mv4_split_diagonal_corrmat.py` | 双指标对角分割三角热图 | 上三角色块+数值、下三角面积气泡+BH-FDR 显著性星号、对角线直标变量名 | 两组对照相关矩阵对比或 Pearson/Spearman 双呈现 |
| `mv5_ternary_composition.py` | 三元成分图（Ternary Plot） | 纯 Matplotlib 等边三角投影（免装 `mpltern`）+ 三轴网格刻度 + 分组散点与 2D 密度等值线 | 三组分占比数据（能源结构/土壤/预算/配比） |
| `mv6_scree_loadings_combo.py` | 因子/PCA 碎石图 + 载荷热图双联 | 左栏 `blue_teal` 渐变特征值柱 + Kaiser=1 基准 + 累计方差曲线；右栏主成分载荷发散热图 | 因子分析/主成分降维维度选取与因子命名 |
| `mv7_sem_path_effects.py` | 结构方程 SEM 路径 + 效应分解双联 | 左栏标准化路径拓扑图（实线正向/虚线负向 + $\beta$ 与星号 + $R^2$）；右栏直接/间接/总效应分解对比 | 结构方程模型、中介效应与调节效应汇报 |
| `mv8_rda_triplot.py` | RDA 冗余分析三标图 | 纯 NumPy 精确约束排序（OLS 投影 + SVD）+ 95% 置信椭圆 + 解释/响应双箭头 + 499 次置换检验 $R^2_{\text{adj}}$ | 多环境/政策因子对多响应指标的联合约束解释 |
| `mv9_pairs_corr_combo.py` | 分组散点矩阵 + 无缝相关热图组合 | 下三角分组散点与 OLS 回归线 + 对角分组核密度 + 上三角无缝发散相关色块与显著性星号 | 多变量联合探索、共线性诊断与分组分布全景 |

---

## 三、标准调用方式

> **⚡ PCA 双标图免改代码快车道（`../viz-shared/plot_cli.py`）**：可直接指定 `--ellipse data|mean` 从真实 CSV 一行出图：
> ```bash
> python ../viz-shared/plot_cli.py pca --csv data.csv --features f1,f2,f3,f4 --group cluster --ellipse data --out out/fig_pca --strict-qa
> ```

模板只读不覆盖，始终复制到任务目录并替换为真实数据与真实统计计算（相关系数、p 值、FDR、PCA 载荷、Mantel 置换检验均由代码真实计算）：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "viz-shared"))
import viz_core as vc

ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh")  # 默认 A 撞色鲜明
report = vc.save_pub_fig(fig, "outputs/mv_fig", formats=("png", "pdf"), dpi=300, ctx=ctx)
```


## 四、高维矩阵 / 脏数据防崩铁律

1. **相关矩阵与降维前必须先过 `vc.sanitize_dataframe(df, drop_constant=True)`**：
   - 自动剔除**零方差常量列**（彻底杜绝矩阵中出现整行/整列白色 `NaN` 十字）；
   - 自动拦截**缺失率 > 50%** 的稀疏列（避免靠极少有效样本对算出虚假高相关）；
   - 检出重尾偏态或 `> 5×IQR` 极端离群值时，相关矩阵自动切换 **Spearman 秩相关**替代 Pearson。
2. **高维热图 / 聚类热图（如 40×15）**：利用 `vc.adaptive_figsize(n_rows, row_height=0.22)` 动态撑高，列标签 40° 倾斜右对齐，并由 `vc.audit_figure(fig)` 自动校验无刻度与文本重叠。
