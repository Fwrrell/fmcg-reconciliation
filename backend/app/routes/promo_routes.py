import io
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, g, jsonify, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import func, or_
from werkzeug.exceptions import BadRequest, Forbidden, NotFound, UnprocessableEntity

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi
from app.models.document import Document
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris
from app.models.setting import PphRate
from app.models.user import AppUser, Division
from app.services.budget_service import (
    ACTIVE_STATUSES,
    BUDGET_TOLERANCE,
    budget_summary,
    estimate_entri_dpp_for_budget,
    get_approved_unrealized_entri_dpp_map,
    get_budget_usage,
    get_claim_usage_for_promos,
    get_entri_usage_breakdown,
    get_promo_entri_stats,
    get_realisasi_dpp_map,
    has_active_budget,
    sync_auto_promo_budget,
    sync_promo_visibility,
    validate_entri_budget,
    visibility_status_for,
)
from app.services.promo_service import (
    PromoService,
    _compute_pph,
    compute_entri_tax_fields,
    resolve_pph_choice,
    resolve_ppn_type_input,
)
from app.services.setting_service import (
    get_effective_ppn_rate,
    validate_ppn_type_for_division,
)
from app.utils.money import (
    ALLOWED_PPN_TYPES,
    budget_gross_from_tax_breakdown,
    calculate_claim_from_dpp,
    calculate_dpp,
    calculate_tax_breakdown,
    is_ppn_inclusive_type,
    normalize_promo_code,
    quantize_money,
)
from app.utils.security import require_auth, require_permission
from app.utils.upload import render_preview_png

promo_bp = Blueprint("promo", __name__, url_prefix="/api/promo")

logger = logging.getLogger(__name__)

def _get_entri(entri_id: uuid.UUID):
    entri = db.session.get(PromoEntri, entri_id)
    if not entri:
        raise NotFound("Entri tidak ditemukan.")
    if not g.user.is_admin and entri.division_id != g.user.last_division_id:
        raise Forbidden("Entri ini milik divisi lain.")
    return entri


def _to_date(val):
    if not val:
        return None
    if isinstance(val, datetime):
        return val
    try:
        return datetime.fromisoformat(str(val))
    except Exception:
        return None


@promo_bp.route("/master", methods=["GET"])
@require_auth
@require_permission("promo.read")
def search_master():
    division_id_str = request.args.get("division_id")
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    query = request.args.get("q", "").strip()
    jenis = request.args.get("jenis", "").strip()
    status_filter = request.args.get("status", "").strip().upper()
    for_assign = request.args.get("for_assign", "").strip().lower() == "true"
    assign_context = request.args.get("assign_context", "realisasi").strip().lower()
    page = max(1, int(request.args.get("page", 1)))
    size = min(100, max(1, int(request.args.get("size", 50))))

    stmt = db.session.query(Promo).filter_by(division_id=division_id)
    if jenis:
        stmt = stmt.filter_by(jenis_promo=jenis)
    if query:
        q_norm = normalize_promo_code(query)
        stmt = stmt.filter(
            (Promo.kode_promo_norm.ilike(f"%{q_norm}%"))
            | (Promo.nama_promo.ilike(f"%{query}%"))
        )

    if not for_assign:
        if status_filter == "HIDDEN":
            stmt = stmt.filter(Promo.is_hidden.is_(True))
        elif status_filter in ("DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "ARCHIVED"):
            stmt = stmt.filter(Promo.status == status_filter)
            if not query:
                stmt = stmt.filter(Promo.is_hidden.is_(False))
        elif not query:
            stmt = stmt.filter(Promo.is_hidden.is_(False))
    else:
        stmt = stmt.filter(~Promo.status.in_(("REJECTED", "ARCHIVED")))

    all_promos = stmt.order_by(Promo.created_at.desc()).all()
    all_ids = [p.id for p in all_promos]
    usage_map = get_budget_usage(all_ids)
    claim_map = get_claim_usage_for_promos(all_ids)
    entri_stats_map = get_promo_entri_stats(all_ids)
    realisasi_dpp_map = get_realisasi_dpp_map(all_ids)
    approved_unrealized_map = (
        get_approved_unrealized_entri_dpp_map(all_ids)
        if for_assign and assign_context not in ("entri", "claim")
        else {}
    )

    filtered_promos = []
    for p in all_promos:
        used = usage_map.get(p.id, Decimal("0.00"))
        claim_used = claim_map.get(p.id, Decimal("0.00"))
        realisasi_used = realisasi_dpp_map.get(p.id, Decimal("0.00"))
        summary = budget_summary(
            p,
            used,
            claim_used=claim_used,
            realisasi_used=realisasi_used,
        )
        stats = entri_stats_map.get(p.id, {"entri_count": 0, "entri_active_total": 0.0})
        if for_assign:
            if assign_context == "entri":
                # Dropdown in Entri Promo only exposes programs explicitly enabled for multi-entry.
                if not bool(getattr(p, "allow_multi_entri", False)):
                    continue
                if p.max_entri is not None and stats["entri_count"] >= int(p.max_entri):
                    continue
                if (
                    bool(getattr(p, "is_budget_locked", False))
                    and has_active_budget(p)
                    and (summary["budget_remaining"] or 0.0) <= float(BUDGET_TOLERANCE)
                ):
                    continue
            elif has_active_budget(p):
                if assign_context == "claim":
                    if (summary["claim_remaining"] or 0.0) <= float(BUDGET_TOLERANCE):
                        continue
                else:
                    realisasi_rem = summary.get("realisasi_remaining") or 0.0
                    unrealized_approved = float(approved_unrealized_map.get(p.id, Decimal("0.00")))
                    if (
                        realisasi_rem <= float(BUDGET_TOLERANCE)
                        and unrealized_approved <= float(BUDGET_TOLERANCE)
                    ):
                        continue
        filtered_promos.append((p, summary, stats))

    total = len(filtered_promos)
    page_items = filtered_promos[(page - 1) * size : page * size]

    data = [
        PromoService.serialize_master_promo(p, summary, stats)
        for p, summary, stats in page_items
    ]

    total_pages = (total + size - 1) // size if total > 0 else 1

    return jsonify({
        "data": data,
        "meta": {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": total_pages,
        }
    }), 200


@promo_bp.route("/master/check-code", methods=["GET"])
@require_auth
@require_permission("promo.read")
def check_master_code():
    """Check whether a normalized kode_promo already exists in division and its entry eligibility."""
    division_id_str = request.args.get("division_id")
    kode_promo = (request.args.get("kode_promo") or "").strip()
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")
    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak memiliki akses ke divisi ini.")

    if not kode_promo:
        return jsonify({"data": {"exists": False, "can_add_entri": True, "promo": None}}), 200

    kode_norm = normalize_promo_code(kode_promo)
    promo = (
        db.session.query(Promo)
        .filter_by(division_id=division_id, kode_promo_norm=kode_norm)
        .first()
    )
    if not promo:
        return jsonify({"data": {"exists": False, "can_add_entri": True, "promo": None}}), 200

    usage_map = get_budget_usage([promo.id])
    claim_map = get_claim_usage_for_promos([promo.id])
    entri_stats_map = get_promo_entri_stats([promo.id])
    used = usage_map.get(promo.id, Decimal("0.00"))
    claim_used = claim_map.get(promo.id, Decimal("0.00"))
    summary = budget_summary(promo, used, claim_used=claim_used)
    stats = entri_stats_map.get(promo.id, {"entri_count": 0, "entri_active_total": 0.0})

    active_count = stats["entri_count"]
    allow_multi = bool(getattr(promo, "allow_multi_entri", False))
    max_entri = getattr(promo, "max_entri", 1)

    can_add_entri = True
    block_reason = None
    if promo.status in ("REJECTED", "ARCHIVED"):
        can_add_entri = False
        block_reason = f"Program {promo.kode_promo} berstatus {promo.status}."
    elif not allow_multi and active_count >= 1:
        can_add_entri = False
        block_reason = (
            f"Program {promo.kode_promo} hanya mengizinkan 1 entri promo (sudah ada {active_count} entri aktif). "
            "Hubungi Admin untuk mengaktifkan Multi-Entri di halaman Master Promo."
        )
    elif allow_multi and max_entri is not None and active_count >= int(max_entri):
        can_add_entri = False
        block_reason = (
            f"Program {promo.kode_promo} sudah mencapai batas maksimal {max_entri} entri promo "
            f"(terpakai {active_count}). Hubungi Admin untuk menaikkan batas entri di Master Promo."
        )

    return jsonify({
        "data": {
            "exists": True,
            "can_add_entri": can_add_entri,
            "block_reason": block_reason,
            "promo": PromoService.serialize_master_promo(promo, summary, stats),
        }
    }), 200


@promo_bp.route("/master/<uuid:promo_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_master_detail(promo_id):
    detail = PromoService.get_master_promo_detail(promo_id, g.user)
    return jsonify({"data": detail}), 200


@promo_bp.route("/master", methods=["POST"])
@require_auth
@require_permission("promo.master.write")
def create_master():
    payload = request.get_json() or {}
    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak memiliki akses ke divisi ini.")

    payload_clean = {k: v for k, v in payload.items() if k not in ("ppn_rate", "_force_ppn_rate")}
    payload_clean["division_id"] = division_id
    new_promo = PromoService.create_master_promo(payload_clean, g.user.id)
    PromoService.log_audit("promo", new_promo.id, "CREATE", g.user.id, division_id)
    db.session.commit()

    summary = budget_summary(new_promo, Decimal("0.00"), claim_used=Decimal("0.00"))
    stats = {"entri_count": 0, "entri_active_total": 0.0}
    return jsonify({
        "message": "Master promo berhasil dibuat.",
        "data": PromoService.serialize_master_promo(new_promo, summary, stats),
    }), 201


@promo_bp.route("/master/<uuid:promo_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.master.write")
def update_master(promo_id):
    promo = db.session.get(Promo, promo_id)
    if not promo:
        raise NotFound("Master promo tidak ditemukan.")

    if not g.user.is_admin and promo.division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak memiliki akses ke divisi promo ini.")

    payload = request.get_json() or {}
    old_budget_gross = promo.budget_gross
    old_allow_multi = bool(getattr(promo, "allow_multi_entri", False))
    old_max_entri = getattr(promo, "max_entri", 1)

    active_entri_count = (
        db.session.query(func.count(PromoEntri.id))
        .filter(
            PromoEntri.promo_id == promo.id,
            PromoEntri.status.in_(ACTIVE_STATUSES),
        )
        .scalar()
        or 0
    )

    if "nama_promo" in payload:
        promo.nama_promo = payload["nama_promo"].strip() or "-"
    if "jenis_promo" in payload:
        promo.jenis_promo = payload["jenis_promo"]
    if "periode_type" in payload:
        promo.periode_type = payload["periode_type"]
    if "periode_month" in payload:
        promo.periode_month = payload["periode_month"]
    if "periode_start" in payload:
        promo.periode_start = _to_date(payload["periode_start"])
    if "periode_end" in payload:
        promo.periode_end = _to_date(payload["periode_end"])
    if "is_claimable" in payload:
        promo.is_claimable = bool(payload["is_claimable"])
    if "ppn_type" in payload:
        next_ppn_type = resolve_ppn_type_input(
            payload.get("ppn_type"), default=promo.ppn_type or "PPN_KELUARAN"
        )
        validate_ppn_type_for_division(next_ppn_type, promo.division_id)
        promo.ppn_type = next_ppn_type
        promo.is_ppn_included = is_ppn_inclusive_type(promo.ppn_type)
    elif "is_ppn_included" in payload:
        promo.is_ppn_included = bool(payload["is_ppn_included"])
        promo.ppn_type = "PPN_MASUKAN" if promo.is_ppn_included else "PPN_KELUARAN"

    # Preserve historical snapshot promo.ppn_rate; only initialize if missing.
    if promo.ppn_rate is None:
        promo.ppn_rate = float(get_effective_ppn_rate(promo.division_id))

    if "pph_rate_id" in payload:
        pph_id, pph_rate_dec = resolve_pph_choice(
            payload.get("pph_rate_id"),
            fallback_default=True,
            allow_inactive_id=promo.pph_rate_id,
        )
        promo.pph_rate_id = pph_id
        promo.pph_rate = float(pph_rate_dec)

    if "budget_soft" in payload:
        bs = payload["budget_soft"]
        promo.budget_soft = float(quantize_money(bs)) if bs is not None and bs != "" else None

    if "allow_multi_entri" in payload:
        promo.allow_multi_entri = bool(payload["allow_multi_entri"])

    if not bool(promo.allow_multi_entri):
        if active_entri_count > 1:
            raise UnprocessableEntity(
                f"Program ini sudah memiliki {active_entri_count} entri aktif sehingga Multi-Entri tidak dapat dimatikan."
            )
        promo.max_entri = 1
    elif "max_entri" in payload:
        raw_max = payload["max_entri"]
        if raw_max in (None, ""):
            promo.max_entri = None
        else:
            val_max = int(raw_max)
            if val_max < 1:
                raise UnprocessableEntity("Maksimal entri minimal harus 1.")
            if val_max < active_entri_count:
                raise UnprocessableEntity(
                    f"Maksimal entri ({val_max}) tidak boleh lebih kecil dari entri aktif saat ini ({active_entri_count})."
                )
            promo.max_entri = val_max

    ppn_rate_dec = quantize_money(promo.ppn_rate if promo.ppn_rate is not None else 11.0)
    pph_rate_dec = quantize_money(getattr(promo, "pph_rate", 0.0) or 0.0)
    cur_ppn_type = getattr(promo, "ppn_type", None) or (
        "PPN_MASUKAN" if promo.is_ppn_included else "PPN_KELUARAN"
    )
    has_dpp_key = "budget_dpp" in payload
    has_gross_key = "budget_gross" in payload
    bd_val = payload.get("budget_dpp")
    bg_val = payload.get("budget_gross")
    has_pos_dpp = has_dpp_key and bd_val is not None and bd_val != "" and float(bd_val) > 0
    has_pos_gross = has_gross_key and bg_val is not None and bg_val != "" and float(bg_val) > 0
    tax_changed = (
        "is_ppn_included" in payload
        or "ppn_type" in payload
        or "pph_rate_id" in payload
    )
    explicit_lock = (
        bool(payload["is_budget_locked"])
        if ("is_budget_locked" in payload and payload.get("is_budget_locked") is not None)
        else None
    )

    if has_pos_dpp and not has_pos_gross:
        bd = calculate_claim_from_dpp(bd_val, cur_ppn_type, ppn_rate_dec, pph_rate_dec)
        promo.budget_dpp = float(bd.dpp)
        promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
        promo.ppn_amount = float(bd.ppn_included_info)
        promo.pph_amount = float(bd.pph_amount)
        promo.is_budget_locked = True if explicit_lock is None else explicit_lock
    elif has_pos_gross and has_pos_dpp:
        if is_ppn_inclusive_type(cur_ppn_type):
            bd = calculate_tax_breakdown(bg_val, cur_ppn_type, ppn_rate_dec, pph_rate_dec)
            promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
            promo.budget_dpp = float(bd.dpp)
        else:
            bd = calculate_claim_from_dpp(bd_val, cur_ppn_type, ppn_rate_dec, pph_rate_dec)
            promo.budget_dpp = float(bd.dpp)
            promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
        promo.ppn_amount = float(bd.ppn_included_info)
        promo.pph_amount = float(bd.pph_amount)
        promo.is_budget_locked = True if explicit_lock is None else explicit_lock
    elif has_pos_gross:
        bd = calculate_tax_breakdown(bg_val, cur_ppn_type, ppn_rate_dec, pph_rate_dec)
        promo.budget_dpp = float(bd.dpp)
        promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
        promo.ppn_amount = float(bd.ppn_included_info)
        promo.pph_amount = float(bd.pph_amount)
        promo.is_budget_locked = True if explicit_lock is None else explicit_lock
    elif has_gross_key or has_dpp_key:
        promo.budget_gross = None
        promo.budget_dpp = None
        promo.ppn_amount = None
        promo.pph_amount = None
        promo.is_budget_locked = bool(payload.get("is_budget_locked", False))
        if not promo.is_budget_locked:
            sync_auto_promo_budget(promo.id)
    else:
        if explicit_lock is not None:
            promo.is_budget_locked = explicit_lock
        if tax_changed:
            if (
                is_ppn_inclusive_type(cur_ppn_type)
                and promo.budget_gross is not None
                and float(promo.budget_gross) > 0
            ):
                bd = calculate_tax_breakdown(
                    promo.budget_gross, cur_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
                promo.budget_dpp = float(bd.dpp)
                promo.ppn_amount = float(bd.ppn_included_info)
                promo.pph_amount = float(bd.pph_amount)
            elif promo.budget_dpp is not None and float(promo.budget_dpp) > 0:
                bd = calculate_claim_from_dpp(
                    promo.budget_dpp, cur_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo.budget_dpp = float(bd.dpp)
                promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
                promo.ppn_amount = float(bd.ppn_included_info)
                promo.pph_amount = float(bd.pph_amount)
            elif promo.budget_gross is not None and float(promo.budget_gross) > 0:
                bd = calculate_tax_breakdown(
                    promo.budget_gross, cur_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo.budget_gross = float(budget_gross_from_tax_breakdown(bd))
                promo.budget_dpp = float(bd.dpp)
                promo.ppn_amount = float(bd.ppn_included_info)
                promo.pph_amount = float(bd.pph_amount)
        elif explicit_lock is False:
            sync_auto_promo_budget(promo.id)

    sync_promo_visibility([promo.id])
    PromoService.log_audit("promo", promo.id, "UPDATE", g.user.id, promo.division_id)
    if promo.budget_gross != old_budget_gross:
        PromoService.log_audit(
            "promo", promo.id, "UPDATE", g.user.id, promo.division_id,
            field="budget_gross", old_value=old_budget_gross, new_value=promo.budget_gross
        )
    if bool(promo.allow_multi_entri) != old_allow_multi:
        PromoService.log_audit(
            "promo", promo.id, "UPDATE", g.user.id, promo.division_id,
            field="allow_multi_entri", old_value=old_allow_multi, new_value=bool(promo.allow_multi_entri)
        )
    if promo.max_entri != old_max_entri:
        PromoService.log_audit(
            "promo", promo.id, "UPDATE", g.user.id, promo.division_id,
            field="max_entri", old_value=old_max_entri, new_value=promo.max_entri
        )

    promo.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    usage_map = get_budget_usage([promo.id])
    claim_map = get_claim_usage_for_promos([promo.id])
    entri_stats_map = get_promo_entri_stats([promo.id])
    summary = budget_summary(
        promo,
        usage_map.get(promo.id, Decimal("0.00")),
        claim_used=claim_map.get(promo.id, Decimal("0.00")),
    )
    stats = entri_stats_map.get(promo.id, {"entri_count": 0, "entri_active_total": 0.0})

    return jsonify({
        "message": "Master promo berhasil diperbarui.",
        "data": PromoService.serialize_master_promo(promo, summary, stats),
    }), 200


@promo_bp.route("/entri/manual", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_manual_entry():
    payload = request.get_json()
    if not payload:
        raise BadRequest("Payload JSON tidak valid.")

    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib diisi.")

    division_id = uuid.UUID(division_id_str)
    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak punya akses ke divisi ini.")

    nominal = payload.get("nominal")
    if not nominal or float(nominal) <= 0:
        raise UnprocessableEntity("Nominal kwitansi tidak boleh 0.")

    nominal_dec = quantize_money(nominal)
    promo_id_str = payload.get("promo_id")
    if promo_id_str:
        promo_id = uuid.UUID(promo_id_str)
        promo_obj = db.session.get(Promo, promo_id)
        if not promo_obj or promo_obj.division_id != division_id:
            raise NotFound("Master promo tidak ditemukan di divisi ini.")
    else:
        promo_payload = {
            k: v
            for k, v in payload.items()
            if k not in ("budget_gross", "budget_dpp", "ppn_rate", "_force_ppn_rate")
        }
        promo_payload["division_id"] = division_id
        promo_obj, _created = PromoService.get_or_create_auto_promo(
            promo_payload, nominal_dec, g.user.id
        )
        promo_id = promo_obj.id

    submit_now = bool(payload.get("submit_now") or payload.get("status") == "SUBMITTED")
    initial_status = "SUBMITTED" if submit_now else "DRAFT"
    submitted_at = datetime.now(timezone.utc) if submit_now else None

    tax_fields = compute_entri_tax_fields(
        division_id=division_id,
        jenis_promo=promo_obj.jenis_promo,
        nominal_dec=nominal_dec,
        raw_ppn_type=None if promo_obj.jenis_promo == "OFF_INVOICE" else (payload.get("ppn_type") or promo_obj.ppn_type),
        raw_pph_rate_id=payload.get("pph_rate_id") or promo_obj.pph_rate_id,
    )

    # Preserve legacy explicit pph_amount only when caller did not pass pph_rate_id
    if payload.get("pph_rate_id") in (None, "") and "pph_amount" in payload:
        raw_pph = payload.get("pph_amount")
        if raw_pph not in (None, ""):
            pph_amount_val = float(raw_pph)
            if pph_amount_val < 0:
                raise UnprocessableEntity("Nominal PPh tidak boleh negatif.")
            tax_fields["pph_amount"] = pph_amount_val

    dpp_to_validate = estimate_entri_dpp_for_budget(
        promo_obj,
        nominal_dec,
        tax_fields["ppn_type"],
        tax_fields["dpp_amount"],
        Decimal(str(tax_fields["pph_rate"])),
    )
    validate_entri_budget(promo_id, dpp_to_validate)

    new_entri = PromoEntri(
        promo_id=promo_id,
        division_id=division_id,
        outlet_name=payload.get("outlet_name"),
        no_dokumen=payload.get("no_dokumen"),
        tgl_dokumen=_to_date(payload.get("tgl_dokumen")),
        periode_month=payload.get("periode_month"),
        nominal=float(nominal_dec),
        is_ppn_included=tax_fields["is_ppn_included"],
        ppn_type=tax_fields["ppn_type"],
        ppn_rate=tax_fields["ppn_rate"],
        dpp_amount=tax_fields["dpp_amount"],
        ppn_amount=tax_fields["ppn_amount"],
        kriteria=payload.get("kriteria", "UMUM"),
        source="MANUAL",
        status=initial_status,
        submitted_at=submitted_at,
        pph_rate_id=tax_fields["pph_rate_id"],
        pph_rate=tax_fields["pph_rate"],
        pph_amount=tax_fields["pph_amount"],
        created_by=g.user.id,
        provenance={"source": "HUMAN", "note": "Input manual tanpa scan"},
    )

    db.session.add(new_entri)
    db.session.flush()
    sync_auto_promo_budget(promo_id)
    sync_promo_visibility([promo_id])
    PromoService.log_audit(
        "promo_entri", new_entri.id, "CREATE", g.user.id, division_id
    )
    if payload.get("confirm_existing_promo"):
        PromoService.log_audit(
            "promo_entri",
            new_entri.id,
            "CONFIRM_MULTI_ENTRI",
            g.user.id,
            division_id,
            new_value=str(promo_id),
        )
    if submit_now:
        PromoService.log_audit(
            "promo_entri", new_entri.id, "SUBMIT", g.user.id, division_id
        )
    db.session.commit()

    return jsonify(
        {
            "message": "Entri manual berhasil diajukan." if submit_now else "Entri manual berhasil disimpan sebagai draf.",
            "data": {"entri_id": str(new_entri.id), "promo_id": str(promo_id), "status": initial_status},
        }
    ), 201


@promo_bp.route("/entri/<uuid:entri_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def update_entri(entri_id):
    entri = _get_entri(entri_id)
    if entri.created_by != g.user.id and not g.user.is_admin:
        raise Forbidden("Hanya pembuat entri atau admin yang dapat mengubah entri ini.")

    if entri.status not in ["DRAFT", "REJECTED"]:
        raise BadRequest(f"Entri berstatus {entri.status} tidak dapat diubah.")

    payload = request.get_json() or {}

    if "nominal" in payload:
        nom = payload["nominal"]
        if nom is not None and float(nom) > 0:
            entri.nominal = float(nom)
        else:
            raise UnprocessableEntity("Nominal harus lebih dari 0.")

    if "outlet_name" in payload:
        entri.outlet_name = payload["outlet_name"]
    if "no_dokumen" in payload:
        entri.no_dokumen = payload["no_dokumen"]
    if "tgl_dokumen" in payload:
        entri.tgl_dokumen = _to_date(payload["tgl_dokumen"]) if payload["tgl_dokumen"] else None
    if "periode_month" in payload:
        entri.periode_month = payload["periode_month"]
    if "kriteria" in payload:
        entri.kriteria = payload["kriteria"]

    promo_obj = db.session.get(Promo, entri.promo_id)
    jenis_promo = promo_obj.jenis_promo if promo_obj else "OFF_INVOICE"

    raw_ppn_type = payload.get("ppn_type") if "ppn_type" in payload else entri.ppn_type
    raw_pph_rate_id = (
        payload.get("pph_rate_id")
        if "pph_rate_id" in payload
        else entri.pph_rate_id
    )
    tax_fields = compute_entri_tax_fields(
        division_id=entri.division_id,
        jenis_promo=jenis_promo,
        nominal_dec=quantize_money(entri.nominal),
        raw_ppn_type=None if jenis_promo == "OFF_INVOICE" else raw_ppn_type,
        raw_pph_rate_id=raw_pph_rate_id,
        ppn_rate_override=Decimal(str(entri.ppn_rate)) if entri.ppn_rate is not None else None,
        allow_inactive_pph_id=entri.pph_rate_id,
    )
    entri.ppn_type = tax_fields["ppn_type"]
    entri.is_ppn_included = tax_fields["is_ppn_included"]
    entri.ppn_rate = tax_fields["ppn_rate"]
    entri.dpp_amount = tax_fields["dpp_amount"]
    entri.ppn_amount = tax_fields["ppn_amount"]
    entri.pph_rate_id = tax_fields["pph_rate_id"]
    entri.pph_rate = tax_fields["pph_rate"]
    entri.pph_amount = tax_fields["pph_amount"]

    if "pph_rate_id" not in payload and "pph_amount" in payload:
        raw_pph = payload.get("pph_amount")
        if raw_pph not in (None, ""):
            val_pph = float(raw_pph)
            if val_pph < 0:
                raise UnprocessableEntity("Nominal PPh tidak boleh negatif.")
            entri.pph_amount = val_pph

    submit_now = bool(payload.get("submit_now") or payload.get("status") == "SUBMITTED")

    dpp_to_validate = estimate_entri_dpp_for_budget(
        promo_obj,
        quantize_money(entri.nominal),
        entri.ppn_type,
        entri.dpp_amount,
        Decimal(str(entri.pph_rate)) if entri.pph_rate is not None else None,
    )
    validate_entri_budget(
        entri.promo_id,
        dpp_to_validate,
        exclude_entri_id=entri.id,
    )
    if submit_now:
        entri.status = "SUBMITTED"
        entri.submitted_at = datetime.now(timezone.utc)
        PromoService.log_audit("promo_entri", entri.id, "SUBMIT", g.user.id, entri.division_id)
    else:
        PromoService.log_audit("promo_entri", entri.id, "UPDATE", g.user.id, entri.division_id)

    db.session.flush()
    sync_auto_promo_budget(entri.promo_id)
    sync_promo_visibility([entri.promo_id])
    entri.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    return jsonify({
        "message": "Entri berhasil diajukan ulang." if submit_now else "Entri berhasil diperbarui.",
        "data": {"id": str(entri.id), "status": entri.status}
    }), 200


@promo_bp.route("/entri/<uuid:entri_id>/submit", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_entri(entri_id):
    entri = _get_entri(entri_id)

    if entri.status not in ["DRAFT", "REJECTED"]:
        raise BadRequest(f"Entri tidak bisa disubmit dari status {entri.status}.")

    if entri.pph_amount is None:
        entri.pph_amount = 0.0

    promo_obj = db.session.get(Promo, entri.promo_id)
    dpp_to_validate = estimate_entri_dpp_for_budget(
        promo_obj,
        quantize_money(entri.nominal),
        entri.ppn_type,
        entri.dpp_amount,
        Decimal(str(entri.pph_rate)) if entri.pph_rate is not None else None,
    )
    validate_entri_budget(
        entri.promo_id,
        dpp_to_validate,
        exclude_entri_id=entri.id,
    )

    entri.status = "SUBMITTED"
    entri.submitted_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)
    db.session.flush()
    sync_auto_promo_budget(entri.promo_id)
    sync_promo_visibility([entri.promo_id])
    PromoService.log_audit(
        "promo_entri", entri.id, "SUBMIT", g.user.id, entri.division_id
    )

    db.session.commit()
    return jsonify({"message": "Entri berhasil disubmit ke validator."}), 200


@promo_bp.route("/entri/<uuid:entri_id>/approve", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def approve_entri(entri_id):
    entri = _get_entri(entri_id)

    if entri.status != "SUBMITTED":
        raise BadRequest(
            f"Hanya entri SUBMITTED yang bisa disetujui (status: {entri.status})."
        )

    if entri.created_by == g.user.id and not g.user.is_admin:
        return jsonify(
            {
                "error": {
                    "code": "ENTRY_SELF_APPROVAL",
                    "message": "Maker-checker: tidak boleh menyetujui entri sendiri.",
                }
            }
        ), 403

    payload = request.get_json(silent=True) or {}
    promo_master = db.session.get(Promo, entri.promo_id)
    jenis_promo = promo_master.jenis_promo if promo_master else "OFF_INVOICE"

    old_ppn_type = entri.ppn_type
    old_pph_rate_id = entri.pph_rate_id
    raw_ppn_type = payload.get("ppn_type") if "ppn_type" in payload else entri.ppn_type

    if jenis_promo == "OFF_INVOICE" and not raw_ppn_type:
        return jsonify(
            {
                "error": {
                    "code": "PPN_TYPE_REQUIRED",
                    "message": "Jenis PPN wajib dipilih oleh Admin sebelum menyetujui pengajuan OFF_INVOICE.",
                }
            }
        ), 422

    target_ppn_type = resolve_ppn_type_input(
        raw_ppn_type,
        default=(promo_master.ppn_type if promo_master and promo_master.ppn_type else "PPN_KELUARAN"),
    )
    validate_ppn_type_for_division(target_ppn_type, entri.division_id)

    if "pph_rate_id" in payload:
        pph_id, pph_rate_dec = resolve_pph_choice(
            payload.get("pph_rate_id"),
            fallback_default=True,
            allow_inactive_id=entri.pph_rate_id,
        )
    else:
        pph_id, pph_rate_dec = resolve_pph_choice(
            entri.pph_rate_id,
            fallback_default=True,
            allow_inactive_id=entri.pph_rate_id,
        )

    ppn_rate_dec = (
        quantize_money(entri.ppn_rate)
        if entri.ppn_rate is not None
        else get_effective_ppn_rate(entri.division_id)
    )
    bd = calculate_tax_breakdown(entri.nominal, target_ppn_type, ppn_rate_dec, pph_rate_dec)

    entri.ppn_type = target_ppn_type
    entri.is_ppn_included = is_ppn_inclusive_type(target_ppn_type)
    entri.ppn_rate = float(ppn_rate_dec)
    entri.dpp_amount = float(bd.dpp)
    entri.ppn_amount = float(bd.ppn_included_info)
    entri.pph_rate_id = pph_id
    entri.pph_rate = float(pph_rate_dec)
    entri.pph_amount = float(bd.pph_amount)

    if promo_master and getattr(promo_master, "is_budget_locked", False):
        validate_entri_budget(
            entri.promo_id,
            quantize_money(entri.dpp_amount),
            exclude_entri_id=entri.id,
        )

    entri.status = "APPROVED"
    entri.approved_by = g.user.id
    entri.approved_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)

    if promo_master:
        was_newly_formed = promo_master.status == "DRAFT" and not getattr(promo_master, "is_budget_locked", False)
        is_kwitansi_auto_promo = (
            not getattr(promo_master, "is_budget_locked", False)
            and bool((entri.provenance or {}).get("auto_created_promo"))
            and (
                db.session.query(PromoEntri.id)
                .filter(
                    PromoEntri.promo_id == promo_master.id,
                    PromoEntri.status == "APPROVED",
                    PromoEntri.id != entri.id,
                )
                .first()
                is None
            )
        )
        tax_synced = False
        if getattr(promo_master, "ppn_type", None) is None or was_newly_formed or is_kwitansi_auto_promo:
            promo_master.ppn_type = target_ppn_type
            promo_master.is_ppn_included = is_ppn_inclusive_type(target_ppn_type)
            promo_master.ppn_rate = float(ppn_rate_dec)
            promo_master.pph_rate_id = pph_id
            promo_master.pph_rate = float(pph_rate_dec)
            tax_synced = True
        if promo_master.status == "DRAFT":
            promo_master.status = "APPROVED"
        db.session.flush()
        if getattr(promo_master, "is_budget_locked", False) and tax_synced:
            if (
                is_ppn_inclusive_type(target_ppn_type)
                and promo_master.budget_gross is not None
                and float(promo_master.budget_gross) > 0
            ):
                p_bd = calculate_tax_breakdown(
                    promo_master.budget_gross, target_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo_master.budget_dpp = float(p_bd.dpp)
                promo_master.budget_gross = float(budget_gross_from_tax_breakdown(p_bd))
                promo_master.ppn_amount = float(p_bd.ppn_included_info)
                promo_master.pph_amount = float(p_bd.pph_amount)
            elif promo_master.budget_dpp is not None and float(promo_master.budget_dpp) > 0:
                p_bd = calculate_claim_from_dpp(
                    promo_master.budget_dpp, target_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo_master.budget_gross = float(
                    budget_gross_from_tax_breakdown(p_bd)
                )
                promo_master.ppn_amount = float(p_bd.ppn_included_info)
                promo_master.pph_amount = float(p_bd.pph_amount)
            elif promo_master.budget_gross is not None and float(promo_master.budget_gross) > 0:
                p_bd = calculate_tax_breakdown(
                    promo_master.budget_gross, target_ppn_type, ppn_rate_dec, pph_rate_dec
                )
                promo_master.budget_dpp = float(p_bd.dpp)
                promo_master.budget_gross = float(budget_gross_from_tax_breakdown(p_bd))
                promo_master.ppn_amount = float(p_bd.ppn_included_info)
                promo_master.pph_amount = float(p_bd.pph_amount)
        sync_auto_promo_budget(promo_master.id)
        sync_promo_visibility([promo_master.id])

    if old_ppn_type != target_ppn_type:
        PromoService.log_audit(
            "promo_entri",
            entri.id,
            "TAX_CURATE",
            g.user.id,
            entri.division_id,
            field="ppn_type",
            old_value=old_ppn_type,
            new_value=target_ppn_type,
        )
    if old_pph_rate_id != pph_id:
        PromoService.log_audit(
            "promo_entri",
            entri.id,
            "TAX_CURATE",
            g.user.id,
            entri.division_id,
            field="pph_rate_id",
            old_value=old_pph_rate_id,
            new_value=pph_id,
        )

    PromoService.log_audit(
        "promo_entri", entri.id, "APPROVE", g.user.id, entri.division_id
    )

    db.session.commit()
    return jsonify({"message": "Entri disetujui dan berstatus final."}), 200


@promo_bp.route("/entri/<uuid:entri_id>/reject", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def reject_entri(entri_id):
    data = request.get_json() or {}
    reason = data.get("reason")
    if not reason:
        raise BadRequest("Alasan penolakan (reason) wajib diisi.")

    entri = _get_entri(entri_id)

    if entri.status != "SUBMITTED":
        raise BadRequest(
            f"Hanya entri SUBMITTED yang bisa ditolak (status: {entri.status})."
        )

    entri.status = "REJECTED"
    entri.reject_reason = reason
    entri.is_hidden = False
    entri.hidden_reason = None
    entri.updated_at = datetime.now(timezone.utc)
    db.session.flush()
    sync_auto_promo_budget(entri.promo_id)
    sync_promo_visibility([entri.promo_id])
    PromoService.log_audit(
        "promo_entri",
        entri.id,
        "REJECT",
        g.user.id,
        entri.division_id,
        new_value=reason,
    )

    db.session.commit()
    return jsonify({"message": f"Entri ditolak. Alasan: {reason}"}), 200


@promo_bp.route("/entri", methods=["GET"])
@require_auth
@require_permission("promo.read")
def list_entri():
    division_id_str = request.args.get("division_id")
    status_filter = request.args.get("status")
    source_filter = request.args.get("source")
    for_assign = request.args.get("for_assign", "").strip().lower() == "true"
    keyword = (request.args.get("q") or "").strip()
    page = max(int(request.args.get("page", 1)), 1)
    size = min(max(int(request.args.get("size", 25)), 1), 100)

    user_divisions = [m.division_id for m in g.user.division_memberships]
    division_filter = uuid.UUID(division_id_str) if division_id_str else None

    def scope(query):
        if g.user.is_admin:
            if division_filter:
                return query.filter(PromoEntri.division_id == division_filter)
            return query

        if division_filter:
            if division_filter not in user_divisions:
                raise Forbidden("Anda tidak punya akses ke divisi ini.")
            q = query.filter(PromoEntri.division_id == division_filter)
        else:
            active_div = g.user.last_division_id or (user_divisions[0] if user_divisions else None)
            if active_div and active_div in user_divisions:
                q = query.filter(PromoEntri.division_id == active_div)
            else:
                q = query.filter(PromoEntri.division_id.in_(user_divisions))

        # Maker-checker privacy: Non-admin only sees their own DRAFT entries;
        # submitted, approved, and rejected entries remain visible to the entire division
        return q.filter(
            or_(
                PromoEntri.status != "DRAFT",
                PromoEntri.created_by == g.user.id
            )
        )

    def with_keyword(query):
        if not keyword:
            return query
        like = f"%{keyword}%"
        return query.filter(
            Promo.kode_promo.ilike(like)
            | Promo.nama_promo.ilike(like)
            | PromoEntri.outlet_name.ilike(like)
            | PromoEntri.no_dokumen.ilike(like)
        )

    base = db.session.query(PromoEntri, Promo).join(
        Promo, PromoEntri.promo_id == Promo.id
    )
    base = with_keyword(scope(base))
    if for_assign:
        base = base.filter(
            PromoEntri.status == "APPROVED",
            PromoEntri.is_hidden.is_(False),
        )
    elif status_filter == "HIDDEN":
        base = base.filter(PromoEntri.is_hidden.is_(True))
    elif status_filter:
        base = base.filter(PromoEntri.status == status_filter)
        if not keyword:
            base = base.filter(PromoEntri.is_hidden.is_(False))
    elif not keyword:
        base = base.filter(PromoEntri.is_hidden.is_(False))

    if source_filter:
        base = base.filter(PromoEntri.source == source_filter)

    total = base.count()
    rows = (
        base.order_by(PromoEntri.created_at.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    count_query = with_keyword(
        scope(
            db.session.query(PromoEntri.status, func.count(PromoEntri.id)).join(
                Promo, PromoEntri.promo_id == Promo.id
            )
        )
    )
    if not keyword:
        count_query = count_query.filter(PromoEntri.is_hidden.is_(False))
    counts = {status: count for status, count in count_query.group_by(PromoEntri.status).all()}
    hidden_count = (
        with_keyword(
            scope(
                db.session.query(func.count(PromoEntri.id)).join(
                    Promo, PromoEntri.promo_id == Promo.id
                )
            )
        )
        .filter(PromoEntri.is_hidden.is_(True))
        .scalar()
        or 0
    )
    counts["HIDDEN"] = hidden_count

    division_labels = {d.id: d.label for d in db.session.query(Division).all()}
    user_labels = {
        u.id: (u.full_name or u.username)
        for u in db.session.query(AppUser).all()
    }

    entri_ids = [entri.id for entri, _ in rows]
    breakdown = get_entri_usage_breakdown(entri_ids) if entri_ids else {}
    pph_map = {r.id: r.name for r in db.session.query(PphRate).all()}

    data = []
    for entri, master in rows:
        if master.periode_month:
            periode = master.periode_month
        elif master.periode_start and master.periode_end:
            periode = f"{master.periode_start} s/d {master.periode_end}"
        else:
            periode = None

        nom_dec = quantize_money(Decimal(str(entri.nominal or 0)))
        info = breakdown.get(
            entri.id,
            {
                "realized": Decimal("0.00"),
                "direct_claimed": Decimal("0.00"),
                "claimed_total": Decimal("0.00"),
                "total_used": Decimal("0.00"),
            },
        )
        realized_dec = info["realized"]
        direct_claimed_dec = info["direct_claimed"]
        claimed_dec = info["claimed_total"]
        outstanding_dec = max(
            Decimal("0.00"),
            quantize_money(nom_dec - info["total_used"]),
        )
        if for_assign and outstanding_dec <= BUDGET_TOLERANCE:
            continue

        data.append(
            {
                "id": str(entri.id),
                "promo_id": str(master.id),
                "kode_promo": master.kode_promo,
                "nama_promo": master.nama_promo,
                "jenis_promo": master.jenis_promo,
                "periode": periode,
                "divisi": division_labels.get(entri.division_id),
                "outlet_name": entri.outlet_name,
                "no_dokumen": entri.no_dokumen,
                "tgl_dokumen": (
                    entri.tgl_dokumen.isoformat() if entri.tgl_dokumen else None
                ),
                "nominal": float(entri.nominal),
                "realized_amount": float(realized_dec),
                "direct_claimed_amount": float(direct_claimed_dec),
                "claimed_amount": float(claimed_dec),
                "outstanding_amount": float(outstanding_dec),
                "is_ppn_included": entri.is_ppn_included,
                "ppn_type": getattr(entri, "ppn_type", None),
                "ppn_rate": float(entri.ppn_rate) if getattr(entri, "ppn_rate", None) is not None else float(master.ppn_rate or 11.0),
                "dpp_amount": float(entri.dpp_amount) if getattr(entri, "dpp_amount", None) is not None else None,
                "ppn_amount": float(entri.ppn_amount) if getattr(entri, "ppn_amount", None) is not None else None,
                "pph_rate_id": str(entri.pph_rate_id) if getattr(entri, "pph_rate_id", None) else None,
                "pph_rate": float(entri.pph_rate) if entri.pph_rate is not None else None,
                "pph_amount": float(entri.pph_amount) if entri.pph_amount is not None else None,
                "pph_name": pph_map.get(entri.pph_rate_id) if getattr(entri, "pph_rate_id", None) else None,
                "status": entri.status,
                "is_realized": realized_dec > Decimal("0.00"),
                "is_hidden": bool(entri.is_hidden),
                "hidden_reason": entri.hidden_reason,
                "visibility_status": visibility_status_for(entri.status, bool(entri.is_hidden)),
                "source": entri.source,
                "created_at": entri.created_at.isoformat(),
                "created_by": user_labels.get(entri.created_by),
                "reject_reason": entri.reject_reason,
            }
        )

    return jsonify(
        {
            "data": data,
            "meta": {
                "page": page,
                "size": size,
                "total": total,
                "counts": counts,
            },
        }
    ), 200


@promo_bp.route("/entri/<uuid:entri_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_entri_detail(entri_id):
    entri = _get_entri(entri_id)
    master = db.session.get(Promo, entri.promo_id)

    if master.periode_month:
        periode = master.periode_month
    elif master.periode_start and master.periode_end:
        periode = f"{master.periode_start} s/d {master.periode_end}"
    else:
        periode = None

    document = None
    if entri.document_id:
        doc = db.session.get(Document, entri.document_id)
        if doc is not None:
            document = {
                "id": str(doc.id),
                "original_name": doc.original_name,
                "mime_detected": doc.mime_detected,
                "size_bytes": doc.size_bytes,
                "page_count": doc.page_count,
            }

    actor_labels = {
        u.id: (u.full_name or u.username) for u in db.session.query(AppUser).all()
    }

    audits = (
        db.session.query(PromoAudit)
        .filter(PromoAudit.entity == "promo_entri", PromoAudit.entity_id == entri.id)
        .order_by(PromoAudit.ts.asc())
        .all()
    )
    audit_trail = [
        {
            "ts": row.ts.isoformat(),
            "action": row.action,
            "field": row.field,
            "old_value": row.old_value,
            "new_value": row.new_value,
            "actor": actor_labels.get(row.actor_id),
        }
        for row in audits
    ]

    breakdown = get_entri_usage_breakdown([entri.id])
    info = breakdown.get(
        entri.id,
        {
            "realized": Decimal("0.00"),
            "direct_claimed": Decimal("0.00"),
            "claimed_total": Decimal("0.00"),
            "total_used": Decimal("0.00"),
        },
    )
    nom_dec = quantize_money(Decimal(str(entri.nominal or 0)))
    outstanding_dec = max(Decimal("0.00"), quantize_money(nom_dec - info["total_used"]))

    realisasi_rows = (
        db.session.query(RealisasiBaris, Realisasi)
        .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
        .filter(
            RealisasiBaris.promo_entri_id == entri.id,
            Realisasi.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Realisasi.created_at.desc())
        .all()
    )
    realisasi_links = [
        {
            "id": str(real.id),
            "baris_id": str(baris.id),
            "periode_month": real.periode_month,
            "no_nd": real.no_nd,
            "status": real.status,
            "nominal": float(baris.nilai_realisasi or 0),
        }
        for baris, real in realisasi_rows
    ]

    direct_claim_rows = (
        db.session.query(ClaimAlokasi, Claim)
        .join(Claim, ClaimAlokasi.claim_id == Claim.id)
        .filter(
            ClaimAlokasi.promo_entri_id == entri.id,
            Claim.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Claim.created_at.desc())
        .all()
    )
    via_real_claim_rows = (
        db.session.query(ClaimAlokasi, Claim)
        .join(Claim, ClaimAlokasi.claim_id == Claim.id)
        .join(RealisasiBaris, ClaimAlokasi.realisasi_baris_id == RealisasiBaris.id)
        .filter(
            RealisasiBaris.promo_entri_id == entri.id,
            Claim.status.in_(ACTIVE_STATUSES),
        )
        .order_by(Claim.created_at.desc())
        .all()
    )
    claim_links = [
        {
            "id": str(claim.id),
            "alokasi_id": str(alok.id),
            "no_claim": claim.no_claim,
            "periode_claim": claim.tgl_claim.isoformat()[:7] if claim.tgl_claim else None,
            "status": claim.status,
            "nominal": float(alok.nominal or 0),
            "source": "DIRECT",
        }
        for alok, claim in direct_claim_rows
    ] + [
        {
            "id": str(claim.id),
            "alokasi_id": str(alok.id),
            "no_claim": claim.no_claim,
            "periode_claim": claim.tgl_claim.isoformat()[:7] if claim.tgl_claim else None,
            "status": claim.status,
            "nominal": float(alok.nominal or 0),
            "source": "REALISASI",
        }
        for alok, claim in via_real_claim_rows
    ]

    pph_item = db.session.get(PphRate, entri.pph_rate_id) if getattr(entri, "pph_rate_id", None) else None

    return jsonify(
        {
            "data": {
                "id": str(entri.id),
                "kode_promo": master.kode_promo,
                "nama_promo": master.nama_promo,
                "jenis_promo": master.jenis_promo,
                "periode": periode,
                "outlet_name": entri.outlet_name,
                "no_dokumen": entri.no_dokumen,
                "tgl_dokumen": entri.tgl_dokumen.isoformat() if entri.tgl_dokumen else None,
                "nominal": float(entri.nominal),
                "realized_amount": float(info["realized"]),
                "direct_claimed_amount": float(info["direct_claimed"]),
                "claimed_amount": float(info["claimed_total"]),
                "outstanding_amount": float(outstanding_dec),
                "ppn_type": getattr(entri, "ppn_type", None),
                "ppn_rate": float(entri.ppn_rate) if getattr(entri, "ppn_rate", None) is not None else float(master.ppn_rate or 11.0),
                "dpp_amount": float(entri.dpp_amount) if getattr(entri, "dpp_amount", None) is not None else None,
                "ppn_amount": float(entri.ppn_amount) if getattr(entri, "ppn_amount", None) is not None else None,
                "pph_rate_id": str(entri.pph_rate_id) if getattr(entri, "pph_rate_id", None) else None,
                "pph_rate": float(entri.pph_rate) if entri.pph_rate is not None else None,
                "pph_amount": float(entri.pph_amount) if entri.pph_amount is not None else None,
                "pph_name": pph_item.name if pph_item else None,
                "is_ppn_included": entri.is_ppn_included,
                "kriteria": entri.kriteria,
                "status": entri.status,
                "is_hidden": bool(entri.is_hidden),
                "hidden_reason": entri.hidden_reason,
                "visibility_status": visibility_status_for(entri.status, bool(entri.is_hidden)),
                "source": entri.source,
                "confidence_min": (
                    float(entri.confidence_min) if entri.confidence_min is not None else None
                ),
                "provenance": entri.provenance or {},
                "created_at": entri.created_at.isoformat(),
                "created_by": actor_labels.get(entri.created_by),
                "created_by_id": str(entri.created_by) if entri.created_by else None,
                "submitted_at": (
                    entri.submitted_at.isoformat() if entri.submitted_at else None
                ),
                "approved_at": entri.approved_at.isoformat() if entri.approved_at else None,
                "approved_by": actor_labels.get(entri.approved_by),
                "reject_reason": entri.reject_reason,
                "document": document,
                "audit_trail": audit_trail,
                "realisasi_links": realisasi_links,
                "claim_links": claim_links,
            }
        }
    ), 200


@promo_bp.route("/documents/<uuid:document_id>/preview", methods=["GET"])
@require_auth
@require_permission("promo.read")
def document_preview(document_id):
    document = db.session.get(Document, document_id)
    if not document:
        raise NotFound("Dokumen tidak ditemukan.")
    if not g.user.is_admin and document.division_id != g.user.last_division_id:
        raise Forbidden("Dokumen ini milik divisi lain.")

    try:
        image = render_preview_png(document.storage_path, document.mime_detected)
    except Exception:
        # A missing file and a corrupt render both land here; log which one so the
        # 404 is not the only evidence.
        logger.warning(
            "document preview failed for %s (%s)", document.id, document.storage_path, exc_info=True
        )
        raise NotFound("Pratinjau dokumen tidak tersedia.")

    return send_file(io.BytesIO(image), mimetype="image/png", max_age=3600)


@promo_bp.route("/export.xlsx", methods=["GET"])
@require_auth
@require_permission("promo.export")
def export_promo_excel():

    division_id_str = request.args.get("division_id")
    status_filter = request.args.get("status")

    query = db.session.query(PromoEntri, Promo).join(
        Promo, PromoEntri.promo_id == Promo.id
    )

    user_divisions = [m.division_id for m in g.user.division_memberships]
    division_filter = uuid.UUID(division_id_str) if division_id_str else None

    if g.user.is_admin:
        if division_filter:
            query = query.filter(PromoEntri.division_id == division_filter)
    elif division_filter:
        if division_filter not in user_divisions:
            raise Forbidden("Anda tidak punya akses ke divisi ini.")
        query = query.filter(PromoEntri.division_id == division_filter)
    else:
        active_div = g.user.last_division_id or (user_divisions[0] if user_divisions else None)
        if active_div and active_div in user_divisions:
            query = query.filter(PromoEntri.division_id == active_div)
        else:
            query = query.filter(PromoEntri.division_id.in_(user_divisions))

    if status_filter == "HIDDEN":
        query = query.filter(PromoEntri.is_hidden.is_(True))
    elif status_filter:
        query = query.filter(PromoEntri.status == status_filter)

    results = query.order_by(PromoEntri.created_at.desc()).all()
    breakdown = get_entri_usage_breakdown([e.id for e, _ in results]) if results else {}

    division_labels = {d.id: d.label for d in db.session.query(Division).all()}

    wb = Workbook()
    ws = wb.active
    ws.title = "Data Promo"

    headers = [
        "Tanggal Input",
        "Divisi",
        "Jenis Promo",
        "Kode Promo",
        "Nama Promo",
        "Periode",
        "Nama Outlet",
        "No Kwitansi/Dokumen",
        "Tanggal Kwitansi",
        "Kriteria",
        "Nominal (Gross)",
        "PPN Terhitung",
        "PPH Amount",
        "Nominal (DPP)",
        "Terpakai (Realisasi/Claim)",
        "Sisa (Outstanding)",
        "Status",
        "Sumber Entri",
    ]

    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="4F81BD", end_color="4F81BD", fill_type="solid"
    )
    for col_num, cell in enumerate(ws[1], 1):
        cell.font = header_font
        cell.fill = header_fill
        ws.column_dimensions[cell.column_letter].width = 18

    for entri, master in results:
        gross = float(entri.nominal)
        ppn_rate = float(getattr(entri, "ppn_rate", None) or master.ppn_rate or 11)
        if getattr(entri, "dpp_amount", None) is not None and getattr(entri, "ppn_amount", None) is not None:
            dpp = float(entri.dpp_amount)
            ppn = float(entri.ppn_amount)
        else:
            dpp = float(calculate_dpp(gross, bool(entri.is_ppn_included), ppn_rate))
            ppn = (
                round(gross - dpp, 2)
                if entri.is_ppn_included
                else round(gross * ppn_rate / 100, 2)
            )
        info = breakdown.get(
            entri.id,
            {"total_used": Decimal("0.00")},
        )
        used_val = float(info["total_used"])
        outstanding_val = float(
            max(Decimal("0.00"), quantize_money(Decimal(str(entri.nominal or 0)) - info["total_used"]))
        )

        if master.periode_month:
            periode = master.periode_month
        elif master.periode_start and master.periode_end:
            periode = f"{master.periode_start} s/d {master.periode_end}"
        else:
            periode = "-"

        row = [
            entri.created_at.strftime("%Y-%m-%d %H:%M") if entri.created_at else "",
            division_labels.get(entri.division_id, str(entri.division_id)[:8]),
            master.jenis_promo,
            master.kode_promo,
            master.nama_promo,
            periode,
            entri.outlet_name or "-",
            entri.no_dokumen or "-",
            entri.tgl_dokumen.strftime("%Y-%m-%d") if entri.tgl_dokumen else "-",
            entri.kriteria or "-",
            gross,
            ppn,
            float(entri.pph_amount) if entri.pph_amount is not None else "",
            dpp,
            used_val,
            outstanding_val,
            entri.status,
            entri.source,
        ]
        ws.append(row)

    for row in ws.iter_rows(min_row=2, min_col=11, max_col=16):
        for cell in row:
            cell.number_format = "#,##0.00"

    ws.freeze_panes = "A2"

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)

    filename = f"Export_Promo_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    return send_file(
        out,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename,
    )
