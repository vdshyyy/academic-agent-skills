---
name: plot-diagram
description: 统计学与科研论文专用「5 类出版级学术图」生成引擎（彻底替代陈旧的“方框+菱形+箭头”传统流程图）。严格按场景决策树输出 5 类高清矢量 HTML/SVG + 300 DPI PNG：([1] 样本清洗与队列流失图 Cohort Attrition Flow、[2] 分层管道架构图 Layered Pipeline、[3] 纯理论因果有向无环图 Causal DAG / 概率图模型 PGM / 状态空间图、[4] 3–5 步极简步骤卡片 Step Timeline、[5] 学术三线伪代码框 Academic Pseudocode Box）。默认锁定 B 杂志陶青配色与 JASA/Biometrika 极简学术版面。Use when the user asks for a flowchart, pipeline diagram, research framework, sample attrition/cleaning/cohort exclusion flow, theoretical causal DAG, state-space/PGM diagram, step timeline, or algorithm pseudocode box. Do NOT use for general data-driven multi-to-multi Sankey/Alluvial flow diagrams (use plot-network), empirical SEM path diagrams with fitted coefficients/R² (use plot-multivar), or statistical data plots (use plot-editorial / plot-sci / plot-ml).
---

# Plot-Diagram — 统计学与科研 5 类学术图引擎

> **铁律**：面对“流程图 / 步骤图 / 处理流 / 算法图 / 框架图”需求，**坚决禁止**绘制陈旧杂乱的传统“方框 + 菱形 + 乱飞箭头”流程图。先过下方 5 分流决策树，精准匹配最适合的一种（或组合），再用 `scripts/academic_diagrams.py` 直接生成高清矢量 HTML + 300 DPI PNG，**交付前必须打开 PNG 视觉目检**。

---

## 一、核心 5 分流决策树（何时选哪一类）

| # | 用户场景特征 | 强制选型 (`type`) | 渲染引擎与配色 |
|---|---|---|---|
| **1** | **样本量、数据清洗、缺失值剔除、队列筛选、训练/验证/测试集划分**（含数值与流失比例） | **`cohort_sankey`**<br>样本流失桑基图 | 本 Skill `scripts/academic_diagrams.py`（线性筛选+末端划分，杂志 B 配色）；复杂多级交叉流向转 `../plot-network/SKILL.md` |
| **2** | **端到端实验框架、数模总体技术路线、多阶段数据→预处理→特征→建模→诊断架构** | **`layered_pipeline`**<br>分层管道架构图 | 本 Skill `scripts/academic_diagrams.py`（**B 杂志陶青**分层卡片 + 极细居中竖向箭头，零交叉线） |
| **3** | **变量因果关系、混杂控制、中介效应、工具变量、贝叶斯层级、SMC 状态空间 / 概率图模型** | **`causal_dag`**<br>因果 DAG / PGM | 本 Skill `scripts/academic_diagrams.py`（**JASA / Biometrika 极简黑白** + 实线因果/虚线混杂 + 底部识别条件框） |
| **4** | **3–5 步线性研究进度、单向无分支工作流、论文引言概述 / 答辩 PPT** | **`step_timeline`**<br>极简步骤卡片 | 本 Skill `scripts/academic_diagrams.py`（`01–05` 大号序号 + **B 杂志陶青**同色系渐进卡片，仅限 2–5 步） |
| **5** | **数学公式更新、循环迭代、条件判断分支、MCMC / SMC 粒子滤波、Bootstrap、优化求解** | **`pseudocode`**<br>学术三线伪代码框 | ① 独立高清图：本 Skill `scripts/academic_diagrams.py`（`\toprule/\midrule/\bottomrule` + 行号 + 加粗关键字 + 右对齐 `▷` 注释）；<br>② 嵌入 Word 需可编辑公式：联动 `../office-word/SKILL.md` 生成原生三线表 + OMML 公式 |

---

## 二、锁定配色与反模式红线

### 配色锁定（与 `viz-shared/viz_core.py` 同步）
- **`cohort_sankey` / `layered_pipeline` / `step_timeline`**：统一锁定 **B 杂志陶青（Editorial）**——`#264653`（深海青）、`#457B9D`（钢青蓝）、`#2A9D8F`（雅致青绿）、`#D99B26`（暖金赭）、`#C8553D`（陶土赤橙，兼作剔除流失强调色）、`#6D597A`（暮紫灰）；纯白背景，极细 `1px #CBD5E1` 边框，不加浮夸阴影。
- **`causal_dag` / `pseudocode`**：**JASA / Biometrika 顶刊纯白纸面极简风**——黑白高对比为主，仅在关键节点/右对齐 `▷` 注释点缀深海青 `#264653`，隐变量/偏倚虚线点缀陶土橙 `#C8553D`。

### 坚决禁止的反模式
1. **严禁**用菱形框画 `if/else` 循环与数学迭代——凡含循环、抽样、梯度或权重更新，**强制转 `[5] pseudocode`**。
2. **严禁**只用纯文字描述数据清洗流失过程——凡涉及样本量过滤与剔除，**强制转 `[1] cohort_sankey`**。
3. **严禁**使用高饱和彩虹色、立体 3D 渐变块、粗黑大箭头或乱穿交叉连线。
4. **严禁**在卡片里堆长段落话痨导致 Word 印刷字号发糊：遵守下方 **A4 物理可读字号与信息密度硬约束**。
5. **严禁**跳过视觉目检：每次生成 PNG 后必须用 `read_file` 实际打开查看文字裁切、公式上下标、箭头落点与留白；嵌入 Word 后须目检整页 A4 渲染效果。

---

## 三、A4 论文物理可读字号、防话痨密度与 Word 插图硬约束

默认采用 `--preset paper`（针对 A4 15 cm 版芯 1:1 物理映射，`740–820 px` 逻辑画布），确保放进 Word 后**主正文折合 ≥ 8.0–8.9 pt、辅助标签/注释 ≥ 7.2–8.0 pt**；做 16:9 宽屏 PPT 时才传 `--preset slide`。

1. **论文插图默认去重标题**：插入带下方 Word 图注（如“图 1 ...”）的论文时，Spec 中**推荐设置 `"hide_header": true`**，避免图内大标题与下方图注重复浪费 1 cm 纵向高度。
2. **防话痨密度红线**（脚本会自动打印 `[DENSITY WARN]` 与 `A4@15cm` 等效印刷字号）：
   - `layered_pipeline`：总层数 ≤ 5 层，每层 **2–3 张卡**；**单卡 `detail` ≤ 32 字（1–2 行极简短语 + 关键公式/数值）**，`tag` ≤ 18 字符（短词/核心参数，忌塞长公式）。
   - `step_timeline`：2–5 步，每条 bullet ≤ 16 字。
   - `pseudocode`：总行数建议 ≤ 16 行，单行代码 + 右侧注释控制在合理长度避免折行挤压。
3. **下游 `office-word` / `math-writer` 插图尺寸红线**：
   - 框架图、管道图、伪代码框插入 A4 Word 时，**按满版芯宽度 `width_cm = 14.8–15.2 cm` 插入**；
   - **严禁设过小的 `max_h_cm`（如 `8.5–9.5 cm`）把纵向大图强行压窄**（否则左右大留白、字号被二次腰斩）；纵向框架图/伪代码框的 `max_h_cm` 应放宽至 **`14.5–17.5 cm`**，通过精简卡片文字和 `hide_header: true` 自然控高。

---

## 四、标准执行命令

编写 JSON 规格文件 `spec.json`（格式见 `scripts/academic_diagrams.py` 内置 `DEMO_SPECS`），一键输出 `.html` + 300 DPI 裁剪 `.png`（自动打印 A4 等效印刷字号与密度体检）：

```powershell
python "<SKILLS_DIR>\plot-diagram\scripts\academic_diagrams.py" --spec "<path/to/spec.json>" --out "<output_stem>" --preset paper
```

一次性查看/复现全部 5 类标准样张：

```powershell
python "<SKILLS_DIR>\plot-diagram\scripts\academic_diagrams.py" --demo-all --out-dir "<SKILLS_DIR>\plot-diagram\showcase"
```

> 多面板拼版（将两张或多张生成图拼成 183 mm 双栏 `a / b` 组合图）仍可调用同目录 `scripts/compose_panels.py`。

---

## 五、5 类 JSON 规格要点速查

1. **`cohort_sankey`**：必填 `total`、`stages`（每步含 `label`、`n` 及可选 `excluded: {label, n}`），可选末端 `splits`（`[{label, n, color}]`）。
2. **`layered_pipeline`**：必填 `layers`（每层含 `code`、`title`、可选 `note`/`out_label` 与 `modules: [{name, tag, detail}]`，每层建议 2–4 个模块）。
3. **`causal_dag`**：必填 `nodes`（`id, x, y, symbol, name, role`，`role` 支持 `exposure/outcome/mediator/confounder/instrument/unobserved/observed/latent`）、`edges`（`from, to, kind: causal|confound|unobserved, curve, label`）与可选底部 `notes`（识别条件/效应分解式）。
4. **`step_timeline`**：必填 `steps`（2–5 项，每项含 `num`、`phase`、`title`、`bullets` 3–4 条）。
5. **`pseudocode`**：必填 `alg_num`、`title`、`input`、`output`、`lines`（每行含 `indent`、`code` 支持 `**关键字**` 与 `_{下标}/^{上标}/\sim/\propto/\hat{}/\tilde{}/\sum` 等轻量 LaTeX 符号、以及可选右对齐 `comment`）。
