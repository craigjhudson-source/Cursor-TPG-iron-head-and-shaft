"""TrackMan CSV/Excel ingest. Tags column = canonical club/shaft ID."""

from io import BytesIO
import pandas as pd

from app.models import NormalizedShot, Session, SessionSource


def _excel_col_letter_to_index(letter: str) -> int:
    """Convert Excel column letter(s) to 0-based index. A=0, Z=25, AA=26, BG=58."""
    letter = (letter or "").strip().upper()
    if not letter:
        raise ValueError("Column letter cannot be empty")
    n = 0
    for c in letter:
        if not "A" <= c <= "Z":
            raise ValueError(f"Invalid column letter: {letter}")
        n = n * 26 + (ord(c) - ord("A") + 1)
    return n - 1


# Column indices to include in each shot for baseline table display (inspect file columns order)
DISPLAY_COLUMN_INDICES = [29, 6, 5, 19, 16, 17, 12, 36, 31]

# Common TrackMan column name variants (case-insensitive match)
# TrackMan Normalized export and other formats
COL_MAP = {
    "tags": ["tags", "tag", "club", "shaft", "bg"],
    "club_speed": [
        "club speed", "club speed (mph)", "club speed(mph)", "club speed mph",
        "chs", "club speed", "club speed mph",
    ],
    "ball_speed": [
        "ball speed", "ball speed (mph)", "ball speed(mph)", "ball speed mph",
        "ball speed", "ball speed mph", "bs",
    ],
    "smash": ["smash", "smash factor", "smash factor"],
    "launch_angle": [
        "launch angle", "launch", "launch angle (deg)", "launch (deg)",
        "launch angle", "launch angle °", "vertical launch",
    ],
    "spin_rate": [
        "spin rate", "spin", "spin rate (rpm)", "spin (rpm)", "back spin",
        "spin rate", "spin rpm", "backspin",
    ],
    "peak_height": ["peak height", "height", "peak height (ft)", "apex height", "peak height"],
    "descent_angle": [
        "descent angle", "descent", "descent angle (deg)", "land angle",
        "descent angle", "land angle",
        "carry flat - land. angle", "landing angle (sim)",  # TrackMan Normalized
    ],
    "carry": [
        "carry", "carry (yds)", "carry (yards)", "carry yards", "distance",
        "carry", "carry yd", "carry yards",
        "carry flat - length", "carry (sim)",  # TrackMan Normalized
    ],
    "dispersion": ["dispersion", "l/r", "dispersion (yds)", "left/right", "side", "offline"],
    # Additional columns for accuracy (TrackMan exports these)
    "attack_angle": [
        "attack angle", "attack angle (deg)", "attack angle °", "aoa", "angle of attack",
        "attack angle", "angle of attack (deg)",
    ],
    "dynamic_loft": [
        "dynamic loft", "dynamic loft (deg)", "dynamic loft °", "dynamic loft",
    ],
    "spin_loft": [
        "spin loft", "spin loft (deg)", "spin loft °", "spin loft",
    ],
    "low_point": [
        "low point", "low point (in)", "low point (in.)", "low point in",
        "low point height", "low point height (in)",
    ],
}


def _find_col(df: pd.DataFrame, keys: list[str]) -> str | None:
    """Return first column name that matches any of the given keys (lowercase)."""
    lower = {c.strip().lower(): c for c in df.columns}
    for k in keys:
        if k in lower:
            return lower[k]
    return None


def _find_col_contains(df: pd.DataFrame, *substrings: str) -> str | None:
    """Return first column whose name (lowercase) contains any of the substrings."""
    for col in df.columns:
        c = (col or "").strip().lower()
        for sub in substrings:
            if sub and sub.lower() in c:
                return col
    return None


def _safe_float(val) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _find_excel_header_row(content: bytes, tags_col_index: int | None) -> int:
    """
    Excel has 'Unnamed: 0' when the first row isn't the header. Find the first row that
    looks like a header (contains Tags and metric-like names). Returns 0-based row index.
    TrackMan Normalized often has an empty row 0 then headers in row 1.
    """
    df_raw = pd.read_excel(BytesIO(content), header=None)
    if df_raw.empty or len(df_raw.columns) == 0:
        return 0
    header_tokens = {"tags", "tag", "club", "ball", "speed", "smash", "launch", "spin", "carry", "descent"}
    max_scan = min(15, len(df_raw))
    for row_idx in range(max_scan):
        row = df_raw.iloc[row_idx]
        cells = " ".join(
            str(v).strip().lower()
            for v in row
            if v is not None and not (isinstance(v, float) and pd.isna(v))
        )
        if not cells or cells.strip() in ("", "nan"):
            continue
        found = sum(1 for t in header_tokens if t in cells)
        if found < 2:
            continue
        if tags_col_index is not None and tags_col_index < len(row):
            cell = row.iloc[tags_col_index]
            if cell is not None and not (isinstance(cell, float) and pd.isna(cell)):
                s = str(cell).strip().lower()
                if s in ("tags", "tag", "club", "shaft") or (not s.isdigit() and len(s) < 30):
                    return row_idx
        if found >= 3:
            return row_idx
    return 0


def _excel_has_unnamed_columns(df: pd.DataFrame) -> bool:
    """True if all columns look like pandas default 'Unnamed: N'."""
    if len(df.columns) == 0:
        return True
    return all(str(c).startswith("Unnamed:") for c in df.columns)


def ingest_trackman(
    content: bytes,
    is_excel: bool = False,
    tags_column_letter: str | None = None,
    baseline_column_indices: list[int] | None = None,
) -> Session:
    """
    Parse TrackMan CSV or Excel into normalized shots.
    Uses Tags column as shaft/club ID; never infer from row order.
    If tags_column_letter is set (e.g. "BG"), use that Excel column for Tags when no Tags-named column exists.
    If baseline_column_indices is set, use that ordered list for extra_by_index/column_labels; else DISPLAY_COLUMN_INDICES.
    """
    if is_excel:
        tags_col_index = _excel_col_letter_to_index(tags_column_letter) if tags_column_letter else None
        header_row = _find_excel_header_row(content, tags_col_index)
        df = pd.read_excel(BytesIO(content), header=header_row)
        if _excel_has_unnamed_columns(df):
            for try_header in range(1, 6):
                df = pd.read_excel(BytesIO(content), header=try_header)
                if not _excel_has_unnamed_columns(df):
                    break
        df = df.dropna(how="all").reset_index(drop=True)
    else:
        df = pd.read_csv(BytesIO(content))

    tag_col = _find_col(df, COL_MAP["tags"])
    if tag_col is None and tags_column_letter and is_excel:
        idx = _excel_col_letter_to_index(tags_column_letter)
        if idx < len(df.columns):
            tag_col = df.columns[idx]
        else:
            raise ValueError(
                f"Column {tags_column_letter.upper()} is column number {idx + 1}, but this file has only {len(df.columns)} columns. "
                "Check the column letter in your Excel file (e.g. look at the column header for shaft tags)."
            )
    if tag_col is None:
        if is_excel:
            raise ValueError(
                "No Tags column found. In 'TrackMan options', enter the Excel column letter for shaft tags (e.g. BG) in the 'Tags column' field and try again."
            )
        raise ValueError(
            "TrackMan file must have a 'Tags' (or Tag/Club) column for shaft ID. "
            "For Excel files, enter the column letter (e.g. BG) in the TrackMan options."
        )

    # Fallback: if standard names don't match, try column names containing key phrases
    _col_cache = {}

    def get(name: str):
        if name not in _col_cache:
            _col_cache[name] = _find_col(df, COL_MAP.get(name, []))
            if _col_cache[name] is None and name in (
                "club_speed", "ball_speed", "smash", "launch_angle", "spin_rate",
                "carry", "descent_angle", "attack_angle", "dynamic_loft", "spin_loft", "low_point",
            ):
                fallback_map = {
                    "club_speed": ("club speed", "chs"),
                    "ball_speed": ("ball speed",),
                    "smash": ("smash",),
                    "launch_angle": ("launch angle", "launch °"),
                    "spin_rate": ("spin rate", "spin rpm", "backspin"),
                    "carry": ("carry", "carry yd"),
                    "descent_angle": ("descent", "land angle"),
                    "attack_angle": ("attack angle", "aoa", "angle of attack"),
                    "dynamic_loft": ("dynamic loft",),
                    "spin_loft": ("spin loft",),
                    "low_point": ("low point",),
                }
                fallback = _find_col_contains(df, *fallback_map.get(name, ())) if name in fallback_map else None
                if fallback and fallback not in [_col_cache.get(n) for n in _col_cache]:
                    _col_cache[name] = fallback
        col = _col_cache[name]
        if col is None:
            return None
        return _safe_float(row.get(col))

    shots = []
    for _, row in df.iterrows():
        tag_val = row.get(tag_col)
        if pd.isna(tag_val) or str(tag_val).strip() == "":
            continue
        tag = str(tag_val).strip()
        # Skip header row (column title "Tags" read as first row)
        if tag.lower() == "tags":
            continue

        extra_by_index = {}
        for idx in (baseline_column_indices if baseline_column_indices is not None else DISPLAY_COLUMN_INDICES):
            if idx < len(df.columns):
                val = _safe_float(row.get(df.columns[idx]))
                extra_by_index[idx] = val

        shots.append(
            NormalizedShot(
                source=SessionSource.TRACKMAN.value,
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
                extra_by_index=extra_by_index if extra_by_index else None,
            )
        )

    if not shots:
        raise ValueError(
            "No shot rows found. If the first row is a header, it will now be skipped. "
            "Check that column BG (or your Tags column) contains shaft IDs and that metric columns have standard names."
        )

    # If we found no metric columns, tell the user what columns the file has so we can add mapping
    metric_keys = ("club_speed", "ball_speed", "smash", "launch_angle", "spin_rate", "carry", "descent_angle")
    if all(_col_cache.get(k) is None for k in metric_keys):
        cols_list = [f"{i}: {repr(c)}" for i, c in enumerate(df.columns)]
        cols_preview = "; ".join(cols_list[:40])
        if len(cols_list) > 40:
            cols_preview += f"; ... and {len(cols_list) - 40} more"
        raise ValueError(
            "No metric columns (Club speed, Ball speed, Smash, Launch, Spin, Carry, Descent) were found in this file. "
            "Your file's column names (index: name): " + cols_preview + ". "
            "Use the 'Inspect file columns' option when uploading to see the full list, or share these names to add support."
        )

    column_labels = {}
    used_indices = baseline_column_indices if baseline_column_indices is not None else DISPLAY_COLUMN_INDICES
    for i in used_indices:
        if i < len(df.columns):
            column_labels[i] = str(df.columns[i])
    column_order = list(used_indices) if column_labels else None
    return Session(
        source=SessionSource.TRACKMAN,
        shots=shots,
        column_labels=column_labels or None,
        column_order=column_order,
    )
