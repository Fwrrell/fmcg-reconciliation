import calendar
import re
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import exists, or_

from app import db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.cn import CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn, CnUsageDo, CnUsageLink
from app.models.user import AppUser, Division
from app.services.budget_service import get_cn_active_usage, sync_cn_visibility
from app.services.setting_service import get_setting, get_toleransi_cn
from app.utils.money import (
    quantize_money,
    status_pembayaran_cn as calc_status_pembayaran_cn,
)
from app.utils.normalizer import normalize_cn_no, normalize_do_no

ALLOWED_SUMBER = {"IMPORT", "MANUAL", "LEGACY"}
ALLOWED_SIGN_CONVENTIONS = {"POTONGAN_NEGATIF", "NILAI_POSITIF"}
ALLOWED_JENIS_DOKUMEN = {"DO", "KWITANSI", "INVOICE", "TIDAK_DIKETAHUI"}
ALLOWED_LINK_STATUSES = {"SARAN", "DIKONFIRMASI"}
EDITABLE_STATUSES = {"DRAFT", "REJECTED"}


def _parse_uuid(value: Any, field_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        raise ApiError("VALIDATION_ERROR", f"Format {field_name} tidak valid.", 422)


def _parse_date(value: Any, field_name: str = "tgl_bayar") -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ApiError(
            "VALIDATION_ERROR", f"Format {field_name} harus YYYY-MM-DD.", 422
        )


def _parse_periode_bound(value: str, is_end: bool = False) -> date:
    raw = value.strip()
    if len(raw) == 7:
        try:
            year_str, month_str = raw.split("-")
            year = int(year_str)
            month = int(month_str)
            day = calendar.monthrange(year, month)[1] if is_end else 1
            return date(year, month, day)
        except (ValueError, TypeError):
            raise ApiError("VALIDATION_ERROR", "Format periode tidak valid.", 422)
    return _parse_date(raw, "periode")


def _guess_jenis_dokumen(no_do_norm: str) -> str:
    if re.fullmatch(r"\d{10}", no_do_norm):
        return "DO"
    if re.fullmatch(r"KI\d+", no_do_norm, re.IGNORECASE):
        return "KWITANSI"
    return "TIDAK_DIKETAHUI"


def _get_usage_or_404(
    usage_id: uuid.UUID, division_id: Optional[uuid.UUID] = None
) -> CnUsage:
    usage = db.session.get(CnUsage, usage_id)
    if not usage:
        raise ApiError(
            "VALIDATION_ERROR", "Dokumen pemakaian tidak ditemukan.", 404
        )
    if division_id is not None and usage.division_id != division_id:
        raise ApiError(
            "VALIDATION_ERROR", "Dokumen pemakaian tidak ditemukan.", 404
        )
    return usage


def _ensure_editable(usage: CnUsage) -> None:
    if usage.status not in EDITABLE_STATUSES or usage.is_locked:
        raise ApiError(
            "CN_USAGE_NOT_EDITABLE",
            f"Dokumen pemakaian berstatus {usage.status} tidak dapat diubah.",
            409,
        )


def _generate_koreksi_no_usage(
    division_id: uuid.UUID, base_no_usage: str
) -> Tuple[str, str]:
    candidate = f"{base_no_usage}-KOR"
    candidate_norm = normalize_cn_no(candidate)
    suffix = 2
    while CnUsage.query.filter_by(
        division_id=division_id, no_usage_norm=candidate_norm
    ).first():
        candidate = f"{base_no_usage}-KOR-{suffix}"
        candidate_norm = normalize_cn_no(candidate)
        suffix += 1
    return candidate, candidate_norm


def _validate_and_prepare_items(
    items_input: Any, sign_convention: str
) -> Tuple[List[Dict[str, Any]], Decimal, Decimal]:
    if not items_input or not isinstance(items_input, list):
        raise ApiError(
            "VALIDATION_ERROR", "Minimal 1 baris DO wajib diisi.", 422
        )

    parsed_items: List[Dict[str, Any]] = []
    has_positive = False
    has_negative = False

    for idx, item in enumerate(items_input, start=1):
        if not isinstance(item, dict):
            raise ApiError(
                "VALIDATION_ERROR", f"Format item baris ke-{idx} tidak valid.", 422
            )

        no_do = str(item.get("no_do") or "").strip()
        if not no_do:
            raise ApiError(
                "VALIDATION_ERROR", f"no_do pada baris ke-{idx} wajib diisi.", 422
            )
        no_do_norm = normalize_do_no(no_do)

        if item.get("nilai") is None or item.get("nilai") == "":
            raise ApiError(
                "VALIDATION_ERROR", f"nilai pada baris ke-{idx} wajib diisi.", 422
            )

        try:
            raw_val = quantize_money(item["nilai"])
        except Exception:
            raise ApiError(
                "VALIDATION_ERROR",
                f"Format nilai pada baris ke-{idx} tidak valid.",
                422,
            )

        if raw_val == Decimal("0.00"):
            raise ApiError(
                "VALIDATION_ERROR", f"Nilai pada baris ke-{idx} tidak boleh 0.", 422
            )

        if raw_val > Decimal("0.00"):
            has_positive = True
        else:
            has_negative = True

        jenis_dok = item.get("jenis_dokumen")
        if jenis_dok:
            jenis_dok = str(jenis_dok).strip().upper()
            if jenis_dok not in ALLOWED_JENIS_DOKUMEN:
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"jenis_dokumen '{jenis_dok}' tidak valid.",
                    422,
                )
        else:
            jenis_dok = _guess_jenis_dokumen(no_do_norm)

        tgl_dok = (
            _parse_date(item["tgl_dokumen"], "tgl_dokumen")
            if item.get("tgl_dokumen")
            else None
        )

        parsed_items.append(
            {
                "no_do": no_do,
                "no_do_norm": no_do_norm,
                "jenis_dokumen": jenis_dok,
                "tgl_dokumen": tgl_dok,
                "raw_val": raw_val,
                "unit": item.get("unit"),
                "keterangan": item.get("keterangan"),
            }
        )

    if has_positive and has_negative:
        raise ApiError(
            "CN_USAGE_SIGN_TIDAK_KONSISTEN",
            "Nilai baris DO tidak boleh mencampur nilai positif dan negatif.",
            422,
        )

    if sign_convention == "NILAI_POSITIF" and has_negative:
        raise ApiError(
            "CN_USAGE_SIGN_TIDAK_KONSISTEN",
            "Konvensi NILAI_POSITIF tidak boleh menerima nilai negatif.",
            422,
        )

    header_total = Decimal("0.00")
    abs_total = Decimal("0.00")
    for entry in parsed_items:
        abs_val = abs(entry["raw_val"])
        stored_val = (
            quantize_money(-abs_val)
            if sign_convention == "POTONGAN_NEGATIF"
            else quantize_money(abs_val)
        )
        entry["nilai"] = stored_val
        header_total += stored_val
        abs_total += abs_val

    return parsed_items, quantize_money(header_total), quantize_money(abs_total)


def _validate_cn_entries_against_balance(
    division_id: uuid.UUID,
    entries: List[Dict[str, Any]],
    exclude_usage_id: Optional[uuid.UUID] = None,
    allow_over_usage: bool = False,
) -> None:
    if not entries:
        return

    cns = [item["cn"] for item in entries]
    if not allow_over_usage:
        for cn in cns:
            if cn.koreksi_dari_id is not None:
                raise ApiError(
                    "CN_KOREKSI_INVALID",
                    f"Credit Note {cn.no_cn} adalah dokumen koreksi dan tidak dapat digunakan.",
                    422,
                )
            if cn.status != "APPROVED":
                raise ApiError(
                    "CN_BELUM_APPROVED",
                    f"Credit Note {cn.no_cn} berstatus {cn.status}. Hanya CN berstatus APPROVED yang dapat dipakai.",
                    422,
                )

    reserved_map = get_cn_active_usage(
        [cn.id for cn in cns], exclude_usage_id=exclude_usage_id
    )
    toleransi = get_toleransi_cn(division_id)
    shortages: List[Dict[str, Any]] = []

    for item in entries:
        cn = item["cn"]
        nominal = quantize_money(item["nominal"])
        total_cn = quantize_money(cn.total_cn)
        used = reserved_map.get(cn.id, Decimal("0.00"))
        remaining = max(Decimal("0.00"), quantize_money(total_cn - used))
        if nominal > remaining + toleransi:
            shortages.append(
                {
                    "credit_note_id": str(cn.id),
                    "no_cn": cn.no_cn,
                    "total_cn": float(total_cn),
                    "used": float(used),
                    "remaining": float(remaining),
                    "requested": float(nominal),
                    "shortage": float(quantize_money(nominal - remaining)),
                }
            )

    if shortages and not allow_over_usage:
        first = shortages[0]
        raise ApiError(
            "CN_SALDO_TIDAK_CUKUP",
            (
                f"Pemakaian CN {first['no_cn']} melebihi sisa saldo "
                f"(sisa Rp {first['remaining']:,.2f}, diminta Rp {first['requested']:,.2f})."
            ),
            422,
            details={"shortages": shortages},
        )


def _validate_and_resolve_cns(
    division_id: uuid.UUID,
    abs_total: Decimal,
    cn_ids_input: Any,
    cn_amounts_input: Any,
    exclude_usage_id: Optional[uuid.UUID] = None,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    raw_amounts: Dict[str, Any] = (
        cn_amounts_input if isinstance(cn_amounts_input, dict) else {}
    )

    if not cn_ids_input and raw_amounts:
        cn_ids_input = list(raw_amounts.keys())

    if not cn_ids_input or not isinstance(cn_ids_input, list):
        raise ApiError(
            "VALIDATION_ERROR", "Minimal 1 Credit Note (cn_ids) wajib dipilih.", 422
        )

    seen_ids: set[uuid.UUID] = set()
    cns: List[CreditNote] = []
    for raw_id in cn_ids_input:
        cn_uuid = _parse_uuid(raw_id, "cn_id")
        if cn_uuid in seen_ids:
            raise ApiError(
                "VALIDATION_ERROR",
                "Credit Note tidak boleh duplikat dalam satu dokumen pemakaian.",
                422,
            )
        seen_ids.add(cn_uuid)

        cn = db.session.get(CreditNote, cn_uuid)
        if not cn:
            raise ApiError(
                "VALIDATION_ERROR", f"Credit Note {cn_uuid} tidak ditemukan.", 422
            )
        if cn.division_id != division_id:
            raise ApiError(
                "DIVISION_FORBIDDEN",
                "Akses ditolak: Credit Note berada di divisi berbeda.",
                403,
            )
        cns.append(cn)

    resolved: List[Dict[str, Any]] = []
    if not raw_amounts:
        if len(cns) == 1:
            resolved.append({"cn": cns[0], "nominal": abs_total})
        else:
            raise ApiError(
                "VALIDATION_ERROR",
                "Nominal per CN wajib diisi bila lebih dari satu CN.",
                422,
            )
    else:
        for cn in cns:
            key = str(cn.id)
            if key not in raw_amounts or raw_amounts[key] is None or raw_amounts[key] == "":
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"Nominal untuk CN {cn.no_cn} wajib diisi.",
                    422,
                )
            try:
                nominal = quantize_money(raw_amounts[key])
            except Exception:
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"Format nominal untuk CN {cn.no_cn} tidak valid.",
                    422,
                )
            if nominal <= Decimal("0.00"):
                raise ApiError(
                    "VALIDATION_ERROR",
                    f"Nominal pemakaian CN {cn.no_cn} harus lebih besar dari 0.",
                    422,
                )
            resolved.append({"cn": cn, "nominal": nominal})

    sum_cn = sum((item["nominal"] for item in resolved), Decimal("0.00"))
    toleransi = get_toleransi_cn(division_id)
    residual = quantize_money(abs_total - sum_cn)
    if abs(residual) > toleransi:
        raise ApiError(
            "CN_USAGE_TIDAK_SEIMBANG",
            f"Total potongan DO ({abs_total}) tidak sama dengan total CN ({sum_cn}). Selisih residual: {residual}.",
            422,
        )

    _validate_cn_entries_against_balance(
        division_id=division_id,
        entries=resolved,
        exclude_usage_id=exclude_usage_id,
    )

    return resolved, []


def _collect_cn_date_warnings(
    cns: List[CreditNote], tgl_bayar: date
) -> List[str]:
    warnings: List[str] = []
    for cn in cns:
        if cn.tgl_cn and cn.tgl_cn > tgl_bayar:
            warnings.append(
                f"Tanggal CN {cn.no_cn} ({cn.tgl_cn.isoformat()}) lebih baru dari tanggal bayar ({tgl_bayar.isoformat()})."
            )
    return warnings


def _spent_by_cn_map(cn_ids: List[uuid.UUID]) -> Dict[uuid.UUID, Decimal]:
    if not cn_ids:
        return {}
    rows = (
        db.session.query(
            CnUsageCn.credit_note_id,
            CnUsageCn.nominal,
            CnUsage.koreksi_dari_id,
        )
        .join(CnUsage, CnUsage.id == CnUsageCn.cn_usage_id)
        .filter(
            CnUsageCn.credit_note_id.in_(cn_ids),
            CnUsage.status == "APPROVED",
        )
        .all()
    )
    totals: Dict[uuid.UUID, Decimal] = {cid: Decimal("0.00") for cid in cn_ids}
    for cid, nominal, koreksi_dari_id in rows:
        if koreksi_dari_id is None:
            totals[cid] = quantize_money(totals[cid] + nominal)
        else:
            totals[cid] = quantize_money(totals[cid] - nominal)
    return totals


class CnUsageService:
    @staticmethod
    def log_audit(
        entity_id: uuid.UUID,
        action: str,
        actor_id: uuid.UUID,
        division_id: uuid.UUID,
        old_val: Optional[Dict[str, Any]] = None,
        new_val: Optional[Dict[str, Any]] = None,
    ) -> None:
        audit = PromoAudit(
            division_id=division_id,
            actor_id=actor_id,
            entity="cn_usage",
            entity_id=entity_id,
            action=action,
            detail={"old": old_val, "new": new_val} if (old_val or new_val) else None,
        )
        db.session.add(audit)

    @staticmethod
    def generate_no_usage(division_id: uuid.UUID, tahun: int) -> str:
        # Lock the division row so parallel requests receive distinct sequence numbers.
        division = (
            db.session.query(Division)
            .filter_by(id=division_id)
            .with_for_update()
            .first()
        )
        if not division:
            raise ApiError("VALIDATION_ERROR", "Divisi tidak ditemukan.", 422)

        setting = get_setting(division_id, "cn_penomoran")
        prefix = "USAGE"
        fmt = "{prefix}-{div}-{yyyy}-{seq:03d}"
        if isinstance(setting, dict):
            prefix = str(setting.get("prefix") or prefix)
            fmt = str(setting.get("format") or fmt)

        if "{seq" in fmt:
            head = fmt.split("{seq", 1)[0].format(
                prefix=prefix, div=division.code, yyyy=tahun
            )
        else:
            head = f"{prefix}-{division.code}-{tahun}-"

        existing_rows = (
            db.session.query(CnUsage.no_usage)
            .filter(
                CnUsage.division_id == division_id,
                CnUsage.no_usage.like(f"{head}%"),
            )
            .all()
        )

        max_seq = 0
        for (existing_no,) in existing_rows:
            if existing_no and existing_no.startswith(head):
                tail = existing_no[len(head) :]
                match = re.match(r"^(\d+)", tail)
                if match:
                    max_seq = max(max_seq, int(match.group(1)))

        next_seq = max_seq + 1
        try:
            return fmt.format(
                prefix=prefix, div=division.code, yyyy=tahun, seq=next_seq
            )
        except Exception:
            return f"{head}{next_seq:03d}"

    @staticmethod
    def status_pembayaran_cn(credit_note_id: uuid.UUID) -> Dict[str, Any]:
        cn = db.session.get(CreditNote, credit_note_id)
        if not cn:
            raise ApiError("NOT_FOUND", "Credit Note tidak ditemukan.", 404)

        spent_map = _spent_by_cn_map([cn.id])
        total_terpakai = spent_map.get(cn.id, Decimal("0.00"))
        total_cn = quantize_money(cn.total_cn)
        sisa = quantize_money(total_cn - total_terpakai)
        toleransi = get_toleransi_cn(cn.division_id)
        status = calc_status_pembayaran_cn(total_terpakai, total_cn, toleransi)

        return {
            "total_cn": float(total_cn),
            "total_terpakai": float(total_terpakai),
            "sisa": float(sisa),
            "status": status,
        }

    @staticmethod
    def list_usages(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        status: Optional[str] = None,
        sumber: Optional[str] = None,
        cn_id: Optional[uuid.UUID] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        query = CnUsage.query.filter_by(division_id=division_id)

        if periode_from:
            query = query.filter(
                CnUsage.tgl_bayar >= _parse_periode_bound(periode_from, is_end=False)
            )
        if periode_to:
            query = query.filter(
                CnUsage.tgl_bayar <= _parse_periode_bound(periode_to, is_end=True)
            )
        if status:
            query = query.filter(CnUsage.status == status)
        if sumber:
            query = query.filter(CnUsage.sumber == sumber)
        if cn_id:
            query = query.filter(
                exists().where(
                    CnUsageCn.cn_usage_id == CnUsage.id,
                    CnUsageCn.credit_note_id == cn_id,
                )
            )
        if q and q.strip():
            raw_term = f"%{q.strip()}%"
            cn_norm = normalize_cn_no(q)
            cn_term = f"%{cn_norm}%" if cn_norm else raw_term
            do_norm = normalize_do_no(q)
            do_term = f"%{do_norm}%" if do_norm else raw_term

            do_match = exists().where(
                CnUsageDo.cn_usage_id == CnUsage.id,
                or_(
                    CnUsageDo.no_do.ilike(raw_term),
                    CnUsageDo.no_do_norm.ilike(do_term),
                ),
            )
            cn_match = exists().where(
                CnUsageCn.cn_usage_id == CnUsage.id,
                CnUsageCn.credit_note_id == CreditNote.id,
                or_(
                    CreditNote.no_cn.ilike(raw_term),
                    CreditNote.no_cn_norm.ilike(cn_term),
                ),
            )
            query = query.filter(
                or_(
                    CnUsage.no_usage.ilike(raw_term),
                    CnUsage.no_usage_norm.ilike(cn_term),
                    do_match,
                    cn_match,
                )
            )

        total = query.count()
        items = (
            query.order_by(CnUsage.tgl_bayar.desc(), CnUsage.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

        data: List[Dict[str, Any]] = []
        for u in items:
            sum_do = quantize_money(
                sum((abs(b.nilai) for b in u.baris), Decimal("0.00"))
            )
            sum_cn = quantize_money(
                sum((c.nominal for c in u.pemakaian_cn), Decimal("0.00"))
            )
            selisih = quantize_money(sum_do - sum_cn)
            data.append(
                {
                    "id": str(u.id),
                    "division_id": str(u.division_id),
                    "no_usage": u.no_usage,
                    "tgl_bayar": u.tgl_bayar.isoformat() if u.tgl_bayar else None,
                    "total": float(u.total),
                    "sign_convention": u.sign_convention,
                    "unit": u.unit,
                    "sumber": u.sumber,
                    "status": u.status,
                    "is_locked": u.is_locked,
                    "koreksi_dari_id": str(u.koreksi_dari_id)
                    if u.koreksi_dari_id
                    else None,
                    "jumlah_do": len(u.baris),
                    "jumlah_cn": len(u.pemakaian_cn),
                    "sum_do": float(sum_do),
                    "sum_cn": float(sum_cn),
                    "selisih": float(selisih),
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                }
            )

        meta = {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": (total + size - 1) // size if total > 0 else 1,
        }
        return data, meta

    @staticmethod
    def get_usage_detail(
        usage_id: uuid.UUID, division_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)

        baris_data: List[Dict[str, Any]] = []
        for row in usage.baris:
            links_data = [
                {
                    "id": str(lk.id),
                    "credit_note_id": str(lk.credit_note_id),
                    "no_cn": lk.credit_note.no_cn if lk.credit_note else None,
                    "nominal": float(lk.nominal),
                    "status": lk.status,
                    "match_score": lk.match_score,
                    "confirmed_by": str(lk.confirmed_by) if lk.confirmed_by else None,
                    "confirmed_at": lk.confirmed_at.isoformat()
                    if lk.confirmed_at
                    else None,
                }
                for lk in row.links
            ]
            baris_data.append(
                {
                    "id": str(row.id),
                    "no_do": row.no_do,
                    "no_do_norm": row.no_do_norm,
                    "jenis_dokumen": row.jenis_dokumen,
                    "tgl_dokumen": row.tgl_dokumen.isoformat()
                    if row.tgl_dokumen
                    else None,
                    "nilai": float(row.nilai),
                    "unit": row.unit,
                    "keterangan": row.keterangan,
                    "links": links_data,
                }
            )

        used_cn_ids = [uc.credit_note_id for uc in usage.pemakaian_cn]
        spent_map = _spent_by_cn_map(used_cn_ids)
        toleransi = get_toleransi_cn(usage.division_id)

        cn_dipakai_data: List[Dict[str, Any]] = []
        for uc in usage.pemakaian_cn:
            cn = uc.credit_note
            total_cn = quantize_money(cn.total_cn) if cn else Decimal("0.00")
            terpakai = spent_map.get(uc.credit_note_id, Decimal("0.00"))
            sisa = quantize_money(total_cn - terpakai)
            pay_status = (
                calc_status_pembayaran_cn(terpakai, total_cn, toleransi)
                if cn
                else None
            )
            cn_dipakai_data.append(
                {
                    "credit_note_id": str(uc.credit_note_id),
                    "no_cn": cn.no_cn if cn else None,
                    "tgl_cn": cn.tgl_cn.isoformat() if cn and cn.tgl_cn else None,
                    "total_cn": float(total_cn),
                    "nominal": float(uc.nominal),
                    "status_pembayaran": pay_status,
                    "sisa": float(sisa),
                }
            )

        sum_do = quantize_money(
            sum((abs(b.nilai) for b in usage.baris), Decimal("0.00"))
        )
        sum_cn = quantize_money(
            sum((c.nominal for c in usage.pemakaian_cn), Decimal("0.00"))
        )
        selisih = quantize_money(sum_do - sum_cn)

        audits = (
            PromoAudit.query.filter_by(entity="cn_usage", entity_id=usage.id)
            .order_by(PromoAudit.ts.asc())
            .all()
        )
        actor_ids = {
            uid
            for uid in (
                [usage.created_by, usage.approved_by] + [a.actor_id for a in audits]
            )
            if uid is not None
        }
        actor_map: Dict[uuid.UUID, str] = {}
        if actor_ids:
            users = AppUser.query.filter(AppUser.id.in_(actor_ids)).all()
            actor_map = {u.id: (u.full_name or u.username) for u in users}

        audit_data = [
            {
                "id": a.id,
                "ts": a.ts.isoformat() if a.ts else None,
                "action": a.action,
                "field": a.field,
                "old_value": a.old_value,
                "new_value": a.new_value,
                "actor_id": str(a.actor_id) if a.actor_id else None,
                "actor": actor_map.get(a.actor_id) if a.actor_id else None,
                "detail": a.detail,
            }
            for a in audits
        ]

        return {
            "id": str(usage.id),
            "division_id": str(usage.division_id),
            "no_usage": usage.no_usage,
            "no_usage_norm": usage.no_usage_norm,
            "tgl_bayar": usage.tgl_bayar.isoformat() if usage.tgl_bayar else None,
            "total": float(usage.total),
            "sign_convention": usage.sign_convention,
            "unit": usage.unit,
            "sumber": usage.sumber,
            "import_batch_id": str(usage.import_batch_id)
            if usage.import_batch_id
            else None,
            "status": usage.status,
            "is_locked": usage.is_locked,
            "koreksi_dari_id": str(usage.koreksi_dari_id)
            if usage.koreksi_dari_id
            else None,
            "catatan": usage.catatan,
            "created_by": str(usage.created_by),
            "created_by_name": actor_map.get(usage.created_by),
            "submitted_at": usage.submitted_at.isoformat()
            if usage.submitted_at
            else None,
            "approved_by": str(usage.approved_by) if usage.approved_by else None,
            "approved_by_name": actor_map.get(usage.approved_by)
            if usage.approved_by
            else None,
            "approved_at": usage.approved_at.isoformat() if usage.approved_at else None,
            "reject_reason": usage.reject_reason,
            "created_at": usage.created_at.isoformat() if usage.created_at else None,
            "updated_at": usage.updated_at.isoformat() if usage.updated_at else None,
            "sum_do": float(sum_do),
            "sum_cn": float(sum_cn),
            "selisih": float(selisih),
            "baris": baris_data,
            "cn_dipakai": cn_dipakai_data,
            "audit": audit_data,
        }

    @staticmethod
    def create_usage(
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        tgl_bayar = (
            _parse_date(data["tgl_bayar"], "tgl_bayar")
            if data.get("tgl_bayar")
            else date.today()
        )
        sign_convention = str(
            data.get("sign_convention") or "POTONGAN_NEGATIF"
        ).upper()
        if sign_convention not in ALLOWED_SIGN_CONVENTIONS:
            raise ApiError(
                "VALIDATION_ERROR", "sign_convention tidak valid.", 422
            )

        sumber = str(data.get("sumber") or "MANUAL").upper()
        if sumber not in ALLOWED_SUMBER:
            raise ApiError("VALIDATION_ERROR", "sumber tidak valid.", 422)

        parsed_items, header_total, abs_total = _validate_and_prepare_items(
            data.get("items"), sign_convention
        )
        resolved_cns, _ = _validate_and_resolve_cns(
            division_id=division_id,
            abs_total=abs_total,
            cn_ids_input=data.get("cn_ids"),
            cn_amounts_input=data.get("cn_amounts"),
        )

        raw_no = str(data.get("no_usage") or "").strip()
        if raw_no:
            no_usage = raw_no
            no_usage_norm = normalize_cn_no(no_usage)
            if not no_usage_norm:
                raise ApiError(
                    "VALIDATION_ERROR", "Format no_usage tidak valid.", 422
                )
            dup = CnUsage.query.filter_by(
                division_id=division_id, no_usage_norm=no_usage_norm
            ).first()
            if dup:
                raise ApiError(
                    "CN_USAGE_NOMOR_DUPLIKAT",
                    f"Nomor pemakaian '{no_usage}' sudah terdaftar pada divisi ini.",
                    409,
                )
        else:
            no_usage = CnUsageService.generate_no_usage(division_id, tgl_bayar.year)
            no_usage_norm = normalize_cn_no(no_usage)

        usage = CnUsage(
            division_id=division_id,
            no_usage=no_usage,
            no_usage_norm=no_usage_norm,
            tgl_bayar=tgl_bayar,
            total=header_total,
            sign_convention=sign_convention,
            unit=data.get("unit"),
            sumber=sumber,
            status="DRAFT",
            catatan=data.get("catatan"),
            created_by=user_id,
        )
        db.session.add(usage)
        db.session.flush()

        for item in parsed_items:
            db.session.add(
                CnUsageDo(
                    cn_usage_id=usage.id,
                    division_id=division_id,
                    no_do=item["no_do"],
                    no_do_norm=item["no_do_norm"],
                    jenis_dokumen=item["jenis_dokumen"],
                    tgl_dokumen=item["tgl_dokumen"],
                    nilai=item["nilai"],
                    unit=item["unit"] or data.get("unit"),
                    keterangan=item["keterangan"],
                )
            )

        cns_used: List[CreditNote] = []
        for entry in resolved_cns:
            cn = entry["cn"]
            cns_used.append(cn)
            db.session.add(
                CnUsageCn(
                    cn_usage_id=usage.id,
                    credit_note_id=cn.id,
                    division_id=division_id,
                    nominal=entry["nominal"],
                )
            )

        warnings = _collect_cn_date_warnings(cns_used, tgl_bayar)

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="CREATE",
            actor_id=user_id,
            division_id=division_id,
            new_val={
                "no_usage": no_usage,
                "total": str(header_total),
                "jumlah_do": len(parsed_items),
                "jumlah_cn": len(cns_used),
            },
        )
        db.session.flush()
        sync_cn_visibility([cn.id for cn in cns_used])
        db.session.commit()

        detail = CnUsageService.get_usage_detail(usage.id, division_id)
        detail["warnings"] = warnings
        return detail

    @staticmethod
    def create_usage_from_import(
        division_id: uuid.UUID,
        user_id: uuid.UUID,
        import_batch_id: uuid.UUID,
        tgl_bayar: date,
        items: List[Dict[str, Any]],
        cn_rows_by_do: List[Dict[str, Any]],
        unit: Optional[str] = None,
        catatan: Optional[str] = None,
        allow_over_usage: bool = False,
    ) -> CnUsage:
        existing = CnUsage.query.filter_by(import_batch_id=import_batch_id).first()
        if existing:
            return existing

        precomputed_cn_totals: Dict[uuid.UUID, Decimal] = {}
        for idx, item in enumerate(items):
            cn_match = cn_rows_by_do[idx] if idx < len(cn_rows_by_do) else None
            if cn_match and cn_match.get("credit_note_id") is not None:
                cn_uuid = cn_match["credit_note_id"]
                abs_nominal = quantize_money(abs(item["nilai"]))
                if abs_nominal > Decimal("0.00"):
                    precomputed_cn_totals[cn_uuid] = quantize_money(
                        precomputed_cn_totals.get(cn_uuid, Decimal("0.00")) + abs_nominal
                    )

        if precomputed_cn_totals:
            cns_map = {
                cn.id: cn
                for cn in CreditNote.query.filter(
                    CreditNote.id.in_(list(precomputed_cn_totals.keys()))
                ).all()
            }
            balance_entries = [
                {"cn": cns_map[cid], "nominal": nom}
                for cid, nom in precomputed_cn_totals.items()
                if cid in cns_map
            ]
            _validate_cn_entries_against_balance(
                division_id=division_id,
                entries=balance_entries,
                allow_over_usage=allow_over_usage,
            )

        header_total = quantize_money(
            sum((item["nilai"] for item in items), Decimal("0.00"))
        )
        sign_convention = (
            "POTONGAN_NEGATIF" if header_total <= Decimal("0.00") else "NILAI_POSITIF"
        )
        no_usage = CnUsageService.generate_no_usage(division_id, tgl_bayar.year)
        no_usage_norm = normalize_cn_no(no_usage)

        usage = CnUsage(
            division_id=division_id,
            no_usage=no_usage,
            no_usage_norm=no_usage_norm,
            tgl_bayar=tgl_bayar,
            total=header_total,
            sign_convention=sign_convention,
            unit=unit,
            sumber="IMPORT",
            import_batch_id=import_batch_id,
            status="SUBMITTED",
            submitted_at=datetime.now(timezone.utc),
            catatan=catatan,
            created_by=user_id,
        )
        db.session.add(usage)
        db.session.flush()

        cn_totals: Dict[uuid.UUID, Decimal] = {}
        for idx, item in enumerate(items):
            do_row = CnUsageDo(
                cn_usage_id=usage.id,
                division_id=division_id,
                no_do=item["no_do"],
                no_do_norm=item["no_do_norm"],
                jenis_dokumen=item["jenis_dokumen"],
                tgl_dokumen=item.get("tgl_dokumen"),
                nilai=item["nilai"],
                unit=item.get("unit") or unit,
                keterangan=item.get("keterangan"),
                import_row_id=item.get("import_row_id"),
            )
            db.session.add(do_row)
            db.session.flush()

            cn_match = cn_rows_by_do[idx] if idx < len(cn_rows_by_do) else None
            if cn_match and cn_match.get("credit_note_id") is not None:
                cn_uuid = cn_match["credit_note_id"]
                abs_nominal = quantize_money(abs(item["nilai"]))
                if abs_nominal > Decimal("0.00"):
                    cn_totals[cn_uuid] = quantize_money(
                        cn_totals.get(cn_uuid, Decimal("0.00")) + abs_nominal
                    )
                    db.session.add(
                        CnUsageLink(
                            division_id=division_id,
                            cn_usage_do_id=do_row.id,
                            credit_note_id=cn_uuid,
                            nominal=abs_nominal,
                            status="SARAN",
                            match_score=100,
                        )
                    )

        for cn_uuid, nominal in cn_totals.items():
            if nominal > Decimal("0.00"):
                db.session.add(
                    CnUsageCn(
                        cn_usage_id=usage.id,
                        credit_note_id=cn_uuid,
                        division_id=division_id,
                        nominal=nominal,
                    )
                )

        db.session.flush()
        sync_cn_visibility(list(cn_totals.keys()))

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="CREATE",
            actor_id=user_id,
            division_id=division_id,
            new_val={
                "no_usage": no_usage,
                "sumber": "IMPORT",
                "import_batch_id": str(import_batch_id),
                "total": str(header_total),
            },
        )
        return usage

    @staticmethod
    def update_usage(
        usage_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)
        _ensure_editable(usage)

        old_snapshot = {
            "no_usage": usage.no_usage,
            "total": str(usage.total),
            "tgl_bayar": usage.tgl_bayar.isoformat() if usage.tgl_bayar else None,
        }

        if "no_usage" in data:
            new_no = str(data.get("no_usage") or "").strip()
            if not new_no:
                raise ApiError("VALIDATION_ERROR", "no_usage wajib diisi.", 422)
            new_norm = normalize_cn_no(new_no)
            dup = CnUsage.query.filter(
                CnUsage.division_id == division_id,
                CnUsage.no_usage_norm == new_norm,
                CnUsage.id != usage.id,
            ).first()
            if dup:
                raise ApiError(
                    "CN_USAGE_NOMOR_DUPLIKAT",
                    f"Nomor pemakaian '{new_no}' sudah terdaftar pada divisi ini.",
                    409,
                )
            usage.no_usage = new_no
            usage.no_usage_norm = new_norm

        if "tgl_bayar" in data and data["tgl_bayar"]:
            usage.tgl_bayar = _parse_date(data["tgl_bayar"], "tgl_bayar")
        if "unit" in data:
            usage.unit = data["unit"]
        if "catatan" in data:
            usage.catatan = data["catatan"]

        sign_convention = usage.sign_convention
        if "sign_convention" in data and data["sign_convention"]:
            sc = str(data["sign_convention"]).upper()
            if sc not in ALLOWED_SIGN_CONVENTIONS:
                raise ApiError("VALIDATION_ERROR", "sign_convention tidak valid.", 422)
            sign_convention = sc
            usage.sign_convention = sc

        if "items" in data:
            parsed_items, header_total, abs_total = _validate_and_prepare_items(
                data["items"], sign_convention
            )
            usage.baris.clear()
            db.session.flush()
            for item in parsed_items:
                usage.baris.append(
                    CnUsageDo(
                        division_id=division_id,
                        no_do=item["no_do"],
                        no_do_norm=item["no_do_norm"],
                        jenis_dokumen=item["jenis_dokumen"],
                        tgl_dokumen=item["tgl_dokumen"],
                        nilai=item["nilai"],
                        unit=item["unit"] or usage.unit,
                        keterangan=item["keterangan"],
                    )
                )
            usage.total = header_total
        else:
            abs_total = quantize_money(
                sum((abs(b.nilai) for b in usage.baris), Decimal("0.00"))
            )

        old_cn_ids = [uc.credit_note_id for uc in usage.pemakaian_cn]

        if "cn_ids" in data or "cn_amounts" in data:
            cn_ids_input = data.get("cn_ids")
            if cn_ids_input is None:
                cn_ids_input = [str(uc.credit_note_id) for uc in usage.pemakaian_cn]
            resolved_cns, _ = _validate_and_resolve_cns(
                division_id=division_id,
                abs_total=abs_total,
                cn_ids_input=cn_ids_input,
                cn_amounts_input=data.get("cn_amounts"),
                exclude_usage_id=usage.id,
            )
            usage.pemakaian_cn.clear()
            db.session.flush()
            for entry in resolved_cns:
                usage.pemakaian_cn.append(
                    CnUsageCn(
                        credit_note_id=entry["cn"].id,
                        division_id=division_id,
                        nominal=entry["nominal"],
                    )
                )
            cns_used = [entry["cn"] for entry in resolved_cns]
        else:
            sum_cn = quantize_money(
                sum((uc.nominal for uc in usage.pemakaian_cn), Decimal("0.00"))
            )
            residual = quantize_money(abs_total - sum_cn)
            if abs(residual) > get_toleransi_cn(division_id):
                raise ApiError(
                    "CN_USAGE_TIDAK_SEIMBANG",
                    f"Total potongan DO ({abs_total}) tidak sama dengan total CN ({sum_cn}). Selisih residual: {residual}.",
                    422,
                )
            cns_used = [uc.credit_note for uc in usage.pemakaian_cn if uc.credit_note]
            if usage.koreksi_dari_id is None and usage.pemakaian_cn:
                _validate_cn_entries_against_balance(
                    division_id=division_id,
                    entries=[
                        {"cn": uc.credit_note, "nominal": uc.nominal}
                        for uc in usage.pemakaian_cn
                        if uc.credit_note
                    ],
                    exclude_usage_id=usage.id,
                )

        warnings = _collect_cn_date_warnings(cns_used, usage.tgl_bayar)

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="UPDATE",
            actor_id=user_id,
            division_id=division_id,
            old_val=old_snapshot,
            new_val={
                "no_usage": usage.no_usage,
                "total": str(usage.total),
                "tgl_bayar": usage.tgl_bayar.isoformat() if usage.tgl_bayar else None,
            },
        )
        db.session.flush()
        sync_cn_visibility(old_cn_ids + [cn.id for cn in cns_used])
        db.session.commit()

        detail = CnUsageService.get_usage_detail(usage.id, division_id)
        detail["warnings"] = warnings
        return detail

    @staticmethod
    def submit_usage(
        usage_id: uuid.UUID,
        user_id: uuid.UUID,
        division_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)
        if usage.status not in EDITABLE_STATUSES:
            raise ApiError(
                "CN_USAGE_NOT_EDITABLE",
                f"Dokumen pemakaian berstatus {usage.status} tidak dapat diajukan.",
                409,
            )
        if not usage.baris:
            raise ApiError(
                "VALIDATION_ERROR",
                "Dokumen pemakaian harus memiliki minimal 1 baris DO.",
                422,
            )

        if usage.sumber != "IMPORT":
            if not usage.pemakaian_cn:
                raise ApiError(
                    "VALIDATION_ERROR",
                    "Dokumen pemakaian harus memiliki minimal 1 CN sebelum diajukan.",
                    422,
                )
            abs_total = quantize_money(
                sum((abs(b.nilai) for b in usage.baris), Decimal("0.00"))
            )
            sum_cn = quantize_money(
                sum((uc.nominal for uc in usage.pemakaian_cn), Decimal("0.00"))
            )
            residual = quantize_money(abs_total - sum_cn)
            if abs(residual) > get_toleransi_cn(usage.division_id):
                raise ApiError(
                    "CN_USAGE_TIDAK_SEIMBANG",
                    f"Total potongan DO ({abs_total}) tidak sama dengan total CN ({sum_cn}). Selisih residual: {residual}.",
                    422,
                )

        if usage.koreksi_dari_id is None and usage.pemakaian_cn:
            has_br4_override = (
                usage.import_batch_id is not None
                and PromoAudit.query.filter_by(
                    entity="import_batch",
                    entity_id=usage.import_batch_id,
                    action="BR4_ADMIN_OVERRIDE",
                ).first()
                is not None
            )
            if not has_br4_override:
                _validate_cn_entries_against_balance(
                    division_id=usage.division_id,
                    entries=[
                        {"cn": uc.credit_note, "nominal": uc.nominal}
                        for uc in usage.pemakaian_cn
                        if uc.credit_note
                    ],
                    exclude_usage_id=usage.id,
                )

        old_status = usage.status
        usage.status = "SUBMITTED"
        usage.submitted_at = datetime.now(timezone.utc)
        CnUsageService.log_audit(
            entity_id=usage.id,
            action="SUBMIT",
            actor_id=user_id,
            division_id=usage.division_id,
            old_val={"status": old_status},
            new_val={"status": "SUBMITTED"},
        )
        db.session.flush()
        sync_cn_visibility([uc.credit_note_id for uc in usage.pemakaian_cn])
        db.session.commit()
        return {"id": str(usage.id), "status": usage.status}

    @staticmethod
    def approve_usage(
        usage_id: uuid.UUID,
        user_id: uuid.UUID,
        division_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)
        if usage.status != "SUBMITTED":
            raise ApiError(
                "CN_USAGE_INVALID_STATUS",
                f"Hanya dokumen berstatus SUBMITTED yang dapat disetujui (status saat ini: {usage.status}).",
                409,
            )
        if usage.created_by == user_id:
            raise ApiError(
                "CN_SELF_APPROVAL",
                "Maker-checker violation: Anda tidak dapat menyetujui dokumen pemakaian yang Anda buat sendiri.",
                403,
            )

        if usage.koreksi_dari_id is None and usage.pemakaian_cn:
            has_br4_override = (
                usage.import_batch_id is not None
                and PromoAudit.query.filter_by(
                    entity="import_batch",
                    entity_id=usage.import_batch_id,
                    action="BR4_ADMIN_OVERRIDE",
                ).first()
                is not None
            )
            if not has_br4_override:
                _validate_cn_entries_against_balance(
                    division_id=usage.division_id,
                    entries=[
                        {"cn": uc.credit_note, "nominal": uc.nominal}
                        for uc in usage.pemakaian_cn
                        if uc.credit_note
                    ],
                    exclude_usage_id=usage.id,
                )

        usage.status = "APPROVED"
        usage.approved_by = user_id
        usage.approved_at = datetime.now(timezone.utc)
        usage.reject_reason = None

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="APPROVE",
            actor_id=user_id,
            division_id=usage.division_id,
            old_val={"status": "SUBMITTED"},
            new_val={"status": "APPROVED"},
        )
        db.session.flush()
        sync_cn_visibility([uc.credit_note_id for uc in usage.pemakaian_cn])
        db.session.commit()
        return {"id": str(usage.id), "status": usage.status}

    @staticmethod
    def reject_usage(
        usage_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
        division_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)
        if usage.status != "SUBMITTED":
            raise ApiError(
                "CN_USAGE_INVALID_STATUS",
                "Hanya dokumen berstatus SUBMITTED yang dapat ditolak.",
                409,
            )
        if not reason or len(reason.strip()) < 10:
            raise ApiError(
                "VALIDATION_ERROR",
                "Alasan penolakan wajib diisi minimal 10 karakter.",
                422,
            )

        cleaned = reason.strip()
        usage.status = "REJECTED"
        usage.reject_reason = cleaned

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="REJECT",
            actor_id=user_id,
            division_id=usage.division_id,
            old_val={"status": "SUBMITTED"},
            new_val={"status": "REJECTED", "reason": cleaned},
        )
        db.session.flush()
        sync_cn_visibility([uc.credit_note_id for uc in usage.pemakaian_cn])
        db.session.commit()
        return {"id": str(usage.id), "status": usage.status, "reason": cleaned}

    @staticmethod
    def create_koreksi(
        usage_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        orig = _get_usage_or_404(usage_id, division_id)
        if orig.koreksi_dari_id is not None:
            raise ApiError(
                "CN_KOREKSI_INVALID",
                "Tidak dapat membuat koreksi dari dokumen yang sudah merupakan koreksi.",
                422,
            )

        if data.get("no_usage"):
            no_usage = str(data["no_usage"]).strip()
            no_usage_norm = normalize_cn_no(no_usage)
            if not no_usage_norm:
                raise ApiError(
                    "VALIDATION_ERROR", "Format no_usage tidak valid.", 422
                )
            dup = CnUsage.query.filter_by(
                division_id=division_id, no_usage_norm=no_usage_norm
            ).first()
            if dup:
                raise ApiError(
                    "CN_USAGE_NOMOR_DUPLIKAT",
                    f"Nomor pemakaian '{no_usage}' sudah terdaftar pada divisi ini.",
                    409,
                )
        else:
            no_usage, no_usage_norm = _generate_koreksi_no_usage(
                division_id, orig.no_usage
            )

        tgl_bayar = (
            _parse_date(data["tgl_bayar"], "tgl_bayar")
            if data.get("tgl_bayar")
            else date.today()
        )
        flipped_total = quantize_money(-orig.total)
        sign_conv = (
            "NILAI_POSITIF" if flipped_total > Decimal("0.00") else "POTONGAN_NEGATIF"
        )

        kor = CnUsage(
            division_id=division_id,
            no_usage=no_usage,
            no_usage_norm=no_usage_norm,
            tgl_bayar=tgl_bayar,
            total=flipped_total,
            sign_convention=sign_conv,
            unit=orig.unit,
            sumber=orig.sumber,
            status="DRAFT",
            koreksi_dari_id=orig.id,
            catatan=data.get("catatan") or f"Koreksi dari {orig.no_usage}",
            created_by=user_id,
        )
        db.session.add(kor)
        db.session.flush()

        for row in orig.baris:
            db.session.add(
                CnUsageDo(
                    cn_usage_id=kor.id,
                    division_id=division_id,
                    no_do=row.no_do,
                    no_do_norm=row.no_do_norm,
                    jenis_dokumen=row.jenis_dokumen,
                    tgl_dokumen=row.tgl_dokumen,
                    nilai=quantize_money(-row.nilai),
                    unit=row.unit,
                    keterangan=row.keterangan,
                )
            )

        for uc in orig.pemakaian_cn:
            db.session.add(
                CnUsageCn(
                    cn_usage_id=kor.id,
                    credit_note_id=uc.credit_note_id,
                    division_id=division_id,
                    nominal=uc.nominal,
                )
            )

        CnUsageService.log_audit(
            entity_id=kor.id,
            action="CREATE_KOREKSI",
            actor_id=user_id,
            division_id=division_id,
            new_val={
                "koreksi_dari_id": str(orig.id),
                "no_usage": kor.no_usage,
                "total": str(kor.total),
            },
        )
        db.session.flush()
        sync_cn_visibility([uc.credit_note_id for uc in orig.pemakaian_cn])
        db.session.commit()
        return CnUsageService.get_usage_detail(kor.id, division_id)

    @staticmethod
    def confirm_link(
        usage_id: uuid.UUID,
        link_id: uuid.UUID,
        division_id: uuid.UUID,
        status: str,
        nominal: Optional[Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        usage = _get_usage_or_404(usage_id, division_id)
        link = db.session.get(CnUsageLink, link_id)
        if (
            not link
            or link.division_id != division_id
            or not link.usage_do
            or link.usage_do.cn_usage_id != usage.id
        ):
            raise ApiError("VALIDATION_ERROR", "Link pasangan tidak ditemukan.", 404)

        next_status = str(status or "").strip().upper()
        if next_status not in ALLOWED_LINK_STATUSES:
            raise ApiError(
                "VALIDATION_ERROR",
                "Status pasangan harus SARAN atau DIKONFIRMASI.",
                422,
            )

        if nominal is not None and nominal != "":
            try:
                requested_nominal = quantize_money(nominal)
            except Exception:
                raise ApiError("VALIDATION_ERROR", "Format nominal tidak valid.", 422)
            if requested_nominal != quantize_money(link.nominal):
                raise ApiError(
                    "VALIDATION_ERROR",
                    "Konfirmasi link tidak dapat mengubah nominal pemakaian CN.",
                    422,
                )

        old_status = link.status
        link.status = next_status
        if next_status == "DIKONFIRMASI":
            link.confirmed_by = user_id
            link.confirmed_at = datetime.now(timezone.utc)
        else:
            link.confirmed_by = None
            link.confirmed_at = None

        CnUsageService.log_audit(
            entity_id=usage.id,
            action="CONFIRM_LINK",
            actor_id=user_id,
            division_id=division_id,
            old_val={"link_id": str(link.id), "status": old_status},
            new_val={"link_id": str(link.id), "status": next_status},
        )
        db.session.commit()

        return {
            "id": str(link.id),
            "cn_usage_do_id": str(link.cn_usage_do_id),
            "credit_note_id": str(link.credit_note_id),
            "no_cn": link.credit_note.no_cn if link.credit_note else None,
            "nominal": float(link.nominal),
            "status": link.status,
            "match_score": link.match_score,
            "confirmed_by": str(link.confirmed_by) if link.confirmed_by else None,
            "confirmed_at": link.confirmed_at.isoformat()
            if link.confirmed_at
            else None,
        }

    @staticmethod
    def suggest_links(
        usage_id: uuid.UUID, division_id: uuid.UUID
    ) -> List[Dict[str, Any]]:
        usage = _get_usage_or_404(usage_id, division_id)
        if not usage.baris:
            return []

        used_cn_ids = {uc.credit_note_id for uc in usage.pemakaian_cn}
        candidate_cns = (
            CreditNote.query.filter(
                CreditNote.division_id == division_id,
                CreditNote.total_cn > Decimal("0.00"),
                CreditNote.koreksi_dari_id.is_(None),
            )
            .order_by(CreditNote.tgl_cn.desc(), CreditNote.created_at.desc())
            .limit(300)
            .all()
        )
        if not candidate_cns:
            return []

        spent_map = _spent_by_cn_map([cn.id for cn in candidate_cns])

        existing_links: Dict[Tuple[uuid.UUID, uuid.UUID], CnUsageLink] = {}
        for row in usage.baris:
            for lk in row.links:
                existing_links[(row.id, lk.credit_note_id)] = lk

        for row in usage.baris:
            row_abs = quantize_money(abs(row.nilai))
            if row_abs <= Decimal("0.00"):
                continue

            scored: List[Tuple[int, CreditNote, Decimal]] = []
            for cn in candidate_cns:
                sisa = quantize_money(cn.total_cn - spent_map.get(cn.id, Decimal("0.00")))
                if sisa <= Decimal("0.00") and cn.id not in used_cn_ids:
                    continue

                score = 15  # Same division
                if cn.tgl_cn and usage.tgl_bayar and cn.tgl_cn <= usage.tgl_bayar:
                    score += 25
                if sisa > Decimal("0.00"):
                    score += 20

                ref_amount = sisa if sisa > Decimal("0.00") else cn.total_cn
                denom = max(row_abs, ref_amount, Decimal("1.00"))
                rel_diff = abs(row_abs - ref_amount) / denom
                closeness = max(Decimal("0.00"), Decimal("1.00") - rel_diff)
                score += int((closeness * Decimal("40")).quantize(Decimal("1")))
                score = min(100, max(0, score))

                # Prefer CNs already selected on this usage document when scores tie
                sort_boost = 1 if cn.id in used_cn_ids else 0
                scored.append((score + sort_boost, min(100, score), cn, sisa))

            scored.sort(key=lambda item: item[0], reverse=True)
            for _, final_score, cn, sisa in scored[:3]:
                pair = (row.id, cn.id)
                if pair in existing_links:
                    existing = existing_links[pair]
                    if existing.status == "SARAN":
                        existing.match_score = final_score
                else:
                    suggested_nominal = (
                        min(row_abs, sisa) if sisa > Decimal("0.00") else row_abs
                    )
                    lk = CnUsageLink(
                        division_id=division_id,
                        cn_usage_do_id=row.id,
                        credit_note_id=cn.id,
                        nominal=quantize_money(suggested_nominal),
                        status="SARAN",
                        match_score=final_score,
                    )
                    db.session.add(lk)
                    existing_links[pair] = lk

        db.session.commit()
        db.session.refresh(usage)

        all_links: List[Dict[str, Any]] = []
        for row in usage.baris:
            for lk in row.links:
                all_links.append(
                    {
                        "id": str(lk.id),
                        "cn_usage_do_id": str(row.id),
                        "no_do": row.no_do,
                        "nilai_do": float(row.nilai),
                        "credit_note_id": str(lk.credit_note_id),
                        "no_cn": lk.credit_note.no_cn if lk.credit_note else None,
                        "tgl_cn": lk.credit_note.tgl_cn.isoformat()
                        if lk.credit_note and lk.credit_note.tgl_cn
                        else None,
                        "total_cn": float(lk.credit_note.total_cn)
                        if lk.credit_note
                        else None,
                        "nominal": float(lk.nominal),
                        "status": lk.status,
                        "match_score": lk.match_score,
                        "confirmed_by": str(lk.confirmed_by)
                        if lk.confirmed_by
                        else None,
                        "confirmed_at": lk.confirmed_at.isoformat()
                        if lk.confirmed_at
                        else None,
                    }
                )

        all_links.sort(
            key=lambda x: (x["match_score"] if x["match_score"] is not None else -1),
            reverse=True,
        )
        return all_links
