"""Unified ingest: detect source and parse to normalized session."""

from pathlib import Path
from io import BytesIO
from collections import defaultdict
import statistics

import pandas as pd
from pydantic import BaseModel

from app.models import NormalizedShot, Session, SessionSource
from app.models.shot import ShotSummary
from app.ingest.trackman import ingest_trackman
from app.ingest.foresight import ingest_foresight


class IngestResult(BaseModel):
    """Result of ingest_file: session + optional error."""

    session: Session | None = None
    error: str | None = None


def build_summaries(session: Session) -> Session:
    """Compute per-tag ShotSummary from shots."""
    by_tag: dict[str, list[NormalizedShot]] = defaultdict(list)
    for s in session.shots:
        by_tag[s.tag].append(s)

    def avg(vals: list[float]) -> float | None:
        if not vals:
            return None
        return sum(vals) / len(vals)

    def stdev(vals: list[float]) -> float | None:
        if len(vals) < 2:
            return None
        return statistics.stdev(vals)

    summaries = []
    for tag, shots in by_tag.items():
        carries = [s.carry for s in shots if s.carry is not None]
        dispersions = [s.dispersion_left_right for s in shots if s.dispersion_left_right is not None]
        aoa_vals = [s.attack_angle for s in shots if getattr(s, "attack_angle", None) is not None]
        dyn_loft_vals = [s.dynamic_loft for s in shots if getattr(s, "dynamic_loft", None) is not None]
        spin_loft_vals = [s.spin_loft for s in shots if getattr(s, "spin_loft", None) is not None]
        summaries.append(
            ShotSummary(
                tag=tag,
                count=len(shots),
                avg_club_speed=avg([s.club_speed for s in shots if s.club_speed is not None]) or None,
                avg_ball_speed=avg([s.ball_speed for s in shots if s.ball_speed is not None]) or None,
                avg_smash=avg([s.smash for s in shots if s.smash is not None]) or None,
                avg_launch=avg([s.launch_angle for s in shots if s.launch_angle is not None]) or None,
                avg_spin=avg([s.spin_rate for s in shots if s.spin_rate is not None]) or None,
                avg_peak_height=avg([s.peak_height for s in shots if s.peak_height is not None]) or None,
                avg_descent=avg([s.descent_angle for s in shots if s.descent_angle is not None]) or None,
                avg_carry=avg(carries) if carries else None,
                std_carry=stdev(carries) if carries else None,
                std_dispersion=stdev(dispersions) if dispersions else None,
                avg_attack_angle=avg(aoa_vals) if aoa_vals else None,
                avg_dynamic_loft=avg(dyn_loft_vals) if dyn_loft_vals else None,
                avg_spin_loft=avg(spin_loft_vals) if spin_loft_vals else None,
            )
        )
    session.summaries = summaries
    return session


def ingest_file(
    file_path: Path | None = None,
    file_content: bytes | None = None,
    filename: str = "",
    tags_column_letter: str | None = None,
    baseline_column_indices: list[int] | None = None,
) -> IngestResult:
    """
    Detect TrackMan vs Foresight by filename/extension and content, then parse.
    Supports .csv and .xlsx (TrackMan). Foresight typically CSV.
    If tags_column_letter is set (e.g. "BG"), use that Excel column for Tags when parsing TrackMan.
    """
    try:
        if file_path is not None:
            content = file_path.read_bytes()
            name = file_path.name
        elif file_content is not None:
            content = file_content
            name = filename or "upload.csv"
        else:
            return IngestResult(error="Provide file_path or file_content")

        name_lower = name.lower()
        is_excel = name_lower.endswith(".xlsx") or name_lower.endswith(".xls")

        if is_excel:
            session = ingest_trackman(content, is_excel=True, tags_column_letter=tags_column_letter, baseline_column_indices=baseline_column_indices)
        else:
            df = pd.read_csv(BytesIO(content), nrows=5)
            cols = [c.lower().strip() for c in df.columns]
            if "tags" in cols:
                session = ingest_trackman(content, is_excel=False, tags_column_letter=tags_column_letter, baseline_column_indices=baseline_column_indices)
            else:
                session = ingest_foresight(content)

        session = build_summaries(session)
        return IngestResult(session=session)
    except Exception as e:
        return IngestResult(error=str(e))
