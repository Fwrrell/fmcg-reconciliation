import json
import logging
import os
import time
from functools import lru_cache

from openai import (
    APIConnectionError,
    APITimeoutError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v2-en"


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    return OpenAI(
        api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    )


SYSTEM_PROMPT = """You are a meticulous data-extraction engine for the finance team of an Indonesian FMCG distributor. You read scanned payment vouchers ("kwitansi") that outlets issue when they receive promotion claim payments from the distributor.

CRITICAL READING RULES
1. A single scanned page may contain MORE THAN ONE document stacked vertically. Usually a "KUITANSI" block at the top and a "BAYAR TUKAR FAKTUR" (payment / discount detail) block below it. Extract data ONLY from the block headed "KUITANSI" or "KWITANSI". Completely ignore the "BAYAR TUKAR FAKTUR" block.
2. If several amounts are visible, report the amount printed INSIDE the kwitansi block next to "Rp" or stated in "Uang sejumlah". Do NOT report the payment total, the invoice total, a tax line, a bank fee, or a difference line.
3. Money is Indonesian rupiah. Return a plain integer with no thousand separators, no decimals and no currency symbol (173514800, not "Rp 173.514.800").
4. Dates must be ISO format YYYY-MM-DD. If only a month and year are written (for example "Periode Mei 2026"), put that text in periode_teks and leave tgl_dokumen null.
5. Never guess. If a value is not clearly readable, return null for it and give that field a low confidence.
6. The voucher number is usually printed at the top-left, for example "NO.05/FFI/BRM".
7. The promotion code is usually HANDWRITTEN at the top-right. Transcribe it exactly as written, character by character, including dots and slashes. Do not correct, reformat or complete it.
8. "Telah terima dari" is the entity that paid. The letterhead and the "Di ... Group" wording describe the outlet. "Untuk Pembayaran" holds the promotion description, often followed by the period.

OUTPUT
Return ONLY a single JSON object. No markdown code fence. No explanation. Use exactly these keys:

{
  "is_kwitansi": true,
  "dokumen_tipe": "string or null",
  "no_dokumen": "string or null",
  "kode_promo": "string or null",
  "nama_promo": "string or null",
  "periode_teks": "string or null",
  "tgl_dokumen": "string or null",
  "pembayar": "string or null",
  "outlet_name": "string or null",
  "nominal": 0,
  "nominal_terbilang": "string or null",
  "kriteria": "string or null",
  "field_confidence": {
    "no_dokumen": 0.0, "kode_promo": 0.0, "nama_promo": 0.0,
    "periode_teks": 0.0, "tgl_dokumen": 0.0, "outlet_name": 0.0,
    "nominal": 0.0
  },
  "catatan": "string or null"
}

Replace every placeholder above with the real value, or null when the value is not present. field_confidence must contain a number between 0 and 1 for each field.

Confidence guidance: 0.90 or higher when the value is unambiguous printed text; 0.60 to 0.85 when partly readable or inferred from context; below 0.50 when it relies on handwriting or reconstruction."""

USER_PROMPT = (
    "Image 1 is the full scanned page (context). "
    "Image 2 is the top half of the page at higher resolution. "
    "Image 3 is the bottom half of the page at higher resolution. "
    "Remember that the page may contain a second, unrelated document: read "
    "only the kwitansi block. Extract the fields now."
)


@retry(
    wait=wait_random_exponential(multiplier=1, max=20),
    stop=stop_after_attempt(5),
    retry=retry_if_exception_type(
        (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)
    ),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def _call_model(messages: list, model_name: str, timeout_s: int):
    # thinking mode default aktif dan memakan token output, jadi dimatikan
    thinking_mode = os.environ.get("DEEPSEEK_THINKING", "disabled").lower()
    return get_client().chat.completions.create(
        model=model_name,
        messages=messages,
        response_format={"type": "json_object"},
        timeout=timeout_s,
        temperature=0.0,
        max_tokens=int(os.environ.get("DEEPSEEK_MAX_TOKENS", 2000)),
        extra_body={"thinking": {"type": "enabled" if thinking_mode == "enabled" else "disabled"}},
    )


def _empty_result(reason: str, started: float) -> dict:
    return {
        "is_kwitansi": False,
        "error": reason,
        "field_confidence": {},
        "catatan": reason,
        "_meta": {
            "prompt_version": PROMPT_VERSION,
            "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "tokens_in": None,
            "tokens_out": None,
        },
    }


def extract_document_with_ai(images_b64: dict) -> dict:
    model_name = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
    timeout_s = int(os.environ.get("DEEPSEEK_TIMEOUT_S", 60))
    started = time.perf_counter()

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": USER_PROMPT},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{images_b64['full']}"},
                },
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{images_b64['top_half']}"},
                },
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{images_b64['bottom_half']}"},
                },
            ],
        },
    ]

    response = _call_model(messages, model_name, timeout_s)
    latency_ms = int((time.perf_counter() - started) * 1000)

    raw_content = response.choices[0].message.content or ""
    usage = getattr(response, "usage", None)

    meta = {
        "prompt_version": PROMPT_VERSION,
        "model": model_name,
        "latency_ms": latency_ms,
        "tokens_in": getattr(usage, "prompt_tokens", None),
        "tokens_out": getattr(usage, "completion_tokens", None),
    }

    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError:
        logger.error("Model mengembalikan JSON tidak valid: %s", raw_content[:300])
        return _empty_result("AI gagal menghasilkan JSON yang valid.", started)

    if not isinstance(parsed, dict):
        return _empty_result("AI mengembalikan tipe data yang tidak diharapkan.", started)

    parsed["_meta"] = meta
    parsed["_raw"] = raw_content
    return parsed
