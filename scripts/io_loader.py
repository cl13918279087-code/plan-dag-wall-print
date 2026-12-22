#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""V1.2.1 Phase A module: task ingestion, column validation, datetime & year normalization."""
import csv
import datetime as dt
import json
import os
import re
import sys
from typing import Any, Dict, List

EXCEL_EPOCH = dt.datetime(1899, 12, 30)

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from _config_util import load_config  # noqa: E402


def parse_dt(val: Any, ctx: str | None = None) -> dt.datetime:
    """Parse a task datetime.

    Accepts datetime, ISO-like strings, Excel serial numbers (46000 -> 2025-12-14)
    and, when ctx is None, falls back to a placeholder instead of failing.
    When ctx is given (the data path always passes it) an unparsable value raises a
    ValueError that names the row and the field, instead of a bare
    "Invalid isoformat string".
    """
    if isinstance(val, dt.datetime):
        return val
    if isinstance(val, dt.date):
        return dt.datetime(val.year, val.month, val.day)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return EXCEL_EPOCH + dt.timedelta(days=float(val))
    s = str(val or "").strip()
    where = f" [{ctx}]" if ctx else ""
    if not s:
        return dt.datetime(2026, 1, 1, 0, 0)
    if re.fullmatch(r"\d{8}", s):                      # 20261220
        s = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    m_cn = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?", s)
    if m_cn:
        y, mo, d, tpart = m_cn.groups()
        s = f"{int(y):04d}-{int(mo):02d}-{int(d):02d} {tpart or '00:00'}"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        s = s + " 00:00"
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y/%m/%d %H:%M:%S",
                "%Y.%m.%d %H:%M", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return dt.datetime.strptime(s[:26], fmt)
        except ValueError:
            continue
    if re.fullmatch(r"\d+(\.\d+)?", s):               # Excel serial as text
        return EXCEL_EPOCH + dt.timedelta(days=float(s))
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError as exc:
        if ctx:
            raise ValueError(
                f"无法解析日期 {val!r}{where}；支持 2026-12-20 / 2026-12-20 09:30 / 2026/12/20 09:30 "
                f"/ Excel 日期序列号，原始错误: {exc}"
            ) from exc
        print(f"[warn] unparsable datetime {val!r}, using placeholder 2026-01-01 00:00", file=sys.stderr)
        return dt.datetime(2026, 1, 1, 0, 0)


def parse_preds(val: Any) -> List[str]:
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if not s:
        return []
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except Exception:
            pass
    return [p.strip() for p in re.split(r"[,;，；|]+", s) if p.strip()]


# Only columns with no usable fallback are mandatory: uid falls back to t001, code to uid,
# every other role is optional. name/start cannot be guessed, so they are hard requirements.
REQUIRED_ROLES = ("name", "start")

# 常见别名：默认列名与源数据列名不一致时自动对齐，避免最小配置直接失败。
ALT_ROLES = {
    "start": ("start", "开始", "开始时间", "start_str"),
    "end": ("end", "完成", "结束", "finish", "end_str"),
    "summary": ("summary", "is_summary"),
}


def resolve_columns(available: List[str], cols: Dict[str, str]) -> Dict[str, str]:
    """把角色映射对齐到源数据实际存在的列（同义列名回退）。"""
    out = dict(cols or {})
    known = {str(x).strip() for x in available if str(x).strip()}
    for role, alts in ALT_ROLES.items():
        cur = out.get(role)
        if cur and cur in known:
            continue
        for a in alts:
            if a in known:
                out[role] = a
                break
    return out


def require_columns(available: List[str], cols: Dict[str, str], where: str) -> None:
    """Fail loudly when a mapped column does not exist in the source.

    A wrong name used to yield empty name/dept/owner values and a silently wrong
    chart, so a missing required column is a configuration error (D-11). Optional
    columns only warn, so partial sources keep working.
    """
    known = {str(x).strip() for x in available if str(x).strip()}
    missing_req, missing_opt = [], []
    for role, name in (cols or {}).items():
        if not name or name in known:
            continue
        (missing_req if role in REQUIRED_ROLES else missing_opt).append(f"{role} -> {name!r}")
    if missing_opt:
        print(f"[warn] 可选列映射未命中 ({where}): " + ", ".join(missing_opt) +
              f"; 可用列: {sorted(known)}", file=sys.stderr)
    if missing_req:
        raise SystemExit(
            f"列映射指向不存在的列 ({where}): " + ", ".join(missing_req) +
            f"; 可用列: {sorted(known)}"
        )


def load_tasks(source: str, cols: Dict[str, str], default_dur: int, sheet: str | None = None) -> List[Dict[str, Any]]:
    ext = os.path.splitext(source)[1].lower()
    raw_rows: List[Dict[str, Any]] = []
    if ext == ".json":
        with open(source, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        raw_rows = data.get("tasks", data) if isinstance(data, dict) else data
        if raw_rows and isinstance(raw_rows[0], dict):
            cols = resolve_columns(list(raw_rows[0].keys()), cols)
            require_columns(list(raw_rows[0].keys()), cols, f"{os.path.basename(source)} 首行字段")
    elif ext == ".csv":
        with open(source, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            cols = resolve_columns(reader.fieldnames or [], cols)
            require_columns(reader.fieldnames or [], cols, f"{os.path.basename(source)} 表头")
            raw_rows = list(reader)
    elif ext in (".xlsx", ".xls"):
        try:
            import openpyxl
        except ImportError as exc:
            raise SystemExit("openpyxl is required to read .xlsx files") from exc
        wb = None
        try:
            wb = openpyxl.load_workbook(source, data_only=True)
        except Exception as exc:
            head = open(source, "rb").read(8)
            if head[:4] == b"PK\x03\x04":
                # 实际是 xlsx（或改了扩展名的 xlsx），换成临时 .xlsx 再读一次
                import tempfile, shutil as _sh
                tmp_dir = tempfile.mkdtemp(prefix="xlsxfix_")
                tmp = os.path.join(tmp_dir, "book.xlsx")
                _sh.copy2(source, tmp)
                try:
                    wb = openpyxl.load_workbook(tmp, data_only=True)
                finally:
                    _sh.rmtree(tmp_dir, ignore_errors=True)
            else:
                raise SystemExit(
                    f"无法读取 {os.path.basename(source)}（{type(exc).__name__}: {exc}）；"
                    "真正的 .xls（BIFF）格式请先另存为 .xlsx 或安装 xlrd"
                )
        if sheet:
            if sheet not in wb.sheetnames:
                raise SystemExit(
                    f"worksheet {sheet!r} not found in {os.path.basename(source)}; "
                    f"available: {wb.sheetnames}"
                )
            ws = wb[sheet]
        else:
            ws = wb.active
        headers = [str(c.value or "").strip() for c in next(ws.iter_rows(min_row=1, max_row=1))]
        cols = resolve_columns(headers, cols)
        require_columns(headers, cols, f"{os.path.basename(source)}!{ws.title} 表头")
        for row in ws.iter_rows(min_row=2, values_only=True):
            raw_rows.append({headers[i]: row[i] for i in range(min(len(headers), len(row)))})
    else:
        raise SystemExit(f"unsupported input format: {ext}")

    tasks: List[Dict[str, Any]] = []
    if not raw_rows:
        print("[info] 数据源无任务行，输出空图", file=sys.stderr)
        return tasks
    for idx, r in enumerate(raw_rows):
        row_ctx = f"第 {idx + 2} 行"
        uid = str(r.get(cols.get("uid", "uid")) or f"t{idx+1:03d}").strip()
        code = str(r.get(cols.get("code", "code")) or uid).strip()
        name = str(r.get(cols.get("name", "name")) or "").strip()
        start_dt = parse_dt(r.get(cols.get("start", "start")), f"{row_ctx} uid={uid} 字段=start")
        dur_raw = r.get(cols.get("dur", "dur"))
        try:
            dur = int(float(dur_raw)) if dur_raw not in (None, "") else default_dur
        except Exception:
            dur = default_dur
        end_raw = r.get(cols.get("end", "end"))
        end_dt = (parse_dt(end_raw, f"{row_ctx} uid={uid} 字段=end")
                  if end_raw not in (None, "") else (start_dt + dt.timedelta(minutes=max(0, dur))))
        if end_dt < start_dt:
            end_dt = start_dt + dt.timedelta(minutes=max(0, dur))
        start_str = start_dt.strftime("%Y-%m-%d %H:%M")
        end_str = end_dt.strftime("%Y-%m-%d %H:%M")
        time_range = f"{start_dt.strftime('%H:%M')}-{end_dt.strftime('%H:%M')}"
        tasks.append({
            "uid": uid,
            "code": code,
            "name": name,
            "date": start_dt.strftime("%Y-%m-%d"),
            "start_str": start_str,
            "end_str": end_str,
            "time_range": time_range,
            "start_ts": int(start_dt.timestamp()),
            "end_ts": int(end_dt.timestamp()),
            "dept": str(r.get(cols.get("dept", "dept")) or "").strip(),
            "sys": str(r.get(cols.get("sys", "sys")) or "").strip(),
            "owner": str(r.get(cols.get("owner", "owner")) or "").strip(),
            "wbs": str(r.get(cols.get("wbs", "wbs")) or "").strip(),
            "dur": dur,
            "preds": parse_preds(r.get(cols.get("preds", "preds"))),
            "status": str(r.get(cols.get("status", "status")) or "pending").strip().lower(),
            "drill": str(r.get(cols.get("drill", "drill")) or "").strip(),
            "is_summary": str(r.get(cols.get("summary", "summary")) or "").strip().lower() in ("是", "1", "true", "y", "yes"),
        })
    return tasks


def apply_year_override(tasks: List[Dict[str, Any]], year: Any) -> List[Dict[str, Any]]:
    """Force every task onto a target calendar year.

    Source plans often carry a stale or placeholder year in the text cells while the
    month/day/time are correct. Rewriting only the year keeps the编排 intact.
    """
    if year in (None, "", 0):
        return tasks
    target = int(year)
    changed = 0
    for t in tasks:
        sdt = parse_dt(t["start_str"])
        edt = parse_dt(t["end_str"])
        if sdt.year != target or edt.year != target:
            try:
                sdt = sdt.replace(year=target)
                edt = edt.replace(year=target)
            except ValueError:
                print(f"[warn] cannot move {t['uid']} to year {target}")
                continue
            t["start_str"] = sdt.strftime("%Y-%m-%d %H:%M")
            t["end_str"] = edt.strftime("%Y-%m-%d %H:%M")
            t["date"] = sdt.strftime("%Y-%m-%d")
            t["time_range"] = sdt.strftime("%H:%M") + "-" + edt.strftime("%H:%M")
            t["start_ts"] = int(sdt.timestamp())
            t["end_ts"] = int(edt.timestamp())
            changed += 1
    if changed:
        print(f"[info] year_override={target}: re-dated {changed} task(s)")
    return tasks


__all__ = [
    "EXCEL_EPOCH",
    "REQUIRED_ROLES",
    "apply_year_override",
    "load_tasks",
    "parse_dt",
    "parse_preds",
    "require_columns",
]
