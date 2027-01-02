"""Shared file contracts for the v4 student workflows."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(path, str_cols=None):
    import pandas as pd

    dtype_map = {str(c): "string" for c in (str_cols or []) if c}
    if path.suffix.lower() == ".xlsx":
        return pd.read_excel(path, dtype=dtype_map or None)
    try:
        return pd.read_csv(path, encoding="utf-8-sig", dtype=dtype_map or None)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="gb18030", dtype=dtype_map or None)


def data_id(path):
    return {"schema": "source_file_sha256_v1", "sha256": digest(path)}


def write_json(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")


def output_dir(path):
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError(f"输出目录已有内容，请换一个空目录以免混用旧结果：{path}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def finish(out, payload, lines):
    (out / "report.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    payload["artifacts"] = {p.name: digest(p) for p in sorted(out.iterdir()) if p.is_file()}
    write_json(out / "result.json", payload)


def check_artifact(root, manifest, name):
    if Path(name).name != name or name in ("", ".", "..") or "/" in name or "\\" in name:
        raise ValueError("附件名必须是同目录下的文件名")
    p = root / name
    if p.is_symlink() or not p.is_file() or manifest.get("artifacts", {}).get(name) != digest(p):
        raise ValueError(f"附件缺失或指纹不匹配：{name}")
    return p


def columns(text):
    names = [s.strip() for s in text.split(",")]
    if not all(names) or len(names) != len(set(names)):
        raise ValueError("列名不得重复或为空")
    return names
