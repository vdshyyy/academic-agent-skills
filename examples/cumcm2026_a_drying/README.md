# 2026 CUMCM Problem A — 药材热风烘干过程热质耦合与动边界收缩建模求解套件

面向圆柱形中药材（$L = 25\text{ cm}$，$R_0 = 2\text{ cm}$）热风烘干过程的高精度守恒型有限体积（FVM）与随体固相动边界（Landau–ALE）热质耦合数值求解及验证工程。

项目完整实现 **双模式开源复现架构**：
- **`--mode synthetic`（零版权附件依赖一键复现）**：内置固定随机种子（`seed = 2026`）的解析合成烘房温湿曲线与半径收缩曲线，不依赖任何竞赛受版权保护附件，独立输出至 `out_synthetic/`，在 **60 秒内**完成 Q1–Q4 求解、V1–V5 多维数值验证、全套出版级图表与结果账本复现；
- **`--mode official`（竞赛正式附件模式）**：只读加载本地 `附件/附件1.xlsx`、`附件2.xlsx` 与 `附件3/result1~4.xlsx` 模板，采用 $N = 200,\ \beta = 2.0$ 近壁加密网格完整生成正式提交结果与核心冻结账本。

---

## 1. 环境准备

要求标准 **Python 3.11+**，安装依赖：

```bash
pip install -r requirements.txt
```

所有脚本均通过 `Path(__file__).resolve()` 相对定位项目根目录，零硬编码本机路径或盘符。

---

## 2. 一键运行方式

### 2.1 开源零依赖一键复现（推荐默认验证）

无需放置任何赛题原件或官方附件，且自动优先复用本仓库 `../../skills/`（无需先将技能安装到全局 `~/.agents/skills/`），直接运行：

```bash
python examples/cumcm2026_a_drying/run_all.py --mode synthetic
# 或进入本目录执行：
# python run_all.py --mode synthetic
```

- 所有产物严格隔离写入 `out_synthetic/`（`result1~4.xlsx`、`results/`、`figures/`、`results/frozen_numbers.json`、`results/复现清单.json`），绝不覆盖或污染正式竞赛结果；
- 若项目中存在 `src/build_paper.py`，将自动串联 `--mode synthetic` 论文生成与合规审计链（可附加 `--skip-paper` 跳过）。

### 2.2 竞赛正式模式（需自行在本地放置官方 `附件/`）

将赛题官方 `附件/附件1.xlsx`、`附件/附件2.xlsx`、`附件/附件3/result1~4.xlsx` 置于项目根目录后运行：

```bash
python run_all.py --mode official
```

也可按模块独立运行：

```bash
python -m src.solve_q1_q2 --mode official          # Q1 (0-1800 s) & Q2 (0-3 h) + 图表
python -m src.solve_q3_q4 --mode official          # Q3 定边界续算 & Q4 动边界 (ALE/Euler/exp2)
python -m src.verify_and_sensitivity --mode official  # V1-V5 网格/容差/守恒/2D/灵敏度验证
python -m src.plot_figures --mode official         # Q3/Q4/V1-V5 全套 300 DPI PNG + SVG 图表
```

---

## 3. 项目目录结构

```text
cumcm2026_a/
├── run_all.py                     # 统一一键入口 (--mode official | synthetic)
├── requirements.txt               # Python 3.11 标准科学计算依赖清单
├── .gitignore                     # 版权附件、正式 Excel 与临时目录隔离规则
├── README.md                      # 项目说明与复现指南
├── assets/
│   └── flow_overall_model_spec.json  # 总体建模框架图规格文件
├── src/
│   ├── __init__.py
│   ├── synthetic_data.py          # 解析合成温湿与收缩数据生成器 (seed=2026)
│   ├── data_io.py                 # 双模式数据加载、稳态外推、PCHIP/双指数构造器
│   ├── fvm_core.py                # 守恒柱坐标 FVM + 调和平均 + tanh 加密 + 稀疏 BDF 求解核
│   ├── excel_writer.py            # result1~4.xlsx 4 位小数规范写出器 (r > R(t) 留空)
│   ├── solve_q1_q2.py             # Q1 / Q2 求解、表格冻结与 Q1/Q2 出版级绘图
│   ├── solve_q3_q4.py             # Q3 / Q4 (ALE 主 / Euler 对照 / 双指数对照) 求解与冻结
│   ├── verify_and_sensitivity.py  # V1-V5 网格/容差/守恒/2D 圆柱/参数灵敏度全矩阵
│   └── plot_figures.py            # Q3/Q4/V1-V5 出版级图表生成与龙卷风敏感性图
├── figures/                       # 正式模式 300 DPI PNG + 可编辑 SVG 图表库
└── results/                       # 正式模式 JSON 摘要、灵敏度 CSV、冻结账本与复现清单
```

---

## 4. 核心方法与正式计算结论摘要（Official, $N=200,\ \beta=2.0$）

| 问题 / 验证项 | 核心方法与机理特征 | 关键冻结指标 |
|---|---|---|
| **Q1（预热阶段，$0\sim 1800\text{ s}$）** | 附录 2 常热物性 + $D(C)$ 单向解耦，守恒 FVM + 调和平均 | $T(0, 1800)=33.5753^\circ\text{C}$，$T(2,1800)=36.7856^\circ\text{C}$；$C(0,1800)=2.5500$，$C(2,1800)=1.5102\text{ kg/kg}$；质量守恒残差 $1.11\times 10^{-9}$ |
| **Q2（耦合初期，$0\sim 3\text{ h}$）** | 附录 3 变物性双向强耦合（$T_{\mathrm{K}}=T+273.15$ 断言保护） | $T(0, 3\text{ h})=49.8495^\circ\text{C}$，$T(2, 3\text{ h})=49.9664^\circ\text{C}$；$C(0, 3\text{ h})=1.7662$，$C(2, 3\text{ h})=1.0081\text{ kg/kg}$；质量守恒残差 $1.79\times 10^{-9}$ |
| **Q3（定边界全程烘干）** | 与 Q2 共用同一求解核轨迹（$0\sim 3\text{ h}$ 差 $< 3\times 10^{-9}$），连续事件定位 | 精确达标时长 **$57.4749\text{ h}$**（`result3.xlsx` 末行 $206940\text{ s}$）；质量守恒残差 $2.25\times 10^{-8}$；Logistic 去噪输入对比差仅 $7\times 10^{-6}\text{ h}$ |
| **Q4（动边界收缩烘干）** | **Q4-ALE 固相随体守恒主模型**（$\rho_d R^2=\text{const}$ 抵消伪对流）+ PCHIP $R(t)$ | 精确达标时长 **$51.0882\text{ h}$**（较 Q3 缩短 **$6.3867\text{ h}$ / $11.11\%$**，质量守恒残差 $9.29\times 10^{-9}$）；纯欧拉对照 **Q4-Euler** 破坏质量守恒（残差 $33.8\%$）致时长偏长至 **$52.6408\text{ h}$**（$+1.5527\text{ h}$）；双指数拟合对照 **$51.0618\text{ h}$**（差 $-0.0263\text{ h}$） |
| **V1–V5 多维数值验证** | 网格加密收敛 / BDF vs Radau / 2D 有限长圆柱 / 单因素 $\pm 10\%, \pm 20\%$ 扫描 | $N=200\text{ vs }320$ 偏差仅 **$5.59\text{ s}$ ($0.0027\%$)**（Q3）与 **$2.45\text{ s}$ ($0.0013\%$)**（Q4），较同格数均匀网格误差降低 10–28 倍；BDF vs Radau 差 $< 4\times 10^{-5}\text{ h}$；2D 圆柱中截面 Q3 误差仅 **$0.0057\%$**；工艺首要调控杠杆为烘房稳态温度 $T_{\mathrm{env}}^\infty$（弹性 $S_p \approx -1.60$） |

---

## 5. 开源合规与版权声明

- 本仓库严格遵循竞赛数据版权保护规范：`.gitignore` 已显式排除 `A题.pdf`、`A题_原文.txt`、`附件/`、`result*.xlsx` 及所有合成沙盒中间产物，代码仓不包含任何官方原题数据或受版权保护附件；
- 任何研究者或复现者均可直接运行 `python run_all.py --mode synthetic` 完整检验数值求解器精度、守恒律、收敛阶与端到端工程流水线。
