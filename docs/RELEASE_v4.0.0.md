## 4.0 · 从研究计划到留出评估

本版合并原计划的 3.4.1 修补，新增三个研究入口。18 个活跃技能与 2 个共享库保持分组安装，现有统计命令仍然可用。

- **stat-ml** 对表格二分类与回归执行统一分折、折内预处理、基准与模型比较，并分开导出折外预测和最终留出结果。线性模型支持精确 SHAP 分解和加和核验。
- **stat-survey** 处理作答筛查、反向计分、α 与单因子 ω、KMO 与 Bartlett、主轴 EFA、简单结构 CFA、连续观测变量的中介与调节。
- **stat-research** 核对研究计划、切分、逐行预测和结论边界，可生成五条答辩追问。
- **统计与绘图修补** 相关热图默认采用 BH-FDR。复现原始 p 值请使用 `--p-adjust none`。Logistic 明确标注样本内指标，重复测量提示重复单元，回归诊断支持与推断一致的分类编码。

### 试跑

在仓库根目录执行 `python examples/student_study/run_study.py --out study_run`。使用新目录，保留结果清单及其附件。[查看分步说明](https://github.com/vdshyyy/academic-workbench-skills/tree/v4.0.0/examples/student_study)

### 适用范围

问卷模型以近似连续题项和独立样本为前提。预测实验使用固定候选模型，SHAP 只解释线性对照模型。研究审查不能自动证明因果识别、代表性或样本独立性。

[完整更新记录](https://github.com/vdshyyy/academic-workbench-skills/blob/v4.0.0/CHANGELOG.md)
