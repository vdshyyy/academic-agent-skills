---
name: stat-clean
description: 拿到数据后的「脏表体检 + 可控清洗」两段式标准入口——不限场景。第一段只读体检产出完整报告（变量说明、描述性统计、MCAR/MAR 缺失机制、IQR+Z-score 异常值、哨兵伪值 -999/9999、脏数值文本、混合/非法/未来日期、分类空格与大小写分裂、质量评分）；第二段在用户确认口径后执行可控清洗，绝不覆盖原表，产出净表 + 逐列留痕《清洗日志.md》+ 清洗后复检报告。Invoke when 用户给了数据文件要「先看看数据」「出一份数据描述」「脏表体检」「数据清洗/预处理」「EDA」「这数据能用吗」。Do NOT use for 正式假设检验、两组/多组显著性对比、效应量或统计功效分析（请转用 `stat-test`）。
---

# stat-clean — 拿到数据：先体检开方，再可控清洗留痕

任何数据分析的标准开头都是两步：**先只读体检看清全部脏病 → 再按确认的口径可控清洗并留痕复检**。绝不做黑箱盲洗，也绝不跳过体检直接跑模型。

---

## 一、两段式标准用法

设技能根目录 `$D = "<SKILLS_DIR>\stat-clean"`：

### 阶段 1：只读脏表体检（永远先跑这一步，绝不改原文件）
```powershell
python "$D\scripts\make_report.py" 数据.xlsx --outdir ./描述
python "$D\scripts\make_report.py" 数据.csv  --outdir ./描述
```
产出 `数据描述报告.md`（纯文字无图，支持 `.xlsx/.xls/.csv/.parquet`，CSV 自动按 `utf-8-sig → utf-8 → gb18030 → gbk` 防 BOM 乱码），一次查清：
1. **规模与列名卫生**：行列数、重复行、整体缺失率、列名隐形空格/BOM；
2. **变量说明 & 描述性统计**：数值均值/标准差/中位数/极值/偏度，分类/量表频数；
3. **缺失机制筛查（MCAR 拒绝检验）**：对全部有效数值对照列做 Bonferroni 校正的 Mann-Whitney U 检验（仅作“是否拒绝 MCAR”筛查，明确声明未拒绝≠证明 MCAR、拒绝后仍须结合采集机制区分 MAR 与 MNAR，样本不足 <20 明说无法检验）；
4. **异常值 + 5 大脏格式专项体检**：
   - **数值异常 & 偏态变换参考**：同时报 `1.5×IQR` 与 `|z| > 3`；对 `|skew| > 1` 的强偏态列自动试算 `log1p` / `sqrt` / `Yeo-Johnson` 偏度改善幅度供建模参考；
   - **训练/测试防泄漏核验**（有切分列时）：运行 `python "$D\scripts\leakage_audit.py" 数据.csv --split-col split --entity-col id --time-col date`，自动查实体 ID 重叠、时间穿越与跨切分缺失漂移；
   - **哨兵伪值**：自动揪出 `-999`、`9999`、`999999` 等伪装成数字的缺失，以及 `"暂无"` / `"N/A"` / `"—"` / 纯空格等文本伪缺失；
   - **脏数值文本**：揪出带 `¥/$` 货币符、千分位逗号 `,`、`%` 百分号的文本数字列；
   - **日期/时间异常**：揪出混合日期格式、非法日期（如 `2025-02-30`）与异常未来日期；
   - **分类脏分裂**：揪出空格分裂（`"男"` vs `" 男 "`）、大小写分裂（`"Beijing"` vs `"beijing"`）与疑似拼写错字；
5. **分层处理建议与质量评分（0–100）**：把建议明确拆成 **`[卫生]`** 与 **`[决策]`** 两类，扣分项完全可追溯。

---

### 阶段 2：可控两层清洗与留痕审计（绝不覆盖原表）

看完体检报告后，严格按两层权限调用 `clean_data.py`：

```powershell
# Layer 1：纯卫生清洗（无统计口径争议、零数据泄漏风险，可先跑）
python "$D\scripts\clean_data.py" 原始表.csv --outdir ./cleaned --auto-sentinels --normalize-case --drop-constant

# Layer 2：加上与用户确认后的 [决策] 参数（如 MNAR 指示列、删高缺失列、插补或缩尾）
python "$D\scripts\clean_data.py" 原始表.csv --outdir ./cleaned `
  --auto-sentinels --normalize-case --drop-constant `
  --drop-high-missing 0.5 `
  --add-missing-flag 月收入 `
  --winsorize 消费额 --winsor-limits 0.01,0.99
```

**强制产出三件套（写入 `--outdir`，原文件只读不动）：**
1. `<文件名>_cleaned.csv`（或 `.xlsx`，用 `--format` 指定）—— 清洗后净表；
2. `清洗日志.md` —— 清洗前后行数/列数/重复行/缺失率/质量评分对比 + **逐列变更表（含解析失败条数与样例，绝不静默丢数）**；
3. `数据描述报告_清洗后.md` —— 自动复跑 `make_report.py` 确认问题消失、质量分提升。

---

## 二、铁律与防泄漏红线（绝对遵守）

1. **先体检、再对齐、后清洗**：涉及 `[决策]` 类操作（删缺失列、删行、插补、缩尾、删离群值），必须先展示体检报告并与用户对齐后再执行，严禁黑箱擅自删改统计口径。
2. **机器学习防数据泄漏（Anti-Leakage）**：
   - **纯卫生清洗**（去 BOM/空格、纯缺失词如 `暂无`/`N/A`/`缺失` 与确认哨兵转 `NaN`、千分位/货币/日期解析）**可以全表执行**，不会引入数据泄漏；**有实质业务语义的词（如问卷中的“无”）绝不自动洗成 `NaN`**，完全重复行默认保留并在日志标警（确认观测单位后再加 `--drop-duplicates`）；
   - **统计插补（`--impute-*`）、分位数缩尾（`--winsorize`）与标准化**：如果下游要做 **训练/测试集切分或交叉验证**，**严禁在全表提前执行**，必须在训练集内 `fit`、测试集上 `transform`！
   - 怀疑缺失本身携带信息（**MNAR**，如高收入人群拒填收入）时，优先用 `--add-missing-flag 列名` 保留 `<列>_was_missing` 二值指示列。
3. **不静默吞错**：任何数字/日期转换失败的单元格都会显式统计数量和样例写进 `清洗日志.md`；未来日期默认保留并标警，绝不偷偷删行。
4. **纯文字与数据可靠，不含图**：出统计图请转 `plot-editorial`（常规首选）或 `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network`；本技能产出的所有统计量均来自真实数据计算，零编造。

---

## 三、常用参数速查（`clean_data.py`）

| 参数 | 层级 | 作用 |
|---|---|---|
| `--auto-sentinels` / `--sentinels -999,9999` | Layer 1 卫生 | 将数值哨兵伪值转为真 `NaN` |
| `--percent-mode ratio\|value` | Layer 1 卫生 | 百分号转为小数比例（`0.185`，默认）或原数值（`18.5`） |
| `--normalize-case` | Layer 1 卫生 | 分类列大小写变体归并至最高频拼法 |
| `--drop-constant` | Layer 1 卫生 | 删除零方差常量列 |
| `--drop-duplicates` | Layer 2 决策 | 删除完全重复行（默认保留，防止误删无 ID 真实重复观测） |
| `--extra-nulls 无,不适用` | Layer 2 决策 | 仅在用户确认语义后，将特定业务词额外视为缺失 |
| `--drop-high-missing 0.5` | Layer 2 决策 | 删除缺失率 ≥ 阈值的整列 |
| `--add-missing-flag 列1,列2` | Layer 2 决策 | 为 MNAR 列新增 `<列>_was_missing` 指示列 |
| `--impute-numeric median\|mean` | Layer 2 决策 | 数值列简单插补（仅限描述性分析，ML 禁用全表插补） |
| `--impute-categorical mode` | Layer 2 决策 | 分类列众数插补 |
| `--winsorize 列1,列2` + `--winsor-limits 0.01,0.99` | Layer 2 决策 | 分位数缩尾抑制极端离群值 |
