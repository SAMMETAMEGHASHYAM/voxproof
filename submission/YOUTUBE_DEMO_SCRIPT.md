# VOXPROOF — 3-Minute YouTube Demo Script & Recording Package

## Video Metadata

- **Title:** VOXPROOF — Voice-First Agreement Verification for Everyday India | Scaler × Wispr Flow Round 2
- **Target Duration:** 2 minutes 45 seconds (Max: 3:00)
- **Suggested Description:**
  ```text
  VOXPROOF turns everyday spoken service agreements into clear, reviewable, persistent records — built for India's everyday workers and customers under the theme "Everyday Access for All".

  In this 3-minute demo:
  0:00 The everyday verbal agreement problem
  0:20 Introducing VOXPROOF (Speak -> Review -> Confirm)
  0:40 Live voice capture using browser speech recognition
  1:20 Structured term & payment breakdown extraction
  1:50 Editing, validation checks, and read-aloud review
  2:20 Saving to SQLite & viewing persistent history
  2:45 Impact, honest limitations, and next steps

  GitHub Repository: https://github.com/SAMMETAMEGHASHYAM/voxproof
  Note: VOXPROOF helps document what was agreed and does not guarantee legal enforceability.
  ```
- **Hashtags:** `#VOXPROOF #VoiceAI #IndiaRunsOnVoice #Scaler #WisprFlow #BuildInPublic #EverydayAccessForAll`

---

## Narration & Screen Recording Sequence

### 0:00–0:20 — The Problem
- **Screen:** Title slide or VOXPROOF landing view (`Create agreement`).
- **Narration:** *"Across India, millions of daily agreements—with electricians, plumbers, painters, and contractors—happen verbally. A few days later, people disagree on the total price, how much advance was paid, the deadline, or who was supposed to bring materials. VOXPROOF solves this with a simple voice-first record."*

### 0:20–0:40 — Introduce VOXPROOF
- **Screen:** Highlight the 3-step bar (`1 Speak` → `2 Review` → `3 Confirm`) and language selector (`English`, `हिन्दी`, `తెలుగు`, `தமிழ்`, `ಕನ್ನಡ`, `বাংলা`, `मराठी`).
- **Narration:** *"VOXPROOF uses a three-step workflow: Speak, Review, and Confirm. Nothing is saved silently—both parties check every detail before confirming."*

### 0:40–1:20 — Live Voice Interaction
- **Screen:** Click the microphone button, allow microphone permission in Chrome, speak clearly:
  > *"I am hiring an electrician to repair the wiring in my kitchen. The agreed price is two thousand five hundred rupees. He will complete the work by Sunday evening. I will pay one thousand rupees as an advance and the remaining one thousand five hundred rupees after the work is completed. The electrician will provide the required materials."*
- **Screen:** Tap Stop; show the recognized transcript in Step 01 and automatic extraction triggering.
- **Narration:** *"I tap the microphone, speak naturally—even saying 'two thousand five hundred rupees' in spoken English—and stop recording. VOXPROOF captures the transcript and extracts the agreement terms automatically."*

### 1:20–1:50 — Structured Extraction
- **Screen:** Point out the populated Step 02 fields:
  - Work: *I am hiring an electrician to repair the wiring in my kitchen*
  - Agreed Price: `₹2500`
  - Advance: `₹1000`, Remaining: `₹1500`
  - Deadline: *Sunday evening*
  - Payment Terms: *advance, after completion*
  - Responsibilities: *The electrician will provide the required materials*
- **Narration:** *"On the right, VOXPROOF extracts the work description, total price, advance and remaining payment breakdown, deadline, payment terms, and responsibilities."*

### 1:50–2:20 — Review, Edit & Validation
- **Screen:** Temporarily change Advance to `3000` and click **Review agreement** to show the validation error (`"Advance payment cannot exceed the total agreed price."`). Change Advance back to `1000`, click **Review agreement** to open the modal, and click **Read agreement aloud**.
- **Narration:** *"If someone enters an inconsistent advance or remaining amount, VOXPROOF catches it immediately. Once corrected, we open Final Review and tap 'Read agreement aloud' so both parties hear the exact same terms."*

### 2:20–2:45 — Confirmation & Persistent History
- **Screen:** Click **I confirm and save**. Show the form clearing back to Step 1, the toast confirmation, and the new record in **My agreements**. Refresh the browser (`Cmd+R`), reopen the saved card, and show the full transcript and details still persisted in SQLite.
- **Narration:** *"After confirming, the form resets cleanly, the record is saved in SQLite, and even after refreshing the page, our agreement remains safely stored and reopenable."*

### 2:45–3:00 — Impact & Closing
- **Screen:** Show **Help & support** or **My agreements** view.
- **Narration:** *"VOXPROOF runs locally or via Docker with zero paid API keys required, making clear verbal documentation accessible to everyone. Thank you."*
