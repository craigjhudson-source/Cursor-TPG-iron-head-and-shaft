"""Load shaft profile data from Active Shafts CSV (Google Sheets published)."""

from __future__ import annotations

import csv
import logging
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import urlopen, Request

from . import sheet_data

logger = logging.getLogger(__name__)

# Default: your published Active Shafts tab (CSV). Override with env ACTIVE_SHAFTS_CSV_URL.
DEFAULT_ACTIVE_SHAFTS_CSV_URL = (
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vSIa74Ge3jUMcC4S2h-I6BR3eYFyb5blTRrEr7aC6Nvpls1GkI4KLtGQGA_j1eoq8Zb0JCU3-Lm-9zZ/pub?gid=649546891&single=true&output=csv"
)

_CACHE: list[dict[str, Any]] | None = None
_CACHE_TIME: float = 0.0
CACHE_TTL_SECONDS = 300  # 5 minutes


def _get_csv_url() -> str:
    return os.environ.get("ACTIVE_SHAFTS_CSV_URL", "").strip() or DEFAULT_ACTIVE_SHAFTS_CSV_URL


def _normalize_header(name: str) -> str:
    return (name or "").strip().lower()


def _find_column(row: dict[str, Any], *candidates: str) -> str | None:
    """Return first key in row whose normalized name is in candidates."""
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
    if s in ("TRUE", "YES", "1", "Y"):
        return True
    return False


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


def _load_csv_profiles() -> list[dict[str, Any]]:
    """Fetch CSV from URL, filter Active=TRUE and Club Type=Iron, return list of profile dicts."""
    url = _get_csv_url()
    if not url:
        return []

    try:
        req = Request(url, headers={"User-Agent": "TourProvenClubFitter/1.0"})
        with urlopen(req, timeout=30) as resp:
            raw = resp.read()
        # If we got HTML (e.g. error page), don't parse as CSV
        if raw.startswith(b"<!") or b"<html" in raw[:200].lower():
            logger.warning("Active Shafts URL returned HTML instead of CSV (check URL or sheet sharing)")
            return []
    except HTTPError as e:
        logger.warning("Active Shafts CSV HTTP error %s: %s", e.code, e.reason)
        return []
    except URLError as e:
        logger.warning("Active Shafts CSV fetch failed: %s", e.reason)
        return []
    except Exception as e:
        logger.warning("Failed to fetch Active Shafts CSV: %s", e)
        return []

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("latin-1")
        except Exception:
            logger.warning("Could not decode Active Shafts CSV")
            return []

    try:
        reader = csv.DictReader(text.splitlines())
        rows = list(reader)
    except Exception as e:
        logger.warning("Could not parse Active Shafts CSV: %s", e)
        return []

    if not rows:
        return []

    first = rows[0]
    if not isinstance(first, dict):
        return []
    active_col = _find_column(first, "Active", "active")
    club_type_col = _find_column(first, "Club Type", "Club type", "Type", "Club")
    company_col = _find_column(first, "Company", "Brand", "Manufacturer")
    shaft_name_col = _find_column(first, "Shaft Name", "Shaft", "Model", "Name")
    weight_col = _find_column(first, "Weight")
    flex_col = _find_column(first, "Flex")

    first_col_name = next(iter(first.keys()), None)
    index_col = first_col_name if first_col_name else None

    out: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if active_col and not _is_active_value(row.get(active_col)):
            continue
        if club_type_col and not _is_iron_value(row.get(club_type_col)):
            continue

        index_val: Any = None
        if index_col is not None:
            index_val = row.get(index_col)
            if index_val is not None and index_val != "":
                try:
                    index_val = int(float(str(index_val).split(",")[0].strip()))
                except (TypeError, ValueError):
                    index_val = i + 1
            else:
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


def _load_profiles() -> list[dict[str, Any]]:
    global _CACHE, _CACHE_TIME
    now = time.monotonic()
    if _CACHE is not None and (now - _CACHE_TIME) < CACHE_TTL_SECONDS:
        return _CACHE
    if sheet_data.is_configured():
        try:
            shafts = sheet_data.get_shafts()
            if shafts:
                _CACHE = shafts
                _CACHE_TIME = now
                return _CACHE
        except Exception as e:
            logger.exception("Sheet data shafts load failed: %s", e)
    try:
        _CACHE = _load_csv_profiles()
    except Exception as e:
        logger.exception("Active Shafts load failed: %s", e)
        _CACHE = []
    _CACHE_TIME = now
    return _CACHE


def get_shaft_profiles(
    company: str | None = None,
    name_contains: str | None = None,
    limit: int = 500,
) -> list[dict[str, Any]]:
    """Return shaft profiles (active Iron only), optionally filtered by company or name substring."""
    profiles = _load_profiles()
    if company:
        company_lower = company.strip().lower()
        profiles = [p for p in profiles if (p.get("company") or "").lower() == company_lower]
    if name_contains:
        needle = name_contains.strip().lower()
        profiles = [p for p in profiles if needle in (p.get("shaft_name") or "").lower()]
    return profiles[:limit]


def find_shaft_by_name(name: str) -> dict[str, Any] | None:
    """Return first profile whose shaft_name matches the given name (case-insensitive)."""
    name = (name or "").strip().lower()
    if not name:
        return None
    for p in _load_profiles():
        sn = (p.get("shaft_name") or "").strip().lower()
        if not sn:
            continue
        if name in sn or sn in name:
            return p
    return None


def _parse_index_from_tag(tag: str | int | float | None) -> int | None:
    """Extract Index (integer) from a tag that may be '907', 907, or '907, +200'."""
    if tag is None:
        return None
    if isinstance(tag, (int, float)):
        try:
            return int(tag)
        except (TypeError, ValueError):
            return None
    s = str(tag).strip()
    if not s:
        return None
    try:
        return int(float(s))
    except (TypeError, ValueError):
        pass
    for sep in (",", " ", "\t"):
        part = s.split(sep)[0].strip()
        if part:
            try:
                return int(float(part))
            except (TypeError, ValueError):
                continue
    return None


def get_shaft_by_index(index_val: int | str) -> dict[str, Any] | None:
    """Return the profile whose Index matches the given value (e.g. TrackMan tag 25, 11, 28)."""
    idx = _parse_index_from_tag(index_val)
    if idx is None:
        return None
    for p in _load_profiles():
        pidx = p.get("index")
        if pidx is not None:
            try:
                if int(float(pidx)) == idx:
                    return p
            except (TypeError, ValueError):
                continue
    return None
