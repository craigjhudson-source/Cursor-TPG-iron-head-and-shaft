"""Fitting recommendation output."""

from pydantic import BaseModel, Field
from typing import List


class Recommendation(BaseModel):
    """Single shaft/club recommendation with explanation."""

    tag: str
    rank: int
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(description="Plain-English reason for this recommendation")
    vs_baseline: str = Field(default="", description="Comparison to gamer/baseline if applicable")


class RankedRecommendation(BaseModel):
    """Full fitting result: ranked list and metadata."""

    session_source: str
    recommendations: List[Recommendation]
    baseline_tag: str | None = None
