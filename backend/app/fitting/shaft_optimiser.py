"""
Shaft optimiser: rank shafts by speed fit and similarity to gamer.
Head-agnostic: works with any head or no head.
"""

from typing import Any, Optional

from app.data.shaft_profiles import get_shaft_profiles, _parse_index_from_tag


def _to_float_safe(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        s = str(v).strip()
        for i, c in enumerate(s):
            if c not in "0123456789.-":
                if i > 0:
                    try:
                        return float(s[:i])
                    except ValueError:
                        pass
                break
        return None


# Weight band for "close" to gamer: ±10g
SHAFT_CLOSE_WEIGHT_G = 10

# Launch/spin scale from profile (numeric 0–2 or low/mid/high)
_LAUNCH_SPIN_LO = 0.6
_LAUNCH_SPIN_HI = 1.4

# Flex stiffness order
_FLEX_ORDER: dict[str, int] = {"l": 0, "a": 1, "regular": 2, "r": 2, "m": 3, "s": 3, "stiff": 3, "x": 4, "tx": 5}

# Speed bands: (speed_hi, min_weight_g, max_weight_g, min_cpm, max_cpm)
_SPEED_BANDS = [
    (95, 115, 999, 300, 999),
    (88, 105, 125, 285, 320),
    (80, 95, 115, 270, 305),
    (0, 85, 108, 250, 285),
]

# Penalty caps: speed fit gets more weight so alternatives that fit speed can beat gamer
SPEED_FIT_PENALTY_CAP = 40.0  # was 30
WEIGHT_PENALTY_CAP = 20.0     # was 25
CPM_PENALTY_CAP = 20.0        # was 25
FLEX_PENALTY_CAP = 20.0       # was 25
LAUNCH_SPIN_PENALTY_CAP = 15.0  # when using measured launch/spin


def _flex_stiffness_order(flex: Any) -> int:
    if flex is None:
        return 2
    s = str(flex).strip().lower()
    if not s:
        return 2
    if s in _FLEX_ORDER:
        return _FLEX_ORDER[s]
    if s[0] in ("l", "a", "r", "m", "s", "x"):
        return _FLEX_ORDER.get(s[0], 2)
    if "regular" in s or s == "r":
        return 2
    if "stiff" in s or s == "s":
        return 3
    if "x" in s or "extra" in s:
        return 4
    return 2


def _launch_spin_tendency(p: dict) -> str:
    launch_val = p.get("launch")
    spin_val = p.get("spin")
    if launch_val is None and spin_val is None:
        return ""

    def band(v: Any) -> str:
        if v is None:
            return "mid"
        if isinstance(v, str):
            s = v.strip().lower()
            if s in ("low", "lower", "l"):
                return "low"
            if s in ("high", "higher", "h"):
                return "high"
            return "mid"
        try:
            f = float(v)
            if f < _LAUNCH_SPIN_LO:
                return "low"
            if f > _LAUNCH_SPIN_HI:
                return "high"
            return "mid"
        except (TypeError, ValueError):
            return "mid"

    launch_band = band(launch_val)
    spin_band = band(spin_val)
    if launch_band == spin_band:
        if launch_band == "low":
            return "Lower launch and spin."
        if launch_band == "high":
            return "Higher launch and spin."
        return "Mid launch and spin."
    parts = []
    if launch_band != "mid":
        parts.append(f"{launch_band.capitalize()} launch")
    else:
        parts.append("Mid launch")
    if spin_band != "mid":
        parts.append(f"{spin_band}er spin")
    else:
        parts.append("mid spin")
    return " ".join(parts) + "."


def _speed_fit_score(p: dict, club_speed_mph: Optional[float]) -> float:
    if club_speed_mph is None:
        return 0.0
    try:
        s = float(club_speed_mph)
    except (TypeError, ValueError):
        return 0.0
    w = _to_float_safe(p.get("weight"))
    cpm = _to_float_safe(p.get("butt_cpm"))
    for speed_hi, min_w, max_w, min_cpm, max_cpm in _SPEED_BANDS:
        if s >= speed_hi:
            break
    penalty = 0.0
    if w is not None:
        if w < min_w:
            penalty += min_w - w
        elif w > max_w:
            penalty += w - max_w
    if cpm is not None:
        if cpm < min_cpm:
            penalty += 0.5 * (min_cpm - cpm)
        elif cpm > max_cpm:
            penalty += 0.5 * (cpm - max_cpm)
    return penalty


def _launch_spin_match_penalty(
    p: dict,
    target_launch_band: Optional[str],
    target_spin_band: Optional[str],
) -> float:
    """Penalty when shaft launch/spin tendency doesn't match target (from measured shots). 0 = match."""
    if target_launch_band is None and target_spin_band is None:
        return 0.0
    launch_val = p.get("launch")
    spin_val = p.get("spin")
    if launch_val is None and spin_val is None:
        return 0.0

    def band(v: Any) -> str:
        if v is None:
            return "mid"
        if isinstance(v, str):
            s = v.strip().lower()
            if s in ("low", "lower", "l"):
                return "low"
            if s in ("high", "higher", "h"):
                return "high"
            return "mid"
        try:
            f = float(v)
            if f < _LAUNCH_SPIN_LO:
                return "low"
            if f > _LAUNCH_SPIN_HI:
                return "high"
            return "mid"
        except (TypeError, ValueError):
            return "mid"

    shaft_launch = band(launch_val)
    shaft_spin = band(spin_val)
    penalty = 0.0
    if target_launch_band is not None and shaft_launch != target_launch_band:
        penalty += 5.0
    if target_spin_band is not None and shaft_spin != target_spin_band:
        penalty += 5.0
    return min(penalty, LAUNCH_SPIN_PENALTY_CAP)


def _fit_score_breakdown(
    p: dict,
    gamer_weight: Optional[float],
    gamer_cpm: Optional[float],
    gamer_flex_order: int,
    club_speed_mph: Optional[float],
    gamer_summary: Optional[dict] = None,
) -> tuple[int, dict[str, Any]]:
    """Return (fit_score 0-100, breakdown of penalties for 'why' explanation)."""
    w = _to_float_safe(p.get("weight"))
    cpm = _to_float_safe(p.get("butt_cpm"))
    flex_order = _flex_stiffness_order(p.get("flex"))
    speed_p = _speed_fit_score(p, club_speed_mph)
    speed_penalty = min(speed_p * 0.5, SPEED_FIT_PENALTY_CAP)

    weight_penalty = 0.0
    if gamer_weight is not None and w is not None:
        weight_penalty = min(abs(w - gamer_weight) / 5.0, WEIGHT_PENALTY_CAP)

    cpm_penalty = 0.0
    if gamer_cpm is not None and cpm is not None:
        cpm_penalty = min(abs(cpm - gamer_cpm) / 10.0, CPM_PENALTY_CAP)

    flex_d = abs(flex_order - gamer_flex_order)
    flex_penalty = min(flex_d * 8.0, FLEX_PENALTY_CAP)

    launch_spin_penalty = 0.0
    target_launch_band = target_spin_band = None
    if gamer_summary:
        avg_launch = _to_float_safe(gamer_summary.get("avg_launch"))
        avg_spin = _to_float_safe(gamer_summary.get("avg_spin"))
        if avg_launch is not None:
            target_launch_band = "low" if avg_launch < 14 else ("high" if avg_launch > 18 else "mid")
        if avg_spin is not None:
            target_spin_band = "low" if avg_spin < 5500 else ("high" if avg_spin > 7000 else "mid")
        launch_spin_penalty = _launch_spin_match_penalty(p, target_launch_band, target_spin_band)

    total = speed_penalty + weight_penalty + cpm_penalty + flex_penalty + launch_spin_penalty
    score = max(0, min(100, int(100 - total)))
    breakdown = {
        "speed_fit_penalty": round(speed_penalty, 1),
        "weight_penalty": round(weight_penalty, 1),
        "cpm_penalty": round(cpm_penalty, 1),
        "flex_penalty": round(flex_penalty, 1),
        "launch_spin_penalty": round(launch_spin_penalty, 1),
        "total_penalty": round(total, 1),
    }
    return score, breakdown


def _fit_score(
    p: dict,
    gamer_weight: Optional[float],
    gamer_cpm: Optional[float],
    gamer_flex_order: int,
    club_speed_mph: Optional[float],
    gamer_summary: Optional[dict] = None,
) -> int:
    score, _ = _fit_score_breakdown(
        p, gamer_weight, gamer_cpm, gamer_flex_order, club_speed_mph, gamer_summary
    )
    return score


def _shaft_weight_bucket(p: dict, gamer_weight: Optional[float]) -> str:
    w = _to_float_safe(p.get("weight"))
    if w is None:
        return "close"
    if gamer_weight is not None:
        if gamer_weight - SHAFT_CLOSE_WEIGHT_G <= w <= gamer_weight + SHAFT_CLOSE_WEIGHT_G:
            return "close"
        if w < gamer_weight:
            return "lighter"
        return "heavier"
    return "close"


def _shaft_blurb(
    p: dict,
    gamer_weight: Optional[float],
    bucket: str,
    club_speed_mph: Optional[float] = None,
) -> str:
    w = _to_float_safe(p.get("weight"))
    parts = []
    if gamer_weight is not None and w is not None:
        diff_g = round(w - gamer_weight)
        if bucket == "lighter":
            parts.append(f"About {abs(diff_g)}g lighter – easier to load, can add launch and spin.")
        elif bucket == "heavier":
            parts.append(f"About {diff_g}g heavier – firmer feel, may reduce launch and spin.")
        else:
            parts.append(f"Within ±{SHAFT_CLOSE_WEIGHT_G}g of your gamer – similar feel and flight.")
    else:
        if bucket == "lighter":
            parts.append("Lighter option – easier to load.")
        elif bucket == "heavier":
            parts.append("Heavier option – firmer feel.")
        else:
            parts.append("Similar weight range – balanced alternative.")
    if club_speed_mph is not None:
        try:
            s = int(round(float(club_speed_mph)))
            parts.append(f"Fits your {s} mph 6i swing speed.")
        except (TypeError, ValueError):
            pass
    ls = _launch_spin_tendency(p)
    if ls:
        parts.append(ls)
    return " ".join(parts)


def _flex_matches(p: dict, flex_filter: Optional[str]) -> bool:
    if not flex_filter or str(flex_filter).strip().lower() == "all":
        return True
    allowed = [x.strip().upper() for x in str(flex_filter).split(",") if x.strip()]
    if not allowed:
        return True
    shaft_flex = (str(p.get("flex") or "")).strip().upper()
    if not shaft_flex:
        return True
    for a in allowed:
        if a in shaft_flex or shaft_flex in a or (len(a) == 1 and shaft_flex.startswith(a)):
            return True
    return shaft_flex in allowed or any(a in shaft_flex for a in allowed)


def _gamer_profile_from_recs(recommendations: list[dict], gamer_tag: str) -> Optional[dict]:
    tag = (gamer_tag or "").strip()
    if not tag:
        return None
    gamer_idx = _parse_index_from_tag(gamer_tag)
    for r in recommendations or []:
        rec_tag = r.get("tag")
        if gamer_idx is not None:
            rec_idx = _parse_index_from_tag(rec_tag)
            if rec_idx is not None and rec_idx == gamer_idx:
                return r.get("shaft_profile")
        if str(rec_tag or "").strip() == tag:
            return r.get("shaft_profile")
    return None


def get_ranked_shafts(
    recommendations: list[dict],
    gamer_tag: Optional[str] = None,
    club_speed_mph: Optional[float] = None,
    flex_filter: Optional[str] = None,
    limit: int = 6,
    include_gamer: bool = True,
    gamer_summary: Optional[dict] = None,
) -> list[dict[str, Any]]:
    """
    Return shaft alternatives ranked by speed fit and similarity to gamer.
    Head-agnostic: works with or without a head.
    Gamer first (baseline) if include_gamer, then 2 close (±10g), 2 lighter, 2 heavier.
    gamer_summary: optional session summary for gamer (avg_launch, avg_spin) to match shaft tendency.
    """
    profiles = get_shaft_profiles(limit=200)
    if not profiles:
        return []

    gamer_profile = _gamer_profile_from_recs(recommendations, gamer_tag) if gamer_tag else None
    gamer_weight = _to_float_safe((gamer_profile or {}).get("weight"))
    gamer_flex_order = _flex_stiffness_order((gamer_profile or {}).get("flex"))
    gamer_cpm_val = _to_float_safe((gamer_profile or {}).get("butt_cpm"))
    gamer_index = _parse_index_from_tag(gamer_tag) if gamer_tag else None
    gamer_name_lower = ((gamer_profile or {}).get("shaft_name") or "").strip().lower()
    gamer_company_lower = ((gamer_profile or {}).get("company") or "").strip().lower()

    def is_gamer_shaft(p: dict) -> bool:
        if gamer_index is not None and p.get("index") is not None:
            try:
                if int(float(p["index"])) == gamer_index:
                    return True
            except (TypeError, ValueError):
                pass
        if not gamer_name_lower:
            return False
        sn = (p.get("shaft_name") or "").strip().lower()
        co = (p.get("company") or "").strip().lower()
        if sn and gamer_name_lower in sn:
            return True
        if gamer_company_lower and co == gamer_company_lower and sn and gamer_name_lower in sn:
            return True
        return False

    candidates = [p for p in profiles if not is_gamer_shaft(p)]
    if flex_filter and str(flex_filter).strip().lower() != "all":
        candidates = [p for p in candidates if _flex_matches(p, flex_filter)]
    if not candidates:
        pass  # will still show gamer if present

    buckets: dict[str, list[dict]] = {"close": [], "lighter": [], "heavier": []}
    if gamer_weight is None:
        sorted_by_weight = sorted(
            candidates,
            key=lambda p: (_to_float_safe(p.get("weight")) is None, _to_float_safe(p.get("weight")) or 0),
        )
        nw = len(sorted_by_weight)
        for i, p in enumerate(sorted_by_weight):
            if nw < 3:
                buckets["close"].append(p)
            elif i < nw // 3:
                buckets["lighter"].append(p)
            elif i >= nw - nw // 3:
                buckets["heavier"].append(p)
            else:
                buckets["close"].append(p)
        gamer_cpm = None
    else:
        for p in candidates:
            buckets[_shaft_weight_bucket(p, gamer_weight)].append(p)
        gamer_cpm = gamer_cpm_val

    def sort_key(p: dict) -> tuple:
        speed_p = _speed_fit_score(p, club_speed_mph)
        w = _to_float_safe(p.get("weight"))
        cpm = _to_float_safe(p.get("butt_cpm"))
        wd = abs(w - gamer_weight) if (gamer_weight and w) else 0.0
        cd = abs(cpm - gamer_cpm) if (gamer_cpm and cpm) else 0.0
        fd = abs(_flex_stiffness_order(p.get("flex")) - gamer_flex_order)
        return (speed_p, wd, cd, fd)

    for key in buckets:
        buckets[key].sort(key=sort_key)

    n_close, n_lighter, n_heavier = 2, 2, 2
    chosen: list[tuple[dict, str]] = []
    for _ in range(n_close):
        if buckets["close"]:
            chosen.append((buckets["close"].pop(0), "close"))
    for _ in range(n_lighter):
        if buckets["lighter"]:
            chosen.append((buckets["lighter"].pop(0), "lighter"))
    for _ in range(n_heavier):
        if buckets["heavier"]:
            chosen.append((buckets["heavier"].pop(0), "heavier"))
    for key in ("close", "lighter", "heavier"):
        while len(chosen) < 6 and buckets[key]:
            chosen.append((buckets[key].pop(0), key))

    tendency_labels = {"close": "Similar weight (±10g)", "lighter": "Lighter", "heavier": "Heavier"}
    out = []

    if include_gamer and gamer_profile and gamer_tag:
        gamer_fit, gamer_breakdown = _fit_score_breakdown(
            gamer_profile, gamer_weight, gamer_cpm_val, gamer_flex_order, club_speed_mph, gamer_summary
        )
        out.append({
            "company": gamer_profile.get("company"),
            "shaft_name": gamer_profile.get("shaft_name"),
            "index": gamer_index if gamer_index is not None else gamer_tag,
            "weight": gamer_profile.get("weight"),
            "flex": gamer_profile.get("flex"),
            "profile_tendency": "gamer",
            "profile_tendency_label": "Your current shaft (baseline)",
            "blurb": "Your gamer — baseline to compare alternatives below.",
            "launch_spin_tendency": _launch_spin_tendency(gamer_profile) or None,
            "fit_score": gamer_fit,
            "fit_score_breakdown": gamer_breakdown,
        })

    for p, bucket in chosen[:limit]:
        blurb = _shaft_blurb(p, gamer_weight, bucket, club_speed_mph)
        fit, breakdown = _fit_score_breakdown(
            p, gamer_weight, gamer_cpm_val, gamer_flex_order, club_speed_mph, gamer_summary
        )
        out.append({
            "company": p.get("company"),
            "shaft_name": p.get("shaft_name"),
            "index": p.get("index"),
            "weight": p.get("weight"),
            "flex": p.get("flex"),
            "profile_tendency": bucket,
            "profile_tendency_label": tendency_labels.get(bucket, bucket),
            "blurb": blurb,
            "launch_spin_tendency": _launch_spin_tendency(p) or None,
            "fit_score": fit,
            "fit_score_breakdown": breakdown,
        })

    return out
