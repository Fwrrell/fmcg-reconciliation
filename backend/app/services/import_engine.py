import hashlib
import io
import logging
import re
import uuid
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

from app import db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimNoAlias
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoCodeAlias, PromoEntri
from app.models.setting import PphRate
from app.models.user import Division
from app.services.budget_service import (
    ACTIVE_STATUSES,
    get_claim_cn_ceiling_base,
    get_claim_cn_usage,
    sync_auto_promo_budget,
    sync_claim_visibility,
    sync_cn_visibility,
    sync_promo_visibility,
    validate_entri_budget,
)
from app.services.cn_usage_service import CnUsageService
from app.services.credit_note_service import CreditNoteService
from app.services.importers.br4_importer import parse_br4_excel
from app.services.importers.dcv_payment_importer import (
    _is_excel_error,
    parse_dcv_payment_excel,
)
from app.services.importers.fcid_importer import parse_fcid_excel
from app.services.importers.kwitansi_importer import parse_kwitansi_excel
from app.services.importers.retur_importer import parse_retur_pdf
from app.services.importers.vermis_importer import parse_vermis_zip
from app.services.promo_service import (
    PromoService,
    resolve_pph_choice,
    resolve_ppn_type_input,
)
from app.services.setting_service import (
    get_effective_ppn_rate,
    get_toleransi_cn,
    get_zero_pph_rate,
    validate_ppn_type_for_division,
)
from app.utils.money import (
    calculate_dpp,
    calculate_tax_breakdown,
    is_ppn_inclusive_type,
    normalize_promo_code,
    quantize_money,
    selisih_cn,
    status_selisih,
)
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
    "PEMBAYARAN_DCV": "PEMBAYARAN_DCV",
    "DCV_PAYMENT": "PEMBAYARAN_DCV",
    "ND_PEMBAYARAN_DCV": "PEMBAYARAN_DCV",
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
                if any(
                    "bp" in n.lower() or "exl" in n.lower() or "vermis" in n.lower()
                    for n in names
                ):
                    return "PROMO_VERMIS"
                if lower_name.endswith(".zip"):
                    return "PROMO_VERMIS"
        except Exception:
            pass

    # Cek PDF
    if file_bytes.startswith(b"%PDF") or lower_name.endswith(".pdf"):
        # Deteksi apakah nota retur / removal
        text_sample = file_bytes[:4000].decode("latin-1", errors="ignore").lower()
        if (
            "retur" in text_sample
            or "removal" in text_sample
            or "retur" in lower_name
            or "removal" in lower_name
        ):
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
    forced_jenis_pembayaran: Optional[str] = None,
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
    elif file_type == "PEMBAYARAN_DCV":
        normalized_jenis_pembayaran = (forced_jenis_pembayaran or "").strip().upper()
        if normalized_jenis_pembayaran not in ("CN", "TF"):
            raise ValueError("Jenis pembayaran wajib diisi ('CN' atau 'TF').")
        parsed_payload = parse_dcv_payment_excel(
            file_bytes, filename, default_jenis=normalized_jenis_pembayaran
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

    if forced_jenis_promo and file_type not in ("KWITANSI_BP", "PEMBAYARAN_DCV"):
        clean_jenis = forced_jenis_promo.strip()
        if clean_jenis:
            if "master_promos" in parsed_payload:
                for p in parsed_payload["master_promos"]:
                    p["jenis_promo"] = clean_jenis
            if "master_promo" in parsed_payload and isinstance(
                parsed_payload["master_promo"], dict
            ):
                parsed_payload["master_promo"]["jenis_promo"] = clean_jenis
            if "entries" in parsed_payload:
                for e in parsed_payload["entries"]:
                    e["jenis_promo"] = clean_jenis

    summary_payload = dict(parsed_payload.get("summary") or {})
    if forced_jenis_promo and file_type in ("PROMO_FCID", "PROMO_BP"):
        summary_payload["jenis_promo"] = forced_jenis_promo.strip().upper()

    if file_type == "PEMBAYARAN_DCV" and forced_jenis_pembayaran:
        summary_payload["jenis_pembayaran"] = forced_jenis_pembayaran.strip().upper()

    # Buat Batch Staging
    batch = ImportBatch(
        division_id=division_id,
        created_by=user_id,
        file_type=file_type,
        filename=filename,
        file_hash=file_hash,
        status="STAGED",
        summary=summary_payload,
    )
    db.session.add(batch)
    db.session.flush()

    rows_to_insert: List[ImportRow] = []

    # Jika file tipe FCID (hanya daftar master promo)
    if "master_promos" in parsed_payload:
        locked_promos = _existing_locked_promo_map(division_id)
        effective_ppn = get_effective_ppn_rate(division_id)
        default_pph = get_zero_pph_rate()
        default_pph_id = default_pph.id if isinstance(default_pph, PphRate) else None
        default_pph_rate = quantize_money(default_pph.rate) if isinstance(default_pph, PphRate) else Decimal("0.00")
        default_pph_name = default_pph.name if isinstance(default_pph, PphRate) else "Tanpa PPh (0%)"

        for p in parsed_payload["master_promos"]:
            p_enriched = _enrich_staging_tax_fields(
                p,
                amount_key="budget_gross",
                ppn_rate=effective_ppn,
                ppn_type="PPN_KELUARAN",
                pph_rate_id=default_pph_id,
                pph_rate=default_pph_rate,
                pph_name=default_pph_name,
            )
            kode_norm = normalize_promo_code(p_enriched.get("kode_promo") or "")
            locked_existing = locked_promos.get(kode_norm) if kode_norm else None
            raw_bg = p_enriched.get("budget_gross")
            has_positive_budget = raw_bg is not None and Decimal(str(raw_bg)) > Decimal(
                "0"
            )

            if locked_existing is not None:
                val_status = "WARNING"
                val_msg = (
                    f"Program {locked_existing.kode_promo} sudah memiliki budget terkunci "
                    f"(Rp {float(locked_existing.budget_gross):,.0f}); akan dilewati saat posting."
                )
            elif not has_positive_budget or p_enriched.get("budget_warning"):
                val_status = "WARNING"
                val_msg = "Budget kosong/0. Program tetap disimpan tanpa batas budget (bisa diperbarui nanti)."
            else:
                val_status = "VALID"
                val_msg = None

            row = ImportRow(
                batch_id=batch.id,
                row_index=p_enriched["row_index"],
                raw_data=p_enriched.get("raw_data") or {},
                parsed_data=p_enriched,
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

    # Jika file tipe Kwitansi Excel (No. BP sebagai Kode Master Promo) -> staging Entri Promo
    elif file_type == "KWITANSI_BP" and "entries" in parsed_payload:
        code_map, alias_map, name_map = _build_division_promo_lookup(division_id)
        existing_docs = _existing_active_doc_norms(division_id)
        seen_docs: set[Any] = set()
        effective_ppn = get_effective_ppn_rate(division_id)
        default_pph = get_zero_pph_rate()
        default_pph_id = default_pph.id if isinstance(default_pph, PphRate) else None
        default_pph_rate = quantize_money(default_pph.rate) if isinstance(default_pph, PphRate) else Decimal("0.00")
        default_pph_name = default_pph.name if isinstance(default_pph, PphRate) else "Tanpa PPh (0%)"

        for e in parsed_payload["entries"]:
            row_status = e.get("row_status")
            matched_promo: Optional[Promo] = None
            val_status = "VALID"
            val_msg: Optional[str] = None
            is_ignored = False
            has_no_bp = bool(str(e.get("no_bp") or e.get("kode_promo") or "").strip())
            will_auto_create = False

            if row_status == "ERROR":
                val_status = "ERROR"
                val_msg = e.get("error_message") or "Baris kwitansi tidak valid."
            else:
                matched_promo, match_note = _resolve_promo_for_kwitansi(
                    e, code_map, alias_map, name_map
                )
                warnings: List[str] = []
                if matched_promo is not None:
                    will_auto_create = False
                elif has_no_bp:
                    will_auto_create = True
                else:
                    warnings.append(
                        match_note
                        or "No. BP kosong — pilih Master Promo secara manual atau abaikan baris."
                    )

                doc_sig = _kwitansi_doc_signature(e)
                if doc_sig is not None:
                    if doc_sig in existing_docs or (doc_sig[0] == "BP" and ("KW", doc_sig[1]) in existing_docs):
                        warnings.append(
                            f"No. BP / Kwitansi '{e.get('no_dokumen')}' sudah terdaftar di Entri Promo."
                        )
                    elif doc_sig in seen_docs:
                        warnings.append(
                            f"Duplikat No. BP / Kwitansi '{e.get('no_dokumen')}' di dalam file ini."
                        )
                    seen_docs.add(doc_sig)

                if warnings:
                    val_status = "WARNING"
                    val_msg = " ".join(warnings)

            parsed_row = _enrich_staging_tax_fields(
                {
                    **e,
                    "will_auto_create_promo": will_auto_create,
                    "matched_kode_promo": matched_promo.kode_promo
                    if matched_promo
                    else None,
                    "matched_nama_promo": matched_promo.nama_promo
                    if matched_promo
                    else None,
                    "resolved_promo_id": str(matched_promo.id) if matched_promo else None,
                },
                amount_key="nominal",
                ppn_rate=effective_ppn,
                ppn_type="PPN_KELUARAN",
                pph_rate_id=default_pph_id,
                pph_rate=default_pph_rate,
                pph_name=default_pph_name,
            )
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

    # Jika file tipe Pembayaran DCV (FFI TF 1:N / non-FFI CN 1:1)
    elif file_type == "PEMBAYARAN_DCV" and "entries" in parsed_payload:
        claim_by_norm, alias_by_norm = _build_division_claim_lookup(division_id)
        for e in parsed_payload["entries"]:
            matched_claim = _resolve_claim_for_dcv(e, claim_by_norm, alias_by_norm)
            parsed_row = {
                **e,
                "resolved_claim_id": str(matched_claim.id) if matched_claim else None,
                "matched_no_claim": matched_claim.no_claim if matched_claim else None,
                "matched_claim_status": matched_claim.status if matched_claim else None,
                "matched_claim_total": float(matched_claim.total_claim)
                if matched_claim
                else None,
            }
            rows_to_insert.append(
                ImportRow(
                    batch_id=batch.id,
                    row_index=e["row_index"],
                    raw_data=e.get("raw_data") or {},
                    parsed_data=parsed_row,
                    resolved_claim_id=matched_claim.id if matched_claim else None,
                )
            )
        _revalidate_dcv_rows(division_id, rows_to_insert)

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
    batch.valid_rows = sum(1 for r in rows_to_insert if r.validation_status == "VALID")
    batch.warning_rows = sum(
        1 for r in rows_to_insert if r.validation_status == "WARNING"
    )
    batch.error_rows = sum(1 for r in rows_to_insert if r.validation_status == "ERROR")

    db.session.commit()
    return batch


def _enrich_staging_tax_fields(
    row_dict: Dict[str, Any],
    amount_key: str,
    ppn_rate: Decimal,
    ppn_type: str,
    pph_rate_id: Optional[uuid.UUID],
    pph_rate: Decimal,
    pph_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach centralized tax breakdown fields to a staging row parsed_data dict."""
    updated = dict(row_dict)
    raw_amt = updated.get(amount_key)
    amt_dec = _safe_decimal(raw_amt)
    if amt_dec < Decimal("0.00"):
        amt_dec = Decimal("0.00")

    bd = calculate_tax_breakdown(amt_dec, ppn_type, ppn_rate, pph_rate)
    updated["ppn_type"] = ppn_type
    updated["is_ppn_included"] = is_ppn_inclusive_type(ppn_type)
    updated["ppn_rate"] = float(ppn_rate)
    updated["pph_rate_id"] = str(pph_rate_id) if pph_rate_id else None
    updated["pph_rate"] = float(pph_rate)
    if pph_name is not None:
        updated["pph_name"] = pph_name
    updated["dpp_amount"] = float(bd.dpp) if raw_amt is not None else None
    updated["ppn_amount"] = float(bd.ppn_included_info) if raw_amt is not None else 0.0
    updated["pph_amount"] = float(bd.pph_amount) if raw_amt is not None else 0.0
    if amount_key == "budget_gross" and raw_amt is not None:
        updated["budget_dpp"] = float(bd.dpp)
    return updated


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


def _kwitansi_doc_signature(entry: Dict[str, Any]) -> Optional[Tuple[str, ...]]:
    """Build duplicate-detection key without flagging distinct outlets sharing one No. BP."""
    doc_norm = _norm_doc_no(entry.get("no_dokumen"))
    if not doc_norm:
        return None
    raw_kw = str(
        entry.get("no_kwitansi")
        or (entry.get("raw_data") or {}).get("no_kwitansi")
        or ""
    ).strip()
    if raw_kw:
        return ("KW", doc_norm)
    outlet_norm = _norm_promo_name(entry.get("outlet_name"))
    periode_norm = str(entry.get("periode_month") or "").strip()
    nom_dec = _safe_decimal(entry.get("nominal"))
    return ("BP", doc_norm, outlet_norm, periode_norm, f"{nom_dec:.2f}")


def _existing_active_doc_norms(division_id: uuid.UUID) -> set[Any]:
    rows = (
        db.session.query(
            PromoEntri.no_dokumen,
            PromoEntri.outlet_name,
            PromoEntri.periode_month,
            PromoEntri.nominal,
            PromoEntri.provenance,
        )
        .filter(
            PromoEntri.division_id == division_id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
            PromoEntri.no_dokumen.isnot(None),
        )
        .all()
    )
    sigs: set[Any] = set()
    for no_dokumen, outlet_name, periode_month, nominal, provenance in rows:
        doc_norm = _norm_doc_no(no_dokumen)
        if not doc_norm:
            continue
        prov = provenance if isinstance(provenance, dict) else {}
        if prov.get("no_kwitansi") or not prov.get("no_bp"):
            sigs.add(("KW", doc_norm))
        outlet_norm = _norm_promo_name(outlet_name)
        periode_norm = str(periode_month or "").strip()
        nom_dec = quantize_money(nominal if nominal is not None else 0)
        sigs.add(("BP", doc_norm, outlet_norm, periode_norm, f"{nom_dec:.2f}"))
    return sigs


def _resolve_promo_for_kwitansi(
    entry: Dict[str, Any],
    code_map: Dict[str, Promo],
    alias_map: Dict[str, Promo],
    name_map: Dict[str, List[Promo]],
) -> Tuple[Optional[Promo], Optional[str]]:
    no_bp = str(entry.get("no_bp") or "").strip()
    kode_candidate = str(entry.get("kode_promo") or "").strip()

    for cand in (no_bp, kode_candidate):
        norm = normalize_promo_code(cand)
        if norm and norm in code_map:
            return code_map[norm], None
        if norm and norm in alias_map:
            return alias_map[norm], None

    if no_bp or kode_candidate:
        return None, None

    return (
        None,
        "No. BP kosong — pilih Master Promo secara manual atau abaikan baris.",
    )


def _build_division_claim_lookup(
    division_id: uuid.UUID,
) -> Tuple[Dict[str, Claim], Dict[str, Claim]]:
    claims = Claim.query.filter_by(division_id=division_id).all()
    claim_by_norm: Dict[str, Claim] = {}
    for c in claims:
        norm_val = normalize_promo_code(c.no_claim_norm or c.no_claim)
        if norm_val:
            claim_by_norm[norm_val] = c
        if c.no_claim_norm:
            claim_by_norm.setdefault(c.no_claim_norm, c)

    alias_rows = (
        db.session.query(ClaimNoAlias, Claim)
        .join(Claim, ClaimNoAlias.claim_id == Claim.id)
        .filter(Claim.division_id == division_id)
        .all()
    )
    alias_by_norm: Dict[str, Claim] = {}
    for al, cl in alias_rows:
        norm_val = normalize_promo_code(al.code_norm or al.code)
        if norm_val:
            alias_by_norm[norm_val] = cl
        if al.code_norm:
            alias_by_norm.setdefault(al.code_norm, cl)
    return claim_by_norm, alias_by_norm


def _resolve_claim_for_dcv(
    entry: Dict[str, Any],
    claim_by_norm: Dict[str, Claim],
    alias_by_norm: Dict[str, Claim],
) -> Optional[Claim]:
    no_claim = str(entry.get("no_claim") or "").strip()
    if not no_claim:
        return None
    norm_val = normalize_promo_code(no_claim)
    if norm_val in claim_by_norm:
        return claim_by_norm[norm_val]
    if norm_val in alias_by_norm:
        return alias_by_norm[norm_val]
    return None


def _safe_decimal(val: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    if val is None or val == "":
        return default
    try:
        dec = Decimal(str(val))
        return dec if dec.is_finite() else default
    except (InvalidOperation, ValueError, TypeError):
        return default


def _revalidate_dcv_rows(division_id: uuid.UUID, rows: List[ImportRow]) -> None:
    """Recompute validation_status and warnings/errors across PEMBAYARAN_DCV staging rows."""
    toleransi_cn = get_toleransi_cn(division_id)
    existing_cn_norms = {
        cn.no_cn_norm
        for cn in CreditNote.query.filter_by(division_id=division_id).all()
        if cn.no_cn_norm
    } | {
        al.code_norm
        for al in CnNoAlias.query.filter_by(division_id=division_id).all()
        if al.code_norm
    }
    claim_ids = [r.resolved_claim_id for r in rows if r.resolved_claim_id]
    claim_map: Dict[uuid.UUID, Claim] = (
        {c.id: c for c in Claim.query.filter(Claim.id.in_(claim_ids)).all()}
        if claim_ids
        else {}
    )

    error_groups: set[str] = set()
    group_sum_paid: Dict[str, Decimal] = {}
    group_has_explicit_amt_paid: Dict[str, bool] = {}
    batch_claim_totals: Dict[uuid.UUID, Decimal] = {}
    pass1_rows: List[Tuple[ImportRow, Dict[str, Any], str, str]] = []

    for r in rows:
        if r.is_ignored:
            r.validation_status = "IGNORED"
            r.validation_message = "Baris diabaikan."
            continue

        p = dict(r.parsed_data or {})
        no_cn = str(p.get("no_cn") or "").strip()
        no_cn_norm = normalize_cn_no(no_cn)
        p["no_cn_norm"] = no_cn_norm
        p["already_exists"] = bool(no_cn_norm and no_cn_norm in existing_cn_norms)

        tgl_valid = False
        if p.get("tgl_cn"):
            try:
                datetime.strptime(str(p.get("tgl_cn"))[:10], "%Y-%m-%d")
                tgl_valid = True
            except ValueError:
                tgl_valid = False

        nom_dec: Optional[Decimal] = None
        nom_positive = False
        if p.get("nominal_klaim") is not None:
            try:
                nom_dec = quantize_money(Decimal(str(p.get("nominal_klaim"))))
                nom_positive = nom_dec > Decimal("0.00")
            except (InvalidOperation, ValueError, TypeError):
                nom_dec = None
                nom_positive = False

        excel_err_fields = [str(f) for f in (p.get("excel_error_fields") or []) if f]

        err_msg: Optional[str] = None
        if excel_err_fields:
            err_msg = (
                f"Terdapat error Excel ({', '.join(excel_err_fields)}) pada baris ini."
            )
        elif not no_cn or not no_cn_norm or _is_excel_error(no_cn):
            err_msg = "Document No wajib diisi."
        elif not tgl_valid:
            err_msg = (
                "Tanggal pembayaran (Date) wajib diisi dan berformat tanggal valid."
            )
        elif not nom_positive or nom_dec is None:
            err_msg = "Nominal Paid harus lebih dari 0."

        if err_msg:
            p["row_status"] = "ERROR"
            p["error_message"] = err_msg
            r.parsed_data = p
            r.validation_status = "ERROR"
            r.validation_message = err_msg
            if no_cn_norm:
                error_groups.add(no_cn_norm)
            continue

        p["row_status"] = "OK"
        p["error_message"] = None
        group_sum_paid[no_cn_norm] = quantize_money(
            group_sum_paid.get(no_cn_norm, Decimal("0.00")) + nom_dec
        )

        has_explicit_row = bool(p.get("has_explicit_amount_paid"))
        if not has_explicit_row and p.get("header_amount_paid") is not None:
            has_explicit_row = _safe_decimal(p.get("header_amount_paid")) > Decimal(
                "0.00"
            )
        if has_explicit_row:
            group_has_explicit_amt_paid[no_cn_norm] = True
        else:
            group_has_explicit_amt_paid.setdefault(no_cn_norm, False)

        if not p["already_exists"] and r.resolved_claim_id:
            claim = claim_map.get(r.resolved_claim_id)
            if claim is not None and claim.division_id == division_id:
                batch_claim_totals[claim.id] = quantize_money(
                    batch_claim_totals.get(claim.id, Decimal("0.00")) + nom_dec
                )

        pass1_rows.append((r, p, no_cn, no_cn_norm))

    already_used_map = (
        get_claim_cn_usage(list(batch_claim_totals.keys()))
        if batch_claim_totals
        else {}
    )
    over_claim_messages: Dict[uuid.UUID, str] = {}
    for cid, attempted in batch_claim_totals.items():
        claim_obj = claim_map.get(cid)
        if not claim_obj:
            continue
        ceiling_base = get_claim_cn_ceiling_base(claim_obj)
        if ceiling_base <= Decimal("0.00"):
            continue
        already_used = already_used_map.get(cid, Decimal("0.00"))
        projected = quantize_money(already_used + attempted)
        if projected > quantize_money(ceiling_base + toleransi_cn):
            excess = quantize_money(projected - ceiling_base)
            over_claim_messages[cid] = (
                f"Alokasi Claim {claim_obj.no_claim} melebihi plafon klaim "
                f"(batas Rp {float(ceiling_base):,.2f}; teralokasi + diajukan Rp {float(projected):,.2f}, "
                f"lebih Rp {float(excess):,.2f})."
            )

    for r, p, no_cn, no_cn_norm in pass1_rows:
        warnings: List[str] = []
        if p["already_exists"]:
            warnings.append(
                f"Nomor dokumen '{no_cn}' sudah terdaftar di Credit Note (akan dilewati saat posting)."
            )
        if no_cn_norm in error_groups:
            warnings.append(
                "Terdapat baris ERROR pada Document No yang sama; perbaiki atau abaikan baris error tersebut terlebih dahulu."
            )

        claim = claim_map.get(r.resolved_claim_id) if r.resolved_claim_id else None
        if claim is None or claim.division_id != division_id:
            p["resolved_claim_id"] = None
            p["matched_no_claim"] = None
            p["matched_claim_status"] = None
            p["matched_claim_total"] = None
            warnings.append(
                f"Claim / DCV Number '{p.get('no_claim') or '-'}' belum ditemukan di sistem."
            )
        else:
            p["resolved_claim_id"] = str(claim.id)
            p["matched_no_claim"] = claim.no_claim
            p["matched_claim_status"] = claim.status
            p["matched_claim_total"] = float(claim.total_claim)
            if claim.status not in ("APPROVED", "DISETUJUI"):
                warnings.append(
                    f"Claim {claim.no_claim} berstatus {claim.status} (harus APPROVED sebelum posting)."
                )
            elif not p["already_exists"] and claim.id in over_claim_messages:
                warnings.append(over_claim_messages[claim.id])

        sum_paid_dec = quantize_money(group_sum_paid.get(no_cn_norm, Decimal("0.00")))
        p["sum_paid"] = float(sum_paid_dec)
        if not group_has_explicit_amt_paid.get(no_cn_norm, False):
            p["total_cn"] = float(sum_paid_dec)
        else:
            total_cn_dec = quantize_money(_safe_decimal(p.get("total_cn")))
            if abs(sum_paid_dec - total_cn_dec) > toleransi_cn:
                warnings.append(
                    f"Total Paid baris aktif ({sum_paid_dec:,.2f}) berbeda dengan Amount Paid ({total_cn_dec:,.2f})."
                )

        r.parsed_data = p
        if warnings:
            r.validation_status = "WARNING"
            r.validation_message = " ".join(warnings)
        else:
            r.validation_status = "VALID"
            r.validation_message = None


def recompute_batch_counts(batch: ImportBatch) -> None:
    """Recalculate active staging row counts after row edits or ignore toggles."""
    active_rows = ImportRow.query.filter_by(batch_id=batch.id, is_ignored=False).all()
    batch.valid_rows = sum(1 for r in active_rows if r.validation_status == "VALID")
    batch.warning_rows = sum(1 for r in active_rows if r.validation_status == "WARNING")
    batch.error_rows = sum(1 for r in active_rows if r.validation_status == "ERROR")


def _validate_existing_promo_for_batch(
    promo: Promo, row_count: int, batch_nominal: Decimal
) -> None:
    """Validate multi-entry allowance, max_entri capacity, and locked budget for an existing promo."""
    existing_cnt = (
        db.session.query(PromoEntri)
        .filter(
            PromoEntri.promo_id == promo.id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
        )
        .count()
    )
    if not bool(getattr(promo, "allow_multi_entri", False)) and (
        existing_cnt >= 1 or row_count > 1
    ):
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
    use_sum_alokasi: bool = False,
    confirm_over_claim: bool = False,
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
        created_cns = summary.get("created_cns", 0)
        skipped_cns = summary.get("skipped_cns", 0)
        if (
            created_promos == 0
            and updated_promos == 0
            and skipped_promos == 0
            and created_entries == 0
            and created_usages == 0
            and created_cns == 0
            and skipped_cns == 0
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
    created_cns_count = 0
    created_alokasi_count = 0
    skipped_cns_count = 0
    created_jenis_set: set[str] = set()

    target_file_type = normalize_file_type(batch.file_type)

    # Fallback cerdas: jika tipe belum kanonikal / tidak dikenal, periksa sampel baris staging
    if target_file_type not in [
        "PROMO_FCID",
        "PROMO_BP",
        "PROMO_VERMIS",
        "NOTA_RETUR",
        "CN_BR4",
        "KWITANSI_BP",
        "PEMBAYARAN_DCV",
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
            has_positive_budget = raw_budget is not None and Decimal(
                str(raw_budget)
            ) > Decimal("0")
            budget_val = (
                float(quantize_money(raw_budget)) if has_positive_budget else None
            )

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
                row_ppn_type = resolve_ppn_type_input(
                    data.get("ppn_type"),
                    is_ppn_included_fallback=data.get("is_ppn_included"),
                    default="PPN_KELUARAN",
                )
                validate_ppn_type_for_division(row_ppn_type, batch.division_id)
                row_ppn_rate = (
                    quantize_money(data["ppn_rate"])
                    if data.get("ppn_rate") is not None
                    else get_effective_ppn_rate(batch.division_id)
                )
                promo_payload = {
                    "division_id": batch.division_id,
                    "kode_promo": kode_promo,
                    "nama_promo": data["nama_promo"],
                    "jenis_promo": data.get("jenis_promo") or "ON_INVOICE",
                    "periode_type": data.get("periode_type") or "MONTH",
                    "periode_start": data.get("periode_start"),
                    "periode_end": data.get("periode_end"),
                    "ppn_type": row_ppn_type,
                    "is_ppn_included": is_ppn_inclusive_type(row_ppn_type),
                    "_force_ppn_rate": float(row_ppn_rate),
                    "pph_rate_id": data.get("pph_rate_id"),
                    "_pph_fallback_default": False,
                    "budget_gross": budget_val,
                    "budget_dpp": data.get("budget_dpp") if data.get("budget_dpp") is not None else budget_val,
                    "budget_soft": budget_soft_val,
                    "is_budget_locked": has_positive_budget,
                    "status": "APPROVED",
                }
                promo = PromoService.create_master_promo(promo_payload, user_id)
                if hasattr(promo, "budget_soft") and budget_soft_val is not None:
                    promo.budget_soft = budget_soft_val
                PromoService.log_audit(
                    "promo", promo.id, "CREATE", user_id, batch.division_id
                )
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
                row_ppn_type = resolve_ppn_type_input(
                    data.get("ppn_type"),
                    is_ppn_included_fallback=data.get("is_ppn_included"),
                    default=getattr(existing, "ppn_type", None) or "PPN_KELUARAN",
                )
                validate_ppn_type_for_division(row_ppn_type, batch.division_id)
                row_ppn_rate = (
                    quantize_money(existing.ppn_rate)
                    if getattr(existing, "ppn_rate", None) is not None
                    else get_effective_ppn_rate(batch.division_id)
                )
                pph_id, pph_rate_dec = resolve_pph_choice(
                    data.get("pph_rate_id"), fallback_default=False
                )
                existing.ppn_type = row_ppn_type
                existing.is_ppn_included = is_ppn_inclusive_type(row_ppn_type)
                existing.ppn_rate = float(row_ppn_rate)
                existing.pph_rate_id = pph_id
                existing.pph_rate = float(pph_rate_dec)
                if has_positive_budget:
                    bd = calculate_tax_breakdown(
                        budget_val, row_ppn_type, row_ppn_rate, pph_rate_dec
                    )
                    existing.budget_gross = float(bd.input_amount)
                    existing.budget_dpp = float(bd.dpp)
                    existing.ppn_amount = float(bd.ppn_included_info)
                    existing.pph_amount = float(bd.pph_amount)
                else:
                    existing.budget_gross = None
                    existing.budget_dpp = None
                    existing.ppn_amount = None
                    existing.pph_amount = None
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

    # 5. Kasus KWITANSI_BP -> Posting ke Entri Promo (match atau auto-create Master Promo dari No. BP)
    elif target_file_type == "KWITANSI_BP":
        eligible_rows = [r for r in rows if r.validation_status != "ERROR"]
        if not eligible_rows:
            raise ValueError(
                "Tidak ada baris kwitansi yang siap diposting pada batch ini."
            )

        code_map, alias_map, name_map = _build_division_promo_lookup(batch.division_id)
        default_ppn_rate = get_effective_ppn_rate(batch.division_id)
        auto_promo_cache: Dict[str, Promo] = {}
        auto_created_promo_ids: set[uuid.UUID] = set()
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
                raw_no_bp = str(p_data.get("no_bp") or p_data.get("kode_promo") or "").strip()
                bp_norm = normalize_promo_code(raw_no_bp)
                if not bp_norm:
                    unresolved_labels.append(
                        f"Baris {r.row_index} ({p_data.get('no_dokumen') or p_data.get('nama_promo') or '-'})"
                    )
                    continue
                if bp_norm in auto_promo_cache:
                    promo = auto_promo_cache[bp_norm]
                else:
                    jenis_promo = str(p_data.get("jenis_promo") or "OFF_INVOICE").strip().upper()
                    row_ppn_type = resolve_ppn_type_input(
                        p_data.get("ppn_type"),
                        is_ppn_included_fallback=p_data.get("is_ppn_included"),
                        default="PPN_KELUARAN",
                    )
                    validate_ppn_type_for_division(row_ppn_type, batch.division_id)
                    row_ppn_rate = (
                        quantize_money(p_data["ppn_rate"])
                        if p_data.get("ppn_rate") is not None
                        else default_ppn_rate
                    )
                    pph_id, pph_rate_dec = resolve_pph_choice(
                        p_data.get("pph_rate_id"), fallback_default=False
                    )
                    # Promo.ppn_type is NOT NULL in DB; use PPN_KELUARAN placeholder on OFF_INVOICE
                    # so Admin approval curates and syncs final tax onto the auto-created Promo.
                    initial_promo_ppn_type = (
                        "PPN_KELUARAN" if jenis_promo == "OFF_INVOICE" else row_ppn_type
                    )
                    promo = Promo(
                        division_id=batch.division_id,
                        jenis_promo=jenis_promo,
                        kode_promo=raw_no_bp[:100],
                        kode_promo_norm=bp_norm[:100],
                        nama_promo=str(p_data.get("nama_promo") or raw_no_bp).strip()[:255],
                        periode_type="MONTH",
                        periode_month=p_data.get("periode_month"),
                        budget_gross=None,
                        budget_dpp=None,
                        is_ppn_included=is_ppn_inclusive_type(initial_promo_ppn_type),
                        ppn_type=initial_promo_ppn_type,
                        ppn_rate=float(row_ppn_rate),
                        pph_rate_id=pph_id,
                        pph_rate=float(pph_rate_dec),
                        allow_multi_entri=True,
                        max_entri=None,
                        is_budget_locked=False,
                        status="APPROVED",
                        created_by=user_id,
                    )
                    db.session.add(promo)
                    db.session.flush()
                    PromoService.log_audit(
                        "promo",
                        promo.id,
                        "CREATE",
                        user_id,
                        batch.division_id,
                        field="source",
                        new_value=f"KWITANSI_BP_EXCEL:{promo.kode_promo}",
                    )
                    auto_promo_cache[bp_norm] = promo
                    code_map[bp_norm] = promo
                    auto_created_promo_ids.add(promo.id)
                    created_promos_count += 1

            resolved_pairs.append((r, promo))

        if unresolved_labels:
            preview = ", ".join(unresolved_labels[:5])
            suffix = (
                f" dan {len(unresolved_labels) - 5} baris lainnya"
                if len(unresolved_labels) > 5
                else ""
            )
            raise ValueError(
                f"No. BP kosong untuk {preview}{suffix}. "
                "Pilih Master Promo pada baris terkait atau abaikan baris tersebut sebelum posting."
            )

        rows_by_promo: Dict[uuid.UUID, List[Tuple[ImportRow, Promo]]] = {}
        for r, promo in resolved_pairs:
            rows_by_promo.setdefault(promo.id, []).append((r, promo))

        for promo_id, group in rows_by_promo.items():
            promo_obj = group[0][1]
            total_nom = sum(
                Decimal(
                    str(
                        (r.parsed_data or {}).get("dpp_amount")
                        if (r.parsed_data or {}).get("dpp_amount") is not None
                        else ((r.parsed_data or {}).get("nominal") or 0)
                    )
                )
                for r, _ in group
            )
            _validate_existing_promo_for_batch(promo_obj, len(group), total_nom)

        submitted_now = datetime.now(timezone.utc)
        touched_promo_ids: List[uuid.UUID] = []
        for promo_id, group in rows_by_promo.items():
            touched_promo_ids.append(promo_id)
            promo_obj = group[0][1]
            is_auto_promo = promo_id in auto_created_promo_ids
            for r, _ in group:
                p_data = r.parsed_data or {}
                nominal_dec = quantize_money(Decimal(str(p_data.get("nominal") or 0)))
                row_ppn_type = resolve_ppn_type_input(
                    p_data.get("ppn_type"),
                    is_ppn_included_fallback=p_data.get("is_ppn_included"),
                    default="PPN_KELUARAN",
                )
                validate_ppn_type_for_division(row_ppn_type, batch.division_id)
                row_ppn_rate = (
                    quantize_money(p_data["ppn_rate"])
                    if p_data.get("ppn_rate") is not None
                    else default_ppn_rate
                )
                pph_id, pph_rate_dec = resolve_pph_choice(
                    p_data.get("pph_rate_id"), fallback_default=False
                )
                bd = calculate_tax_breakdown(
                    nominal_dec, row_ppn_type, row_ppn_rate, pph_rate_dec
                )
                entri = PromoEntri(
                    promo_id=promo_id,
                    division_id=batch.division_id,
                    outlet_name=p_data.get("outlet_name"),
                    no_dokumen=p_data.get("no_dokumen"),
                    periode_month=p_data.get("periode_month"),
                    nominal=float(nominal_dec),
                    is_ppn_included=is_ppn_inclusive_type(row_ppn_type),
                    ppn_type=row_ppn_type,
                    ppn_rate=float(row_ppn_rate),
                    dpp_amount=float(bd.dpp),
                    ppn_amount=float(bd.ppn_included_info),
                    kriteria=p_data.get("kriteria")
                    or p_data.get("type")
                    or promo_obj.jenis_promo,
                    pph_rate_id=pph_id,
                    pph_rate=float(pph_rate_dec),
                    pph_amount=float(bd.pph_amount),
                    source="IMPORT",
                    status="SUBMITTED",
                    created_by=user_id,
                    submitted_at=submitted_now,
                    provenance={
                        "import_batch_id": str(batch.id),
                        "filename": batch.filename,
                        "source": "KWITANSI_BP_EXCEL",
                        "auto_created_promo": is_auto_promo,
                        "no_bp": p_data.get("no_bp"),
                        "no_kwitansi": p_data.get("no_kwitansi"),
                        "nominal_kwitansi": p_data.get("nominal_kwitansi"),
                        "nominal_adj": p_data.get("nominal_adj"),
                        "nsfp_no": p_data.get("nsfp_no"),
                        "nsfp_dpp": p_data.get("nsfp_dpp"),
                        "nsfp_ppn": p_data.get("nsfp_ppn"),
                        "excel_pph_amount": p_data.get("excel_pph_amount"),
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

    # 6. Kasus PEMBAYARAN_DCV -> Posting ke CreditNote (SUBMITTED) + CnAlokasi + optional CnNoAlias
    elif target_file_type == "PEMBAYARAN_DCV":
        existing_cn_norms = {
            cn.no_cn_norm
            for cn in CreditNote.query.filter_by(division_id=batch.division_id).all()
            if cn.no_cn_norm
        } | {
            al.code_norm
            for al in CnNoAlias.query.filter_by(division_id=batch.division_id).all()
            if al.code_norm
        }

        for r in rows:
            if r.validation_status == "ERROR":
                p_err = r.parsed_data or {}
                err_no_cn = str(p_err.get("no_cn") or "").strip()
                err_norm = normalize_cn_no(err_no_cn)
                if err_norm and err_norm not in existing_cn_norms:
                    raise ApiError(
                        "DCV_GROUP_HAS_ERROR",
                        f"Dokumen '{err_no_cn}' masih memiliki baris berstatus ERROR. Perbaiki atau abaikan baris error tersebut terlebih dahulu.",
                        422,
                    )

        eligible_rows = [r for r in rows if r.validation_status != "ERROR"]
        if not eligible_rows:
            raise ValueError(
                "Tidak ada baris pembayaran DCV yang siap diposting pada batch ini."
            )

        groups: Dict[str, List[ImportRow]] = {}
        for r in eligible_rows:
            p_data = r.parsed_data or {}
            no_cn_norm = normalize_cn_no(p_data.get("no_cn"))
            if not no_cn_norm:
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"Baris {r.row_index}: Document No tidak valid.",
                    422,
                )
            groups.setdefault(no_cn_norm, []).append(r)

        existing_alias_norms = {
            al.code_norm
            for al in CnNoAlias.query.filter_by(
                division_id=batch.division_id, source="PRINCIPAL_DMS"
            ).all()
            if al.code_norm
        }
        toleransi_cn = get_toleransi_cn(batch.division_id)

        new_groups_payload: List[Dict[str, Any]] = []
        for no_cn_norm, grp_rows in groups.items():
            if no_cn_norm in existing_cn_norms:
                skipped_cns_count += 1
                continue

            first_p = grp_rows[0].parsed_data or {}
            no_cn = str(first_p.get("no_cn") or "").strip()
            tgl_str = first_p.get("tgl_cn")
            try:
                tgl_cn = datetime.strptime(str(tgl_str)[:10], "%Y-%m-%d").date()
            except (ValueError, TypeError):
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"Tanggal pembayaran untuk dokumen '{no_cn}' tidak valid.",
                    422,
                )

            aggregated_claims: Dict[uuid.UUID, Dict[str, Any]] = {}
            sum_paid = Decimal("0.00")
            for r in grp_rows:
                p_data = r.parsed_data or {}
                claim_id_val = r.resolved_claim_id
                if not claim_id_val and p_data.get("resolved_claim_id"):
                    try:
                        claim_id_val = uuid.UUID(str(p_data["resolved_claim_id"]))
                    except ValueError:
                        claim_id_val = None

                if not claim_id_val:
                    raise ApiError(
                        "DCV_CLAIM_UNRESOLVED",
                        f"Baris {r.row_index} ({p_data.get('no_claim') or no_cn}) belum memiliki Claim yang cocok.",
                        422,
                    )

                claim = db.session.get(Claim, claim_id_val)
                if not claim or claim.division_id != batch.division_id:
                    raise ApiError(
                        "DCV_CLAIM_UNRESOLVED",
                        f"Claim untuk baris {r.row_index} tidak ditemukan di divisi ini.",
                        422,
                    )
                if claim.status not in ("APPROVED", "DISETUJUI"):
                    raise ApiError(
                        "CLAIM_BELUM_APPROVED",
                        f"Claim {claim.no_claim} berstatus {claim.status}. Hanya Claim APPROVED yang dapat dialokasikan.",
                        422,
                    )

                nom = quantize_money(_safe_decimal(p_data.get("nominal_klaim")))
                if nom <= Decimal("0.00"):
                    raise ApiError(
                        "VALIDATION_ERROR",
                        f"Nominal Paid baris {r.row_index} harus lebih dari 0.",
                        422,
                    )
                sum_paid = quantize_money(sum_paid + nom)

                remark = str(p_data.get("line_remark") or "").strip() or None
                if claim.id not in aggregated_claims:
                    aggregated_claims[claim.id] = {
                        "claim": claim,
                        "nominal": nom,
                        "remarks": [remark] if remark else [],
                    }
                else:
                    aggregated_claims[claim.id]["nominal"] = quantize_money(
                        aggregated_claims[claim.id]["nominal"] + nom
                    )
                    if remark and remark not in aggregated_claims[claim.id]["remarks"]:
                        aggregated_claims[claim.id]["remarks"].append(remark)

            has_explicit_amt_paid = any(
                bool((r.parsed_data or {}).get("has_explicit_amount_paid"))
                or (
                    (r.parsed_data or {}).get("header_amount_paid") is not None
                    and _safe_decimal((r.parsed_data or {}).get("header_amount_paid"))
                    > Decimal("0.00")
                )
                for r in grp_rows
            )
            if not has_explicit_amt_paid:
                final_total_cn = sum_paid
            else:
                group_total_cn = quantize_money(_safe_decimal(first_p.get("total_cn")))
                if abs(sum_paid - group_total_cn) > toleransi_cn:
                    if not use_sum_alokasi:
                        raise ApiError(
                            "DCV_AMOUNT_MISMATCH",
                            (
                                f"Total Paid ({sum_paid:,.2f}) untuk dokumen '{no_cn}' berbeda dengan "
                                f"Amount Paid ({group_total_cn:,.2f}). Gunakan opsi use_sum_alokasi untuk "
                                "memakai total alokasi."
                            ),
                            422,
                        )
                    final_total_cn = sum_paid
                else:
                    final_total_cn = (
                        group_total_cn if group_total_cn > Decimal("0.00") else sum_paid
                    )

            raw_jenis = str(first_p.get("jenis") or "CN").strip().upper()
            jenis = raw_jenis if raw_jenis in ("CN", "TF") else "CN"
            transfer_account = next(
                (
                    str((r.parsed_data or {}).get("transfer_account") or "").strip()
                    for r in grp_rows
                    if str((r.parsed_data or {}).get("transfer_account") or "").strip()
                ),
                None,
            )
            if transfer_account:
                transfer_account = transfer_account[:100]

            header_remark = next(
                (
                    str((r.parsed_data or {}).get("header_remark") or "").strip()
                    for r in grp_rows
                    if str((r.parsed_data or {}).get("header_remark") or "").strip()
                ),
                None,
            )
            first_line_remark = next(
                (
                    str((r.parsed_data or {}).get("line_remark") or "").strip()
                    for r in grp_rows
                    if str((r.parsed_data or {}).get("line_remark") or "").strip()
                ),
                None,
            )
            cn_alias = next(
                (
                    str((r.parsed_data or {}).get("cn_number_alias") or "").strip()
                    for r in grp_rows
                    if str((r.parsed_data or {}).get("cn_number_alias") or "").strip()
                ),
                None,
            )

            new_groups_payload.append(
                {
                    "no_cn": no_cn,
                    "no_cn_norm": no_cn_norm,
                    "tgl_cn": tgl_cn,
                    "jenis": jenis,
                    "transfer_account": transfer_account,
                    "total_cn": final_total_cn,
                    "catatan": header_remark or first_line_remark,
                    "cn_alias": cn_alias,
                    "allocations": list(aggregated_claims.values()),
                }
            )

        claim_totals: Dict[uuid.UUID, Decimal] = {}
        claim_obj_map: Dict[uuid.UUID, Claim] = {}
        for grp in new_groups_payload:
            for alloc in grp["allocations"]:
                c_obj = alloc["claim"]
                claim_obj_map[c_obj.id] = c_obj
                claim_totals[c_obj.id] = quantize_money(
                    claim_totals.get(c_obj.id, Decimal("0.00")) + alloc["nominal"]
                )

        already_used_map = (
            get_claim_cn_usage(list(claim_totals.keys())) if claim_totals else {}
        )
        over_claim_warnings_by_claim: Dict[uuid.UUID, Dict[str, Any]] = {}
        all_fr66_warnings: List[Dict[str, Any]] = []
        for cid, attempted in claim_totals.items():
            c_obj = claim_obj_map[cid]
            ceiling_base = get_claim_cn_ceiling_base(c_obj)
            if ceiling_base <= Decimal("0.00"):
                continue
            already_allocated = already_used_map.get(cid, Decimal("0.00"))
            projected = quantize_money(already_allocated + attempted)
            if projected > quantize_money(ceiling_base + toleransi_cn):
                excess = quantize_money(projected - ceiling_base)
                warn_entry = {
                    "claim_id": str(c_obj.id),
                    "no_claim": c_obj.no_claim,
                    "ceiling": float(ceiling_base),
                    "already_allocated": float(already_allocated),
                    "attempted": float(attempted),
                    "projected_total": float(projected),
                    "excess_amount": float(excess),
                }
                over_claim_warnings_by_claim[cid] = warn_entry
                all_fr66_warnings.append(warn_entry)

        if all_fr66_warnings and not confirm_over_claim:
            first_warn = all_fr66_warnings[0]
            raise ApiError(
                "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED",
                (
                    f"Alokasi CN untuk Claim {first_warn['no_claim']} melebihi batas klaim "
                    f"(Rp {first_warn['ceiling']:,.2f}; teralokasi + diajukan Rp {first_warn['projected_total']:,.2f}, "
                    f"lebih Rp {first_warn['excess_amount']:,.2f}). Konfirmasi diperlukan untuk melanjutkan."
                ),
                422,
                details={"warnings": all_fr66_warnings},
            )

        now_ts = datetime.now(timezone.utc)
        created_cn_ids: List[uuid.UUID] = []
        touched_claim_ids: List[uuid.UUID] = []

        for grp in new_groups_payload:
            cn = CreditNote(
                division_id=batch.division_id,
                no_cn=grp["no_cn"],
                no_cn_norm=grp["no_cn_norm"],
                tgl_cn=grp["tgl_cn"],
                jenis=grp["jenis"],
                transfer_account=grp["transfer_account"],
                total_cn=grp["total_cn"],
                total_net=grp["total_cn"],
                status="SUBMITTED",
                sumber="IMPORT",
                import_batch_id=batch.id,
                catatan=grp["catatan"],
                created_by=user_id,
                submitted_at=now_ts,
            )
            db.session.add(cn)
            db.session.flush()
            created_cn_ids.append(cn.id)
            created_cns_count += 1
            created_jenis_set.add(cn.jenis)
            existing_cn_norms.add(grp["no_cn_norm"])

            audit_alokasi: List[Dict[str, Any]] = []
            cn_warnings: List[Dict[str, Any]] = []
            for idx, alloc in enumerate(grp["allocations"]):
                claim = alloc["claim"]
                nominal = alloc["nominal"]
                selisih = selisih_cn(nominal, claim.total_claim)
                selisih_stat = status_selisih(selisih, toleransi_cn)
                line_note = "; ".join(alloc["remarks"]) if alloc["remarks"] else None

                db.session.add(
                    CnAlokasi(
                        credit_note_id=cn.id,
                        division_id=batch.division_id,
                        claim_id=claim.id,
                        nominal=nominal,
                        selisih=selisih,
                        is_primary=(idx == 0),
                        catatan=line_note,
                    )
                )
                created_alokasi_count += 1
                touched_claim_ids.append(claim.id)
                audit_alokasi.append(
                    {
                        "claim_id": str(claim.id),
                        "no_claim": claim.no_claim,
                        "nominal": str(nominal),
                        "selisih": str(selisih),
                        "status_selisih": selisih_stat,
                    }
                )
                if claim.id in over_claim_warnings_by_claim:
                    cn_warnings.append(over_claim_warnings_by_claim[claim.id])

            alias_code = grp["cn_alias"]
            if alias_code:
                alias_norm = normalize_cn_no(alias_code)
                if (
                    alias_norm
                    and alias_norm != grp["no_cn_norm"]
                    and alias_norm not in existing_alias_norms
                    and alias_norm not in existing_cn_norms
                ):
                    db.session.add(
                        CnNoAlias(
                            credit_note_id=cn.id,
                            division_id=batch.division_id,
                            source="PRINCIPAL_DMS",
                            code=alias_code[:100],
                            code_norm=alias_norm[:100],
                        )
                    )
                    existing_alias_norms.add(alias_norm)
                    existing_cn_norms.add(alias_norm)

            CreditNoteService.log_audit(
                entity_id=cn.id,
                action="CREATE",
                actor_id=user_id,
                division_id=batch.division_id,
                new_val={
                    "no_cn": cn.no_cn,
                    "jenis": cn.jenis,
                    "transfer_account": cn.transfer_account,
                    "total_cn": str(cn.total_cn),
                    "sumber": "IMPORT",
                    "import_batch_id": str(batch.id),
                    "alokasi": audit_alokasi,
                },
            )
            if cn_warnings:
                CreditNoteService.log_audit(
                    entity_id=cn.id,
                    action="FR66_OVER_CLAIM_CONFIRMED",
                    actor_id=user_id,
                    division_id=batch.division_id,
                    new_val={"warnings": cn_warnings},
                )

        db.session.flush()
        if touched_claim_ids:
            sync_claim_visibility(touched_claim_ids)
        if created_cn_ids:
            sync_cn_visibility(created_cn_ids)

    else:
        raise ValueError(
            f"Tipe berkas '{batch.file_type}' tidak dikenali untuk diposting."
        )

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
        "created_cns": created_cns_count,
        "created_alokasi": created_alokasi_count,
        "skipped_cns": skipped_cns_count,
        "created_jenis": sorted(created_jenis_set),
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
        "created_cns": created_cns_count,
        "created_alokasi": created_alokasi_count,
        "skipped_cns": skipped_cns_count,
        "created_jenis": sorted(created_jenis_set),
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
                "will_auto_create_promo": False,
                "matched_kode_promo": promo.kode_promo,
                "matched_nama_promo": promo.nama_promo,
                "resolved_promo_id": str(promo.id),
            }
            if (
                not row.is_ignored
                and (row.parsed_data or {}).get("row_status") != "ERROR"
            ):
                row.validation_status = "VALID"
                row.validation_message = None
        else:
            cur_p = row.parsed_data or {}
            has_no_bp = bool(str(cur_p.get("no_bp") or cur_p.get("kode_promo") or "").strip())
            row.resolved_promo_id = None
            row.parsed_data = {
                **cur_p,
                "will_auto_create_promo": batch.file_type == "KWITANSI_BP" and has_no_bp,
                "matched_kode_promo": None,
                "matched_nama_promo": None,
                "resolved_promo_id": None,
            }
            if (
                not row.is_ignored
                and batch.file_type == "KWITANSI_BP"
                and cur_p.get("row_status") != "ERROR"
            ):
                if has_no_bp:
                    row.validation_status = "VALID"
                    row.validation_message = None
                else:
                    row.validation_status = "WARNING"
                    row.validation_message = "No. BP kosong — pilih Master Promo secara manual atau abaikan baris."

    if "resolved_claim_id" in payload:
        raw_claim_id = payload.get("resolved_claim_id")
        if raw_claim_id:
            try:
                claim_uuid = uuid.UUID(str(raw_claim_id))
            except ValueError as exc:
                raise ValueError("Format resolved_claim_id tidak valid.") from exc
            claim = db.session.get(Claim, claim_uuid)
            if not claim or claim.division_id != batch.division_id:
                raise ValueError("Claim tidak ditemukan pada divisi ini.")
            row.resolved_claim_id = claim.id
            row.parsed_data = {
                **(row.parsed_data or {}),
                "resolved_claim_id": str(claim.id),
                "matched_no_claim": claim.no_claim,
                "matched_claim_status": claim.status,
                "matched_claim_total": float(claim.total_claim),
            }
        else:
            row.resolved_claim_id = None
            row.parsed_data = {
                **(row.parsed_data or {}),
                "resolved_claim_id": None,
                "matched_no_claim": None,
                "matched_claim_status": None,
                "matched_claim_total": None,
            }

    if "parsed_data" in payload and isinstance(payload["parsed_data"], dict):
        patch_data = dict(payload["parsed_data"])
        merged = {**(row.parsed_data or {}), **patch_data}
        if normalize_file_type(batch.file_type) == "PEMBAYARAN_DCV":
            err_fields = [str(f) for f in (merged.get("excel_error_fields") or []) if f]
            if "nominal_klaim" in patch_data:
                err_fields = [
                    f for f in err_fields if f not in ("nominal_klaim", "paid")
                ]
            for patched_key in patch_data:
                if patched_key in err_fields:
                    err_fields = [f for f in err_fields if f != patched_key]
            merged["excel_error_fields"] = err_fields
            merged["row_status"] = "OK"
            merged["error_message"] = None
            if "no_cn" in patch_data:
                merged["no_cn_norm"] = normalize_cn_no(patch_data.get("no_cn"))
            if "no_claim" in patch_data:
                merged["no_claim_norm"] = normalize_promo_code(
                    patch_data.get("no_claim")
                )
        row.parsed_data = merged

    norm_type = normalize_file_type(batch.file_type)
    if norm_type in ("KWITANSI_BP", *FCID_FILE_TYPES) and any(
        k in payload for k in ("ppn_type", "pph_rate_id", "parsed_data")
    ):
        cur_p = dict(row.parsed_data or {})
        raw_ppn_type = (
            payload["ppn_type"]
            if "ppn_type" in payload
            else cur_p.get("ppn_type", "PPN_KELUARAN")
        )
        raw_pph_id = (
            payload["pph_rate_id"]
            if "pph_rate_id" in payload
            else cur_p.get("pph_rate_id")
        )
        resolved_ppn_type = resolve_ppn_type_input(raw_ppn_type, default="PPN_KELUARAN")
        validate_ppn_type_for_division(resolved_ppn_type, batch.division_id)
        if raw_pph_id in (None, ""):
            zero_pph = get_zero_pph_rate()
            pph_id = zero_pph.id if isinstance(zero_pph, PphRate) else None
            pph_rate_dec = quantize_money(zero_pph.rate) if isinstance(zero_pph, PphRate) else Decimal("0.00")
        else:
            pph_id, pph_rate_dec = resolve_pph_choice(raw_pph_id, fallback_default=False)
        pph_obj = db.session.get(PphRate, pph_id) if pph_id else None
        effective_ppn = (
            quantize_money(cur_p["ppn_rate"])
            if cur_p.get("ppn_rate") is not None
            else get_effective_ppn_rate(batch.division_id)
        )
        amt_key = "budget_gross" if norm_type in FCID_FILE_TYPES else "nominal"
        row.parsed_data = _enrich_staging_tax_fields(
            cur_p,
            amount_key=amt_key,
            ppn_rate=effective_ppn,
            ppn_type=resolved_ppn_type,
            pph_rate_id=pph_id,
            pph_rate=pph_rate_dec,
            pph_name=pph_obj.name if isinstance(pph_obj, PphRate) else None,
        )

    if "is_ignored" in payload:
        row.is_ignored = bool(payload["is_ignored"])
        if row.is_ignored:
            row.validation_status = "IGNORED"
        elif normalize_file_type(batch.file_type) != "PEMBAYARAN_DCV":
            p_data = row.parsed_data or {}
            if p_data.get("row_status") == "ERROR":
                row.validation_status = "ERROR"
            elif batch.file_type == "KWITANSI_BP" and row.resolved_promo_id is None:
                has_no_bp = bool(str(p_data.get("no_bp") or p_data.get("kode_promo") or "").strip())
                row.validation_status = "VALID" if has_no_bp else "WARNING"
            elif (
                batch.file_type == "CN_BR4"
                and p_data.get("is_cn")
                and not p_data.get("resolved_credit_note_id")
            ):
                row.validation_status = "WARNING"
            elif normalize_file_type(batch.file_type) in ("PROMO_FCID", "PROMO_BP"):
                raw_bg = p_data.get("budget_gross")
                has_budget = raw_bg is not None and Decimal(str(raw_bg)) > Decimal("0")
                is_locked_msg = (
                    "budget terkunci" in (row.validation_message or "").lower()
                )
                if is_locked_msg or not has_budget or p_data.get("budget_warning"):
                    row.validation_status = "WARNING"
                    if not row.validation_message:
                        row.validation_message = "Budget kosong/0. Program tetap disimpan tanpa batas budget (bisa diperbarui nanti)."
                else:
                    row.validation_status = "VALID"
            else:
                row.validation_status = "VALID"

    db.session.flush()
    if normalize_file_type(batch.file_type) == "PEMBAYARAN_DCV" and any(
        k in payload for k in ("resolved_claim_id", "is_ignored", "parsed_data")
    ):
        batch_rows = (
            ImportRow.query.filter_by(batch_id=batch.id)
            .order_by(ImportRow.row_index.asc())
            .all()
        )
        _revalidate_dcv_rows(batch.division_id, batch_rows)
        db.session.flush()

    recompute_batch_counts(batch)
    db.session.commit()
    return row


def bulk_update_staging_tax(
    batch: ImportBatch,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Bulk update ppn_type and/or pph_rate_id across staging rows and recompute breakdown."""
    if batch.status != "STAGED":
        raise ValueError(
            f"Baris staging tidak dapat diubah saat batch berstatus {batch.status}"
        )

    norm_type = normalize_file_type(batch.file_type)
    if norm_type not in ("KWITANSI_BP", *FCID_FILE_TYPES):
        raise ValueError(
            f"Pengaturan pajak staging hanya berlaku untuk KWITANSI_BP dan PROMO_FCID (saat ini: {batch.file_type})."
        )

    has_ppn_type = "ppn_type" in payload and payload.get("ppn_type") not in (None, "")
    has_pph_id = "pph_rate_id" in payload
    if not has_ppn_type and not has_pph_id:
        raise ValueError("Pilih minimal ppn_type atau pph_rate_id untuk diterapkan.")

    target_ppn_type = (
        resolve_ppn_type_input(payload.get("ppn_type"), default="PPN_KELUARAN")
        if has_ppn_type
        else None
    )
    if target_ppn_type:
        validate_ppn_type_for_division(target_ppn_type, batch.division_id)
    if has_pph_id:
        raw_pph_payload = payload.get("pph_rate_id")
        if raw_pph_payload in (None, ""):
            zero_pph = get_zero_pph_rate()
            pph_id = zero_pph.id if isinstance(zero_pph, PphRate) else None
            pph_rate_dec = quantize_money(zero_pph.rate) if isinstance(zero_pph, PphRate) else Decimal("0.00")
            pph_name = zero_pph.name if isinstance(zero_pph, PphRate) else "Tanpa PPh (0%)"
        else:
            pph_id, pph_rate_dec = resolve_pph_choice(raw_pph_payload, fallback_default=False)
            pph_obj = db.session.get(PphRate, pph_id) if pph_id else None
            pph_name = pph_obj.name if isinstance(pph_obj, PphRate) else None
    else:
        pph_id, pph_rate_dec, pph_name = None, Decimal("0.00"), None

    row_ids_raw = payload.get("row_ids")
    query = ImportRow.query.filter_by(batch_id=batch.id)
    if row_ids_raw is not None:
        if not isinstance(row_ids_raw, list) or len(row_ids_raw) == 0:
            raise ValueError("row_ids harus berupa daftar ID baris yang tidak kosong.")
        parsed_ids = [uuid.UUID(str(rid)) for rid in row_ids_raw]
        query = query.filter(ImportRow.id.in_(parsed_ids))
    elif not bool(payload.get("include_ignored", False)):
        query = query.filter(ImportRow.is_ignored.is_(False))

    target_rows = query.order_by(ImportRow.row_index.asc()).all()
    if not target_rows:
        raise ValueError("Tidak ada baris staging yang memenuhi filter.")

    effective_ppn = get_effective_ppn_rate(batch.division_id)
    amt_key = "budget_gross" if norm_type in FCID_FILE_TYPES else "nominal"
    updated_count = 0
    updated_rows_payload: List[Dict[str, Any]] = []

    for row in target_rows:
        cur_p = dict(row.parsed_data or {})
        row_ppn = target_ppn_type or cur_p.get("ppn_type") or "PPN_KELUARAN"
        if has_pph_id:
            row_pph_id, row_pph_rate, row_pph_name = pph_id, pph_rate_dec, pph_name
        else:
            row_pph_id, row_pph_rate = resolve_pph_choice(
                cur_p.get("pph_rate_id"), fallback_default=False
            )
            row_pph_name = cur_p.get("pph_name")

        row_ppn_rate = (
            quantize_money(cur_p["ppn_rate"])
            if cur_p.get("ppn_rate") is not None
            else effective_ppn
        )
        row.parsed_data = _enrich_staging_tax_fields(
            cur_p,
            amount_key=amt_key,
            ppn_rate=row_ppn_rate,
            ppn_type=row_ppn,
            pph_rate_id=row_pph_id,
            pph_rate=row_pph_rate,
            pph_name=row_pph_name,
        )
        updated_count += 1
        updated_rows_payload.append(
            {
                "id": str(row.id),
                "parsed_data": row.parsed_data,
                "validation_status": row.validation_status,
                "validation_message": row.validation_message,
            }
        )

    db.session.commit()
    return {
        "batch_id": str(batch.id),
        "updated_rows": updated_count,
        "updated_count": updated_count,
        "rows": updated_rows_payload,
    }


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
