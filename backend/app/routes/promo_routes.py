import uuid

from flask import Blueprint, g, jsonify, request
from werkzeug.exceptions import BadRequest, UnprocessableEntity

from app import db
from app.models.promo import Promo, PromoEntri
from app.services.promo_service import PromoService
from app.utils.security import require_auth, require_permission

promo_bp = Blueprint("promo", __name__, url_prefix="/api/promo")


@promo_bp.route("/master", methods=["GET"])
def search_master():
    division_id_str = request.args.get("division_id")
    if not division_id_str:
        raise BadRequest("Parameter division_id wajib diisi.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    query = request.args.get("q", "")
    jenis = request.args.get("jenis", "")

    results = PromoService.search_master(division_id, query, jenis)

    data = [
        {
            "id": str(p.id),
            "kode_promo": p.kode_promo,
            "nama_promo": p.nama_promo,
            "jenis_promo": p.jenis_promo,
            "periode_type": p.periode_type,
            "budget_dpp": float(p.budget_dpp) if p.budget_dpp else None,
        }
        for p in results
    ]

    return jsonify({"data": data}), 200


@promo_bp.route("/entri/manual", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_manual_entry():
    payload = request.get_json()
    if not payload:
        raise BadRequest("Payload JSON tidak valid.")

    user_id = g.user.id
    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib diisi.")

    division_id = uuid.UUID(division_id_str)

    # 1. find master promo
    promo_id_str = payload.get("promo_id")
    if promo_id_str:
        promo_id = uuid.UUID(promo_id_str)
    else:
        new_promo = PromoService.create_master_promo(payload, user_id)
        promo_id = new_promo.id

    # 2. record Entri Promo
    nominal = payload.get("nominal")
    if not nominal or float(nominal) <= 0:
        raise UnprocessableEntity("Nominal kwitansi tidak boleh 0.")

    new_entri = PromoEntri(
        promo_id=promo_id,
        division_id=division_id,
        outlet_name=payload.get("outlet_name"),
        no_dokumen=payload.get("no_dokumen"),
        tgl_dokumen=payload.get("tgl_dokumen"),
        periode_month=payload.get("periode_month"),
        nominal=nominal,
        is_ppn_included=payload.get("is_ppn_included", True),
        kriteria=payload.get("kriteria", "UMUM"),
        source="MANUAL",
        status=payload.get("status", "DRAFT"),  # DRAFT atau SUBMITTED
        created_by=user_id,
        provenance={"source": "HUMAN", "note": "Input manual tanpa scan"},
    )

    db.session.add(new_entri)
    db.session.commit()

    return jsonify(
        {
            "message": "Entri manual berhasil disimpan.",
            "data": {"entri_id": str(new_entri.id), "promo_id": str(promo_id)},
        }
    ), 201
