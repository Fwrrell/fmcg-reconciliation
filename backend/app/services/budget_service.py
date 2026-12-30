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
from app.services.setting_service import get_effective_ppn_rate, get_toleransi_cn
from app.core.errors import ApiError
from app.utils.money import (
    budget_gross_from_tax_breakdown,
    calculate_claim_from_dpp,
    calculate_tax_breakdown,
    is_ppn_inclusive_type,
    quantize_money,
)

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


def get_promo_budget_cap(promo: Optional[Promo]) -> Optional[Decimal]:
    """Return canonical DPP budget ceiling (fallback to budget_gross only when budget_dpp is unset)."""
    if promo is None:
        return None
    raw = getattr(promo, "budget_dpp", None)
    if raw is None:
        raw = getattr(promo, "budget_gross", None)
    if raw is None:
        return None
    dec = Decimal(str(raw))
    return dec if dec > Decimal("0") else None


def has_active_budget(promo: Optional[Promo]) -> bool:
    """Return True only when DPP budget ceiling is explicitly configured (> 0)."""
    return get_promo_budget_cap(promo) is not None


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


def get_entri_realisasi_usage(
    entri_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {entri_id: total_realized} across active RealisasiBaris rows."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            RealisasiBaris.promo_entri_id,
            func.coalesce(func.sum(RealisasiBaris.nilai_realisasi), 0).label("used"),
        )
        .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
        .filter(
            RealisasiBaris.promo_entri_id.in_(ids),
            Realisasi.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_realisasi_id is not None:
        query = query.filter(RealisasiBaris.realisasi_id != exclude_realisasi_id)

    rows = query.group_by(RealisasiBaris.promo_entri_id).all()
    return {
        row.promo_entri_id: quantize_money(Decimal(str(row.used)))
        for row in rows
        if row.promo_entri_id is not None
    }


def get_entri_direct_claim_usage(
    entri_ids: List[uuid.UUID],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {entri_id: total_direct_claimed} across active direct ClaimAlokasi rows."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return {}

    query = (
        db.session.query(
            ClaimAlokasi.promo_entri_id,
            func.coalesce(func.sum(ClaimAlokasi.nominal), 0).label("claimed"),
        )
        .join(Claim, ClaimAlokasi.claim_id == Claim.id)
        .filter(
            ClaimAlokasi.promo_entri_id.in_(ids),
            Claim.status.in_(ACTIVE_STATUSES),
        )
    )
    if exclude_claim_id is not None:
        query = query.filter(ClaimAlokasi.claim_id != exclude_claim_id)

    rows = query.group_by(ClaimAlokasi.promo_entri_id).all()
    return {
        row.promo_entri_id: quantize_money(Decimal(str(row.claimed)))
        for row in rows
        if row.promo_entri_id is not None
    }


def get_entri_via_realisasi_claim_usage(
    entri_ids: List[uuid.UUID],
) -> Dict[uuid.UUID, Decimal]:
    """Return {entri_id: total_claimed_via_realisasi} through linked RealisasiBaris rows."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return {}

    rows = (
        db.session.query(
            RealisasiBaris.promo_entri_id,
            func.coalesce(func.sum(ClaimAlokasi.nominal), 0).label("claimed"),
        )
        .join(ClaimAlokasi, ClaimAlokasi.realisasi_baris_id == RealisasiBaris.id)
        .join(Claim, ClaimAlokasi.claim_id == Claim.id)
        .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
        .filter(
            RealisasiBaris.promo_entri_id.in_(ids),
            Claim.status.in_(ACTIVE_STATUSES),
            Realisasi.status.in_(ACTIVE_STATUSES),
        )
        .group_by(RealisasiBaris.promo_entri_id)
        .all()
    )
    return {
        row.promo_entri_id: quantize_money(Decimal(str(row.claimed)))
        for row in rows
        if row.promo_entri_id is not None
    }


def get_entri_usage_breakdown(
    entri_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Dict[str, Decimal]]:
    """Return realized, direct_claimed, claimed_via_realisasi, and total_used per PromoEntri."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return {}

    real_map = get_entri_realisasi_usage(ids, exclude_realisasi_id=exclude_realisasi_id)
    direct_claim_map = get_entri_direct_claim_usage(ids, exclude_claim_id=exclude_claim_id)
    via_real_claim_map = get_entri_via_realisasi_claim_usage(ids)

    result: Dict[uuid.UUID, Dict[str, Decimal]] = {}
    for eid in ids:
        realized = real_map.get(eid, Decimal("0.00"))
        direct_claimed = direct_claim_map.get(eid, Decimal("0.00"))
        via_real_claimed = via_real_claim_map.get(eid, Decimal("0.00"))
        total_used = quantize_money(realized + direct_claimed)
        claimed_total = quantize_money(direct_claimed + via_real_claimed)
        result[eid] = {
            "realized": realized,
            "direct_claimed": direct_claimed,
            "claimed_via_realisasi": via_real_claimed,
            "claimed_total": claimed_total,
            "total_used": total_used,
        }
    return result


def estimate_entri_dpp_for_budget(
    promo: Optional[Promo],
    nominal_dec: Decimal,
    entri_ppn_type: Optional[str] = None,
    entri_dpp_amount: Any = None,
    pph_rate_dec: Optional[Decimal] = None,
) -> Decimal:
    """Return canonical DPP for budget checks, estimating tentative DPP for pre-curated OFF_INVOICE."""
    nom = quantize_money(nominal_dec)
    if entri_ppn_type is None and promo is not None:
        parent_ppn_type = getattr(promo, "ppn_type", None)
        if is_ppn_inclusive_type(parent_ppn_type) and nom > Decimal("0.00"):
            promo_ppn_rate = (
                quantize_money(promo.ppn_rate)
                if getattr(promo, "ppn_rate", None) is not None
                else get_effective_ppn_rate(promo.division_id)
            )
            eff_pph = (
                quantize_money(pph_rate_dec)
                if pph_rate_dec is not None
                else quantize_money(getattr(promo, "pph_rate", 0) or 0)
            )
            return calculate_tax_breakdown(nom, parent_ppn_type, promo_ppn_rate, eff_pph).dpp

    if entri_dpp_amount is not None:
        return quantize_money(entri_dpp_amount)
    return nom


def get_unrolled_entri_usage(
    promo_ids: List[uuid.UUID],
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
    exclude_entri_allocations: Optional[Dict[uuid.UUID, Decimal]] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: unrealized_nominal} across active PromoEntri rows."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    query = db.session.query(PromoEntri).filter(
        PromoEntri.promo_id.in_(ids),
        PromoEntri.status.in_(ACTIVE_STATUSES),
    )
    if exclude_entri_id is not None:
        query = query.filter(PromoEntri.id != exclude_entri_id)
    if exclude_entri_ids:
        query = query.filter(~PromoEntri.id.in_(exclude_entri_ids))

    entries = query.all()
    if not entries:
        return {}

    promo_map = {
        p.id: p
        for p in db.session.query(Promo).filter(Promo.id.in_(ids)).all()
    }
    realized_map = get_entri_realisasi_usage([e.id for e in entries])
    usage: Dict[uuid.UUID, Decimal] = {}
    for entry in entries:
        realized = realized_map.get(entry.id, Decimal("0.00"))
        excluded_part = (
            Decimal(str(exclude_entri_allocations.get(entry.id, 0)))
            if exclude_entri_allocations
            else Decimal("0.00")
        )
        entry_nom = Decimal(str(entry.nominal or 0))
        remaining_nom = max(Decimal("0.00"), entry_nom - realized - excluded_part)
        promo_obj = promo_map.get(entry.promo_id)
        eff_pph = (
            Decimal(str(entry.pph_rate))
            if getattr(entry, "pph_rate", None) is not None
            else Decimal(str(getattr(promo_obj, "pph_rate", 0) or 0))
        )
        entry_dpp = estimate_entri_dpp_for_budget(
            promo_obj,
            entry_nom,
            getattr(entry, "ppn_type", None),
            getattr(entry, "dpp_amount", None),
            eff_pph,
        )
        if entry_nom > Decimal("0") and entry_dpp != entry_nom:
            unrolled = quantize_money(remaining_nom * entry_dpp / entry_nom)
        else:
            unrolled = quantize_money(remaining_nom)
        usage[entry.promo_id] = quantize_money(
            usage.get(entry.promo_id, Decimal("0.00")) + unrolled
        )
    return usage


def realisasi_amount_to_dpp(
    promo: Optional[Promo],
    amount: Decimal,
    division_id: uuid.UUID,
) -> Decimal:
    """Convert a gross Realisasi amount to pure DPP using the parent Promo tax snapshot."""
    amt = quantize_money(amount)
    if amt <= Decimal("0.00") or promo is None:
        return amt

    ppn_type = getattr(promo, "ppn_type", None) or (
        "PPN_MASUKAN" if bool(getattr(promo, "is_ppn_included", False)) else "PPN_KELUARAN"
    )
    if not is_ppn_inclusive_type(ppn_type):
        return amt

    ppn_rate = (
        quantize_money(promo.ppn_rate)
        if getattr(promo, "ppn_rate", None) is not None
        else get_effective_ppn_rate(division_id)
    )
    pph_rate = (
        quantize_money(promo.pph_rate)
        if getattr(promo, "pph_rate", None) is not None
        else Decimal("0.00")
    )
    return calculate_tax_breakdown(amt, ppn_type, ppn_rate, pph_rate).dpp


def get_realisasi_dpp_map(
    promo_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    status_filter: tuple[str, ...] = ACTIVE_STATUSES,
    periode_from: Optional[str] = None,
    periode_to: Optional[str] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_realisasi_dpp}, converting linked kwitansi & manual rows to DPP."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    rp_query = (
        db.session.query(RealisasiProgram, Realisasi, Promo)
        .join(Realisasi, RealisasiProgram.realisasi_id == Realisasi.id)
        .join(Promo, RealisasiProgram.promo_id == Promo.id)
        .filter(
            RealisasiProgram.promo_id.in_(ids),
            Realisasi.status.in_(status_filter),
        )
    )
    if exclude_realisasi_id is not None:
        rp_query = rp_query.filter(RealisasiProgram.realisasi_id != exclude_realisasi_id)
    if periode_from:
        rp_query = rp_query.filter(Realisasi.periode_month >= periode_from)
    if periode_to:
        rp_query = rp_query.filter(Realisasi.periode_month <= periode_to)

    rp_rows = rp_query.all()
    realisasi_ids = _unique_uuids([r.id for _, r, _ in rp_rows])
    linked_by_key: Dict[tuple[uuid.UUID, uuid.UUID], tuple[Decimal, Decimal]] = {}
    if realisasi_ids:
        baris_rows = (
            db.session.query(
                RealisasiBaris.realisasi_id,
                RealisasiBaris.promo_id,
                RealisasiBaris.nilai_realisasi,
                PromoEntri.nominal,
                PromoEntri.dpp_amount,
            )
            .join(PromoEntri, RealisasiBaris.promo_entri_id == PromoEntri.id)
            .filter(
                RealisasiBaris.realisasi_id.in_(realisasi_ids),
                RealisasiBaris.promo_id.in_(ids),
            )
            .all()
        )
        for rid, pid, b_val, e_nom, e_dpp in baris_rows:
            val_dec = quantize_money(Decimal(str(b_val or 0)))
            nom_dec = Decimal(str(e_nom or 0))
            if e_dpp is not None and nom_dec > Decimal("0") and Decimal(str(e_dpp)) != nom_dec:
                dpp_share = quantize_money(val_dec * Decimal(str(e_dpp)) / nom_dec)
            else:
                dpp_share = val_dec
            cur_nom, cur_dpp = linked_by_key.get((rid, pid), (Decimal("0.00"), Decimal("0.00")))
            linked_by_key[(rid, pid)] = (
                quantize_money(cur_nom + val_dec),
                quantize_money(cur_dpp + dpp_share),
            )

    usage: Dict[uuid.UUID, Decimal] = {}
    for rp, realisasi, promo in rp_rows:
        linked_nom, linked_dpp = linked_by_key.get(
            (realisasi.id, rp.promo_id), (Decimal("0.00"), Decimal("0.00"))
        )
        rp_nom = quantize_money(Decimal(str(rp.nominal or 0)))
        unlinked_nom = max(Decimal("0.00"), quantize_money(rp_nom - linked_nom))
        unlinked_dpp = (
            realisasi_amount_to_dpp(promo, unlinked_nom, realisasi.division_id)
            if unlinked_nom > Decimal("0.00")
            else Decimal("0.00")
        )
        usage[rp.promo_id] = quantize_money(
            usage.get(rp.promo_id, Decimal("0.00")) + linked_dpp + unlinked_dpp
        )

    # Also include Realisasi rows without RealisasiProgram links (e.g. LEGACY rows) using DPP basis.
    orphan_query = (
        db.session.query(Realisasi, Promo)
        .join(Promo, Realisasi.promo_id == Promo.id)
        .filter(
            Realisasi.promo_id.in_(ids),
            Realisasi.status.in_(status_filter),
        )
    )
    if realisasi_ids:
        orphan_query = orphan_query.filter(~Realisasi.id.in_(realisasi_ids))
    if exclude_realisasi_id is not None:
        orphan_query = orphan_query.filter(Realisasi.id != exclude_realisasi_id)
    if periode_from:
        orphan_query = orphan_query.filter(Realisasi.periode_month >= periode_from)
    if periode_to:
        orphan_query = orphan_query.filter(Realisasi.periode_month <= periode_to)

    for orphan_r, promo in orphan_query.all():
        if getattr(orphan_r, "dpp", None) is not None:
            orphan_dpp = quantize_money(Decimal(str(orphan_r.dpp)))
        else:
            orphan_dpp = realisasi_amount_to_dpp(
                promo,
                Decimal(str(orphan_r.total_bruto or 0)),
                orphan_r.division_id,
            )
        usage[orphan_r.promo_id] = quantize_money(
            usage.get(orphan_r.promo_id, Decimal("0.00")) + orphan_dpp
        )
    return usage


def get_budget_usage(
    promo_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
    exclude_entri_id: Optional[uuid.UUID] = None,
    exclude_entri_ids: Optional[List[uuid.UUID]] = None,
    exclude_entri_allocations: Optional[Dict[uuid.UUID, Decimal]] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_dpp_used} combining active RealisasiProgram and unrolled active PromoEntri."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    usage = get_realisasi_dpp_map(ids, exclude_realisasi_id=exclude_realisasi_id)

    entri_usage = get_unrolled_entri_usage(
        ids,
        exclude_entri_id=exclude_entri_id,
        exclude_entri_ids=exclude_entri_ids,
        exclude_entri_allocations=exclude_entri_allocations,
    )
    for pid, nominal in entri_usage.items():
        usage[pid] = quantize_money(usage.get(pid, Decimal("0.00")) + nominal)

    return usage


def get_promo_entri_stats(promo_ids: List[uuid.UUID]) -> Dict[uuid.UUID, Dict[str, Any]]:
    """Return active PromoEntri count and total DPP nominal per promo for multi-entry awareness."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    rows = (
        db.session.query(
            PromoEntri.promo_id,
            func.count(PromoEntri.id).label("cnt"),
            func.coalesce(
                func.sum(func.coalesce(PromoEntri.dpp_amount, PromoEntri.nominal)),
                0,
            ).label("total"),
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


def get_approved_unrealized_entri_dpp_map(
    promo_ids: List[uuid.UUID],
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_unrealized_approved_dpp} for APPROVED PromoEntri rows."""
    ids = _unique_uuids(promo_ids)
    if not ids:
        return {}

    entries = (
        db.session.query(PromoEntri)
        .filter(
            PromoEntri.promo_id.in_(ids),
            PromoEntri.status == "APPROVED",
        )
        .all()
    )
    if not entries:
        return {}

    realized_map = get_entri_realisasi_usage([e.id for e in entries])
    result: Dict[uuid.UUID, Decimal] = {}
    for entry in entries:
        realized = realized_map.get(entry.id, Decimal("0.00"))
        entry_nom = Decimal(str(entry.nominal or 0))
        remaining_nom = max(Decimal("0.00"), entry_nom - realized)
        if remaining_nom <= Decimal("0.00"):
            continue
        entry_dpp = (
            Decimal(str(entry.dpp_amount))
            if getattr(entry, "dpp_amount", None) is not None
            else entry_nom
        )
        if entry_nom > Decimal("0") and entry_dpp != entry_nom:
            unrolled = quantize_money(remaining_nom * entry_dpp / entry_nom)
        else:
            unrolled = quantize_money(remaining_nom)
        result[entry.promo_id] = quantize_money(
            result.get(entry.promo_id, Decimal("0.00")) + unrolled
        )
    return result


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
            func.coalesce(func.sum(func.coalesce(ClaimProgram.dpp, ClaimProgram.nominal)), 0).label("used"),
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
    exclude_entri_allocations: Optional[Dict[uuid.UUID, Decimal]] = None,
) -> List[Dict[str, Any]]:
    """Return budget violations for Realisasi / Entri against Promo.budget_dpp."""
    if not programs:
        return []

    grouped = _aggregate_program_amounts(programs)
    promo_ids = list(grouped.keys())
    usage_map = get_budget_usage(
        promo_ids,
        exclude_realisasi_id=exclude_realisasi_id,
        exclude_entri_id=exclude_entri_id,
        exclude_entri_ids=exclude_entri_ids,
        exclude_entri_allocations=exclude_entri_allocations,
    )

    promos = db.session.query(Promo).filter(Promo.id.in_(promo_ids)).all()
    promo_map = {p.id: p for p in promos}

    errors: List[Dict[str, Any]] = []
    for p_id, nominal in grouped.items():
        promo = promo_map.get(p_id)
        budget = get_promo_budget_cap(promo)
        if budget is None:
            continue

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
    exclude_entri_allocations: Optional[Dict[uuid.UUID, Decimal]] = None,
) -> None:
    """Raise ValueError with the first budget violation message, if any."""
    errors = get_budget_errors(
        programs,
        exclude_realisasi_id=exclude_realisasi_id,
        exclude_entri_id=exclude_entri_id,
        exclude_entri_ids=exclude_entri_ids,
        exclude_entri_allocations=exclude_entri_allocations,
    )
    if errors:
        raise ValueError(errors[0]["message"])


def get_entri_limit_error(
    promo_id: uuid.UUID,
    exclude_entri_id: Optional[uuid.UUID] = None,
) -> Optional[Dict[str, Any]]:
    """Return multi-entry / max_entri violation for PromoEntri, if any."""
    promo = db.session.get(Promo, promo_id)
    if promo is None:
        return None

    query = db.session.query(func.count(PromoEntri.id)).filter(
        PromoEntri.promo_id == promo_id,
        PromoEntri.status.in_(ACTIVE_STATUSES),
    )
    if exclude_entri_id is not None:
        query = query.filter(PromoEntri.id != exclude_entri_id)

    active_count = int(query.scalar() or 0)
    allow_multi = bool(getattr(promo, "allow_multi_entri", False))
    max_entri = getattr(promo, "max_entri", 1)

    if not allow_multi:
        if active_count >= 1:
            return {
                "promo_id": str(promo.id),
                "kode_promo": promo.kode_promo,
                "allow_multi_entri": False,
                "max_entri": 1,
                "active_entri_count": active_count,
                "message": (
                    f"Program {promo.kode_promo} hanya mengizinkan 1 entri promo "
                    f"(saat ini sudah ada {active_count} entri aktif). "
                    f"Hubungi Admin untuk mengaktifkan Multi-Entri di halaman Master Promo."
                ),
            }
        return None

    if max_entri is not None and active_count >= int(max_entri):
        return {
            "promo_id": str(promo.id),
            "kode_promo": promo.kode_promo,
            "allow_multi_entri": True,
            "max_entri": int(max_entri),
            "active_entri_count": active_count,
            "message": (
                f"Program {promo.kode_promo} sudah mencapai batas maksimal {max_entri} entri promo "
                f"(terpakai {active_count}). Hubungi Admin untuk menaikkan batas di Master Promo."
            ),
        }
    return None


def get_entri_budget_error(
    promo_id: uuid.UUID,
    nominal: Decimal,
    exclude_entri_id: Optional[uuid.UUID] = None,
) -> Optional[Dict[str, Any]]:
    promo = db.session.get(Promo, promo_id)
    # Unlocked auto-accumulating promos expand budget_gross as confirmed entries arrive.
    if promo is not None and not getattr(promo, "is_budget_locked", False):
        return None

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
    """Raise ApiError 422 if PromoEntri exceeds max_entri slot or locked promo budget."""
    limit_err = get_entri_limit_error(promo_id, exclude_entri_id=exclude_entri_id)
    if limit_err:
        raise ApiError("ENTRI_LIMIT_REACHED", limit_err["message"], 422, details=limit_err)

    err = get_entri_budget_error(promo_id, nominal, exclude_entri_id=exclude_entri_id)
    if err:
        raise ApiError("BUDGET_EXCEEDED", err["message"], 422, details=err)


def sync_auto_promo_budget(promo_id: Optional[uuid.UUID]) -> None:
    """Recalculate budget_dpp, budget_gross, ppn_amount, and pph_amount from active entries."""
    if not promo_id:
        return
    promo = db.session.get(Promo, promo_id)
    if promo is None or getattr(promo, "is_budget_locked", False):
        return

    entri_row = (
        db.session.query(
            func.coalesce(
                func.sum(func.coalesce(PromoEntri.dpp_amount, PromoEntri.nominal)),
                0,
            ).label("dpp_sum"),
            func.coalesce(func.sum(PromoEntri.nominal), 0).label("gross_sum"),
            func.coalesce(func.sum(func.coalesce(PromoEntri.ppn_amount, 0)), 0).label("ppn_sum"),
            func.coalesce(func.sum(func.coalesce(PromoEntri.pph_amount, 0)), 0).label("pph_sum"),
        )
        .filter(
            PromoEntri.promo_id == promo_id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
        )
        .first()
    )
    entri_dpp_total = quantize_money(Decimal(str(entri_row.dpp_sum if entri_row else 0)))
    entri_gross_total = quantize_money(Decimal(str(entri_row.gross_sum if entri_row else 0)))
    entri_ppn_total = quantize_money(Decimal(str(entri_row.ppn_sum if entri_row else 0)))
    entri_pph_total = quantize_money(Decimal(str(entri_row.pph_sum if entri_row else 0)))
    active_usage = get_budget_usage([promo_id]).get(promo_id, Decimal("0.00"))
    target_dpp = quantize_money(max(entri_dpp_total, active_usage))

    if target_dpp > Decimal("0.00"):
        promo.budget_dpp = float(target_dpp)
        if entri_dpp_total > Decimal("0.00") and target_dpp <= entri_dpp_total:
            # Always keep budget_gross = DPP + PPN without deducting/including PPh.
            promo.budget_gross = float(quantize_money(entri_dpp_total + entri_ppn_total))
            promo.ppn_amount = float(entri_ppn_total)
            promo.pph_amount = float(entri_pph_total)
        else:
            p_ppn_type = getattr(promo, "ppn_type", None) or (
                "PPN_MASUKAN" if bool(promo.is_ppn_included) else "PPN_KELUARAN"
            )
            p_ppn_rate = Decimal(str(promo.ppn_rate if promo.ppn_rate is not None else "11.00"))
            p_pph_rate = Decimal(str(getattr(promo, "pph_rate", None) or "0.00"))
            bd = calculate_claim_from_dpp(target_dpp, p_ppn_type, p_ppn_rate, p_pph_rate)
            promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
            promo.ppn_amount = float(bd.ppn_included_info)
            promo.pph_amount = float(bd.pph_amount)
    else:
        promo.budget_gross = None
        promo.budget_dpp = None
        promo.ppn_amount = None
        promo.pph_amount = None


def get_claim_budget_errors(
    programs: List[Dict[str, Any]],
    exclude_claim_id: Optional[uuid.UUID] = None,
) -> List[Dict[str, Any]]:
    """Return claim quota violations against Promo.budget_dpp."""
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
        budget = get_promo_budget_cap(promo)
        if budget is None:
            continue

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
    realisasi_used: Optional[Decimal] = None,
) -> Dict[str, Any]:
    """Return realisasi & claim DPP-basis budget summaries for a Promo."""
    budget = get_promo_budget_cap(promo)
    if budget is None:
        result: Dict[str, Any] = {
            "budget_dpp": float(promo.budget_dpp) if promo.budget_dpp is not None else None,
            "budget_gross": float(promo.budget_gross) if promo.budget_gross is not None else None,
            "budget_used": float(used),
            "budget_remaining": None,
        }
        if claim_used is not None:
            result["claim_used"] = float(claim_used)
            result["claim_remaining"] = None
        if realisasi_used is not None:
            result["realisasi_used"] = float(realisasi_used)
            result["realisasi_remaining"] = None
        return result

    result = {
        "budget_dpp": float(budget),
        "budget_gross": float(promo.budget_gross) if promo.budget_gross is not None else float(budget),
        "budget_used": float(used),
        "budget_remaining": float(max(Decimal("0.00"), budget - used)),
    }
    if claim_used is not None:
        result["claim_used"] = float(claim_used)
        result["claim_remaining"] = float(max(Decimal("0.00"), budget - claim_used))
    if realisasi_used is not None:
        result["realisasi_used"] = float(realisasi_used)
        result["realisasi_remaining"] = float(max(Decimal("0.00"), budget - realisasi_used))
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
        cap = get_promo_budget_cap(promo)
        if promo.status in ("REJECTED", "ARCHIVED") or cap is None:
            promo.is_hidden = False
            promo.hidden_reason = None
            continue

        r_used = real_usage.get(promo.id, Decimal("0.00"))
        c_used = claim_usage.get(promo.id, Decimal("0.00"))
        if is_exhausted(cap, r_used) and is_exhausted(cap, c_used):
            promo.is_hidden = True
            promo.hidden_reason = "BUDGET_HABIS"
        else:
            promo.is_hidden = False
            promo.hidden_reason = None


def sync_entri_visibility(entri_ids: Iterable[uuid.UUID]) -> None:
    """Mark PromoEntri hidden only when its remaining balance is exhausted by Realisasi / direct Claim."""
    ids = _unique_uuids(entri_ids)
    if not ids:
        return

    breakdown = get_entri_usage_breakdown(ids)
    entries = db.session.query(PromoEntri).filter(PromoEntri.id.in_(ids)).all()
    for entry in entries:
        if entry.status == "REJECTED":
            entry.is_hidden = False
            entry.hidden_reason = None
            continue

        nom = quantize_money(Decimal(str(entry.nominal or 0)))
        info = breakdown.get(
            entry.id,
            {"realized": Decimal("0.00"), "total_used": Decimal("0.00")},
        )
        total_used = info["total_used"]
        if nom > Decimal("0.00") and is_exhausted(nom, total_used):
            entry.is_hidden = True
            entry.hidden_reason = (
                "SUDAH_REALISASI"
                if info["realized"] >= nom - BUDGET_TOLERANCE
                else "DANA_HABIS"
            )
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
