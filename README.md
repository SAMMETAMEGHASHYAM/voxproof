# VOXPROOF

**Voice-first verbal agreement documentation for everyday India** — built for **Scaler × Wispr Flow | India Runs on Voice (Round 2)**.

---

## 1. Project Title and Overview

**VOXPROOF** turns spoken verbal service agreements into structured, editable, reviewable, and persistent records. Instead of relying on memory after an informal conversation, both parties can speak or type what they agreed upon, verify extracted terms and payment math, listen to a read-aloud summary, and save a confirmed record.

## 2. Problem Statement

Across India, millions of daily service agreements (electricians, plumbers, painters, carpenters, tailors, local freelancers) happen verbally. Key terms—total agreed price, advance paid, remaining balance, completion deadline, and responsibility for materials—are frequently forgotten or remembered differently, leading to disputes.

## 3. Solution

VOXPROOF provides a fast, zero-key, voice-first three-step workflow (**Speak → Review → Confirm**) backed by deterministic extraction, payment consistency checks, spoken number/date normalization, and persistent SQLite storage.

## 4. Target Users

- **Homeowners & Residents** hiring local tradespeople and service providers.
- **Independent Workers, Technicians & Micro-Vendors** who want clear scope, deadline, and payment expectations before starting work.

## 5. Main Features

- **Browser Voice Dictation (`SpeechRecognition` / `webkitSpeechRecognition`)** activated only when the user taps the microphone, with live listening indicator and typed-input fallback.
- **Read-Aloud Verification (`speechSynthesis`)** so both parties hear the confirmed terms before saving.
- **Spoken & Numeric Amount Extraction:** Handles `₹`, `Rs`, `INR`, `rupees`, `15 000`, `15,000`, `1,50,000`, `15000`, `15 thousand`, `fifteen thousand`, and `seven thousand`.
- **Natural & Spoken Deadline Extraction:** Handles `fifteenth of December 2026`, `15th of December 2026`, `15 December 2026`, `December 15, 2026`, `15/12/2026`, weekdays, and relative deadlines without inventing missing dates.
- **Payment & Date Consistency Validation:** Flags `advance > price`, negative amounts, `advance + remaining != price`, ambiguous wording, and invalid calendar dates (e.g., `31/02/2026`).
- **Full Agreement Lifecycle:** Create, extract, review, edit, confirm, list, inspect, update (`PATCH`), and delete (`DELETE` with confirmation).

## 6. Voice-First Workflow

1. **Speak (Step 01):** Select speech locale, tap the microphone button, and describe the agreement naturally (or edit/type in the transcript box).
2. **Review (Step 02):** Inspect extracted fields, missing-field alerts, and payment warnings; edit any field directly.
3. **Confirm (Step 03):** Open Final Review, optionally tap **Read agreement aloud**, and click **I confirm and save** to store the record and reset the form cleanly.

## 7. Technology Stack

- **Frontend:** React 19, TypeScript, Vite 8, Lucide React, Web Speech API (`SpeechRecognition`, `speechSynthesis`)
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, Uvicorn
- **Database:** SQLite (`sqlite3`)
- **Container & Cloud Config:** Docker, Nginx (`/api/` reverse proxy), Docker Compose, Render Blueprint (`render.yaml`)

## 8. Architecture Overview

```text
┌────────────────────────────────────┐      HTTP / JSON (/api/*)       ┌──────────────────────────────────┐
│     React + TypeScript SPA         │ ─────────────────────────────▶  │         FastAPI Backend          │
│ (Web Speech API + Read-Aloud TTS)  │       X-Demo-Token header       │  Extraction + Consistency Rules  │
└────────────────────────────────────┘ ◀─────────────────────────────  └────────────────┬─────────────────┘
                                                                                        │ sqlite3
                                                                                        ▼
                                                                       ┌──────────────────────────────────┐
                                                                       │   voxproof.db (Persistent Disk)  │
                                                                       └──────────────────────────────────┘
```

All API routes are exposed both at root (`/health`, `/agreements/...`) for local development and under `/api/*` for single-origin Docker/Render deployments.

## 9. Installation Instructions for macOS

Prerequisites: **Python 3.12+** and **Node.js 20+** (with `npm`).

```bash
git clone https://github.com/SAMMETAMEGHASHYAM/voxproof.git
cd voxproof
```

## 10. Backend Setup

```bash
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/uvicorn main:app --reload
```

- Backend URL: `http://127.0.0.1:8000`
- Swagger API Docs: `http://127.0.0.1:8000/docs`

## 11. Frontend Setup

In a separate terminal:

```bash
cd frontend
npm install
npm run dev
```

- Frontend URL: `http://localhost:5173` (or `http://127.0.0.1:5173`)

### Running Tests & Quality Checks

```bash
# Backend automated test suite (16 tests)
./backend/venv/bin/python -m unittest discover -s backend -p "test_*.py" -v

# Frontend lint & production build
cd frontend
npm run lint
npm run build
```

## 12. Environment Variables

See [`.env.example`](.env.example). Zero secret API keys are required to start VOXPROOF:

| Variable | Default | Description |
|---|---|---|
| `VOXPROOF_DB_PATH` | `backend/voxproof.db` | SQLite database file path |
| `VOXPROOF_DEMO_MODE` | `false` | Enables synthetic demo sample + signed `X-Demo-Token` isolation |
| `VOXPROOF_SERVE_FRONTEND` | `false` | Serves `frontend/dist` from FastAPI on the same origin |
| `VOXPROOF_SESSION_SECRET` | Random startup secret | HMAC key for signing public demo tokens (`generateValue: true` on Render) |
| `VOXPROOF_CORS_ORIGINS` | Local dev origins | Comma-separated allowed CORS origins |
| `VOXPROOF_RATE_LIMIT_PER_MIN` | `120` | Per-IP sliding-window limit for extraction/save endpoints |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Backend API base URL (`/api` for unified Render/Docker builds) |

## 13. API Documentation

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`. Key endpoints (also mounted at `/api/*`):

- `GET /health` — Service health & `demo_mode` status
- `POST /demo/session` — Issues a cryptographically signed `X-Demo-Token` for public demo sessions
- `POST /agreements/extract` — Extracts structured agreement fields, currency, payment math, warnings, and missing fields
- `POST /agreements` — Validates consistency and persists a confirmed/draft agreement
- `GET /agreements` — Lists agreements visible to the current session/workspace
- `GET /agreements/{id}` — Retrieves an individual agreement
- `PATCH /agreements/{id}` — Updates editable agreement fields with recalculation & validation
- `DELETE /agreements/{id}` — Deletes an agreement

## 14. Database Configuration

- Uses local SQLite (`backend/voxproof.db`) with automatic additive schema migrations (`PRAGMA table_info` + `ALTER TABLE` for new columns, preserving existing records).
- Local `.db` files are ignored by `.gitignore` so private agreements are never committed.

## 15. Deployment Instructions

### Option A: Render Free Plan Blueprint (`render.yaml` — ₹0/month)
1. Push this repository to GitHub (no secret keys or paid add-ons required).
2. In Render, choose **New → Blueprint** and select `SAMMETAMEGHASHYAM/voxproof`.
3. `render.yaml` deploys **one unified Free Web Service (`plan: free`, `runtime: docker`)** using the root [`Dockerfile`](Dockerfile), building `frontend/dist` with `VITE_API_BASE_URL=/api`, serving both React UI and FastAPI `/api/*` from the same HTTPS URL, enabling `VOXPROOF_DEMO_MODE=true`, generating `VOXPROOF_SESSION_SECRET`, and storing temporary SQLite data at `/tmp/voxproof.db` (auto-recreated cleanly on container restart).

### Option B: Docker Compose
```bash
docker compose up --build
```
- Serves Nginx + React at `http://localhost:3000` with `/api/*` proxied to FastAPI (`http://localhost:8000`) and persistent volume `voxproof_data`. *(Standard compatible Compose configuration; Docker is required on the host.)*

## 16. Demo Instructions

Try speaking or pasting this synthetic sample into Step 01:

> *"I am hiring an electrician to repair the wiring in my kitchen. The agreed price is fifteen thousand rupees. The project must be completed by the fifteenth of December 2026. I will pay seven thousand advance and eight thousand remaining after completion. The electrician will provide the required materials."*

## 17. Limitations

- **English Extraction Focus:** The voice selector supports 7 Indian browser locales (`en-IN`, `hi-IN`, `te-IN`, `ta-IN`, `kn-IN`, `bn-IN`, `mr-IN`) for browser speech dictation, while deterministic backend extraction supports **English phrasing** reliably. Non-English transcripts trigger an explicit notice for manual field entry.
- **Browser Compatibility:** Web Speech API (`SpeechRecognition`) requires Google Chrome or Microsoft Edge; other browsers use manual transcript entry.
- **Legal Disclaimer:** VOXPROOF records user-reviewed agreement details for clarity and **does not guarantee legal enforceability**.

## 18. Privacy and Security Considerations

- In public deployments (`VOXPROOF_DEMO_MODE=true`), raw `X-Workspace-Id` headers are never trusted; session access requires a server-issued HMAC-SHA256 signed `X-Demo-Token` (`POST /demo/session`), preventing visitors from spoofing IDs or reading other users' records.
- Synthetic demo samples (`is_demo = 1`) are read-only (`403` on edit/delete).
- Includes per-IP rate limiting, strict CORS allowlists, parameterized SQLite queries, and HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).

## 19. License

Licensed under the [MIT License](LICENSE).

## 20. Demo & Pitch Materials

- **Public Repository:** `https://github.com/SAMMETAMEGHASHYAM/voxproof`
- **Pitch Deck PDF:** [`submission/VOXPROOF_Pitch_Deck.pdf`](submission/VOXPROOF_Pitch_Deck.pdf)
- **YouTube Demo Script & Checklist:** [`submission/YOUTUBE_DEMO_SCRIPT.md`](submission/YOUTUBE_DEMO_SCRIPT.md)
- **Live Demo URL:** *Pending deployment authorization (see [`render.yaml`](render.yaml))*
- **Demo Video Link:** *Pending final screen recording upload (max 3:00)*
