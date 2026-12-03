from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional
import uuid

from sqlalchemy import func

from app import db
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.cn import CnAlokasi, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.services.setting_service import get_toleransi_cn
from app.core.errors import ApiError
from app.utils.money import quantize_money

ACTIVE_STATUSES = ("DRAFT", "SUBMITTED", "APPROVED")
# Keep alias so existing imports in other modules continue to work.
ACTIVE_REALISASI_STATUSES = ACTIVE_STATUSES
BUDGET_TOLERANCE = Decimal("0.01")


def _unique_uuids(ids: Iterable[uuid.UUID]) -> List[uuid.UUID]:
    seen = set()
    result: List[uuid.UUID] = []
    for item in ids:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def has_active_budget(promo: Optional[Promo]) -> bool:
    """Return True only when budget_gross is explicitly configured (> 0)."""
    if promo is None or promo.budget_gross is None:
        return False
    return Decimal(str(promo.budget_gross)) > Decimal("0")


def is_exhausted(
    cap: Optional[Decimal],
    used: Decimal,
    tolerance: Decimal = BUDGET_TOLERANCE,
) -> bool:
    if cap is None or cap <= Decimal("0"):
        return False
    return (cap - used) <= tolerance


def visibility_status_for(status: str, is_hidden: bool) -> str:
    return "HIDDEN" if is_hidden else status


def get_unrolled_entri_usage(
    promo_ids: List[uuid.UUID],
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: nominal} for active PromoEntri rows not yet rolled up to active Realisasi."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    rolled_subq = (
        db.session.query(RealisasiBaris.promo_entri_id)
        .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
        .filter(
            RealisasiBaris.promo_entri_id.isnot(None),
            Realisasi.status.in_(ACTIVE_STATUSES),
        )
    )

    query = (
        db.session.query(
            PromoEntri.promo_id,
            func.coalesce(func.sum(PromoEntri.nominal), 0).label("used"),
        )
        .filter(
            PromoEntri.promo_id.in_(ids),
            PromoEntri.status.in_(ACTIVE_STATUSES),
            ~PromoEntri.id.in_(rolled_subq),
        )
    )
    if exclude_entri_id is not None:
        query = query.filter(PromoEntri.id != exclude_entri_id)
    if exclude_entri_ids:
        query = query.filter(~PromoEntri.id.in_(exclude_entri_ids))

    rows = query.group_by(PromoEntri.promo_id).all()
    return {row.promo_id: quantize_money(Decimal(str(row.used))) for row in rows}


def get_budget_usage(
    promo_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_nominal} combining active RealisasiProgram and unrolled active PromoEntri."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            RealisasiProgram.promo_id,
            func.coalesce(func.sum(RealisasiProgram.nominal), 0).label("used"),
        )
        .join(Realisasi, RealisasiProgram.realisasi_id == Realisasi.id)
        .filter(RealisasiProgram.promo_id.in_(ids))
        .filter(Realisasi.status.in_(ACTIVE_STATUSES))
    )
    if exclude_realisasi_id is not None:
        query = query.filter(RealisasiProgram.realisasi_id != exclude_realisasi_id)

    rows = query.group_by(RealisasiProgram.promo_id).all()
    usage: Dict[uuid.UUID, Decimal] = {
        row.promo_id: quantize_money(Decimal(str(row.used))) for row in rows
    }

    entri_usage = get_unrolled_entri_usage(
        ids, exclude_entri_id=exclude_entri_id, exclude_entri_ids=exclude_entri_ids
    )
    for pid, nominal in entri_usage.items():
        usage[pid] = quantize_money(usage.get(pid, Decimal("0.00")) + nominal)

    return usage


def get_promo_entri_stats(promo_ids: List[uuid.UUID]) -> Dict[uuid.UUID, Dict[str, Any]]:
    """Return active PromoEntri count and total nominal per promo for multi-entry awareness."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    rows = (
        db.session.query(
            PromoEntri.promo_id,
            func.count(PromoEntri.id).label("cnt"),
            func.coalesce(func.sum(PromoEntri.nominal), 0).label("total"),
        )
        .filter(
            PromoEntri.promo_id.in_(ids),
            PromoEntri.status.in_(ACTIVE_STATUSES),
        )
        .group_by(PromoEntri.promo_id)
        .all()
    )
    return {
        row.promo_id: {
            "entri_count": int(row.cnt or 0),
            "entri_active_total": float(Decimal(str(row.total or 0))),
        }
        for row in rows
    }


def get_claim_usage_for_promos(
    promo_ids: List[uuid.UUID],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_claimed} across active Claims."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            ClaimProgram.promo_id,
            func.coalesce(func.sum(ClaimProgram.nominal), 0).label("used"),
        )
        .join(Claim, ClaimProgram.claim_id == Claim.id)
        .filter(
            ClaimProgram.promo_id.in_(ids),
            Claim.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_claim_id is not None:
        query = query.filter(ClaimProgram.claim_id != exclude_claim_id)

    rows = query.group_by(ClaimProgram.promo_id).all()
    return {row.promo_id: quantize_money(Decimal(str(row.used))) for row in rows}


def _aggregate_program_amounts(programs: List[Dict[str, Any]]) -> Dict[uuid.UUID, Decimal]:
    grouped: Dict[uuid.UUID, Decimal] = {}
    for item in programs:
        p_id = item["promo_id"]
        nominal = Decimal(str(item["nominal"]))
        grouped[p_id] = grouped.get(p_id, Decimal("0")) + nominal
    return grouped


def get_budget_errors(
    programs: List[Dict[str, Any]],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
) -> List[Dict[str, Any]]:
    """Return budget violations for Realisasi / Entri against Promo.budget_gross."""
    if not programs:
        return []

    grouped = _aggregate_program_amounts(programs)
    promo_ids = list(grouped.keys())
    usage_map = get_budget_usage(
        promo_ids,
        exclude_realisasi_id=exclude_realisasi_id,
        exclude_entri_id=exclude_entri_id,
        exclude_entri_ids=exclude_entri_ids,
    )

    promos = db.session.query(Promo).filter(Promo.id.in_(promo_ids)).all()
    promo_map = {p.id: p for p in promos}

    errors: List[Dict[str, Any]] = []
    for p_id, nominal in grouped.items():
        promo = promo_map.get(p_id)
        if not has_active_budget(promo):
            continue

        budget = Decimal(str(promo.budget_gross))
        used = usage_map.get(p_id, Decimal("0"))
        remaining = budget - used

        if nominal > remaining + BUDGET_TOLERANCE:
            errors.append(
                {
                    "promo_id": str(p_id),
                    "kode_promo": promo.kode_promo,
                    "budget": float(budget),
                    "used": float(used),
                    "remaining": float(remaining),
                    "requested": float(nominal),
                    "message": (
                        f"Realisasi/entri promo {promo.kode_promo} melebihi sisa budget. "
                        f"Sisa Rp {remaining:,.2f}, diminta Rp {nominal:,.2f}."
                    ),
                }
            )

    return errors


def validate_budget(
    programs: List[Dict[str, Any]],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
) -> None:
    """Raise ValueError with the first budget violation message, if any."""
    errors = get_budget_errors(
        programs,
        exclude_realisasi_id=exclude_realisasi_id,
        exclude_entri_id=exclude_entri_id,
        exclude_entri_ids=exclude_entri_ids,
    )
    if errors:
        raise ValueError(errors[0]["message"])


def get_entri_budget_error(
    promo_id: uuid.UUID,
    nominal: Decimal,
    exclude_entri_id: Optional[uuid.UUID] = None,
) -> Optional[Dict[str, Any]]:
    errors = get_budget_errors(
        [{"promo_id": promo_id, "nominal": nominal}],
        exclude_entri_id=exclude_entri_id,
    )
    return errors[0] if errors else None


def validate_entri_budget(
    promo_id: uuid.UUID,
    nominal: Decimal,
    exclude_entri_id: Optional[uuid.UUID] = None,
) -> None:
    """Raise ApiError 422 if PromoEntri nominal exceeds remaining promo budget."""
    err = get_entri_budget_error(promo_id, nominal, exclude_entri_id=exclude_entri_id)
    if err:
        raise ApiError("BUDGET_EXCEEDED", err["message"], 422)


def get_claim_budget_errors(
    programs: List[Dict[str, Any]],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> List[Dict[str, Any]]:
    """Return claim quota violations against Promo.budget_gross."""
    if not programs:
        return []

    grouped = _aggregate_program_amounts(programs)
    promo_ids = list(grouped.keys())
    usage_map = get_claim_usage_for_promos(promo_ids, exclude_claim_id=exclude_claim_id)

    promos = db.session.query(Promo).filter(Promo.id.in_(promo_ids)).all()
    promo_map = {p.id: p for p in promos}

    errors: List[Dict[str, Any]] = []
    for p_id, nominal in grouped.items():
        promo = promo_map.get(p_id)
        if not has_active_budget(promo):
            continue

        budget = Decimal(str(promo.budget_gross))
        used = usage_map.get(p_id, Decimal("0"))
        remaining = budget - used

        if nominal > remaining + BUDGET_TOLERANCE:
            errors.append(
                {
                    "promo_id": str(p_id),
                    "kode_promo": promo.kode_promo,
                    "budget": float(budget),
                    "used": float(used),
                    "remaining": float(remaining),
                    "requested": float(nominal),
                    "message": (
                        f"Klaim promo {promo.kode_promo} melebihi sisa kuota claim. "
                        f"Sisa Rp {remaining:,.2f}, diminta Rp {nominal:,.2f}."
                    ),
                }
            )

    return errors


def validate_claim_promo_budget(
    programs: List[Dict[str, Any]],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> None:
    """Raise ApiError 422 if any ClaimProgram exceeds promo claim quota."""
    errors = get_claim_budget_errors(programs, exclude_claim_id=exclude_claim_id)
    if errors:
        raise ApiError("CLAIM_BUDGET_EXCEEDED", errors[0]["message"], 422)


def budget_summary(
    promo: Promo,
    used: Decimal,
    claim_used: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """Return realisasi & claim budget summaries for a Promo."""
    if not has_active_budget(promo):
        result: Dict[str, Any] = {
            "budget_gross": float(promo.budget_gross) if promo.budget_gross is not None else None,
            "budget_used": float(used),
            "budget_remaining": None,
        }
        if claim_used is not None:
            result["claim_used"] = float(claim_used)
            result["claim_remaining"] = None
        return result

    budget = Decimal(str(promo.budget_gross))
    result = {
        "budget_gross": float(budget),
        "budget_used": float(used),
        "budget_remaining": float(max(Decimal("0.00"), budget - used)),
    }
    if claim_used is not None:
        result["claim_used"] = float(claim_used)
        result["claim_remaining"] = float(max(Decimal("0.00"), budget - claim_used))
    return result


def get_realisasi_claim_usage(
    realisasi_ids: List[uuid.UUID],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {realisasi_id: total_claimed} across active Claims allocated to its rows."""
    ids = _unique_uuids(realisasi_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            RealisasiBaris.realisasi_id,
            func.coalesce(func.sum(ClaimAlokasi.nominal), 0).label("claimed"),
        )
        .join(ClaimAlokasi, ClaimAlokasi.realisasi_baris_id == RealisasiBaris.id)
        .join(Claim, ClaimAlokasi.claim_id == Claim.id)
        .filter(
            RealisasiBaris.realisasi_id.in_(ids),
            Claim.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_claim_id is not None:
        query = query.filter(ClaimAlokasi.claim_id != exclude_claim_id)

    rows = query.group_by(RealisasiBaris.realisasi_id).all()
    return {row.realisasi_id: quantize_money(Decimal(str(row.claimed))) for row in rows}


def get_claim_cn_ceiling_base(claim: Claim) -> Decimal:
    """Return principal-approved ceiling when DISETUJUI with amount_approved, else total_claim."""
    if claim.principal_status == "DISETUJUI" and claim.amount_approved is not None:
        return quantize_money(Decimal(str(claim.amount_approved)))
    return quantize_money(Decimal(str(claim.total_claim or 0)))


def get_claim_cn_usage(
    claim_ids: List[uuid.UUID],
    exclude_cn_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {claim_id: total_allocated} across active Credit Notes (including negative koreksi)."""
    ids = _unique_uuids(claim_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            CnAlokasi.claim_id,
            func.coalesce(func.sum(CnAlokasi.nominal), 0).label("allocated"),
        )
        .join(CreditNote, CnAlokasi.credit_note_id == CreditNote.id)
        .filter(
            CnAlokasi.claim_id.in_(ids),
            CreditNote.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_cn_id is not None:
        query = query.filter(CnAlokasi.credit_note_id != exclude_cn_id)

    rows = query.group_by(CnAlokasi.claim_id).all()
    return {row.claim_id: quantize_money(Decimal(str(row.allocated))) for row in rows}


def get_cn_active_usage(
    cn_ids: List[uuid.UUID],
    exclude_usage_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {cn_id: active_reserved_usage} across DRAFT/SUBMITTED/APPROVED CnUsage rows."""
    ids = _unique_uuids(cn_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            CnUsageCn.credit_note_id,
            CnUsageCn.nominal,
            CnUsage.koreksi_dari_id,
        )
        .join(CnUsage, CnUsage.id == CnUsageCn.cn_usage_id)
        .filter(
            CnUsageCn.credit_note_id.in_(ids),
            CnUsage.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_usage_id is not None:
        query = query.filter(CnUsage.id != exclude_usage_id)

    totals: Dict[uuid.UUID, Decimal] = {cid: Decimal("0.00") for cid in ids}
    for cid, nominal, koreksi_dari_id in query.all():
        amount = Decimal(str(nominal))
        if koreksi_dari_id is None:
            totals[cid] = quantize_money(totals[cid] + amount)
        else:
            totals[cid] = quantize_money(totals[cid] - amount)
    return totals


def sync_promo_visibility(promo_ids: Iterable[uuid.UUID]) -> None:
    """Update Promo.is_hidden when both realisasi quota and claim quota are exhausted."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return

    real_usage = get_budget_usage(ids)
    claim_usage = get_claim_usage_for_promos(ids)
    promos = db.session.query(Promo).filter(Promo.id.in_(ids)).all()
    for promo in promos:
        if promo.status in ("REJECTED", "ARCHIVED") or not has_active_budget(promo):
            promo.is_hidden = False
            promo.hidden_reason = None
            continue

        cap = Decimal(str(promo.budget_gross))
        r_used = real_usage.get(promo.id, Decimal("0.00"))
        c_used = claim_usage.get(promo.id, Decimal("0.00"))
        if is_exhausted(cap, r_used) and is_exhausted(cap, c_used):
            promo.is_hidden = True
            promo.hidden_reason = "BUDGET_HABIS"
        else:
            promo.is_hidden = False
            promo.hidden_reason = None


def sync_entri_visibility(entri_ids: Iterable[uuid.UUID]) -> None:
    """Mark PromoEntri hidden when rolled up into an active Realisasi."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return

    rolled_rows = (
        db.session.query(RealisasiBaris.promo_entri_id)
        .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
        .filter(
            RealisasiBaris.promo_entri_id.in_(ids),
            Realisasi.status.in_(ACTIVE_STATUSES),
        )
        .all()
    )
    rolled_set = {row[0] for row in rolled_rows}
    entries = db.session.query(PromoEntri).filter(PromoEntri.id.in_(ids)).all()
    for entry in entries:
        if entry.status != "REJECTED" and entry.id in rolled_set:
            entry.is_hidden = True
            entry.hidden_reason = "SUDAH_REALISASI"
        else:
            entry.is_hidden = False
            entry.hidden_reason = None


def sync_realisasi_visibility(realisasi_ids: Iterable[uuid.UUID]) -> None:
    """Update Realisasi.is_hidden when full bruto amount is claimed."""
    ids = _unique_uuids(realisasi_ids)
    if not ids:
        return

    claimed_map = get_realisasi_claim_usage(ids)
    rows = db.session.query(Realisasi).filter(Realisasi.id.in_(ids)).all()
    for realisasi in rows:
        if realisasi.status in ("REJECTED", "CANCELLED"):
            realisasi.is_hidden = False
            realisasi.hidden_reason = None
            continue
        bruto = Decimal(str(realisasi.total_bruto or 0))
        claimed = claimed_map.get(realisasi.id, Decimal("0.00"))
        if bruto > Decimal("0") and is_exhausted(bruto, claimed):
            realisasi.is_hidden = True
            realisasi.hidden_reason = "BUDGET_HABIS"
        else:
            realisasi.is_hidden = False
            realisasi.hidden_reason = None


def sync_claim_visibility(claim_ids: Iterable[uuid.UUID]) -> None:
    """Update Claim.is_hidden when active CN allocations reach claim ceiling."""
    ids = _unique_uuids(claim_ids)
    if not ids:
        return

    allocated_map = get_claim_cn_usage(ids)
    claims = db.session.query(Claim).filter(Claim.id.in_(ids)).all()
    for claim in claims:
        if claim.status == "REJECTED":
            claim.is_hidden = False
            claim.hidden_reason = None
            continue
        ceiling = get_claim_cn_ceiling_base(claim)
        allocated = allocated_map.get(claim.id, Decimal("0.00"))
        if ceiling > Decimal("0") and is_exhausted(ceiling, allocated):
            claim.is_hidden = True
            claim.hidden_reason = "BUDGET_HABIS"
        else:
            claim.is_hidden = False
            claim.hidden_reason = None


def sync_cn_visibility(cn_ids: Iterable[uuid.UUID]) -> None:
    """Update CreditNote.is_hidden when active CN usages exhaust total_cn."""
    ids = _unique_uuids(cn_ids)
    if not ids:
        return

    used_map = get_cn_active_usage(ids)
    cns = db.session.query(CreditNote).filter(CreditNote.id.in_(ids)).all()
    toleransi_cache: Dict[uuid.UUID, Decimal] = {}

    for cn in cns:
        if cn.status == "REJECTED" or cn.koreksi_dari_id is not None:
            cn.is_hidden = False
            cn.hidden_reason = None
            continue
        total_cn = Decimal(str(cn.total_cn or 0))
        if total_cn <= Decimal("0"):
            cn.is_hidden = False
            cn.hidden_reason = None
            continue
        if cn.division_id not in toleransi_cache:
            toleransi_cache[cn.division_id] = get_toleransi_cn(cn.division_id)
        toleransi = toleransi_cache[cn.division_id]
        used = used_map.get(cn.id, Decimal("0.00"))
        if is_exhausted(total_cn, used, tolerance=toleransi):
            cn.is_hidden = True
            cn.hidden_reason = "BUDGET_HABIS"
        else:
            cn.is_hidden = False
            cn.hidden_reason = None
