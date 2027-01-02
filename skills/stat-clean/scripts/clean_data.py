#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
clean_data.py — 可控两层数据清洗与可追溯留痕脚本（绝不覆盖原文件）

分层设计（防静默丢数 + 防机器学习数据泄漏）：
  Layer 1 — 纯卫生清洗（默认启用，零统计泄漏风险）：
    - UTF-8-SIG/GB18030 容错读表 + 去除列名与文本单元格首尾空白/隐形换行
    - 文本伪缺失词（暂无 / N/A / null / — / 纯空格）转真 NaN
    - 数值哨兵值（按 --sentinels 或 --auto-sentinels）转真 NaN
    - 脏数值文本（货币符号 / 千分位逗号 / 百分号）转浮点，显式记录失败数与样例
    - 混合/文本日期列标准化为 YYYY-MM-DD（非法日期转 NaT 并记日志，未来日期标警）
    - 分类列空白合并（及可选 --normalize-case 统一大小写）
    - 删除全空行、全空列，默认保留完全重复行（以及可选 --drop-constant 删常量列）

  Layer 2 — 统计决策清洗（默认全部关闭，严格按确认后的参数执行）：
    - --drop-duplicates              确认观测单位后才删除完全重复行
    - --drop-high-missing 0.5         删除缺失率 >= 阈值的列
    - --add-missing-flag col1,col2    为疑似 MNAR 列新增 <col>_was_missing 二值指示列
    - --impute-numeric median|mean    数值列简单插补（仅用于描述分析；ML 任务请在训练集内 fit！）
    - --impute-categorical mode       分类列众数插补
    - --winsorize col1,col2           按分位数缩尾（默认 0.01,0.99）

输出（全部写入 --outdir，原文件只读不动）：
  - <stem>_cleaned.csv（或 --format xlsx）
  - 清洗日志.md（清洗前后规模/质量分对比 + 逐列变更表 + 失败样例）
  - 数据描述报告_清洗后.md（自动复跑 make_report.py 核验清洗效果）
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import make_report as mr


def _parse_csv_list(val: Optional[str]) -> List[str]:
    if not val:
        return []
    return [x.strip() for x in val.split(",") if x.strip()]


def clean_dataframe(
    df_raw: pd.DataFrame,
    *,
    drop_duplicates: bool = False,
    drop_empty: bool = True,
    drop_constant: bool = False,
    auto_sentinels: bool = False,
    sentinels: Optional[List[float]] = None,
    extra_nulls: Optional[List[str]] = None,
    percent_mode: str = "ratio",
    normalize_case: bool = False,
    drop_high_missing: Optional[float] = None,
    add_missing_flag: Optional[List[str]] = None,
    impute_numeric: Optional[str] = None,
    impute_categorical: Optional[str] = None,
    winsorize_cols: Optional[List[str]] = None,
    winsor_limits: Tuple[float, float] = (0.01, 0.99),
) -> Tuple[pd.DataFrame, List[Dict], List[str]]:
    df = df_raw.copy()
    col_logs: List[Dict] = []
    global_ops: List[str] = []
    null_vocab = set(mr.TEXT_PSEUDO_NULLS) | {x.strip().lower() for x in (extra_nulls or []) if x.strip()}

    # 1. Strip column names & deduplicate colliding column names safely
    raw_cols = list(df.columns)
    stripped_cols = [str(c).replace("\ufeff", "").replace("\r", "").replace("\n", " ").strip() for c in raw_cols]
    seen_cols: Dict[str, int] = {}
    clean_cols: List[str] = []
    collisions: List[str] = []
    for orig, base in zip(raw_cols, stripped_cols):
        name = base if base else "unnamed_col"
        if name not in seen_cols:
            seen_cols[name] = 1
            clean_cols.append(name)
        else:
            seen_cols[name] += 1
            cand = f"{name}_{seen_cols[name]}"
            while cand in seen_cols:
                seen_cols[name] += 1
                cand = f"{name}_{seen_cols[name]}"
            seen_cols[cand] = 1
            clean_cols.append(cand)
            collisions.append(f"`{orig}` → `{cand}`")
    renamed = sum(1 for a, b in zip(raw_cols, clean_cols) if str(a) != b)
    if renamed:
        df.columns = clean_cols
        global_ops.append(f"清理列名首尾空白/BOM：{renamed} 列")
    if collisions:
        global_ops.append(f"⚠️ 安全消解去空白后的同名列冲突（{len(collisions)} 列）：" + "、".join(collisions))

    # 2. Strip string whitespace + convert text pseudo-nulls -> NaN
    for col in list(df.columns):
        s = df[col]
        src_dtype = str(s.dtype)
        actions: List[str] = []
        fail_count = 0
        fail_samples: List[str] = []

        if not pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_datetime64_any_dtype(s):
            orig_non_na = int(s.notna().sum())
            # Strip whitespace and newlines inside string values
            s_str = s.map(lambda v: v.replace("\r", "").replace("\n", " ").strip() if isinstance(v, str) else v)
            ws_changed = int(((s.notna()) & (s.astype(str) != s_str.astype(str))).sum())
            if ws_changed:
                actions.append(f"去首尾空白 {ws_changed} 格")

            # Pseudo-nulls -> NaN (excludes business semantics like '无' unless explicitly passed via --extra-nulls)
            p_mask = s_str.map(lambda v: isinstance(v, str) and v.lower() in null_vocab)
            p_cnt = int(p_mask.sum())
            if p_cnt:
                s_str = s_str.mask(p_mask, np.nan)
                actions.append(f"伪缺失词转 NaN ({p_cnt} 格)")
            df[col] = s_str
            s = df[col]

            # Check if dirty date text -> standardize ISO YYYY-MM-DD
            dd = mr.detect_date_column(s)
            if dd is not None and not dd["is_native"]:
                non_na_mask = s.notna()
                norm_txt = s[non_na_mask].astype(str).map(mr.normalize_date_text)
                parsed_dt = mr.parse_datetime_safe(norm_txt)
                bad = parsed_dt.isna()
                fail_count = int(bad.sum())
                if fail_count:
                    fail_samples = list(s[non_na_mask][bad].astype(str).unique()[:3])
                # Warn on future dates (tz-safe incl. mixed-timezone object Series; do NOT silently drop!)
                today_lim = pd.Timestamp(datetime.now() + timedelta(days=1))
                ok_dt_raw = parsed_dt.dropna()
                ok_dt_naive = mr.strip_tz_naive(ok_dt_raw)
                fut_cnt = int((ok_dt_naive > today_lim).sum())
                formatted = pd.Series(np.nan, index=df.index, dtype="object")
                ok_dt = ok_dt_naive if not pd.api.types.is_datetime64_any_dtype(ok_dt_raw) else ok_dt_raw
                ok_dt = ok_dt.dropna()
                ok_idx = ok_dt.index
                has_time = bool(
                    len(ok_dt) > 0
                    and (
                        (ok_dt.dt.hour != 0)
                        | (ok_dt.dt.minute != 0)
                        | (ok_dt.dt.second != 0)
                        | (ok_dt.dt.microsecond != 0)
                    ).any()
                )
                has_micro = bool(len(ok_dt) > 0 and (ok_dt.dt.microsecond != 0).any())
                if has_micro:
                    dt_fmt = "%Y-%m-%d %H:%M:%S.%f"
                    note = "标准化日期时间 YYYY-MM-DD HH:MM:SS.ffffff（保留微秒精度）"
                elif has_time:
                    dt_fmt = "%Y-%m-%d %H:%M:%S"
                    note = "标准化日期时间 YYYY-MM-DD HH:MM:SS（保留原始时分秒精度）"
                else:
                    dt_fmt = "%Y-%m-%d"
                    note = "标准化日期 YYYY-MM-DD"
                formatted.loc[ok_idx] = ok_dt.dt.strftime(dt_fmt)
                df[col] = formatted
                if fut_cnt:
                    note += f"（⚠️ 保留 {fut_cnt} 个未来日期待人工复核）"
                actions.append(note)
                s = df[col]
            else:
                # Check if dirty numeric text -> float
                dn = mr.detect_dirty_numeric(s)
                if dn is not None:
                    new_vals: List[float] = []
                    for v in s:
                        if pd.isna(v):
                            new_vals.append(np.nan)
                            continue
                        num, is_pct = mr.strip_numeric_token(str(v))
                        if num is None:
                            fail_count += 1
                            if len(fail_samples) < 3 and str(v) not in fail_samples:
                                fail_samples.append(str(v))
                            new_vals.append(np.nan)
                        else:
                            if is_pct and percent_mode == "ratio":
                                num = num / 100.0
                            new_vals.append(num)
                    df[col] = pd.Series(new_vals, index=df.index, dtype="float64")
                    pct_tag = f"，百分号转{'小数比例' if percent_mode == 'ratio' else '原数值'}" if dn["has_percent"] else ""
                    actions.append(f"脏数值转浮点{pct_tag}")
                    s = df[col]
                elif normalize_case:
                    # Case-only unification: map case-variants to their most frequent spelling
                    non_na = s.dropna().astype(str)
                    if not non_na.empty:
                        vc = non_na.value_counts()
                        canon: Dict[str, str] = {}
                        for val in vc.index:
                            canon.setdefault(val.lower(), val)
                        mapped = s.map(lambda v: canon.get(v.lower(), v) if isinstance(v, str) else v)
                        chg = int(((s.notna()) & (s.astype(str) != mapped.astype(str))).sum())
                        if chg:
                            df[col] = mapped
                            actions.append(f"统一大小写归类 ({chg} 格)")
                            s = df[col]

        # Numeric sentinels -> NaN
        if mr.is_real_numeric(s):
            targets = list(sentinels or [])
            if auto_sentinels:
                for sv, _ in mr.detect_numeric_sentinels(s):
                    if sv not in targets:
                        targets.append(sv)
            if targets:
                smask = s.isin(targets)
                scnt = int(smask.sum())
                if scnt:
                    df[col] = s.mask(smask, np.nan)
                    s = df[col]
                    actions.append(f"哨兵值 {targets} 转 NaN ({scnt} 格)")

        col_logs.append({
            "col": col,
            "src_dtype": src_dtype,
            "dst_dtype": str(df[col].dtype),
            "actions": actions,
            "fail_count": fail_count,
            "fail_samples": fail_samples,
        })

    # 3. Drop all-empty rows/cols & exact duplicates
    if drop_empty:
        r0, c0 = df.shape
        df = df.dropna(axis=0, how="all")
        empty_cols = [c for c in df.columns if df[c].isna().all()]
        if empty_cols:
            df = df.drop(columns=empty_cols)
        if r0 - len(df) > 0:
            global_ops.append(f"删除全空行：{r0 - len(df)} 行")
        if empty_cols:
            global_ops.append(f"删除全空列：{len(empty_cols)} 列（{', '.join(empty_cols)}）")

    d_cnt = int(df.duplicated().sum())
    if drop_duplicates:
        if d_cnt:
            df = df.drop_duplicates().reset_index(drop=True)
            global_ops.append(f"[决策] 删除完全重复行：{d_cnt} 行")
    elif d_cnt:
        global_ops.append(
            f"⚠️ 检出 {d_cnt} 行完全重复（默认保留以防误删无 ID 真实重复观测；如确认属采集重复请显式加 `--drop-duplicates`）"
        )

    if drop_constant:
        const_cols = [c for c in df.columns if df[c].nunique(dropna=True) <= 1]
        if const_cols:
            df = df.drop(columns=const_cols)
            global_ops.append(f"删除常量列：{len(const_cols)} 列（{', '.join(const_cols)}）")

    # 4. Layer 2: Explicit user-approved statistical decisions
    if drop_high_missing is not None:
        hm_cols = [c for c in df.columns if df[c].isna().mean() >= drop_high_missing]
        if hm_cols:
            df = df.drop(columns=hm_cols)
            global_ops.append(f"[决策] 删除缺失率 ≥ {drop_high_missing:.0%} 的列：{', '.join(hm_cols)}")

    for fc in (add_missing_flag or []):
        if fc in df.columns:
            flag_name = f"{fc}_was_missing"
            df[flag_name] = df[fc].isna().astype(int)
            global_ops.append(f"[决策] 新增 MNAR 缺失指示列 `{flag_name}`（缺失计数 {int(df[flag_name].sum())}）")

    if impute_numeric in ("median", "mean"):
        imp_cols = []
        for c in df.columns:
            if mr.is_real_numeric(df[c]) and not c.endswith("_was_missing") and df[c].isna().any():
                fin = df[c].replace([np.inf, -np.inf], np.nan).dropna()
                if not fin.empty:
                    val = float(fin.median() if impute_numeric == "median" else fin.mean())
                    df[c] = df[c].fillna(val)
                    imp_cols.append(f"`{c}`={val:.3g}")
        if imp_cols:
            global_ops.append(f"[决策] 数值列 {impute_numeric} 插补（⚠️ 若做 ML 请改为训练集内 fit）：{', '.join(imp_cols)}")

    if impute_categorical == "mode":
        imp_cats = []
        for c in df.columns:
            if (
                not mr.is_real_numeric(df[c])
                and not pd.api.types.is_datetime64_any_dtype(df[c])
                and not pd.api.types.is_bool_dtype(df[c])
                and df[c].isna().any()
                and mr.classify(df[c]) in ("分类", "量表/有序", "高基数")
                and mr.detect_date_column(df[c]) is None
            ):
                m = df[c].mode(dropna=True)
                if not m.empty:
                    df[c] = df[c].fillna(m.iloc[0])
                    imp_cats.append(f"`{c}`=「{m.iloc[0]}」")
        if imp_cats:
            global_ops.append(f"[决策] 分类列众数插补：{', '.join(imp_cats)}")

    lo_q, hi_q = winsor_limits
    for wc in (winsorize_cols or []):
        if wc in df.columns and mr.is_real_numeric(df[wc]):
            v = df[wc].replace([np.inf, -np.inf], np.nan).dropna()
            if len(v) >= 10:
                lo_v, hi_v = float(v.quantile(lo_q)), float(v.quantile(hi_q))
                clipped = int(((df[wc] < lo_v) | (df[wc] > hi_v)).sum())
                df[wc] = df[wc].clip(lower=lo_v, upper=hi_v)
                global_ops.append(f"[决策] `{wc}` 分位数缩尾 [{lo_q:.0%}, {hi_q:.0%}] -> [{lo_v:.3g}, {hi_v:.3g}]（调整 {clipped} 格）")

    # Sync final dtypes in col_logs
    for rec in col_logs:
        rec["dst_dtype"] = str(df[rec["col"]].dtype) if rec["col"] in df.columns else "(已删除)"

    return df, col_logs, global_ops


def render_clean_log(
    in_path: Path,
    out_data: Path,
    df_before: pd.DataFrame,
    df_after: pd.DataFrame,
    col_logs: List[Dict],
    global_ops: List[str],
) -> str:
    s0, t0, _ = mr.compute_quality_score(df_before)
    s1, t1, _ = mr.compute_quality_score(df_after)
    m0 = df_before.isna().sum().sum() / max(1, df_before.size)
    m1 = df_after.isna().sum().sum() / max(1, df_after.size)

    L = [f"# 数据清洗日志：{in_path.name}\n"]
    L.append(f"- 原始文件（只读未改）：`{in_path}`")
    L.append(f"- 清洗产出：`{out_data}`")
    L.append(f"- 执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    L.append("## 一、清洗前后总览对比\n")
    L.append("| 指标 | 清洗前 | 清洗后 | 变化 |")
    L.append("|---|---|---|---|")
    L.append(f"| 行数 | {len(df_before)} | {len(df_after)} | {len(df_after) - len(df_before):+d} |")
    L.append(f"| 列数 | {df_before.shape[1]} | {df_after.shape[1]} | {df_after.shape[1] - df_before.shape[1]:+d} |")
    L.append(f"| 完全重复行 | {int(df_before.duplicated().sum())} | {int(df_after.duplicated().sum())} | {int(df_after.duplicated().sum()) - int(df_before.duplicated().sum()):+d} |")
    L.append(f"| 缺失率 | {m0:.2%} | {m1:.2%} | {m1 - m0:+.2%} |")
    L.append(f"| 质量评分 | **{s0} ({t0})** | **{s1} ({t1})** | **{s1 - s0:+d}** |\n")

    L.append("## 二、全局清洗操作\n")
    L.extend([f"- {op}" for op in global_ops] if global_ops else ["- 无全局行列级改动"])

    L.append("\n## 三、逐列清洗明细与失败核验\n")
    L.append("| 列名 | 原类型 | 现类型 | 执行动作 | 解析失败数与样例 |")
    L.append("|---|---|---|---|---|")
    for rec in col_logs:
        act = "；".join(rec["actions"]) if rec["actions"] else "保持原样"
        fail = f"**{rec['fail_count']}**（{'、'.join(rec['fail_samples'])}）" if rec["fail_count"] else "0"
        L.append(f"| `{rec['col']}` | {rec['src_dtype']} | {rec['dst_dtype']} | {act} | {fail} |")

    L.append("\n---\n")
    L.append("注：若后续进行机器学习训练/测试切分，请勿在全表使用 `--impute-*` 或 `--winsorize`，改在训练集内部 `fit` 并在测试集 `transform` 以防数据泄漏。")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description="可控两层数据清洗与留痕审计（绝不覆盖原文件）。")
    ap.add_argument("input", help="原始数据文件 (.xlsx/.xls/.csv/.parquet)")
    ap.add_argument("--outdir", default=None, help="清洗输出目录")
    ap.add_argument("--sheet", default=None, help="Excel 工作表名")
    ap.add_argument("--format", choices=("auto", "csv", "xlsx"), default="auto", help="输出表格格式")
    ap.add_argument("--drop-duplicates", action="store_true", help="[决策] 删除完全重复行（默认保留，确认观测单位后再开启以防误删）")
    ap.add_argument("--keep-duplicates", action="store_true", help="向后兼容参数（当前默认即保留重复行）")
    ap.add_argument("--extra-nulls", default=None, help="[决策] 额外指定视为缺失的文本词（逗号分隔，如 无,不适用）")
    ap.add_argument("--drop-constant", action="store_true", help="删除常量列")
    ap.add_argument("--auto-sentinels", action="store_true", help="自动把检出的数值哨兵值（-999/9999等）转为 NaN")
    ap.add_argument("--sentinels", default=None, help="手动指定哨兵值列表，逗号分隔，如 -999,9999")
    ap.add_argument("--percent-mode", choices=("ratio", "value"), default="ratio", help="百分号转小数比例(0.185)或原数值(18.5)")
    ap.add_argument("--normalize-case", action="store_true", help="统一分类列大小写分裂（归并到最高频拼法）")
    ap.add_argument("--drop-high-missing", type=float, default=None, help="[决策] 删除缺失率 >= 该阈值的列（如 0.5）")
    ap.add_argument("--add-missing-flag", default=None, help="[决策] 为指定列添加 <col>_was_missing 指示列（逗号分隔）")
    ap.add_argument("--impute-numeric", choices=("median", "mean"), default=None, help="[决策] 数值列插补")
    ap.add_argument("--impute-categorical", choices=("mode",), default=None, help="[决策] 分类列众数插补")
    ap.add_argument("--winsorize", default=None, help="[决策] 需要分位数缩尾的数值列（逗号分隔）")
    ap.add_argument("--winsor-limits", default="0.01,0.99", help="缩尾上下分位点，默认 0.01,0.99")
    args = ap.parse_args()

    in_path = Path(args.input).resolve()
    if not in_path.is_file():
        raise SystemExit(f"文件不存在: {in_path}")
    outdir = Path(args.outdir or in_path.parent / f"{in_path.stem}_cleaned").resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    df_before = mr.load(in_path, args.sheet)
    sent_list = [float(x) for x in _parse_csv_list(args.sentinels)] if args.sentinels else None
    lo_q, hi_q = [float(x) for x in args.winsor_limits.split(",")]

    df_after, col_logs, global_ops = clean_dataframe(
        df_before,
        drop_duplicates=bool(args.drop_duplicates and not args.keep_duplicates),
        drop_empty=True,
        drop_constant=args.drop_constant,
        auto_sentinels=args.auto_sentinels,
        sentinels=sent_list,
        extra_nulls=_parse_csv_list(args.extra_nulls),
        percent_mode=args.percent_mode,
        normalize_case=args.normalize_case,
        drop_high_missing=args.drop_high_missing,
        add_missing_flag=_parse_csv_list(args.add_missing_flag),
        impute_numeric=args.impute_numeric,
        impute_categorical=args.impute_categorical,
        winsorize_cols=_parse_csv_list(args.winsorize),
        winsor_limits=(lo_q, hi_q),
    )

    fmt = args.format
    if fmt == "auto":
        fmt = "xlsx" if in_path.suffix.lower() in (".xlsx", ".xls") else "csv"
    out_data = outdir / f"{in_path.stem}_cleaned.{fmt}"
    if fmt == "xlsx":
        df_after.to_excel(out_data, index=False)
    else:
        df_after.to_csv(out_data, index=False, encoding="utf-8-sig")

    log_md = render_clean_log(in_path, out_data, df_before, df_after, col_logs, global_ops)
    log_path = outdir / "清洗日志.md"
    log_path.write_text(log_md, encoding="utf-8")

    # Auto re-profile cleaned table
    after_md = mr.build(df_after, f"{in_path.stem}（清洗后）")
    after_rep = outdir / "数据描述报告_清洗后.md"
    after_rep.write_text(after_md, encoding="utf-8")

    print(log_md)
    print(f"\n[净表] {out_data}")
    print(f"[日志] {log_path}")
    print(f"[复检] {after_rep}")


if __name__ == "__main__":
    main()
