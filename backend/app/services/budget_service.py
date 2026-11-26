from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import func

from app import db
from app.models.promo import Promo
from app.models.realisasi import Realisasi, RealisasiProgram

ACTIVE_REALISASI_STATUSES = ("DRAFT", "SUBMITTED", "APPROVED")


def get_budget_usage(
    promo_ids: List[uuid.UUID],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
) -> Dict[uuid.UUID, Decimal]:
    """Return {promo_id: total_nominal} for active RealisasiProgram rows."""
    if not promo_ids:
        return {}

    query = (
        db.session.query(
            RealisasiProgram.promo_id,
            func.coalesce(func.sum(RealisasiProgram.nominal), 0).label("used"),
        )
        .join(Realisasi, RealisasiProgram.realisasi_id == Realisasi.id)
        .filter(RealisasiProgram.promo_id.in_(promo_ids))
        .filter(Realisasi.status.in_(ACTIVE_REALISASI_STATUSES))
    )

    if exclude_realisasi_id is not None:
        query = query.filter(RealisasiProgram.realisasi_id != exclude_realisasi_id)

    query = query.group_by(RealisasiProgram.promo_id)

    return {row.promo_id: Decimal(str(row.used)) for row in query.all()}


def get_budget_errors(
    programs: List[Dict[str, Any]],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
) -> List[Dict[str, Any]]:
    """Return a list of budget violation dicts for programs that exceed their promo budget.

    programs: [{"promo_id": UUID, "nominal": Decimal}]
    """
    if not programs:
        return []

    promo_ids = [p["promo_id"] for p in programs]
    usage_map = get_budget_usage(promo_ids, exclude_realisasi_id=exclude_realisasi_id)

    # Load promo budget_gross values in one query
    promos = (
        db.session.query(Promo)
        .filter(Promo.id.in_(promo_ids))
        .all()
    )
    promo_map = {p.id: p for p in promos}

    errors = []
    for item in programs:
        p_id = item["promo_id"]
        nominal = Decimal(str(item["nominal"]))
        promo = promo_map.get(p_id)
        if promo is None or promo.budget_gross is None:
            continue

        budget = Decimal(str(promo.budget_gross))
        used = usage_map.get(p_id, Decimal("0"))
        remaining = budget - used

        if nominal > remaining + Decimal("0.01"):
            errors.append({
                "promo_id": str(p_id),
                "kode_promo": promo.kode_promo,
                "budget": float(budget),
                "used": float(used),
                "remaining": float(remaining),
                "requested": float(nominal),
                "message": (
                    f"Realisasi promo {promo.kode_promo} melebihi sisa budget. "
                    f"Sisa Rp {remaining:,.2f}, diminta Rp {nominal:,.2f}."
                ),
            })

    return errors


def validate_budget(
    programs: List[Dict[str, Any]],
    exclude_realisasi_id: Optional[uuid.UUID] = None,
) -> None:
    """Raise ValueError with the first budget violation message, if any."""
    errors = get_budget_errors(programs, exclude_realisasi_id=exclude_realisasi_id)
    if errors:
        raise ValueError(errors[0]["message"])


def budget_summary(promo: Promo, used: Decimal) -> Dict[str, Any]:
    """Return budget_gross, budget_used, budget_remaining as floats or None."""
    if promo.budget_gross is None:
        return {
            "budget_gross": None,
            "budget_used": float(used),
            "budget_remaining": None,
        }
    budget = Decimal(str(promo.budget_gross))
    return {
        "budget_gross": float(budget),
        "budget_used": float(used),
        "budget_remaining": float(budget - used),
    }
