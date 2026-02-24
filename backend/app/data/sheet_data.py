"""
Load all sheet data from a single Google Apps Script Web App URL.
Returns normalized heads and shafts for iron_heads/shaft_profiles, plus raw headLogic and config.
Set SHEET_DATA_URL to the script's exec URL to use this as the primary source.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import urlopen, Request

logger = logging.getLogger(__name__)

# Set SHEET_DATA_URL to your Apps Script exec URL to use sheet data. Example:
# SHEET_DATA_URL=https://script.google.com/macros/s/AKfycb.../exec
DEFAULT_SHEET_DATA_URL = ""

_RAW_CACHE: dict[str, Any] | None = None
_RAW_CACHE_TIME: float = 0.0
# Refetch from Google sheet this often (seconds). No need to restart backend when sheet changes.
CACHE_TTL_SECONDS = 60  # 1 minute


def _get_url() -> str:
    return (os.environ.get("SHEET_DATA_URL", "") or "").strip() or DEFAULT_SHEET_DATA_URL


def _fetch_raw() -> dict[str, Any]:
    """Fetch JSON from Apps Script URL; return dict with keys heads, shafts, headLogic, config."""
    global _RAW_CACHE, _RAW_CACHE_TIME
    url = _get_url()
    if not url:
        return {}

    now = time.monotonic()
    if _RAW_CACHE is not None and (now - _RAW_CACHE_TIME) < CACHE_TTL_SECONDS:
        return _RAW_CACHE

    try:
        req = Request(url, headers={"User-Agent": "TourProvenClubFitter/1.0"})
        with urlopen(req, timeout=30) as resp:
            raw = resp.read()
        if raw.startswith(b"<!") or b"<html" in raw[:200].lower():
            logger.warning("SHEET_DATA_URL returned HTML instead of JSON")
            _RAW_CACHE = {}
            _RAW_CACHE_TIME = now
            return _RAW_CACHE
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            _RAW_CACHE = {}
        else:
            _RAW_CACHE = data
        _RAW_CACHE_TIME = now
        return _RAW_CACHE
    except HTTPError as e:
        logger.warning("Sheet data HTTP error %s: %s", e.code, e.reason)
        _RAW_CACHE = {}
        _RAW_CACHE_TIME = now
        return _RAW_CACHE
    except URLError as e:
        logger.warning("Sheet data fetch failed: %s", e.reason)
        _RAW_CACHE = {}
        _RAW_CACHE_TIME = now
        return _RAW_CACHE
    except Exception as e:
        logger.warning("Failed to fetch sheet data: %s", e)
        _RAW_CACHE = {}
        _RAW_CACHE_TIME = now
        return _RAW_CACHE


def _normalize_header(name: str) -> str:
    return (name or "").strip().lower()


def _find_key(row: dict[str, Any], *candidates: str) -> str | None:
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


def _is_iron_value(val: Any) -> bool:
    if val is None:
        return False
    return str(val).strip().lower() == "iron"


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        try:
            return float(val)
        except (TypeError, ValueError):
            return None
    s = str(val).strip()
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


def _normalize_heads(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert Apps Script 'heads' rows to iron_heads shape (brand, model, categoryName, id, active, etc.). Include all rows; set active from Active column."""
    if not raw:
        return []
    first = raw[0]
    if not isinstance(first, dict):
        return []
    active_col = _find_key(first, "Active", "active")
    manufacturer_col = _find_key(first, "Manufacturer", "Brand", "brand")
    model_col = _find_key(first, "Model", "model")
    category_col = _find_key(first, "Category", "categoryName", "Category Name")
    year_col = _find_key(first, "Year", "year")
    characteristics_col = _find_key(first, "Characteristics", "characteristics")
    loft_col = _find_key(first, "6i Loft", "Loft", "loft6i")
    lie_col = _find_key(first, "6i Lie", "Lie", "lie")
    index_col = _find_key(first, "Index", "id") or (list(first.keys())[1] if len(first) >= 2 else None)

    out: list[dict[str, Any]] = []
    for row in raw:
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
            "launchDelta": None,
            "spinAdjust": None,
        }
        if index_col and row.get(index_col):
            head["id"] = str(row.get(index_col, "")).strip()
        if year_col and row.get(year_col):
            head["year"] = str(row.get(year_col, "")).strip()
        if characteristics_col and row.get(characteristics_col):
            head["characteristics"] = str(row.get(characteristics_col, "")).strip()
        if loft_col:
            head["loft6i"] = _safe_float(row.get(loft_col))
        if lie_col:
            head["lie6i"] = _safe_float(row.get(lie_col))
        out.append(head)
    return out


def _normalize_shafts(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert Apps Script 'shafts' rows to shaft_profiles shape (shaft_name, company, weight, flex, index)."""
    if not raw:
        return []
    first = raw[0]
    if not isinstance(first, dict):
        return []
    active_col = _find_key(first, "Active", "active")
    club_type_col = _find_key(first, "Club Type", "Club type", "Type", "Club")
    company_col = _find_key(first, "Company", "Brand", "Manufacturer")
    shaft_name_col = _find_key(first, "Shaft Name", "Shaft", "Model", "Name")
    weight_col = _find_key(first, "Weight")
    flex_col = _find_key(first, "Flex")
    keys_ordered = list(first.keys())
    index_col = keys_ordered[0] if keys_ordered else None

    out: list[dict[str, Any]] = []
    for i, row in enumerate(raw):
        if not isinstance(row, dict):
            continue
        if active_col and not _is_active_value(row.get(active_col)):
            continue
        if club_type_col and not _is_iron_value(row.get(club_type_col)):
            continue
        index_val: Any = row.get(index_col) if index_col else (i + 1)
        if index_val is not None and index_val != "":
            try:
                index_val = int(float(str(index_val).split(",")[0].strip()))
            except (TypeError, ValueError):
                index_val = i + 1
        else:
            index_val = i + 1
        profile: dict[str, Any] = {
            "shaft_name": str(row.get(shaft_name_col, "")).strip() if shaft_name_col else None,
            "company": str(row.get(company_col, "")).strip() if company_col else None,
            "weight": _safe_float(row.get(weight_col)) if weight_col else None,
            "flex": str(row.get(flex_col, "")).strip() if flex_col else None,
            "index": index_val,
            "launch": None,
            "spin": None,
            "butt_cpm": None,
        }
        if profile.get("shaft_name") or profile.get("company"):
            out.append(profile)
    return out


def get_heads() -> list[dict[str, Any]]:
    """Return normalized iron heads from Apps Script data, or [] if URL not set or fetch fails."""
    url = _get_url()
    if not url:
        return []
    data = _fetch_raw()
    raw = data.get("heads") if isinstance(data.get("heads"), list) else []
    return _normalize_heads(raw)


def get_shafts() -> list[dict[str, Any]]:
    """Return normalized shaft profiles (active Iron) from Apps Script data, or [] if not available."""
    url = _get_url()
    if not url:
        return []
    data = _fetch_raw()
    raw = data.get("shafts") if isinstance(data.get("shafts"), list) else []
    return _normalize_shafts(raw)


def get_head_logic() -> list[dict[str, Any]]:
    """Return raw head logic table rows (Category, Club Speed, Launch Angle, Spin Rate, Move UP/DOWN, etc.)."""
    data = _fetch_raw()
    raw = data.get("headLogic")
    return raw if isinstance(raw, list) else []


def get_config() -> list[dict[str, Any]]:
    """Return raw config table rows."""
    data = _fetch_raw()
    raw = data.get("config")
    return raw if isinstance(raw, list) else []


def is_configured() -> bool:
    """Return True if SHEET_DATA_URL is set (or default is used)."""
    return bool(_get_url())
