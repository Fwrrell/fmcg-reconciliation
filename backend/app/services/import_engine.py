import hashlib
import io
import logging
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app import db
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoEntri
from app.models.user import Division
from app.services.importers.fcid_importer import parse_fcid_excel
from app.services.importers.retur_importer import parse_retur_pdf
from app.services.importers.vermis_importer import parse_vermis_zip
from app.services.promo_service import PromoService
from app.utils.money import calculate_dpp, normalize_promo_code

logger = logging.getLogger(__name__)

NORMALIZE_FILE_TYPE: Dict[str, str] = {
    "FCID_MONITORING": "PROMO_FCID",
    "VERMIS_GT": "PROMO_VERMIS",
    "RETUR_DIGITAL": "NOTA_RETUR",
    "PROMO_FCID": "PROMO_FCID",
    "PROMO_BP": "PROMO_BP",
    "PROMO_VERMIS": "PROMO_VERMIS",
    "NOTA_RETUR": "NOTA_RETUR",
}


def normalize_file_type(raw_type: Optional[str]) -> str:
    """Mengembalikan format kanonikal untuk tipe file impor."""
    if not raw_type:
        return "PROMO_FCID"
    clean = str(raw_type).strip().upper()
    return NORMALIZE_FILE_TYPE.get(clean, clean)


def detect_file_type(filename: str, file_bytes: bytes) -> str:
    """Mendeteksi jenis file secara otomatis dari magic bytes dan struktur internal dokumen."""
    lower_name = filename.lower()

    # Cek ZIP (bisa berupa ZIP vermis atau XLSX karena xlsx berbasis zip)
    if file_bytes.startswith(b"PK\x03\x04") or lower_name.endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
                names = z.namelist()
                # Jika XLSX internal (berisi xl/workbook.xml)
                if any(n.startswith("xl/") for n in names):
                    return "PROMO_FCID"
                # Jika ZIP vermis (berisi BP*.pdf, EXL*.xlsx, atau KW*.pdf)
                if any("bp" in n.lower() or "exl" in n.lower() or "vermis" in n.lower() for n in names):
                    return "PROMO_VERMIS"
                if lower_name.endswith(".zip"):
                    return "PROMO_VERMIS"
        except Exception:
            pass

    # Cek PDF
    if file_bytes.startswith(b"%PDF") or lower_name.endswith(".pdf"):
        # Deteksi apakah nota retur / removal
        text_sample = file_bytes[:4000].decode("latin-1", errors="ignore").lower()
        if "retur" in text_sample or "removal" in text_sample or "retur" in lower_name or "removal" in lower_name:
            return "NOTA_RETUR"
        if "bp" in text_sample or "pid" in text_sample or "program" in text_sample:
            return "PROMO_BP"
        return "NOTA_RETUR"

    # Default XLSX
    if lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
        return "PROMO_FCID"

    return "PROMO_FCID"


def create_staging_batch(
    division_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    file_bytes: bytes,
    forced_file_type: Optional[str] = None,
    forced_jenis_promo: Optional[str] = None,
) -> ImportBatch:
    """Mem-parse file ke dalam tabel staging (import_batch dan import_row) sebelum diposting."""
    raw_type = forced_file_type or detect_file_type(filename, file_bytes)
    file_type = normalize_file_type(raw_type)
    file_hash = hashlib.sha256(file_bytes).hexdigest()

    # Dapatkan kode divisi untuk penamaan bucket
    division = db.session.get(Division, division_id)
    division_code = division.code if division else "DIV"

    # Only Excel types are accepted in the active upload flow
    parsed_payload: Dict[str, Any] = {}
    if file_type in ["PROMO_FCID", "PROMO_BP"]:
        parsed_payload = parse_fcid_excel(file_bytes, filename)
    elif file_type in ["PROMO_VERMIS", "NOTA_RETUR"]:
        raise ValueError(
            f"Tipe file '{file_type}' tidak diizinkan pada alur upload ini. "
            "Hanya file Excel (FCID_MONITORING atau PROMO_FCID) yang dapat diimpor."
        )
    else:
        parsed_payload = parse_fcid_excel(file_bytes, filename)

    if forced_jenis_promo:
        clean_jenis = forced_jenis_promo.strip()
        if clean_jenis:
            if "master_promos" in parsed_payload:
                for p in parsed_payload["master_promos"]:
                    p["jenis_promo"] = clean_jenis
            if "master_promo" in parsed_payload and isinstance(parsed_payload["master_promo"], dict):
                parsed_payload["master_promo"]["jenis_promo"] = clean_jenis
            if "entries" in parsed_payload:
                for e in parsed_payload["entries"]:
                    e["jenis_promo"] = clean_jenis

    # Buat Batch Staging
    batch = ImportBatch(
        division_id=division_id,
        created_by=user_id,
        file_type=file_type,
        filename=filename,
        file_hash=file_hash,
        status="STAGED",
        summary=parsed_payload.get("summary") or {},
    )
    db.session.add(batch)
    db.session.flush()

    rows_to_insert: List[ImportRow] = []

    # Jika file tipe FCID (hanya daftar master promo)
    if "master_promos" in parsed_payload:
        for p in parsed_payload["master_promos"]:
            row = ImportRow(
                batch_id=batch.id,
                row_index=p["row_index"],
                raw_data=p.get("raw_data") or {},
                parsed_data=p,
                validation_status="VALID",
            )
            rows_to_insert.append(row)

    # Jika file tipe Vermis / Nota Retur (memiliki master_promo dan daftar entries)
    elif "entries" in parsed_payload:
        master_info = parsed_payload.get("master_promo") or {}
        for e in parsed_payload["entries"]:
            parsed_row_data = {
                "master_promo": master_info,
                "entry": e,
            }
            row = ImportRow(
                batch_id=batch.id,
                row_index=e["row_index"],
                raw_data=e.get("raw_data") or {},
                parsed_data=parsed_row_data,
                validation_status="VALID",
            )
            rows_to_insert.append(row)

    db.session.bulk_save_objects(rows_to_insert)

    batch.total_rows = len(rows_to_insert)
    batch.valid_rows = len(rows_to_insert)
    batch.warning_rows = 0
    batch.error_rows = 0

    db.session.commit()
    return batch


def post_staging_batch(batch_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
    """Mengeksekusi posting baris staging ke tabel promo dan promo_entri secara atomik."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")

    # Dukungan Re-Posting: Izinkan posting jika status STAGED / VALIDATED,
    # ATAU jika berstatus POSTED tetapi belum ada master promo/entri yang tersimpan
    # (created_promos == 0 dan created_entries == 0 akibat issue mismatch sebelumnya)
    is_empty_posted = False
    if batch.status == "POSTED":
        summary = batch.summary or {}
        created_promos = summary.get("created_promos", 0)
        created_entries = summary.get("created_entries", 0)
        if created_promos == 0 and created_entries == 0:
            is_empty_posted = True
            logger.info(
                "Batch %s berstatus POSTED namun belum menghasilkan master promo / entri (0 promo, 0 entri). Mengizinkan re-posting.",
                batch.id,
            )

    if batch.status not in ["STAGED", "VALIDATED"] and not is_empty_posted:
        raise ValueError(f"Batch berstatus {batch.status} tidak dapat diposting.")

    rows: List[ImportRow] = (
        ImportRow.query.filter_by(batch_id=batch.id, is_ignored=False)
        .order_by(ImportRow.row_index.asc())
        .all()
    )

    created_promos_count = 0
    created_entries_count = 0

    target_file_type = normalize_file_type(batch.file_type)

    # Fallback cerdas: jika tipe belum kanonikal / tidak dikenal, periksa sampel baris staging
    if target_file_type not in ["PROMO_FCID", "PROMO_BP", "PROMO_VERMIS", "NOTA_RETUR"]:
        if rows:
            first_parsed = rows[0].parsed_data or {}
            if "kode_promo" in first_parsed and "nama_promo" in first_parsed:
                logger.warning(
                    "Fallback cerdas: Mengidentifikasi batch %s (tipe: '%s') sebagai PROMO_FCID karena root memuat kode_promo & nama_promo.",
                    batch.id,
                    batch.file_type,
                )
                target_file_type = "PROMO_FCID"
            elif "master_promo" in first_parsed and "entry" in first_parsed:
                jenis = (first_parsed.get("master_promo") or {}).get("jenis_promo", "")
                if str(jenis).upper() in ["RETUR", "REMOVAL"]:
                    target_file_type = "NOTA_RETUR"
                else:
                    target_file_type = "PROMO_VERMIS"

    # Perbarui file_type pada batch ke bentuk kanonikal
    if batch.file_type != target_file_type:
        batch.file_type = target_file_type

    # 1. Kasus PROMO_FCID (ON INVOICE) -> Hanya membuat Master Promo (Q1)
    if target_file_type in ["PROMO_FCID", "PROMO_BP", "FCID_MONITORING"]:
        for r in rows:
            data = r.parsed_data
            promo_payload = {
                "division_id": batch.division_id,
                "kode_promo": data["kode_promo"],
                "nama_promo": data["nama_promo"],
                "jenis_promo": data.get("jenis_promo") or "ON_INVOICE",
                "periode_type": data.get("periode_type") or "MONTH",
                "periode_start": data.get("periode_start"),
                "periode_end": data.get("periode_end"),
                "budget_gross": data.get("budget_gross"),
                "budget_dpp": data.get("budget_dpp"),
                "budget_soft": data.get("budget_soft"),
                "status": "APPROVED",
            }
            promo = PromoService.get_or_create_promo(promo_payload, user_id)
            if hasattr(promo, "budget_soft") and data.get("budget_soft") is not None:
                promo.budget_soft = float(data["budget_soft"])
            r.resolved_promo_id = promo.id
            created_promos_count += 1

    # 2. Kasus PROMO_VERMIS (CASH / OFF INVOICE KINO GT) -> Master Promo + N Entri
    elif target_file_type in ["PROMO_VERMIS", "VERMIS_GT"]:
        # Resolve master promo dulu
        if rows:
            sample_master = rows[0].parsed_data.get("master_promo") or {}
            promo_payload = {
                "division_id": batch.division_id,
                "kode_promo": sample_master["kode_promo"],
                "nama_promo": sample_master["nama_promo"],
                "jenis_promo": sample_master.get("jenis_promo") or "CASH",
                "periode_type": sample_master.get("periode_type") or "RANGE",
                "periode_start": sample_master.get("periode_start"),
                "periode_end": sample_master.get("periode_end"),
                "budget_gross": sample_master.get("budget_gross"),
                "budget_dpp": sample_master.get("budget_dpp"),
                "status": "APPROVED",
            }
            promo = PromoService.get_or_create_promo(promo_payload, user_id)
            created_promos_count = 1

            for r in rows:
                entry_data = r.parsed_data.get("entry") or {}
                entri = PromoEntri(
                    promo_id=promo.id,
                    division_id=batch.division_id,
                    outlet_name=entry_data.get("outlet_name"),
                    outlet_code=entry_data.get("outlet_code"),
                    no_dokumen=entry_data.get("no_dokumen"),
                    nominal=float(entry_data.get("nominal") or 0.0),
                    kriteria=entry_data.get("kriteria") or "CASH",
                    source="IMPORT",
                    status="SUBMITTED",
                    created_by=user_id,
                    submitted_at=datetime.now(timezone.utc),
                    provenance={
                        "import_batch_id": str(batch.id),
                        "filename": batch.filename,
                        "source": "VERMIS_ZIP",
                    },
                )
                db.session.add(entri)
                r.resolved_promo_id = promo.id
                created_entries_count += 1

    # 3. Kasus NOTA_RETUR (RETUR / REMOVAL) -> Bucket Bulanan + Entri (Q2/Q3)
    elif target_file_type in ["NOTA_RETUR", "RETUR_DIGITAL"]:
        if rows:
            sample_master = rows[0].parsed_data.get("master_promo") or {}
            promo_payload = {
                "division_id": batch.division_id,
                "kode_promo": sample_master["kode_promo"],
                "nama_promo": sample_master["nama_promo"],
                "jenis_promo": sample_master.get("jenis_promo") or "RETUR",
                "periode_type": "MONTH",
                "periode_month": sample_master.get("periode_month"),
                "budget_gross": sample_master.get("budget_gross"),
                "budget_dpp": sample_master.get("budget_dpp"),
                "status": "APPROVED",
            }
            promo = PromoService.get_or_create_promo(promo_payload, user_id)
            created_promos_count = 1

            for r in rows:
                entry_data = r.parsed_data.get("entry") or {}
                tgl_dt = None
                if entry_data.get("tgl_dokumen"):
                    try:
                        tgl_dt = datetime.fromisoformat(entry_data["tgl_dokumen"])
                    except Exception:
                        pass

                entri = PromoEntri(
                    promo_id=promo.id,
                    division_id=batch.division_id,
                    outlet_name=entry_data.get("outlet_name"),
                    no_dokumen=entry_data.get("no_dokumen"),
                    tgl_dokumen=tgl_dt,
                    nominal=float(entry_data.get("nominal") or 0.0),
                    kriteria=entry_data.get("kriteria") or "NOTA_RETUR",
                    source="IMPORT",
                    status="SUBMITTED",
                    created_by=user_id,
                    submitted_at=datetime.now(timezone.utc),
                    provenance={
                        "import_batch_id": str(batch.id),
                        "filename": batch.filename,
                        "source": "NOTA_RETUR_PDF",
                    },
                )
                db.session.add(entri)
                r.resolved_promo_id = promo.id
                created_entries_count += 1

    else:
        raise ValueError(f"Tipe berkas '{batch.file_type}' tidak dikenali untuk diposting.")

    batch.status = "POSTED"
    batch.posted_at = datetime.now(timezone.utc)
    batch.summary = {
        **(batch.summary or {}),
        "created_promos": created_promos_count,
        "created_entries": created_entries_count,
        "posted_by": str(user_id),
    }

    db.session.commit()

    return {
        "batch_id": str(batch.id),
        "status": "POSTED",
        "created_promos": created_promos_count,
        "created_entries": created_entries_count,
    }


def cancel_staging_batch(batch_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
    """Membatalkan batch staging yang belum diposting."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")

    if batch.status == "POSTED":
        raise ValueError("Batch yang sudah diposting tidak dapat dibatalkan.")

    batch.status = "CANCELLED"
    db.session.commit()
    return {"batch_id": str(batch.id), "status": "CANCELLED"}
