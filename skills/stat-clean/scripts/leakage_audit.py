#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
leakage_audit.py — 机器学习训练/测试切分防泄漏核验工具（吸收自 K-Dense-AI EDA 规程）

只读检查 3 类最隐蔽的数据泄漏：
  1. 实体 ID 跨切分重叠（如同一用户/患者/站点同时出现在 train 与 test）
  2. 时间区间穿越（如 train 最大时间戳晚于 test 最小时间戳）
  3. 各切分之间的缺失率显著漂移

用法:
  python scripts/leakage_audit.py dataset.csv --split-col split --entity-col user_id --time-col reg_date
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import make_report as mr


def audit_split_leakage(
    df: pd.DataFrame,
    split_col: str,
    *,
    entity_col: str | None = None,
    time_col: str | None = None,
) -> str:
    if split_col not in df.columns:
        raise SystemExit(f"切分列不存在: {split_col}")
    splits = [str(s) for s in df[split_col].dropna().unique()]
    if len(splits) < 2:
        raise SystemExit(f"切分列 `{split_col}` 仅包含 {len(splits)} 个唯一值，无法做跨切分核验")

    L: List[str] = [f"# 训练/测试切分防泄漏核验报告（按 `{split_col}`）\n"]
    L.append("## 一、切分规模分布\n")
    vc = df[split_col].astype(str).value_counts()
    for k, v in vc.items():
        L.append(f"- `{k}`：**{v}** 行（{v / len(df):.1%}）")

    risks = 0

    # 1. Entity overlap check
    if entity_col:
        if entity_col not in df.columns:
            raise SystemExit(f"实体 ID 列不存在: {entity_col}")
        L.append(f"\n## 二、实体 ID 跨切分重叠核验（`{entity_col}`）\n")
        sets = {s: set(df.loc[df[split_col].astype(str) == s, entity_col].dropna().astype(str)) for s in splits}
        found_overlap = False
        for i in range(len(splits)):
            for j in range(i + 1, len(splits)):
                a, b = splits[i], splits[j]
                inter = sets[a] & sets[b]
                if inter:
                    found_overlap = True
                    risks += 1
                    L.append(f"- ⚠️ **严重泄漏风险**：`{a}` 与 `{b}` 共享 **{len(inter)}** 个实体 ID（请改用 `GroupKFold` / `GroupShuffleSplit` 按实体切分！）")
        if not found_overlap:
            L.append(f"- ✅ 未发现 `{entity_col}` 跨切分重叠（注：仍需结合业务确认无隐式群体关联）。")

    # 2. Temporal overlap check
    if time_col:
        if time_col not in df.columns:
            raise SystemExit(f"时间列不存在: {time_col}")
        L.append(f"\n## 三、时间区间穿越核验（`{time_col}`）\n")
        dt = pd.to_datetime(
            df[time_col].astype(str).str.replace("年", "-").str.replace("月", "-").str.replace("日", ""),
            errors="coerce",
            format="mixed",
        )
        ranges = {}
        L.append("| 切分 | 有效时间数 | 最早时间 | 最晚时间 |")
        L.append("|---|---|---|---|")
        for s in splits:
            sub = dt[df[split_col].astype(str) == s].dropna()
            if not sub.empty:
                ranges[s] = (sub.min(), sub.max())
                L.append(f"| `{s}` | {len(sub)} | {sub.min().date()} | {sub.max().date()} |")
        for i in range(len(splits)):
            for j in range(i + 1, len(splits)):
                a, b = splits[i], splits[j]
                if a in ranges and b in ranges:
                    lo_a, hi_a = ranges[a]
                    lo_b, hi_b = ranges[b]
                    if lo_a <= hi_b and lo_b <= hi_a:
                        risks += 1
                        L.append(f"\n- ⚠️ **时间区间重叠**：`{a}` [{lo_a.date()} ~ {hi_a.date()}] 与 `{b}` [{lo_b.date()} ~ {hi_b.date()}] 存在时间交叠（若是预测未来任务，请改用时间切分 `TimeSeriesSplit`！）")
                    else:
                        # Detect reverse time-travel (e.g., train split strictly AFTER val/test split)
                        # Use word-boundary tokens so splits like 'control'/'extra'/'strict' never match 'tr'
                        al, bl = a.lower(), b.lower()
                        _train_re = re.compile(r"(?:^|[^a-z])(train|training|tr)(?:[^a-z]|$)")
                        _eval_re = re.compile(r"(?:^|[^a-z])(test|testing|val|valid|validation|dev|eval|evaluation)(?:[^a-z]|$)")
                        a_is_train = bool(_train_re.search(al))
                        b_is_train = bool(_train_re.search(bl))
                        a_is_eval = bool(_eval_re.search(al))
                        b_is_eval = bool(_eval_re.search(bl))
                        if (a_is_train and b_is_eval and lo_a > hi_b) or (b_is_train and a_is_eval and lo_b > hi_a):
                            risks += 1
                            tr_n, tr_r = (a, ranges[a]) if a_is_train else (b, ranges[b])
                            ev_n, ev_r = (b, ranges[b]) if a_is_train else (a, ranges[a])
                            L.append(
                                f"\n- ⚠️ **反向时间穿越（未来信息泄漏）**：训练集 `{tr_n}` [{tr_r[0].date()} ~ {tr_r[1].date()}] "
                                f"整体晚于评估集 `{ev_n}` [{ev_r[0].date()} ~ {ev_r[1].date()}]，严禁拿未来数据训练预测过去！"
                            )

    # 3. Missingness shift across splits
    L.append("\n## 四、各切分缺失率漂移核验（差值 ≥ 10%）\n")
    shifts = []
    for c in df.columns:
        if c == split_col:
            continue
        rates = {s: float(df.loc[df[split_col].astype(str) == s, c].isna().mean()) for s in splits}
        span = max(rates.values()) - min(rates.values())
        if span >= 0.10:
            detail = "、".join(f"{k}={v:.1%}" for k, v in rates.items())
            shifts.append(f"- ⚠️ `{c}` 跨切分缺失率差异 **{span:.1%}**（{detail}）")
    if shifts:
        risks += len(shifts)
        L.extend(shifts)
    else:
        L.append("- ✅ 各特征跨切分缺失率分布基本一致（差异均 < 10%）。")

    L.append(f"\n## 五、核验结论\n\n- 检出潜在泄漏/漂移警示项：**{risks}** 项。")
    L.append("- 提示：无重叠提示不代表绝对独立；插补器、缩尾阈值、标准化与特征选择均须仅在训练集 `fit`。")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description="检查训练/测试集实体重叠、时间穿越与缺失率漂移。")
    ap.add_argument("input", help="数据文件 (.csv/.xlsx/.parquet)")
    ap.add_argument("--split-col", required=True, help="切分标签列（如 train/val/test）")
    ap.add_argument("--entity-col", default=None, help="实体/用户/样本 ID 列")
    ap.add_argument("--time-col", default=None, help="日期/时间列")
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    df = mr.load(Path(args.input), args.sheet)
    md = audit_split_leakage(df, args.split_col, entity_col=args.entity_col, time_col=args.time_col)
    print(md)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md, encoding="utf-8")
        print(f"\n[已保存] {out_p}")


if __name__ == "__main__":
    main()
