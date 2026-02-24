"""Normalized shot model — same shape for TrackMan and Foresight."""

from pydantic import BaseModel, Field
from typing import Optional, Dict


class NormalizedShot(BaseModel):
    """One shot from any launch monitor; all fields optional for flexibility."""

    source: str = Field(description="trackman | foresight")
    tag: str = Field(description="Club/shaft ID from Tags column or equivalent")
    club_speed: Optional[float] = None
    ball_speed: Optional[float] = None
    smash: Optional[float] = None
    launch_angle: Optional[float] = None
    spin_rate: Optional[float] = None
    peak_height: Optional[float] = None
    descent_angle: Optional[float] = None
    carry: Optional[float] = None
    dispersion_left_right: Optional[float] = None  # negative = left, positive = right
    # Additional TrackMan columns for accuracy
    attack_angle: Optional[float] = None  # AoA, degrees (negative = down)
    dynamic_loft: Optional[float] = None  # degrees
    spin_loft: Optional[float] = None    # degrees
    low_point: Optional[float] = None    # inches behind ball; negative = forward
    # Raw values from specific file columns (index -> value) for display in baseline table
    extra_by_index: Optional[Dict[int, Optional[float]]] = None

    class Config:
        frozen = False
        extra = "ignore"


class ShotSummary(BaseModel):
    """Per-tag (club/shaft) aggregate for scoring."""

    tag: str
    count: int
    avg_club_speed: Optional[float] = None
    avg_ball_speed: Optional[float] = None
    avg_smash: Optional[float] = None
    avg_launch: Optional[float] = None
    avg_spin: Optional[float] = None
    avg_peak_height: Optional[float] = None
    avg_descent: Optional[float] = None
    avg_carry: Optional[float] = None
    std_carry: Optional[float] = None
    std_dispersion: Optional[float] = None
    # From additional TrackMan columns
    avg_attack_angle: Optional[float] = None   # AoA, degrees
    avg_dynamic_loft: Optional[float] = None
    avg_spin_loft: Optional[float] = None
