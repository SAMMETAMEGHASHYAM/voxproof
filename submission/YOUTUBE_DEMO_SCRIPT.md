# VOXPROOF — 3-Minute YouTube Demo Script & Recording Package

## Video Metadata

- **Title:** VOXPROOF — Voice-First Agreement Verification for Everyday India | Scaler × Wispr Flow Round 2
- **Target Duration:** 2 minutes 55 seconds (Max: 3:00)
- **Suggested Description:**
  ```text
  VOXPROOF turns everyday spoken service agreements into clear, reviewable, persistent records — built for India under the theme "Everyday Access for All".

  In this demo:
  0:00 The everyday verbal agreement problem in India
  0:20 Introducing VOXPROOF (Speak -> Review -> Confirm)
  0:45 Live voice capture using browser speech recognition
  1:30 Extracted amount, advance, remaining balance, deadline & responsibilities
  2:10 Validation, manual editing, read-aloud review & confirmation
  2:35 Persistent saved record & impact

  GitHub Repository: https://github.com/SAMMETAMEGHASHYAM/voxproof
  Disclaimer: VOXPROOF helps document what was agreed and does not guarantee legal enforceability.
  ```
- **Hashtags:** `#VOXPROOF #VoiceAI #IndiaRunsOnVoice #Scaler #WisprFlow #BuildInPublic #EverydayAccessForAll`

---

## Narration & Screen Recording Sequence

### 0:00–0:20 — Introduce the Problem
- **Screen:** Start on VOXPROOF (`Create agreement`).
- **Narration:** *"Across India, everyday agreements with electricians, plumbers, painters, and carpenters happen verbally. Days later, people often disagree on the total price, advance paid, deadline, or who was supposed to bring materials."*

### 0:20–0:45 — Explain VOXPROOF
- **Screen:** Highlight the three-step indicator (`1 Speak` → `2 Review` → `3 Confirm`) and the language selector.
- **Narration:** *"VOXPROOF solves this with a simple three-step voice-first workflow: Speak, Review, and Confirm. Nothing is ever saved silently without both parties reviewing the details."*

### 0:45–1:30 — Speak an Agreement into the Application
- **Screen:** Tap the microphone button, allow permission, and speak clearly:
  > *"I am hiring an electrician to repair the wiring in my kitchen. The agreed price is fifteen thousand rupees. The project must be completed by the fifteenth of December 2026. I will pay seven thousand advance and eight thousand remaining after completion. The electrician will provide the required materials."*
- **Screen:** Tap Stop; show the recognized transcript (even if Chrome formats numbers as `15 000`) and automatic term extraction.

### 1:30–2:10 — Show Extracted Amount, Advance, Remaining, Deadline & Responsibilities
- **Screen:** Point to Step 02 fields populated automatically:
  - Work: *I am hiring an electrician to repair the wiring in my kitchen*
  - Agreed Price: `₹15000`, Advance: `₹7000`, Remaining: `₹8000`
  - Expected Completion: *15 December 2026*
  - Payment Terms: *advance, after completion*
  - Responsibilities: *The electrician will provide the required materials*
- **Narration:** *"VOXPROOF handles spoken Indian numbers and natural dates like 'fifteenth of December 2026', separates total, advance, and remaining balance, and preserves the original transcript."*

### 2:10–2:35 — Edit, Review and Confirm
- **Screen:** Temporarily change Remaining to `10000` and click **Review agreement** to trigger the payment consistency warning (`Advance payment and remaining payment must equal the agreed price.`). Restore Remaining to `8000`, click **Review agreement**, tap **Read agreement aloud**, and click **I confirm and save**.

### 2:35–2:55 — Show Saved Agreement and Impact
- **Screen:** Show the form resetting cleanly to Step 1, open the saved card in **My agreements**, refresh the page (`Cmd+R`) to confirm persistence, and reopen the record.
- **Narration:** *"Once confirmed, the form clears, the record persists in SQLite across reloads, and VOXPROOF runs locally or via Docker with zero paid API keys. Thank you."*
