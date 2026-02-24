"""
Scoring engine: rank clubs/shafts by efficiency, consistency, and flight.
Explainable, no black-box logic.
"""

from typing import List, Optional

from app.models import Recommendation, RankedRecommendation
from app.models.shot import ShotSummary


def _efficiency_score(s: ShotSummary) -> float:
    """Ball speed per unit club speed (smash proxy). Higher = better."""
    if s.avg_club_speed and s.avg_club_speed > 0 and s.avg_ball_speed is not None:
        return s.avg_ball_speed / s.avg_club_speed
    if s.avg_smash is not None:
        return s.avg_smash
    return 0.0


def _consistency_score(s: ShotSummary) -> float:
    """Inverse of carry std dev (lower spread = higher score)."""
    if s.std_carry is not None and s.std_carry > 0:
        return 100.0 / (1.0 + s.std_carry)
    return 50.0


def _hold_greens_score(s: ShotSummary) -> float:
    """Descent + spin combo: steeper descent and enough spin = hold greens."""
    score = 50.0
    if s.avg_descent is not None:
        # Steeper (e.g. 45–55°) is better for holding
        if 40 <= s.avg_descent <= 60:
            score += 10
        elif 35 <= s.avg_descent < 40 or 60 < s.avg_descent <= 65:
            score += 5
    if s.avg_spin is not None and s.avg_spin >= 5000:
        score += 10
    return min(100.0, score)


def _total_score(s: ShotSummary) -> float:
    """Weighted composite: efficiency 40%, consistency 35%, hold greens 25%."""
    eff = _efficiency_score(s) * 100  # scale to ~0–100
    if eff > 100:
        eff = 100.0
    return 0.40 * eff + 0.35 * _consistency_score(s) + 0.25 * _hold_greens_score(s)


def _explain(s: ShotSummary, rank: int, baseline: Optional[ShotSummary]) -> tuple[str, str]:
    """Plain-English explanation and vs-baseline comparison."""
    parts = []
    if s.avg_ball_speed is not None and s.avg_smash is not None:
        parts.append(f"Ball speed {s.avg_ball_speed:.0f} mph, smash {s.avg_smash:.2f}")
    if s.avg_carry is not None:
        parts.append(f"avg carry {s.avg_carry:.0f} yd")
    if s.std_carry is not None and s.count >= 3:
        parts.append(f"tight spread (std {s.std_carry:.1f} yd)")
    explanation = ". ".join(parts) if parts else f"Based on {s.count} shots."

    vs_baseline = ""
    if baseline and baseline.tag != s.tag:
        vs = []
        if s.avg_carry is not None and baseline.avg_carry is not None:
            diff = s.avg_carry - baseline.avg_carry
            vs.append(f"Carry {diff:+.0f} yd vs {baseline.tag}")
        if s.avg_smash is not None and baseline.avg_smash is not None:
            vs.append(f"Smash {s.avg_smash - baseline.avg_smash:+.2f}")
        vs_baseline = " | ".join(vs) if vs else f"Compared to {baseline.tag}"

    return explanation, vs_baseline


def rank_summaries(
    summaries: List[ShotSummary],
    session_source: str,
    baseline_tag: Optional[str] = None,
) -> RankedRecommendation:
    """
    Rank each tag by efficiency, consistency, and hold greens.
    Returns ordered list with confidence and explanations.
    """
    if not summaries:
        return RankedRecommendation(session_source=session_source, recommendations=[])

    baseline = next((s for s in summaries if s.tag == baseline_tag), None)
    scored = [(_total_score(s), s) for s in summaries]
    scored.sort(key=lambda x: -x[0])
    max_score = scored[0][0] if scored else 1.0

    recommendations = []
    for rank, (score, s) in enumerate(scored, start=1):
        confidence = score / max_score if max_score > 0 else 0.0
        if confidence > 1.0:
            confidence = 1.0
        expl, vs = _explain(s, rank, baseline)
        recommendations.append(
            Recommendation(
                tag=s.tag,
                rank=rank,
                confidence=round(confidence, 2),
                explanation=expl,
                vs_baseline=vs,
            )
        )

    return RankedRecommendation(
        session_source=session_source,
        recommendations=recommendations,
        baseline_tag=baseline_tag,
    )
