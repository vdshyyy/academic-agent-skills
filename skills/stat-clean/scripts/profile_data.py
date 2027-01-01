#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据画像：给一份数据，输出中文摘要（markdown）+ 完整 HTML 报告。

用法:
    python profile_data.py 数据.xlsx
    python profile_data.py 数据.xlsx --outdir ./profile
    python profile_data.py 数据.xlsx --summary-only      # 只要 markdown 摘要
    python profile_data.py 数据.xlsx --sheet Sheet2
"""
from __future__ import annotations
import argparse
import os
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd


def load(path: Path, sheet: str | None) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0)
    if ext == ".csv":
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                return pd.read_csv(path, encoding=enc)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(path, encoding="utf-8", errors="replace")
    raise SystemExit(f"不支持的文件类型: {ext}（支持 .xlsx/.xls/.csv）")


def is_scale_like(s: pd.Series) -> bool:
    """判断是不是李克特量表那种有序分类（3-7 个含明显顺序词的互斥档位）"""
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return False
    import re
    vals = s.dropna().astype(str)
    n = vals.nunique()
    hint = re.compile(r"(非常|比较|一般|不太|完全|同意|满意|经常|偶尔|从不|总是|几乎|极高|较高|中等|较低|极低|strongly|agree|disagree|neutral|often|never|always)", re.I)
    return 3 <= n <= 7 and any(hint.search(u) for u in vals.unique())


def summarize(df: pd.DataFrame, name: str) -> str:
    n, p = df.shape
    out = [f"# 数据画像：{name}\n"]
    out.append(f"- 规模：**{n} 行 × {p} 列**")
    out.append(f"- 完全重复行：{int(df.duplicated().sum())}")
    miss_total = int(df.isna().sum().sum())
    out.append(f"- 缺失单元格：{miss_total}（{miss_total / (n * p):.1%}）"
               if n * p else "- 缺失单元格：0")
    out.append("")

    rows = []
    for c in df.columns:
        s = df[c]
        miss = s.isna().mean()
        nun = s.nunique(dropna=True)
        if pd.api.types.is_numeric_dtype(s) and not is_scale_like(s):
            kind = "数值"
            q1, q3 = s.quantile(.25), s.quantile(.75)
            iqr = q3 - q1
            out_n = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
            desc = f"均值 {s.mean():.2f}，中位 {s.median():.2f}，std {s.std():.2f}"
            if out_n:
                desc += f"，异常 {out_n} 个"
        elif is_scale_like(s):
            kind = "量表"
            vc = s.value_counts(dropna=True)
            desc = f"{nun} 档，最多「{str(vc.index[0])[:12]}」占 {vc.iloc[0] / len(s):.0%}"
        else:
            kind = "分类"
            vc = s.value_counts(dropna=True)
            top = vc.index[0] if len(vc) else "-"
            share = vc.iloc[0] / len(s) if len(vc) else 0
            desc = f"{nun} 类，最多「{str(top)[:12]}」占 {share:.0%}"
        rows.append((str(c)[:30], kind, f"{miss:.0%}" if miss else "0", nun, desc))

    out.append("| 列名 | 类型 | 缺失 | 唯一值 | 特点 |")
    out.append("|---|---|---|---|---|")
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")

    # 需要注意的地方
    out.append("\n## 需要注意的地方")
    issues = []
    for c in df.columns:
        s = df[c]
        if s.nunique(dropna=True) <= 1:
            issues.append(f"- `{c}`：**常量列**，只有一种取值，没有信息量")
        if s.isna().mean() > 0.3:
            issues.append(f"- `{c}`：缺失 **{s.isna().mean():.0%}**，超过 30%")
        if not pd.api.types.is_numeric_dtype(s) and s.nunique(dropna=True) > 30:
            issues.append(f"- `{c}`：分类但有 **{s.nunique()}** 个取值，可能是 ID、时间戳或自由文本")
        if (s.astype(str) == "(跳过)").mean() > 0.1:
            issues.append(f"- `{c}`：有 **{(s.astype(str) == '(跳过)').mean():.0%}** 是跳过作答，说明存在跳题逻辑")

    num = df.select_dtypes(include=np.number)
    if len(num.columns) > 1:
        corr = num.corr().abs()
        upper = corr.where(np.triu(np.ones(corr.shape), k=1).astype(bool))
        for (a, b), v in upper.stack().sort_values(ascending=False).head(3).items():
            if v > 0.7:
                issues.append(f"- `{a}` 与 `{b}` 相关 **{v:.2f}**，可能共线")

    # 类别不平衡
    for c in df.select_dtypes(exclude=np.number).columns:
        vc = df[c].value_counts(dropna=True)
        if len(vc) >= 2 and vc.iloc[0] / vc.sum() > 0.85:
            issues.append(f"- `{c}`：**严重不平衡**，最大类占 {vc.iloc[0] / vc.sum():.0%}")

    out.append("\n".join(issues) if issues else "- 没有发现明显问题")

    # 快速提示
    out.append("\n## 下一步")
    out.append("- 要体检完整报告（含缺失机制与脏格式），用 `python scripts/make_report.py <数据>`")
    out.append("- 要可控两层清洗并留痕，用 `python scripts/clean_data.py <数据>`")
    out.append("- 要出图，用 `plot-editorial` / `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network`（数据图）或 `plot-wolfram`（解析数学图）")
    return "\n".join(out)


def to_json(df: pd.DataFrame, name: str) -> dict:
    """结构化输出，供后续写叙事/报告用"""
    n, p = df.shape
    cols = []
    for c in df.columns:
        s = df[c]
        info = {
            "name": str(c),
            "dtype": str(s.dtype),
            "null_pct": round(float(s.isna().mean()) * 100, 1),
            "unique": int(s.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(s) and not is_scale_like(s):
            info["kind"] = "numeric"
            info["mean"] = round(float(s.mean()), 3) if s.notna().any() else None
            info["median"] = round(float(s.median()), 3) if s.notna().any() else None
            info["std"] = round(float(s.std()), 3) if s.notna().sum() > 1 else None
            q1, q3 = s.quantile(.25), s.quantile(.75)
            iqr = q3 - q1
            info["outliers"] = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        else:
            info["kind"] = "scale" if is_scale_like(s) else "categorical"
            vc = s.value_counts(dropna=True).head(5)
            info["top_values"] = [[str(k), int(v)] for k, v in vc.items()]
        cols.append(info)
    return {"name": name, "shape": [n, p],
            "duplicated_rows": int(df.duplicated().sum()),
            "missing_cells": int(df.isna().sum().sum()), "columns": cols}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--summary-only", action="store_true")
    ap.add_argument("--json", action="store_true", help="额外输出 profile.json")
    ap.add_argument("--title", default=None)
    args = ap.parse_args()

    path = Path(args.input)
    if not path.exists():
        raise SystemExit(f"文件不存在: {path}")

    outdir = Path(args.outdir or path.parent / f"{path.stem}_profile")
    outdir.mkdir(parents=True, exist_ok=True)

    df = load(path, args.sheet)
    name = args.title or path.stem

    md = summarize(df, name)
    md_path = outdir / "画像摘要.md"
    md_path.write_text(md, encoding="utf-8")
    print(md)
    print(f"\n[摘要] {md_path}")

    if args.json:
        import json
        jp = outdir / "profile.json"
        jp.write_text(json.dumps(to_json(df, name), ensure_ascii=False, indent=2),
                      encoding="utf-8")
        print(f"[JSON] {jp}")

    if not args.summary_only:
        try:
            from ydata_profiling import ProfileReport
            prof = ProfileReport(
                df, title=f"数据画像：{name}", explorative=True,
                minimal=(len(df) > 20000), progress_bar=False,
                html={"style": {"full_width": True}},
            )
            html_path = outdir / "完整画像.html"
            prof.to_file(str(html_path))
            print(f"[报告] {html_path}  ({html_path.stat().st_size / 1024:.0f} KB)")
        except ImportError:
            print("[跳过] 没有 ydata-profiling，只出了 markdown 摘要")
            print("       安装：pip install ydata-profiling")


if __name__ == "__main__":
    main()
