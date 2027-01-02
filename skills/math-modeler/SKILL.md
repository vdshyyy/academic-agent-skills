---
name: math-modeler
description: 数学建模的题目理解、模型选择与算法设计阶段：读题、拆子问题、选模型体系、定评价口径与数据判定标准，输出「题目分析报告.md」和「术语表格.md」。Invoke when 用户要分析建模题目、选模型、出建模方案，或说「建模手」「先分析这道题」。Do NOT use for 独立实证研究设计审查（stat-research）、写求解代码（用 `math-coder`）、写完整竞赛论文（用 `math-writer`）或独立红队审题排雷/评委打分（用 `math-reviewer`）。
---

# 建模手

## 路径

- `ROLE_ROOT`：本文件所在目录。
- `SKILL_ROOT`：`ROLE_ROOT/../math-shared`（同级 `math-shared` 目录），只读。
- `PROJECT_ROOT`：用户项目目录，所有产物只写这里。

## 固定产物

1. `PROJECT_ROOT/题目分析报告.md`
2. `PROJECT_ROOT/术语表格.md`

只使用上述两个文件；合同内容作为分析报告的一部分。

## 执行顺序

1. 读取题目与全部附件，建立问题、目标、约束、数据字段和输出要求清单。
2. 数据驱动地检查缺失、异常、量纲、时间与空间范围；若题目附带 CSV/XLSX 结构化数据表且尚未做前置画像，优先直接调用 `stat-clean` skill（`../stat-clean/SKILL.md`）生成真实《数据描述报告.md》；若涉及假设检验、相关性、方差对比或回归诊断规划，衔接 `stat-test` skill（`../stat-test/SKILL.md`）明确前提假设与效应量口径。
3. 在理解题目后，先按 `../math-shared/references/模型决策矩阵.md` 判定各子问题的数学本质类型、跨问数据流与国赛/美赛双轨策略，再评估候选模型（若赛题条件繁杂或怕审偏题，可先调用 `math-reviewer` 模式 A 跑一遍逐句审题排雷）。
4. 每个子问题最多选两个独立模型体系，说明模型、算法、公式、参数、输入输出、验证方式和风险；同一物理机制的不同近似或精度展开按一个模型族计数。
5. 使用 `../math-shared/tools/paper_search/GUIDE.md` 搜索理论依据；引用必须可追溯。
6. 写入两个固定产物并按 `references/质检清单.md` 完成作者自检。
7. 立即进入 `M1` 建模终检（单对话模式派发独立质检 Subagent；`/swarm` 看板已存在独立 `@reviewer` 时**直接看板报审，严禁嵌套 `invoke_subagent`**）；单门禁最多打回 1 轮、仅 P0 阻断。每完成阶段或子任务立刻写死产物至 `PROJECT_ROOT` 并同步刷新 `PROJECT_ROOT/进度快照.md`（写明已过门禁、已冻结文件与下一步精确入口命令，见 `../math-shared/references/进度快照与数值冻结规范.md`）。

## 独立验收

`M1` 的输入包括题目与附件、`题目分析报告.md`、`术语表格.md`、文献来源和作者自检结果。质检方（单对话 Subagent 或 `/swarm` 看板 `@reviewer`）只读核对子问题覆盖、公式与符号、单位与约束、假设依据、模型数量、可实现性、验证方案和引用可追溯性；同时确认符号以标准数学格式实际渲染，没有可见的下划线或公式源码。按 `../math-shared/references/Subagent调度.md` 返回证据回执（仅 P0 阻断、最多打回 1 轮）。失败时由建模手修正两个既有产物，再复验 `M1`。

## 何时加载

| 情形 | 读取 |
|---|---|
| 统计建模大赛、研究问题或识别假设 | `../stat-research/SKILL.md`（先立计划，结果出来后再核对） |
| 问卷量表或预测任务 | `../stat-survey/SKILL.md` 或 `../stat-ml/SKILL.md` |
| 题目含结构化数据附件（先做 EDA 画像） | `../stat-clean/SKILL.md`（运行 `make_report.py` 与可控清洗） |
| 需规划假设检验、效应量与功效口径 | `../stat-test/SKILL.md` |
| 需逐句审题排雷防漏约束 | `../math-reviewer/SKILL.md`（模式 A：审题排雷） |
| 12 类数学本质与国赛/美赛选型矩阵 | `../math-shared/references/模型决策矩阵.md` |
| 开始分析 | `references/工作流程.md` |
| 写分析报告前确定合同 | `references/前置合同.md` |
| 设计模型组合 | `references/建模设计理论.md` |
| 需要常见问题模式 | `references/常见模式.md` |
| 需要具体算法 | `../math-shared/references/算法索引.md`，再读取匹配的 `../math-shared/assets/*.md` |
| 跨对话接力快照与量纲/数值冻结规范 | `../math-shared/references/进度快照与数值冻结规范.md` |
| 交付前 | `references/质检清单.md` |
| 独立验收 | `../math-shared/references/Subagent调度.md` |

## 选择原则

- 模型必须覆盖题目约束、数据特征和评价目标。
- 避免直接套用常见简单模型；优先寻找与题目结构紧密相关、可验证且可实现的改进。
- 复杂度由问题需要决定，不把复杂度本身当作独立优点。
- 不因两个模型结论相似而机械删除模型。

若编程手反馈模型不可实现，基于具体报错和数据证据修订两个既有产物，不另建文件。
