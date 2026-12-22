#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Shared JSON config loader, deep-merge, validation, and font helpers for V1.2.0."""
import json
import os
import re
import sys
from typing import Any, Dict, List, Tuple

FONT_PAIRS = [
    (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simhei.ttf"),
    (r"C:\Windows\Fonts\msyh.ttf", r"C:\Windows\Fonts\msyhbd.ttf"),
    ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/PingFang.ttc"),
    ("/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/STHeiti Medium.ttc"),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
     "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
]


MIN_PYTHON = (3, 10)


def require_python(minimum: Tuple[int, int] = MIN_PYTHON) -> None:
    """Fail fast with an actionable message when the interpreter is too old."""
    if sys.version_info < minimum:
        need = ".".join(str(x) for x in minimum)
        have = ".".join(str(x) for x in sys.version_info[:3])
        print(
            f"[error] Python {need}+ is required, current interpreter is {have} "
            f"({sys.executable}). Install a newer Python and rerun; "
            f"e.g. `winget install Python.Python.3.12` on Windows.",
            file=sys.stderr,
        )
        raise SystemExit(3)


_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_FUNC_COLOR_RE = re.compile(r"^(?:rgb|rgba|hsl|hsla)\([0-9.,%\s/]+\)$", re.IGNORECASE)
_NAME_COLOR_RE = re.compile(r"^[a-zA-Z]{3,20}$")
_NAMED_COLORS = {
    "aliceblue", "antiquewhite", "aqua", "aquamarine", "azure", "beige", "bisque", "black",
    "blanchedalmond", "blue", "blueviolet", "brown", "burlywood", "cadetblue", "chartreuse",
    "chocolate", "coral", "cornflowerblue", "cornsilk", "crimson", "cyan", "darkblue", "darkcyan",
    "darkgoldenrod", "darkgray", "darkgreen", "darkgrey", "darkkhaki", "darkmagenta",
    "darkolivegreen", "darkorange", "darkorchid", "darkred", "darksalmon", "darkseagreen",
    "darkslateblue", "darkslategray", "darkslategrey", "darkturquoise", "darkviolet", "deeppink",
    "deepskyblue", "dimgray", "dimgrey", "dodgerblue", "firebrick", "floralwhite", "forestgreen",
    "fuchsia", "gainsboro", "ghostwhite", "gold", "goldenrod", "gray", "green", "greenyellow",
    "grey", "honeydew", "hotpink", "indianred", "indigo", "ivory", "khaki", "lavender",
    "lavenderblush", "lawngreen", "lemonchiffon", "lightblue", "lightcoral", "lightcyan",
    "lightgoldenrodyellow", "lightgray", "lightgreen", "lightgrey", "lightpink", "lightsalmon",
    "lightseagreen", "lightskyblue", "lightslategray", "lightslategrey", "lightsteelblue",
    "lightyellow", "lime", "limegreen", "linen", "magenta", "maroon", "mediumaquamarine",
    "mediumblue", "mediumorchid", "mediumpurple", "mediumseagreen", "mediumslateblue",
    "mediumspringgreen", "mediumturquoise", "mediumvioletred", "midnightblue", "mintcream",
    "mistyrose", "moccasin", "navajowhite", "navy", "oldlace", "olive", "olivedrab", "orange",
    "orangered", "orchid", "palegoldenrod", "palegreen", "paleturquoise", "palevioletred",
    "papayawhip", "peachpuff", "peru", "pink", "plum", "powderblue", "purple", "rebeccapurple",
    "red", "rosybrown", "royalblue", "saddlebrown", "salmon", "sandybrown", "seagreen",
    "seashell", "sienna", "silver", "skyblue", "slateblue", "slategray", "slategrey", "snow",
    "springgreen", "steelblue", "tan", "teal", "thistle", "tomato", "turquoise", "violet",
    "wheat", "white", "whitesmoke", "yellow", "yellowgreen", "transparent", "none",
}
# Bare keys that always hold a color value, plus the *_fill / *_stroke / *_bg / *_color families.
_COLOR_KEY_EXACT = {
    "fill", "stroke", "bg", "color", "accent", "text", "edge_color", "cross_day_color",
    "banner_bg", "badge_fill", "badge_text", "completed_fill", "inner_stroke", "sandbox_text",
}
_COLOR_WARNED: set = set()


def is_color(value: Any) -> bool:
    """True when value is a CSS color this renderer can safely emit."""
    if not isinstance(value, str):
        return False
    s = value.strip()
    if not s:
        return False
    if _HEX_COLOR_RE.match(s) or _FUNC_COLOR_RE.match(s):
        return True
    return bool(_NAME_COLOR_RE.match(s)) and s.lower() in _NAMED_COLORS


def _is_color_key(key: str) -> bool:
    k = str(key).lower()
    return k in _COLOR_KEY_EXACT or k.endswith(("_fill", "_stroke", "_bg", "_color"))


def safe_color(value: Any, default: str, where: str = "") -> str:
    """Return a valid color, else `default`; warn once per offending (where, value)."""
    if value is None:
        return default
    s = str(value).strip()
    if s and is_color(s):
        return s
    token = (where, s)
    if token not in _COLOR_WARNED:
        _COLOR_WARNED.add(token)
        loc = f" at {where}" if where else ""
        shown = repr(s) if s else "empty string"
        print(
            f"[warn] invalid color {shown}{loc}; falling back to {default!r}",
            file=sys.stderr,
        )
    return default


def _scan_colors(node: Any, path: str, warnings: List[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            child = f"{path}.{k}" if path else str(k)
            if _is_color_key(k) and isinstance(v, (str, int, float)) and not isinstance(v, bool):
                if not is_color(v):
                    shown = repr(v) if str(v).strip() else "empty string"
                    warnings.append(f"{child} is not a valid color: {shown}")
            _scan_colors(v, child, warnings)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _scan_colors(v, f"{path}[{i}]", warnings)


def validate_colors(cfg: Dict[str, Any]) -> List[str]:
    warnings: List[str] = []
    _scan_colors(cfg, "", warnings)
    return warnings


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | None) -> Dict[str, Any]:
    """Load a JSON config, tolerating a UTF-8 BOM (Windows Notepad / Excel exports)."""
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


def validate_config(cfg: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Lightweight schema & contract validation. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    proj = cfg.get("project") or {}
    if not str(proj.get("name") or "").strip():
        warnings.append("project.name is empty")
    if not str(proj.get("prefix") or "").strip():
        warnings.append("project.prefix is empty, defaulting to 'project'")

    pb = cfg.get("phase_b") or {}
    pages = pb.get("pages", 18)
    if not isinstance(pages, int) or isinstance(pages, bool) or pages < 1:
        errors.append(f"phase_b.pages must be an integer >= 1, got {pages!r}")
    if pb.get("paper") and pb.get("paper_size"):
        warnings.append("both phase_b.paper and phase_b.paper_size are set; paper_size takes precedence")

    pc = cfg.get("print") or {}
    raw_bleed = pc.get("bleed_mm", 3.0)
    try:
        bleed = float(raw_bleed)
    except (TypeError, ValueError):
        errors.append(f"print.bleed_mm must be a number, got {raw_bleed!r}")
        bleed = 3.0
    if bleed < 0:
        errors.append(f"print.bleed_mm must be >= 0, got {bleed}")

    warnings.extend(validate_colors(cfg))

    return errors, warnings


def resolve_cjk_fonts(font: str | None = None, font_bold: str | None = None) -> Tuple[str | None, str | None]:
    reg = font if font and os.path.exists(font) else None
    bold = font_bold if font_bold and os.path.exists(font_bold) else None
    if reg and bold:
        return reg, bold
    for r, b in FONT_PAIRS:
        if os.path.exists(r):
            use_b = b if os.path.exists(b) else r
            return reg or r, bold or use_b
    return reg, bold
