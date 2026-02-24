"""Tour Proven Club Fitter — FastAPI app."""

import logging
from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional, List

logger = logging.getLogger(__name__)

from app.ingest import ingest_file, IngestResult, build_summaries
from app.fitting import rank_summaries
from app.fitting.shaft_optimiser import get_ranked_shafts
from app.fitting.alternative import get_alternative_recommendation
from app.models import Session, RankedRecommendation, NormalizedShot
from app.models.session import SessionSource
from app.data.shaft_profiles import get_shaft_profiles, find_shaft_by_name, get_shaft_by_index
from app.data.iron_heads import get_iron_head_matrix
from app.data import sheet_data
# Mat typically reads 300–500 rpm lower than real turf; we add this so numbers are turf-equivalent.
MAT_SPIN_OFFSET_RPM = 400

app = FastAPI(
    title="Tour Proven Club Fitter",
    description="Elite-level fitting using TrackMan or Foresight data",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",  # any dev port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
def unhandled_exception_handler(request, exc: Exception):
    """Log full traceback and return 500 with a clear message so we can debug."""
    logger.exception("Internal server error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)},
    )


@app.get("/")
def root():
    return {"app": "Tour Proven Club Fitter", "docs": "/docs"}


@app.get("/api/health")
def health():
    """Check backend and Active Shafts CSV load. Returns ok, shaft_count, and error if any."""
    try:
        from app.data.shaft_profiles import get_shaft_profiles
        profiles = get_shaft_profiles(limit=5)
        return {"ok": True, "shaft_count": len(profiles), "message": "Backend and shaft list OK"}
    except Exception as e:
        logger.exception("Health check failed: %s", e)
        return JSONResponse(
            status_code=200,
            content={"ok": False, "error": str(e), "shaft_count": 0},
        )




@app.get("/api/shaft-profiles")
def list_shaft_profiles(
    company: Optional[str] = None,
    name: Optional[str] = None,
    limit: int = 500,
):
    """
    Return shaft profiles from Active Shafts CSV (active Iron only).
    Optional: company=, name= (substring in shaft name), limit=.
    Set ACTIVE_SHAFTS_CSV_URL to override the default published sheet URL.
    """
    try:
        return get_shaft_profiles(company=company, name_contains=name, limit=limit)
    except Exception as e:
        logger.exception("list_shaft_profiles failed: %s", e)
        return []


@app.get("/api/heads")
def list_iron_heads():
    """
    Return iron head matrix (brand, model, categoryName, etc.).
    Loaded from IRON_HEADS_CSV_URL (default: your published Google Sheet) or iron_head_matrix.json / frontend fallback.
    """
    try:
        return get_iron_head_matrix()
    except Exception as e:
        logger.exception("list_iron_heads failed: %s", e)
        return []


@app.get("/api/head-logic")
def list_head_logic():
    """
    Return head logic table from sheet data (when SHEET_DATA_URL is set).
    Rows have Category, Club Speed, Launch Angle, Spin Rate, Move UP if…, Move DOWN if…, etc.
    """
    try:
        return sheet_data.get_head_logic()
    except Exception as e:
        logger.exception("head_logic failed: %s", e)
        return []


class ManualShotInput(BaseModel):
    """One manually entered shot; tag required, rest optional."""

    tag: str = Field(..., min_length=1, description="Club/shaft ID (e.g. Gamer, Shaft A)")
    club_speed: Optional[float] = None
    ball_speed: Optional[float] = None
    smash: Optional[float] = None
    launch_angle: Optional[float] = None
    spin_rate: Optional[float] = None
    peak_height: Optional[float] = None
    descent_angle: Optional[float] = None
    carry: Optional[float] = None
    dispersion_left_right: Optional[float] = None


class ManualInputRequest(BaseModel):
    shots: List[ManualShotInput] = Field(..., min_length=1)
    hitting_surface: Optional[str] = Field(None, description="mat | turf; mat adds +400 rpm to spin (turf-equivalent)")


class ShaftsRequest(BaseModel):
    """Request body for ranked shafts (head-agnostic)."""
    recommendations: List[dict] = Field(default_factory=list, description="Current ranked recommendations (with tag, shaft_profile)")
    gamer_tag: Optional[str] = Field(None, description="Tag of gamer to rank shafts by similarity")
    club_speed_mph: Optional[float] = Field(None, description="6i club speed (mph); used to prioritize shafts that fit swing speed")
    flex_filter: Optional[str] = Field(None, description="Filter by flex: R, S, X, or R,S for multiple; 'all' for no filter")
    limit: Optional[int] = Field(6, ge=1, le=20, description="Max number of shafts (default 6: 2 close, 2 lighter, 2 heavier)")
    include_gamer: Optional[bool] = Field(True, description="Include gamer as first item in the list")
    session: Optional[dict] = Field(None, description="Session with summaries; used for gamer avg launch/spin to match shaft tendency")


class AlternativeRequest(BaseModel):
    """Request body for head alternative recommendation."""
    gamer_tag: str = Field(..., description="Tag of gamer shaft (from ranked recommendations) or manual label")
    recommendations: List[dict] = Field(default_factory=list, description="Current ranked recommendations (with tag, shaft_profile)")
    iron_head: Optional[dict] = Field(None, description="Currently selected head (brand, model, categoryName) for session")
    session: Optional[dict] = Field(None, description="Session with summaries for club speed / launch-spin targets")
    fitting_goal: Optional[str] = Field("stoppingPower", description="stoppingPower | distance | balanced")
    club_speed_mph: Optional[float] = Field(None, description="Override 6i club speed when gamer is manual / not in session")


def _normalize_surface(value: Optional[str]) -> str:
    """Return 'mat' or 'turf'."""
    if not value or not str(value).strip():
        return "turf"
    return "mat" if str(value).strip().lower() == "mat" else "turf"


def _apply_mat_spin_offset(session: Session, hitting_surface: Optional[str]) -> None:
    """If hitting_surface is 'mat', add MAT_SPIN_OFFSET_RPM to each shot's spin_rate (in-place)."""
    if _normalize_surface(hitting_surface) != "mat":
        return
    for s in session.shots:
        if s.spin_rate is not None:
            s.spin_rate += MAT_SPIN_OFFSET_RPM


def _response_session(session: Session, ranked: RankedRecommendation):
    return {
        "session": session.model_dump(),
        "recommendations": ranked.model_dump(),
    }


def _apply_tag_labels(data: dict, tag_labels: dict) -> None:
    """Replace tag values with display labels in the response dict (in-place)."""
    if not tag_labels:
        return
    # Normalize keys to str (tags from Excel can be int or str)
    labels = {str(k): str(v) for k, v in tag_labels.items()}

    def replace_tag(tag_val):
        if tag_val is None:
            return None
        key = str(tag_val).strip()
        return labels.get(key, tag_val)

    session = data.get("session") or {}
    for shot in session.get("shots") or []:
        if "tag" in shot:
            shot["tag"] = replace_tag(shot["tag"]) or shot["tag"]
    for summary in session.get("summaries") or []:
        if "tag" in summary:
            summary["tag"] = replace_tag(summary["tag"]) or summary["tag"]

    rec = data.get("recommendations") or {}
    if rec.get("baseline_tag") is not None:
        rec["baseline_tag"] = replace_tag(rec["baseline_tag"]) or rec["baseline_tag"]
    for r in rec.get("recommendations") or []:
        if "tag" in r:
            r["tag"] = replace_tag(r["tag"]) or r["tag"]


def _apply_shaft_index_labels(data: dict) -> None:
    """
    Replace numeric tags with Shaft Name from Active Shafts where Index matches.
    E.g. tag 25 -> shaft name from row with Index 25 in the CSV.
    """
    def replace_tag(tag_val):
        if tag_val is None:
            return None
        s = str(tag_val).strip()
        profile = get_shaft_by_index(s)
        if profile and profile.get("shaft_name"):
            return profile["shaft_name"]
        return tag_val

    session = data.get("session") or {}
    for shot in session.get("shots") or []:
        if "tag" in shot:
            shot["tag"] = replace_tag(shot["tag"]) or shot["tag"]
    for summary in session.get("summaries") or []:
        if "tag" in summary:
            summary["tag"] = replace_tag(summary["tag"]) or summary["tag"]

    rec = data.get("recommendations") or {}
    if rec.get("baseline_tag") is not None:
        rec["baseline_tag"] = replace_tag(rec["baseline_tag"]) or rec["baseline_tag"]
    # Keep recommendation tags as index (do not replace with shaft name) so UI can show "Name [index]"


def _enrich_with_shaft_profiles(data: dict) -> None:
    """Attach shaft profile specs to each recommendation when found by index or name (in-place)."""
    for r in (data.get("recommendations") or {}).get("recommendations") or []:
        tag = (r.get("tag") or "").strip()
        if not tag:
            continue
        # Resolve by index first (e.g. 907 or "907, +200"), then by name
        profile = get_shaft_by_index(tag)
        if not profile:
            profile = find_shaft_by_name(tag)
        if profile:
            r["shaft_profile"] = {
                "shaft_name": profile.get("shaft_name"),
                "company": profile.get("company"),
                "weight": profile.get("weight"),
                "flex": profile.get("flex"),
                "butt_cpm": profile.get("butt_cpm"),
                "ei_stiffness": profile.get("ei_stiffness"),
                "torque_2at1": profile.get("torque_2at1"),
                "material": profile.get("material"),
                "raw_weight": profile.get("raw_weight"),
            }


@app.post("/api/manual")
def manual_input(body: ManualInputRequest):
    """
    Submit shot data manually (no file). Same scoring as upload.
    Include at least one shot; use the same tag for each club/shaft across multiple shots.
    """
    shots = [
        NormalizedShot(
            source=SessionSource.MANUAL.value,
            tag=s.tag,
            club_speed=s.club_speed,
            ball_speed=s.ball_speed,
            smash=s.smash,
            launch_angle=s.launch_angle,
            spin_rate=s.spin_rate,
            peak_height=s.peak_height,
            descent_angle=s.descent_angle,
            carry=s.carry,
            dispersion_left_right=s.dispersion_left_right,
        )
        for s in body.shots
    ]
    session = Session(source=SessionSource.MANUAL, shots=shots)
    _apply_mat_spin_offset(session, body.hitting_surface)
    session = build_summaries(session)
    ranked = rank_summaries(
        session.summaries,
        session_source=session.source.value,
        baseline_tag=session.tags()[0] if session.tags() else None,
    )
    out = _response_session(session, ranked)
    out["session"]["hitting_surface"] = _normalize_surface(body.hitting_surface)
    try:
        _apply_shaft_index_labels(out)
        _enrich_with_shaft_profiles(out)
    except Exception as e:
        logger.warning("Shaft profile enrichment failed (continuing without): %s", e)
        out.setdefault("warnings", []).append(f"Shaft names could not be loaded: {e}")
    return out


@app.post("/api/shafts")
def _gamer_summary_from_session(session: Optional[dict], gamer_tag: Optional[str]) -> Optional[dict]:
    """Get the summary dict for gamer_tag from session.summaries (for launch/spin matching)."""
    if not session or not gamer_tag:
        return None
    from app.data.shaft_profiles import _parse_index_from_tag
    gamer_idx = _parse_index_from_tag(gamer_tag)
    for s in session.get("summaries") or []:
        tag = s.get("tag")
        if gamer_idx is not None:
            rec_idx = _parse_index_from_tag(tag)
            if rec_idx is not None and rec_idx == gamer_idx:
                return s
        if str(tag or "").strip() == str(gamer_tag).strip():
            return s
    return None


def shafts(body: ShaftsRequest):
    """
    Return shaft profiles ranked by speed fit and similarity to gamer.
    Head-agnostic: works with any head or no head.
    """
    try:
        gamer_summary = _gamer_summary_from_session(body.session, body.gamer_tag) if body.session else None
        shafts_list = get_ranked_shafts(
            recommendations=body.recommendations,
            gamer_tag=body.gamer_tag,
            club_speed_mph=body.club_speed_mph,
            flex_filter=body.flex_filter,
            limit=body.limit or 6,
            include_gamer=body.include_gamer if body.include_gamer is not None else True,
            gamer_summary=gamer_summary,
        )
        return {"shafts": shafts_list}
    except Exception as e:
        return {"shafts": [], "error": str(e)}


@app.post("/api/alternative")
def alternative(body: AlternativeRequest):
    """
    Return a head recommendation: suggested different head for your gamer shaft,
    based on club speed and fitting goal (stoppingPower | distance | balanced).
    """
    try:
        result = get_alternative_recommendation(
            gamer_tag=body.gamer_tag,
            recommendations=body.recommendations,
            iron_head=body.iron_head,
            iron_head_matrix=get_iron_head_matrix(),
            session=body.session,
            fitting_goal=body.fitting_goal or "stoppingPower",
            club_speed_mph_override=body.club_speed_mph,
        )
        return result
    except Exception as e:
        logger.exception("Alternative recommendation failed: %s", e)
        return {
            "suggested_head": None,
            "suggested_shaft": None,
            "reason": "Could not compute recommendation.",
            "reasoning": str(e),
            "gamer_tag": body.gamer_tag,
        }


@app.post("/api/inspect-columns")
def inspect_columns(file: UploadFile = File(...)):
    """
    Inspect column names in an uploaded TrackMan CSV/Excel. Returns column names and the first data row.
    For Excel, auto-detects the header row so column names match what ingest will use.
    """
    import pandas as pd
    from io import BytesIO
    from app.ingest.trackman import _find_excel_header_row
    content = file.file.read()
    filename = file.filename or "upload"
    name_lower = filename.lower()
    is_excel = name_lower.endswith(".xlsx") or name_lower.endswith(".xls")
    try:
        if is_excel:
            from app.ingest.trackman import _excel_has_unnamed_columns, _find_excel_header_row
            header_row = _find_excel_header_row(content, None)
            df = pd.read_excel(BytesIO(content), header=header_row)
            if _excel_has_unnamed_columns(df):
                for try_header in range(1, 6):
                    df = pd.read_excel(BytesIO(content), header=try_header)
                    if not _excel_has_unnamed_columns(df):
                        break
            df = df.dropna(how="all").reset_index(drop=True)
        else:
            df = pd.read_csv(BytesIO(content))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read file: {e}")
    columns = [{"index": i, "name": str(c)} for i, c in enumerate(df.columns)]
    first_row = None
    if len(df) > 0:
        first_row = {}
        for k, v in df.iloc[0].items():
            if v is None or (isinstance(v, float) and pd.isna(v)):
                first_row[str(k)] = None
            elif isinstance(v, (int, float)):
                first_row[str(k)] = float(v) if isinstance(v, float) else int(v)
            else:
                first_row[str(k)] = str(v)
    return {"columns": columns, "first_row": first_row, "row_count": len(df)}


@app.post("/api/upload")
def upload(
    file: UploadFile = File(...),
    tags_column: Optional[str] = Form(None),
    tag_labels: Optional[str] = Form(None),
    hitting_surface: Optional[str] = Form(None),
    baseline_column_indices: Optional[str] = Form(None),
):
    """
    Upload TrackMan (CSV/Excel) or Foresight (CSV). Returns parsed session and ranked recommendations.
    Use the Tags column (TrackMan) or Club column (Foresight) as shaft/club ID.
    Optional tags_column: Excel column letter for Tags (e.g. "BG") when Tags are not in a named column.
    Optional tag_labels: JSON object mapping tag values to display names.
    Optional hitting_surface: "mat" | "turf". If "mat", +400 rpm is added to spin (turf-equivalent).
    Optional baseline_column_indices: Comma-separated column indices (e.g. "29,6,5") for baseline table extra columns, in display order.
    """
    import json as _json
    content = file.file.read()
    filename = file.filename or "upload.csv"
    tags_column_letter = tags_column.strip() if tags_column else None
    baseline_indices: Optional[List[int]] = None
    if baseline_column_indices and baseline_column_indices.strip():
        try:
            baseline_indices = [int(x.strip()) for x in baseline_column_indices.split(",") if x.strip()]
        except ValueError:
            pass
    result: IngestResult = ingest_file(
        file_content=content,
        filename=filename,
        tags_column_letter=tags_column_letter,
        baseline_column_indices=baseline_indices,
    )

    if result.error:
        raise HTTPException(status_code=400, detail=result.error)
    if not result.session or not result.session.shots:
        raise HTTPException(status_code=400, detail="No valid shots found; check Tags/club column and numeric columns.")

    session = result.session
    _apply_mat_spin_offset(session, hitting_surface)
    session = build_summaries(session)
    ranked = rank_summaries(
        session.summaries,
        session_source=session.source.value,
        baseline_tag=session.tags()[0] if session.tags() else None,
    )
    out = _response_session(session, ranked)
    out["session"]["hitting_surface"] = _normalize_surface(hitting_surface)
    if tag_labels:
        try:
            tag_labels_map = _json.loads(tag_labels)
            if isinstance(tag_labels_map, dict):
                _apply_tag_labels(out, tag_labels_map)
        except (_json.JSONDecodeError, Exception):
            pass
    try:
        _apply_shaft_index_labels(out)
        _enrich_with_shaft_profiles(out)
    except Exception as e:
        logger.warning("Shaft profile enrichment failed (continuing without): %s", e)
        out.setdefault("warnings", []).append(f"Shaft names could not be loaded: {e}")
    return out
