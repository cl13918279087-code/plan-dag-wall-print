#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared JSON config loader and deep-merge helper for plan-dag-wall-print."""
import json
import os
import sys
from typing import Any, Dict


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | None) -> Dict[str, Any]:
    """Load a JSON config, tolerating a UTF-8 BOM (Windows Notepad / Excel exports).

    A BOM used to raise "Unexpected UTF-8 BOM" from json.load, so a perfectly valid
    config saved by Notepad could not be used at all.
    """
    if not path:
        return {}
    if not os.path.exists(path):
        raise SystemExit(f"config file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"config is not valid JSON: {path} (line {exc.lineno}, col {exc.colno}: {exc.msg})")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"config is not UTF-8 text: {path} ({exc.reason} at byte {exc.start})")
    if not isinstance(data, dict):
        raise SystemExit(f"config root must be a JSON object: {path}")
    bom = open(path, "rb").read(3) == b"\xef\xbb\xbf"
    if bom:
        print(f"[info] config has a UTF-8 BOM, read as utf-8-sig: {path}", file=sys.stderr)
    return data