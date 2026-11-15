import uuid
from datetime import datetime, timezone

from app import db
from app.adapters.deepseek import extract_document_with_ai
from app.models.intake import IntakeItem
from app.parsers.filename import parse_filename
from app.parsers.values import normalize_code, parse_amount, parse_date, parse_period
from app.utils.upload import extract_crop_images

CONFIDENCE_REVIEW_THRESHOLD = 0.75
HANDWRITING_CONFIDENCE_CAP = 0.5
FILENAME_CONFIDENCE = 0.95

VISION_FIELDS = (
    "no_dokumen",
    "nama_promo",
    "periode_teks",
    "tgl_dokumen",
    "outlet_name",
    "pembayar",
)


def _clean_text(value):
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in {"", "null", "none", "n/a", "-"}:
        return None
    return text


def evaluate_status(draft, provenance):
    """Tentukan status item dari isi draft. Dipakai saat scan dan saat kurasi."""
    reasons = []

    if draft.get("nominal") is None:
        reasons.append("Nominal tidak terbaca.")
    if not draft.get("kode_promo"):
        reasons.append("Kode promo tidak dikenali.")

    checked = [
        entry.get("confidence", 0)
        for key, entry in (provenance or {}).items()
        if key in {"kode_promo", "nominal", "nama_promo"}
        and entry.get("value") not in (None, "")
    ]
    confidence_min = min(checked) if checked else 0.0

    if checked and confidence_min < CONFIDENCE_REVIEW_THRESHOLD:
        reasons.append(
            f"Keyakinan terendah {confidence_min:.2f} di bawah ambang "
            f"{CONFIDENCE_REVIEW_THRESHOLD:.2f}."
        )

    return ("NEED_REVIEW" if reasons else "EXTRACTED"), reasons, confidence_min


class IntakeService:
    @staticmethod
    def _mark_failed(item_id, message):
        # commit terpisah supaya error asli tidak tertutupi
        db.session.rollback()
        try:
            item = db.session.get(IntakeItem, item_id)
            if item is None:
                return
            item.status = "FAILED"
            item.attempt = (item.attempt or 0) + 1
            item.last_error = message[:1000]
            item.updated_at = datetime.now(timezone.utc)
            db.session.commit()
        except Exception:
            db.session.rollback()

    @staticmethod
    def process_extracted_document(item_id, file_path, mime_type, original_filename):
        item = db.session.get(IntakeItem, item_id)
        if item is None:
            raise ValueError(f"IntakeItem {item_id} tidak ditemukan.")

        if item.status in {"SUBMITTED", "CANCELLED"}:
            raise ValueError(f"Item berstatus {item.status} tidak bisa diproses ulang.")

        item.status = "PROCESSING"
        item.attempt = (item.attempt or 0) + 1
        item.updated_at = datetime.now(timezone.utc)
        db.session.commit()

        try:
            images, doc_meta = extract_crop_images(file_path, mime_type)
            ai_result = extract_document_with_ai(images)
        except Exception as exc:
            IntakeService._mark_failed(item_id, f"Gagal memproses dokumen: {exc}")
            raise

        meta = ai_result.get("_meta") or {}
        field_conf = ai_result.get("field_confidence")
        if not isinstance(field_conf, dict):
            field_conf = {}

        def conf(field):
            value = field_conf.get(field)
            if isinstance(value, (int, float)):
                return max(0.0, min(1.0, float(value)))
            return 0.0

        draft = {}
        provenance = {}

        # kode promo: nama file dulu, tulisan tangan hanya cadangan
        parsed = parse_filename(original_filename)
        if parsed.get("kode_promo"):
            draft["kode_promo"] = parsed["kode_promo"]
            provenance["kode_promo"] = {
                "value": parsed["kode_promo"],
                "normalized": normalize_code(parsed["kode_promo"]),
                "source": "FILENAME",
                "confidence": FILENAME_CONFIDENCE,
            }
        else:
            handwritten = _clean_text(ai_result.get("kode_promo"))
            draft["kode_promo"] = handwritten
            provenance["kode_promo"] = {
                "value": handwritten,
                "normalized": normalize_code(handwritten),
                "source": "VISION_HANDWRITING",
                "confidence": min(conf("kode_promo"), HANDWRITING_CONFIDENCE_CAP),
            }

        if parsed.get("kriteria"):
            draft["kriteria"] = parsed["kriteria"]
            provenance["kriteria"] = {
                "value": parsed["kriteria"],
                "source": "FILENAME",
                "confidence": 0.9,
            }
        else:
            draft["kriteria"] = _clean_text(ai_result.get("kriteria"))
            provenance["kriteria"] = {
                "value": draft["kriteria"],
                "source": "VISION",
                "confidence": conf("kriteria"),
            }

        for field in VISION_FIELDS:
            draft[field] = _clean_text(ai_result.get(field))
            provenance[field] = {
                "value": draft[field],
                "source": "VISION",
                "confidence": conf(field),
            }

        period = parse_period(draft.get("periode_teks"))
        draft.update(period)
        if any(period.values()):
            provenance["periode"] = {
                "value": {key: value for key, value in period.items() if value},
                "source": "DERIVED",
                "confidence": conf("periode_teks"),
            }

        draft["nominal"] = parse_amount(ai_result.get("nominal"))
        provenance["nominal"] = {
            "value": draft["nominal"],
            "raw": ai_result.get("nominal"),
            "source": "VISION",
            "confidence": conf("nominal"),
        }

        draft["nominal_terbilang"] = _clean_text(ai_result.get("nominal_terbilang"))
        parsed_date = parse_date(draft.get("tgl_dokumen"))
        draft["tgl_dokumen"] = parsed_date.isoformat() if parsed_date else None
        draft["dokumen_tipe"] = _clean_text(ai_result.get("dokumen_tipe"))
        draft["catatan"] = _clean_text(ai_result.get("catatan"))
        draft["_doc"] = doc_meta

        is_kwitansi = ai_result.get("is_kwitansi") is True
        status, reasons, confidence_min = evaluate_status(draft, provenance)

        if not is_kwitansi:
            status = "FAILED"
            reasons = ["Dokumen terdeteksi bukan kwitansi."] + reasons

        item.draft = draft
        item.provenance = provenance
        item.raw_extraction = ai_result
        item.prompt_version = meta.get("prompt_version")
        item.latency_ms = meta.get("latency_ms")
        item.tokens_in = meta.get("tokens_in")
        item.tokens_out = meta.get("tokens_out")
        item.status = status
        item.confidence_min = confidence_min
        item.last_error = "; ".join(reasons) if reasons else None
        item.updated_at = datetime.now(timezone.utc)

        db.session.commit()
        return item
