import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

# Configure isolated temporary database before importing main
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["VOXPROOF_DB_PATH"] = str(Path(_TMP_DIR.name) / "test_voxproof.db")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import main  # noqa: E402


async def _asgi_request(method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None):
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    req_headers: list[tuple[bytes, bytes]] = [(b"host", b"testserver")]
    if body is not None:
        req_headers.append((b"content-type", b"application/json"))
        req_headers.append((b"content-length", str(len(raw_body)).encode("ascii")))
    if headers:
        for k, v in headers.items():
            req_headers.append((k.lower().encode("ascii"), v.encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": req_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }

    sent_once = False

    async def receive():
        nonlocal sent_once
        if not sent_once:
            sent_once = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    status_code = 500
    response_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for name, value in message.get("headers", []):
                response_headers[name.decode("latin-1").lower()] = value.decode("latin-1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await main.app(scope, receive, send)
    payload_bytes = b"".join(chunks)
    try:
        parsed = json.loads(payload_bytes.decode("utf-8")) if payload_bytes else None
    except json.JSONDecodeError:
        parsed = payload_bytes.decode("utf-8", errors="replace")
    return status_code, response_headers, parsed


def call_api(method: str, path: str, body: dict | None = None, headers: dict[str, str] | None = None):
    return asyncio.run(_asgi_request(method, path, body, headers))


class VoxproofBackendTests(unittest.TestCase):
    BASELINE_TRANSCRIPT = (
        "I am hiring an electrician to repair the wiring in my kitchen. "
        "The agreed price is 2500 rupees. "
        "He will complete the work by Sunday evening. "
        "I will pay 1000 rupees as an advance and the remaining 1500 rupees after the work is completed. "
        "The electrician will provide the required materials."
    )

    def test_01_root_and_health_with_security_headers(self):
        status, headers, data = call_api("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "success")
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("x-frame-options"), "DENY")

        status, _, health = call_api("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "healthy")

    def test_02_baseline_extraction_regression(self):
        status, _, data = call_api("POST", "/agreements/extract", {"transcript": self.BASELINE_TRANSCRIPT})
        self.assertEqual(status, 200)
        self.assertEqual(data["work_description"], "I am hiring an electrician to repair the wiring in my kitchen")
        self.assertEqual(data["price"], 2500.0)
        self.assertEqual(data["currency"], "INR")
        self.assertEqual(data["advance_amount"], 1000.0)
        self.assertEqual(data["remaining_amount"], 1500.0)
        self.assertEqual(data["deadline"], "Sunday evening")
        self.assertIn("advance", data["payment_terms"])
        self.assertEqual(data["responsibilities"], "The electrician will provide the required materials")
        self.assertEqual(data["missing_fields"], [])
        self.assertEqual(data["validation_warnings"], [])
        self.assertEqual(data["ambiguous_terms"], [])
        self.assertTrue(data["ready_for_confirmation"])

    def test_03_empty_whitespace_and_invalid_transcripts(self):
        for bad in ["", "     ", "hi", "x" * 10001]:
            status, _, _ = call_api("POST", "/agreements/extract", {"transcript": bad})
            self.assertEqual(status, 422, f"Expected 422 for transcript length {len(bad)}")

    def test_04_missing_price_deadline_and_responsibilities(self):
        status, _, no_price = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Repair the roof by Friday. Contractor will bring materials."}
        )
        self.assertEqual(status, 200)
        self.assertIn("Agreed price", no_price["missing_fields"])
        self.assertFalse(no_price["ready_for_confirmation"])

        status, _, no_deadline = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Repair the roof for 5000 rupees. Contractor will bring materials."}
        )
        self.assertEqual(status, 200)
        self.assertIn("Completion deadline", no_deadline["missing_fields"])
        self.assertFalse(no_deadline["ready_for_confirmation"])

        status, _, no_resp = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Repair the roof for 5000 rupees by Friday."}
        )
        self.assertEqual(status, 200)
        self.assertIn("Party responsibilities", no_resp["missing_fields"])
        self.assertFalse(no_resp["ready_for_confirmation"])

    def test_05_advance_first_and_multiple_payment_terms(self):
        status, _, data = call_api(
            "POST", "/agreements/extract",
            {
                "transcript": (
                    "Fix bathroom tiles. I will pay 1000 rupees advance via UPI and total agreed price is 2500 rupees "
                    "by next Monday. Remaining 1500 rupees after completion."
                )
            }
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["price"], 2500.0)
        self.assertEqual(data["advance_amount"], 1000.0)
        self.assertEqual(data["remaining_amount"], 1500.0)
        self.assertEqual(data["deadline"], "next Monday")
        self.assertIn("advance", data["payment_terms"])
        self.assertIn("online payment", data["payment_terms"])

    def test_06_contradictory_amounts_and_ambiguities(self):
        status, _, adv_gt = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Paint the living room for 2000 rupees with 3000 rupees advance by Friday."}
        )
        self.assertEqual(status, 200)
        self.assertEqual(adv_gt["price"], 2000.0)
        self.assertEqual(adv_gt["advance_amount"], 3000.0)
        self.assertTrue(any("exceed" in w.lower() for w in adv_gt["validation_warnings"]))
        self.assertFalse(adv_gt["ready_for_confirmation"])

        status, _, amb = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Fix the door for around 3000 rupees soon."}
        )
        self.assertEqual(status, 200)
        self.assertGreaterEqual(len(amb["ambiguous_terms"]), 2)
        self.assertFalse(amb["ready_for_confirmation"])

    def test_07_long_transcript(self):
        long_text = self.BASELINE_TRANSCRIPT + (" Additional work note." * 150)
        self.assertLessEqual(len(long_text), 10000)
        status, _, data = call_api("POST", "/agreements/extract", {"transcript": long_text})
        self.assertEqual(status, 200)
        self.assertEqual(data["price"], 2500.0)

    def test_08_database_crud_and_restart_persistence(self):
        # Empty validation failures
        status, _, _ = call_api("POST", "/agreements", {"transcript": "   ", "work_description": "Repair"})
        self.assertEqual(status, 400)

        status, _, _ = call_api("POST", "/agreements", {"transcript": "Valid transcript", "work_description": "  "})
        self.assertEqual(status, 400)

        # Save agreement
        status, _, created = call_api("POST", "/agreements", {
            "transcript": self.BASELINE_TRANSCRIPT,
            "work_description": "Repair kitchen wiring",
            "price": 2500,
            "currency": "INR",
            "advance_amount": 1000,
            "deadline": "Sunday evening",
            "payment_terms": "advance, after completion",
            "responsibilities": "Electrician provides materials",
            "status": "confirmed",
        })
        self.assertEqual(status, 200)
        aid = created["agreement_id"]
        self.assertIsInstance(aid, int)

        # Simulate restart / re-init
        main.initialize_database()

        status, _, all_items = call_api("GET", "/agreements")
        self.assertEqual(status, 200)
        self.assertEqual(len(all_items), 1)
        self.assertEqual(all_items[0]["id"], aid)
        self.assertEqual(all_items[0]["remaining_amount"], 1500.0)

        status, _, item = call_api("GET", f"/agreements/{aid}")
        self.assertEqual(status, 200)
        self.assertEqual(item["work_description"], "Repair kitchen wiring")

        status, _, updated = call_api("PATCH", f"/agreements/{aid}", {"price": 3000})
        self.assertEqual(status, 200)
        self.assertEqual(updated["remaining_amount"], 2000.0)

        status, _, _ = call_api("DELETE", f"/agreements/{aid}")
        self.assertEqual(status, 200)

        for invalid_id in [0, 99999]:
            status, _, _ = call_api("GET", f"/agreements/{invalid_id}")
            self.assertEqual(status, 404)
            status, _, _ = call_api("DELETE", f"/agreements/{invalid_id}")
            self.assertEqual(status, 404)

    def test_09_cors_restrictions(self):
        status, headers, _ = call_api(
            "OPTIONS",
            "/agreements/extract",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("access-control-allow-origin"), "http://localhost:5173")

        status, headers, _ = call_api(
            "OPTIONS",
            "/agreements/extract",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
        self.assertEqual(status, 400)
        self.assertIsNone(headers.get("access-control-allow-origin"))

    def test_10_save_payment_consistency_validation(self):
        base_payload = {
            "transcript": "Repair kitchen wiring for 2500 rupees by Sunday evening.",
            "work_description": "Repair kitchen wiring",
            "deadline": "Sunday evening",
            "price": 2500,
        }

        # Advance exceeds total
        status, _, data = call_api("POST", "/agreements", {**base_payload, "advance_amount": 3000})
        self.assertEqual(status, 400)
        self.assertIn("exceed", data["detail"].lower())

        # Negative remaining rejected
        status, _, _ = call_api("POST", "/agreements", {**base_payload, "remaining_amount": -100})
        self.assertEqual(status, 422)

        # Remaining exceeds total
        status, _, data = call_api("POST", "/agreements", {**base_payload, "remaining_amount": 2600})
        self.assertEqual(status, 400)
        self.assertIn("exceed", data["detail"].lower())

        # Advance + remaining != total
        status, _, data = call_api(
            "POST", "/agreements",
            {**base_payload, "advance_amount": 1000, "remaining_amount": 1000},
        )
        self.assertEqual(status, 400)
        self.assertIn("equal", data["detail"].lower())

        # Valid advance + remaining == total
        status, _, created = call_api(
            "POST", "/agreements",
            {**base_payload, "advance_amount": 1000, "remaining_amount": 1500},
        )
        self.assertEqual(status, 200)
        aid = created["agreement_id"]
        status, _, _ = call_api("DELETE", f"/agreements/{aid}")
        self.assertEqual(status, 200)

    def test_11_spoken_numbers_contextual_prices_and_date_safety(self):
        status, _, spoken = call_api(
            "POST", "/agreements/extract",
            {
                "transcript": (
                    "Paint the bedroom walls. Agreed price is two thousand five hundred rupees. "
                    "I will pay one thousand rupees advance and the rest after completion by Friday. "
                    "The painter will bring paint."
                )
            }
        )
        self.assertEqual(status, 200)
        self.assertEqual(spoken["price"], 2500.0)
        self.assertEqual(spoken["advance_amount"], 1000.0)
        self.assertEqual(spoken["remaining_amount"], 1500.0)

        # Contextual price without 'rupees' + quantity & date must not become prices
        status, _, contextual = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Clean 2 rooms and fix tap for 1800 by 28/11/2026."}
        )
        self.assertEqual(status, 200)
        self.assertEqual(contextual["price"], 1800.0)
        self.assertEqual(contextual["deadline"], "28/11/2026")

        # Invalid calendar date & zero price warnings
        status, _, bad_date = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Fix door for 0 rupees by 31/02/2026."}
        )
        self.assertEqual(status, 200)
        self.assertTrue(any("greater than zero" in w.lower() for w in bad_date["validation_warnings"]))
        self.assertTrue(any("calendar date" in w.lower() for w in bad_date["validation_warnings"]))
        self.assertFalse(bad_date["ready_for_confirmation"])

        # POST /agreements rejects price <= 0 and invalid date
        status, _, _ = call_api("POST", "/agreements", {
            "transcript": "Fix door for 0 rupees.",
            "work_description": "Fix door",
            "price": 0,
            "deadline": "Sunday",
        })
        self.assertEqual(status, 400)

        status, _, _ = call_api("POST", "/agreements", {
            "transcript": "Fix door by 31/02/2026.",
            "work_description": "Fix door",
            "price": 500,
            "deadline": "31/02/2026",
        })
        self.assertEqual(status, 400)

    def test_12_non_english_limitation_and_demo_workspace_isolation(self):
        status, _, hindi = call_api(
            "POST", "/agreements/extract",
            {"transcript": "मैं रसोई की वायरिंग ठीक करवाने के लिए इलेक्ट्रीशियन बुला रहा हूँ।"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(any("non-english" in a.lower() for a in hindi["ambiguous_terms"]))
        self.assertFalse(hindi["ready_for_confirmation"])

        # Temporarily enable DEMO_MODE to verify cryptographic session token isolation
        prev_demo = main.DEMO_MODE
        main.DEMO_MODE = True
        try:
            main.initialize_database()
            # Anonymous caller sees only synthetic demo records
            status, _, anon_list = call_api("GET", "/agreements")
            self.assertEqual(status, 200)
            self.assertTrue(len(anon_list) >= 1)
            self.assertTrue(all(item["is_demo"] == 1 for item in anon_list))

            # Anonymous save without server-issued token is rejected (401)
            status, _, _ = call_api("POST", "/agreements", {
                "transcript": "Fix tap for 500 rupees by Sunday.",
                "work_description": "Fix tap",
                "price": 500,
                "deadline": "Sunday",
            })
            self.assertEqual(status, 401)

            # Spoofed/forged token or raw X-Workspace-Id header cannot bypass auth
            status, _, _ = call_api(
                "POST", "/agreements",
                {
                    "transcript": "Fix tap for 500 rupees by Sunday.",
                    "work_description": "Spoofed tap",
                    "price": 500,
                    "deadline": "Sunday",
                },
                headers={"X-Demo-Token": "forged_session.bad_signature", "X-Workspace-Id": "default"},
            )
            self.assertEqual(status, 401)

            # Issue real server-signed tokens for Visitor A and Visitor B
            st_a, _, sess_a = call_api("POST", "/demo/session")
            st_b, _, sess_b = call_api("POST", "/demo/session")
            self.assertEqual(st_a, 200)
            self.assertEqual(st_b, 200)
            token_a = sess_a["token"]
            token_b = sess_b["token"]

            # Visitor A saves record
            status, _, created = call_api(
                "POST", "/agreements",
                {
                    "transcript": "Fix tap for 500 rupees by Sunday.",
                    "work_description": "Visitor A tap repair",
                    "price": 500,
                    "deadline": "Sunday",
                },
                headers={"X-Demo-Token": token_a},
            )
            self.assertEqual(status, 200)
            aid = created["agreement_id"]

            # Visitor B cannot see, edit, or delete Visitor A's record
            status, _, list_b = call_api("GET", "/agreements", headers={"X-Demo-Token": token_b})
            self.assertEqual(status, 200)
            self.assertFalse(any(item["id"] == aid for item in list_b))

            status, _, _ = call_api("GET", f"/agreements/{aid}", headers={"X-Demo-Token": token_b})
            self.assertEqual(status, 404)

            status, _, _ = call_api(
                "PATCH", f"/agreements/{aid}",
                {"price": 999},
                headers={"X-Demo-Token": token_b},
            )
            self.assertEqual(status, 404)

            status, _, _ = call_api("DELETE", f"/agreements/{aid}", headers={"X-Demo-Token": token_b})
            self.assertEqual(status, 404)

            # Demo sample record cannot be modified or deleted
            demo_id = anon_list[0]["id"]
            status, _, _ = call_api("DELETE", f"/agreements/{demo_id}", headers={"X-Demo-Token": token_a})
            self.assertEqual(status, 403)

            # Visitor A cleans up own record
            status, _, _ = call_api("DELETE", f"/agreements/{aid}", headers={"X-Demo-Token": token_a})
            self.assertEqual(status, 200)
        finally:
            main.DEMO_MODE = prev_demo

    def test_13_speech_to_text_spaced_indian_numbers_and_consistency(self):
        # 1. Space-separated STT output: '15 000' -> 15000, preserving original transcript verbatim
        spaced_transcript = (
            "I am hiring a carpenter to repair the main door. "
            "The agreed price is 15 000 rupees. "
            "He will complete the work by Sunday evening."
        )
        status, _, res = call_api("POST", "/agreements/extract", {"transcript": spaced_transcript})
        self.assertEqual(status, 200)
        self.assertEqual(res["transcript"], spaced_transcript)
        self.assertEqual(res["price"], 15000.0)
        self.assertEqual(res["currency"], "INR")

        # 2. Comma-separated, plain numeric, Indian grouping, and spoken English formats
        variants = [
            ("Fix roof for 15,000 rupees by Friday.", 15000.0),
            ("Fix roof for 15000 rupees by Friday.", 15000.0),
            ("Fix roof for fifteen thousand rupees by Friday.", 15000.0),
            ("Fix roof for 15 thousand rupees by Friday.", 15000.0),
            ("Fix roof for seven thousand rupees by Friday.", 7000.0),
            ("Fix roof for 1 50 000 rupees by Friday.", 150000.0),
            ("Fix roof for 1,50,000 rupees by Friday.", 150000.0),
        ]
        for text, expected_price in variants:
            st, _, data = call_api("POST", "/agreements/extract", {"transcript": text})
            self.assertEqual(st, 200)
            self.assertEqual(data["price"], expected_price, f"Failed for: {text}")
            self.assertEqual(data["transcript"], text)

        # 3. Independent total, advance, remaining + inconsistent math warning (15,000 != 7,000 + 10,000)
        inconsistent_stt = (
            "Paint the house. Total price is 15 000 rupees. "
            "I will pay 7 000 rupees advance and remaining 10 000 rupees after completion by Sunday. "
            "Painter will provide brushes."
        )
        st, _, bad = call_api("POST", "/agreements/extract", {"transcript": inconsistent_stt})
        self.assertEqual(st, 200)
        self.assertEqual(bad["transcript"], inconsistent_stt)
        self.assertEqual(bad["price"], 15000.0)
        self.assertEqual(bad["advance_amount"], 7000.0)
        self.assertEqual(bad["remaining_amount"], 10000.0)
        self.assertTrue(any("does not match total price" in w for w in bad["validation_warnings"]))
        self.assertFalse(bad["ready_for_confirmation"])

        # 4. Run-on STT transcript without periods + spoken words & consistent math (15,000 = 7,000 + 8,000)
        consistent_runon = (
            "I am hiring a plumber to fix the bathroom pipeline total price is fifteen thousand rupees "
            "he will complete the work by Monday evening I will pay seven thousand rupees advance "
            "and remaining eight thousand rupees after completion the plumber will bring pipes"
        )
        st, _, good = call_api("POST", "/agreements/extract", {"transcript": consistent_runon})
        self.assertEqual(st, 200)
        self.assertEqual(good["transcript"], consistent_runon)
        self.assertEqual(good["work_description"], "I am hiring a plumber to fix the bathroom pipeline")
        self.assertEqual(good["price"], 15000.0)
        self.assertEqual(good["advance_amount"], 7000.0)
        self.assertEqual(good["remaining_amount"], 8000.0)
        self.assertEqual(good["deadline"], "Monday evening")
        self.assertEqual(good["validation_warnings"], [])
        self.assertTrue(good["ready_for_confirmation"])

    def test_14_spoken_and_natural_english_deadline_formats(self):
        # 1. Exact reported case: 'by the fifteenth of December 2026'
        reported = (
            "Repair office network cabling for 15 000 rupees. "
            "The project must be completed by the fifteenth of December 2026. "
            "Pay 5000 advance and remaining after completion. Contractor will supply cables."
        )
        st, _, res = call_api("POST", "/agreements/extract", {"transcript": reported})
        self.assertEqual(st, 200)
        self.assertEqual(res["transcript"], reported)
        self.assertEqual(res["price"], 15000.0)
        self.assertEqual(res["deadline"], "15 December 2026")
        self.assertNotIn("Completion deadline", res["missing_fields"])
        self.assertEqual(res["validation_warnings"], [])
        self.assertTrue(res["ready_for_confirmation"])

        # 2. All requested date variants (with & without 'by')
        date_cases = [
            ("Complete painting by fifteenth of December 2026 for 5000 rupees.", "15 December 2026"),
            ("Complete painting by 15th of December 2026 for 5000 rupees.", "15th of December 2026"),
            ("Complete painting by 15 December 2026 for 5000 rupees.", "15 December 2026"),
            ("Complete painting by December 15, 2026 for 5000 rupees.", "December 15, 2026"),
            ("Complete painting by 15/12/2026 for 5000 rupees.", "15/12/2026"),
            ("Complete painting. Deadline is 15th of December 2026 for 5000 rupees.", "15th of December 2026"),
            ("Complete painting. Due December 15, 2026 for 5000 rupees.", "December 15, 2026"),
            ("Complete painting. Due 15/12/2026 for 5000 rupees.", "15/12/2026"),
            ("Complete painting by the twenty-first of January 2027 for 5000 rupees.", "21 January 2027"),
        ]
        for text, expected_deadline in date_cases:
            status, _, data = call_api("POST", "/agreements/extract", {"transcript": text})
            self.assertEqual(status, 200)
            self.assertEqual(data["transcript"], text)
            self.assertEqual(data["price"], 5000.0)
            self.assertEqual(data["deadline"], expected_deadline, f"Failed for: {text}")
            self.assertNotIn("Completion deadline", data["missing_fields"])

        # 3. Absent or ambiguous deadlines must NOT be invented
        st, _, vague = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Paint the room for 5000 rupees soon."}
        )
        self.assertEqual(st, 200)
        self.assertIsNone(vague["deadline"])
        self.assertIn("Completion deadline", vague["missing_fields"])
        self.assertFalse(vague["ready_for_confirmation"])

        # 4. Invalid spoken/month calendar date rejected cleanly
        st, _, bad_month_date = call_api(
            "POST", "/agreements/extract",
            {"transcript": "Paint the room by the thirtieth of February 2026 for 5000 rupees."}
        )
        self.assertEqual(st, 200)
        self.assertEqual(bad_month_date["deadline"], "30 February 2026")
        self.assertTrue(any("calendar date" in w.lower() for w in bad_month_date["validation_warnings"]))
        self.assertFalse(bad_month_date["ready_for_confirmation"])

    def test_15_api_prefix_routing_and_spoken_breakdown(self):
        st, _, health = call_api("GET", "/api/health")
        self.assertEqual(st, 200)
        self.assertEqual(health["status"], "healthy")

        transcript = (
            "Install kitchen cabinets. Total price is fifteen thousand rupees. "
            "I will pay seven thousand advance and eight thousand remaining after completion "
            "by 15 December 2026. Carpenter will supply hinges."
        )
        st, _, res = call_api("POST", "/api/agreements/extract", {"transcript": transcript})
        self.assertEqual(st, 200)
        self.assertEqual(res["transcript"], transcript)
        self.assertEqual(res["price"], 15000.0)
        self.assertEqual(res["advance_amount"], 7000.0)
        self.assertEqual(res["remaining_amount"], 8000.0)
        self.assertEqual(res["deadline"], "15 December 2026")
        self.assertEqual(res["validation_warnings"], [])
        self.assertTrue(res["ready_for_confirmation"])

    def test_16_ephemeral_database_recreation_recovery(self):
        # Simulate ephemeral storage wipe (e.g., Render Free container restart/recreation)
        db_file = Path(main.DATABASE)
        if db_file.exists():
            db_file.unlink()

        prev_demo = main.DEMO_MODE
        main.DEMO_MODE = True
        try:
            # App must auto-recreate DB, tables, and synthetic demo data without crashing
            status, _, items = call_api("GET", "/api/agreements")
            self.assertEqual(status, 200)
            self.assertTrue(any(item.get("is_demo") == 1 for item in items))

            st_tok, _, sess = call_api("POST", "/api/demo/session")
            self.assertEqual(st_tok, 200)
            st_save, _, saved = call_api(
                "POST", "/api/agreements",
                {
                    "transcript": "Repair sink for 1500 rupees by Sunday.",
                    "work_description": "Repair sink",
                    "price": 1500,
                    "deadline": "Sunday",
                },
                headers={"X-Demo-Token": sess["token"]},
            )
            self.assertEqual(st_save, 200)
            st_del, _, _ = call_api(
                "DELETE", f"/api/agreements/{saved['agreement_id']}",
                headers={"X-Demo-Token": sess["token"]},
            )
            self.assertEqual(st_del, 200)
        finally:
            main.DEMO_MODE = prev_demo


if __name__ == "__main__":
    unittest.main(verbosity=2)
