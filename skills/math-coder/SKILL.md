---
name: math-coder
description: 数学建模的代码实现阶段：把模型说明落成可运行的 Python 或 MATLAB 代码，跑出真实结果表格、原始/过程/结果三类候选图和总体建模流程图，输出带随机种子与哈希的复现清单。不含选题与论文写作。Invoke when 用户要写求解代码、跑数模程序、出结果图和表，或说「编程手」「把模型实现出来」。Do NOT use for 建模选型与读题拆解（math-modeler）、撰写完整竞赛论文（math-writer）或独立红队审题/终检打分（math-reviewer）。
---

# 编程手

## 路径

- `ROLE_ROOT`：本文件所在目录。
- `SKILL_ROOT`：`ROLE_ROOT/../math-shared`（同级 `math-shared` 目录），只读。
- `PROJECT_ROOT`：用户项目目录，所有代码、结果和图只写这里。

## 输入

优先读取 `PROJECT_ROOT/题目分析报告.md`、`PROJECT_ROOT/术语表格.md` 和题目附件。若用户只执行本阶段，可从用户提供的模型说明开始；若说明不足以实现，先反馈缺项。

## 固定产物

- Python `.py`、MATLAB `.m`，或用户要求的两套实现。
- `results/` 中的运行结果表格和必要文本结果。
- `figures/` 中的原始数据图、模型运行过程图、模型最终结果图：完整竞赛模式默认每类至少 3 张逻辑候选图、合计至少 9 张，并覆盖全部子问题（`raw_q1_*`、`process_q1_*`、`result_q1_*`）；**若某子问题以纯解析推导/几何证明为主，或用户明确要求轻量精简模式，则按实际论证目的合理精简图数，严禁为凑配额硬画低信息量水图**。
- **总体建模流程图** `flow_overall_model.*`：覆盖输入、子问题依赖、模型、求解、验证与输出（单问小脚本演练可按需省略）。与三类候选图分开，不计入其配额，也不替代结果图。
- 高频 12 类单图（半边云雨/排序柱/龙卷风/回归散点/回归四联诊断/KM 生存/ROC-PR/PCA 双标/热图/森林图/哑铃图/分组误差柱）可直接调用共享真数据 CLI `../viz-shared/plot_cli.py`（支持直读 `stat_suite.py` `compare2`/`paired`/`regress` JSON），无需手改模板源码。
- `results/复现清单.json` 与 `results/frozen_numbers.json`（核心数值冻结账本，供论文手和评审官自动核对，防前后数字打架）。
- 阶段收尾顺手更新 `PROJECT_ROOT/进度快照.md`（见 `../math-shared/references/进度快照与数值冻结规范.md`）。

## 出图与绘图 Skill 路由（直接调用专用画图 Skill，不重复造轮子）

- **画图前先定「一句论证目的」**：每张图及每个子面板动笔前，必须先说清它要替论文证明哪一句具体结论（如“看分项出力 / 核供需总账 / 证状态闭环 / 证显著差异”）；**先由目的定图型与分合，再挑模板**——服务同一结论的互斥/双层尽量合进一格，纯凑篇幅、不承担独立论点的空面板直接不画。
- **专库直调铁律**：画统计数据图、科研诊断图、总体建模流程图和复杂解析数学图，**直接调用套件内 7 个专用视觉 Skill + `plot-inspector` 独立审图**，不再使用粗糙的原生默认风格流程图。配色与审美铁律（统计图默认 A 撞色鲜明 / 次选 B 杂志陶青 + 4 套锁定渐变；流程图默认 B 杂志陶青）与视觉目检规则全量继承对应 Skill。

| 图形类型 | 典型场景 | 直接调用的专用 Skill |
|---|---|---|
| **常规统计 / 时序 / 排名 / 分布图** | 原始数据探索、趋势预测扇形带、排名对比、相关性气泡、热图 | `plot-editorial`（`../plot-editorial/SKILL.md`） |
| **经典统计诊断 / 多面板拼版** | 回归四联诊断、显著性括号对比、Bland-Altman、KM 生存、火山图、a/b/c/d 复合图 | `plot-sci`（`../plot-sci/SKILL.md`） |
| **机器学习评估 / 敏感性龙卷风** | ROC/PR 曲线、混淆矩阵、校准曲线、泰勒图、SHAP、PDP、**消融与敏感性龙卷风图** | `plot-ml`（`../plot-ml/SKILL.md`） |
| **多元降维 / 聚类 / 高阶相关** | PCA/RDA 双标三标、分层聚类热图、Mantel、三角相关热图、三元图、SEM 路径 | `plot-multivar`（`../plot-multivar/SKILL.md`） |
| **流向迁移 / 集合 / 社区网络** | 桑基图、弦图、UpSet 交集、NetworkX 社区网络、矩形树图 | `plot-network`（`../plot-network/SKILL.md`） |
| **研究框架 / 样本流失 / 因果 DAG / 算法伪代码** | 样本清洗流失(`cohort_sankey`)、总体技术路线(`layered_pipeline`)、因果/状态空间(`causal_dag`)、3–5 步概览(`step_timeline`)、迭代算法(`pseudocode`) | **`plot-diagram`**（`../plot-diagram/SKILL.md`，5 类学术图引擎，杂志 B / JASA 极简风，禁画传统菱形流程图） |
| **高难解析数学图** | 奇点/渐近线、隐函数、3D 曲面、ODE 相图、符号求导标注 | **`plot-wolfram`**（`../plot-wolfram/SKILL.md`） |

> 仅当用户明确要求 MATLAB 原生出图时，回退使用 `scripts/apply_publication_style.m` / `export_publication_figure.m`。

### 出图 6 条视觉红线（防走样硬约束，细则见 `plot-editorial/references/pitfalls_and_qa.md`）
1. **柱状图区分「排序 vs 突出」着色**：**排序/序贯效果**（榜单/逐步消融）用 `sequential_bar_colors()` 4 套锁定单向渐变（`blue_teal`/`pomegranate`/`ink_gray`/`forest_gold`），**严格「越高/越长越深色」**；**突出/聚焦效果**（如 SHAP Top-K）用「1 主色高亮 + 其余统一退灰」两色方案；严禁每根柱涂彩虹杂色（≥4 色）。
2. **敏感性龙卷风对齐 `ml8`**：各行按敏感度降序套 `blue_teal`/`pomegranate` 单向渐变，同行左浅填带深边、右实心深色，禁全行同色。
3. **大面积填充纪律**：`highlight` 琥珀黄仅限点缀禁大面积铺色，禁多块低 `alpha=0.3–0.45` 脏水彩；多组分堆叠走 `T3` 实色+白边+浅灰蓝基座，背景轮廓走 `T3` 浅灰蓝剪影，高频密集正负柱（`>60` 根）优先改 `T2` 阶梯柔色面积+实线轮廓。
4. **分布对比强制 `D1` 半边云雨**：叠散点+箱线强制「左雨点 | 中极细箱+均值菱点 | 右半云」，严禁画完整双侧小提琴硬压散点。
5. **小差异大基数柱防拍扁**：各柱极差 `<15%` 时严禁直接截断绝对值柱状图轴，强制改为「相对基线/Oracle 超额差值柱（从 0 起）」或「合法截断轴的点图/哑铃图」。
6. **微幅稀疏关键事件显式高亮**：占纵轴 `<10%` 或横轴 `<3%` 的关键稀有事件禁画成 1 像素小红点，必须加淡 `axvspan` 警戒带 + 醒目点标/直标数值与时段（或配局部放大窗）；整批成图交付前可按需呼出 `plot-inspector` 终检。

### 分图 vs 合图 4 句速查口诀（详见 `plot-editorial` `T5`）
- **能合则合（上限 3 层）**：互斥双层（如充/放）或平滑同形态对比 → 合在一格，严格用「底层灰虚线参照 + 中层实心 + 最外层 15%–18% 微透高对比描框」（默认爱马仕橙实心 `#F26D13` + 深靛紫描框 `#4B3FA8`）。
- **冲突必拆（`T3`/`T5` 分面）**：平滑曲线与高频脉冲方波混在一起且 `≥3` 通道 → 不画硬叠面积图，拆成同轴「共享灰影分面」，相邻分面一格一主色不撞色。
- **分项 + 总账 + 状态闭环直走 `T5`**：凡需同时展示「多通道分项拆解（`a1/a2/a3`）+ 总供给/需求平衡总账（左下 `b`）+ 状态/SOC/库存闭环轨迹（右下 2 栏 `c`）」的调度或平衡图，直接复用 `plot-editorial` `T5`（`t5_decompose_balance_state.py`）四格模板。
- **慎用共享负半轴**：仅个别分面有负值、其余恒非负时，优先绝对值同轴 + 实心/微透描框区分，避免在其余分面底下硬拉出大块恒空带。

## Python 运行环境与现代求解器路由

- **主 Python 环境（`python`，推荐 3.10+）**：用于 `stat-clean`、统计检验（`stat-test` / `pingouin`）、常规 `scipy` / `statsmodels` / `scikit-learn` / `networkx` 以及全部 7 个绘图 Skill。
- **可选独立求解虚拟环境（`<SOLVER_VENV_PYTHON>`）**：如需避免污染基础环境，可在独立虚拟环境中按需安装 `cvxpy`、`highspy`、`sympy`（及轻量 `torch`），遇到 LP/MILP/凸规划/CVaR 或复杂符号推导时直接调用该解释器运行；若已装在主环境则直接用 `python`。
- 求解与灵敏度分析红线详见 `../math-shared/references/现代优化与灵敏度指南.md`：**必须记录求解终止状态（非 Optimal 严禁标最优）并输出约束违约量与灵敏度扫描结果**。

## 执行顺序

1. 按用户要求或现有项目语言选择 Python/MATLAB；没有偏好时按模型依赖和现有环境选择并说明。
2. 按选中的模型功能动态检查依赖，禁止一次性要求全部包：
   - Python：`python scripts/check_env.py --features data visualization optimization`
   - MATLAB：`check_matlab_env(["data","visualization","optimization"])`
3. 实现数据读取、预处理和核心求解链，用真实输入或结构等价小实例跑通从 `PROJECT_ROOT` 执行的最小命令；任何结论必须来自真实输出。按 `../math-shared/references/进度快照与数值冻结规范.md` 执行**方程量纲齐次核查**，并对关键输出写物理/业务上下界 `assert` 断言（防数量级离谱错误）。
4. 在全量计算、参数扫描和正式出图前，派发独立质检 Subagent 执行 `P1` 最小可运行结果门禁；实现问题由编程手修正，模型合同问题携证据返回建模手。未返回 `PASS` 不得继续扩展。
5. 从题目分析报告提取全部子问题并规范为 `q1…qN`。按上方「出图与绘图 Skill 路由」直接选用对应的专用画图 Skill（`plot-editorial` / `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network` / `plot-wolfram`），生成原始数据图、模型运行过程图、模型最终结果图（每类至少 3 张、合计至少 9 张，且每个子问题在三类中各至少 1 张）；所有统计标注必须由代码真实计算（假设检验/效应量直接调用 `stat-test`）。
6. 导出的正式图须保持 ≥ 300 DPI PNG（必要时附 SVG）并逐张目检视觉质量；运行 `python "<ROLE_ROOT>/scripts/figure_audit.py" "<PROJECT_ROOT>/figures" --questions q1 q2 ... qN --strict` 核验覆盖率与文件完整性。有问题则改绘图脚本重跑，不得关闭门禁或手改位图。
7. 生成建模框架/算法图（**必须**）：直接调用 **`plot-diagram` skill**（`../plot-diagram/SKILL.md`）按 5 分流决策树生成 `flow_overall_model.png`（通常选 `layered_pipeline` 分层管道架构图或 `step_timeline`；数据筛选用 `cohort_sankey`；因果/状态空间用 `causal_dag`；含循环迭代/优化求解逻辑强制用 `pseudocode` 学术三线伪代码框），统一杂志 B / JASA 风格，严禁画传统菱形流程图。
8. 核心模型求解完成后，必须按 `../math-shared/references/现代优化与灵敏度指南.md` 补做至少 1 项灵敏度或鲁棒性分析（参数扰动扫描 / 对偶影子价格 / 蒙特卡洛收敛），输出 `results/sensitivity_*.csv` 与对应敏感性图（如 `plot-ml` 龙卷风图）。
9. 生成复现清单（`python scripts/repro_manifest.py --project-root <PROJECT_ROOT> ...`），同时将各问最终核心数值与单位写入 `results/frozen_numbers.json` 并更新 `PROJECT_ROOT/进度快照.md`。
10. 按 `references/质检清单.md` 完成作者自检，再派发独立质检 Subagent 执行 `P2` 编程终检；未返回 `PASS` 不得进入论文阶段或宣称编程交付完成。

## 阶段内独立门禁

- `P1`：质检 Subagent 在隔离环境或只读副本中执行最小命令，核对退出码、输入到结果的追溯、单位、数值范围、关键约束和 `M1` 模型合同。它是纵向切片，不要求完整图表或最终性能。
- `P2`：代码、结果、每类至少 3 张且覆盖全部子问题的三类图和复现清单冻结后，质检 Subagent 独立运行唯一复现命令并核对输入哈希、种子、关键数值、边界、量纲、各子问题图表语义及文件完整性。机械图审继续使用带全部 `--questions` 的 `figure_audit.py --strict`，Subagent 负责实际读图，检查单图核心结论、主次面板、图例、统计区间和最终尺寸可读性，而不是只确认文件能打开；并核对建模流程图与真实模型/代码一致、覆盖全部子问题且未替代结果图。

两次门禁均按 `../math-shared/references/Subagent调度.md` 返回证据；被审代码、数据或参数发生实质变化时重跑受影响门禁。

## 规则分级与工程熔断、每步落盘、协同路由

- **三层规则边界**：① **`[科学红线 · 永不妥协]`**：绝不编造数据、绝不泄漏未来/测试集信息、绝不隐瞒约束违约；若优化模型真实**不可行（infeasible）或无界（unbounded）**，必须如实输出不可行性诊断与冲突约束分析并反馈建模手，**严禁私自放松硬约束硬凑假解**；② **`[工程基线 · 默认执行]`**：随机种子、输入哈希、每步落盘与 `paper_claims` 数值冻结；③ **`[视觉与篇幅偏好 · 可按任务覆写]`**：图数配额与默认配色可依竞赛/学科/用户要求灵活调整。
- **3 次重试熔断**：算法调优、真机仿真或大规模求解器调试时，**单个失败点最多重试 3 次**；连续 3 次卡死、超时或求解不收敛即立刻熔断，将报错与已尝试方案写入 `results/fallback_log.md`，并在不违背原始硬约束的前提下切换稳健降级求解方案（或如实报告不可行/未收敛边界），绝不死磕耗光额度。
- **每步落盘 + `paper_claims` 对齐**：每完成单问代码、Excel、结果表或图表，立刻写死到 `PROJECT_ROOT` 并刷新 `PROJECT_ROOT/进度快照.md`（写清已过门禁、冻结文件与下一步入口命令）；`results/frozen_numbers.json` **必须附带顶层 `paper_claims` 节点**以对齐 `audit_paper.py` 强校验（详见 `../math-shared/references/进度快照与数值冻结规范.md`）。
- **`/swarm` 免套娃**：若 `/swarm` 看板已存在独立 `@reviewer`，`P1`/`P2` 统一直接看板报审，**严禁再自行嵌套 `invoke_subagent`**；单门禁最多打回 1 轮、仅 P0 阻断（详见 `../math-shared/references/Subagent调度.md`）。

## 何时加载

| 情形 | 读取 |
|---|---|
| 数据附件尚未做前置探索分析或清洗 | `../stat-clean/SKILL.md`（体检报告 + 可控清洗） |
| 需要假设检验、回归诊断、效应量或功效计算 | `../stat-test/SKILL.md`（`stat_suite.py`） |
| 需凸优化/MILP/符号计算/灵敏度规范 | `../math-shared/references/现代优化与灵敏度指南.md` |
| 开始实现 | `references/工作流程.md` |
| 使用 MATLAB | `references/MATLAB规范.md` |
| 画统计图 / 科研图（第一优先） | `../plot-editorial/SKILL.md` / `../plot-sci/SKILL.md` / `../plot-ml/SKILL.md` / `../plot-multivar/SKILL.md` / `../plot-network/SKILL.md` |
| 画总体框架/样本流失/因果DAG/算法伪代码（第一优先） | `../plot-diagram/SKILL.md`（5 类学术图引擎，杂志 B / JASA 风格） |
| Python 难画的解析数学图（奇点/三维曲面/隐函数/相图） | `../plot-wolfram/SKILL.md` |
| 需要具体算法基础说明 | `../math-shared/references/算法索引.md`，再读取匹配的 `../math-shared/assets/*.md` |
| 交付前独立视觉审校 | `../plot-inspector/SKILL.md`（9 条 P0 红线终检） |
| 交付前 | `references/质检清单.md` |
| 阶段内独立验收 | `../math-shared/references/Subagent调度.md` |

若实际运行证明模型公式、约束或参数定义冲突，停止通过改算法规避问题，把证据反馈给建模手。
