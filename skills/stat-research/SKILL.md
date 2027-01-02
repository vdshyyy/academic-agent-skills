---
name: stat-research
description: 实证设计、统计建模大赛选题与证据核对，检查研究目标、抽样单位、识别假设、样本外评估、EFA 与 CFA 独立性。按需输出五张答辩追问卡。Use when 立项、研究设计、实证结论复核、答辩准备。Do NOT use for 直接跑统计检验（stat-test）、量表建模（stat-survey）、预测训练（stat-ml）、竞赛整稿评阅和数值排雷（math-reviewer）。
---

# 实证研究与答辩

先对齐问题，再选择方法。统计建模竞赛优先阅读当届要求，列出数据来源、覆盖期、选题价值、样本筛选和可复现证据。将研究方案写成 `plan.json`，未知项保持缺失并向用户说明后果。不得生成虚构的抽样方式或预注册记录。

```json
{
  "question": "在新校区能否预测高分学生？",
  "population": "同一地区待推广校区的学生",
  "unit": "学生",
  "sampling": "按校区招募志愿者",
  "estimand": "未见校区的平均精确率 AP",
  "design": "observational",
  "goal": "prediction",
  "metric": "ap", "split": "group", "key": "campus", "target": "event",
  "availability": "仅使用结局发生前已采集的变量",
  "sensitivity": "更换整组切分并比较折间波动",
  "claim": "仅描述纳入校区的留出预测表现"
}
```

## 使用方式

```bash
python scripts/review.py plan.json --out results/design --strict
python scripts/review.py plan.json results/risk/result.json --data analysis.csv --defense --strict --out results/review
python scripts/review.py scale_plan.json results/confirm/result.json --efa results/explore/result.json --data independent.csv --out results/measurement
```

- 所有方案说明问题、总体、观测单位、抽样、目标量、设计、研究目的及稳健性方案。`goal` 取 `description`、`association`、`prediction`、`measurement`、`causal`。测量另写 `structure`。预测按真实主指标和切分填写。
- 因果研究另写 `identification`、`confounders`、`assumptions`、`temporality`。人工检查是否控制碰撞变量或处理后变量，面板研究需解释时间冲击、聚类层级和识别假设。严禁把模型拟合或显著相关作为识别证据。
- 将计划保存后再看结果。解释主要估计量、置信区间、实际量级、样本选择与缺失。稳健性至少说明一个可证伪的替代分析，记录结论发生变化的情况。需要时用 `plot-diagram` 展示样本筛选或假设，用 `math-reviewer` 复核终稿。
- `stat-ml` 和 `stat-survey` 清单须连同附件保留。`--data` 比对输入文件，预测任务还复核逐行留出指标、折次、分组或时间。`--efa` 可识别相同文件重复验证，文件不同仍需人工核实独立性。旧 `stat-test` 的签名按分析列计算，此处仅审核解释边界。
- `BLOCK` 表示有冲突，`--strict` 会在保存报告后返回 1。`REVIEW` 提示需人工核实，`CHECKED` 仅指列出的检查通过。`--defense` 追加目标、抽样、核心证据、解释风险及敏感性五个问题。不得根据状态承诺得分或认定研究成立。
