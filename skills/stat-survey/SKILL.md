---
name: stat-survey
description: 问卷审查、反向计分、Cronbach α、单因子 McDonald ω、KMO 和 Bartlett、主轴 EFA、预设简单结构 CFA、观测变量中介 Bootstrap 与调节 HC3。Use when 市调大赛、统计建模、量表信效度、问卷分维度计分或连续变量路径分析。Do NOT use for 通用脏表（stat-clean）、模型泛化（stat-ml）、纯理论 DAG（plot-diagram）、复杂潜变量 SEM 或因果识别证明。
---

# 问卷与量表

先取得原量表题意、反向题依据、分值边界、受试者 ID 和抽样方式。不得为提高 α 擅自反向、删题或剔除受访者。各命令读取 CSV 或 XLSX 第一张表，输出到新目录，路径以本技能目录为准。

## 第一步　筛查与计分

将题本整理为 `scale.json`，所有所选题使用相同的整数范围。每个维度至少三题，题项不得重叠。`id` 和 `duration` 可省略，指定时长列时必须给出有依据的秒数阈值。

```json
{
  "range": [1, 5],
  "scales": {"支持": ["X1","X2","X3","X4"], "投入": ["M1","M2","M3","M4"]},
  "reverse": ["X4"], "id": "id", "duration": "duration", "min_seconds": 60
}
```

```bash
python scripts/survey.py screen study.csv --spec scale.json --out results/screen
python scripts/survey.py reliability study.csv --spec scale.json --out results/reliability
```

查看 `flags.csv` 的直线作答、作答时间、缺失和重复 ID。标记基于反向前的原始回答，只有核实后才能另存排除版并做敏感性比较。`recoded.csv` 保留所有行，反向题使用下界加上界减原分。`scores.csv` 按全部所选题项均有效的受访者逐维度取均值，row 为 0 基源行号，合并必须按行号或已核对的 ID，不可按位置拼接。

## 第二步　区分探索与验证

```bash
python scripts/survey.py efa study.csv --spec scale.json --factors 2 --out results/explore
python scripts/survey.py cfa independent.csv --spec scale.json --out results/confirm
```

- 报告原始分 α、单因子同质测量模型下原分总分的 ω、校正题总相关和删题 α。先看异向载荷和单维性。内部一致性不能证明效度。
- 以完整样本的 Pearson 相关计算总体 KMO 与 Bartlett 球形检验。EFA 使用迭代主轴法及正交 Varimax。因子数应结合理论、平行分析和可解释性另行确定。若因子相关，考虑另做斜交旋转。查看 `loadings.csv` 的主载荷及交叉载荷。
- CFA 按题本指定每题仅归属一个因子，固定因子方差为 1，允许因子相关，残差不相关。正态 ML 拟合，输出标准化载荷、因子相关、χ²、df、CFI、RMSEA、SRMR。零自由度不解释整体拟合。独立验证需核对受试者不重叠，不能只更换文件名。
- 这里将量表按近似连续处理。等级很少、强偏态、分层整群抽样、重复测量、测量等值性等情形应改用与设计匹配的专项方法。抽样权重不会自动生效。

## 第三步　连续观测变量路径

```bash
python scripts/survey.py mediation analysis.csv --x support --via engagement --y score --controls sleep --bootstrap 2000 --out results/indirect
python scripts/survey.py moderation analysis.csv --x support --via engagement --y score --controls sleep --out results/interaction
```

中介输出两条 OLS 路径、直接项、总项和个案重抽样百分位区间。调节输出中心化乘积项与 HC3 区间。控制变量须为预先确定的数值列。仅适用独立行、连续变量、线性模型。横截面数据报告间接关联，未经识别审查不写成因果机制。
