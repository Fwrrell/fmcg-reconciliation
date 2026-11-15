import io
import uuid
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from werkzeug.exceptions import BadRequest, Forbidden, NotFound, UnprocessableEntity

from app import db
from app.models.promo import Promo, PromoEntri
from app.services.promo_service import PromoService
from app.utils.security import require_auth, require_permission

promo_bp = Blueprint("promo", __name__, url_prefix="/api/promo")


def _get_entri(entri_id):
    entri = db.session.get(PromoEntri, entri_id)
    if not entri:
        raise NotFound("Entri tidak ditemukan.")
    if not g.user.is_admin and entri.division_id != g.user.last_division_id:
        raise Forbidden("Entri ini milik divisi lain.")
    return entri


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

    division_id_str = payload.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib diisi.")

    division_id = uuid.UUID(division_id_str)
    if not g.user.is_admin and division_id != g.user.last_division_id:
        raise Forbidden("Anda tidak punya akses ke divisi ini.")

    promo_id_str = payload.get("promo_id")
    if promo_id_str:
        promo_id = uuid.UUID(promo_id_str)
    else:
        new_promo = PromoService.get_or_create_promo(payload, g.user.id)
        promo_id = new_promo.id
        PromoService.log_audit("promo", new_promo.id, "CREATE", g.user.id, division_id)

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
        status=payload.get("status", "DRAFT"),
        created_by=g.user.id,
        provenance={"source": "HUMAN", "note": "Input manual tanpa scan"},
    )

    db.session.add(new_entri)
    db.session.flush()
    PromoService.log_audit(
        "promo_entri", new_entri.id, "CREATE", g.user.id, division_id
    )
    db.session.commit()

    return jsonify(
        {
            "message": "Entri manual berhasil disimpan.",
            "data": {"entri_id": str(new_entri.id), "promo_id": str(promo_id)},
        }
    ), 201


@promo_bp.route("/entri/<uuid:entri_id>/submit", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_entri(entri_id):
    entri = _get_entri(entri_id)

    if entri.status not in ["DRAFT", "REJECTED"]:
        raise BadRequest(f"Entri tidak bisa disubmit dari status {entri.status}.")

    entri.status = "SUBMITTED"
    entri.submitted_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)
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

    entri.status = "APPROVED"
    entri.approved_by = g.user.id
    entri.approved_at = datetime.now(timezone.utc)
    entri.updated_at = datetime.now(timezone.utc)

    promo_master = db.session.get(Promo, entri.promo_id)
    if promo_master and promo_master.status == "DRAFT":
        promo_master.status = "APPROVED"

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
    entri.updated_at = datetime.now(timezone.utc)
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
