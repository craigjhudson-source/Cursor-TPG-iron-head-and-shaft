# Tour Proven Club Fitter

Elite-level golf club fitting web app. Uses **TrackMan** or **Foresight** launch monitor data to drive data-backed fitting recommendations.

## Features

- **Dual data source**: Import sessions from TrackMan (CSV/Excel) or Foresight (CSV)
- **Normalized shot model**: Both sources map to a common format for one scoring engine
- **Web-based**: Upload files, view sessions, and get ranked recommendations in the browser
- **Explainable logic**: Recommendations reference your goals and compare to baseline (e.g. gamer)

## Stack

- **Backend**: Python 3.11+, FastAPI, Pydantic, pandas
- **Frontend**: React, Vite, Tailwind CSS

## Setup

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API: http://localhost:8000  
Docs: http://localhost:8000/docs

### Frontend

```bash
cd frontend
npm install
npm run dev
```

App: http://localhost:5173

## Data import

- **TrackMan**: CSV or Excel. Use the **Tags** column as the club/shaft identifier (required).
- **Foresight**: CSV export from GCQuad/GC3. Column names are mapped to the same internal metrics (club speed, ball speed, launch, spin, carry, etc.).

### Shaft brand & model in recommendations

To show shaft **brand and model** (instead of only the tag number) in Ranked recommendations, add the fit2score-style shaft profile Excel:

1. Copy `Shaft profiles, fit2score.xlsx` into `backend/app/data/` (or name it `shaft_profiles_fit2score.xlsx`).
2. Use the sheet **Iron shafts** with columns **Index** (numeric, matches your Tags), **Company**, and **Shaft Name**.

Tags that match the **Index** column will resolve to “Company — Shaft name” in the UI.

## Project layout

```
backend/
  app/
    main.py           # FastAPI app
    models/           # Pydantic models (shot, session, recommendation)
    ingest/           # TrackMan + Foresight parsers → normalized shots
    fitting/          # Scoring and recommendation logic
  sample_trackman.csv # Example file for testing
frontend/
  src/
    App.jsx
    components/      # UploadZone, Results
```

## Quick test

1. Start backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload`
2. Start frontend: `cd frontend && npm install && npm run dev`
3. Open http://localhost:5173 and upload `backend/sample_trackman.csv`
