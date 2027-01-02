# `plot-editorial` 22 套精选模板选型速查与高密度防崩细则

> 本文件由 `../SKILL.md` 下沉，按需查阅。模板只读不覆盖，始终复制到用户任务目录修改。

## 一、22 套精选模板选型速查表

### ① 时间序列与结构演变（`templates/01_timeseries/`）
| 模板文件 | 名称 | 必需数据结构 | 适用场景 | 核心视觉技巧 |
| :--- | :--- | :--- | :--- | :--- |
| `t1_small_multiple_ghost.py` | 分面淡影小多图 | `time, group (4–9类), value` | 多主体跨时期走势对比 | 3×3 网格高亮单组 + 其余组退为幽灵灰影 + 100 基准线 + 终点圆点直标 |
| `t2_faceted_baseline_area.py` | 柔性基准线分面面积图 | `time, facet, value, baseline` | 增速/温差相对基准线的正负偏离 | `fill_over_baseline` 精确插值正负异色填充 + 多面板共享时间轴 |
| `t3_stacked_evolution_direct.py` | 直标堆叠结构演变 + 剪影对照 | `time, category (3–6类), value` | 总量构成与单类峰谷对照 | 左栏堆叠总览末端直标 + 右栏分面叠加主峰背景剪影 |
| `t4_diverging_time_lollipop.py` | 发散色阶时间棒棒糖 | `year/time, anomaly_value` | 长期年度正负异常值序列 | `Editorial_Div` 连续映射杆与点 + 彩色水平参考线 + 弧线拐点注释 |
| `t5_decompose_balance_state.py` | **三层透叠分项拆解 × 总账平衡 × 状态闭环四格联动** | `time, load/demand, ch1..ch3(含互斥充放), state(SOC/库存)` | **【此类图默认模板】**多通道调度、微网供需平衡、库存补货/水库/收支等需同时展示「拆项出力 + 总供需汇总 + 闭环状态轨迹」的场景 | 2×3 非等比联动：上行 a（1×3 共享灰影分面，a3 爱马仕橙实心 `#F26D13` + 深靛紫 `#4B3FA8` 16% 微透描框 + 限值线，零单点空心）+ 左下 b（1 栏总供给 vs 需求平衡，紫凸出带呼应 a3 蓄能）+ 右下 c（2 栏黄金比例状态闭环 + 拱内零碰线指标卡） |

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

## 二、高密度 / 多类别 / 脏数据防崩与 Windows 字体细则

1. **脏表先过 `ev.sanitize_dataframe(df, group_col=..., value_cols=...)`**：自动去空格、清理千分位与伪缺失词、剔除零方差常量列并告警极端值。
2. **多词条排榜（> 15 项）**：先调 `ev.aggregate_long_tail(df, label_col, value_col, top_k=15, mode="mean")`；若尾部差异显著（`meta["recommended"] == False`），改用 `ev.adaptive_figsize(len(df))` 全量展开或分双栏。
3. **万级密集散点 / 强右偏分布（$n > 2000$ 或跨度 $> 50\times$）**：禁止单张线性散点硬铺，切对数坐标轴 + 2D KDE 等高线（`M4`）或 hexbin。
4. **多曲线时序（> 6 条）**：严禁意大利面条图，改 `T1` 分面淡影小多图或只高亮 Top 2–3 条主线。
5. **Windows 可变字体防塌陷**：`resolve_font_stacks()` 自动过滤 `*-VF.ttf`（Matplotlib FreeType 下无法实例化粗体轴），优先静态 Regular/Bold 字体；全主题强制 `axes.unicode_minus = False`，`pdf.fonttype = 42`，`svg.fonttype = "none"`。
