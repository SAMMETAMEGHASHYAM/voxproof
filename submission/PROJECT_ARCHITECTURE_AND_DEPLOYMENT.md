# VOXPROOF — Architecture & Deployment Summary

## System Architecture

- **Frontend (`frontend/`):** React 19 + TypeScript + Vite 8 SPA using browser `SpeechRecognition` / `webkitSpeechRecognition` for dictation and `speechSynthesis` for read-aloud review. Communicates via `frontend/src/api.ts` using `/api/*` (or direct root routes locally) with server-issued HMAC-signed `X-Demo-Token` headers.
- **Backend (`backend/main.py`):** FastAPI service exposing both root routes (`/health`, `/agreements/...`) and `/api/*` routes for single-origin deployments. Supports optional `VOXPROOF_SERVE_FRONTEND=true` to serve the compiled React bundle from the same origin.
- **Database:** SQLite (`voxproof.db` locally; `/app/data/voxproof.db` in Docker; `/var/data/voxproof.db` in Render Blueprint).

## Public Demo Safety Model

When `VOXPROOF_DEMO_MODE=true`:
- A read-only synthetic demo sample (`is_demo = 1`) is seeded automatically.
- Client-chosen `X-Workspace-Id` headers are never trusted for access control.
- Sessions require a cryptographically signed `X-Demo-Token` issued by `POST /demo/session` (verified via HMAC-SHA256 with `hmac.compare_digest`).
- Private/default records (`workspace_id = 'default'`) are completely inaccessible (`404`), and synthetic demo records are read-only (`403` on edit/delete).

## Deployment Configurations Provided

- **Render Blueprint:** `render.yaml` (unified single-URL HTTPS Web Service serving React SPA + `/api/*`, `VOXPROOF_DEMO_MODE=true`, `VOXPROOF_SERVE_FRONTEND=true`, `VOXPROOF_SESSION_SECRET` auto-generated, and `/var/data` SQLite disk)
- **Docker Compose:** `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `.dockerignore`
