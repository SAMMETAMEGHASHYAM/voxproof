# VOXPROOF — Architecture & Deployment Summary

## System Architecture

- **Frontend (`frontend/`):** React 19 + TypeScript + Vite 8 SPA using the Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`) for voice dictation and `speechSynthesis` for read-aloud confirmation. Communicates with FastAPI via `frontend/src/api.ts`, sending a per-browser `X-Workspace-Id` header for session workspace isolation.
- **Backend (`backend/main.py`):** FastAPI service exposing:
  - `GET /`, `GET /health`
  - `POST /agreements/extract` — Deterministic regex + spoken-English-number parser with payment consistency, invalid calendar date, ambiguity, and non-English script detection.
  - `POST /agreements`, `GET /agreements`, `GET /agreements/{id}`, `PATCH /agreements/{id}`, `DELETE /agreements/{id}` — SQLite persistence with additive schema migrations, rate limiting, security headers, and `VOXPROOF_DEMO_MODE` isolation.
- **Database:** SQLite (`voxproof.db` locally; `/app/data/voxproof.db` in Docker; `/var/data/voxproof.db` in Render Blueprint).

## Public Deployment Safety Model

When `VOXPROOF_DEMO_MODE=true`:
- A read-only synthetic demo sample (`is_demo = 1`) is seeded automatically.
- Anonymous visitors without a valid `X-Workspace-Id` header can read only synthetic demo records (`403` on writes).
- Visitors with a browser-generated `X-Workspace-Id` can create, view, edit, and delete **only their own workspace records** and cannot access or delete other visitors' agreements or the read-only demo sample.

## Deployment Configurations Provided

- **Docker Compose:** `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `.dockerignore`
- **Render Blueprint:** `render.yaml` (backend web service with 1 GB persistent disk + static frontend site)
