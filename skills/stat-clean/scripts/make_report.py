# -*- coding: utf-8 -*-
"""
数据描述报告（任何数据分析的第一步 — 融合脏格式/哨兵值/日期/分类分裂/MCAR-MAR 完整体检）
输入：xlsx/xls/csv/parquet → 输出：数据描述报告.md（无图，绝不修改原数据）

用法:
    python make_report.py 数据.xlsx
    python make_report.py 数据.xlsx --outdir ./描述
    python make_report.py 数据.xlsx --sheet Sheet2
"""
from __future__ import annotations

import argparse
import math
import re
import sys
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd

# ---------------------------------------------------------------- 常量词表
# 注意：有意不包含「无」等具有实质业务语义的中文分类值（如吸烟史/违约记录：有/无），避免误洗成缺失扭曲结论
TEXT_PSEUDO_NULLS = {
    "", "n/a", "na", "null", "none", "nan", "nil", "#n/a", "missing", "unknown",
    "-", "—", "--", "——", "暂无", "未知", "缺失", "空",
}
NUMERIC_SENTINELS = (-99999, -9999, -999, -99, 9999, 99999, 999999, 9999999, 99999999)

_NUM_CLEAN_RE = re.compile(r"^[\s¥￥$€£+−-]*\d{1,3}(?:,\d{3})*(?:\.\d+)?%?\s*$|^[\s¥￥$€£+−-]*\d+(?:\.\d+)?%?\s*$")
_DATE_LIKE_RE = re.compile(
    r"^\s*(?:\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2}日?(?:[\sT]\d{1,2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?(?:Z|[+-]\d{2}:?\d{2})?)?|\d{1,2}/\d{1,2}/\d{4})\s*$"
)
_LIKERT_HINT_RE = re.compile(r"(非常|比较|一般|不太|完全|同意|满意|经常|偶尔|从不|总是|几乎|极高|较高|中等|较低|极低|strongly|agree|disagree|neutral|often|never|always)", re.I)


def is_real_numeric(s: pd.Series) -> bool:
    """True for int/float numeric Series, explicitly excluding bool (pandas considers bool numeric!)."""
    return bool(pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s))


def normalize_date_text(val: str) -> str:
    """Normalize Chinese/dot date separators WITHOUT mangling fractional seconds like .123456."""
    s = str(val).replace("年", "-").replace("月", "-").replace("日", "")
    return re.sub(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", r"\1/\2/\3", s)


def parse_datetime_safe(series: pd.Series) -> pd.Series:
    """跨 pandas 2.x/3.x 安全解析混合格式与混合时区日期文本，避免 Mixed timezones ValueError 或 object 退化。"""
    try:
        dt = pd.to_datetime(series, errors="coerce", format="mixed")
    except ValueError:
        dt = pd.to_datetime(series, errors="coerce", format="mixed", utc=True)
    if not pd.api.types.is_datetime64_any_dtype(dt):
        dt = pd.to_datetime(series, errors="coerce", format="mixed", utc=True)
    return dt


def strip_tz_naive(dt_series: pd.Series) -> pd.Series:
    """将带时区或混合时区的 datetime Series 统一转为 UTC 后去时区（tz-naive），避免与本地 Timestamp 比较崩栈。"""
    if dt_series.empty:
        return dt_series
    if not pd.api.types.is_datetime64_any_dtype(dt_series):
        # Mixed tz-aware & tz-naive strings return object dtype from pd.to_datetime(format="mixed")
        return pd.to_datetime(dt_series, utc=True, errors="coerce").dt.tz_localize(None)
    if getattr(dt_series.dt, "tz", None) is not None:
        return dt_series.dt.tz_convert("UTC").dt.tz_localize(None)
    return dt_series


# ---------------------------------------------------------------- 读取（UTF-8-SIG 优先，防 BOM 隐形字符）
def load(path: Path, sheet=None) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path, sheet_name=sheet or 0)
    if ext == ".parquet":
        return pd.read_parquet(path)
    if ext == ".csv":
        for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                return pd.read_csv(path, encoding=enc)
            except UnicodeDecodeError:
                continue
        return pd.read_csv(path, encoding="utf-8", errors="replace")
    raise SystemExit(f"不支持的文件类型: {ext}（支持 .xlsx/.xls/.csv/.parquet）")


# ---------------------------------------------------------------- 专项脏数据探测器（吸收自 data-cleaning-skills）
def is_pseudo_null_str(val) -> bool:
    if pd.isna(val):
        return False
    s = str(val).strip()
    return s.lower() in TEXT_PSEUDO_NULLS


def detect_text_pseudo_nulls(s: pd.Series) -> Tuple[int, List[str]]:
    """检出伪装成非空的文本占位缺失（如 '暂无'/'N/A'/'—'/纯空格）。"""
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
        return 0, []
    non_na = s.dropna().astype(str)
    if non_na.empty:
        return 0, []
    mask = non_na.map(lambda x: x.strip().lower() in TEXT_PSEUDO_NULLS)
    cnt = int(mask.sum())
    if cnt == 0:
        return 0, []
    samples = []
    for v in non_na[mask].unique()[:4]:
        samples.append("<纯空格>" if v.strip() == "" else v.strip())
    return cnt, samples


def detect_numeric_sentinels(s: pd.Series) -> List[Tuple[float, int]]:
    """检出数值列中疑似哨兵伪值（-999 / 9999 / 999999 等），耐受高比例（如 30%）污染不崩溃。"""
    if not is_real_numeric(s):
        return []
    v = s.replace([np.inf, -np.inf], np.nan).dropna()
    if len(v) < 8:
        return []
    found: List[Tuple[float, int]] = []
    for sent in NUMERIC_SENTINELS:
        cnt = int((v == sent).sum())
        if cnt == 0 or cnt == len(v):
            continue
        # Evaluate bulk distribution excluding the candidate sentinel itself (prevents 25%+ IQR breakdown)
        bulk = v[v != sent]
        if len(bulk) < 4:
            continue
        q1, q3 = float(bulk.quantile(0.25)), float(bulk.quantile(0.75))
        iqr = max(q3 - q1, 1e-9)
        med = float(bulk.median())
        far_lo = sent < q1 - 2.5 * iqr
        far_hi = sent > q3 + 2.5 * iqr
        if far_lo or far_hi or (sent <= -99 and med > 0 and q1 >= 0):
            found.append((sent, cnt))
    return found


def strip_numeric_token(val: str) -> Tuple[Optional[float], bool]:
    """尝试把带货币符号/合法千分位逗号/百分号/前置负号/会计括号负数的脏数字文本解析为浮点，返回 (值, 是否百分号)。"""
    s = str(val).strip()
    if not s or s.lower() in TEXT_PSEUDO_NULLS:
        return None, False
    is_pct = s.endswith("%")
    s_clean = s.rstrip("%").strip().replace("−", "-")
    sign = ""
    # Accounting negative format: ($350.00) or (1,200.5)
    if s_clean.startswith("(") and s_clean.endswith(")") and len(s_clean) > 2:
        sign = "-"
        s_clean = s_clean[1:-1].strip()
    elif s_clean.startswith(("-", "+")):
        sign = s_clean[0]
        s_clean = s_clean[1:].strip()
    s_clean = re.sub(r"^[¥￥$€£\s]+", "", s_clean)
    if sign and s_clean.startswith(("-", "+")):
        return None, False
    # Validate thousands commas strictly (reject European decimal commas like '12,5' -> never silently 10x!)
    s_no_space = s_clean.replace(" ", "")
    if "," in s_no_space:
        int_part = s_no_space.split(".", 1)[0]
        if not re.match(r"^\d{1,3}(?:,\d{3})+$", int_part):
            return None, False
        s_no_space = s_no_space.replace(",", "")
    try:
        num = float(sign + s_no_space)
        if math.isfinite(num):
            return num, is_pct
    except ValueError:
        pass
    return None, False


def detect_dirty_numeric(s: pd.Series) -> Optional[Dict]:
    """探测被存成文本的脏数值列（如 '¥1,250.50'、'18.5%'、含 '暂无' 的数字列）；保护前导零编号/邮编不被误洗。"""
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
        return None
    non_na = s.dropna().astype(str)
    real_vals = [v for v in non_na if v.strip().lower() not in TEXT_PSEUDO_NULLS]
    if len(real_vals) < 3:
        return None
    # Protect leading-zero code/zip/ID columns (e.g. '010000', '00123') from silent float conversion
    lead_zero_cnt = sum(1 for v in real_vals if re.match(r"^0\d+$", v.strip()))
    if lead_zero_cnt / len(real_vals) >= 0.30:
        return None
    parsed = 0
    pct_cnt = 0
    dirty_samples: List[str] = []
    fail_samples: List[str] = []
    for v in real_vals:
        num, is_pct = strip_numeric_token(v)
        if num is not None:
            parsed += 1
            if is_pct:
                pct_cnt += 1
            if any(ch in v for ch in ("¥", "￥", "$", "€", ",", "%")) or v != v.strip():
                if len(dirty_samples) < 3 and v.strip() not in dirty_samples:
                    dirty_samples.append(v.strip())
        else:
            if len(fail_samples) < 3 and v.strip() not in fail_samples:
                fail_samples.append(v.strip())
    ratio = parsed / len(real_vals)
    if ratio >= 0.60:
        return {
            "parse_ratio": ratio,
            "parsed": parsed,
            "failed": len(real_vals) - parsed,
            "has_percent": pct_cnt > 0,
            "dirty_samples": dirty_samples,
            "fail_samples": fail_samples,
        }
    return None


def _date_pattern(raw: str) -> str:
    s = raw.strip()
    if "年" in s:
        return "YYYY年M月D日"
    if re.match(r"^\d{4}-\d{1,2}-\d{1,2}", s):
        return "YYYY-MM-DD"
    if re.match(r"^\d{4}/\d{1,2}/\d{1,2}", s):
        return "YYYY/MM/DD"
    if re.match(r"^\d{4}\.\d{1,2}\.\d{1,2}", s):
        return "YYYY.MM.DD"
    if re.match(r"^\d{1,2}/\d{1,2}/\d{4}", s):
        return "MM/DD/YYYY"
    return "other"


def detect_date_column(s: pd.Series) -> Optional[Dict]:
    """探测日期/时间列：检查混合格式、非法日期、异常未来日期。"""
    today_limit = pd.Timestamp(datetime.now() + timedelta(days=1))
    if pd.api.types.is_datetime64_any_dtype(s):
        valid = strip_tz_naive(s.dropna())
        fut = int((valid > today_limit).sum())
        return {
            "is_native": True,
            "formats": ["datetime64"],
            "invalid_count": 0,
            "invalid_samples": [],
            "future_count": fut,
            "min_date": str(valid.min().date()) if not valid.empty else "-",
            "max_date": str(valid.max().date()) if not valid.empty else "-",
        }
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return None
    non_na = s.dropna().astype(str)
    real_vals = [v.strip() for v in non_na if v.strip().lower() not in TEXT_PSEUDO_NULLS]
    if len(real_vals) < 3:
        return None
    like_cnt = sum(1 for v in real_vals if _DATE_LIKE_RE.match(v))
    if like_cnt / len(real_vals) < 0.60:
        return None
    formats = sorted({_date_pattern(v) for v in real_vals if _DATE_LIKE_RE.match(v)})
    norm = pd.Series([normalize_date_text(v) for v in real_vals])
    dt = parse_datetime_safe(norm)
    invalid_mask = dt.isna()
    inv_cnt = int(invalid_mask.sum())
    inv_samples = [real_vals[i] for i in range(len(real_vals)) if invalid_mask.iloc[i]][:3]
    valid_dt = strip_tz_naive(dt.dropna())
    fut_cnt = int((valid_dt > today_limit).sum())
    return {
        "is_native": False,
        "formats": formats,
        "invalid_count": inv_cnt,
        "invalid_samples": inv_samples,
        "future_count": fut_cnt,
        "min_date": str(valid_dt.min().date()) if not valid_dt.empty else "-",
        "max_date": str(valid_dt.max().date()) if not valid_dt.empty else "-",
    }


def detect_category_splits(s: pd.Series) -> Dict:
    """探测分类列的空格分裂（'男' vs ' 男 '）、大小写分裂（'Beijing' vs 'beijing'）与疑似拼写错误极低频项。"""
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s):
        return {"ws_splits": [], "case_splits": [], "rare_typos": []}
    non_na = s.dropna().astype(str)
    non_na = non_na[~non_na.map(lambda x: x.strip().lower() in TEXT_PSEUDO_NULLS)]
    if non_na.empty:
        return {"ws_splits": [], "case_splits": [], "rare_typos": []}

    raw_uniq = list(non_na.unique())
    ws_groups: Dict[str, List[str]] = {}
    for v in raw_uniq:
        ws_groups.setdefault(v.strip(), []).append(v)
    ws_splits = [f"「{k}」({len(vs)}种空白变体)" for k, vs in ws_groups.items() if len(vs) > 1][:4]

    trimmed_uniq = list(ws_groups.keys())
    case_groups: Dict[str, List[str]] = {}
    for v in trimmed_uniq:
        case_groups.setdefault(v.lower(), []).append(v)
    case_splits = [" / ".join(vs[:3]) for vs in case_groups.values() if len(vs) > 1][:4]

    rare_typos: List[str] = []
    vc = non_na.str.strip().value_counts()
    if len(non_na) >= 30 and 2 <= len(vc) <= 25:
        rare = [str(k) for k, cnt in vc.items() if cnt == 1]
        if 0 < len(rare) <= 4:
            rare_typos = rare
    return {"ws_splits": ws_splits, "case_splits": case_splits, "rare_typos": rare_typos}


# ---------------------------------------------------------------- 类型
def classify(s: pd.Series) -> str:
    valid = s.notna().sum()
    if valid == 0:
        return "空列"
    if s.nunique(dropna=True) <= 1:
        return "常量"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "时间"
    if str(s.name).startswith("_"):
        return "辅助列"
    if pd.api.types.is_bool_dtype(s):
        return "布尔"
    if is_real_numeric(s):
        raw_v = s.dropna()
        v = raw_v.replace([np.inf, -np.inf], np.nan).dropna()
        if len(v) == len(raw_v) and len(v) > 0 and v.nunique() <= 7 and (v == np.floor(v)).all() and 0 <= v.min() and v.max() <= 7:
            return "量表/有序"
        return "数值"
    dd = detect_date_column(s)
    if dd is not None:
        if len(dd.get("formats", [])) <= 1 and dd.get("invalid_count", 0) == 0 and dd.get("formats", [""])[0] == "YYYY-MM-DD":
            return "时间"
        return "脏日期(文本)"
    if detect_dirty_numeric(s) is not None:
        return "脏数值(文本)"
    vals = s.dropna().astype(str)
    n = vals.nunique()
    if 3 <= n <= 7 and any(_LIKERT_HINT_RE.search(u) for u in vals.unique()):
        return "量表/有序"
    if n <= 30:
        return "分类"
    return "高基数"


# ---------------------------------------------------------------- 缺失机制筛查（仅做 MCAR 拒绝检验，绝不断言证明 MCAR 或排除 MNAR）
def missing_mechanism(df: pd.DataFrame, col: str) -> Optional[str]:
    """检验缺失指示变量与其他已观测数值变量的关联，仅作 MCAR 拒绝筛查。"""
    miss = df[col].isna()
    if miss.sum() == 0:
        return None
    n_miss, n_obs = int(miss.sum()), int((~miss).sum())
    if n_miss < 20 or n_obs < 20:
        return f"样本不足，无法从数据内部检验缺失机制（缺失 {n_miss} / 完整 {n_obs}，请结合采集背景判断，勿盲目按 MCAR 处理）"
    others = [c for c in df.columns
              if c != col and is_real_numeric(df[c]) and df[c].notna().sum() > 20]
    eligible = []
    for c in others:
        a = df.loc[miss, c].dropna()
        b = df.loc[~miss, c].dropna()
        if len(a) >= 20 and len(b) >= 20:
            eligible.append((c, a, b))
    if not eligible:
        return "无可用数值对照变量，无法从数据内部检验缺失机制（请结合采集背景判断 MCAR/MAR/MNAR）"
    try:
        from scipy import stats
    except ImportError:
        return "未安装 scipy，跳过缺失机制筛查"
    sig = []
    thresh = 0.05 / len(eligible)
    for c, a, b in eligible:
        try:
            p = float(stats.mannwhitneyu(a, b, alternative="two-sided").pvalue)
            if p < thresh:
                sig.append((c, p))
        except Exception:
            continue
    sig.sort(key=lambda item: item[1])
    if not sig:
        return (
            f"未检出与已观测数值变量的显著关联（Bonferroni 校正，检验 {len(eligible)} 列；"
            "注意：未拒绝不能证明 MCAR，仍须结合采集机制排除 MNAR）"
        )
    names = "、".join(str(c)[:14] for c, _ in sig[:3])
    return (
        f"拒绝 MCAR（缺失与「{names}」显著相关，提示 MAR 或 MNAR；"
        "建议优先多重/分组插补或保留缺失指示列，慎直接删行）"
    )


# ---------------------------------------------------------------- 异常值
def outlier_counts(s: pd.Series) -> Tuple[int, int]:
    v = s.replace([np.inf, -np.inf], np.nan).dropna()
    if len(v) < 8:
        return 0, 0
    q1, q3 = v.quantile(0.25), v.quantile(0.75)
    iqr = q3 - q1
    n_iqr = int(((v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)).sum())
    if v.std() == 0:
        return n_iqr, 0
    z = (v - v.mean()) / v.std()
    n_z = int((z.abs() > 3).sum())
    return n_iqr, n_z


# ---------------------------------------------------------------- 质量评分（供体检与清洗前后对比共用）
def compute_quality_score(df: pd.DataFrame) -> Tuple[int, str, List[str]]:
    n, p = df.shape
    score = 100
    notes: List[str] = []

    miss_rate = df.isna().sum().sum() / (n * p) if n * p else 0
    pen = math.ceil(miss_rate * 100 / 5) * 5
    if pen:
        score -= pen
        notes.append(f"整体缺失率 {miss_rate:.1%} (-{pen})")

    high_miss_cols = int(((df.isna().mean() > 0.3) & (df.isna().mean() < 1.0)).sum())
    if high_miss_cols:
        score -= high_miss_cols * 5
        notes.append(f"单列高缺失(>30%) {high_miss_cols} 列 (-{high_miss_cols * 5})")

    dup_rate = df.duplicated().mean() if n else 0
    pen_dup = math.ceil(dup_rate * 100 / 5) * 5
    if pen_dup:
        score -= pen_dup
        notes.append(f"完全重复行 {dup_rate:.1%} (-{pen_dup})")

    empty_const = sum(1 for c in df.columns if classify(df[c]) in ("空列", "常量"))
    if empty_const:
        score -= empty_const * 5
        notes.append(f"空列/常量列 {empty_const} 列 (-{empty_const * 5})")

    dirty_fmt = sum(1 for c in df.columns if classify(df[c]) in ("脏数值(文本)", "脏日期(文本)"))
    if dirty_fmt:
        score -= min(15, dirty_fmt * 5)
        notes.append(f"脏数值/脏日期文本列 {dirty_fmt} 列 (-{min(15, dirty_fmt * 5)})")

    sentinel_cols = sum(
        1 for c in df.columns
        if detect_numeric_sentinels(df[c]) or detect_text_pseudo_nulls(df[c])[0] > 0
    )
    if sentinel_cols:
        score -= min(15, sentinel_cols * 3)
        notes.append(f"含哨兵值/伪缺失词 {sentinel_cols} 列 (-{min(15, sentinel_cols * 3)})")

    split_cols = sum(
        1 for c in df.columns
        if (sp := detect_category_splits(df[c])) and (sp["ws_splits"] or sp["case_splits"])
    )
    if split_cols:
        score -= min(10, split_cols * 3)
        notes.append(f"分类空格/大小写分裂 {split_cols} 列 (-{min(10, split_cols * 3)})")

    for c in df.columns:
        if classify(df[c]) in ("分类", "量表/有序"):
            vc = df[c].value_counts(dropna=True)
            if len(vc) >= 2 and vc.iloc[0] / vc.sum() > 0.85:
                score -= 10
                notes.append(f"类别严重不平衡 `{c}` (-10)")

    num = [c for c in df.columns if classify(df[c]) == "数值"]
    out_total = sum(outlier_counts(df[c])[0] for c in num)
    if num and out_total / max(1, sum(df[c].notna().sum() for c in num)) > 0.05:
        score -= 5
        notes.append("数值异常值总量 >5% (-5)")

    score = max(0, min(100, score))
    tier = "优" if score >= 85 else "良" if score >= 70 else "中" if score >= 50 else "差"
    return score, tier, notes


# ---------------------------------------------------------------- 报告生成
def build(df: pd.DataFrame, name: str) -> str:
    n, p = df.shape
    L = [f"# 数据描述报告：{name}\n"]

    # 一、概况
    miss_cells = int(df.isna().sum().sum())
    ws_headers = [str(c) for c in df.columns if str(c) != str(c).strip()]
    L.append("## 一、数据概况\n")
    L.append(f"- 规模：**{n} 行 × {p} 列**")
    L.append(f"- 完全重复行：{int(df.duplicated().sum())}")
    L.append(f"- 缺失单元格：{miss_cells}（{miss_cells / (n * p):.2%}）" if n * p else "- 缺失单元格：0")
    L.append(f"- 有缺失的列：{int((df.isna().sum() > 0).sum())} 个")
    if ws_headers:
        L.append(f"- ⚠️ 含首尾空格的列名：{len(ws_headers)} 个（如 `{ws_headers[0]}`）")
    L.append("")

    # 二、变量说明
    L.append("## 二、变量说明\n")
    L.append("| # | 变量 | 类型 | 缺失率 | 唯一值 | 说明 |")
    L.append("|---|---|---|---|---|---|")
    for i, c in enumerate(df.columns, 1):
        s = df[c]
        k = classify(s)
        miss = f"{s.isna().mean():.1%}" if s.isna().any() else "0"
        if k in ("数值", "量表/有序") and is_real_numeric(s):
            fin = s.replace([np.inf, -np.inf], np.nan).dropna()
            inf_cnt = int(np.isinf(s.dropna().to_numpy(dtype=float)).sum()) if len(s.dropna()) else 0
            if fin.empty:
                note = f"全部为非有限值（±Inf 共 {inf_cnt} 个）"
            else:
                inf_tag = f"（⚠️ 含 {inf_cnt} 个 ±Inf 已剔除）" if inf_cnt else ""
                note = f"均值 {fin.mean():.2f}，范围 [{fin.min():.2f}, {fin.max():.2f}]{inf_tag}"
        elif k == "脏数值(文本)":
            dn = detect_dirty_numeric(s) or {}
            samp = "、".join(dn.get("dirty_samples", [])[:2]) or "含脏格式"
            note = f"可解析率 {dn.get('parse_ratio', 0):.0%}（样例：{samp}）"
        elif k in ("时间", "脏日期(文本)"):
            dd = detect_date_column(s) or {}
            note = f"范围 [{dd.get('min_date', '-')}, {dd.get('max_date', '-')}]，格式 {'/'.join(dd.get('formats', []))}"
        else:
            vc = s.value_counts(dropna=True)
            note = f"众数「{str(vc.index[0])[:10]}」占 {vc.iloc[0]/len(s):.0%}" if len(vc) else "-"
        L.append(f"| {i} | {str(c).strip()[:24]} | {k} | {miss} | {s.nunique(dropna=True)} | {note} |")

    # 三、描述性统计
    L.append("\n## 三、描述性统计\n")
    num = [c for c in df.columns if classify(df[c]) == "数值"]
    if num:
        L.append("### 数值变量\n")
        L.append("| 变量 | 均值 | 标准差 | 中位数 | 最小 | 最大 | 偏度 |")
        L.append("|---|---|---|---|---|---|---|")
        for c in num:
            s_raw = df[c].dropna()
            if s_raw.empty:
                continue
            s = s_raw.replace([np.inf, -np.inf], np.nan).dropna()
            if s.empty:
                continue
            L.append(f"| {str(c).strip()[:20]} | {s.mean():.2f} | {s.std():.2f} | {s.median():.2f} "
                     f"| {s.min():.2f} | {s.max():.2f} | {s.skew():.2f} |")
        L.append("")
    cat = [c for c in df.columns if classify(df[c]) in ("分类", "量表/有序")]
    if cat:
        L.append("### 分类 / 量表变量（前 3 类）\n")
        for c in cat[:12]:
            vc = df[c].value_counts(dropna=True).head(3)
            parts = "、".join(f"{str(k)[:12]}（{v}）" for k, v in vc.items())
            L.append(f"- **{str(c).strip()[:24]}**：{parts}")

    # 四、缺失模式
    L.append("\n## 四、缺失模式\n")
    has_miss = [c for c in df.columns if df[c].isna().any()]
    if not has_miss:
        L.append("全表无原生 NaN 缺失值（仍请留意下节「脏格式与哨兵伪值」）。")
    else:
        L.append("| 变量 | 缺失数 | 缺失率 | 机制判断 |")
        L.append("|---|---|---|---|")
        for c in has_miss:
            s = df[c]
            L.append(f"| {str(c).strip()[:20]} | {int(s.isna().sum())} | {s.isna().mean():.1%} "
                     f"| {missing_mechanism(df, c)} |")

    # 五、异常值与脏格式体检（融合哨兵值 / 伪缺失 / 分类分裂 / 日期异常）
    L.append("\n## 五、异常值、哨兵伪值与脏格式体检\n")
    diag_lines: List[str] = []
    for c in df.columns:
        s = df[c]
        k = classify(s)
        cname = str(c).strip()
        if k == "数值":
            ni, nz = outlier_counts(s)
            if ni or nz:
                diag_lines.append(f"- `{cname}`（数值异常）：IQR 规则 **{ni}** 个，Z-score(|z|>3) **{nz}** 个")
            sents = detect_numeric_sentinels(s)
            if sents:
                stxt = "、".join(f"`{v}` ({cnt}次)" for v, cnt in sents)
                diag_lines.append(f"- `{cname}`（⚠️ 哨兵伪值）：疑似用特殊数字代表缺失 → {stxt}（会严重拉偏均值与标准差）")
            # Strong skewness transformation sensitivity check (|skew| > 1.0, n >= 15)
            v_clean = s.dropna()
            if len(v_clean) >= 15 and v_clean.std() > 0:
                sk0 = float(v_clean.skew())
                if abs(sk0) > 1.0:
                    cands = []
                    if v_clean.min() >= 0:
                        sk_log = float(np.log1p(v_clean).skew())
                        sk_sqrt = float(np.sqrt(v_clean).skew())
                        cands.extend([("log1p", sk_log), ("sqrt", sk_sqrt)])
                    try:
                        from scipy import stats as _sp_stats
                        yj, _ = _sp_stats.yeojohnson(v_clean.to_numpy(dtype=float))
                        cands.append(("Yeo-Johnson", float(pd.Series(yj).skew())))
                    except Exception:
                        pass
                    if cands:
                        best_name, best_sk = min(cands, key=lambda kv: abs(kv[1]))
                        if abs(best_sk) < abs(sk0) * 0.7:
                            diag_lines.append(
                                f"- `{cname}`（偏态变换参考）：原始偏度 **{sk0:+.2f}**，若做参数/线性建模可评估 `{best_name}` 变换（偏度降至 **{best_sk:+.2f}**；变换须仅在训练集 fit）"
                            )
        p_cnt, p_samps = detect_text_pseudo_nulls(s)
        if p_cnt > 0:
            diag_lines.append(f"- `{cname}`（⚠️ 文本伪缺失）：检出 **{p_cnt}** 个占位缺失文本（样例：{'、'.join(p_samps)}），应先转真 `NaN`")
        if k == "脏数值(文本)":
            dn = detect_dirty_numeric(s) or {}
            extra = f"，另含 {dn['failed']} 个无法解析项（如 {'、'.join(dn['fail_samples'])}）" if dn.get("failed") else ""
            pct_note = "，含 `%` 百分号（需约定按比例 0.185 还是数值 18.5）" if dn.get("has_percent") else ""
            diag_lines.append(f"- `{cname}`（⚠️ 脏数值文本）：应转为数值列（样例：{'、'.join(dn.get('dirty_samples', []))}）{pct_note}{extra}")
        if k in ("时间", "脏日期(文本)"):
            dd = detect_date_column(s) or {}
            flags = []
            if len(dd.get("formats", [])) > 1:
                flags.append(f"混合格式({' / '.join(dd['formats'])})")
            if dd.get("invalid_count", 0) > 0:
                flags.append(f"非法日期 {dd['invalid_count']} 个（如 {'、'.join(dd['invalid_samples'])}）")
            if dd.get("future_count", 0) > 0:
                flags.append(f"异常未来日期 {dd['future_count']} 个")
            if flags:
                diag_lines.append(f"- `{cname}`（⚠️ 日期异常）：{'；'.join(flags)}")
        sp = detect_category_splits(s)
        if sp["ws_splits"]:
            diag_lines.append(f"- `{cname}`（⚠️ 空格分裂）：同一类别因首尾空白拆成多类 → {'、'.join(sp['ws_splits'])}")
        if sp["case_splits"]:
            diag_lines.append(f"- `{cname}`（⚠️ 大小写分裂）：同一类别大小写不统一 → {'；'.join(sp['case_splits'])}")
        if sp["rare_typos"]:
            diag_lines.append(f"- `{cname}`（疑似拼写错字）：仅出现 1 次的罕见取值 → {'、'.join(sp['rare_typos'])}")
    L.append("\n".join(diag_lines) if diag_lines else "未检出明显数值异常、哨兵伪值或脏格式问题。")

    # 六、逐列处理建议（区分「纯卫生清洗」与「统计决策清洗」）
    L.append("\n## 六、逐列处理建议（先卫生清洗，再确认统计口径）\n")
    todo: List[str] = []
    if ws_headers:
        todo.append(f"- **[卫生]** 列名去首尾空白：{len(ws_headers)} 列含隐形空格 → `clean_data.py` 自动修正")
    if int(df.duplicated().sum()) > 0:
        todo.append(
            f"- **[决策]** 检出完全重复行：{int(df.duplicated().sum())} 行"
            " → 请核实是否为真实重复观测（无唯一 ID 问卷切勿盲删）；确认属采集重复时再加 `clean_data.py --drop-duplicates` 去重"
        )
    for c in df.columns:
        s = df[c]
        k = classify(s)
        cname = str(c).strip()
        if k == "空列":
            todo.append(f"- **[卫生]** `{cname}`：全空列（100% 缺失）→ 直接删除")
            continue
        if k == "常量":
            v = s.dropna().iloc[0] if s.notna().any() else "-"
            todo.append(f"- **[卫生]** `{cname}`：常量列（仅取值「{v}」）→ 建议 `--drop-constant` 删除")
            continue
        if k == "辅助列":
            todo.append(f"- **[提示]** `{cname}`：分析辅助列 → 建模时排除")
            continue
        if detect_text_pseudo_nulls(s)[0] > 0:
            todo.append(f"- **[卫生]** `{cname}`：含文本伪缺失词 → `clean_data.py` 统一转为真 `NaN` 后重新统计缺失率")
        sents = detect_numeric_sentinels(s)
        if sents:
            s_vals = ",".join(str(int(v)) if float(v).is_integer() else str(v) for v, _ in sents)
            todo.append(f"- **[卫生]** `{cname}`：含疑似哨兵值 `{s_vals}` → 核实后用 `--sentinels {s_vals}` 转为 `NaN`")
        if k == "脏数值(文本)":
            todo.append(f"- **[卫生]** `{cname}`：脏数值文本 → `clean_data.py` 自动清洗货币/逗号/百分号并记录解析失败项")
        if k == "脏日期(文本)":
            todo.append(f"- **[卫生]** `{cname}`：混合/文本日期 → `clean_data.py` 统一标准化为 `YYYY-MM-DD`，非法日期转 `NaT` 并留日志")
        sp = detect_category_splits(s)
        if sp["ws_splits"] or sp["case_splits"]:
            todo.append(f"- **[卫生]** `{cname}`：分类空格/大小写分裂 → `clean_data.py --normalize-case` 合并归类")
        mr = s.isna().mean()
        if mr >= 0.5:
            todo.append(f"- **[决策]** `{cname}`：缺失 **{mr:.0%}** → 建议 `--drop-high-missing 0.5` 删除整列")
        elif mr > 0.1:
            mech = missing_mechanism(df, c) or ""
            if mech.startswith("拒绝 MCAR"):
                todo.append(
                    f"- **[决策]** `{cname}`：缺失 {mr:.0%}，**已拒绝 MCAR（提示 MAR 或 MNAR）**"
                    f" → 优先分组/多重插补并加 `--add-missing-flag {cname}` 保留缺失指示列，切勿直接删行"
                )
            elif mech.startswith("未检出与已观测数值变量的显著关联"):
                todo.append(
                    f"- **[决策]** `{cname}`：缺失 {mr:.0%}，未检出与观测数值列显著关联（仍须结合业务排查 MNAR）"
                    f" → 排除 MNAR 后可中位数/均值插补（若做 ML，务必在训练集 fit 防泄漏）"
                )
            else:
                todo.append(f"- **[决策]** `{cname}`：缺失 {mr:.0%} → 核实缺失机制（可用 `--add-missing-flag {cname}` 保留缺失指示列）")
        if k == "高基数":
            todo.append(f"- **[决策]** `{cname}`：{s.nunique()} 个唯一值 → 若是 ID 建模前剔除；若是自由文本单独处理")
        if (s.astype(str) == "(跳过)").mean() > 0.1:
            todo.append(f"- **[决策]** `{cname}`：存在结构性「(跳过)」缺失 → 按问卷跳题逻辑处理，切勿普通插补")
        if k == "数值":
            ni, _ = outlier_counts(s)
            if ni > 0 and ni / max(1, s.notna().sum()) > 0.02:
                todo.append(f"- **[决策]** `{cname}`：IQR 异常 {ni} 个（{ni/s.notna().sum():.0%}）→ 先核实真实性，否则 `--winsorize {cname}` 缩尾")
        if k in ("分类", "量表/有序"):
            vc = s.value_counts(dropna=True)
            if len(vc) >= 2 and vc.iloc[0] / vc.sum() > 0.85:
                todo.append(f"- **[决策]** `{cname}`：最大类占 {vc.iloc[0]/vc.sum():.0%}（严重不平衡）→ 建模时加权/重采样或剔除")

    numdf = df.select_dtypes(include=np.number)
    if numdf.shape[1] > 1:
        corr = numdf.corr().abs()
        upper = corr.where(np.triu(np.ones(corr.shape), k=1).astype(bool))
        for (a, b), v in upper.stack().sort_values(ascending=False).head(5).items():
            if v > 0.7:
                todo.append(f"- **[决策]** `{str(a).strip()}` 与 `{str(b).strip()}` 相关 **{v:.2f}** → 线性回归避免同时放入，或做 VIF/PCA 降维")

    L.append("\n".join(todo) if todo else "- 未发现明显数据质量问题，可以直接进入分析。")

    # 七、质量评分
    score, tier, notes = compute_quality_score(df)
    L.append("\n## 七、数据质量评分\n")
    L.append(f"**{score} / 100（{tier}）**\n")
    if notes:
        L.append("扣分明细：" + "；".join(notes) + "。")
    L.append("评分只反映数据整洁度，不代表数据对研究问题的信息量高低。")

    # 八、下一步
    L.append("\n## 八、下一步\n")
    if todo:
        L.append("1. 先跑 **纯卫生清洗**（不涉及统计口径，零数据泄漏风险）：`python scripts/clean_data.py 原始表 --outdir ./cleaned`")
        L.append("2. 与用户确认 **[决策]** 项（缺失插补/缩尾/删列）后再加参数输出最终净表；若下游做机器学习训练/测试划分，**统计插补与缩放必须在训练集 fit**，严禁先全表插补再切分。")
    else:
        L.append("1. 数据洁净度已达标，可直接进入建模、统计检验或绘图。")
    L.append("3. 下一步衔接：假设检验与回归诊断 → `stat-test`；常规统计图 → `plot-editorial`；顶刊诊断/ML/多元/网络图 → `plot-sci` / `plot-ml` / `plot-multivar` / `plot-network`；报告排版 → `office-word`。")
    L.append("\n---\n")
    L.append("本报告全部统计量由真实数据计算得出，未对原文件做任何改动。")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="生成中文数据体检描述报告（只读，不修改原文件）。")
    ap.add_argument("input", help="输入数据文件 (.xlsx/.xls/.csv/.parquet)")
    ap.add_argument("--outdir", default=None, help="报告输出目录")
    ap.add_argument("--sheet", default=None, help="Excel 工作表名")
    ap.add_argument("--title", default=None, help="自定义报告标题")
    args = ap.parse_args()

    path = Path(args.input)
    if not path.exists():
        raise SystemExit(f"文件不存在: {path}")
    outdir = Path(args.outdir or path.parent / f"{path.stem}_描述")
    outdir.mkdir(parents=True, exist_ok=True)

    df = load(path, args.sheet)
    md = build(df, args.title or path.stem)
    p = outdir / "数据描述报告.md"
    p.write_text(md, encoding="utf-8")
    print(md)
    print(f"\n[报告] {p}")


if __name__ == "__main__":
    main()
