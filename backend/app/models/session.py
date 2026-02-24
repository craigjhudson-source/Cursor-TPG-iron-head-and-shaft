"""Session = one import (file) of launch monitor data."""

from enum import Enum
from pydantic import BaseModel, Field
from typing import List, Dict, Optional

from .shot import NormalizedShot, ShotSummary


class SessionSource(str, Enum):
    TRACKMAN = "trackman"
    FORESIGHT = "foresight"
    MANUAL = "manual"


class Session(BaseModel):
    """Parsed session: list of normalized shots and optional per-tag summaries."""

    source: SessionSource
    shots: List[NormalizedShot] = Field(default_factory=list)
    summaries: List[ShotSummary] = Field(default_factory=list)
    # Column index -> name for extra display columns (e.g. from inspect file columns)
    column_labels: Optional[Dict[int, str]] = None
    # Order of extra column indices for baseline table (matches order user selected in Inspect)
    column_order: Optional[List[int]] = None

    def tags(self) -> list[str]:
        return list({s.tag for s in self.shots})
