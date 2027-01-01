---
name: plot-network
description: >-
  关系网络、流向迁移与多集合交集科研绘图 skill（纯 Python Matplotlib + NumPy + NetworkX 离线可跑，零小众包依赖）。
  共享 viz-shared 统一配色与渐变引擎（默认 A 撞色鲜明，次选 B 杂志陶青，备选 C NPG / D Lancet / E Okabe-Ito / F 撞色沉稳；排序渐变统一用 4 套锁定渐变）。
  内置 5 套高频关系与结构模板：多级桑基图/冲击图（Sankey / Alluvial）、关系和弦图（Chord Diagram）、UpSet 集合交集图（科学替代 3–8 组韦恩图）、共现/关联社区网络图（NetworkX 社区聚类 + 中心性）、层级嵌套矩形树图（Squarified Treemap）。
  Use when 用户需要绘制多对多数据流向的桑基图/冲击图（如地区→渠道→品类、能源/贸易/人群转移）、和弦图、UpSet 交集图（或多组韦恩替代图）、共现网络/关系网络/社区图、或层级占比矩形树图。
  Do NOT use for 常规杂志风统计单图（用 plot-editorial）、经典单变量/回归诊断/生存分析/多面板拼版（用 plot-sci）、机器学习 ROC/SHAP/泰勒图（用 plot-ml）、多元降维/Mantel/三元图/SEM（用 plot-multivar）、样本清洗流失筛选/分层管道/因果DAG/步骤卡片/算法伪代码框（用 plot-diagram）或解析数学难题（用 plot-wolfram）。
---

# Network, Flow & Set Viz Skill（关系网络、流向迁移与集合交集）

面向 **流量迁移分析、实体关联网络、多集合交集比较与层级构成汇报** 的专项可视化工作流。全部模板共享 `../viz-shared/viz_core.py`：
- **配色体系**：默认 **A `contrast_vivid`（撞色鲜明）**，次选 **B `editorial`（杂志陶青）**，支持一键切换 **C `npg` / D `lancet` / E `okabe_ito` / F `contrast_calm`**。
- **排序渐变体系**：全库仅保留 4 套单渐变（主力：`blue_teal` 蓝青、`pomegranate` 石榴红；备选：`ink_gray` 烟墨灰、`forest_gold` 绿黄）；像 UpSet 这类包含多面板排序柱的图形，全图统一用同一种渐变。
- **纯 Python 离线零外挂**：无需安装 `pyCirclize`、`UpSetPlot`、`squarify`、`pySankey`，全部基于 Matplotlib + NumPy + NetworkX 精确几何与拓扑算法实现，导出前自动执行 `audit_figure` 拦截缺字、裁切与刻度重叠，输出 300 DPI PNG + 文字可编辑 PDF/SVG。

---

## 一、与其它画图 Skill 的分流边界

| 场景 | 使用哪个 Skill |
|---|---|
| 桑基/冲击图、关系和弦图、UpSet 集合交集图、共现社区网络、层级嵌套矩形树图 | **本 Skill (`plot-network`)** |
| 样本清洗/队列剔除流失图、分层管道框架、因果 DAG / 概率图、3–5 步卡片、学术三线伪代码框 | `plot-diagram` |
| 常规杂志风统计单图（时序、散点回归、排名、热图、云雨/山脊/森林图） | `plot-editorial` |
| 顶刊多面板拼版（a/b/c/d）、回归诊断四联、Bland-Altman、KM 生存、火山图、配对估算 | `plot-sci` |
| 机器学习评估（ROC/PR、混淆矩阵、泰勒图、学习曲线、SHAP、PDP/ICE、消融/龙卷风） | `plot-ml` |
| 多元统计（PCA 置信椭圆、分层聚类热图、Mantel 网络相关热图、三元图、SEM） | `plot-multivar` |

---

## 二、5 套精选模板速查表（`templates/`）

| 模板文件 | 图型名称 | 核心算法/视觉特性 | 适用场景 |
|---|---|---|---|
| `nf1_sankey_alluvial.py` | 多级桑基图 / 冲击图（Sankey） | 三次贝塞尔平滑丝带 + 多级流向守恒布局 + 节点占比直标 + 主路径高亮 | 能源/资金/流量/人群状态跨阶段迁移 |
| `nf2_chord_diagram.py` | 关系和弦图（Chord Diagram） | 环形扇区 + 外圈防倒置自动旋转标签 + 二次贝塞尔半透明流向弦（免装 `pyCirclize`） | 区域间迁徙、贸易往来、多主体双向流转 |
| `nf3_upset_intersections.py` | UpSet 集合交集图 | 上方 `blue_teal` 渐变交集柱 + 下方点阵连线矩阵 + 左侧同系单集合规模柱（免装 `UpSetPlot`） | 3–8 组集合交集分析（完胜多组韦恩图） |
| `nf4_community_network.py` | 共现 / 关联社区网络图 | `networkx` 社区分区 + 柔和社区光晕底圈 + 节点大小映射度中心性 + 弧形边权与描边直标 | 关键词共现、文献/物种/企业关联网络 |
| `nf5_treemap_hierarchy.py` | 层级嵌套矩形树图（Treemap） | 纯 Python Squarified 布局（免装 `squarify`）+ 一级分类色区 + 二级同系明度递减直标 | 预算构成、行业细分、嵌套层级占比（替代多环饼图） |

---

## 三、标准调用方式

模板只读不覆盖，始终复制到任务目录并替换为真实流量/邻接表/集合数据：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "viz-shared"))
import viz_core as vc

ctx = vc.apply_sci_theme(palette="contrast_vivid", skin="white", lang="zh")  # 默认 A 撞色鲜明
report = vc.save_pub_fig(fig, "outputs/nf_fig", formats=("png", "pdf"), dpi=300, ctx=ctx)
```


## 四、多节点 / 长尾结构防崩铁律

1. **高密度社区网络（`nf4`，节点数 > 25）**：严禁强行给全部节点贴标签！模板已内置门控：`len(G) > 25` 时自动仅标注**各社区加权度 Top 3–4 枢纽节点**，其余节点以社区颜色与大小呈现结构，并在右下角说明口径。
2. **帕累托长尾矩形树图（`nf5`，多于 20 格或存在 < 1.5% 极小格）**：
   - 严禁在面积过小格子内硬塞长中文名！模板已内置**格子尺寸门控**（宽/高不足时仅显示百分比或自动隐藏，窄父标题自动截断）；
   - 同一父类下 `< 1.5%` 的碎尾项可用 `vc.aggregate_long_tail(..., mode="sum", min_share=0.015)` 归并为「其余 N 项合计」（组成占比属可加量，适用 `mode="sum"`）。
3. **多集合 UpSet（`nf3`，6–8 集合）**：交集组合数自动截断 **Top 20**，左侧集合条与点阵之间的标签槽宽按**最长集合名动态拉伸**，防止长集合名压在横柱上。
4. **多节点偏态桑基（`nf1`，> 15 节点）**：中列节点标签强制开启 `vc.apply_text_halo`，小流量碎片可按阈值合并为「其他」减少流带交叉。
