"""Load iron head matrix from CSV (Google Sheets published) or JSON/JS fallback."""

from __future__ import annotations

import csv
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import urlopen, Request

from . import sheet_data
from . import category_profiles

logger = logging.getLogger(__name__)

# Default: your published sheet (first tab = Heads). Override with env IRON_HEADS_CSV_URL.
DEFAULT_IRON_HEADS_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vTch8H9Gng2_EUr9E5BZD43UPuJBteJKkOf6GYJPG5D0T5iK_maPonjDZlvO75RfwL_78xisG9Yqo05/pub?output=csv"
)

_CACHE: list[dict[str, Any]] | None = None
_CACHE_TIME: float = 0.0
# Refetch heads from sheet/CSV this often (seconds). No need to restart backend when sheet changes.
CACHE_TTL_SECONDS = 60  # 1 minute


def _get_csv_url() -> str:
    return os.environ.get("IRON_HEADS_CSV_URL", "").strip() or DEFAULT_IRON_HEADS_CSV_URL


def _normalize_header(name: str) -> str:
    return (name or "").strip().lower()


def _find_column(row: dict[str, Any], *candidates: str) -> str | None:
    keys_lower = {_normalize_header(k): k for k in row}
    for c in candidates:
        c = c.strip().lower()
        if c in keys_lower:
            return keys_lower[c]
    return None


def _is_active_value(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    s = str(val).strip().upper()
    return s in ("TRUE", "YES", "1", "Y")


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        try:
            return float(val)
        except (TypeError, ValueError):
            return None
    s = str(val).strip()
    # Allow trailing symbols like ° or ?? (encoding)
    for i, c in enumerate(s):
        if c not in "0123456789.-":
            if i > 0:
                try:
                    return float(s[:i])
                except ValueError:
                    pass
            return None
    try:
        return float(s)
    except ValueError:
        return None


def _load_csv_heads() -> list[dict[str, Any]]:
    """Fetch CSV from URL, return all heads with 'active' set from Active column (so gamer can be any head)."""
    url = _get_csv_url()
    if not url:
        return []

    try:
        req = Request(url, headers={"User-Agent": "TourProvenClubFitter/1.0"})
        with urlopen(req, timeout=30) as resp:
            raw = resp.read()
        if raw.startswith(b"<!") or b"<html" in raw[:200].lower():
            logger.warning("Iron heads URL returned HTML instead of CSV (check URL or sheet sharing)")
            return []
    except HTTPError as e:
        logger.warning("Iron heads CSV HTTP error %s: %s", e.code, e.reason)
        return []
    except URLError as e:
        logger.warning("Iron heads CSV fetch failed: %s", e.reason)
        return []
    except Exception as e:
        logger.warning("Failed to fetch iron heads CSV: %s", e)
        return []

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("latin-1")
        except Exception:
            logger.warning("Could not decode iron heads CSV")
            return []

    try:
        reader = csv.DictReader(text.splitlines())
        rows = list(reader)
    except Exception as e:
        logger.warning("Could not parse iron heads CSV: %s", e)
        return []

    if not rows:
        return []

    first = rows[0]
    if not isinstance(first, dict):
        return []
    active_col = _find_column(first, "Active", "active")
    manufacturer_col = _find_column(first, "Manufacturer", "Brand", "brand")
    model_col = _find_column(first, "Model", "model")
    category_col = _find_column(first, "Category", "categoryName", "Category Name")
    year_col = _find_column(first, "Year", "year")
    characteristics_col = _find_column(first, "Characteristics", "characteristics")
    loft_col = _find_column(first, "6i Loft", "Loft", "loft6i", "6i Loft (°)")
    lie_col = _find_column(first, "6i Lie", "Lie", "lie", "6i Lie (°)")
    # Second column (index 1) often has id like H1, H2; DictReader may name empty header "" or "1"
    keys_ordered = list(first.keys())
    id_col = keys_ordered[1] if len(keys_ordered) >= 2 else None

    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        is_active = _is_active_value(row.get(active_col)) if active_col else True
        brand = str(row.get(manufacturer_col, "")).strip() if manufacturer_col else ""
        model = str(row.get(model_col, "")).strip() if model_col else ""
        if not brand and not model:
            continue
        category = str(row.get(category_col, "")).strip() if category_col else ""
        head: dict[str, Any] = {
            "brand": brand or None,
            "model": model or None,
            "categoryName": category or None,
            "active": is_active,
        }
        if id_col and row.get(id_col):
            head["id"] = str(row.get(id_col, "")).strip()
        if year_col and row.get(year_col):
            head["year"] = str(row.get(year_col, "")).strip()
        if characteristics_col and row.get(characteristics_col):
            head["characteristics"] = str(row.get(characteristics_col, "")).strip()
        if loft_col:
            head["loft6i"] = _safe_float(row.get(loft_col))
        if lie_col:
            head["lie6i"] = _safe_float(row.get(lie_col))
        # Fitting logic expects launchDelta/spinAdjust; sheet doesn't have them — leave empty so picker still works
        head["launchDelta"] = None
        head["spinAdjust"] = None
        out.append(head)

    return out


def _load_from_json_file() -> list[dict[str, Any]] | None:
    json_path = Path(__file__).parent / "iron_head_matrix.json"
    if not json_path.exists():
        return None
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    if data and isinstance(data, list):
        return data
    return None


def _load_from_frontend_js() -> list[dict[str, Any]] | None:
    frontend_path = Path(__file__).resolve().parents[3] / "frontend" / "src" / "data" / "ironHeadMatrix.js"
    if not frontend_path.exists():
        return None
    raw = frontend_path.read_text(encoding="utf-8")
    start = raw.find("[")
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(raw)):
        if raw[i] == "[":
            depth += 1
        elif raw[i] == "]":
            depth -= 1
            if depth == 0:
                array_str = raw[start : i + 1]
                json_str = re.sub(r"([,{])\s*(\w+)\s*:", r'\1 "\2":', array_str)
                try:
                    return json.loads(json_str)
                except json.JSONDecodeError:
                    pass
                break
    return None


def _load_matrix() -> list[dict[str, Any]]:
    global _CACHE, _CACHE_TIME
    now = time.monotonic()

    # 0) Single sheet-data URL (SHEET_DATA_URL) — when set, use heads from Apps Script JSON
    if sheet_data.is_configured():
        if _CACHE is not None and (now - _CACHE_TIME) < CACHE_TTL_SECONDS:
            return _CACHE
        try:
            heads = sheet_data.get_heads()
            if heads:
                category_profiles.enrich_heads_with_category_profiles(heads)
                _CACHE = heads
                _CACHE_TIME = now
                return _CACHE
        except Exception as e:
            logger.exception("Sheet data heads load failed: %s", e)
        _CACHE = None

    # 1) CSV URL (env or default) — preferred when set
    url = _get_csv_url()
    if url and (now - _CACHE_TIME) >= CACHE_TTL_SECONDS:
        _CACHE = None  # allow refresh
    if url:
        if _CACHE is not None and (now - _CACHE_TIME) < CACHE_TTL_SECONDS:
            return _CACHE
        try:
            _CACHE = _load_csv_heads()
            _CACHE_TIME = now
            if _CACHE:
                category_profiles.enrich_heads_with_category_profiles(_CACHE)
                return _CACHE
        except Exception as e:
            logger.exception("Iron heads CSV load failed: %s", e)
        _CACHE = None

    # 2) JSON file
    data = _load_from_json_file()
    if data:
        for h in data:
            if isinstance(h, dict) and "active" not in h:
                h["active"] = True
        category_profiles.enrich_heads_with_category_profiles(data)
        _CACHE = data
        _CACHE_TIME = now
        return data

    # 3) Frontend JS fallback
    data = _load_from_frontend_js()
    if data:
        for h in data:
            if isinstance(h, dict) and "active" not in h:
                h["active"] = True
        category_profiles.enrich_heads_with_category_profiles(data)
        _CACHE = data
        _CACHE_TIME = now
        return data

    _CACHE = []
    _CACHE_TIME = now
    return _CACHE


def get_iron_head_matrix() -> list[dict[str, Any]]:
    """Return full iron head matrix for API (from CSV URL, JSON file, or frontend JS)."""
    return _load_matrix()


def get_iron_head(brand: str, model: str) -> Optional[dict[str, Any]]:
    """Return single head by brand + model (case-insensitive strip)."""
    brand = (brand or "").strip().lower()
    model = (model or "").strip().lower()
    if not brand or not model:
        return None
    for h in _load_matrix():
        if h.get("brand", "").strip().lower() == brand and h.get("model", "").strip().lower() == model:
            return h
    return None


def head_note(head: dict[str, Any]) -> str:
    """Short plain-English note about this head for fitting context."""
    brand = head.get("brand", "")
    model = head.get("model", "")
    cat = head.get("categoryName", "")
    fs = head.get("forgivenessScore")
    bs = head.get("ballSpeedDelta")
    spin = head.get("spinAdjust") or {}
    mid = spin.get("mid") if isinstance(spin, dict) else None
    parts = [f"Session head: {brand} {model} ({cat})."]
    if fs is not None:
        parts.append(f"Forgiveness {fs}/10.")
    if bs is not None and bs != 0:
        parts.append(f"Ball speed vs reference: {bs:+.1f} mph.")
    if mid is not None and mid != 0:
        parts.append(f"Typical mid trajectory spin bias: {mid:+.0f} rpm.")
    return " ".join(parts)
