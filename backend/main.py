from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import logging
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from fastapi import APIRouter, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST_DIR = BASE_DIR.parent / "frontend" / "dist"
DATABASE = os.getenv("VOXPROOF_DB_PATH", str(BASE_DIR / "voxproof.db"))
DEMO_MODE = os.getenv("VOXPROOF_DEMO_MODE", "false").strip().lower() in {"1", "true", "yes"}
SERVE_FRONTEND = os.getenv("VOXPROOF_SERVE_FRONTEND", "false").strip().lower() in {"1", "true", "yes"}
RATE_LIMIT_PER_MIN = int(os.getenv("VOXPROOF_RATE_LIMIT_PER_MIN", "120"))
_SESSION_SECRET_RAW = os.getenv("VOXPROOF_SESSION_SECRET", "").strip()
SESSION_SECRET = (
    _SESSION_SECRET_RAW.encode("utf-8")
    if _SESSION_SECRET_RAW
    else secrets.token_bytes(32)
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("voxproof")

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
cors_env = os.getenv("VOXPROOF_CORS_ORIGINS", "")
ALLOWED_ORIGINS = (
    [origin.strip() for origin in cors_env.split(",") if origin.strip()]
    if cors_env.strip()
    else DEFAULT_CORS_ORIGINS
)

app = FastAPI(
    title="VOXPROOF API",
    description="Voice-first verbal agreement documentation",
    version="1.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Demo-Token"],
)

api_router = APIRouter()

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(client_ip: str) -> None:
    if RATE_LIMIT_PER_MIN <= 0:
        return
    now = time.monotonic()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and (now - bucket[0]) > 60.0:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.")
    bucket.append(now)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def get_connection():
    db_path = Path(DATABASE)
    if DATABASE != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE, timeout=10.0)
    connection.row_factory = sqlite3.Row
    return connection


def _ensure_schema(connection: sqlite3.Connection) -> None:
    """Create agreements table, apply additive columns, and seed demo record if missing."""
    connection.execute("""
        CREATE TABLE IF NOT EXISTS agreements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transcript TEXT NOT NULL,
            work_description TEXT NOT NULL,
            price REAL,
            deadline TEXT,
            payment_terms TEXT,
            responsibilities TEXT,
            created_at TEXT NOT NULL
        )
    """)
    existing_cols = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(agreements)").fetchall()
    }
    for col_name, col_type in MIGRATION_COLUMNS.items():
        if col_name not in existing_cols:
            connection.execute(
                f"ALTER TABLE agreements ADD COLUMN {col_name} {col_type}"
            )
            logger.info("Applied additive DB column migration: %s", col_name)

    if DEMO_MODE:
        demo_exists = connection.execute(
            "SELECT 1 FROM agreements WHERE is_demo = 1 LIMIT 1"
        ).fetchone()
        if demo_exists is None:
            now_iso = datetime.now(timezone.utc).isoformat()
            connection.execute("""
                INSERT INTO agreements (
                    transcript, work_description, price, currency,
                    advance_amount, remaining_amount, deadline, payment_terms,
                    responsibilities, status, language, created_at, updated_at,
                    workspace_id, is_demo
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                SYNTHETIC_DEMO_AGREEMENT["transcript"],
                SYNTHETIC_DEMO_AGREEMENT["work_description"],
                SYNTHETIC_DEMO_AGREEMENT["price"],
                SYNTHETIC_DEMO_AGREEMENT["currency"],
                SYNTHETIC_DEMO_AGREEMENT["advance_amount"],
                SYNTHETIC_DEMO_AGREEMENT["remaining_amount"],
                SYNTHETIC_DEMO_AGREEMENT["deadline"],
                SYNTHETIC_DEMO_AGREEMENT["payment_terms"],
                SYNTHETIC_DEMO_AGREEMENT["responsibilities"],
                SYNTHETIC_DEMO_AGREEMENT["status"],
                SYNTHETIC_DEMO_AGREEMENT["language"],
                now_iso,
                now_iso,
                SYNTHETIC_DEMO_AGREEMENT["workspace_id"],
                SYNTHETIC_DEMO_AGREEMENT["is_demo"],
            ))


@contextmanager
def db_session():
    """Yield a SQLite connection, recover cleanly if ephemeral DB was deleted, and commit/close."""
    needs_init = DATABASE != ":memory:" and not Path(DATABASE).exists()
    connection = get_connection()
    try:
        with connection:
            if needs_init:
                _ensure_schema(connection)
            yield connection
    finally:
        connection.close()


MIGRATION_COLUMNS = {
    "currency": "TEXT",
    "advance_amount": "REAL",
    "remaining_amount": "REAL",
    "status": "TEXT DEFAULT 'confirmed'",
    "language": "TEXT DEFAULT 'en-IN'",
    "updated_at": "TEXT",
    "workspace_id": "TEXT DEFAULT 'default'",
    "is_demo": "INTEGER DEFAULT 0",
}

SYNTHETIC_DEMO_AGREEMENT = {
    "transcript": (
        "Synthetic demo sample: I am hiring a plumber to replace the bathroom tap and seal the pipe joint. "
        "The agreed price is 1800 rupees. He will complete the work by tomorrow evening. "
        "I will pay 500 rupees as an advance and the remaining 1300 rupees after completion. "
        "The plumber will bring the replacement tap."
    ),
    "work_description": "Replace bathroom tap and seal pipe joint (synthetic demo sample)",
    "price": 1800.0,
    "currency": "INR",
    "advance_amount": 500.0,
    "remaining_amount": 1300.0,
    "deadline": "Tomorrow evening",
    "payment_terms": "advance, after completion",
    "responsibilities": "The plumber will bring the replacement tap.",
    "status": "confirmed",
    "language": "en-IN",
    "workspace_id": "demo",
    "is_demo": 1,
}


def create_demo_session_token() -> tuple[str, str]:
    """Issue a cryptographically random session ID and HMAC-SHA256 signature."""
    session_id = secrets.token_urlsafe(24)
    signature = hmac.new(SESSION_SECRET, session_id.encode("utf-8"), hashlib.sha256).hexdigest()
    return session_id, f"{session_id}.{signature}"


def verify_demo_session_token(token: str | None) -> str | None:
    """Verify server-issued HMAC-signed demo token; returns None if absent or invalid."""
    if not token or "." not in token:
        return None
    session_id, provided_sig = token.strip().split(".", 1)
    if not session_id or not provided_sig:
        return None
    expected_sig = hmac.new(SESSION_SECRET, session_id.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    return session_id


def resolve_demo_workspace(x_demo_token: str | None, require_valid: bool = False) -> str:
    """Resolve authenticated workspace in demo mode; never trusts client-chosen workspace IDs."""
    if not DEMO_MODE:
        return "default"
    session_id = verify_demo_session_token(x_demo_token)
    if session_id is None and require_valid:
        raise HTTPException(
            status_code=401,
            detail="Valid demo session token required. Refresh session and try again."
        )
    return session_id or ""


def initialize_database():
    connection = get_connection()
    try:
        with connection:
            _ensure_schema(connection)
    finally:
        connection.close()


initialize_database()


class TranscriptRequest(BaseModel):
    transcript: str = Field(min_length=5, max_length=10000)

    @field_validator("transcript")
    @classmethod
    def validate_transcript(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Transcript must contain at least 5 non-whitespace characters")
        return cleaned


class AgreementRequest(BaseModel):
    transcript: str = Field(max_length=10000)
    work_description: str = Field(max_length=2000)
    price: float | None = Field(default=None, ge=0, le=100_000_000)
    currency: str | None = Field(default="INR", max_length=10)
    advance_amount: float | None = Field(default=None, ge=0, le=100_000_000)
    remaining_amount: float | None = Field(default=None, ge=0, le=100_000_000)
    deadline: str | None = Field(default=None, max_length=300)
    payment_terms: str | None = Field(default=None, max_length=1000)
    responsibilities: str | None = Field(default=None, max_length=3000)
    status: str = Field(default="confirmed", max_length=30)
    language: str | None = Field(default="en-IN", max_length=20)

    @field_validator("deadline", "payment_terms", "responsibilities", "currency", "language")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in {"draft", "confirmed"}:
            raise ValueError("Status must be 'draft' or 'confirmed'")
        return cleaned


class AgreementUpdateRequest(BaseModel):
    work_description: str | None = Field(default=None, max_length=2000)
    price: float | None = Field(default=None, ge=0, le=100_000_000)
    currency: str | None = Field(default=None, max_length=10)
    advance_amount: float | None = Field(default=None, ge=0, le=100_000_000)
    remaining_amount: float | None = Field(default=None, ge=0, le=100_000_000)
    deadline: str | None = Field(default=None, max_length=300)
    payment_terms: str | None = Field(default=None, max_length=1000)
    responsibilities: str | None = Field(default=None, max_length=3000)
    status: str | None = Field(default=None, max_length=30)

    @field_validator("work_description", "deadline", "payment_terms", "responsibilities", "currency")
    @classmethod
    def clean_text_fields(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("status")
    @classmethod
    def validate_optional_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned not in {"draft", "confirmed"}:
            raise ValueError("Status must be 'draft' or 'confirmed'")
        return cleaned


CURRENCY_SYMBOLS = {
    "₹": "INR",
    "rs": "INR",
    "rs.": "INR",
    "inr": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
}

AMOUNT_PREFIX_RE = re.compile(
    r"(?P<currency>₹|rs\.?|inr|rupees?|\$|usd|dollars?|€|eur|euros?|£|gbp|pounds?)\s*(?P<amount>[\d,]+(?:\.\d{1,2})?)(?P<k_suffix>k)?(?:/-)?",
    re.IGNORECASE,
)
AMOUNT_SUFFIX_RE = re.compile(
    r"(?P<amount>[\d,]+(?:\.\d{1,2})?)(?P<k_suffix>k)?\s*(?:(?P<currency>₹|rs\.?|inr|rupees?|dollars?|usd|euros?|eur|pounds?|gbp)\b|/-)",
    re.IGNORECASE,
)
CONTEXTUAL_AMOUNT_RE = re.compile(
    r"(?:\b(?:agreed\s+price|total\s+price|total|price|cost|amount|budget|fee|charge|charges|worth|rate|advance|deposit|remaining|balance|pay|paying|for)\s+(?:is\s+|of\s+|at\s+|around\s+|about\s+)?)(?P<amount>[\d,]+(?:\.\d{1,2})?)(?P<k_suffix>k)?(?!\s*(?:st|nd|rd|th|of|days?|weeks?|months?|years?|hours?|minutes?|hrs?|mins?|am|pm|%|percent|times|rooms?|pipes?|taps?|units?|items?|pieces?|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b)(?![/-]\d)(?!:\d)",
    re.IGNORECASE,
)
CONTEXTUAL_AFTER_AMOUNT_RE = re.compile(
    r"(?P<amount>[\d,]+(?:\.\d{1,2})?)(?P<k_suffix>k)?\s+(?:as\s+(?:an?\s+)?)?(?:advance|upfront|deposit|remaining|balance|total|only)\b",
    re.IGNORECASE,
)
ADVANCE_CONTEXT_RE = re.compile(r"\b(advance|upfront|deposit|token|booking|initially)\b", re.IGNORECASE)
REMAINING_CONTEXT_RE = re.compile(
    r"\b(remaining|balance|rest|pending|later|after\s+(?:the\s+)?work|after\s+completion|on\s+completion|upon\s+completion|when\s+(?:work\s+is\s+)?completed|final\s+payment)\b",
    re.IGNORECASE,
)
TOTAL_CONTEXT_RE = re.compile(
    r"\b(total|agreed|overall|full|price|cost|quote|quoted|charge|fee|worth|budget)\b",
    re.IGNORECASE,
)

SPOKEN_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
SPOKEN_SCALES = {
    "hundred": 100,
    "thousand": 1000,
    "lakh": 100000,
    "lac": 100000,
    "crore": 10000000,
}
SPOKEN_WORD_LIST = "|".join(list(SPOKEN_UNITS.keys()) + list(SPOKEN_SCALES.keys()))
SPOKEN_BEFORE_CURRENCY_RE = re.compile(
    rf"\b(?P<words>(?:{SPOKEN_WORD_LIST})(?:[\s-]+(?:and\s+)?(?:{SPOKEN_WORD_LIST}))*)\s+(?P<curr>rupees?|rs\.?|inr|dollars?|usd|euros?|pounds?)\b",
    re.IGNORECASE,
)
SPOKEN_AFTER_CONTEXT_RE = re.compile(
    rf"\b(?P<ctx>agreed\s+price|total\s+price|total|price|cost|amount|budget|fee|charge|worth|advance|deposit|remaining|balance|pay|paying|for)\s+(?:is\s+|of\s+|at\s+)?(?P<words>(?:{SPOKEN_WORD_LIST})(?:[\s-]+(?:and\s+)?(?:{SPOKEN_WORD_LIST}))*)\b(?!\s*(?:days?|weeks?|months?|years?|hours?|minutes?|rooms?|items?|pieces?|units?|am|pm|%|percent|times)\b)",
    re.IGNORECASE,
)
SPOKEN_BEFORE_ROLE_RE = re.compile(
    rf"\b(?P<words>(?:{SPOKEN_WORD_LIST})(?:[\s-]+(?:and\s+)?(?:{SPOKEN_WORD_LIST}))*)\s+(?P<role>(?:as\s+(?:an?\s+)?)?(?:advance|upfront|deposit|remaining|balance|total))\b",
    re.IGNORECASE,
)
MIXED_DIGIT_SCALE_RE = re.compile(
    r"\b(?P<num>\d+(?:\.\d+)?)\s*(?P<scale>hundred|thousand|lakh|lac|crore)s?\b(?!\s*(?:days?|weeks?|months?|years?|hours?|minutes?|times)\b)",
    re.IGNORECASE,
)
SPACE_COMMA_IN_NUM_RE = re.compile(r"(?<=\d)\s*,\s*(?=\d)")
SPACE_GROUPED_NUMBER_RE = re.compile(
    r"\b(?:\d{1,2}(?:[ \u00A0]\d{2})+[ \u00A0]\d{3}|\d{1,3}(?:[ \u00A0]\d{3})+)(?:\.\d{1,2})?\b"
)


def _spoken_words_to_number(phrase: str) -> float | None:
    tokens = [t for t in re.split(r"[\s-]+", phrase.lower()) if t and t != "and"]
    if not tokens:
        return None
    total = 0
    current = 0
    matched_any = False
    for token in tokens:
        if token in SPOKEN_UNITS:
            current += SPOKEN_UNITS[token]
            matched_any = True
        elif token == "hundred":
            current = (current or 1) * 100
            matched_any = True
        elif token in SPOKEN_SCALES:
            scale = SPOKEN_SCALES[token]
            total += (current or 1) * scale
            current = 0
            matched_any = True
        else:
            return None
    return float(total + current) if matched_any else None


def normalize_spoken_amounts(text: str) -> str:
    """Normalize space-grouped digits, mixed digit-scales, and spoken English amounts for extraction only."""
    # Collapse STT spacing around commas inside numbers and strip numeric thousands commas
    normalized = SPACE_COMMA_IN_NUM_RE.sub(",", text)
    normalized = re.sub(r"(?<=\d),(?=\d)", "", normalized)

    # Collapse STT space-separated thousands/Indian groups (e.g. '15 000' -> '15000', '1 50 000' -> '150000')
    normalized = SPACE_GROUPED_NUMBER_RE.sub(
        lambda m: re.sub(r"[ \u00A0]+", "", m.group(0)),
        normalized,
    )

    # Convert mixed digit + scale expressions (e.g. '15 thousand' -> '15000', '1.5 lakh' -> '150000')
    def replace_mixed_scale(match: re.Match[str]) -> str:
        val = float(match.group("num")) * SPOKEN_SCALES[match.group("scale").lower()]
        return str(int(val)) if val.is_integer() else str(val)

    normalized = MIXED_DIGIT_SCALE_RE.sub(replace_mixed_scale, normalized)

    def replace_before_curr(match: re.Match[str]) -> str:
        val = _spoken_words_to_number(match.group("words"))
        if val is None:
            return match.group(0)
        num_str = str(int(val)) if val.is_integer() else str(val)
        return f"{num_str} {match.group('curr')}"

    normalized = SPOKEN_BEFORE_CURRENCY_RE.sub(replace_before_curr, normalized)

    def replace_after_ctx(match: re.Match[str]) -> str:
        val = _spoken_words_to_number(match.group("words"))
        if val is None:
            return match.group(0)
        num_str = str(int(val)) if val.is_integer() else str(val)
        return f"{match.group('ctx')} {num_str}"

    normalized = SPOKEN_AFTER_CONTEXT_RE.sub(replace_after_ctx, normalized)

    def replace_before_role(match: re.Match[str]) -> str:
        val = _spoken_words_to_number(match.group("words"))
        if val is None:
            return match.group(0)
        num_str = str(int(val)) if val.is_integer() else str(val)
        return f"{num_str} {match.group('role')}"

    return SPOKEN_BEFORE_ROLE_RE.sub(replace_before_role, normalized)


def _normalize_currency(raw: str | None) -> str | None:
    if not raw:
        return None
    return CURRENCY_SYMBOLS.get(raw.strip().lower())


def extract_payment_breakdown(text: str) -> dict:
    """Extract total price, currency, advance, remaining amounts, and numeric conflicts."""
    normalized_text = normalize_spoken_amounts(text)
    clauses = [
        c.strip()
        for c in re.split(r"[.!?;]+|(?<!\d),+(?!\d)|\b(?:and|with|plus|then)\b", normalized_text)
        if c.strip()
    ]
    total_candidates: list[float] = []
    advance_candidates: list[float] = []
    remaining_candidates: list[float] = []
    unclassified_candidates: list[float] = []
    detected_currencies: list[str] = []

    for clause in clauses:
        matches: list[tuple[int, int, float, str | None]] = []
        seen_spans: list[tuple[int, int]] = []

        for pattern in (AMOUNT_PREFIX_RE, AMOUNT_SUFFIX_RE):
            for match in pattern.finditer(clause):
                span = match.span()
                if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in seen_spans):
                    continue
                seen_spans.append(span)
                value = float(match.group("amount").replace(",", ""))
                if match.group("k_suffix"):
                    value *= 1000.0
                raw_curr = match.groupdict().get("currency")
                curr = _normalize_currency(raw_curr) if raw_curr else ("INR" if "/-" in match.group(0) else None)
                matches.append((span[0], span[1], value, curr))

        for pattern in (CONTEXTUAL_AMOUNT_RE, CONTEXTUAL_AFTER_AMOUNT_RE):
            for match in pattern.finditer(clause):
                span = match.span("amount")
                if any(not (span[1] <= s[0] or span[0] >= s[1]) for s in seen_spans):
                    continue
                seen_spans.append(span)
                value = float(match.group("amount").replace(",", ""))
                if match.group("k_suffix"):
                    value *= 1000.0
                matches.append((span[0], span[1], value, None))

        matches.sort(key=lambda item: item[0])

        for idx, (m_start, m_end, value, curr) in enumerate(matches):
            if curr and curr not in detected_currencies:
                detected_currencies.append(curr)

            # Bound context window between adjacent amounts in run-on speech transcripts
            prev_end = matches[idx - 1][1] if idx > 0 else 0
            next_start = matches[idx + 1][0] if idx + 1 < len(matches) else len(clause)
            window_start = max(prev_end, m_start - 40)
            window_end = min(next_start, m_end + 40)
            local_window = clause[window_start:window_end]

            is_total = bool(TOTAL_CONTEXT_RE.search(local_window))
            is_advance = bool(ADVANCE_CONTEXT_RE.search(local_window))
            is_remaining = bool(REMAINING_CONTEXT_RE.search(local_window))

            if is_total and not is_advance and not is_remaining:
                total_candidates.append(value)
            elif is_advance and not is_total:
                advance_candidates.append(value)
            elif is_remaining and not is_total:
                remaining_candidates.append(value)
            elif is_total:
                total_candidates.append(value)
            else:
                unclassified_candidates.append(value)

    warnings: list[str] = []
    ambiguous: list[str] = []

    unique_totals = list(dict.fromkeys(total_candidates))
    unique_unclassified = list(dict.fromkeys(unclassified_candidates))
    unique_advances = list(dict.fromkeys(advance_candidates))
    unique_remaining = list(dict.fromkeys(remaining_candidates))

    if len(unique_totals) > 1:
        warnings.append(f"Conflicting total prices mentioned: {', '.join(str(v) for v in unique_totals)}")
    if len(unique_unclassified) > 1 and not unique_totals:
        ambiguous.append("Multiple amounts mentioned without specifying which is the total price")
    if len(unique_advances) > 1:
        warnings.append("Multiple conflicting advance amounts mentioned")
    if len(unique_remaining) > 1:
        warnings.append("Multiple conflicting remaining amounts mentioned")
    if len(detected_currencies) > 1:
        warnings.append(f"Multiple currencies mentioned: {', '.join(detected_currencies)}")

    price = (
        unique_totals[0]
        if unique_totals
        else (unique_unclassified[0] if unique_unclassified else None)
    )
    advance_amount = unique_advances[0] if unique_advances else None
    explicit_remaining = unique_remaining[0] if unique_remaining else None

    if price is not None and price <= 0:
        warnings.append("Agreed price must be greater than zero")

    if advance_amount is not None and price is not None and advance_amount > price:
        warnings.append("Advance payment cannot exceed the total agreed price")

    if explicit_remaining is not None:
        remaining_amount = explicit_remaining
        if price is not None and advance_amount is not None:
            expected_remaining = round(price - advance_amount, 2)
            if abs(explicit_remaining - expected_remaining) > 0.01:
                warnings.append(
                    f"Advance ({advance_amount:g}) + remaining ({explicit_remaining:g}) does not match total price ({price:g})"
                )
    elif price is not None and advance_amount is not None and advance_amount <= price:
        remaining_amount = round(price - advance_amount, 2)
    else:
        remaining_amount = None

    return {
        "price": price,
        "currency": detected_currencies[0] if detected_currencies else None,
        "advance_amount": advance_amount,
        "remaining_amount": remaining_amount,
        "warnings": warnings,
        "ambiguous": ambiguous,
    }


def extract_price(text):
    return extract_payment_breakdown(text)["price"]


SPOKEN_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15,
    "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19, "twentieth": 20,
    "twenty-first": 21, "twenty first": 21, "twenty-second": 22, "twenty second": 22,
    "twenty-third": 23, "twenty third": 23, "twenty-fourth": 24, "twenty fourth": 24,
    "twenty-fifth": 25, "twenty fifth": 25, "twenty-sixth": 26, "twenty sixth": 26,
    "twenty-seventh": 27, "twenty seventh": 27, "twenty-eighth": 28, "twenty eighth": 28,
    "twenty-ninth": 29, "twenty ninth": 29, "thirtieth": 30,
    "thirty-first": 31, "thirty first": 31,
}

MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

MONTH_CANONICAL = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December",
}

ORDINAL_PATTERN = "|".join(
    sorted((re.escape(k) for k in SPOKEN_ORDINALS.keys()), key=len, reverse=True)
)
MONTH_PATTERN = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)


def _normalize_extracted_date_phrase(raw: str) -> str:
    """Format spoken ordinal dates cleanly (e.g. 'the fifteenth of December 2026' -> '15 December 2026')."""
    cleaned = re.sub(r"^\s*the\s+", "", raw.strip(), flags=re.IGNORECASE)

    # Spoken ordinal + 'of' + Month (+ optional year): e.g. 'fifteenth of December 2026'
    spoken_dm = re.fullmatch(
        rf"(?P<ord>{ORDINAL_PATTERN})\s+(?:of\s+)?(?P<month>{MONTH_PATTERN})(?:,?\s+(?P<year>\d{{4}}))?",
        cleaned,
        flags=re.IGNORECASE,
    )
    if spoken_dm:
        day = SPOKEN_ORDINALS[re.sub(r"\s+", " ", spoken_dm.group("ord").lower())]
        month_num = MONTH_NAMES[spoken_dm.group("month").lower()]
        year = f" {spoken_dm.group('year')}" if spoken_dm.group("year") else ""
        return f"{day} {MONTH_CANONICAL[month_num]}{year}"

    # Month + spoken ordinal (+ optional year): e.g. 'December fifteenth, 2026'
    spoken_md = re.fullmatch(
        rf"(?P<month>{MONTH_PATTERN})\s+(?:the\s+)?(?P<ord>{ORDINAL_PATTERN})(?:,?\s+(?P<year>\d{{4}}))?",
        cleaned,
        flags=re.IGNORECASE,
    )
    if spoken_md:
        day = SPOKEN_ORDINALS[re.sub(r"\s+", " ", spoken_md.group("ord").lower())]
        month_num = MONTH_NAMES[spoken_md.group("month").lower()]
        year = f", {spoken_md.group('year')}" if spoken_md.group("year") else ""
        return f"{MONTH_CANONICAL[month_num]} {day}{year}"

    # Numeric ordinal + 'of' + Month (+ optional year): e.g. '15th of December 2026' -> '15th of December 2026' or clean
    return re.sub(r"\s+", " ", cleaned)


def extract_deadline(text):
    weekdays = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
    day_token = rf"(?:\d{{1,2}}(?:st|nd|rd|th)?|{ORDINAL_PATTERN})"

    patterns = [
        # Preposition + weekday
        rf"\b(?:by|before|on|until)\s+((?:(?:this|next)\s+)?(?:{weekdays})(?:\s+(?:morning|afternoon|evening|night))?)\b",
        # Preposition + spoken/numeric day-of-month + month (+ optional year): 'by the fifteenth of December 2026', 'by 15th of December 2026', 'by 15 December 2026'
        rf"\b(?:by|before|on|until|due)\s+(?:the\s+)?({day_token}(?:\s+of)?\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?)\b",
        # Preposition + month + day (+ optional year): 'by December 15, 2026', 'by December fifteenth 2026'
        rf"\b(?:by|before|on|until|due)\s+((?:{MONTH_PATTERN})\s+(?:the\s+)?{day_token}(?:,?\s+\d{{4}})?)\b",
        # Preposition + relative/numeric date
        r"\b(?:by|before|within|on|until)\s+(tomorrow(?:\s+(?:morning|afternoon|evening|night))?|today|tonight|\d+\s+(?:days?|weeks?|months?)|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)\b",
        # Preposition + end of week/month or this/next week/month
        r"\b(?:by|before|within)\s+(?:the\s+)?(end\s+of\s+(?:this|the)\s+(?:week|month)|(?:this|next)\s+(?:week|month|weekend))\b",
        # Standalone explicit calendar dates (without requiring 'by/on'): '15th of December 2026', 'fifteenth of December 2026', '15 December 2026', 'December 15, 2026', '15/12/2026'
        rf"\b({day_token}\s+of\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?)\b",
        rf"\b((?:{ORDINAL_PATTERN})\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?)\b",
        rf"\b(\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?)\b",
        rf"\b((?:{MONTH_PATTERN})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b",
        r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b",
        rf"\b((?:this|next)\s+(?:{weekdays})(?:\s+(?:morning|afternoon|evening|night))?)\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return _normalize_extracted_date_phrase(match.group(1))

    return None


def extract_work_description(text):
    sentences = [s.strip() for s in re.split(r"[.!?]", text) if s.strip()]

    excluded = re.compile(
        r"\b(price|rupees?|rs\.?|inr|pay|payment|advance|remaining|balance|"
        r"complete|completion|deadline|monday|tuesday|wednesday|"
        r"thursday|friday|saturday|sunday|tomorrow|tonight|"
        r"materials|provide|supply)\b",
        re.IGNORECASE
    )

    candidates = [
        sentence
        for sentence in sentences
        if not excluded.search(sentence)
    ]
    if candidates:
        return candidates[0]

    # Single-sentence or mixed-clause fallback: take first sentence and strip trailing price/deadline phrases.
    first_sentence = sentences[0] if sentences else text
    run_on_split = re.split(
        r"\b(?:the\s+(?:agreed|total)\s+price|total\s+price|agreed\s+price|price\s+is|i\s+will\s+pay|he\s+will\s+complete|she\s+will\s+complete)\b",
        first_sentence,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    if len(run_on_split) > 1 and len(run_on_split[0].strip()) >= 5:
        first_sentence = run_on_split[0].strip()
    cleaned = re.sub(
        r"\b(?:for|at|with)?\s*(?:₹|rs\.?|inr|rupees?|\$|usd|€|eur|£|gbp)\s*[\d,\s]+(?:\.\d{1,2})?\b",
        "",
        first_sentence,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:for|at|with)?\s*[\d,]+(?:\.\d{1,2})?\s*(?:rupees?|rs\.?|inr|dollars?|usd|euros?|eur|pounds?|gbp)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:with\s+[\w\s]*advance|around|approx(?:imately)?|about)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        rf"\b(?:by|before|within|until|on)\s+(?:the\s+)?(?:tomorrow(?:\s+(?:morning|afternoon|evening|night))?|today|tonight|next\s+\w+|this\s+\w+|\d+\s+(?:days?|weeks?|months?)|(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:\s+(?:morning|afternoon|evening|night))?|(?:(?:\d{{1,2}}(?:st|nd|rd|th)?|{ORDINAL_PATTERN})(?:\s+of)?\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?)|(?:(?:{MONTH_PATTERN})\s+(?:the\s+)?(?:\d{{1,2}}(?:st|nd|rd|th)?|{ORDINAL_PATTERN})(?:,?\s+\d{{4}})?)|\d{{1,2}}[/-]\d{{1,2}}(?:[/-]\d{{2,4}})?)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b(?:soon|asap)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:for|at|with|advance)\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,.-")

    if len(cleaned) >= 5 and re.search(r"[a-zA-Z\u0900-\u0DFF]{3,}", cleaned):
        return cleaned
    return ""


def extract_payment_terms(text):
    term_patterns = [
        ("advance", r"\b(advance|upfront|deposit|token\s+amount)\b"),
        (
            "after completion",
            r"\b(after\s+completion|after\s+(?:the\s+)?work\s+is\s+(?:completed|done|finished)|once\s+(?:the\s+)?work\s+is\s+(?:completed|done))\b",
        ),
        ("on completion", r"\b(on\s+completion|upon\s+completion)\b"),
        ("half payment", r"\b(half\s+payment|50%|fifty\s+percent)\b"),
        ("installment", r"\b(installments?|milestone\s+payments?)\b"),
        ("cash", r"\b(cash)\b"),
        ("online payment", r"\b(online\s+payment|upi|gpay|phonepe|paytm|net\s*banking)\b"),
        ("bank transfer", r"\b(bank\s+transfer|neft|imps|rtgs)\b"),
    ]

    found = [
        label for label, pattern in term_patterns
        if re.search(pattern, text, re.IGNORECASE)
    ]

    return ", ".join(found) if found else None


def extract_responsibilities(text):
    sentences = re.split(r"[.!?]", text)
    keywords = [
        "responsible", "responsibility", "provides?", "supply", "supplies",
        "arranges?", "brings?", "delivers?", "materials", "tools",
    ]

    found = [
        sentence.strip()
        for sentence in sentences
        if sentence.strip() and any(
            re.search(rf"\b{word}\b", sentence, re.IGNORECASE)
            for word in keywords
        )
    ]

    return ". ".join(found) if found else None


def detect_ambiguities(text: str, price: float | None, deadline: str | None) -> list[str]:
    ambiguities: list[str] = []

    if re.search(r"\b(approx(?:imately)?|around|about|roughly|maybe|tentatively)\b", text, re.IGNORECASE):
        ambiguities.append("Approximate or tentative wording detected; confirm exact figures or dates")

    if price is None and re.search(r"\b(reasonable|market\s+rate|decide\s+later|negotiable|tbd)\b", text, re.IGNORECASE):
        ambiguities.append("Price is described vaguely rather than as an exact agreed figure")

    if deadline is None and re.search(r"\b(soon|asap|whenever|later|few\s+days|sometime|shortly)\b", text, re.IGNORECASE):
        ambiguities.append("Deadline is vague; specify a clear date or day")

    deadline_mentions = re.findall(
        rf"\b(?:by|before|on|until)\s+(?:the\s+)?(?:(?:this|next)\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|today|tonight|\d{{1,2}}[/-]\d{{1,2}}(?:[/-]\d{{2,4}})?|(?:\d{{1,2}}(?:st|nd|rd|th)?|{ORDINAL_PATTERN})(?:\s+of)?\s+(?:{MONTH_PATTERN})(?:,?\s+\d{{4}})?|(?:{MONTH_PATTERN})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)\b",
        text,
        re.IGNORECASE,
    )
    if len(set(m.lower() for m in deadline_mentions)) > 1:
        ambiguities.append("Multiple completion deadlines mentioned; confirm which deadline applies")

    return ambiguities


def validate_deadline_date(deadline: str | None) -> str | None:
    """Return an error message if deadline contains an invalid calendar date."""
    if not deadline:
        return None
    cleaned = deadline.strip()

    numeric_match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", cleaned)
    if numeric_match:
        day = int(numeric_match.group(1))
        month = int(numeric_match.group(2))
        year_raw = numeric_match.group(3)
        year = int(year_raw) + (2000 if year_raw and len(year_raw) == 2 else 0) if year_raw else 2026
        try:
            datetime(year, month, day)
        except ValueError:
            return f"Completion deadline '{deadline}' is not a valid calendar date"
        return None

    dm_match = re.fullmatch(
        rf"(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of)?\s+({MONTH_PATTERN})(?:,?\s+(\d{{4}}))?",
        cleaned,
        flags=re.IGNORECASE,
    )
    if dm_match:
        day = int(dm_match.group(1))
        month = MONTH_NAMES[dm_match.group(2).lower()]
        year = int(dm_match.group(3)) if dm_match.group(3) else 2026
        try:
            datetime(year, month, day)
        except ValueError:
            return f"Completion deadline '{deadline}' is not a valid calendar date"
        return None

    md_match = re.fullmatch(
        rf"({MONTH_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?",
        cleaned,
        flags=re.IGNORECASE,
    )
    if md_match:
        month = MONTH_NAMES[md_match.group(1).lower()]
        day = int(md_match.group(2))
        year = int(md_match.group(3)) if md_match.group(3) else 2026
        try:
            datetime(year, month, day)
        except ValueError:
            return f"Completion deadline '{deadline}' is not a valid calendar date"
        return None

    return None


@api_router.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "VOXPROOF API",
        "demo_mode": DEMO_MODE,
    }


@api_router.post("/demo/session")
def issue_demo_session(http_request: Request):
    client_ip = http_request.client.host if http_request.client else "unknown"
    check_rate_limit(client_ip)
    _, token = create_demo_session_token()
    return {"token": token, "demo_mode": DEMO_MODE}


@api_router.post("/agreements/extract")
def extract_agreement(
    request_body: TranscriptRequest,
    http_request: Request,
):
    client_ip = http_request.client.host if http_request.client else "unknown"
    check_rate_limit(client_ip)

    transcript = request_body.transcript.strip()

    work_description = extract_work_description(transcript)
    payment = extract_payment_breakdown(transcript)
    price = payment["price"]
    deadline = extract_deadline(transcript)
    payment_terms = extract_payment_terms(transcript)
    responsibilities = extract_responsibilities(transcript)

    ambiguous_terms = list(dict.fromkeys(
        payment["ambiguous"] + detect_ambiguities(transcript, price, deadline)
    ))
    validation_warnings = list(payment["warnings"])

    deadline_date_error = validate_deadline_date(deadline)
    if deadline_date_error:
        validation_warnings.append(deadline_date_error)

    if re.search(r"[\u0900-\u0DFF]", transcript) and (
        price is None or deadline is None or not work_description
    ):
        ambiguous_terms.append(
            "Non-English script detected. Automatic extraction currently interprets English phrasing reliably; please review and enter any missing fields manually."
        )

    missing_fields = []
    if not work_description:
        missing_fields.append("Work description")
    if price is None:
        missing_fields.append("Agreed price")
    if deadline is None:
        missing_fields.append("Completion deadline")
    if payment_terms is None:
        missing_fields.append("Payment terms")
    if responsibilities is None:
        missing_fields.append("Party responsibilities")

    ready_for_confirmation = (
        len(missing_fields) == 0
        and len(validation_warnings) == 0
        and len(ambiguous_terms) == 0
    )

    return {
        "transcript": transcript,
        "work_description": work_description,
        "price": price,
        "currency": payment["currency"],
        "advance_amount": payment["advance_amount"],
        "remaining_amount": payment["remaining_amount"],
        "deadline": deadline,
        "payment_terms": payment_terms,
        "responsibilities": responsibilities,
        "missing_fields": missing_fields,
        "ambiguous_terms": ambiguous_terms,
        "validation_warnings": validation_warnings,
        "ready_for_confirmation": ready_for_confirmation,
    }


@api_router.post("/agreements")
def save_agreement(
    request: AgreementRequest,
    http_request: Request,
    x_demo_token: str | None = Header(default=None),
):
    client_ip = http_request.client.host if http_request.client else "unknown"
    check_rate_limit(client_ip)

    workspace_id = resolve_demo_workspace(x_demo_token, require_valid=True)

    if not request.transcript.strip():
        raise HTTPException(status_code=400, detail="Transcript is required")

    if not request.work_description.strip():
        raise HTTPException(
            status_code=400,
            detail="Work description is required"
        )

    if request.price is not None and request.price <= 0:
        raise HTTPException(
            status_code=400,
            detail="Agreed price must be greater than zero"
        )

    deadline_date_error = validate_deadline_date(request.deadline)
    if deadline_date_error:
        raise HTTPException(status_code=400, detail=deadline_date_error)

    if (
        request.price is not None
        and request.advance_amount is not None
        and request.advance_amount > request.price
    ):
        raise HTTPException(
            status_code=400,
            detail="Advance payment cannot exceed agreed price"
        )

    if (
        request.price is not None
        and request.remaining_amount is not None
        and request.remaining_amount > request.price
    ):
        raise HTTPException(
            status_code=400,
            detail="Remaining payment cannot exceed agreed price"
        )

    if (
        request.price is not None
        and request.advance_amount is not None
        and request.remaining_amount is not None
        and abs((request.advance_amount + request.remaining_amount) - request.price) > 0.01
    ):
        raise HTTPException(
            status_code=400,
            detail="Advance payment and remaining payment must equal the agreed price"
        )

    remaining_amount = request.remaining_amount
    if (
        remaining_amount is None
        and request.price is not None
        and request.advance_amount is not None
    ):
        remaining_amount = round(request.price - request.advance_amount, 2)

    created_at = datetime.now(timezone.utc).isoformat()

    with db_session() as connection:
        cursor = connection.execute("""
            INSERT INTO agreements (
                transcript,
                work_description,
                price,
                currency,
                advance_amount,
                remaining_amount,
                deadline,
                payment_terms,
                responsibilities,
                status,
                language,
                created_at,
                updated_at,
                workspace_id,
                is_demo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            request.transcript.strip(),
            request.work_description.strip(),
            request.price,
            request.currency or "INR",
            request.advance_amount,
            remaining_amount,
            request.deadline,
            request.payment_terms,
            request.responsibilities,
            request.status,
            request.language or "en-IN",
            created_at,
            created_at,
            workspace_id,
            0,
        ))

        agreement_id = cursor.lastrowid

    logger.info("Agreement saved id=%s status=%s", agreement_id, request.status)

    return {
        "message": "Agreement saved successfully",
        "agreement_id": agreement_id,
        "status": request.status,
        "created_at": created_at,
    }


@api_router.get("/agreements")
def get_agreements(x_demo_token: str | None = Header(default=None)):
    workspace_id = resolve_demo_workspace(x_demo_token, require_valid=False)
    with db_session() as connection:
        if DEMO_MODE:
            if workspace_id:
                rows = connection.execute(
                    "SELECT * FROM agreements WHERE is_demo = 1 OR workspace_id = ? ORDER BY is_demo ASC, id DESC",
                    (workspace_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM agreements WHERE is_demo = 1 ORDER BY id DESC"
                ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM agreements WHERE is_demo = 0 OR is_demo IS NULL ORDER BY id DESC",
            ).fetchall()

    return [dict(row) for row in rows]


@api_router.get("/agreements/{agreement_id}")
def get_agreement(agreement_id: int, x_demo_token: str | None = Header(default=None)):
    if agreement_id < 1:
        raise HTTPException(status_code=404, detail="Agreement not found")

    workspace_id = resolve_demo_workspace(x_demo_token, require_valid=False)
    with db_session() as connection:
        if DEMO_MODE:
            if workspace_id:
                row = connection.execute(
                    "SELECT * FROM agreements WHERE id = ? AND (is_demo = 1 OR workspace_id = ?)",
                    (agreement_id, workspace_id),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM agreements WHERE id = ? AND is_demo = 1",
                    (agreement_id,),
                ).fetchone()
        else:
            row = connection.execute(
                "SELECT * FROM agreements WHERE id = ? AND (is_demo = 0 OR is_demo IS NULL)",
                (agreement_id,),
            ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Agreement not found")

    return dict(row)


@api_router.patch("/agreements/{agreement_id}")
def update_agreement(
    agreement_id: int,
    request: AgreementUpdateRequest,
    x_demo_token: str | None = Header(default=None),
):
    if agreement_id < 1:
        raise HTTPException(status_code=404, detail="Agreement not found")

    workspace_id = resolve_demo_workspace(x_demo_token, require_valid=True)

    with db_session() as connection:
        existing = connection.execute(
            "SELECT * FROM agreements WHERE id = ?",
            (agreement_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Agreement not found")

        existing_dict = dict(existing)
        if DEMO_MODE:
            if existing_dict.get("is_demo"):
                raise HTTPException(status_code=403, detail="Demo sample records are read-only")
            if existing_dict.get("workspace_id") != workspace_id:
                raise HTTPException(status_code=404, detail="Agreement not found")
        elif existing_dict.get("is_demo"):
            raise HTTPException(status_code=403, detail="Demo sample records are read-only")

        updates = request.model_dump(exclude_unset=True)
        if "work_description" in updates and not updates["work_description"]:
            raise HTTPException(status_code=400, detail="Work description cannot be empty")

        if "deadline" in updates:
            deadline_date_error = validate_deadline_date(updates["deadline"])
            if deadline_date_error:
                raise HTTPException(status_code=400, detail=deadline_date_error)

        merged_price = updates.get("price", existing_dict["price"])
        if "price" in updates and merged_price is not None and merged_price <= 0:
            raise HTTPException(status_code=400, detail="Agreed price must be greater than zero")

        merged_advance = updates.get("advance_amount", existing_dict["advance_amount"])
        if merged_price is not None and merged_advance is not None and merged_advance > merged_price:
            raise HTTPException(status_code=400, detail="Advance payment cannot exceed agreed price")

        if (
            ("price" in updates or "advance_amount" in updates)
            and "remaining_amount" not in updates
            and merged_price is not None
            and merged_advance is not None
        ):
            updates["remaining_amount"] = round(merged_price - merged_advance, 2)

        merged_remaining = updates.get("remaining_amount", existing_dict["remaining_amount"])
        if merged_price is not None and merged_remaining is not None and merged_remaining > merged_price:
            raise HTTPException(status_code=400, detail="Remaining payment cannot exceed agreed price")
        if (
            merged_price is not None
            and merged_advance is not None
            and merged_remaining is not None
            and abs((merged_advance + merged_remaining) - merged_price) > 0.01
        ):
            raise HTTPException(
                status_code=400,
                detail="Advance payment and remaining payment must equal the agreed price"
            )

        if not updates:
            return existing_dict

        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
        values = list(updates.values()) + [agreement_id]
        connection.execute(
            f"UPDATE agreements SET {set_clause} WHERE id = ?",
            values,
        )
        row = connection.execute(
            "SELECT * FROM agreements WHERE id = ?",
            (agreement_id,)
        ).fetchone()

    logger.info("Agreement updated id=%s", agreement_id)
    return dict(row)


@api_router.delete("/agreements/{agreement_id}")
def delete_agreement(agreement_id: int, x_demo_token: str | None = Header(default=None)):
    if agreement_id < 1:
        raise HTTPException(status_code=404, detail="Agreement not found")

    workspace_id = resolve_demo_workspace(x_demo_token, require_valid=True)

    with db_session() as connection:
        existing = connection.execute(
            "SELECT id, workspace_id, is_demo FROM agreements WHERE id = ?",
            (agreement_id,),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="Agreement not found")
        if DEMO_MODE:
            if existing["is_demo"]:
                raise HTTPException(status_code=403, detail="Demo sample records are read-only")
            if existing["workspace_id"] != workspace_id:
                raise HTTPException(status_code=404, detail="Agreement not found")
        elif existing["is_demo"]:
            raise HTTPException(status_code=403, detail="Demo sample records are read-only")

        cursor = connection.execute(
            "DELETE FROM agreements WHERE id = ?",
            (agreement_id,)
        )

    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Agreement not found")

    logger.info("Agreement deleted id=%s", agreement_id)
    return {
        "message": "Agreement deleted successfully",
        "agreement_id": agreement_id,
    }


# Expose all API routes both at root (local dev & Docker nginx rewrite) and under /api (same-origin deployments)
app.include_router(api_router)
app.include_router(api_router, prefix="/api")

if SERVE_FRONTEND and FRONTEND_DIST_DIR.is_dir():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    def serve_frontend_root():
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

    @app.get("/{full_path:path}")
    def serve_frontend_spa(full_path: str):
        if full_path.startswith("api/") or full_path in {"api", "docs", "openapi.json", "redoc"}:
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST_DIR.resolve())):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))
else:
    @app.get("/")
    def home():
        return {
            "message": "VOXPROOF backend is running",
            "status": "success",
            "demo_mode": DEMO_MODE,
        }
