import hashlib
import io
import logging
import re
import uuid
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from app import db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.cn import CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoCodeAlias, PromoEntri
from app.models.user import Division
from app.services.budget_service import (
    ACTIVE_STATUSES,
    sync_auto_promo_budget,
    sync_promo_visibility,
    validate_entri_budget,
)
from app.services.cn_usage_service import CnUsageService
from app.services.importers.br4_importer import parse_br4_excel
from app.services.importers.fcid_importer import parse_fcid_excel
from app.services.importers.kwitansi_importer import parse_kwitansi_excel
from app.services.importers.retur_importer import parse_retur_pdf
from app.services.importers.vermis_importer import parse_vermis_zip
from app.services.promo_service import PromoService
from app.utils.money import calculate_dpp, normalize_promo_code, quantize_money
from app.utils.normalizer import normalize_cn_no, normalize_do_no

logger = logging.getLogger(__name__)

NORMALIZE_FILE_TYPE: Dict[str, str] = {
    "FCID_MONITORING": "PROMO_FCID",
    "VERMIS_GT": "PROMO_VERMIS",
    "RETUR_DIGITAL": "NOTA_RETUR",
    "PROMO_FCID": "PROMO_FCID",
    "PROMO_BP": "PROMO_BP",
    "PROMO_VERMIS": "PROMO_VERMIS",
    "NOTA_RETUR": "NOTA_RETUR",
    "CN_BR4": "CN_BR4",
    "KWITANSI_BP": "KWITANSI_BP",
    "KWITANSI_FFI": "KWITANSI_BP",
    "PROMO_KWITANSI": "KWITANSI_BP",
}

FCID_FILE_TYPES = {"PROMO_FCID", "PROMO_BP", "FCID_MONITORING"}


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
    if file_type == "CN_BR4":
        parsed_payload = parse_br4_excel(file_bytes, filename)
    elif file_type == "KWITANSI_BP":
        parsed_payload = parse_kwitansi_excel(
            file_bytes, filename, default_jenis_promo=forced_jenis_promo
        )
    elif file_type in ["PROMO_FCID", "PROMO_BP"]:
        parsed_payload = parse_fcid_excel(
            file_bytes, filename, jenis_promo=forced_jenis_promo
        )
    elif file_type in ["PROMO_VERMIS", "NOTA_RETUR"]:
        raise ValueError(
            f"Tipe file '{file_type}' tidak diizinkan pada alur upload ini. "
            "Hanya file Excel (FCID_MONITORING, PROMO_FCID, atau KWITANSI_BP) yang dapat diimpor."
        )
    else:
        parsed_payload = parse_fcid_excel(
            file_bytes, filename, jenis_promo=forced_jenis_promo
        )

    if forced_jenis_promo and file_type != "KWITANSI_BP":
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
        locked_promos = _existing_locked_promo_map(division_id)
        for p in parsed_payload["master_promos"]:
            kode_norm = normalize_promo_code(p.get("kode_promo") or "")
            locked_existing = locked_promos.get(kode_norm) if kode_norm else None
            raw_bg = p.get("budget_gross")
            has_positive_budget = raw_bg is not None and Decimal(str(raw_bg)) > Decimal("0")

            if locked_existing is not None:
                val_status = "WARNING"
                val_msg = (
                    f"Program {locked_existing.kode_promo} sudah memiliki budget terkunci "
                    f"(Rp {float(locked_existing.budget_gross):,.0f}); akan dilewati saat posting."
                )
            elif not has_positive_budget or p.get("budget_warning"):
                val_status = "WARNING"
                val_msg = "Budget kosong/0. Program tetap disimpan tanpa batas budget (bisa diperbarui nanti)."
            else:
                val_status = "VALID"
                val_msg = None

            row = ImportRow(
                batch_id=batch.id,
                row_index=p["row_index"],
                raw_data=p.get("raw_data") or {},
                parsed_data=p,
                resolved_promo_id=locked_existing.id if locked_existing else None,
                validation_status=val_status,
                validation_message=val_msg,
            )
            rows_to_insert.append(row)

    # Jika file tipe BR4 (daftar transaksi CN & invoice)
    elif file_type == "CN_BR4" and "entries" in parsed_payload:
        cn_map = {
            cn.no_cn_norm: cn.id
            for cn in CreditNote.query.filter_by(division_id=division_id).all()
        }
        alias_map = {
            al.code_norm: al.credit_note_id
            for al in CnNoAlias.query.filter_by(division_id=division_id).all()
        }
        tgl_dokumen = parsed_payload.get("tgl_dokumen")

        for e in parsed_payload["entries"]:
            row_status = e.get("row_status")
            is_cn = bool(e.get("is_cn"))
            matched_cn_id: Optional[uuid.UUID] = None

            if row_status == "IGNORED":
                val_status = "IGNORED"
                is_ignored = True
                val_msg = e.get("error_message") or "Baris diabaikan."
            elif not is_cn:
                val_status = "IGNORED"
                is_ignored = True
                val_msg = "Baris invoice (konteks saja, tidak diposting)."
            elif row_status == "ERROR":
                val_status = "ERROR"
                is_ignored = False
                val_msg = e.get("error_message") or "Baris CN tidak valid."
            else:
                cn_norm = normalize_cn_no(e.get("no_cn"))
                matched_cn_id = cn_map.get(cn_norm) or alias_map.get(cn_norm)
                if matched_cn_id is not None:
                    val_status = "VALID"
                    is_ignored = False
                    val_msg = None
                else:
                    val_status = "WARNING"
                    is_ignored = False
                    val_msg = f"Nomor CN '{e.get('no_cn')}' belum terdaftar di master Credit Note."

            parsed_row = {
                "tgl_dokumen": tgl_dokumen,
                **e,
                "resolved_credit_note_id": str(matched_cn_id)
                if matched_cn_id
                else None,
            }
            rows_to_insert.append(
                ImportRow(
                    batch_id=batch.id,
                    row_index=e["row_index"],
                    raw_data=e.get("raw_data") or {},
                    parsed_data=parsed_row,
                    validation_status=val_status,
                    validation_message=val_msg,
                    is_ignored=is_ignored,
                )
            )

    # Jika file tipe Kwitansi Excel (No. BP / No. Kwitansi) -> staging Entri Promo
    elif file_type == "KWITANSI_BP" and "entries" in parsed_payload:
        code_map, alias_map, name_map = _build_division_promo_lookup(division_id)
        existing_docs = _existing_active_doc_norms(division_id)
        seen_docs: set[str] = set()

        for e in parsed_payload["entries"]:
            row_status = e.get("row_status")
            matched_promo: Optional[Promo] = None
            val_status = "VALID"
            val_msg: Optional[str] = None
            is_ignored = False

            if row_status == "ERROR":
                val_status = "ERROR"
                val_msg = e.get("error_message") or "Baris kwitansi tidak valid."
            else:
                matched_promo, match_note = _resolve_promo_for_kwitansi(
                    e, code_map, alias_map, name_map
                )
                doc_norm = _norm_doc_no(e.get("no_dokumen"))
                warnings: List[str] = []
                if matched_promo is None:
                    warnings.append(
                        match_note
                        or f"Master Promo untuk '{e.get('nama_promo') or e.get('kode_promo')}' belum terdaftar."
                    )
                if doc_norm:
                    if doc_norm in existing_docs:
                        warnings.append(
                            f"No. BP / Kwitansi '{e.get('no_dokumen')}' sudah terdaftar di Entri Promo."
                        )
                    elif doc_norm in seen_docs:
                        warnings.append(
                            f"Duplikat No. BP / Kwitansi '{e.get('no_dokumen')}' di dalam file ini."
                        )
                    seen_docs.add(doc_norm)

                if warnings:
                    val_status = "WARNING"
                    val_msg = " ".join(warnings)

            parsed_row = {
                **e,
                "matched_kode_promo": matched_promo.kode_promo if matched_promo else None,
                "matched_nama_promo": matched_promo.nama_promo if matched_promo else None,
                "resolved_promo_id": str(matched_promo.id) if matched_promo else None,
            }
            rows_to_insert.append(
                ImportRow(
                    batch_id=batch.id,
                    row_index=e["row_index"],
                    raw_data=e.get("raw_data") or {},
                    parsed_data=parsed_row,
                    resolved_promo_id=matched_promo.id if matched_promo else None,
                    validation_status=val_status,
                    validation_message=val_msg,
                    is_ignored=is_ignored,
                )
            )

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
    batch.valid_rows = sum(
        1 for r in rows_to_insert if r.validation_status == "VALID"
    )
    batch.warning_rows = sum(
        1 for r in rows_to_insert if r.validation_status == "WARNING"
    )
    batch.error_rows = sum(
        1 for r in rows_to_insert if r.validation_status == "ERROR"
    )

    db.session.commit()
    return batch


def _existing_locked_promo_map(division_id: uuid.UUID) -> Dict[str, Promo]:
    promos = Promo.query.filter_by(division_id=division_id).all()
    locked: Dict[str, Promo] = {}
    for p in promos:
        if (
            bool(getattr(p, "is_budget_locked", False))
            and p.budget_gross is not None
            and Decimal(str(p.budget_gross)) > Decimal("0")
            and p.kode_promo_norm
        ):
            locked[p.kode_promo_norm] = p
    return locked


def _norm_doc_no(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", "", str(val).strip().upper())


def _norm_promo_name(val: Optional[str]) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def _build_division_promo_lookup(
    division_id: uuid.UUID,
) -> Tuple[Dict[str, Promo], Dict[str, Promo], Dict[str, List[Promo]]]:
    promos = Promo.query.filter_by(division_id=division_id).all()
    code_map: Dict[str, Promo] = {}
    name_map: Dict[str, List[Promo]] = {}
    promo_by_id: Dict[uuid.UUID, Promo] = {}

    for p in promos:
        promo_by_id[p.id] = p
        if p.kode_promo_norm:
            code_map[p.kode_promo_norm] = p
        name_key = _norm_promo_name(p.nama_promo)
        if name_key:
            name_map.setdefault(name_key, []).append(p)

    alias_rows = (
        db.session.query(PromoCodeAlias, Promo)
        .join(Promo, PromoCodeAlias.promo_id == Promo.id)
        .filter(Promo.division_id == division_id)
        .all()
    )
    alias_map: Dict[str, Promo] = {
        al.code_norm: promo for al, promo in alias_rows if al.code_norm
    }
    return code_map, alias_map, name_map


def _existing_active_doc_norms(division_id: uuid.UUID) -> set[str]:
    docs = (
        db.session.query(PromoEntri.no_dokumen)
        .filter(
            PromoEntri.division_id == division_id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
            PromoEntri.no_dokumen.isnot(None),
        )
        .all()
    )
    return {_norm_doc_no(row[0]) for row in docs if _norm_doc_no(row[0])}


def _resolve_promo_for_kwitansi(
    entry: Dict[str, Any],
    code_map: Dict[str, Promo],
    alias_map: Dict[str, Promo],
    name_map: Dict[str, List[Promo]],
) -> Tuple[Optional[Promo], Optional[str]]:
    kode_candidate = str(entry.get("kode_promo") or "").strip()
    nama_candidate = str(entry.get("nama_promo") or "").strip()
    jenis_hint = str(entry.get("jenis_promo") or "").strip().upper()

    for cand in (kode_candidate, nama_candidate):
        norm = normalize_promo_code(cand)
        if norm and norm in code_map:
            return code_map[norm], None
        if norm and norm in alias_map:
            return alias_map[norm], None

    name_key = _norm_promo_name(nama_candidate)
    if name_key and name_key in name_map:
        matches = name_map[name_key]
        if len(matches) == 1:
            return matches[0], None
        filtered = [m for m in matches if not m.is_hidden]
        if jenis_hint:
            by_type = [m for m in filtered if m.jenis_promo == jenis_hint]
            if len(by_type) == 1:
                return by_type[0], None
        if len(filtered) == 1:
            return filtered[0], None
        return (
            None,
            f"Ditemukan {len(matches)} Master Promo bernama '{nama_candidate}'. Pilih Master Promo secara manual.",
        )

    return None, f"Master Promo untuk '{nama_candidate or kode_candidate}' belum terdaftar."


def recompute_batch_counts(batch: ImportBatch) -> None:
    """Recalculate active staging row counts after row edits or ignore toggles."""
    active_rows = ImportRow.query.filter_by(batch_id=batch.id, is_ignored=False).all()
    batch.valid_rows = sum(1 for r in active_rows if r.validation_status == "VALID")
    batch.warning_rows = sum(1 for r in active_rows if r.validation_status == "WARNING")
    batch.error_rows = sum(1 for r in active_rows if r.validation_status == "ERROR")


def _validate_existing_promo_for_batch(promo: Promo, row_count: int, batch_nominal: Decimal) -> None:
    """Validate multi-entry allowance, max_entri capacity, and locked budget for an existing promo."""
    existing_cnt = (
        db.session.query(PromoEntri)
        .filter(
            PromoEntri.promo_id == promo.id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
        )
        .count()
    )
    if not bool(getattr(promo, "allow_multi_entri", False)) and (existing_cnt >= 1 or row_count > 1):
        raise ValueError(
            f"Program {promo.kode_promo} tidak mengizinkan Multi-Entri. "
            "Aktifkan Multi-Entri di halaman Master Promo terlebih dahulu."
        )
    if promo.max_entri is not None and existing_cnt + row_count > int(promo.max_entri):
        raise ValueError(
            f"Jumlah entri impor ({row_count}) melebihi batas maksimal entri program "
            f"{promo.kode_promo} ({existing_cnt}/{promo.max_entri})."
        )
    validate_entri_budget(promo.id, quantize_money(batch_nominal))


def post_staging_batch(
    batch_id: uuid.UUID,
    user_id: uuid.UUID,
    allow_over_usage: bool = False,
    override_reason: Optional[str] = None,
    _from_approval: bool = False,
    _commit: bool = True,
) -> Dict[str, Any]:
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
        updated_promos = summary.get("updated_promos", 0)
        skipped_promos = summary.get("skipped_promos", 0)
        created_entries = summary.get("created_entries", 0)
        created_usages = summary.get("created_usages", 0)
        if (
            created_promos == 0
            and updated_promos == 0
            and skipped_promos == 0
            and created_entries == 0
            and created_usages == 0
        ):
            is_empty_posted = True
            logger.info(
                "Batch %s berstatus POSTED namun belum menghasilkan master promo / entri (0 promo, 0 entri). Mengizinkan re-posting.",
                batch.id,
            )

    allowed_statuses = (
        ["PENDING_APPROVAL"] if _from_approval else ["STAGED", "VALIDATED"]
    )
    if batch.status not in allowed_statuses and not is_empty_posted:
        raise ValueError(f"Batch berstatus {batch.status} tidak dapat diposting.")

    rows: List[ImportRow] = (
        ImportRow.query.filter_by(batch_id=batch.id, is_ignored=False)
        .order_by(ImportRow.row_index.asc())
        .all()
    )

    created_promos_count = 0
    updated_promos_count = 0
    skipped_promos_count = 0
    created_entries_count = 0
    created_usages_count = 0
    created_usage_id: Optional[str] = None

    target_file_type = normalize_file_type(batch.file_type)

    # Fallback cerdas: jika tipe belum kanonikal / tidak dikenal, periksa sampel baris staging
    if target_file_type not in [
        "PROMO_FCID",
        "PROMO_BP",
        "PROMO_VERMIS",
        "NOTA_RETUR",
        "CN_BR4",
        "KWITANSI_BP",
    ]:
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

    if target_file_type in ["PROMO_FCID", "PROMO_BP", "FCID_MONITORING"]:
        if not _from_approval and (
            not is_empty_posted
            or getattr(batch, "approved_at", None) is not None
            or (batch.summary or {}).get("skipped_promos", 0) > 0
        ):
            raise ValueError(
                "Batch Monitoring FCID wajib diajukan ke Antrean Approval Admin terlebih dahulu."
            )

    # 1. Kasus PROMO_FCID (Monitoring FCID) -> Membuat / update selektif Master Promo (non-PPN / DPP)
    if target_file_type in ["PROMO_FCID", "PROMO_BP", "FCID_MONITORING"]:
        updated_promo_ids: List[uuid.UUID] = []
        for r in rows:
            data = r.parsed_data or {}
            kode_promo = data["kode_promo"]
            kode_norm = normalize_promo_code(kode_promo)

            raw_budget = (
                data.get("budget_gross")
                if data.get("budget_gross") is not None
                else data.get("budget_dpp")
            )
            has_positive_budget = (
                raw_budget is not None and Decimal(str(raw_budget)) > Decimal("0")
            )
            budget_val = float(quantize_money(raw_budget)) if has_positive_budget else None

            soft_raw = data.get("budget_soft")
            budget_soft_val = (
                float(quantize_money(soft_raw))
                if soft_raw is not None and Decimal(str(soft_raw)) > Decimal("0")
                else None
            )

            existing = (
                db.session.query(Promo)
                .filter_by(division_id=batch.division_id, kode_promo_norm=kode_norm)
                .first()
            )

            if existing is None:
                promo_payload = {
                    "division_id": batch.division_id,
                    "kode_promo": kode_promo,
                    "nama_promo": data["nama_promo"],
                    "jenis_promo": data.get("jenis_promo") or "ON_INVOICE",
                    "periode_type": data.get("periode_type") or "MONTH",
                    "periode_start": data.get("periode_start"),
                    "periode_end": data.get("periode_end"),
                    "is_ppn_included": False,
                    "budget_gross": budget_val,
                    "budget_dpp": budget_val,
                    "budget_soft": budget_soft_val,
                    "is_budget_locked": has_positive_budget,
                    "status": "APPROVED",
                }
                promo = PromoService.create_master_promo(promo_payload, user_id)
                if hasattr(promo, "budget_soft") and budget_soft_val is not None:
                    promo.budget_soft = budget_soft_val
                PromoService.log_audit("promo", promo.id, "CREATE", user_id, batch.division_id)
                r.resolved_promo_id = promo.id
                created_promos_count += 1
            elif (
                bool(getattr(existing, "is_budget_locked", False))
                and existing.budget_gross is not None
                and Decimal(str(existing.budget_gross)) > Decimal("0")
            ):
                # Do not overwrite locked budgets configured/edited by Admin
                r.resolved_promo_id = existing.id
                r.validation_status = "WARNING"
                r.validation_message = (
                    f"Program {existing.kode_promo} sudah memiliki budget terkunci "
                    f"(Rp {float(existing.budget_gross):,.0f}); dilewati saat posting."
                )
                skipped_promos_count += 1
            else:
                old_gross = existing.budget_gross
                old_locked = bool(getattr(existing, "is_budget_locked", False))
                existing.budget_gross = budget_val
                existing.budget_dpp = budget_val
                existing.is_ppn_included = False
                existing.is_budget_locked = has_positive_budget
                if budget_soft_val is not None and hasattr(existing, "budget_soft"):
                    existing.budget_soft = budget_soft_val
                existing.updated_at = datetime.now(timezone.utc)
                updated_promo_ids.append(existing.id)
                db.session.add(
                    PromoAudit(
                        entity="promo",
                        entity_id=existing.id,
                        action="FCID_BUDGET_UPDATE",
                        field="budget_gross",
                        old_value=None if old_gross is None else str(old_gross),
                        new_value=None if budget_val is None else str(budget_val),
                        actor_id=user_id,
                        division_id=batch.division_id,
                        detail={
                            "import_batch_id": str(batch.id),
                            "filename": batch.filename,
                            "old_is_budget_locked": old_locked,
                            "new_is_budget_locked": has_positive_budget,
                        },
                    )
                )
                r.resolved_promo_id = existing.id
                updated_promos_count += 1

        db.session.flush()
        if updated_promo_ids:
            sync_promo_visibility(updated_promo_ids)
        recompute_batch_counts(batch)

    # 2. Kasus PROMO_VERMIS (CASH / OFF INVOICE KINO GT) -> Master Promo + N Entri
    elif target_file_type in ["PROMO_VERMIS", "VERMIS_GT"]:
        if rows:
            sample_master = rows[0].parsed_data.get("master_promo") or {}
            first_nom = sum(
                Decimal(str((r.parsed_data.get("entry") or {}).get("nominal") or 0))
                for r in rows
            )
            promo_payload = {
                "division_id": batch.division_id,
                "kode_promo": sample_master["kode_promo"],
                "nama_promo": sample_master["nama_promo"],
                "jenis_promo": sample_master.get("jenis_promo") or "CASH",
                "periode_type": sample_master.get("periode_type") or "RANGE",
                "periode_start": sample_master.get("periode_start"),
                "periode_end": sample_master.get("periode_end"),
                "allow_multi_entri": True,
                "max_entri": None,
            }
            promo, promo_created = PromoService.get_or_create_auto_promo(
                promo_payload, quantize_money(first_nom), user_id
            )
            if promo_created:
                promo.status = "APPROVED"
                created_promos_count = 1
            else:
                _validate_existing_promo_for_batch(promo, len(rows), first_nom)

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

            db.session.flush()
            sync_auto_promo_budget(promo.id)
            sync_promo_visibility([promo.id])

    # 3. Kasus NOTA_RETUR (RETUR / REMOVAL) -> Bucket Bulanan + Entri (Q2/Q3)
    elif target_file_type in ["NOTA_RETUR", "RETUR_DIGITAL"]:
        if rows:
            sample_master = rows[0].parsed_data.get("master_promo") or {}
            first_nom = sum(
                Decimal(str((r.parsed_data.get("entry") or {}).get("nominal") or 0))
                for r in rows
            )
            promo_payload = {
                "division_id": batch.division_id,
                "kode_promo": sample_master["kode_promo"],
                "nama_promo": sample_master["nama_promo"],
                "jenis_promo": sample_master.get("jenis_promo") or "RETUR",
                "periode_type": "MONTH",
                "periode_month": sample_master.get("periode_month"),
                "allow_multi_entri": True,
                "max_entri": None,
            }
            promo, promo_created = PromoService.get_or_create_auto_promo(
                promo_payload, quantize_money(first_nom), user_id
            )
            if promo_created:
                promo.status = "APPROVED"
                created_promos_count = 1
            else:
                _validate_existing_promo_for_batch(promo, len(rows), first_nom)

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

            db.session.flush()
            sync_auto_promo_budget(promo.id)
            sync_promo_visibility([promo.id])

    # 4. Kasus CN_BR4 -> Satu dokumen pemakaian CN per batch (idempoten)
    elif target_file_type == "CN_BR4":
        existing_usage = CnUsage.query.filter_by(import_batch_id=batch.id).first()
        if existing_usage:
            return {
                "batch_id": str(batch.id),
                "status": batch.status,
                "created_promos": 0,
                "created_entries": 0,
                "created_usages": 0,
                "usage_id": str(existing_usage.id),
            }

        cn_rows = [
            r
            for r in rows
            if r.validation_status in ("VALID", "WARNING")
            and isinstance(r.parsed_data, dict)
            and r.parsed_data.get("is_cn")
        ]
        if not cn_rows:
            raise ValueError(
                "Tidak ada baris CN yang siap diposting pada batch BR4 ini."
            )

        summary_tgl = (batch.summary or {}).get("tgl_dokumen")
        tgl_bayar = date.today()
        if summary_tgl:
            try:
                tgl_bayar = datetime.strptime(str(summary_tgl)[:10], "%Y-%m-%d").date()
            except ValueError:
                pass

        cn_map = {
            cn.no_cn_norm: cn.id
            for cn in CreditNote.query.filter_by(division_id=batch.division_id).all()
        }
        alias_map = {
            al.code_norm: al.credit_note_id
            for al in CnNoAlias.query.filter_by(division_id=batch.division_id).all()
        }

        items_payload: List[Dict[str, Any]] = []
        cn_matches: List[Dict[str, Any]] = []
        for r in cn_rows:
            p = r.parsed_data or {}
            doc_num = str(p.get("document_number") or "").strip()
            ref_str = str(p.get("reference") or "").strip()
            no_cn_str = str(p.get("no_cn") or "").strip()
            no_do = doc_num or ref_str or no_cn_str or f"BR4-{r.row_index}"
            raw_dec = (
                p.get("total_decimal")
                if p.get("total_decimal") is not None
                else p.get("total")
            )
            nilai = quantize_money(Decimal(str(raw_dec)))
            cn_norm = normalize_cn_no(no_cn_str)
            matched_cn_id = cn_map.get(cn_norm) or alias_map.get(cn_norm)

            items_payload.append(
                {
                    "no_do": no_do,
                    "no_do_norm": normalize_do_no(no_do),
                    "jenis_dokumen": "INVOICE" if doc_num else "TIDAK_DIKETAHUI",
                    "tgl_dokumen": tgl_bayar,
                    "nilai": nilai,
                    "keterangan": p.get("text") or ref_str or no_cn_str,
                    "import_row_id": r.id,
                }
            )
            cn_matches.append({"credit_note_id": matched_cn_id})

        usage = CnUsageService.create_usage_from_import(
            division_id=batch.division_id,
            user_id=user_id,
            import_batch_id=batch.id,
            tgl_bayar=tgl_bayar,
            items=items_payload,
            cn_rows_by_do=cn_matches,
            catatan=f"Import BR4: {batch.filename}",
            allow_over_usage=allow_over_usage,
        )
        if allow_over_usage:
            db.session.add(
                PromoAudit(
                    entity="import_batch",
                    entity_id=batch.id,
                    action="BR4_ADMIN_OVERRIDE",
                    actor_id=user_id,
                    division_id=batch.division_id,
                    new_value=override_reason or "Override saldo CN oleh Admin",
                    detail={"filename": batch.filename, "usage_id": str(usage.id)},
                )
            )
        created_usages_count = 1
        created_usage_id = str(usage.id)

    # 5. Kasus KWITANSI_BP -> Posting ke Entri Promo (terhubung ke Master Promo existing)
    elif target_file_type == "KWITANSI_BP":
        eligible_rows = [r for r in rows if r.validation_status != "ERROR"]
        if not eligible_rows:
            raise ValueError(
                "Tidak ada baris kwitansi yang siap diposting pada batch ini."
            )

        code_map, alias_map, name_map = _build_division_promo_lookup(batch.division_id)
        resolved_pairs: List[Tuple[ImportRow, Promo]] = []
        unresolved_labels: List[str] = []

        for r in eligible_rows:
            p_data = r.parsed_data or {}
            promo: Optional[Promo] = None
            if r.resolved_promo_id:
                candidate = db.session.get(Promo, r.resolved_promo_id)
                if candidate and candidate.division_id == batch.division_id:
                    promo = candidate
            if promo is None:
                promo, _ = _resolve_promo_for_kwitansi(
                    p_data, code_map, alias_map, name_map
                )
            if promo is None:
                unresolved_labels.append(
                    f"Baris {r.row_index} ({p_data.get('no_dokumen') or p_data.get('nama_promo') or '-'})"
                )
            else:
                resolved_pairs.append((r, promo))

        if unresolved_labels:
            preview = ", ".join(unresolved_labels[:5])
            suffix = (
                f" dan {len(unresolved_labels) - 5} baris lainnya"
                if len(unresolved_labels) > 5
                else ""
            )
            raise ValueError(
                f"Master Promo belum ditemukan untuk {preview}{suffix}. "
                "Daftarkan Master Promo terlebih dahulu, pilih Master Promo pada baris terkait, atau abaikan baris tersebut."
            )

        rows_by_promo: Dict[uuid.UUID, List[Tuple[ImportRow, Promo]]] = {}
        for r, promo in resolved_pairs:
            rows_by_promo.setdefault(promo.id, []).append((r, promo))

        for promo_id, group in rows_by_promo.items():
            promo_obj = group[0][1]
            total_nom = sum(
                Decimal(str((r.parsed_data or {}).get("nominal") or 0))
                for r, _ in group
            )
            _validate_existing_promo_for_batch(promo_obj, len(group), total_nom)

        submitted_now = datetime.now(timezone.utc)
        touched_promo_ids: List[uuid.UUID] = []
        for promo_id, group in rows_by_promo.items():
            touched_promo_ids.append(promo_id)
            promo_obj = group[0][1]
            for r, _ in group:
                p_data = r.parsed_data or {}
                nominal_dec = quantize_money(Decimal(str(p_data.get("nominal") or 0)))
                pph_dec = quantize_money(Decimal(str(p_data.get("pph_amount") or 0)))
                entri = PromoEntri(
                    promo_id=promo_id,
                    division_id=batch.division_id,
                    outlet_name=p_data.get("outlet_name"),
                    no_dokumen=p_data.get("no_dokumen"),
                    periode_month=p_data.get("periode_month"),
                    nominal=float(nominal_dec),
                    is_ppn_included=bool(p_data.get("is_ppn_included", True)),
                    kriteria=p_data.get("kriteria") or p_data.get("type") or promo_obj.jenis_promo,
                    pph_rate=None,
                    pph_amount=float(pph_dec),
                    source="IMPORT",
                    status="SUBMITTED",
                    created_by=user_id,
                    submitted_at=submitted_now,
                    provenance={
                        "import_batch_id": str(batch.id),
                        "filename": batch.filename,
                        "source": "KWITANSI_BP_EXCEL",
                        "no_bp": p_data.get("no_bp"),
                        "nominal_kwitansi": p_data.get("nominal_kwitansi"),
                        "nominal_adj": p_data.get("nominal_adj"),
                        "nsfp_no": p_data.get("nsfp_no"),
                        "nsfp_dpp": p_data.get("nsfp_dpp"),
                        "nsfp_ppn": p_data.get("nsfp_ppn"),
                        "pph_done": p_data.get("pph_done"),
                    },
                )
                db.session.add(entri)
                r.resolved_promo_id = promo_id
                created_entries_count += 1

        db.session.flush()
        for pid in touched_promo_ids:
            sync_auto_promo_budget(pid)
        sync_promo_visibility(touched_promo_ids)

    else:
        raise ValueError(f"Tipe berkas '{batch.file_type}' tidak dikenali untuk diposting.")

    batch.status = "POSTED"
    batch.posted_at = datetime.now(timezone.utc)
    batch.summary = {
        **(batch.summary or {}),
        "created_promos": created_promos_count,
        "updated_promos": updated_promos_count,
        "skipped_promos": skipped_promos_count,
        "created_entries": created_entries_count,
        "created_usages": created_usages_count,
        "usage_id": created_usage_id,
        "posted_by": str(user_id),
    }

    if _commit:
        db.session.commit()
    else:
        db.session.flush()

    return {
        "batch_id": str(batch.id),
        "status": "POSTED",
        "created_promos": created_promos_count,
        "updated_promos": updated_promos_count,
        "skipped_promos": skipped_promos_count,
        "created_entries": created_entries_count,
        "created_usages": created_usages_count,
        "usage_id": created_usage_id,
    }


def update_staging_row_item(
    batch: ImportBatch,
    row: ImportRow,
    payload: Dict[str, Any],
) -> ImportRow:
    """Update staging row ignore flag, parsed_data, or linked Master Promo, and refresh counts."""

    if batch.status != "STAGED":
        raise ValueError(
            f"Baris staging tidak dapat diubah saat batch berstatus {batch.status}"
        )
    if "resolved_promo_id" in payload:
        raw_promo_id = payload.get("resolved_promo_id")
        if raw_promo_id:
            try:
                promo_uuid = uuid.UUID(str(raw_promo_id))
            except ValueError as exc:
                raise ValueError("Format resolved_promo_id tidak valid.") from exc
            promo = db.session.get(Promo, promo_uuid)
            if not promo or promo.division_id != batch.division_id:
                raise ValueError("Master Promo tidak ditemukan pada divisi ini.")
            row.resolved_promo_id = promo.id
            row.parsed_data = {
                **(row.parsed_data or {}),
                "matched_kode_promo": promo.kode_promo,
                "matched_nama_promo": promo.nama_promo,
                "resolved_promo_id": str(promo.id),
            }
            if not row.is_ignored and (row.parsed_data or {}).get("row_status") != "ERROR":
                row.validation_status = "VALID"
                row.validation_message = None
        else:
            row.resolved_promo_id = None
            row.parsed_data = {
                **(row.parsed_data or {}),
                "matched_kode_promo": None,
                "matched_nama_promo": None,
                "resolved_promo_id": None,
            }
            if not row.is_ignored and batch.file_type == "KWITANSI_BP" and (row.parsed_data or {}).get("row_status") != "ERROR":
                row.validation_status = "WARNING"
                row.validation_message = "Master Promo belum dipilih."

    if "parsed_data" in payload and isinstance(payload["parsed_data"], dict):
        row.parsed_data = {**(row.parsed_data or {}), **payload["parsed_data"]}

    if "is_ignored" in payload:
        row.is_ignored = bool(payload["is_ignored"])
        if row.is_ignored:
            row.validation_status = "IGNORED"
        else:
            p_data = row.parsed_data or {}
            if p_data.get("row_status") == "ERROR":
                row.validation_status = "ERROR"
            elif batch.file_type == "KWITANSI_BP" and row.resolved_promo_id is None:
                row.validation_status = "WARNING"
            elif batch.file_type == "CN_BR4" and p_data.get("is_cn") and not p_data.get("resolved_credit_note_id"):
                row.validation_status = "WARNING"
            elif normalize_file_type(batch.file_type) in ("PROMO_FCID", "PROMO_BP"):
                raw_bg = p_data.get("budget_gross")
                has_budget = raw_bg is not None and Decimal(str(raw_bg)) > Decimal("0")
                is_locked_msg = "budget terkunci" in (row.validation_message or "").lower()
                if is_locked_msg or not has_budget or p_data.get("budget_warning"):
                    row.validation_status = "WARNING"
                    if not row.validation_message:
                        row.validation_message = (
                            "Budget kosong/0. Program tetap disimpan tanpa batas budget (bisa diperbarui nanti)."
                        )
                else:
                    row.validation_status = "VALID"
            else:
                row.validation_status = "VALID"

    db.session.flush()
    recompute_batch_counts(batch)
    db.session.commit()
    return row


def cancel_staging_batch(batch_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
    """Membatalkan batch staging yang belum diposting."""
    batch = db.session.get(ImportBatch, batch_id)

    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")

    if batch.status not in ("STAGED", "VALIDATED", "PENDING_APPROVAL"):
        raise ValueError(f"Batch berstatus {batch.status} tidak dapat dibatalkan.")

    batch.status = "CANCELLED"
    db.session.commit()
    return {"batch_id": str(batch.id), "status": "CANCELLED"}


def submit_fcid_batch_for_approval(
    batch_id: uuid.UUID, user_id: uuid.UUID
) -> Dict[str, Any]:
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")
    if normalize_file_type(batch.file_type) not in FCID_FILE_TYPES:
        raise ValueError(
            "Alur Approval per Batch hanya berlaku untuk profil Monitoring FCID."
        )
    if batch.status != "STAGED":
        raise ValueError(
            f"Hanya batch berstatus STAGED yang dapat diajukan (status saat ini: {batch.status})."
        )

    eligible_count = ImportRow.query.filter(
        ImportRow.batch_id == batch.id,
        ImportRow.is_ignored.is_(False),
        ImportRow.validation_status.in_(("VALID", "WARNING")),
    ).count()
    if eligible_count == 0:
        raise ValueError(
            "Tidak ada baris VALID atau WARNING yang dapat diajukan untuk approval."
        )

    now = datetime.now(timezone.utc)
    batch.status = "PENDING_APPROVAL"
    batch.submitted_by = user_id
    batch.submitted_at = now
    db.session.add(
        PromoAudit(
            entity="import_batch",
            entity_id=batch.id,
            action="SUBMIT_FOR_APPROVAL",
            actor_id=user_id,
            division_id=batch.division_id,
            old_value="STAGED",
            new_value="PENDING_APPROVAL",
            detail={"filename": batch.filename, "eligible_rows": eligible_count},
        )
    )
    db.session.commit()
    return {
        "batch_id": str(batch.id),
        "status": batch.status,
        "eligible_rows": eligible_count,
    }


def _assert_batch_maker_checker(batch: ImportBatch, approver_user) -> bool:
    maker_id = batch.submitted_by or batch.created_by
    is_same_user = bool(maker_id and approver_user.id == maker_id)
    if is_same_user and not getattr(approver_user, "is_admin", False):
        raise ApiError(
            "SELF_APPROVAL_FORBIDDEN",
            "Anda tidak dapat menyetujui atau menolak batch yang Anda ajukan sendiri.",
            403,
        )
    return is_same_user


def approve_and_post_fcid_batch(batch_id: uuid.UUID, approver_user) -> Dict[str, Any]:
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")
    if normalize_file_type(batch.file_type) not in FCID_FILE_TYPES:
        raise ValueError(
            "Hanya batch Monitoring FCID yang diproses lewat approval batch."
        )
    if batch.status != "PENDING_APPROVAL":
        raise ValueError(
            f"Batch berstatus {batch.status} tidak berada dalam antrean approval."
        )

    is_override = _assert_batch_maker_checker(batch, approver_user)
    result = post_staging_batch(
        batch.id, approver_user.id, _from_approval=True, _commit=False
    )

    now = datetime.now(timezone.utc)
    batch.approved_by = approver_user.id
    batch.approved_at = now
    batch.reject_reason = None
    db.session.add(
        PromoAudit(
            entity="import_batch",
            entity_id=batch.id,
            action="APPROVE_AND_POST",
            actor_id=approver_user.id,
            division_id=batch.division_id,
            old_value="PENDING_APPROVAL",
            new_value="POSTED",
            detail={
                "filename": batch.filename,
                "self_approval_override": is_override,
                "created_promos": result.get("created_promos", 0),
                "updated_promos": result.get("updated_promos", 0),
                "skipped_promos": result.get("skipped_promos", 0),
            },
        )
    )
    db.session.commit()
    return result


def reject_fcid_batch(
    batch_id: uuid.UUID, approver_user, reason: str
) -> Dict[str, Any]:
    clean_reason = (reason or "").strip()
    if len(clean_reason) < 10:
        raise ApiError("VALIDATION_ERROR", "Alasan penolakan minimal 10 karakter.", 422)

    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise ValueError("Batch impor tidak ditemukan.")
    if normalize_file_type(batch.file_type) not in FCID_FILE_TYPES:
        raise ValueError(
            "Hanya batch Monitoring FCID yang diproses lewat approval batch."
        )
    if batch.status != "PENDING_APPROVAL":
        raise ValueError(
            f"Batch berstatus {batch.status} tidak berada dalam antrean approval."
        )

    is_override = _assert_batch_maker_checker(batch, approver_user)
    batch.status = "REJECTED"
    batch.approved_by = approver_user.id
    batch.approved_at = datetime.now(timezone.utc)
    batch.reject_reason = clean_reason

    db.session.add(
        PromoAudit(
            entity="import_batch",
            entity_id=batch.id,
            action="REJECT_BATCH",
            actor_id=approver_user.id,
            division_id=batch.division_id,
            old_value="PENDING_APPROVAL",
            new_value=clean_reason,
            detail={"filename": batch.filename, "self_approval_override": is_override},
        )
    )
    db.session.commit()
    return {
        "batch_id": str(batch.id),
        "status": batch.status,
        "reject_reason": clean_reason,
    }
