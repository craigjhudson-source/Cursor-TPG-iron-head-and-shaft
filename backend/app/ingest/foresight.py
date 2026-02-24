"""Foresight (GCQuad/GC3) CSV ingest. Maps to same normalized shot model."""

from io import BytesIO
import pandas as pd

from app.models import NormalizedShot, Session, SessionSource


# Foresight CSV column variants (GCQuad/GC3 export)
COL_MAP = {
    "tag": ["club", "shaft", "tag", "tags", "club name", "name", "identifier"],
    "club_speed": ["club speed", "club speed (mph)", "chs", "club speed mph"],
    "ball_speed": ["ball speed", "ball speed (mph)", "ball speed mph"],
    "smash": ["smash", "smash factor", "smash factor"],
    "launch_angle": ["launch angle", "launch", "launch angle (deg)", "vertical launch"],
    "spin_rate": ["spin rate", "spin", "back spin", "spin rate (rpm)", "backspin"],
    "peak_height": ["peak height", "height", "apex height", "peak height (ft)"],
    "descent_angle": ["descent angle", "descent", "land angle", "descent angle (deg)"],
    "carry": ["carry", "carry (yds)", "carry (yards)", "total distance", "distance"],
    "dispersion": ["dispersion", "l/r", "left/right", "side", "offline"],
    "attack_angle": ["attack angle", "aoa", "angle of attack"],
    "dynamic_loft": ["dynamic loft"],
    "spin_loft": ["spin loft"],
    "low_point": ["low point", "low point height"],
}


def _find_col(df: pd.DataFrame, keys: list[str]) -> str | None:
    lower = {c.strip().lower(): c for c in df.columns}
    for k in keys:
        if k in lower:
            return lower[k]
    return None


def _safe_float(val) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def ingest_foresight(content: bytes) -> Session:
    """
    Parse Foresight CSV into normalized shots.
    Uses Club/Tag column as shaft ID; if missing, uses row index as fallback label (not ideal but allows single-club sessions).
    """
    df = pd.read_csv(BytesIO(content))
    tag_col = _find_col(df, COL_MAP["tag"])
    if tag_col is None:
        # No tag column: use a single default so all shots group together
        tag_col = "__default__"
        use_default_tag = True
    else:
        use_default_tag = False

    shots = []
    for i, row in df.iterrows():
        if use_default_tag:
            tag = "Session"
        else:
            tag_val = row.get(tag_col)
            if pd.isna(tag_val) or str(tag_val).strip() == "":
                continue
            tag = str(tag_val).strip()

        def get(name: str):
            col = _find_col(df, COL_MAP.get(name, [])) if name != "tag" else tag_col
            if col is None or (name == "tag" and use_default_tag):
                return None
            return _safe_float(row.get(col)) if name != "tag" else None

        shots.append(
            NormalizedShot(
                source=SessionSource.FORESIGHT.value,
                tag=tag,
                club_speed=get("club_speed"),
                ball_speed=get("ball_speed"),
                smash=get("smash"),
                launch_angle=get("launch_angle"),
                spin_rate=get("spin_rate"),
                peak_height=get("peak_height"),
                descent_angle=get("descent_angle"),
                carry=get("carry"),
                dispersion_left_right=get("dispersion"),
                attack_angle=get("attack_angle"),
                dynamic_loft=get("dynamic_loft"),
                spin_loft=get("spin_loft"),
                low_point=get("low_point"),
            )
        )

    return Session(source=SessionSource.FORESIGHT, shots=shots)
