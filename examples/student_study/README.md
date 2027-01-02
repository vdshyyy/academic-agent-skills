# 从问卷到跨校区预测

在仓库根目录运行以下命令，输出目录须尚未创建。默认种子为 42，使用两批独立生成的模拟数据，每批 360 行，不含真实学生信息。

```bash
python examples/student_study/run_study.py --out study_run
```

| 想核对什么 | 打开哪个文件 |
|---|---|
| 题本、反向计分与可疑作答 | `scale.json`、`explore/recoded.csv`、`explore/flags.csv` |
| 探索样本中哪些题项聚集在一起 | `explore/loadings.csv` |
| 预设的双因子结构能否在另一批样本复现 | `confirm/report.md`、`confirm/result.json` |
| 间接关联的区间与交互项 | `mediation/report.md`、`moderation/report.md` |
| 同一校区是否进入两侧 | `analysis.csv`、`binary/result.json` 中每折的 0 基行号 |
| 选模型与报告泛化的区别 | `binary/oof.csv`、`binary/test.csv`、`binary_plots/oof.png`、`binary_plots/test.png` |
| 连续结局的预测偏差 | `regression_plots/test.png` |
| 线性模型的真实特征贡献 | 两个实验下的 `linear_shap.npz` 及对应图，分类按对数几率解释 |
| 计划与结论是否一致 | `plan.json`、`review/report.md`、`review/result.json` |

两批数据的行号和 ID 均从 0 开始，ID 只在各自文件内有效。实际研究须核实受试者独立性。题项分值 1–5，X4 反向计分。校区仅用于演示整组留出，模拟时未引入校区随机效应。路径分析假设独立观测。分类结局源自连续得分，因此预测特征刻意排除得分。

## 换成自己的数据

先在项目目录复制并修改题本与研究计划。把研究问题、特征可得时点、划分策略、主要指标和敏感性分析写清楚。以下命令从仓库根目录执行，使用上面的模拟文件复核某一步。

```bash
python skills/stat-research/scripts/review.py study_run/plan.json --out check_plan --strict
python skills/stat-survey/scripts/survey.py screen study_run/study.csv --spec study_run/scale.json --out screen_again
python skills/stat-ml/scripts/experiment.py study_run/analysis.csv --task binary --y event --x support,engagement,sleep,group --split group --key campus --metric ap --shap --out risk_again
python skills/plot-ml/scripts/plot_experiment.py risk_again/result.json --out risk_figs
python skills/stat-research/scripts/review.py study_run/plan.json risk_again/result.json --data study_run/analysis.csv --out check_results --defense --strict
```

尝试把计划中的 `metric` 从 `ap` 改成 `auc`，另存后只重跑最后一步并指定新目录。应得到 `BLOCK` 和非零退出码。恢复原计划或如实说明方案变更，不能只改报告数字。

量表题项按近似连续处理，量表均分采用完整个案。不要把此示例的因子数、时长阈值或抽样方案直接沿用到另一项研究。
