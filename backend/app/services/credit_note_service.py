import calendar
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import exists, or_

from app import db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn
from app.models.user import AppUser
from app.services.budget_service import (
    BUDGET_TOLERANCE,
    get_claim_cn_ceiling_base,
    get_claim_cn_usage,
    get_cn_active_usage,
    sync_claim_visibility,
    sync_cn_visibility,
    visibility_status_for,
)
from app.services.cn_usage_service import _spent_by_cn_map
from app.services.setting_service import (
    get_pph_rate,
    get_ppn_rate,
    get_toleransi_cn,
)
from app.utils.money import (
    quantize_money,
    selisih_cn,
    status_pembayaran_cn as calc_status_pembayaran_cn,
    status_selisih,
    total_claim,
)
from app.utils.normalizer import normalize_cn_no

ALLOWED_JENIS = {"CN", "TF"}
ALLOWED_SUMBER = {"IMPORT", "MANUAL", "LEGACY"}
ALLOWED_ALIAS_SOURCES = {"PRINCIPAL_DMS", "GL_BR4", "LEGACY_LEDGER", "MANUAL"}
EDITABLE_STATUSES = {"DRAFT", "REJECTED"}


def _parse_uuid(value: Any, field_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        raise ApiError("VALIDATION_ERROR", f"Format {field_name} tidak valid.", 422)


def _clean_optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def _parse_date(value: Any, field_name: str = "tgl_cn") -> date:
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


def _resolve_tax_and_total(
    division_id: uuid.UUID,
    data: Dict[str, Any],
) -> Dict[str, Any]:
    has_dpp = data.get("dpp") is not None and data.get("dpp") != ""
    has_ppn = (data.get("ppn_amount") is not None and data.get("ppn_amount") != "") or (
        data.get("ppn") is not None and data.get("ppn") != ""
    )
    has_pph = (data.get("pph_amount") is not None and data.get("pph_amount") != "") or (
        data.get("pph") is not None and data.get("pph") != ""
    )

    default_ppn_rate = quantize_money(get_ppn_rate(division_id))
    default_pph_rate = quantize_money(get_pph_rate(division_id))

    ppn_rate = (
        quantize_money(data["ppn_rate"])
        if data.get("ppn_rate") is not None
        else default_ppn_rate
    )
    pph_rate = (
        quantize_money(data["pph_rate"])
        if data.get("pph_rate") is not None
        else default_pph_rate
    )

    if has_dpp or has_ppn or has_pph:
        dpp = quantize_money(data.get("dpp") or 0)
        raw_ppn = (
            data.get("ppn_amount")
            if data.get("ppn_amount") is not None
            else data.get("ppn", 0)
        )
        raw_pph = (
            data.get("pph_amount")
            if data.get("pph_amount") is not None
            else data.get("pph", 0)
        )
        ppn_amount = quantize_money(raw_ppn or 0)
        pph_amount = quantize_money(raw_pph or 0)
        computed_total = total_claim(dpp, ppn_amount, pph_amount)
        is_ppn_included = bool(data.get("is_ppn_included", ppn_amount > Decimal("0.00")))
        return {
            "total_cn": computed_total,
            "is_ppn_included": is_ppn_included,
            "ppn_rate": ppn_rate,
            "dpp": dpp,
            "ppn_amount": ppn_amount,
            "pph_rate": pph_rate,
            "pph_amount": pph_amount,
            "total_net": computed_total,
        }

    if data.get("total_cn") is None or data.get("total_cn") == "":
        raise ApiError(
            "VALIDATION_ERROR",
            "total_cn atau komponen pajak (dpp) wajib diisi.",
            422,
        )

    total_cn = quantize_money(data["total_cn"])
    is_ppn_included = bool(data.get("is_ppn_included", True))
    if is_ppn_included:
        dpp = quantize_money(total_cn / (Decimal("1") + ppn_rate / Decimal("100")))
        ppn_amount = quantize_money(total_cn - dpp)
    else:
        dpp = total_cn
        ppn_amount = Decimal("0.00")

    pph_amount = quantize_money(dpp * pph_rate / Decimal("100"))
    total_net = quantize_money(total_cn - pph_amount)
    return {
        "total_cn": total_cn,
        "is_ppn_included": is_ppn_included,
        "ppn_rate": ppn_rate,
        "dpp": dpp,
        "ppn_amount": ppn_amount,
        "pph_rate": pph_rate,
        "pph_amount": pph_amount,
        "total_net": total_net,
    }


def _check_claim_cn_warning(
    division_id: uuid.UUID,
    items: List[Dict[str, Any]],
    exclude_cn_id: Optional[uuid.UUID] = None,
    confirm_over_claim: bool = False,
) -> List[Dict[str, Any]]:
    """Verify FR-66 claim ceiling and require explicit confirmation when exceeded."""
    claim_ids = [item["claim"].id for item in items]
    used_map = get_claim_cn_usage(claim_ids, exclude_cn_id=exclude_cn_id)
    toleransi = get_toleransi_cn(division_id)
    warnings: List[Dict[str, Any]] = []

    for item in items:
        claim = item["claim"]
        nominal = item["nominal"]
        ceiling_base = get_claim_cn_ceiling_base(claim)
        if ceiling_base <= Decimal("0.00"):
            continue
        already_allocated = used_map.get(claim.id, Decimal("0.00"))
        projected = quantize_money(already_allocated + nominal)
        if projected > quantize_money(ceiling_base + toleransi):
            excess = quantize_money(projected - ceiling_base)
            warnings.append(
                {
                    "claim_id": str(claim.id),
                    "no_claim": claim.no_claim,
                    "ceiling": float(ceiling_base),
                    "already_allocated": float(already_allocated),
                    "attempted": float(nominal),
                    "projected_total": float(projected),
                    "excess_amount": float(excess),
                }
            )

    if warnings and not confirm_over_claim:
        first = warnings[0]
        raise ApiError(
            "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED",
            (
                f"Alokasi CN untuk Claim {first['no_claim']} melebihi batas klaim "
                f"(Rp {first['ceiling']:,.2f}; teralokasi + diajukan Rp {first['projected_total']:,.2f}, "
                f"lebih Rp {first['excess_amount']:,.2f}). Konfirmasi diperlukan untuk melanjutkan."
            ),
            422,
            details={"warnings": warnings},
        )
    return warnings


def _validate_allocations(
    division_id: uuid.UUID,
    total_cn: Decimal,
    alokasi_input: Any,
    allow_negative: bool = False,
    exclude_cn_id: Optional[uuid.UUID] = None,
    confirm_over_claim: bool = False,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not alokasi_input or not isinstance(alokasi_input, list):
        raise ApiError(
            "CN_ALOKASI_TIDAK_LENGKAP",
            "Alokasi klaim wajib diisi minimal 1 klaim.",
            422,
        )

    items = list(alokasi_input)
    if len(items) == 1 and items[0].get("nominal") is None:
        items[0] = {**items[0], "nominal": total_cn}
    elif len(items) > 1 and any(item.get("nominal") is None for item in items):
        raise ApiError(
            "CN_ALOKASI_TIDAK_LENGKAP",
            "Setiap alokasi harus menyertakan nominal jika lebih dari satu klaim.",
            422,
        )

    seen_claims: set[uuid.UUID] = set()
    resolved: List[Dict[str, Any]] = []
    has_explicit_primary = any(bool(item.get("is_primary")) for item in items)

    for idx, item in enumerate(items):
        if not item.get("claim_id"):
            raise ApiError("VALIDATION_ERROR", "claim_id wajib diisi pada alokasi.", 422)

        claim_uuid = _parse_uuid(item["claim_id"], "claim_id")
        if claim_uuid in seen_claims:
            raise ApiError(
                "VALIDATION_ERROR", "Klaim tidak boleh duplikat dalam satu CN.", 422
            )
        seen_claims.add(claim_uuid)

        claim = db.session.get(Claim, claim_uuid)
        if not claim:
            raise ApiError(
                "VALIDATION_ERROR", f"Claim {claim_uuid} tidak ditemukan.", 422
            )
        if claim.division_id != division_id:
            raise ApiError(
                "DIVISION_FORBIDDEN",
                "Akses ditolak: Claim berada di divisi berbeda.",
                403,
            )
        if not allow_negative and claim.status != "APPROVED":
            raise ApiError(
                "CLAIM_BELUM_APPROVED",
                f"Claim {claim.no_claim} berstatus {claim.status}. Hanya Claim berstatus APPROVED yang dapat dialokasikan ke Credit Note.",
                422,
            )

        nominal = quantize_money(item["nominal"])
        if nominal == Decimal("0.00"):
            raise ApiError(
                "VALIDATION_ERROR", "Nominal alokasi tidak boleh 0.", 422
            )
        if not allow_negative and nominal <= Decimal("0.00"):
            raise ApiError(
                "VALIDATION_ERROR", "Nominal alokasi harus lebih besar dari 0.", 422
            )

        selisih = selisih_cn(nominal, claim.total_claim)
        is_primary = bool(item.get("is_primary")) if has_explicit_primary else (idx == 0)
        resolved.append(
            {
                "claim": claim,
                "nominal": nominal,
                "selisih": selisih,
                "is_primary": is_primary,
                "catatan": item.get("catatan"),
            }
        )

    total_alokasi = sum((r["nominal"] for r in resolved), Decimal("0.00"))
    toleransi = get_toleransi_cn(division_id)
    residual = quantize_money(total_cn - total_alokasi)
    if abs(residual) > toleransi:
        raise ApiError(
            "CN_ALOKASI_TIDAK_LENGKAP",
            f"Total alokasi ({total_alokasi}) tidak sama dengan total CN ({total_cn}). Selisih residual: {residual}.",
            422,
        )

    over_claim_warnings: List[Dict[str, Any]] = []
    if not allow_negative:
        over_claim_warnings = _check_claim_cn_warning(
            division_id=division_id,
            items=resolved,
            exclude_cn_id=exclude_cn_id,
            confirm_over_claim=confirm_over_claim,
        )

    return resolved, over_claim_warnings


def _get_cn_or_raise(
    cn_id: uuid.UUID, division_id: Optional[uuid.UUID] = None
) -> CreditNote:
    cn = db.session.get(CreditNote, cn_id)
    if not cn:
        raise ApiError("NOT_FOUND", "Credit Note tidak ditemukan.", 404)
    if division_id is not None and cn.division_id != division_id:
        raise ApiError(
            "DIVISION_FORBIDDEN",
            "Akses ditolak: Credit Note berada di divisi berbeda.",
            403,
        )
    return cn


def _ensure_editable(cn: CreditNote) -> None:
    if cn.status not in EDITABLE_STATUSES or cn.is_locked:
        raise ApiError(
            "CN_NOT_EDITABLE",
            f"Credit Note berstatus {cn.status} tidak dapat diubah.",
            409,
        )


def _generate_koreksi_no_cn(division_id: uuid.UUID, base_no_cn: str) -> Tuple[str, str]:
    candidate = f"{base_no_cn}-KOR"
    candidate_norm = normalize_cn_no(candidate)
    suffix = 2
    while CreditNote.query.filter_by(
        division_id=division_id, no_cn_norm=candidate_norm
    ).first():
        candidate = f"{base_no_cn}-KOR-{suffix}"
        candidate_norm = normalize_cn_no(candidate)
        suffix += 1
    return candidate, candidate_norm


def _allocation_balance_info(cn: CreditNote) -> Dict[str, Any]:
    total_alokasi = sum((al.nominal for al in cn.alokasi), Decimal("0.00"))
    residual = quantize_money(cn.total_cn - total_alokasi)
    toleransi = get_toleransi_cn(cn.division_id)
    is_balanced = abs(residual) <= toleransi
    info: Dict[str, Any] = {
        "is_balanced": is_balanced,
        "residual": float(residual),
    }
    if not is_balanced:
        info["warning"] = (
            f"Total alokasi ({total_alokasi}) belum sama dengan total CN ({cn.total_cn}). Residual: {residual}."
        )
    return info


class CreditNoteService:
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
            entity="credit_note",
            entity_id=entity_id,
            action=action,
            detail={"old": old_val, "new": new_val} if (old_val or new_val) else None,
        )
        db.session.add(audit)

    @staticmethod
    def list_credit_notes(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        status: Optional[str] = None,
        sumber: Optional[str] = None,
        jenis: Optional[str] = None,
        claim_id: Optional[uuid.UUID] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        query = CreditNote.query.filter_by(division_id=division_id)

        if periode_from:
            query = query.filter(
                CreditNote.tgl_cn >= _parse_periode_bound(periode_from, is_end=False)
            )
        if periode_to:
            query = query.filter(
                CreditNote.tgl_cn <= _parse_periode_bound(periode_to, is_end=True)
            )
        if status == "HIDDEN":
            query = query.filter(CreditNote.is_hidden.is_(True))
        elif status:
            query = query.filter(CreditNote.status == status)
            if not (q and q.strip()):
                query = query.filter(CreditNote.is_hidden.is_(False))
        elif not (q and q.strip()):
            query = query.filter(CreditNote.is_hidden.is_(False))
        if sumber:
            query = query.filter(CreditNote.sumber == sumber)
        if jenis and jenis.strip():
            clean_jenis = jenis.strip().upper()
            if clean_jenis not in ALLOWED_JENIS:
                raise ApiError(
                    "VALIDATION_ERROR", "Jenis harus 'CN' atau 'TF'.", 422
                )
            query = query.filter(CreditNote.jenis == clean_jenis)
        if claim_id:
            query = query.filter(
                exists().where(
                    CnAlokasi.credit_note_id == CreditNote.id,
                    CnAlokasi.claim_id == claim_id,
                )
            )
        if q and q.strip():
            raw_term = f"%{q.strip()}%"
            norm_val = normalize_cn_no(q)
            norm_term = f"%{norm_val}%" if norm_val else raw_term
            alias_match = exists().where(
                CnNoAlias.credit_note_id == CreditNote.id,
                or_(
                    CnNoAlias.code.ilike(raw_term),
                    CnNoAlias.code_norm.ilike(norm_term),
                ),
            )
            query = query.filter(
                or_(
                    CreditNote.no_cn.ilike(raw_term),
                    CreditNote.no_cn_norm.ilike(norm_term),
                    alias_match,
                )
            )

        total = query.count()
        items = (
            query.order_by(CreditNote.tgl_cn.desc(), CreditNote.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

        cn_ids = [cn.id for cn in items]
        spent_map = _spent_by_cn_map(cn_ids)
        active_used_map = get_cn_active_usage(cn_ids)
        toleransi = get_toleransi_cn(division_id)
        data: List[Dict[str, Any]] = []
        for cn in items:
            claim_summary = [
                {
                    "claim_id": str(al.claim_id),
                    "no_claim": al.claim.no_claim if al.claim else None,
                    "nominal": float(al.nominal),
                    "selisih": float(al.selisih) if al.selisih is not None else None,
                }
                for al in cn.alokasi
            ]
            total_terpakai = spent_map.get(cn.id, Decimal("0.00"))
            total_reserved = active_used_map.get(cn.id, Decimal("0.00"))
            total_dipesan = max(Decimal("0.00"), quantize_money(total_reserved - total_terpakai))
            total_cn_dec = quantize_money(cn.total_cn)
            sisa_dec = max(Decimal("0.00"), quantize_money(total_cn_dec - total_reserved)) if total_cn_dec > Decimal("0.00") else quantize_money(total_cn_dec - total_reserved)
            pay_status = calc_status_pembayaran_cn(total_terpakai, total_cn_dec, toleransi)
            data.append(
                {
                    "id": str(cn.id),
                    "division_id": str(cn.division_id),
                    "no_cn": cn.no_cn,
                    "tgl_cn": cn.tgl_cn.isoformat() if cn.tgl_cn else None,
                    "jenis": cn.jenis,
                    "transfer_account": cn.transfer_account,
                    "total_cn": float(cn.total_cn),
                    "dpp": float(cn.dpp) if cn.dpp is not None else None,
                    "ppn_amount": float(cn.ppn_amount) if cn.ppn_amount is not None else None,
                    "pph_amount": float(cn.pph_amount) if cn.pph_amount is not None else None,
                    "total_net": float(cn.total_net) if cn.total_net is not None else None,
                    "status": cn.status,
                    "is_hidden": bool(cn.is_hidden),
                    "hidden_reason": cn.hidden_reason,
                    "visibility_status": visibility_status_for(cn.status, bool(cn.is_hidden)),
                    "sumber": cn.sumber,
                    "is_locked": cn.is_locked,
                    "koreksi_dari_id": str(cn.koreksi_dari_id)
                    if cn.koreksi_dari_id
                    else None,
                    "claim_summary": claim_summary,
                    "jumlah_claim": len(claim_summary),
                    "total_terpakai": float(total_terpakai),
                    "total_dipesan": float(total_dipesan),
                    "sisa": float(sisa_dec),
                    "status_pembayaran": pay_status,
                    "created_by": str(cn.created_by),
                    "created_at": cn.created_at.isoformat() if cn.created_at else None,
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
    def get_credit_note_detail(
        cn_id: uuid.UUID, division_id: Optional[uuid.UUID] = None
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        toleransi = get_toleransi_cn(cn.division_id)

        alokasi_data = []
        for al in cn.alokasi:
            claim_total = al.claim.total_claim if al.claim else None
            selisih_val = (
                al.selisih
                if al.selisih is not None
                else (
                    selisih_cn(al.nominal, claim_total)
                    if claim_total is not None
                    else None
                )
            )
            alokasi_data.append(
                {
                    "id": str(al.id),
                    "credit_note_id": str(al.credit_note_id),
                    "claim_id": str(al.claim_id),
                    "no_claim": al.claim.no_claim if al.claim else None,
                    "tgl_claim": al.claim.tgl_claim.isoformat()
                    if al.claim and al.claim.tgl_claim
                    else None,
                    "claim_total": float(claim_total)
                    if claim_total is not None
                    else None,
                    "nominal": float(al.nominal),
                    "selisih": float(selisih_val) if selisih_val is not None else None,
                    "status_selisih": status_selisih(selisih_val, toleransi)
                    if selisih_val is not None
                    else None,
                    "is_primary": al.is_primary,
                    "catatan": al.catatan,
                }
            )

        aliases_data = [
            {
                "id": str(alias.id),
                "source": alias.source,
                "code": alias.code,
                "created_at": alias.created_at.isoformat()
                if alias.created_at
                else None,
            }
            for alias in cn.aliases
        ]

        audits = (
            PromoAudit.query.filter_by(entity="credit_note", entity_id=cn.id)
            .order_by(PromoAudit.ts.asc())
            .all()
        )
        actor_ids = {
            uid
            for uid in (
                [cn.created_by, cn.approved_by] + [a.actor_id for a in audits]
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

        usage_rows = (
            db.session.query(CnUsageCn, CnUsage)
            .join(CnUsage, CnUsage.id == CnUsageCn.cn_usage_id)
            .filter(CnUsageCn.credit_note_id == cn.id)
            .order_by(CnUsage.tgl_bayar.desc(), CnUsage.created_at.desc())
            .all()
        )
        total_terpakai = Decimal("0.00")
        pemakaian_data: List[Dict[str, Any]] = []
        for uc, usage in usage_rows:
            if usage.status == "APPROVED":
                if usage.koreksi_dari_id is None:
                    total_terpakai = quantize_money(total_terpakai + uc.nominal)
                else:
                    total_terpakai = quantize_money(total_terpakai - uc.nominal)
            pemakaian_data.append(
                {
                    "usage_id": str(usage.id),
                    "no_usage": usage.no_usage,
                    "tgl_bayar": usage.tgl_bayar.isoformat() if usage.tgl_bayar else None,
                    "total": float(usage.total),
                    "nominal": float(uc.nominal),
                    "status": usage.status,
                    "sumber": usage.sumber,
                    "koreksi_dari_id": str(usage.koreksi_dari_id)
                    if usage.koreksi_dari_id
                    else None,
                }
            )

        total_cn_dec = quantize_money(cn.total_cn)
        active_reserved = get_cn_active_usage([cn.id]).get(cn.id, Decimal("0.00"))
        total_dipesan = max(Decimal("0.00"), quantize_money(active_reserved - total_terpakai))
        sisa_dec = quantize_money(total_cn_dec - active_reserved) if total_cn_dec > Decimal("0.00") else quantize_money(total_cn_dec - total_terpakai)
        pay_status = calc_status_pembayaran_cn(total_terpakai, total_cn_dec, toleransi)

        return {
            "id": str(cn.id),
            "division_id": str(cn.division_id),
            "no_cn": cn.no_cn,
            "no_cn_norm": cn.no_cn_norm,
            "tgl_cn": cn.tgl_cn.isoformat() if cn.tgl_cn else None,
            "jenis": cn.jenis,
            "transfer_account": cn.transfer_account,
            "total_cn": float(cn.total_cn),
            "is_ppn_included": cn.is_ppn_included,
            "ppn_rate": float(cn.ppn_rate) if cn.ppn_rate is not None else None,
            "dpp": float(cn.dpp) if cn.dpp is not None else None,
            "ppn_amount": float(cn.ppn_amount) if cn.ppn_amount is not None else None,
            "pph_rate": float(cn.pph_rate) if cn.pph_rate is not None else None,
            "pph_amount": float(cn.pph_amount) if cn.pph_amount is not None else None,
            "total_net": float(cn.total_net) if cn.total_net is not None else None,
            "status": cn.status,
            "is_hidden": bool(cn.is_hidden),
            "hidden_reason": cn.hidden_reason,
            "visibility_status": visibility_status_for(cn.status, bool(cn.is_hidden)),
            "sumber": cn.sumber,
            "status_source": cn.status_source,
            "is_locked": cn.is_locked,
            "koreksi_dari_id": str(cn.koreksi_dari_id)
            if cn.koreksi_dari_id
            else None,
            "catatan": cn.catatan,
            "created_by": str(cn.created_by),
            "created_by_name": actor_map.get(cn.created_by),
            "submitted_at": cn.submitted_at.isoformat() if cn.submitted_at else None,
            "approved_by": str(cn.approved_by) if cn.approved_by else None,
            "approved_by_name": actor_map.get(cn.approved_by)
            if cn.approved_by
            else None,
            "approved_at": cn.approved_at.isoformat() if cn.approved_at else None,
            "reject_reason": cn.reject_reason,
            "created_at": cn.created_at.isoformat() if cn.created_at else None,
            "updated_at": cn.updated_at.isoformat() if cn.updated_at else None,
            "status_pembayaran": pay_status,
            "total_terpakai": float(total_terpakai),
            "total_dipesan": float(total_dipesan),
            "sisa": float(sisa_dec),
            "belum_tersedia": False,
            "alokasi": alokasi_data,
            "aliases": aliases_data,
            "pemakaian": pemakaian_data,
            "audit": audit_data,
        }

    @staticmethod
    def create_credit_note(
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        no_cn = str(data.get("no_cn") or "").strip()
        if not no_cn:
            raise ApiError("VALIDATION_ERROR", "no_cn wajib diisi.", 422)

        no_cn_norm = normalize_cn_no(no_cn)
        if not no_cn_norm:
            raise ApiError("VALIDATION_ERROR", "Format no_cn tidak valid.", 422)

        existing = CreditNote.query.filter_by(
            division_id=division_id, no_cn_norm=no_cn_norm
        ).first()
        if existing:
            raise ApiError(
                "CN_DUPLICATE",
                f"Nomor CN '{no_cn}' sudah terdaftar pada CN ID: {existing.id}.",
                409,
            )

        tgl_cn = (
            _parse_date(data["tgl_cn"], "tgl_cn")
            if data.get("tgl_cn")
            else date.today()
        )
        jenis = str(data.get("jenis") or "CN").upper()
        if jenis not in ALLOWED_JENIS:
            raise ApiError("VALIDATION_ERROR", "Jenis harus 'CN' atau 'TF'.", 422)

        sumber = str(data.get("sumber") or "MANUAL").upper()
        if sumber not in ALLOWED_SUMBER:
            raise ApiError("VALIDATION_ERROR", "Sumber tidak valid.", 422)

        tax_fields = _resolve_tax_and_total(division_id, data)
        if tax_fields["total_cn"] <= Decimal("0.00"):
            raise ApiError(
                "VALIDATION_ERROR", "Total CN harus lebih besar dari 0.", 422
            )

        resolved_allocations, over_claim_warnings = _validate_allocations(
            division_id=division_id,
            total_cn=tax_fields["total_cn"],
            alokasi_input=data.get("alokasi"),
            confirm_over_claim=bool(data.get("confirm_over_claim")),
        )

        cn = CreditNote(
            division_id=division_id,
            no_cn=no_cn,
            no_cn_norm=no_cn_norm,
            tgl_cn=tgl_cn,
            jenis=jenis,
            transfer_account=_clean_optional_str(data.get("transfer_account")),
            total_cn=tax_fields["total_cn"],
            is_ppn_included=tax_fields["is_ppn_included"],
            ppn_rate=tax_fields["ppn_rate"],
            dpp=tax_fields["dpp"],
            ppn_amount=tax_fields["ppn_amount"],
            pph_rate=tax_fields["pph_rate"],
            pph_amount=tax_fields["pph_amount"],
            total_net=tax_fields["total_net"],
            status="DRAFT",
            sumber=sumber,
            status_source=data.get("status_source"),
            catatan=data.get("catatan"),
            created_by=user_id,
        )
        db.session.add(cn)
        db.session.flush()

        for item in resolved_allocations:
            db.session.add(
                CnAlokasi(
                    credit_note_id=cn.id,
                    division_id=division_id,
                    claim_id=item["claim"].id,
                    nominal=item["nominal"],
                    selisih=item["selisih"],
                    is_primary=item["is_primary"],
                    catatan=item["catatan"],
                )
            )

        for alias in data.get("aliases") or []:
            code = str(alias.get("code") or "").strip()
            if not code:
                continue
            source = str(alias.get("source") or "MANUAL").upper()
            if source not in ALLOWED_ALIAS_SOURCES:
                raise ApiError("VALIDATION_ERROR", "Source alias tidak valid.", 422)
            db.session.add(
                CnNoAlias(
                    credit_note_id=cn.id,
                    division_id=division_id,
                    source=source,
                    code=code,
                    code_norm=normalize_cn_no(code),
                )
            )

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="CREATE",
            actor_id=user_id,
            division_id=division_id,
            new_val={"no_cn": no_cn, "total_cn": str(tax_fields["total_cn"])},
        )
        if over_claim_warnings:
            CreditNoteService.log_audit(
                entity_id=cn.id,
                action="FR66_OVER_CLAIM_CONFIRMED",
                actor_id=user_id,
                division_id=division_id,
                new_val={"warnings": over_claim_warnings},
            )
        db.session.flush()
        sync_claim_visibility([item["claim"].id for item in resolved_allocations])
        sync_cn_visibility([cn.id])
        db.session.commit()
        return CreditNoteService.get_credit_note_detail(cn.id, division_id)

    @staticmethod
    def update_credit_note(
        cn_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        _ensure_editable(cn)

        old_snapshot = {
            "no_cn": cn.no_cn,
            "total_cn": str(cn.total_cn),
            "tgl_cn": cn.tgl_cn.isoformat() if cn.tgl_cn else None,
        }

        if "no_cn" in data:
            new_no_cn = str(data.get("no_cn") or "").strip()
            if not new_no_cn:
                raise ApiError("VALIDATION_ERROR", "no_cn wajib diisi.", 422)
            new_norm = normalize_cn_no(new_no_cn)
            dup = CreditNote.query.filter(
                CreditNote.division_id == division_id,
                CreditNote.no_cn_norm == new_norm,
                CreditNote.id != cn.id,
            ).first()
            if dup:
                raise ApiError(
                    "CN_DUPLICATE",
                    f"Nomor CN '{new_no_cn}' sudah terdaftar pada CN ID: {dup.id}.",
                    409,
                )
            cn.no_cn = new_no_cn
            cn.no_cn_norm = new_norm

        if "tgl_cn" in data and data["tgl_cn"]:
            cn.tgl_cn = _parse_date(data["tgl_cn"], "tgl_cn")

        if "jenis" in data and data["jenis"]:
            jenis = str(data["jenis"]).upper()
            if jenis not in ALLOWED_JENIS:
                raise ApiError("VALIDATION_ERROR", "Jenis harus 'CN' atau 'TF'.", 422)
            cn.jenis = jenis

        if "transfer_account" in data:
            cn.transfer_account = _clean_optional_str(data.get("transfer_account"))

        if "catatan" in data:
            cn.catatan = data["catatan"]

        if "status_source" in data:
            cn.status_source = data["status_source"]

        tax_keys = {
            "total_cn",
            "dpp",
            "ppn_amount",
            "ppn",
            "pph_amount",
            "pph",
            "is_ppn_included",
            "ppn_rate",
            "pph_rate",
        }
        if any(k in data for k in tax_keys):
            tax_fields = _resolve_tax_and_total(division_id, data)
            if cn.koreksi_dari_id is None and tax_fields["total_cn"] <= Decimal("0.00"):
                raise ApiError(
                    "VALIDATION_ERROR", "Total CN harus lebih besar dari 0.", 422
                )
            cn.total_cn = tax_fields["total_cn"]
            cn.is_ppn_included = tax_fields["is_ppn_included"]
            cn.ppn_rate = tax_fields["ppn_rate"]
            cn.dpp = tax_fields["dpp"]
            cn.ppn_amount = tax_fields["ppn_amount"]
            cn.pph_rate = tax_fields["pph_rate"]
            cn.pph_amount = tax_fields["pph_amount"]
            cn.total_net = tax_fields["total_net"]

        allow_negative = cn.koreksi_dari_id is not None
        old_claim_ids = [al.claim_id for al in cn.alokasi]
        over_claim_warnings: List[Dict[str, Any]] = []
        if "alokasi" in data:
            resolved_allocations, over_claim_warnings = _validate_allocations(
                division_id=division_id,
                total_cn=cn.total_cn,
                alokasi_input=data["alokasi"],
                allow_negative=allow_negative,
                exclude_cn_id=cn.id,
                confirm_over_claim=bool(data.get("confirm_over_claim")),
            )
            cn.alokasi.clear()
            db.session.flush()
            for item in resolved_allocations:
                cn.alokasi.append(
                    CnAlokasi(
                        division_id=division_id,
                        claim_id=item["claim"].id,
                        nominal=item["nominal"],
                        selisih=item["selisih"],
                        is_primary=item["is_primary"],
                        catatan=item["catatan"],
                    )
                )
        else:
            existing_total = sum((al.nominal for al in cn.alokasi), Decimal("0.00"))
            residual = quantize_money(cn.total_cn - existing_total)
            if abs(residual) > get_toleransi_cn(division_id):
                raise ApiError(
                    "CN_ALOKASI_TIDAK_LENGKAP",
                    f"Total alokasi ({existing_total}) tidak sama dengan total CN ({cn.total_cn}). Selisih residual: {residual}.",
                    422,
                )

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="UPDATE",
            actor_id=user_id,
            division_id=division_id,
            old_val=old_snapshot,
            new_val={
                "no_cn": cn.no_cn,
                "total_cn": str(cn.total_cn),
                "tgl_cn": cn.tgl_cn.isoformat() if cn.tgl_cn else None,
            },
        )
        if over_claim_warnings:
            CreditNoteService.log_audit(
                entity_id=cn.id,
                action="FR66_OVER_CLAIM_CONFIRMED",
                actor_id=user_id,
                division_id=division_id,
                new_val={"warnings": over_claim_warnings},
            )
        db.session.flush()
        sync_claim_visibility(old_claim_ids + [al.claim_id for al in cn.alokasi])
        sync_cn_visibility([cn.id])
        db.session.commit()
        return CreditNoteService.get_credit_note_detail(cn.id, division_id)

    @staticmethod
    def submit_credit_note(
        cn_id: uuid.UUID,
        user_id: uuid.UUID,
        division_id: Optional[uuid.UUID] = None,
        confirm_over_claim: bool = False,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        if cn.status not in EDITABLE_STATUSES:
            raise ApiError(
                "CN_NOT_EDITABLE",
                f"Credit Note berstatus {cn.status} tidak dapat diajukan.",
                409,
            )

        if not cn.alokasi:
            raise ApiError(
                "CN_ALOKASI_TIDAK_LENGKAP",
                "Credit Note harus memiliki minimal 1 alokasi klaim sebelum diajukan.",
                422,
            )

        total_alokasi = sum((al.nominal for al in cn.alokasi), Decimal("0.00"))
        residual = quantize_money(cn.total_cn - total_alokasi)
        if abs(residual) > get_toleransi_cn(cn.division_id):
            raise ApiError(
                "CN_ALOKASI_TIDAK_LENGKAP",
                f"Total alokasi ({total_alokasi}) tidak sama dengan total CN ({cn.total_cn}). Selisih residual: {residual}.",
                422,
            )

        if cn.koreksi_dari_id is None:
            for al in cn.alokasi:
                if al.claim and al.claim.status != "APPROVED":
                    raise ApiError(
                        "CLAIM_BELUM_APPROVED",
                        f"Claim {al.claim.no_claim} berstatus {al.claim.status}. Hanya Claim APPROVED yang dapat dialokasikan.",
                        422,
                    )
            already_confirmed = (
                PromoAudit.query.filter_by(
                    entity="credit_note",
                    entity_id=cn.id,
                    action="FR66_OVER_CLAIM_CONFIRMED",
                ).first()
                is not None
            )
            warnings = _check_claim_cn_warning(
                division_id=cn.division_id,
                items=[
                    {"claim": al.claim, "nominal": al.nominal}
                    for al in cn.alokasi
                    if al.claim
                ],
                exclude_cn_id=cn.id,
                confirm_over_claim=(confirm_over_claim or already_confirmed),
            )
            if warnings and confirm_over_claim and not already_confirmed:
                CreditNoteService.log_audit(
                    entity_id=cn.id,
                    action="FR66_OVER_CLAIM_CONFIRMED",
                    actor_id=user_id,
                    division_id=cn.division_id,
                    new_val={"warnings": warnings},
                )

        old_status = cn.status
        cn.status = "SUBMITTED"
        cn.submitted_at = datetime.now(timezone.utc)
        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="SUBMIT",
            actor_id=user_id,
            division_id=cn.division_id,
            old_val={"status": old_status},
            new_val={"status": "SUBMITTED"},
        )
        db.session.flush()
        sync_claim_visibility([al.claim_id for al in cn.alokasi])
        sync_cn_visibility([cn.id])
        db.session.commit()
        return {"id": str(cn.id), "status": cn.status}

    @staticmethod
    def approve_credit_note(
        cn_id: uuid.UUID,
        user_id: uuid.UUID,
        division_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        if cn.status != "SUBMITTED":
            raise ApiError(
                "CN_INVALID_STATUS",
                f"Hanya Credit Note berstatus SUBMITTED yang dapat disetujui (status saat ini: {cn.status}).",
                409,
            )
        if cn.created_by == user_id:
            raise ApiError(
                "CN_SELF_APPROVAL",
                "Maker-checker violation: Anda tidak dapat menyetujui CN yang Anda buat sendiri.",
                403,
            )

        cn.status = "APPROVED"
        cn.approved_by = user_id
        cn.approved_at = datetime.now(timezone.utc)
        cn.reject_reason = None

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="APPROVE",
            actor_id=user_id,
            division_id=cn.division_id,
            old_val={"status": "SUBMITTED"},
            new_val={"status": "APPROVED"},
        )
        db.session.flush()
        sync_claim_visibility([al.claim_id for al in cn.alokasi])
        sync_cn_visibility([cn.id])
        db.session.commit()
        return {"id": str(cn.id), "status": cn.status}

    @staticmethod
    def reject_credit_note(
        cn_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
        division_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        if cn.status != "SUBMITTED":
            raise ApiError(
                "CN_INVALID_STATUS",
                "Hanya Credit Note berstatus SUBMITTED yang dapat ditolak.",
                409,
            )
        if not reason or len(reason.strip()) < 10:
            raise ApiError(
                "VALIDATION_ERROR",
                "Alasan penolakan wajib diisi minimal 10 karakter.",
                422,
            )

        cleaned_reason = reason.strip()
        cn.status = "REJECTED"
        cn.reject_reason = cleaned_reason

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="REJECT",
            actor_id=user_id,
            division_id=cn.division_id,
            old_val={"status": "SUBMITTED"},
            new_val={"status": "REJECTED", "reason": cleaned_reason},
        )
        db.session.flush()
        sync_claim_visibility([al.claim_id for al in cn.alokasi])
        sync_cn_visibility([cn.id])
        db.session.commit()
        return {"id": str(cn.id), "status": cn.status, "reason": cleaned_reason}

    @staticmethod
    def add_alokasi(
        cn_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        _ensure_editable(cn)

        if not data.get("claim_id") or data.get("nominal") is None:
            raise ApiError(
                "VALIDATION_ERROR", "claim_id dan nominal wajib diisi.", 422
            )

        claim_uuid = _parse_uuid(data["claim_id"], "claim_id")
        claim = db.session.get(Claim, claim_uuid)
        if not claim:
            raise ApiError(
                "VALIDATION_ERROR", f"Claim {claim_uuid} tidak ditemukan.", 422
            )
        if claim.division_id != division_id:
            raise ApiError(
                "DIVISION_FORBIDDEN",
                "Akses ditolak: Claim berada di divisi berbeda.",
                403,
            )
        if cn.koreksi_dari_id is None and claim.status != "APPROVED":
            raise ApiError(
                "CLAIM_BELUM_APPROVED",
                f"Claim {claim.no_claim} berstatus {claim.status}. Hanya Claim berstatus APPROVED yang dapat dialokasikan.",
                422,
            )

        if any(al.claim_id == claim_uuid for al in cn.alokasi):
            raise ApiError(
                "VALIDATION_ERROR",
                "Claim tersebut sudah dialokasikan pada Credit Note ini.",
                409,
            )

        nominal = quantize_money(data["nominal"])
        if nominal == Decimal("0.00"):
            raise ApiError("VALIDATION_ERROR", "Nominal tidak boleh 0.", 422)
        if cn.koreksi_dari_id is None and nominal <= Decimal("0.00"):
            raise ApiError(
                "VALIDATION_ERROR", "Nominal alokasi harus lebih besar dari 0.", 422
            )

        over_claim_warnings: List[Dict[str, Any]] = []
        if cn.koreksi_dari_id is None:
            over_claim_warnings = _check_claim_cn_warning(
                division_id=division_id,
                items=[{"claim": claim, "nominal": nominal}],
                exclude_cn_id=cn.id,
                confirm_over_claim=bool(data.get("confirm_over_claim")),
            )

        selisih = selisih_cn(nominal, claim.total_claim)
        al = CnAlokasi(
            credit_note_id=cn.id,
            division_id=division_id,
            claim_id=claim.id,
            nominal=nominal,
            selisih=selisih,
            is_primary=bool(data.get("is_primary", False)),
            catatan=data.get("catatan"),
        )
        db.session.add(al)
        db.session.flush()

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="ADD_ALOKASI",
            actor_id=user_id,
            division_id=division_id,
            new_val={"claim_id": str(claim.id), "nominal": str(nominal)},
        )
        if over_claim_warnings:
            CreditNoteService.log_audit(
                entity_id=cn.id,
                action="FR66_OVER_CLAIM_CONFIRMED",
                actor_id=user_id,
                division_id=division_id,
                new_val={"warnings": over_claim_warnings},
            )
        db.session.flush()
        sync_claim_visibility([claim.id])
        db.session.commit()
        db.session.refresh(cn)

        detail = CreditNoteService.get_credit_note_detail(cn.id, division_id)
        detail.update(_allocation_balance_info(cn))
        return detail

    @staticmethod
    def update_alokasi(
        cn_id: uuid.UUID,
        alokasi_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        _ensure_editable(cn)

        al = next((a for a in cn.alokasi if a.id == alokasi_id), None)
        if not al:
            raise ApiError("NOT_FOUND", "Alokasi CN tidak ditemukan.", 404)

        old_nominal = str(al.nominal)
        over_claim_warnings: List[Dict[str, Any]] = []
        if "nominal" in data and data["nominal"] is not None:
            nominal = quantize_money(data["nominal"])
            if nominal == Decimal("0.00"):
                raise ApiError("VALIDATION_ERROR", "Nominal tidak boleh 0.", 422)
            if cn.koreksi_dari_id is None and nominal <= Decimal("0.00"):
                raise ApiError(
                    "VALIDATION_ERROR",
                    "Nominal alokasi harus lebih besar dari 0.",
                    422,
                )
            if cn.koreksi_dari_id is None and al.claim:
                over_claim_warnings = _check_claim_cn_warning(
                    division_id=division_id,
                    items=[{"claim": al.claim, "nominal": nominal}],
                    exclude_cn_id=cn.id,
                    confirm_over_claim=bool(data.get("confirm_over_claim")),
                )
            al.nominal = nominal
            if al.claim:
                al.selisih = selisih_cn(nominal, al.claim.total_claim)

        if "catatan" in data:
            al.catatan = data["catatan"]
        if "is_primary" in data:
            al.is_primary = bool(data["is_primary"])

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="UPDATE_ALOKASI",
            actor_id=user_id,
            division_id=division_id,
            old_val={"alokasi_id": str(alokasi_id), "nominal": old_nominal},
            new_val={"alokasi_id": str(alokasi_id), "nominal": str(al.nominal)},
        )
        if over_claim_warnings:
            CreditNoteService.log_audit(
                entity_id=cn.id,
                action="FR66_OVER_CLAIM_CONFIRMED",
                actor_id=user_id,
                division_id=division_id,
                new_val={"warnings": over_claim_warnings},
            )
        db.session.flush()
        sync_claim_visibility([al.claim_id])
        db.session.commit()
        db.session.refresh(cn)

        detail = CreditNoteService.get_credit_note_detail(cn.id, division_id)
        detail.update(_allocation_balance_info(cn))
        return detail

    @staticmethod
    def remove_alokasi(
        cn_id: uuid.UUID,
        alokasi_id: uuid.UUID,
        division_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        cn = _get_cn_or_raise(cn_id, division_id)
        _ensure_editable(cn)

        al = next((a for a in cn.alokasi if a.id == alokasi_id), None)
        if not al:
            raise ApiError("NOT_FOUND", "Alokasi CN tidak ditemukan.", 404)

        if len(cn.alokasi) <= 1:
            raise ApiError(
                "CN_ALOKASI_LAST",
                "Tidak dapat menghapus alokasi terakhir pada Credit Note.",
                409,
            )

        was_primary = al.is_primary
        removed_claim_uuid = al.claim_id
        removed_claim_id = str(al.claim_id)
        cn.alokasi.remove(al)
        db.session.flush()

        if was_primary and cn.alokasi:
            cn.alokasi[0].is_primary = True

        CreditNoteService.log_audit(
            entity_id=cn.id,
            action="REMOVE_ALOKASI",
            actor_id=user_id,
            division_id=division_id,
            old_val={"alokasi_id": str(alokasi_id), "claim_id": removed_claim_id},
        )
        db.session.flush()
        sync_claim_visibility([removed_claim_uuid])
        db.session.commit()
        db.session.refresh(cn)

        detail = CreditNoteService.get_credit_note_detail(cn.id, division_id)
        detail.update(_allocation_balance_info(cn))
        return detail

    @staticmethod
    def create_koreksi(
        cn_id: uuid.UUID,
        division_id: uuid.UUID,
        data: Dict[str, Any],
        user_id: uuid.UUID,
    ) -> Dict[str, Any]:
        orig = _get_cn_or_raise(cn_id, division_id)
        if orig.koreksi_dari_id is not None:
            raise ApiError(
                "CN_KOREKSI_INVALID",
                "Tidak dapat membuat koreksi dari CN yang sudah merupakan koreksi.",
                422,
            )

        if data.get("no_cn"):
            no_cn = str(data["no_cn"]).strip()
            no_cn_norm = normalize_cn_no(no_cn)
            if not no_cn_norm:
                raise ApiError("VALIDATION_ERROR", "Format no_cn tidak valid.", 422)
            dup = CreditNote.query.filter_by(
                division_id=division_id, no_cn_norm=no_cn_norm
            ).first()
            if dup:
                raise ApiError(
                    "CN_DUPLICATE",
                    f"Nomor CN '{no_cn}' sudah terdaftar pada CN ID: {dup.id}.",
                    409,
                )
        else:
            no_cn, no_cn_norm = _generate_koreksi_no_cn(division_id, orig.no_cn)

        tgl_cn = (
            _parse_date(data["tgl_cn"], "tgl_cn")
            if data.get("tgl_cn")
            else date.today()
        )

        kor = CreditNote(
            division_id=division_id,
            no_cn=no_cn,
            no_cn_norm=no_cn_norm,
            tgl_cn=tgl_cn,
            jenis=orig.jenis,
            transfer_account=orig.transfer_account,
            total_cn=quantize_money(-orig.total_cn),
            is_ppn_included=orig.is_ppn_included,
            ppn_rate=orig.ppn_rate,
            dpp=quantize_money(-orig.dpp) if orig.dpp is not None else None,
            ppn_amount=quantize_money(-orig.ppn_amount)
            if orig.ppn_amount is not None
            else None,
            pph_rate=orig.pph_rate,
            pph_amount=quantize_money(-orig.pph_amount)
            if orig.pph_amount is not None
            else None,
            total_net=quantize_money(-orig.total_net)
            if orig.total_net is not None
            else None,
            status="DRAFT",
            sumber=orig.sumber,
            status_source=orig.status_source,
            koreksi_dari_id=orig.id,
            catatan=data.get("catatan") or f"Koreksi dari {orig.no_cn}",
            created_by=user_id,
        )
        db.session.add(kor)
        db.session.flush()

        for orig_al in orig.alokasi:
            neg_nominal = quantize_money(-orig_al.nominal)
            claim_total = orig_al.claim.total_claim if orig_al.claim else Decimal("0.00")
            db.session.add(
                CnAlokasi(
                    credit_note_id=kor.id,
                    division_id=division_id,
                    claim_id=orig_al.claim_id,
                    nominal=neg_nominal,
                    selisih=selisih_cn(neg_nominal, claim_total),
                    is_primary=orig_al.is_primary,
                    catatan=orig_al.catatan,
                )
            )

        CreditNoteService.log_audit(
            entity_id=kor.id,
            action="CREATE_KOREKSI",
            actor_id=user_id,
            division_id=division_id,
            new_val={
                "koreksi_dari_id": str(orig.id),
                "no_cn": kor.no_cn,
                "total_cn": str(kor.total_cn),
            },
        )
        db.session.flush()
        sync_claim_visibility([orig_al.claim_id for orig_al in orig.alokasi])
        db.session.commit()
        return CreditNoteService.get_credit_note_detail(kor.id, division_id)

    @staticmethod
    def search_credit_notes(
        division_id: uuid.UUID,
        q: str = "",
        limit: int = 20,
        for_assign: bool = False,
    ) -> List[Dict[str, Any]]:
        query = CreditNote.query.filter_by(division_id=division_id)
        if for_assign:
            query = query.filter(
                CreditNote.status == "APPROVED",
                CreditNote.koreksi_dari_id.is_(None),
                CreditNote.total_cn > Decimal("0.00"),
                CreditNote.is_hidden.is_(False),
            )
        if q and q.strip():
            raw_term = f"%{q.strip()}%"
            norm_val = normalize_cn_no(q)
            norm_term = f"%{norm_val}%" if norm_val else raw_term
            alias_match = exists().where(
                CnNoAlias.credit_note_id == CreditNote.id,
                or_(
                    CnNoAlias.code.ilike(raw_term),
                    CnNoAlias.code_norm.ilike(norm_term),
                ),
            )
            query = query.filter(
                or_(
                    CreditNote.no_cn.ilike(raw_term),
                    CreditNote.no_cn_norm.ilike(norm_term),
                    alias_match,
                )
            )

        safe_limit = min(50, max(1, limit))
        items = (
            query.order_by(CreditNote.tgl_cn.desc(), CreditNote.created_at.desc())
            .limit(safe_limit * 2 if for_assign else safe_limit)
            .all()
        )
        cn_ids = [cn.id for cn in items]
        spent_map = _spent_by_cn_map(cn_ids)
        active_used_map = get_cn_active_usage(cn_ids)
        toleransi = get_toleransi_cn(division_id)
        results: List[Dict[str, Any]] = []
        for cn in items:
            total_terpakai = spent_map.get(cn.id, Decimal("0.00"))
            total_reserved = active_used_map.get(cn.id, Decimal("0.00"))
            total_dipesan = max(Decimal("0.00"), quantize_money(total_reserved - total_terpakai))
            total_cn_dec = quantize_money(cn.total_cn)
            sisa_dec = max(Decimal("0.00"), quantize_money(total_cn_dec - total_reserved)) if total_cn_dec > Decimal("0.00") else quantize_money(total_cn_dec - total_terpakai)
            if for_assign and sisa_dec <= toleransi:
                continue
            pay_status = calc_status_pembayaran_cn(total_terpakai, total_cn_dec, toleransi)
            results.append(
                {
                    "id": str(cn.id),
                    "no_cn": cn.no_cn,
                    "tgl_cn": cn.tgl_cn.isoformat() if cn.tgl_cn else None,
                    "jenis": cn.jenis,
                    "transfer_account": cn.transfer_account,
                    "total_cn": float(cn.total_cn),
                    "total_terpakai": float(total_terpakai),
                    "total_dipesan": float(total_dipesan),
                    "sisa": float(sisa_dec),
                    "status_pembayaran": pay_status,
                    "status": cn.status,
                    "is_hidden": bool(cn.is_hidden),
                    "visibility_status": visibility_status_for(cn.status, bool(cn.is_hidden)),
                    "sumber": cn.sumber,
                }
            )
            if len(results) >= safe_limit:
                break
        return results
