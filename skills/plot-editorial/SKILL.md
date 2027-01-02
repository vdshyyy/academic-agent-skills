---
name: plot-editorial
description: 常规论文、Word 报告与 PPT 汇报的默认静态统计图技能（22 套离线 Matplotlib 模板 + 12 类 plot_cli.py 真数据快车道 + 自动 QA）：覆盖时序/T5 四格闭环、相关回归/气泡、排名/哑铃/斜率、热图/雷达/2D KDE、云雨/山脊/森林/扇形带。Use FIRST for general static charts. Do NOT use for 顶刊诊断拼版（plot-sci）、ML/SHAP（plot-ml）、降维/Mantel/SEM（plot-multivar）、桑基/UpSet/网络（plot-network）、流程/因果DAG/伪代码框（plot-diagram）或解析数学难题（plot-wolfram）。
---

# Editorial Stat Viz Skill（纯 Python 现代杂志风统计绘图）

纯 Python（Matplotlib 底座 + `viz-shared` 统一六系配色与机械 QA）产出媲美《经济学人》《金融时报》与顶刊水准的**现代杂志风静态统计图**。默认 **A 撞色鲜明**（次选 **B 杂志陶青**）+ **4 套锁定单向渐变**（`blue_teal` / `pomegranate` / `ink_gray` / `forest_gold`）+ 三档画布皮肤（`editorial_white` / `editorial_warm` / `editorial_dark`）+ **22 套离线参数化模板**。

## 一、明确边界与硬性禁止项

- **覆盖 5 大类**：① 时序与结构（含 `T5` 四格闭环）· ② 相关/回归/气泡 · ③ 排名/差值/哑铃/斜率 · ④ 热图/雷达/2D KDE · ⑤ 云雨/山脊/森林/预测扇形带。
- **硬性禁区**：禁止 3D 统计图、禁止饼图/环形占比饼、禁止双 Y 轴、禁止 $n < 30$ 用裸均值柱掩盖分布、禁止 `jet`/`rainbow` 与红绿对比、禁止超出定义域的非法刻度（如百分比 > 100%）、禁止图文标记错配。
- **排序 vs 聚焦配色铁律**：排序/序贯柱状图用 4 套锁定单向渐变（**严格越高越深**）；突出/聚焦对比用 **1 主色高亮 + 其余退灰**，绝不混涂彩虹杂色。
- **分流边界**：顶刊多面板/经典诊断 → `plot-sci`；ML 评估/SHAP → `plot-ml`；PCA/Mantel/SEM → `plot-multivar`；桑基/UpSet/网络 → `plot-network`；学术框架/DAG/伪代码 → `plot-diagram`；奇点/隐函数/相图 → `plot-wolfram`。

## 二、快车道 CLI vs 22 套模板路由

> **⚡ 高频单图免改源码快车道（`../viz-shared/plot_cli.py`，12 类真数据 CLI）**：
> ```bash
> python ../viz-shared/plot_cli.py raincloud --csv cleaned.csv --group group --value daily_cost_yuan --stats stat_result.json --out out/fig1 --strict-qa
> python ../viz-shared/plot_cli.py ranked-bar --csv scores.csv --label scheme --value score --mode sort --out out/fig2 --strict-qa
> python ../viz-shared/plot_cli.py scatter-reg --csv data.csv --x x1 --y y --out out/fig3 --strict-qa
> ```
> 复杂杂志叙事版式（如 `T5` 三层透叠四格闭环、`D4` 预测扇形带、`C4` 全局放大联动）再按 [`references/template_catalog.md`](references/template_catalog.md) 复制 `templates/` 改写。

## 三、标准五步工作流

1. **锁定画布皮肤**：Word/论文默认 `editorial_white`（`#FFFFFF`）；浅色 PPT/插页用 `editorial_warm`（配 `card_border=True`）；深色 PPT 用 `editorial_dark`。
2. **前置核查真实数据与样本量**：先读真实 CSV/XLSX 核对列名、$n$ 与量纲；$n < 10$ 用原始点图，$10 \le n < 30$ 叠原始点（`D1`），分组 $> 6$ 改 `T1` 分面或仅高亮 2–3 条主线。
3. **调用 `scripts/editorial_viz.py` 核心组件**（只读模板，代码写入用户工作目录）：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path("<SKILL_ROOT>/scripts")))

import matplotlib.pyplot as plt
import editorial_viz as ev

ctx = ev.apply_theme("editorial_white", palette="contrast_vivid", lang="zh")
tok, sem = ctx["tokens"], ctx["semantic"]

fig, ax = plt.subplots(figsize=(9.2, 5.8))
fig.subplots_adjust(left=0.08, right=0.84, top=0.78, bottom=0.14)
ev.style_minimal_axes(ax, theme_ctx=ctx, grid_axis="y")
# 常用辅助：sequential_bar_colors / fill_over_baseline / add_direct_end_labels /
# add_curved_callout / repel_labels / place_bubble_labels / apply_text_halo
ev.add_editorial_header(fig, title="<新能源>增速自 2021 年起领跑<传统制造>",
                        subtitle="季度景气指数（2018 Q1 = 100）",
                        highlights=[{"color": sem["accent"]}, {"color": sem["primary"]}], theme_ctx=ctx)
ev.add_editorial_footer(fig, source="数据来源：...", note="制图口径：n=33", theme_ctx=ctx)
report = ev.save_editorial_fig(fig, "outputs/chart_01", formats=("png", "pdf"), dpi=300, theme_ctx=ctx, run_qa=True)
```

4. **双闭环质检**：`save_editorial_fig(..., run_qa=True)` 代理 `viz_core.audit_figure` 拦截缺字/mathtext 豆腐块（FAIL）与碰撞/非零柱底/大面积琥珀黄/彩虹柱（WARN）；导出后**必须打开 PNG 目检**（12 项读图清单见 [`references/pitfalls_and_qa.md`](references/pitfalls_and_qa.md)，整批终检可呼出 `../plot-inspector/SKILL.md`），局部定点修复最多 3 轮。
5. **交付核验**：确保 `pdf.fonttype = 42`、`svg.fonttype = "none"`、`axes.unicode_minus = False`，所有副标题/脚注数值来自真实计算。

## 四、按需查阅（Progressive Disclosure）

| 需求 | 参考文档 |
|---|---|
| 22 套离线模板速查表、高密度/长尾聚合与 Windows 静态粗体细则 | [`references/template_catalog.md`](references/template_catalog.md) |
| 避坑红线、T5 阶梯/描框规范与 12 项多模态读图清单 | [`references/pitfalls_and_qa.md`](references/pitfalls_and_qa.md) |
| 本地交互式画廊（含模拟纯白 Word 纸面实测区） | `showcase_gallery.html` |
