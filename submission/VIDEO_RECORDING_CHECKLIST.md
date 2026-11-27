# VOXPROOF — Video Recording & Upload Checklist

1. **Start Services Locally**
   - Backend: `cd backend && ./venv/bin/uvicorn main:app --reload` (verify `http://127.0.0.1:8000/health`)
   - Frontend: `cd frontend && npm run dev` (verify `http://localhost:5173`)
2. **Use Google Chrome or Microsoft Edge**
   - Web Speech API (`SpeechRecognition`) requires Chrome or Edge with a working microphone.
   - Open `http://localhost:5173` in a clean browser window (zoom 100%, no sensitive tabs visible).
3. **Pre-Flight Audio & Mic Check**
   - Record a 5-second test clip to verify clear voice audio and no echo.
   - Ensure `Auto-extract` is enabled in **Settings** (`Settings` -> `Connected & Healthy`).
4. **Record Screen + Voiceover (Max 3:00)**
   - Use synthetic demo data only (do not show real personal agreements or credentials).
   - Follow `submission/YOUTUBE_DEMO_SCRIPT.md` timestamps (`0:00–3:00`).
   - Show: Voice dictation -> Extraction -> Validation error demo -> Corrected Review modal -> Read aloud -> Confirm & Save -> Page reload persistence check.
5. **Upload to YouTube**
   - Upload as **Unlisted** or **Public** (verify visibility matches Round 2 rules).
   - Keep duration strictly **<= 3:00**.
   - Paste the GitHub URL (`https://github.com/SAMMETAMEGHASHYAM/voxproof`) in the description.
