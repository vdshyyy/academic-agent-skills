---
name: stat-ml
description: 表格二分类与回归预测实验，按分层、实体或时间切分，比较基准、线性和随机森林，生成折外预测、阈值、独立留出评价及真实线性 SHAP。Use when 比较预测模型、评估泛化、按人或时间切分、输出 OOF。Do NOT use for 回归系数推断（stat-test）、只画现成预测（plot-ml）、量表计分（stat-survey）、研究设计审查（stat-research）。
---

# 统计学习实验

先问清预测时点、要预测的新对象、正类含义和主要指标。检查每个特征在预测时能否取得，剔除结局派生值、后验记录、标识符。清洗可用 `stat-clean`，禁止提前在全表插补、缩尾、拟合编码器、筛选特征或重采样。若有研究计划，先用 `stat-research` 锁定目标。

## 从一个可复查的比较开始

以下相对路径以本技能目录为准。CSV 或 XLSX 首张表，输出使用新的项目子目录。三种模型始终使用同一批行、同一组折。

```bash
python scripts/experiment.py study.csv --task binary --y event --x age,site_type,sleep --categorical site_type --split group --key campus --metric ap --shap --out results/risk
python ../plot-ml/scripts/plot_experiment.py results/risk/result.json --out results/risk_figs
python scripts/experiment.py sales.csv --task regression --y units --x lag7,promo --split time --key date --gap 6 --metric mae --out results/sales
```

- 独立样本二分类默认 `stratified`，结局必须为 0/1。可选 AP（默认，适合稀有正类）、AUC、Brier。若目标为成本最小或召回率约束，请另定决策规则，不能套用最大 F1。
- 连续结局默认 `random`，主指标 RMSE 或 MAE。`--folds 5 --test-size 0.2 --seed 42` 可覆盖。多次试验应记录全部种子，禁止挑测试集最好的种子。
- 新用户、新校区等按 `group` 切，`--key` 指实体列。未来预测按 `time` 切，键为日期时间，相同时间戳同组，`--gap` 按不同时间点计，结合预测跨度和标签可得时间设置。预热窗口没有 OOF。跨实体且跨时间的双重外推需另写切分器。
- 固定候选为先验概率或均值、Logistic 或 Ridge、120 棵树的随机森林。仅在每个训练折拟合中位数、标准化、众数和独热编码。开发集的汇总 OOF 主指标决定模型，二分类按每个模型的 OOF 最大 F1 选阈值。留出集仅评估选中模型。若另做调参，应在开发集内增加内层交叉验证。

## 提交检查

1. 核对 `result.json` 的变量、切分、逐折行号和选择依据。行号是读入表后的 0 基位置。`fold_metrics.csv` 用于观察波动，折间标准差不代表置信区间。
2. `oof.csv` 供模型选择，`test.csv` 供最终汇报。交付时同时给出基准、预测误差和主要局限。不要把二者混作同一批样本。按需调用 `stat-research` 核对结果与原表。
3. `--shap` 导出线性模型在留出行上的精确干预式 SHAP，按开发集变换后的均值计算 `βⱼ(xⱼ−E[Xⱼ])`。分类解释 log-odds，回归解释预测值。独热列分开展示，超过 15 列仅画前 15 项。加和校验使用全部列。此分解不表示因果效应，也不能替代树模型归因。
4. 连同附件一起保留 `result.json`。画图时校验指纹，已变更的 CSV 须重跑。人工查看最终 PNG、图例、类别名称和单位，确认与报告一致。
