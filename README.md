# Academic Workbench Skills (`academic-workbench-skills`)

一套面向**高校课程论文、毕业设计、数学建模与科研日常**的**中文人机协同（Human-in-the-Loop）学术工作台技能套件**——共 **17 个活跃 Skill + 2 个静默共享库**，遵循开放 [Agent Skills](https://agentskills.io/) 标准（`SKILL.md`），兼容 **Antigravity、Claude Code、Codex、Cursor** 等主流 Agent。

> **核心理念**：人负责把控选题思路、数学模型与学术判断；确定性脚本负责兜底脏表体检清洗、统计诊断、高审美论文绘图、中文原生 Word OMML / PPT 排版与数值一致性核对——把最容易让 AI 静默翻车的工程脏活锁进代码护栏里。

- **开箱核心优势**：中文学术场景原生友好（原生可编辑 Word OMML 公式、GB/T 7714 文献、中文三线表、中文字体防缺字与 PPT 排版）· 54 套离线科研绘图模板 + **12 类真数据一行出图 CLI** · **7 大统计推断子命令** + 跨模块 SHA-256 数据指纹防错配 · Ubuntu + Windows 双平台 CI（28 项单元与统计真值反例单测、54 套模板冒烟、6 阶段真 `.docx`/`.pptx` 闭环）+ 完整 PDE 动边界数模零版权一键复现工程。
- **定位与非目标（Scope & Non-Goals）**：
  - ✅ **最适合**：课程论文/实验报告、毕业论文辅助、数学建模训练与工程复现、高质量科研绘图与中文 Office 学术排版；
  - ⚠️ **不是什么**：本套件是**人机协同效率工具箱**，**并非**“无人工复核的自动科研系统”，也不能替代研究者对模型创新性、统计口径与学术结论的独立复核（正式期刊投稿或复杂实证研究请务必结合领域知识人工把关）。

---

## 一、技能全家福（17 Active + 2 Silent Shared Libraries）

### 1. 视觉、科研绘图与审图全家桶（8 Skills + `viz-shared`）
统一共享 `skills/viz-shared/viz_core.py` 配色/渐变/机械预警引擎与 **`skills/viz-shared/plot_cli.py`（12 类高频单图免改源码真数据 CLI：`raincloud` / `ranked-bar` / `tornado` / `scatter-reg` / `reg-diag` / `km` / `roc-pr` / `pca` / `heatmap` / `forest` / `dumbbell` / `grouped-bar`，支持直读 `stat_suite.py` `compare2`/`paired`/`regress` JSON 与 SHA-256 指纹核验）**，自动视觉质检输出 300 DPI PNG + 可编辑 PDF/SVG：

| Skill | 定位与覆盖场景 |
|---|---|
| [`plot-editorial`](skills/plot-editorial/SKILL.md) | **日常首选**：现代杂志风静态统计图（**22 套离线模板**：含新增 `T5` 三层透叠分项拆解 × 总账平衡 × 状态闭环四格联动，覆盖时序、回归散点、哑铃/斜率/排名、热图/雷达、半边云雨/山脊/森林/预测扇形带） |
| [`plot-sci`](skills/plot-sci/SKILL.md) | **顶刊多面板 & 经典统计诊断**：a/b/c/d 非等比拼版、回归四联诊断、Bland-Altman、KM 生存曲线+风险表、火山图、配对估算、自动显著性括号 |
| [`plot-ml`](skills/plot-ml/SKILL.md) | **机器学习评估 & XAI**：多模型 ROC+PR、混淆矩阵+校准、泰勒图、学习/验证曲线、SHAP 蜂群与交互矩阵、1D/2D PDP/ICE、消融与 `ml8` 敏感性龙卷风 |
| [`plot-multivar`](skills/plot-multivar/SKILL.md) | **多元统计与降维**：PCA/PCoA/RDA 置信椭圆双标/三标、Clustermap 分层聚类热图、Mantel 网络热图、双指标三角热图、三元图、碎石载荷、实证 SEM 路径 |
| [`plot-network`](skills/plot-network/SKILL.md) | **关系网络与多对多流向**：多级桑基/冲击图、关系和弦图、UpSet 集合交集、NetworkX 社区网络、矩形树图 |
| [`plot-diagram`](skills/plot-diagram/SKILL.md) | **5 类统计学学术图引擎**（彻底替代传统“方框+菱形+箭头”流程图，支持 `--preset paper` A4 15 cm 物理字号自检）：① 样本清洗队列流失图、② 分层管道架构图、③ 纯理论因果 DAG / PGM 状态空间图、④ 3–5 步极简卡片、⑤ 学术三线伪代码框 |
| [`plot-wolfram`](skills/plot-wolfram/SKILL.md) | **高难解析数学图兜底**：仅在含奇点/渐近线、隐函数、复杂 3D 曲面、ODE 相图或需符号求导标注时调用本机 Mathematica / WolframScript |
| [`plot-inspector`](skills/plot-inspector/SKILL.md) | **独立视觉审美检察员（新增）**：跨场景多模态读图终检统计图 PNG / Word 渲染页 / PPT 页，锁死 9 条视觉 P0 红线与 P1 图型错配/结构性太空防误杀白名单，最多打回 1 轮快闪防烧额度 |

#### 🏆 实战盲测成图精选（2026 国赛 B 题 × C 题 · 零历史记忆独立直出 8 张）

> 以下 8 张论文正图均由**零对话记忆的独立 Agent** 仅读取本仓库最新版 Skill 与真实计算结果从零编写脚本生成，并一次性通过 `viz_core` 自动 QA 与 `plot-inspector` 视觉目检（`P0=0, P1=0`）。

<details open>
<summary><b>📡 2026 CUMCM B 题（几何定位与在线黑盒仿真 · 4 张精选）</b></summary>
<p align="center">
  <img src="docs/previews/showcase_cumcm/cumcm_b_01_blindzone_heatmap.png" width="48%" alt="B1: 180° Critical Diverging Blind-Zone Heatmap" />
  <img src="docs/previews/showcase_cumcm/cumcm_b_02_minimax_pareto.png" width="48%" alt="B2: Minimax Diameter Contour & Pareto Frontier" />
</p>
<p align="center">
  <img src="docs/previews/showcase_cumcm/cumcm_b_03_jung_raincloud_3panel.png" width="48%" alt="B3: Jung Ratio D1 Raincloud, Sequential Bar & Sensitivity" />
  <img src="docs/previews/showcase_cumcm/cumcm_b_04_flanking_microscope.png" width="48%" alt="B4: 25-Station Dual-Ring Trajectory & Convex-Cone Dissection" />
</p>
</details>

<details open>
<summary><b>⚡ 2026 CUMCM C 题（微网随机滚动优化 · 4 张精选）</b></summary>
<p align="center">
  <img src="docs/previews/showcase_cumcm/cumcm_c_01_error_decay_raincloud.png" width="48%" alt="C1: PV Forecast Error Horizon Decay & D1 Half-Violin Raincloud" />
  <img src="docs/previews/showcase_cumcm/cumcm_c_02_rolling_mpc_alert.png" width="48%" alt="C2: 4-Stage Rolling MPC, Rare Alert Band & SOC Feedback" />
</p>
<p align="center">
  <img src="docs/previews/showcase_cumcm/cumcm_c_03_hexbin_price_regime.png" width="48%" alt="C3: 52,560-Point Hexbin Density & Asymmetric Weekly Price Regimes" />
  <img src="docs/previews/showcase_cumcm/cumcm_c_04_price_assimilation_risk.png" width="48%" alt="C4: Intraday Price Assimilation & Penalty Multiplier Response" />
</p>
</details>

#### 模板画廊精选（26 张离线模板实拍成图）

<p align="center">
  <img src="docs/previews/ed_raincloud.png" width="48%" alt="Editorial Raincloud" />
  <img src="docs/previews/ml_shap_beeswarm.png" width="48%" alt="SHAP Beeswarm & Bar" />
</p>
<p align="center">
  <img src="docs/previews/mv_mantel.png" width="48%" alt="Mantel Network Heatmap" />
  <img src="docs/previews/nf_sankey.png" width="48%" alt="Multi-level Sankey Flow" />
</p>

<details open>
<summary><b>📐 展开查看：<code>plot-diagram</code> 统计学 5 类出版级学术图（5 张）</b></summary>
<p align="center">
  <img src="skills/plot-diagram/showcase/01_cohort_sankey.png" width="48%" alt="Cohort Attrition Flow" />
  <img src="skills/plot-diagram/showcase/02_layered_pipeline.png" width="48%" alt="Layered Pipeline" />
</p>
<p align="center">
  <img src="skills/plot-diagram/showcase/03_causal_dag.png" width="48%" alt="Causal DAG / PGM" />
  <img src="skills/plot-diagram/showcase/05_pseudocode_smc.png" width="48%" alt="Academic Pseudocode Box" />
</p>
<p align="center">
  <img src="skills/plot-diagram/showcase/04_step_timeline.png" width="96%" alt="Step Timeline Cards" />
</p>
</details>

<details>
<summary><b>🎨 展开查看：<code>plot-editorial</code> 现代杂志风常规统计图（精选 5 张 / 共 22 模板，含全新 T5 四格闭环）</b></summary>
<p align="center">
  <img src="docs/previews/ed_t5_decompose_balance.png" width="96%" alt="T5: Decompose-Balance-State 4-Panel Dashboard" />
</p>
<p align="center">
  <img src="docs/previews/ed_raincloud.png" width="48%" alt="Raincloud Plot" />
  <img src="docs/previews/ed_fan_ribbon.png" width="48%" alt="Uncertainty Fan Ribbon" />
</p>
<p align="center">
  <img src="docs/previews/ed_dumbbell.png" width="48%" alt="Dumbbell Range Comparison" />
  <img src="docs/previews/ed_bubble_quadrant.png" width="48%" alt="Annotated Bubble Quadrant" />
</p>
</details>

<details>
<summary><b>🔬 展开查看：<code>plot-sci</code> 顶刊多面板拼版与经典统计诊断（精选 4 张 / 共 8 模板）</b></summary>
<p align="center">
  <img src="docs/previews/sci_multipanel.png" width="48%" alt="Asymmetric Multi-panel Figure" />
  <img src="docs/previews/sci_reg_diag.png" width="48%" alt="4-Panel Regression Diagnostics" />
</p>
<p align="center">
  <img src="docs/previews/sci_km_survival.png" width="48%" alt="Kaplan-Meier Survival + Risk Table" />
  <img src="docs/previews/sci_volcano.png" width="48%" alt="Volcano Effect-Significance Plot" />
</p>
</details>

<details>
<summary><b>🤖 展开查看：<code>plot-ml</code> 机器学习评估、SHAP 与敏感性龙卷风（精选 4 张 / 共 10 模板）</b></summary>
<p align="center">
  <img src="docs/previews/ml_roc_pr.png" width="48%" alt="ROC + PR Combo with 95% CI" />
  <img src="docs/previews/ml_taylor.png" width="48%" alt="Taylor Diagram" />
</p>
<p align="center">
  <img src="docs/previews/ml_shap_beeswarm.png" width="48%" alt="SHAP Bar + Beeswarm" />
  <img src="docs/previews/ml_tornado.png" width="48%" alt="Ablation & Tornado Sensitivity" />
</p>
</details>

<details>
<summary><b>🧬 展开查看：<code>plot-multivar</code> 多元降维、Mantel 与实证 SEM（精选 4 张 / 共 9 模板）</b></summary>
<p align="center">
  <img src="docs/previews/mv_pca_biplot.png" width="48%" alt="PCA Biplot + 95% Ellipse" />
  <img src="docs/previews/mv_mantel.png" width="48%" alt="Mantel Network Heatmap" />
</p>
<p align="center">
  <img src="docs/previews/mv_split_corrmat.png" width="48%" alt="Split-Diagonal Correlation Matrix" />
  <img src="docs/previews/mv_sem_path.png" width="48%" alt="SEM Path & Mediation Decomposition" />
</p>
</details>

<details>
<summary><b>🕸️ 展开查看：<code>plot-network</code> 多级桑基、和弦、UpSet 与社区网络（精选 4 张 / 共 5 模板）</b></summary>
<p align="center">
  <img src="docs/previews/nf_sankey.png" width="48%" alt="Multi-level Sankey / Alluvial" />
  <img src="docs/previews/nf_chord.png" width="48%" alt="Chord Diagram" />
</p>
<p align="center">
  <img src="docs/previews/nf_upset.png" width="48%" alt="UpSet Set Intersections" />
  <img src="docs/previews/nf_community.png" width="48%" alt="Community Network" />
</p>
</details>

---

### 2. 数据体检与统计推断（2 Skills）

| Skill | 定位与核心能力 |
|---|---|
| [`stat-clean`](skills/stat-clean/SKILL.md) | **两段式脏表体检 + 可控清洗**：只读体检（MCAR 拒绝检验筛查、IQR+Z-score 异常、`-999/9999` 哨兵值、脏数值文本、非法日期、分类大小写分裂、质量评分）→ 保护业务语义词（如问卷“无”绝不误洗为缺失）与默认保留重复行（确认观测单位后再加 `--drop-duplicates`），产出净表 + 《清洗日志.md》+ 泄漏审计 |
| [`stat-test`](skills/stat-test/SKILL.md) | **科研统计假设检验全流程**：研究设计选型、前提假设诊断（正态/方差齐/BP/DW/VIF）、参数/Welch/非参/HC3 稳健推断（含常量组与 `n < 2` 退化拒绝门禁）、必报效应量与 95% CI、`--json-out` 结构化交接与论文三线表汇报（基于 `pingouin` + `scipy` + `statsmodels`） |

---

### 3. 中文 Office 学术排版与演示（3 Skills）

| Skill | 定位与核心能力 |
|---|---|
| [`office-word`](skills/office-word/SKILL.md) | **中文学术 Word (`.docx`) 创建与无损编辑**：原生可编辑 OMML 数学公式（`throwOnError: true` 硬拦截杜绝源码泄露）、标准三线表、三线学术伪代码框、GB/T 7714 参考文献、批注/修订 + Windows Word COM 原生刷新目录域/导 PDF/逐页 PNG 目检 |
| [`office-ppt-tpl`](skills/office-ppt-tpl/SKILL.md) | **PPT 模板无损套版**：只替换文字不动设计师原版式，带出框检测与 PowerPoint COM 逐页渲染校验（仓库保留完整 MIT 源码与 21 套版式元数据；为防仓库臃肿及尊重非商用素材声明，二进制 `.pptx` 模板未打包，可直接传入自有 `.pptx`） |
| [`office-ppt-free`](skills/office-ppt-free/SKILL.md) | **无模板自由拼版 + 反 AI 味**：`python-pptx` 按 JSON 自由排版（15 种页型 + `editorial`/`vivid` 主题 + 等比插图），适合“代码 + 结果图”定制技术答辩 |

---

### 4. 数学建模竞赛四巨头（4 Skills + `math-shared`）

| Skill | 角色与职责 |
|---|---|
| [`math-modeler`](skills/math-modeler/SKILL.md) | **建模手**：审题拆解、12 类数学本质选型矩阵（国赛 CUMCM / 美赛 MCM-ICM 双轨）、衔接 `stat-clean` / `stat-test`、输出《题目分析报告.md》与《术语表格.md》 |
| [`math-coder`](skills/math-coder/SKILL.md) | **编程手**：Python/MATLAB 求解实现、现代优化求解（CVXPY + HiGHS / SciPy / SymPy）与灵敏度扫描、**画图先定一句论证目的与分合口诀**、直连 8 大视觉/审图引擎、3 次重试熔断与 `frozen_numbers.json`（含 `paper_claims`）权威数值账本 |
| [`math-writer`](skills/math-writer/SKILL.md) | **论文手**：Claim-Evidence 证据锁死写作、直连 `office-word` 原生 Word 排版与去 AI 味规范（可选 LaTeX CUMCM/MCM 模板编译） |
| [`math-reviewer`](skills/math-reviewer/SKILL.md) | **评审官（第 4 角色）**：红队对抗质检（最多打回 1 轮防内耗、支持 `/swarm` 免套娃）——① 开赛前逐句审题排雷；② 国赛/美赛评委模拟打分；③ `audit_paper.py` 确定性初筛（匿名性、内部流程词、AIGC 套话、Markdown 残留、OMML `<m:t>` 原生公式源码泄露扫描、图表断号、AI 声明、`frozen_numbers.json` 数值与可选 `context_keywords` 上下文窗口核对） |

---

## 二、快速安装与使用

### 1. 一键分组安装到你的 Agent 全局 Skills 目录
```bash
git clone --depth=1 https://github.com/vdshyyy/academic-workbench-skills.git
cd academic-workbench-skills

# 一键安装全部技能（自动连带复制 viz-shared / math-shared 共享库）
python install_skills.py --target ~/.agents/skills --profile all

# 或按需轻量分组安装：stat-viz（统计+绘图）| office（Word+PPT）| math（数模全链）
python install_skills.py --target ~/.claude/skills --profile stat-viz
```
支持主流 Agent 目录：Antigravity（`~/.agents/skills`）、Claude Code（`~/.claude/skills`）、Codex（`~/.codex/skills`）。

> **关于路径占位符**：部分命令示例中的 `<SKILLS_DIR>` 请替换为你本地的 skills 根目录路径；若使用 Mathematica（`plot-wolfram`）或独立优化求解虚拟环境（`<SOLVER_VENV_PYTHON>`），按各自 `SKILL.md` 说明填入本机路径即可。

### 2. 推荐依赖安装与一键体检（Python 3.10+ & Node.js 18+）
```bash
# 1) 一键安装全部科研、统计、绘图与 Office 核心依赖（含 defusedxml）
pip install -r requirements.txt

# 2) 可选：现代凸优化、混合整数规划与符号计算（推荐装于独立 venv）
pip install cvxpy highspy sympy

# 3) office-word 原生 OMML 公式与 docx 生成依赖（首次克隆必跑）
cd skills/office-word && npm install && cd ../..

# 4) 一键体检全部环境与渲染引擎（零外部依赖）
python doctor.py

# 5) 跑通 6 阶段单份数据端到端可复现 Demo（stat-clean -> stat-test JSON -> plot_cli.py -> 真实 Word OMML .docx + OOXML XSD + audit_paper.py -> 真实 3 页 .pptx）
python examples/quick_demo/run_demo.py --require-office

# 6) 跑通完整数模实战可复现工程（热质耦合 PDE + 随体动边界 ALE + 14 张出版图 + 300+ 原生 OMML Word 论文 + 零版权附件 --mode synthetic）
python examples/cumcm2026_a_drying/run_all.py --mode synthetic

# 7) 直接用统一真数据 CLI 画 12 类高频科研图（无需复制改模板源码）
python skills/viz-shared/plot_cli.py raincloud --csv cleaned.csv --group group --value daily_cost_yuan --stats stat_result.json --out out/fig1 --strict-qa

# 8) 批量冒烟验证全部 54 套科研绘图模板（可选）
python tests/smoke_plot_templates.py --all
```
- **开箱可复现验证**：
  - 轻量 6 阶段端到端闭环（[`examples/quick_demo/`](examples/quick_demo/README.md)）：支持 `--seed <N>` 切换随机种子验证全链路联动，与 28 项行为/统计学标准答案单测、54 套绘图模板全量冒烟一同接入 Ubuntu + Windows 双平台 GitHub Actions CI。
  - **完整数学建模可复现工程**（[`examples/cumcm2026_a_drying/`](examples/cumcm2026_a_drying/README.md)）：圆柱形中药材热风烘干热质耦合非稳态 PDE 与随体动边界（Landau–ALE）求解套件。内置 `--mode synthetic` 零版权附件一键复现（自动定位本仓库 `skills/`，无需预装全局技能），~1 分钟内输出全部 4 份结果表、14 张 300 DPI PNG+SVG 图表、`frozen_numbers.json`、300+ 原生 Word OMML 公式论文并通过 `audit_paper.py` 0 错通关。
- **HTML/SVG 高清渲染**（`plot-diagram`）：自动调用本机已安装的 Chrome 或 Microsoft Edge 无头模式，无需额外安装浏览器驱动。
- **Word / PPT 跨平台转 PDF 与视觉目检**（`office-word` / `office-ppt-*`）：Windows 装有 Microsoft Office 时优先走原生 COM 引擎（100% 忠实于 Office 分页与 OMML 渲染）；macOS / Linux 或未装 Office 时自动降级至 LibreOffice (`soffice --headless`) + `pymupdf`。

---

## 三、许可与致谢（License & Attribution）

- 本仓库采用标准 **MIT License**（见根目录 [`LICENSE`](LICENSE)）。
- 各子 Skill 吸收并重构自优秀开源组件，完整归属与素材限制说明详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
