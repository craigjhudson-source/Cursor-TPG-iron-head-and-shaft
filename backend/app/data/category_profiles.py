"""
Category-level launch/spin profiles. Heads without launchDelta/spinAdjust get these from their category.
All values are relative to Cat 2 (Players Distance) as the control (0, 0).
Order: 0 = Blade (most spin) → 4 = Game Improvement (least spin). Matches Head Logic Table.
"""

from __future__ import annotations

import re
from typing import Any, Optional

# One profile per category index. Cat 2 (Players Distance) = control; all others are deltas vs that.
CATEGORY_PROFILES: list[dict[str, Any]] = [
    {  # 0: Blade
        "launchDelta": {"low": 0.5, "mid": 0.8, "high": 1.0},
        "spinAdjust": {"low": 500, "mid": 700, "high": 900},
    },
    {  # 1: Players Control
        "launchDelta": {"low": 0.2, "mid": 0.4, "high": 0.5},
        "spinAdjust": {"low": 200, "mid": 350, "high": 500},
    },
    {  # 2: Players Distance (control — baseline 0)
        "launchDelta": {"low": -0.2, "mid": 0.0, "high": 0.2},
        "spinAdjust": {"low": -150, "mid": 0, "high": 150},
    },
    {  # 3: Speed / Distance
        "launchDelta": {"low": -0.3, "mid": -0.6, "high": -0.9},
        "spinAdjust": {"low": -300, "mid": -450, "high": -650},
    },
    {  # 4: Game Improvement
        "launchDelta": {"low": -0.4, "mid": -0.7, "high": -1.0},
        "spinAdjust": {"low": -350, "mid": -550, "high": -800},
    },
]


def get_category_index(category_name: Optional[str]) -> Optional[int]:
    """Return 0–4 for Blade → Game Improvement, or None if unknown. Supports text names or numeric 1-5 (1=Blade, 5=Game Improvement)."""
    if not category_name:
        return None
    cat = (category_name or "").strip().lower()
    # Numeric 1-5: 1 = index 0 (Blade), 5 = index 4 (Game Improvement)
    m = re.search(r"(?<![0-9])([1-5])(?![0-9])", cat)
    if m:
        try:
            n = int(m.group())
            return min(4, max(0, n - 1))
        except (ValueError, TypeError):
            pass
    # Text: match in order (same as alternative._category_index_for_goal)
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
    return None


def _match_category_index(category_name: Optional[str]) -> Optional[int]:
    """Same as get_category_index; used for enrichment."""
    return get_category_index(category_name)


def enrich_heads_with_category_profiles(heads: list[dict[str, Any]]) -> None:
    """Mutate each head in place: if launchDelta or spinAdjust is missing, set from its category profile."""
    for h in heads:
        if not isinstance(h, dict):
            continue
        has_launch = isinstance(h.get("launchDelta"), dict) and "mid" in (h.get("launchDelta") or {})
        has_spin = isinstance(h.get("spinAdjust"), dict) and "mid" in (h.get("spinAdjust") or {})
        if has_launch and has_spin:
            continue
        idx = _match_category_index(h.get("categoryName"))
        if idx is None or idx < 0 or idx >= len(CATEGORY_PROFILES):
            continue
        profile = CATEGORY_PROFILES[idx]
        if not has_launch and profile.get("launchDelta"):
            h["launchDelta"] = dict(profile["launchDelta"])
        if not has_spin and profile.get("spinAdjust"):
            h["spinAdjust"] = dict(profile["spinAdjust"])
