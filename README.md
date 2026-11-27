# VOXPROOF

**Voice-first verbal agreement documentation for India** — turning everyday spoken service agreements into structured, reviewable, persistent records.

Built for **Scaler × Wispr Flow | India Runs on Voice** under the theme **Everyday Access for All**.

---

## 1. Project Overview

VOXPROOF helps everyday workers, tradespeople, and customers capture spoken agreements quickly. Instead of relying on memory or informal verbal promises, users speak naturally (or type), review extracted terms together, verify payment math and missing information, and save a confirmed record.

## 2. Problem Statement

Across India, millions of daily service and freelance agreements (electrical repairs, plumbing, painting, carpentry, local contracting) happen verbally. Important details—total price, advance paid, remaining balance, completion deadline, and who supplies materials—are frequently forgotten or misunderstood, causing avoidable disputes.

## 3. Features

- **Voice-First Capture:** Browser `SpeechRecognition` / `webkitSpeechRecognition` microphone dictation with live listening indicator and manual transcript editing fallback.
- **Read-Aloud Verification:** Browser `speechSynthesis` reads the structured agreement aloud so both parties hear identical terms before confirming.
- **Deterministic Term Extraction (`POST /agreements/extract`):** Extracts work description, total price, currency (`INR`, `USD`, `EUR`, `GBP`), advance amount, remaining balance, completion deadline, payment terms, and party responsibilities—including spoken English number phrases (e.g., *"two thousand five hundred rupees"*).
- **Consistency & Missing-Term Checks:** Detects missing fields, vague/ambiguous wording, conflicting totals, invalid calendar dates, `advance > price`, and mismatched `advance + remaining != price`.
- **Three-Step Guided Workflow:** **1. Speak** → **2. Review** → **3. Confirm** (no agreement is saved silently without explicit review).
- **Persistent Agreement History:** Full SQLite CRUD (`POST`, `GET` list, `GET` by ID, `PATCH`, `DELETE` with confirmation) and reopenable detail view.
- **Public Demo Safety Isolation:** Optional `VOXPROOF_DEMO_MODE=true` isolates visitor-created agreements per `X-Workspace-Id` session and marks synthetic demo samples read-only.

## 4. Core User Workflow

1. **Speak (Step 01):** Tap the microphone button (permission is requested only on tap) and describe the agreement, or type/load a synthetic sample.
2. **Review (Step 02):** Inspect extracted fields, warnings, and missing information; edit any field directly.
3. **Confirm (Step 03):** Open the final review modal, optionally read the summary aloud, and click **I confirm and save** to persist to SQLite.

## 5. Architecture

```text
┌─────────────────────────────┐         HTTP / JSON          ┌──────────────────────────────┐
│   React + TypeScript SPA    │  ─────────────────────────▶  │      FastAPI Backend         │
│   (Vite / Nginx, Web Speech │    X-Workspace-Id header     │  Deterministic NLP + Rules   │
│    API + SpeechSynthesis)   │  ◀─────────────────────────  │  Validation + Rate Limiter   │
└─────────────────────────────┘                              └──────────────┬───────────────┘
                                                                            │ SQLite (sqlite3)
                                                                            ▼
                                                             ┌──────────────────────────────┐
                                                             │  voxproof.db (Persistent)    │
                                                             └──────────────────────────────┘
```

## 6. Technology Stack

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, Uvicorn, SQLite3
- **Frontend:** React 19, TypeScript, Vite 8, Lucide Icons, Web Speech API (`SpeechRecognition` & `speechSynthesis`)
- **Testing & Quality:** Python `unittest` (12 automated backend tests), `oxlint`, `tsc -b`
- **Containerization & Hosting Config:** Docker (`backend/Dockerfile`, `frontend/Dockerfile`), `docker-compose.yml`, `render.yaml`

## 7. Supported Languages & Actual Limitations

The voice selector supports 7 browser speech recognition locales:
- English (`en-IN`), Hindi (`hi-IN`), Telugu (`te-IN`), Tamil (`ta-IN`), Kannada (`kn-IN`), Bengali (`bn-IN`), Marathi (`mr-IN`).

**Actual Limitation:** Browser speech recognition accuracy depends on Chrome/Edge and the user's microphone. Automatic term extraction currently parses **English phrasing reliably**; when non-English script is detected, VOXPROOF surfaces a clear notice and leaves unknown fields editable for manual review rather than guessing.

## 8. Local Installation & Startup

### Backend Setup
```bash
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### Frontend Setup
```bash
cd frontend
npm install
```

### Start Backend (`http://127.0.0.1:8000`)
```bash
cd backend
./venv/bin/uvicorn main:app --reload
```
- Swagger UI: `http://127.0.0.1:8000/docs`

### Start Frontend (`http://localhost:5173`)
```bash
cd frontend
npm run dev
```

## 9. Docker Installation (Compatible Compose Setup)

No secret API keys are required. From the repository root:

```bash
docker compose up --build
```

- Frontend (Nginx): `http://localhost:3000`
- Backend API: `http://localhost:8000` (`/api/*` is also proxied via Nginx on port `3000`)
- Persistent SQLite volume: `voxproof_data` mounted at `/app/data`

*(Note: This is a standard compatible Docker Compose configuration created for the project rather than an external competition-provided template.)*

## 10. Running Tests & Checks

### Backend Tests
```bash
./backend/venv/bin/python -m unittest discover -s backend -p "test_*.py" -v
```

### Frontend Lint & Production Build
```bash
cd frontend
npm run lint
npm run build
```

## 11. Environment Variables

See [`.env.example`](.env.example). All variables have safe local defaults and **zero secret API keys are required**:

| Variable | Default | Purpose |
|---|---|---|
| `VOXPROOF_DB_PATH` | `backend/voxproof.db` | SQLite file path |
| `VOXPROOF_DEMO_MODE` | `false` | Enables read-only synthetic demo sample + `X-Workspace-Id` visitor isolation |
| `VOXPROOF_CORS_ORIGINS` | `localhost:5173,127.0.0.1:5173,...` | Comma-separated allowed CORS origins |
| `VOXPROOF_RATE_LIMIT_PER_MIN` | `120` | Per-IP rate limit on extraction/create endpoints |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Backend base URL used by the frontend (`/api` in Docker) |

## 12. Deployment

A Render Blueprint configuration is included in [`render.yaml`](render.yaml) with:
- Persistent disk mounted at `/var/data` (`VOXPROOF_DB_PATH=/var/data/voxproof.db`)
- `VOXPROOF_DEMO_MODE=true` so public visitors cannot inspect, edit, or delete other visitors' agreements
- Health check on `/health`

## 13. Known Limitations

- VOXPROOF documents agreed terms as user-entered/extracted records; **it does not guarantee legal enforceability or constitute a legally signed contract**.
- Live voice dictation relies on Chrome/Edge Web Speech API; unsupported browsers fall back to manual transcript entry.
- Deterministic extraction supports English phrasing and spoken English numbers; non-English scripts require manual field review.
- Single-node SQLite storage is intended for prototype/single-instance deployments rather than multi-node horizontal scaling.
