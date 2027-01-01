---
name: plot-editorial
description: >-
  日常论文、Word 报告与 PPT 汇报的【默认首选】静态统计图 skill（纯 Python Matplotlib 现代杂志风，3 秒出图，22 套离线模板 + 白/暖米白/暗黑三档画布皮肤 + 自动视觉质检，共享 viz-shared 配色引擎）。覆盖 5 大类常规统计图：时序与结构演变、相关/回归/气泡散点、排名/差值/哑铃/斜率对比、矩阵热图/极坐标/雷达/2D 核密度、分布/云雨/山脊/森林/预测扇形带。Use FIRST for general publication-ready or presentation-grade static statistical charts from data. Do NOT use for 顶刊多面板拼版与经典统计诊断（回归诊断/Bland-Altman/KM 生存/火山图/配对估算/显著性括号转用 `plot-sci`）、机器学习评估与 XAI（ROC/PR/混淆矩阵/校准/泰勒图/SHAP/PDP/消融与龙卷风转用 `plot-ml`）、多元降维与高阶相关（PCA/RDA/聚类热图/Mantel/三角热图/三元图/SEM 转用 `plot-multivar`）、多对多流向与集合网络（桑基/弦图/UpSet/社区网络/矩形树图转用 `plot-network`）、解析数学图（奇点/隐函数/3D 曲面/ODE 相图转用 `plot-wolfram`）或样本清洗流失/分层管道/因果DAG/步骤卡片/伪代码框（转用 `plot-diagram`）。
---

# Editorial Stat Viz Skill（纯 Python 现代杂志风统计绘图）

用纯 Python（Matplotlib 底座，按需搭配 Seaborn / SciPy / Statsmodels 做统计计算）快速产出媲美《经济学人》《金融时报》与顶刊水准的**现代杂志风静态统计图**。内置三档一键画布皮肤、共享 `viz-shared` 统一六系配色（**默认 A 撞色鲜明**、**次选 B 杂志陶青**、备选 C NPG / D Lancet / E Okabe-Ito / F 撞色沉稳）与 **4 套锁定单向渐变**（`blue_teal` / `pomegranate` / `ink_gray` / `forest_gold`）、22 套离线可运行的参数化模板，以及「程序自检 + 多模态读图复核」闭环。

## 一、明确边界与红线

### 允许绘制的 5 大类静态统计图
1. **时间序列与结构演变**（`templates/01_timeseries/`）
2. **相关、回归与多维散点**（`templates/02_scatter_bubble/`）
3. **排名、差值与哑铃/镜像对比**（`templates/03_ranking_diff/`）
4. **矩阵热图与极坐标环形**（`templates/04_heatmap_polar/`）
5. **分布与不确定性**（`templates/05_distribution_uncertainty/`）

### 硬性禁止项（触发时必须主动拦截并给出替代方案）
- **禁止 3D 图**（3D 柱状/饼图/瀑布/曲面）→ 改用 `M4` 二维等高线/热图或分面小多图。
- **禁止饼图 / 环形占比饼** → 改用 `R3` 排序横向条形图或 `T3` 堆叠结构图。
- **禁止双 Y 轴**（量纲操纵与视觉误导）→ 改用上下分面共享 X 轴、标准化共轴或 `C1` 双变量散点图。
- **禁止裸均值柱状图掩盖分布**（尤其 $n < 30$）→ 改用 `D1` 云雨图（半小提琴 + 箱线 + 原始点）或 `D3` 效应区间图。
- **禁止交互网页图与系统架构流程图** → 本 Skill 只交付高分辨率静态 PNG（300 DPI）与文字可编辑矢量 PDF/SVG；架构/流程/时序/状态机图请转用 `plot-diagram`。
- **与其他画图 Skill 的分流边界**：
  - 常规 5 大类统计图（论文/Word/PPT 杂志叙事风配图）→ **优先本 Skill**（`apply_theme(...)` 默认启用 **A 撞色鲜明 `contrast_vivid`**；传入 `palette="editorial"` 或 `"B"` 一键切回 **B 杂志陶青**，亦支持 C `npg` / D `lancet` / E `okabe_ito` / F `contrast_calm`；单指标排序条形图统一用 `ev.sequential_bar_colors(..., gradient="blue_teal")`）；
  - 顶刊投稿多面板拼版（a/b/c/d 严格栏宽、无主标题）及经典统计诊断图（回归诊断/Bland-Altman/KM 生存/火山图/配对估算/显著性括号）→ 转用 `plot-sci`；
  - 机器学习模型对比与可解释性（ROC/PR/混淆矩阵/校准/泰勒图/学习验证曲线/SHAP 蜂群与依赖/PDP/消融与龙卷风）→ 转用 `plot-ml`；
  - 多元统计、降维聚类与高阶相关（PCA/PCoA 置信椭圆双标图/分层聚类热图/Mantel 网络热图/对角分割三角热图/三元图/碎石载荷/SEM 路径）→ 转用 `plot-multivar`；
  - 流向、交互、集合交集与层级结构（桑基/冲积图/弦图/UpSet 交集图/共现社区网络/嵌套矩形树图）→ 转用 `plot-network`；
  - 含奇点/渐近线/隐函数/复杂 3D 曲面/ODE 相图等解析数学图 → 转用 `plot-wolfram`。
- **排序/序贯 vs 突出/聚焦双口径**：排序/序贯指标统一用 4 套锁定单向渐变（`blue_teal` / `pomegranate` / `ink_gray` / `forest_gold`），**严格越高/越长越深色**；突出/聚焦对比统一用 **1 主色高亮 + 其余统一退灰**，绝不混涂彩虹杂色。
- **禁止 `jet` / `rainbow` 色图与红绿对比** → 统一走 `viz-shared` 六系配色（A–F）与 4 套锁定单向渐变（`blue_teal` / `pomegranate` / `ink_gray` / `forest_gold`）。
- **禁止显示超出物理/统计定义域的非法刻度** → 当为顶部显著性检验括号或注释扩展 `ylim` 时，必须手动截断 `yticks`（如百分制/百分比封顶 `100`，概率限定 `[0, 1]`，相关系数限定 `[-1, 1]`）。
- **禁止图文标记错配** → 标题、副标题与图注描述的形状、颜色、线型和统计口径（如“金色菱点”须对应 `marker="D"`）必须与绘图代码参数严格一致。

---

## 二、目录结构与核心入口

> **⚡ 高频单图免改代码快车道（`../viz-shared/plot_cli.py`）**：常规**半边云雨图（`raincloud`，直连 `--stats stat_result.json`）**、**排序/突出水平柱（`ranked-bar`）**、**回归散点（`scatter-reg`）**可直接一行命令喂入真实 CSV 出图，无需复制改源码：
> ```bash
> python ../viz-shared/plot_cli.py raincloud --csv cleaned.csv --group group --value daily_cost_yuan --stats stat_result.json --out out/fig1 --strict-qa
> python ../viz-shared/plot_cli.py ranked-bar --csv scores.csv --label scheme --value score --mode sort --out out/fig2 --strict-qa
> python ../viz-shared/plot_cli.py scatter-reg --csv data.csv --x x1 --y y --out out/fig3 --strict-qa
> ```
> 复杂定制版式（如 `T5` 四格闭环、双层折线或杂志级大标题排版）再复制下方 `templates/` 修改。

```text
plot-editorial/
├── SKILL.md                          # 本规范与选型入口
├── references/
│   └── pitfalls_and_qa.md            # 融合 dsh 的避坑红线、字体规范与 10 项读图清单
├── styles/
│   ├── editorial_white.mplstyle      # 默认：纯白 #FFFFFF（Word 报告 / 学术论文）
│   ├── editorial_warm.mplstyle       # 暖米白 #FAF6F0（PPT / 博客 / 杂志插页卡片）
│   └── editorial_dark.mplstyle       # 深炭灰 #1E1E24（深色 PPT / 高管大屏汇报）
├── scripts/
│   └── editorial_viz.py              # 核心组件库（主题、版头、弧线注释、防重叠、自检、导出）
├── templates/                        # 5 大类共 22 套离线可运行、顶行 THEME 一键换肤模板
│   ├── 01_timeseries/
│   ├── 02_scatter_bubble/
│   ├── 03_ranking_diff/
│   ├── 04_heatmap_polar/
│   └── 05_distribution_uncertainty/
├── demo_outputs/                     # 全量模板渲染样图与三皮肤对比图
└── showcase_gallery.html             # 含“模拟纯白 Word 纸面实测区”的本地交互画廊
```

---

## 三、标准五步工作流

### Step 1：按投放场景锁定三档画布皮肤

| 投放场景 | 选用主题 | 推荐导出选项 | 关键视觉特征 |
| :--- | :--- | :--- | :--- |
| **Word 报告 / 学位论文 / 期刊投稿（默认）** | `editorial_white` | `transparent=False`（或 `True`）、`formats=("png", "pdf")` | 纯白 `#FFFFFF` 底无缝融入纸面；保留左上角陶红短条 + 顶细线维持杂志感；发散色卡 0 值中点自动切换为中性极浅灰 `#F2F4F7` 不发黄。 |
| **浅色 PPT / 博客 / 杂志风格插页** | `editorial_warm` | 嵌入纯白 Word 时开启 `card_border=True` | 暖米白 `#FAF6F0` 纸面；开启 `card_border=True` 自动在外圈加 `0.9pt #E2DCD2` 细边，呈现刻意设计的杂志插页卡片质感。 |
| **深色 PPT / 暗底大屏汇报** | `editorial_dark` | `transparent=False` | 深炭灰 `#1E1E24` 画布 + 暗黑高对比提亮色卡（WCAG ≥ 4.5:1）+ 深灰发散中点 `#2C2E3A`。 |

### Step 2：前置核查真实数据与三轴选型
1. **绝不凭空猜列名或伪造口径**：先读取 CSV/XLSX（自动兼容 `utf-8` / `utf-8-sig` / `gbk`），核对真实列名、缺失率、分组样本量 $n$ 与量纲。
2. **三轴决策（变量形态 × 论证意图 × 样本量 $n$）**：
   - $n < 10$ / 组：不画箱线/小提琴，改用原始点图或区间点图；
   - $10 \le n < 30$ / 组：必须叠加原始散点（如 `D1` 云雨图）；
   - 分组 $> 6$ 类：严禁一图硬塞 7+ 彩色图例，优先改用 `T1` 分面淡影小多图、`R4` 仅高亮 2–3 条主线其余退灰，或 `D2` 山脊图。

### Step 3：调用样式与 `scripts/editorial_viz.py` 核心组件
模板只读不覆盖，始终复制改写到用户任务目录：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path("<SKILL_ROOT>/scripts")))

import matplotlib.pyplot as plt
import editorial_viz as ev

# 1. 一键应用主题（自动加载 .mplstyle + 静态粗体 CJK 字体 + 矢量导出参数）
#    默认 palette="contrast_vivid"（A 撞色鲜明）；传入 palette="editorial" 可切回 B 杂志陶青
ctx = ev.apply_theme("editorial_white", palette="contrast_vivid", lang="zh", card_border=False)
tok, cat, sem = ctx["tokens"], ctx["cat6"], ctx["semantic"]

fig, ax = plt.subplots(figsize=(9.2, 5.8))
fig.subplots_adjust(left=0.08, right=0.84, top=0.78, bottom=0.14)
ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y")

# 2. 绘图 + 单向渐变排序条形 / 内置参照系 / 图内直标 / 弧线注释 / 防压线描边
# bar_cols = ev.sequential_bar_colors(vals, ctx, gradient="blue_teal")  # 单指标排序条形图（越大越深）
# txt_col = ev.contrast_text_color(col)                                 # 按填充亮度自动选白字/深墨字
# ev.fill_over_baseline(ax, x, y, baseline=100, theme_ctx=ctx)
# ev.add_direct_end_labels(ax, [("新能源 147.5", 147.5, sem["accent"])], x_end=2026)
# ev.add_curved_callout(ax, "结构性拐点", xy=(2021, 106), xytext=(2019.2, 130), theme_ctx=ctx)
# ev.repel_labels(ax, texts, x=xs, y=ys, avoid_curve=(xg, yg), halo=True, theme_ctx=ctx)
# ev.place_bubble_labels(ax, xs, ys, sizes, labels, avoid_hlines=[ym], halo=True, theme_ctx=ctx)
# ev.apply_text_halo(label_texts, theme_ctx=ctx, linewidth=2.2)

# 3. 三段式版头（支持 <关键词> 彩色高亮替图例）与脚注
ev.add_editorial_header(
    fig,
    title="<新能源>增速自 2021 年起显著领跑<传统制造>",
    subtitle="季度景气指数（2018 Q1 = 100） | 淡灰线为其余 4 个对照行业",
    highlights=[{"color": sem["accent"]}, {"color": sem["primary"]}],
    theme_ctx=ctx,
    accent_bar=True,
)
ev.add_editorial_footer(fig, source="数据来源：...", note="制图口径：n=33", theme_ctx=ctx)

# 4. 导出（自动执行程序自检 + 300 DPI PNG + 文字可编辑 PDF/SVG）
report = ev.save_editorial_fig(
    fig, "outputs/chart_01", formats=("png", "pdf"), dpi=300,
    transparent=False, theme_ctx=ctx, run_qa=True,
)
```

> **外挂库渐进增强策略**：核心组件在未安装任何第三方外挂时即可 100% 离线跑通；若环境中已安装 `highlight-text`、`drawarrow`、`adjustText`、`pypalettes`，对应函数会自动无缝调用它们提升表现力，未安装时优雅降级为纯 Matplotlib 实现。

### Step 4：执行程序自检与多模态读图闭环（吸收自 `dsh`）
1. **程序自检**：`save_editorial_fig(..., run_qa=True)` 自动调用 `audit_figure(fig)`，双通道（`warnings` + `logging`）拦截缺字方框（判 `FAIL`）、文字越界裁切（`WARN`）与相邻刻度重叠（`WARN`）。
2. **多模态读图终检**：必须实际打开导出的 PNG，逐项核对 `references/pitfalls_and_qa.md` 中的 **12 项读图清单**，尤其严查以下红线：
   - **定义域刻度合法性**：当为显著性括号或注释扩展 `ylim` 时，必须手动截断 `yticks`，禁止显示超出物理/统计定义域的非法刻度（如百分比 > 100% 或概率 < 0）。
   - **图文一致性**：文案描述的标记形状/颜色/线型必须与代码参数一致（如“菱点”必须为 `marker="D"`，而非默认圆点）。
   - **防压线与气泡动态避让**：散点与气泡标注应启用背景同色描边（`apply_text_halo`），气泡偏移须按半径 `sqrt(size)` 动态计算。
3. **局部定点修复**：发现问题只修对应坐标/留白/标签，最多循环 3 轮，绝不推倒重画；修复后重新渲染复核。

### Step 5：交付前核验
- 确认 `pdf.fonttype = 42`、`svg.fonttype = "none"`、`axes.unicode_minus = False` 已生效；
- 确认成图与脚本均写入用户工作目录，未污染只读 `templates/` 目录；
- 确认副标题与脚注中的样本量 $n$、误差口径（SD / SEM / 95% CI）、检验方法均来自代码真实计算而非硬编码编造。

---

## 四、22 套精选模板选型速查表

### ① 时间序列与结构演变（`templates/01_timeseries/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `t1_small_multiple_ghost.py` | 分面淡影小多图 | `time, group (4–9类), value` | 多主体跨时期走势对比 | 3×3 网格高亮单组 + 其余组退为幽灵灰影 + 100 基准线 + 终点圆点直标 |
| `t2_faceted_baseline_area.py` | 柔性基准线分面面积图 | `time, facet, value, baseline` | 增速/温差相对基准线的正负偏离 | `fill_over_baseline` 精确插值正负异色填充 + 多面板共享时间轴 |
| `t3_stacked_evolution_direct.py` | 直标堆叠结构演变 + 剪影对照 | `time, category (3–6类), value` | 总量构成与单类峰谷对照 | 左栏堆叠总览末端直标 + 右栏分面叠加主峰背景剪影 |
| `t4_diverging_time_lollipop.py` | 发散色阶时间棒棒糖 | `year/time, anomaly_value` | 长期年度正负异常值序列 | `Editorial_Div` 连续映射杆与点 + 彩色水平参考线 + 弧线拐点注释 |
| `t5_decompose_balance_state.py` | **三层透叠分项拆解 × 总账平衡 × 状态闭环四格联动** | `time, load/demand, ch1..ch3(含互斥充放), state(SOC/库存)` | **【此类图默认模板】**多通道调度、微网供需平衡、库存补货/水库/收支等需同时展示「拆项出力 + 总供需汇总 + 闭环状态轨迹」的场景（同时内置单面板 3 层透叠函数） | 2×3 非等比联动：上行 a（1×3 共享灰影分面，a3 爱马仕橙实心 `#F26D13` + 深靛紫 `#4B3FA8` 16% 微透描框 + 限值线，零单点空心）+ 左下 b（1 栏总供给 vs 需求平衡，紫凸出带呼应 a3 蓄能）+ 右下 c（2 栏黄金比例状态闭环 + 拱内零碰线指标卡） |

### ② 相关、回归与多维散点（`templates/02_scatter_bubble/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `c1_regression_repel_scatter.py` | 回归拟合 + 防重叠牵引散点 | `x, y, group, entity_label` | 双变量回归关系与重点个体标注 | 半透明深描边散点 + 非线性/OLS 拟合与 95% CI 带 + `repel_labels` 自动牵引 |
| `c2_editorial_callout_scatter.py` | 高叙事定制标注散点 | `x, y, category, highlight_note` | 强调历史里程碑或离群分布 | 背景水平色带分区 + 多处弧线叙事箭头 + 彩色标题替图例 |
| `c3_annotated_bubble_quadrant.py` | 多维气泡四象限图 | `x, y, size, group, label` | 3–4 维综合评估与四象限诊断 | 气泡面积线性映射 + 均值十字虚线 + 象限角标与极值点直标 |
| `c4_overview_zoom_facets.py` | 全局总览 + 局部放大联动画布 | `x, y, cluster, label` | 局部密集簇需要放大看清个体 | `GridSpec` 非等比布局 + 编号框 + `ConnectionPatch` 跨面板放大连线 |

### ③ 排名、差值与哑铃/镜像对比（`templates/03_ranking_diff/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `r1_ordered_mirror_diverging.py` | 有序发散阶梯色带对比图 | `entity, diff_value`（或 `left, right`） | 性别/前后/盈亏双向差值排序 | 阶梯发散背景色带 + 0 轴白线 + 顶部 `rug` 边际密度 + 极值直标 |
| `r2_dumbbell_range_lollipop.py` | 区间哑铃 / 记录演变图 | `entity, start_val, end_val` | 两期配对对比与跨度展示 | 两端双色圆点 + 连线跨度 + 差值 `Δ` 直标 + 全局均值参考线 |
| `r3_editorial_ranked_barh.py` | 经济学人风排序横向条形图 | `category, value` | Top-N 榜单、特征重要性、占比 | 严格降序 + 锁定 `blue_teal` 单向渐变（越大越深）+ 长条内嵌自适应对比度标签 / 短条外置深墨标签 |
| `r4_highlighted_slope_bump.py` | 高亮斜率 / 排名跃迁图 | `entity, period (2–6期), rank/val` | 重点对象排名升降轨迹 | 仅 2–3 条主线加粗着主色，其余退为灰影 + 首尾直标名称与位次 |

### ④ 矩阵热图与极坐标环形（`templates/04_heatmap_polar/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `m1_heatmap_radial_combo.py` | 点阵热图 + 极坐标径向组合 | `entity × component` 占比 + 总量 | 兼顾总量排行与内部结构构成 | `GridSpec` 左右联排 + 共享 `Editorial_Seq` 色条 + 极坐标圆弧总量柱 |
| `m2_custom_circular_barplot.py` | 分组极坐标环形柱状图 | `group, item, value` | 周期性数据或 15–30 项分组排行 | 内圈留白防挤压 + 组间角度间隔 + `place_polar_labels` 防倒置自动旋转 |
| `m3_annotated_comparison_heatmap.py` | 分面/下三角标注相关矩阵热图 | `n × n` 相关矩阵 + p 值矩阵 | 多变量相关性或两组矩阵并排对比 | 隐藏上三角去冗余 + `Editorial_Div` 0 居中 + 格内自适应反色数值与星号 |
| `m4_editorial_2d_contour.py` | 二维核密度等高线分层热图 | `x, y`（大样本连续对） | 大样本联合密度分布防点重叠 | 2D KDE 分层填充 + 柔和等高轮廓 + 顶部/右侧边际密度曲线 |
| `m5_multi_indicator_radar.py` | 多指标综合评价雷达对比图 | `scheme (3–4组) × metric (6–8维)` | TOPSIS / 熵权 / AHP 多方案综合能力对比 | 纯净多边形蛛网 + 半透明填充与差异线型轮廓 + 四象限智能对齐零裁切标签 |

### ⑤ 分布与不确定性（`templates/05_distribution_uncertainty/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `d1_editorial_raincloud.py` | 杂志风云雨图 + 统计检验 | `group (2–5组), value` | 组间分布对比（替代裸均值柱） | 半小提琴 KDE + 极简箱线 + 抖动散点 + 均值菱形直标 + 顶部检验括号 |
| `d2_editorial_ridgeline.py` | 多组重叠山脊密度图 | `ordered_group (5–10组), value` | 跨年份/多组分布形态迁移 | 纵向微重叠 KDE + 画布底色轮廓描边增强层次 + 中位数细竖线 + 左侧直标 |
| `d3_coefficient_forest_plot.py` | 回归系数森林图（双层 CI） | `term, beta, se`（或 `ci_low, ci_high`） | 回归系数、效应量与消融对比 | 50% 粗条 + 95% 细条 + 零效应虚线 + 显著正/负/不显著三色 + 右侧等宽数值表列 |
| `d4_uncertainty_fan_ribbon.py` | 多层次不确定性预测扇形带 | `time, median, q05..q95` + 抽样轨迹 | 时序预测、贝叶斯后验、蒙特卡洛 | 50%/80%/95% 递减透明色带 + 淡抽样轨迹 + 历史实测分界线 + 右端直标 |

---

## 五、Windows / 中文防乱码硬规矩（实测踩坑总结）

1. **严禁依赖 Windows 可变字体（`*-VF.ttf`）渲染粗体**：如 `NotoSansSC-VF.ttf`、`NotoSerifSC-VF.ttf` 在 Matplotlib FreeType 下无法实例化 `wght` 轴，传 `bold` 仍会变极细。`editorial_viz.py` 的 `resolve_font_stacks()` 会自动过滤纯 VF 字体，优先选用具备独立静态 Regular/Bold 字库的 `Source Han Sans SC` / `Microsoft YaHei` + `Georgia` + `Consolas`。
2. **禁止把中文文字放入纯 ASCII `monospace` 块**：`Consolas` 不含中文字符；本库已自动为 `font.monospace` 拼接静态 CJK 兜底字体，但仍建议中文标签走 `sans-serif`、纯数值表列走 `monospace`。
3. **负号与特殊符号**：全主题强制 `axes.unicode_minus = False`，并避免在微软雅黑中使用缺字冷僻符号（如 `↔` 改用 `—`）。


---

## 六、高密度 / 多类别 / 脏数据防崩铁律（实测压测加固）

1. **脏表先过 `ev.sanitize_dataframe(df, group_col=..., value_cols=...)`**：自动去除分类名首尾空格、清理千分位逗号与 `N/A`/`—` 脏文本、去重、剔除零方差常量列，并在发现 `>5×IQR` 极端值或缺失率 `>50%` 时给出告警。
2. **多词条排榜（> 15 项）**：
   - 先调 `ev.aggregate_long_tail(df, label_col, value_col, top_k=15, mode="mean")`：**若尾部内部差异不大**（`CV ≤ 0.45` 或跨度占峰值 `≤ 14%`），合并为「**其余 N 项均值**（附区间 min–max）」稳稳垫底且保住排行单调性；
   - **若尾部内部差异依然显著**（`meta["recommended"] == False`），严禁硬求均值，改用 `ev.adaptive_figsize(len(df))` 动态拉高画布全量展开或分双栏。
3. **万级密集散点 / 强右偏分布（$n > 2000$ 或跨度 $> 50\times$）**：禁止在单张线性散点上硬铺 1 万个不透明点；必须切**对数坐标轴 + 2D KDE 等高线（`M4`）或六边形分箱**，仅叠加关键标注点。
4. **多曲线时序（> 6 条）**：严禁画意大利面条图；强制转 `T1` 分面淡影小多图，或只高亮 Top 2–3 条主线 + 其余退淡灰（`tok["ghost"]`）。
5. **自动文本碰撞与视觉美学终检**：`ev.audit_figure(fig)` 现已覆盖自由文本碰撞（`Overlapping text labels`）及 3 项视觉走样预警（`NONZERO_BAR_BASELINE` / `LARGE_AMBER_FILL` / `RAINBOW_BAR_COLORS`），6 条排版细则与 `T5` 阶梯/描框暗坑见 `references/pitfalls_and_qa.md`（E4/E13–E19）；整批交付前可按需调用 `../plot-inspector/SKILL.md` 做独立视觉审校。
