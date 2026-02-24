"""
Suggest an optimized alternative head + shaft based on the user's selected gamer.
Uses iron head matrix and shaft profiles to recommend a different combo.
"""

import re
from typing import Any, Optional

from app.data.iron_heads import get_iron_head_matrix, get_iron_head
from app.data.shaft_profiles import get_shaft_profiles, _parse_index_from_tag


def _gamer_recommendation(recommendations: list[dict], gamer_tag: str) -> Optional[dict]:
    """Return the recommendation that matches gamer_tag. Matches by index (907, 907.0, '907, +200') or exact string."""
    tag = (gamer_tag or "").strip()
    if not tag:
        return None
    gamer_idx = _parse_index_from_tag(gamer_tag)
    for r in recommendations:
        rec_tag = r.get("tag")
        if gamer_idx is not None:
            rec_idx = _parse_index_from_tag(rec_tag)
            if rec_idx is not None and rec_idx == gamer_idx:
                return r
        if str(rec_tag or "").strip() == tag:
            return r
    return None


# Optimal 6i shot by club speed (mph): (speed, launch °, spin rpm). Baseline = stopping power.
# 95: 14–16° / 5500–6200  90: 15–17° / 5800–6500  85: 16–18° / 6200–7000  80: 17–19° / 6500–7400
_OPTIMAL_BANDS = [
    (95, 15.0, 5850),
    (90, 16.0, 6150),
    (85, 17.0, 6600),
    (80, 18.0, 6950),
]
_REF_LAUNCH_6I = 14.0
_REF_SPIN_6I = 5500.0

# Fitting goal offsets from baseline (stopping power). Applied when goal is distance or balanced.
_FITTING_GOAL_OFFSETS = {
    "distance": {"launch_delta": -0.75, "spin_delta": -750},
    "balanced": {"launch_delta": -0.4, "spin_delta": -375},
    "stoppingPower": {"launch_delta": 0.0, "spin_delta": 0},
}


# Head Logic Table order: 0 = most spin → 4 = least spin.
# Blade, Players Control, Players Distance, Speed / Distance, Game Improvement
_CATEGORY_BAND = (
    ("blade", "tour blade", "tour blade (mb)", "mb"),                 # 0: Blade
    ("players control", "players cb", "player's cb"),                  # 1: Players Control
    ("players distance", "player's distance", "players dist", "player's dist"),  # 2: Players Distance
    ("speed / distance", "speed/distance", "sgi"),                     # 3: Speed / Distance
    ("game improvement", "game impr", "gi"),                           # 4: Game Improvement
)
_MAX_CATEGORY_INDEX = 4


def _category_index_for_goal(category_name: Optional[str]) -> int:
    """Return 0 (Blade, most spin) to 4 (Game Improvement, least spin). Supports text or numeric 1-5. Unknown -> 2."""
    if not category_name:
        return 2
    cat = (category_name or "").strip().lower()
    # Numeric 1-5: 1 = most spin (0), 5 = least spin (4)
    m = re.search(r"(?<![0-9])([1-5])(?![0-9])", cat)
    if m:
        try:
            n = int(m.group())
            return min(_MAX_CATEGORY_INDEX, max(0, n - 1))
        except (ValueError, TypeError):
            pass
    # Text: match in order (least spin first to avoid "distance" matching Players Distance)
    if "game improvement" in cat or "game impr" in cat or cat == "gi":
        return 4
    if "speed" in cat and "distance" in cat or "speed/distance" in cat or "sgi" in cat or "super game" in cat:
        return 3
    if "players distance" in cat or "player's distance" in cat or ("player" in cat and "dist" in cat):
        return 2
    if "players control" in cat or "players cb" in cat or "player's cb" in cat or ("player" in cat and "cb" in cat):
        return 1
    if "blade" in cat or "tour blade" in cat or " mb)" in cat or cat == "mb":
        return 0
    for i, aliases in enumerate(_CATEGORY_BAND):
        if any(a in cat or cat in a for a in aliases):
            return i
    return 2


def _preferred_category_rank(fitting_goal: str, category_index: int) -> float:
    """Lower = better. 0 = Blade (most spin), 4 = Game Improvement (least spin). stoppingPower prefers 0; distance prefers 4."""
    goal = (fitting_goal or "").strip() or "stoppingPower"
    if goal == "stoppingPower":
        return category_index   # prefer 0 = Blade (more spin)
    if goal == "distance":
        return -category_index   # prefer 4 = Game Improvement (less spin)
    return abs(category_index - 2.0)   # balanced: prefer middle (2 = Players Distance)


def _optimal_launch_spin_for_speed(
    club_speed_mph: Optional[float],
    fitting_goal: str = "stoppingPower",
) -> tuple[float, float]:
    """
    Return (opt_launch_delta_mid, opt_spin_adjust_mid) for the given 6i club speed.
    fitting_goal: stoppingPower (baseline), distance (~750 rpm less), or balanced (~375 rpm less).
    """
    if club_speed_mph is None:
        launch_delta, spin_delta = (2.0, 650.0)  # 90 mph mid
    else:
        try:
            s = float(club_speed_mph)
        except (TypeError, ValueError):
            launch_delta, spin_delta = (2.0, 650.0)
        else:
            for i, (speed_hi, launch_deg, spin_rpm) in enumerate(_OPTIMAL_BANDS):
                if s >= speed_hi:
                    if i == 0:
                        launch_delta = launch_deg - _REF_LAUNCH_6I
                        spin_delta = spin_rpm - _REF_SPIN_6I
                    else:
                        speed_lo, launch_lo, spin_lo = _OPTIMAL_BANDS[i - 1]
                        t = (s - speed_hi) / (speed_lo - speed_hi) if speed_lo != speed_hi else 1.0
                        launch = launch_deg + t * (launch_lo - launch_deg)
                        spin = spin_rpm + t * (spin_lo - spin_rpm)
                        launch_delta = launch - _REF_LAUNCH_6I
                        spin_delta = spin - _REF_SPIN_6I
                    break
            else:
                launch_delta = 18.0 - _REF_LAUNCH_6I
                spin_delta = 6950.0 - _REF_SPIN_6I

    offsets = _FITTING_GOAL_OFFSETS.get(
        (fitting_goal or "").strip() or "stoppingPower",
        _FITTING_GOAL_OFFSETS["stoppingPower"],
    )
    return (launch_delta + offsets["launch_delta"], spin_delta + offsets["spin_delta"])


def _head_launch_spin_score(h: dict, opt_launch: float, opt_spin: float) -> float:
    """
    Score for optimal launch and spin (higher = better).
    opt_launch and opt_spin are the speed-based targets (launchDelta.mid °, spinAdjust.mid rpm).
    """
    launch_delta = h.get("launchDelta") or {}
    spin_adjust = h.get("spinAdjust") or {}
    if isinstance(launch_delta, dict):
        launch_mid = launch_delta.get("mid")
    else:
        launch_mid = None
    if isinstance(spin_adjust, dict):
        spin_mid = spin_adjust.get("mid")
    else:
        spin_mid = None
    try:
        launch_val = float(launch_mid) if launch_mid is not None else 0.0
    except (TypeError, ValueError):
        launch_val = 0.0
    try:
        spin_val = float(spin_mid) if spin_mid is not None else 0.0
    except (TypeError, ValueError):
        spin_val = 0.0
    launch_dist = abs(launch_val - opt_launch)
    spin_dist = abs(spin_val - opt_spin) / 200.0  # scale so ~200 rpm ≈ 1.0
    return -(launch_dist + spin_dist)


def _suggest_different_head(
    current_brand: Optional[str],
    current_model: Optional[str],
    heads_list: Optional[list[dict]] = None,
    club_speed_mph: Optional[float] = None,
    fitting_goal: str = "stoppingPower",
    current_head_category_index: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    """Pick a different head optimized for launch and spin. When current_head_category_index is set,
    only suggests heads in the right direction for the goal (e.g. more spin → same or lower index).
    """
    matrix = heads_list if heads_list is not None else get_iron_head_matrix()
    if not matrix:
        return None
    current_brand = (current_brand or "").strip().lower()
    current_model = (current_model or "").strip().lower()
    opt_launch, opt_spin = _optimal_launch_spin_for_speed(club_speed_mph, fitting_goal)
    # Exclude current head
    others = [
        h for h in matrix
        if (h.get("brand") or "").strip().lower() != current_brand
        or (h.get("model") or "").strip().lower() != current_model
    ]
    if not others:
        return None
    # Use current head category: only suggest heads in the right direction for the goal
    if current_head_category_index is not None:
        goal = (fitting_goal or "").strip() or "stoppingPower"
        if goal == "stoppingPower":
            others = [h for h in others if _category_index_for_goal(h.get("categoryName")) <= current_head_category_index]
        elif goal == "distance":
            others = [h for h in others if _category_index_for_goal(h.get("categoryName")) >= current_head_category_index]
        if not others:
            return None
    # Primary: launch/spin score. Secondary: category by fitting goal (so changing goal changes head when scores tie).
    def sort_key(h: dict) -> tuple:
        ls = _head_launch_spin_score(h, opt_launch, opt_spin)
        cr = _preferred_category_rank(fitting_goal, _category_index_for_goal(h.get("categoryName")))
        # Tie-break by brand+model so we don't always return the first head in the list when scores tie
        return (ls, -cr, (h.get("brand") or "", h.get("model") or ""))
    others_sorted = sorted(others, key=sort_key, reverse=True)
    return others_sorted[0]


def _suggest_different_shaft(
    gamer_tag: str,
    gamer_profile: Optional[dict],
    recommendations: list[dict],
) -> Optional[dict[str, Any]]:
    """Pick a different shaft from profiles, optimized for similar feel (weight/flex) to gamer."""
    profiles = get_shaft_profiles(limit=200)
    if not profiles:
        return None
    # Exclude gamer's shaft: by index (tag) and by profile identity
    gamer_index = None
    try:
        float(gamer_tag)
        gamer_index = int(float(gamer_tag))
    except (TypeError, ValueError):
        pass
    gamer_name = (gamer_profile or {}).get("shaft_name") or ""
    gamer_company = (gamer_profile or {}).get("company") or ""

    gamer_name_lower = (gamer_name or "").strip().lower()
    gamer_company_lower = (gamer_company or "").strip().lower()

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
    if not candidates:
        return None

    def _to_float(v: Any) -> Optional[float]:
        """Parse a numeric value; return None if not a number (e.g. '80 cw')."""
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return float(v)
        try:
            return float(v)
        except (TypeError, ValueError):
            s = str(v).strip()
            # Allow leading number e.g. "80 cw" -> 80
            for i, c in enumerate(s):
                if c not in "0123456789.-":
                    if i > 0:
                        try:
                            return float(s[:i])
                        except ValueError:
                            pass
                    break
            return None

    # Score by similarity to gamer (closer weight/flex = better "optimized" alternative)
    gamer_weight = _to_float((gamer_profile or {}).get("weight"))
    gamer_cpm = _to_float((gamer_profile or {}).get("butt_cpm"))

    def score(p: dict) -> tuple:
        # Prefer similar weight, then similar CPM; avoid same exact profile
        w = _to_float(p.get("weight"))
        cpm = _to_float(p.get("butt_cpm"))
        weight_diff = 999.0
        if gamer_weight is not None and w is not None:
            weight_diff = abs(w - gamer_weight)
        cpm_diff = 999.0
        if gamer_cpm is not None and cpm is not None:
            cpm_diff = abs(cpm - gamer_cpm)
        return (weight_diff, cpm_diff)

    candidates.sort(key=score)
    best = candidates[0]
    return {
        "company": best.get("company"),
        "shaft_name": best.get("shaft_name"),
        "index": best.get("index"),
        "weight": best.get("weight"),
        "flex": best.get("flex"),
    }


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

# Launch/spin scale: assume numeric 0–2 or similar (low/mid/high). Below LO = lower, above HI = higher.
_LAUNCH_SPIN_LO = 0.6
_LAUNCH_SPIN_HI = 1.4

# Flex stiffness order (L < A < R < S < X). Same = 0 penalty, adjacent = 1, etc.
_FLEX_ORDER: dict[str, int] = {"l": 0, "a": 1, "regular": 2, "r": 2, "m": 3, "s": 3, "stiff": 3, "x": 4, "tx": 5}


def _flex_stiffness_order(flex: Any) -> int:
    """Return stiffness order (0–5) for flex. Unknown = 2 (mid)."""
    if flex is None:
        return 2
    s = str(flex).strip().lower()
    if not s:
        return 2
    if s in _FLEX_ORDER:
        return _FLEX_ORDER[s]
    # Try first char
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
    """
    Return a short phrase for shaft launch/spin tendency from profile (launch, spin columns).
    Handles numeric (0–2 scale) or string (Low/Mid/High). Empty if no data.
    """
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
    # Mixed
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

# 6i club speed (mph) -> (min_weight_g, max_weight_g, min_cpm, max_cpm). Shafts in range get best speed-fit score.
# Slower swingers: lighter/softer; faster: heavier/stiffer.
_SPEED_BANDS = [
    (95, 115, 999, 300, 999),   # 95+ mph: heavy, stiff
    (88, 105, 125, 285, 320),   # 88-94
    (80, 95, 115, 270, 305),   # 80-87
    (0, 85, 108, 250, 285),    # < 80
]


def _speed_fit_score(p: dict, club_speed_mph: Optional[float]) -> float:
    """
    Lower = better fit for this swing speed. Uses weight and butt_cpm.
    If no speed, return 0 (neutral). Otherwise return penalty distance from ideal range.
    """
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
    # Now (min_w, max_w, min_cpm, max_cpm) is the preferred range
    penalty = 0.0
    if w is not None:
        if w < min_w:
            penalty += (min_w - w)
        elif w > max_w:
            penalty += (w - max_w)
    if cpm is not None:
        if cpm < min_cpm:
            penalty += 0.5 * (min_cpm - cpm)  # scale CPM so weight dominates
        elif cpm > max_cpm:
            penalty += 0.5 * (cpm - max_cpm)
    return penalty


def _fit_score(
    p: dict,
    gamer_weight: Optional[float],
    gamer_cpm: Optional[float],
    gamer_flex_order: int,
    club_speed_mph: Optional[float],
) -> int:
    """
    Return fit score 0–100. Higher = better fit for weight, CPM, flex, and speed.
    """
    penalty = 0.0
    w = _to_float_safe(p.get("weight"))
    cpm = _to_float_safe(p.get("butt_cpm"))
    flex_order = _flex_stiffness_order(p.get("flex"))
    speed_p = _speed_fit_score(p, club_speed_mph)
    penalty += min(speed_p * 0.5, 30.0)
    if gamer_weight is not None and w is not None:
        wd = abs(w - gamer_weight)
        penalty += min(wd / 5.0, 25.0)
    if gamer_cpm is not None and cpm is not None:
        cd = abs(cpm - gamer_cpm)
        penalty += min(cd / 10.0, 25.0)
    flex_d = abs(flex_order - gamer_flex_order)
    penalty += min(flex_d * 8.0, 25.0)
    score = max(0, min(100, int(100 - penalty)))
    return score


def _shaft_weight_bucket(p: dict, gamer_weight: Optional[float]) -> str:
    """
    Classify shaft by weight vs gamer: close (within ±10g), lighter (below that), heavier (above that).
    Heavier = any shaft heavier than gamer (so we can always get 2); lighter = any lighter.
    """
    w = _to_float_safe(p.get("weight"))
    if w is None:
        return "close"
    if gamer_weight is not None:
        if w >= gamer_weight - SHAFT_CLOSE_WEIGHT_G and w <= gamer_weight + SHAFT_CLOSE_WEIGHT_G:
            return "close"
        if w < gamer_weight:
            return "lighter"
        return "heavier"
    return "close"


def _shaft_blurb_weight(
    p: dict,
    gamer_weight: Optional[float],
    bucket: str,
    club_speed_mph: Optional[float] = None,
) -> str:
    """One-line blurb: weight difference (grams), feel, and expected results. Optional speed line."""
    w = _to_float_safe(p.get("weight"))
    parts = []
    if gamer_weight is not None and w is not None:
        diff_g = round(w - gamer_weight)
        if bucket == "lighter":
            parts.append(f"About {abs(diff_g)}g lighter than your gamer – easier to load, can add a bit of launch and spin.")
        elif bucket == "heavier":
            parts.append(f"About {diff_g}g heavier – firmer feel, may reduce launch and spin a touch and tighten dispersion.")
        else:
            parts.append(f"Within ±{SHAFT_CLOSE_WEIGHT_G}g of your gamer – similar feel and flight, good alternative to try.")
    else:
        if bucket == "lighter":
            parts.append("Lighter option – easier to load, can add a bit of launch and spin.")
        elif bucket == "heavier":
            parts.append("Heavier option – firmer feel, may reduce launch and spin.")
        else:
            parts.append("Similar weight range – balanced alternative.")
    if club_speed_mph is not None:
        try:
            s = int(round(float(club_speed_mph)))
            parts.append(f"Fits your {s} mph 6i swing speed.")
        except (TypeError, ValueError):
            pass
    launch_spin = _launch_spin_tendency(p)
    if launch_spin:
        parts.append(launch_spin)
    return " ".join(parts)


def _flex_matches(p: dict, flex_filter: Optional[str]) -> bool:
    """Return True if shaft flex matches filter. flex_filter e.g. 'R', 'S', 'R,S', 'all'."""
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


def get_shafts_for_head(
    head: Optional[dict],
    recommendations: list[dict],
    gamer_tag: Optional[str] = None,
    club_speed_mph: Optional[float] = None,
    flex_filter: Optional[str] = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """
    Return shaft alternatives by weight vs gamer: 2 close (±10g), 2 lighter, 2 heavier.
    When club_speed_mph is provided, shafts are ordered by speed fit (weight/CPM for that speed) then similarity to gamer.
    Each entry has profile_tendency (close/lighter/heavier), label, and blurb (feel + results).
    Excludes gamer. Default 6 shafts.
    """
    profiles = get_shaft_profiles(limit=200)
    if not profiles:
        return []
    gamer_profile = None
    if gamer_tag and recommendations:
        gamer_rec = _gamer_recommendation(recommendations, gamer_tag)
        if gamer_rec:
            gp = gamer_rec.get("shaft_profile")
            if gp:
                gamer_profile = gp
    gamer_weight = _to_float_safe((gamer_profile or {}).get("weight"))
    gamer_flex = (gamer_profile or {}).get("flex")
    gamer_flex_order = _flex_stiffness_order(gamer_flex)
    gamer_cpm_val = _to_float_safe((gamer_profile or {}).get("butt_cpm"))
    gamer_cpm_for_fit = gamer_cpm_val
    gamer_index = None
    if gamer_tag:
        try:
            gamer_index = int(float(str(gamer_tag).strip()))
        except (TypeError, ValueError):
            pass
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
        return []

    # When no gamer weight, bucket by weight tertiles (light / mid / heavy)
    buckets: dict[str, list[dict]] = {"close": [], "lighter": [], "heavier": []}
    if gamer_weight is None:
        sorted_by_weight = sorted(candidates, key=lambda p: (_to_float_safe(p.get("weight")) is None, _to_float_safe(p.get("weight")) or 0))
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
            b = _shaft_weight_bucket(p, gamer_weight)
            buckets[b].append(p)
        gamer_cpm = gamer_cpm_val

    # Within each bucket: sort by speed fit first, then similarity (weight, CPM, flex)
    def sim_score(p: dict) -> tuple:
        w = _to_float_safe(p.get("weight"))
        cpm = _to_float_safe(p.get("butt_cpm"))
        wd = abs(w - gamer_weight) if (gamer_weight is not None and w is not None) else 0.0
        cd = abs(cpm - gamer_cpm) if (gamer_cpm is not None and cpm is not None) else 0.0
        flex_order = _flex_stiffness_order(p.get("flex"))
        fd = abs(flex_order - gamer_flex_order)
        return (wd, cd, fd)

    def sort_key(p: dict) -> tuple:
        speed_score = _speed_fit_score(p, club_speed_mph)
        return (speed_score, sim_score(p))

    for key in buckets:
        buckets[key].sort(key=sort_key)

    # 2 close, 2 lighter, 2 heavier (total 6)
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

    # Prepend gamer shaft as baseline so user can compare alternatives against it
    if gamer_profile and gamer_rec:
        gamer_tag_parsed = _parse_index_from_tag(gamer_rec.get("tag")) if gamer_rec else None
        gamer_full = next(
            (
                x
                for x in profiles
                if (gamer_tag_parsed is not None and _parse_index_from_tag(x.get("index")) == gamer_tag_parsed)
                or (str(x.get("shaft_name") or "").strip().lower() == str(gamer_profile.get("shaft_name") or "").strip().lower())
            ),
            None,
        )
        gamer_launch_spin = _launch_spin_tendency(gamer_full or gamer_profile) if (gamer_full or gamer_profile) else ""
        out.append({
            "company": gamer_profile.get("company"),
            "shaft_name": gamer_profile.get("shaft_name"),
            "index": gamer_rec.get("tag") if gamer_rec else gamer_tag_parsed,
            "weight": gamer_profile.get("weight"),
            "flex": gamer_profile.get("flex"),
            "profile_tendency": "gamer",
            "profile_tendency_label": "Your current shaft (baseline)",
            "blurb": "Your gamer — baseline to compare alternatives below.",
            "launch_spin_tendency": gamer_launch_spin or None,
            "fit_score": 100,
        })

    for p, bucket in chosen[:limit]:
        blurb = _shaft_blurb_weight(p, gamer_weight, bucket, club_speed_mph)
        launch_spin = _launch_spin_tendency(p)
        fit = _fit_score(p, gamer_weight, gamer_cpm_for_fit, gamer_flex_order, club_speed_mph)
        out.append({
            "company": p.get("company"),
            "shaft_name": p.get("shaft_name"),
            "index": p.get("index"),
            "weight": p.get("weight"),
            "flex": p.get("flex"),
            "profile_tendency": bucket,
            "profile_tendency_label": tendency_labels.get(bucket, bucket),
            "blurb": blurb,
            "launch_spin_tendency": launch_spin or None,
            "fit_score": fit,
        })
    return out


def _build_reasoning_blurb(
    gamer_tag: str,
    gamer_profile: Optional[dict],
    club_speed_mph: Optional[float],
    opt_launch_deg,
    opt_spin_rpm,
    suggested_head: Optional[dict],
    suggested_shaft: Optional[dict],
) -> str:
    """Short reasoning for why this head + shaft combo was chosen. Never raises."""
    bits = []
    try:
        launch_val = float(opt_launch_deg) if opt_launch_deg is not None else None
        spin_val = float(opt_spin_rpm) if opt_spin_rpm is not None else None
    except (TypeError, ValueError):
        launch_val = spin_val = None
    try:
        if club_speed_mph is not None and (launch_val is not None or spin_val is not None):
            launch_str = f"{launch_val}°" if launch_val is not None else "mid"
            spin_str = f"{spin_val:.0f} rpm" if spin_val is not None else "mid"
            bits.append(
                f"Based on your gamer [{gamer_tag}] at {club_speed_mph:.0f} mph, we're targeting "
                f"{launch_str} launch and {spin_str} spin for an optimal 6i window."
            )
        else:
            bits.append(
                f"Based on your gamer [{gamer_tag}], we're targeting mid launch and spin for a balanced 6i."
            )
    except Exception:
        bits.append(f"Based on your gamer [{gamer_tag}], we're targeting optimal launch and spin for your speed.")

    if suggested_head:
        try:
            head_launch = suggested_head.get("launchDelta") if isinstance(suggested_head.get("launchDelta"), dict) else {}
            head_spin = suggested_head.get("spinAdjust") if isinstance(suggested_head.get("spinAdjust"), dict) else {}
            l_mid = head_launch.get("mid") if head_launch else None
            s_mid = head_spin.get("mid") if head_spin else None
            try:
                l_str = f"{float(l_mid):.2f}°" if l_mid is not None else "neutral"
            except (TypeError, ValueError):
                l_str = "neutral"
            try:
                s_str = f"{float(s_mid):.0f} rpm" if s_mid is not None else "neutral"
            except (TypeError, ValueError):
                s_str = "neutral"
            name = (str(suggested_head.get("brand") or "") + " " + str(suggested_head.get("model") or "")).strip()
            cat = str(suggested_head.get("categoryName") or "")
            bits.append(
                f"The {name} head ({cat}) was chosen because its launch and spin profile "
                f"(launch delta {l_str}, spin adjust {s_str}) fits that target best among alternatives."
            )
        except Exception:
            name = (str(suggested_head.get("brand") or "") + " " + str(suggested_head.get("model") or "")).strip()
            bits.append(f"The {name} head was chosen for its launch and spin fit to your target.")

    if suggested_shaft:
        try:
            shaft_name = (str(suggested_shaft.get("company") or "") + " " + str(suggested_shaft.get("shaft_name") or "")).strip()
            bits.append(
                f"Keeping your current shaft ({shaft_name}) for consistency. "
                "Lock in the head above, then choose from the shaft list below to try alternatives."
            )
        except Exception:
            bits.append(
                "Keeping your current shaft. Lock in the head above, then choose from the shaft list below to try alternatives."
            )

    if not bits:
        return "Select a gamer to get a tailored alternative."
    return " ".join(bits)


def _gamer_summary(session: Optional[dict], gamer_tag: str) -> Optional[dict]:
    """Get gamer's summary dict from session summaries (6i data)."""
    if not session or not gamer_tag:
        return None
    for s in session.get("summaries") or []:
        if str(s.get("tag") or "").strip() == str(gamer_tag).strip():
            return s
    return None


def _gamer_club_speed_mph(session: Optional[dict], gamer_tag: str) -> Optional[float]:
    """Get gamer's average club speed (mph) from session summaries. Assumes 6i data."""
    sm = _gamer_summary(session, gamer_tag)
    if sm is None:
        return None
    v = sm.get("avg_club_speed")
    if v is not None:
        try:
            return float(v)
        except (TypeError, ValueError):
            pass
    return None


def get_alternative_recommendation(
    gamer_tag: str,
    recommendations: list[dict],
    iron_head: Optional[dict] = None,
    iron_head_matrix: Optional[list[dict]] = None,
    session: Optional[dict] = None,
    fitting_goal: str = "stoppingPower",
    club_speed_mph_override: Optional[float] = None,
) -> dict[str, Any]:
    """
    Return a single optimized alternative: different head, same shaft (gamer's).
    User locks in the head first, then can choose from suggested shafts below to try alternatives.
    Launch/spin targets are tailored to gamer's club speed and fitting_goal (stoppingPower | distance | balanced).
    """
    out = {
        "suggested_head": None,
        "suggested_shaft": None,
        "reason": "",
        "gamer_tag": gamer_tag,
    }
    gamer_tag = (gamer_tag or "").strip()
    if not gamer_tag:
        out["reason"] = "Select a gamer first (Set as gamer on a recommendation)."
        return out

    fitting_goal = (fitting_goal or "").strip() or "stoppingPower"
    recs = recommendations or []
    gamer_rec = _gamer_recommendation(recs, gamer_tag)
    gamer_profile = (gamer_rec or {}).get("shaft_profile") if gamer_rec else None

    current_brand = None
    current_model = None
    current_head_category_index = None
    if iron_head:
        current_brand = iron_head.get("brand")
        current_model = iron_head.get("model")
        current_head_category_index = _category_index_for_goal(iron_head.get("categoryName"))

    club_speed_mph = _gamer_club_speed_mph(session, gamer_tag)
    if club_speed_mph is None and club_speed_mph_override is not None:
        try:
            club_speed_mph = float(club_speed_mph_override)
        except (TypeError, ValueError):
            pass
    gamer_sum = _gamer_summary(session, gamer_tag)
    opt_launch_delta, opt_spin_delta = _optimal_launch_spin_for_speed(club_speed_mph, fitting_goal)
    opt_for_speed = {
        "club_speed_mph": club_speed_mph,
        "fitting_goal": fitting_goal,
        "target_launch_deg": round(_REF_LAUNCH_6I + opt_launch_delta, 1),
        "target_spin_rpm": round(_REF_SPIN_6I + opt_spin_delta, 0),
        "target_launch_delta_mid_deg": round(opt_launch_delta, 2),
        "target_spin_adjust_mid_rpm": round(opt_spin_delta, 0),
    }
    if gamer_sum:
        for k in ("avg_attack_angle", "avg_dynamic_loft", "avg_spin_loft"):
            v = gamer_sum.get(k)
            if v is not None:
                try:
                    opt_for_speed[k] = round(float(v), 2)
                except (TypeError, ValueError):
                    pass
    out["optimal_for_speed"] = opt_for_speed

    suggested_head = _suggest_different_head(
        current_brand, current_model, iron_head_matrix, club_speed_mph, fitting_goal, current_head_category_index
    )
    # Keep same shaft as gamer; user locks in head first, then chooses from shaft list below
    suggested_shaft = None
    if gamer_profile:
        suggested_shaft = {
            "company": gamer_profile.get("company"),
            "shaft_name": gamer_profile.get("shaft_name"),
            "index": gamer_rec.get("tag") if gamer_rec else None,
            "weight": gamer_profile.get("weight"),
            "flex": gamer_profile.get("flex"),
        }
        if suggested_shaft.get("index") is None and gamer_tag is not None:
            try:
                suggested_shaft["index"] = int(float(str(gamer_tag).strip()))
            except (TypeError, ValueError):
                pass

    out["suggested_head"] = suggested_head
    out["suggested_shaft"] = suggested_shaft

    parts = []
    if suggested_head:
        head_label = f"{suggested_head.get('brand', '')} {suggested_head.get('model', '')}".strip()
        cat = suggested_head.get("categoryName") or ""
        parts.append(f"Head: {head_label}" + (f" ({cat})" if cat else ""))
    else:
        parts.append("Head: (add iron head matrix for suggestions)")

    if suggested_shaft:
        shaft_label = suggested_shaft.get("shaft_name") or ""
        if suggested_shaft.get("company"):
            shaft_label = f"{suggested_shaft['company']} — {shaft_label}".strip()
        idx = suggested_shaft.get("index")
        parts.append(f"Shaft: {shaft_label}" + (f" [{idx}]" if idx is not None else ""))
    else:
        parts.append("Shaft: (add shaft profile Excel for suggestions)")

    if parts:
        out["reason"] = "Optimized alternative based on your gamer: " + " · ".join(parts) + "."
    else:
        out["reason"] = "Select a gamer and ensure head matrix and shaft profiles are loaded."

    try:
        opt = out.get("optimal_for_speed") or {}
        out["reasoning"] = _build_reasoning_blurb(
            gamer_tag=gamer_tag,
            gamer_profile=gamer_profile,
            club_speed_mph=club_speed_mph,
            opt_launch_deg=opt.get("target_launch_deg"),
            opt_spin_rpm=opt.get("target_spin_rpm"),
            suggested_head=suggested_head,
            suggested_shaft=suggested_shaft,
        )
    except Exception:
        out["reasoning"] = out["reason"]

    return out
