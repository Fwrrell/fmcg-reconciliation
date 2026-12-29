from decimal import Decimal
import os
from datetime import datetime, timezone

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func
from werkzeug.exceptions import BadRequest

from app import db
from app.models.document import Document
from app.models.intake import IntakeItem, IntakeJob
from app.models.promo import Promo, PromoEntri
from app.parsers.values import parse_amount
from app.services.budget_service import (
    estimate_entri_dpp_for_budget,
    sync_auto_promo_budget,
    sync_promo_visibility,
    validate_entri_budget,
)
from app.services.intake_queue import process_batch, refresh_job
from app.services.intake_service import evaluate_status
from app.services.promo_service import (
    PromoService,
    _compute_pph,
    _to_date,
    compute_entri_tax_fields,
)
from app.services.setting_service import validate_ppn_type_for_division
from app.core.errors import ApiError
from app.utils.money import quantize_money
from app.utils.security import require_auth, require_permission
from app.utils.upload import validate_and_save_file

intake_bp = Blueprint("intake", __name__, url_prefix="/api/promo/intake")

MAX_ITEMS_PER_REQUEST = 3

EDITABLE_DRAFT_FIELDS = {
    "kode_promo",
    "kriteria",
    "nama_promo",
    "periode_teks",
    "periode_type",
    "periode_month",
    "periode_start",
    "periode_end",
    "tgl_dokumen",
    "outlet_name",
    "no_dokumen",
    "pembayar",
    "nominal",
    "is_ppn_included",
    "ppn_type",
    "jenis_promo",
    "pph_rate_id",
    "pph_rate",
    "pph_amount",
}


def _can_access_job(job):
    return g.user.is_admin or job.division_id == g.user.last_division_id


def _apply_draft_to_entri(entri, draft):
    """Apply updated draft fields to an existing PromoEntri."""
    if draft.get("nominal") is not None:
        try:
            val = float(draft["nominal"])
            if val > 0:
                entri.nominal = val
        except (ValueError, TypeError):
            pass

    for field in ("outlet_name", "no_dokumen", "periode_month", "kriteria"):
        if draft.get(field) is not None:
            setattr(entri, field, draft[field])

    if "tgl_dokumen" in draft:
        entri.tgl_dokumen = _to_date(draft["tgl_dokumen"]) if draft["tgl_dokumen"] else None

    promo_obj = db.session.get(Promo, entri.promo_id)
    jenis_promo = promo_obj.jenis_promo if promo_obj else (draft.get("jenis_promo") or "OFF_INVOICE")
    tax_fields = compute_entri_tax_fields(
        division_id=entri.division_id,
        jenis_promo=jenis_promo,
        nominal_dec=quantize_money(entri.nominal),
        raw_ppn_type=None if jenis_promo == "OFF_INVOICE" else (draft.get("ppn_type") or entri.ppn_type),
        raw_pph_rate_id=draft.get("pph_rate_id") if "pph_rate_id" in draft else entri.pph_rate_id,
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


@intake_bp.route("/uploads", methods=["POST"])
@require_auth
@require_permission("promo.create")
def upload_documents():
    files = request.files.getlist("files[]")
    if not files or files[0].filename == "":
        raise BadRequest("Tidak ada file. Gunakan key 'files[]'.")

    division_id = g.user.last_division_id
    if not division_id:
        raise BadRequest("Divisi aktif belum dipilih.")

    job = IntakeJob(
        division_id=division_id,
        created_by=g.user.id,
        kind="SINGLE" if len(files) == 1 else "BULK",
        total_items=len(files),
        status="QUEUED",
    )
    db.session.add(job)
    db.session.flush()

    upload_dir = os.path.join(current_app.root_path, "..", "storage", "documents")
    os.makedirs(upload_dir, exist_ok=True)

    errors = []

    for index, file in enumerate(files, start=1):
        try:
            storage_path, file_hash, mime_type, file_size, page_count = (
                validate_and_save_file(file, upload_dir)
            )
        except Exception as exc:
            errors.append({"filename": file.filename, "error": str(exc)})
            continue

        existing_doc = Document.query.filter_by(sha256=file_hash).first()
        if existing_doc:
            os.remove(storage_path)
            document = existing_doc
            status = "SKIPPED_DUPLICATE"
        else:
            document = Document(
                sha256=file_hash,
                original_name=file.filename,
                storage_path=storage_path,
                mime_detected=mime_type,
                size_bytes=file_size,
                page_count=page_count,
                division_id=division_id,
                uploaded_by=g.user.id,
            )
            db.session.add(document)
            db.session.flush()
            status = "QUEUED"

        db.session.add(
            IntakeItem(
                job_id=job.id, document_id=document.id, seq=index, status=status
            )
        )

    db.session.commit()
    refresh_job(job.id)

    items = IntakeItem.query.filter_by(job_id=job.id).order_by(IntakeItem.seq).all()
    return jsonify(
        {
            "job_id": str(job.id),
            "status": db.session.get(IntakeJob, job.id).status,
            "items": [
                {
                    "item_id": str(item.id),
                    "document_id": str(item.document_id),
                    "status": item.status,
                    "error": item.last_error,
                }
                for item in items
            ],
            "rejected_files": errors,
        }
    ), 202


@intake_bp.route("/jobs/<uuid:job_id>/run", methods=["POST"])
@require_auth
@require_permission("promo.create")
def run_pending(job_id):
    # jalur manual kalau worker background tidak dijalankan
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    if not _can_access_job(job):
        return jsonify({"error": "Job ini milik divisi lain."}), 403

    process_batch(MAX_ITEMS_PER_REQUEST)
    refresh_job(job.id)

    job = db.session.get(IntakeJob, job.id)
    return jsonify(
        {
            "job_id": str(job.id),
            "status": job.status,
            "total_items": job.total_items,
            "done_items": job.done_items,
            "failed_items": job.failed_items,
        }
    ), 200


@intake_bp.route("/jobs/<uuid:job_id>/submit-all", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_all_job(job_id):
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    if not _can_access_job(job):
        return jsonify({"error": "Job ini milik divisi lain."}), 403

    items = IntakeItem.query.filter_by(job_id=job.id, status="EXTRACTED").all()
    if not items:
        return jsonify(
            {
                "message": "Tidak ada item yang siap disubmit otomatis.",
                "submitted": 0,
                "skipped": [],
            }
        ), 200

    submitted = 0
    skipped = []
    affected_promo_ids = []

    for item in items:
        try:
            with db.session.begin_nested():
                # If item already has a DRAFT entri, update it and submit
                if item.promo_entri_id:
                    existing = db.session.get(PromoEntri, item.promo_entri_id)
                    if existing and existing.status == "DRAFT":
                        _apply_draft_to_entri(existing, item.draft or {})
                        promo_obj = db.session.get(Promo, existing.promo_id)
                        dpp_to_validate = estimate_entri_dpp_for_budget(
                            promo_obj,
                            quantize_money(existing.nominal),
                            existing.ppn_type,
                            existing.dpp_amount,
                            Decimal(str(existing.pph_rate)) if existing.pph_rate is not None else None,
                        )
                        validate_entri_budget(
                            existing.promo_id,
                            dpp_to_validate,
                            exclude_entri_id=existing.id,
                        )
                        existing.status = "SUBMITTED"
                        existing.submitted_at = datetime.now(timezone.utc)
                        item.status = "SUBMITTED"
                        affected_promo_ids.append(existing.promo_id)
                        PromoService.log_audit(
                            "promo_entri", existing.id, "SUBMIT", g.user.id, job.division_id
                        )
                        submitted += 1
                        continue
                entri = PromoService.create_entri_from_draft(
                    item.draft or {}, job.division_id, g.user.id
                )
                item.status = "SUBMITTED"
                item.promo_entri_id = entri.id
                affected_promo_ids.append(entri.promo_id)
                PromoService.log_audit(
                    "promo_entri", entri.id, "SUBMIT", g.user.id, job.division_id
                )
            submitted += 1
        except Exception as exc:
            msg = exc.message if isinstance(exc, ApiError) else str(exc)
            item.status = "NEED_REVIEW"
            item.last_error = msg
            skipped.append({"item_id": str(item.id), "reason": msg})

    for pid in set(affected_promo_ids):
        sync_auto_promo_budget(pid)
    sync_promo_visibility(affected_promo_ids)
    db.session.commit()
    refresh_job(job.id)

    return jsonify(
        {
            "message": "Eksekusi Submit All selesai.",
            "submitted": submitted,
            "skipped": skipped,
        }
    ), 200


@intake_bp.route("/jobs/<uuid:job_id>/drafts", methods=["POST"])
@require_auth
@require_permission("promo.create")
def save_job_drafts(job_id):
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    if not _can_access_job(job):
        return jsonify({"error": "Job ini milik divisi lain."}), 403

    items = IntakeItem.query.filter(
        IntakeItem.job_id == job.id,
        IntakeItem.status.in_(["EXTRACTED", "NEED_REVIEW"]),
    ).all()

    created_count = 0
    updated_count = 0
    skipped_count = 0
    affected_promo_ids = []

    for item in items:
        draft = item.draft or {}
        kode_promo = draft.get("kode_promo")
        nominal = draft.get("nominal")
        if not kode_promo or not nominal or float(nominal) <= 0:
            skipped_count += 1
            continue
        try:
            with db.session.begin_nested():
                # Update existing DRAFT entri instead of creating a duplicate
                if item.promo_entri_id:
                    existing = db.session.get(PromoEntri, item.promo_entri_id)
                    if existing and existing.status == "DRAFT":
                        _apply_draft_to_entri(existing, draft)
                        promo_obj = db.session.get(Promo, existing.promo_id)
                        dpp_to_validate = estimate_entri_dpp_for_budget(
                            promo_obj,
                            quantize_money(existing.nominal),
                            existing.ppn_type,
                            existing.dpp_amount,
                            Decimal(str(existing.pph_rate)) if existing.pph_rate is not None else None,
                        )
                        validate_entri_budget(
                            existing.promo_id,
                            dpp_to_validate,
                            exclude_entri_id=existing.id,
                        )
                        affected_promo_ids.append(existing.promo_id)
                        updated_count += 1
                        continue
                entri = PromoService.create_entri_from_draft(
                    draft, job.division_id, g.user.id, status="DRAFT"
                )
                item.promo_entri_id = entri.id
                affected_promo_ids.append(entri.promo_id)
                PromoService.log_audit(
                    "promo_entri", entri.id, "CREATE", g.user.id, job.division_id
                )
                created_count += 1
        except Exception as exc:
            skipped_count += 1
            item.last_error = exc.message if isinstance(exc, ApiError) else str(exc)

    for pid in set(affected_promo_ids):
        sync_auto_promo_budget(pid)
    sync_promo_visibility(affected_promo_ids)
    db.session.commit()
    return jsonify({"created": created_count, "updated": updated_count, "skipped": skipped_count}), 200


@intake_bp.route("/jobs/<uuid:job_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_job_progress(job_id):
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    if not _can_access_job(job):
        return jsonify({"error": "Job ini milik divisi lain."}), 403

    rows = (
        db.session.query(IntakeItem.status, func.count(IntakeItem.id))
        .filter(IntakeItem.job_id == job.id)
        .group_by(IntakeItem.status)
        .all()
    )
    summary = {status: count for status, count in rows}

    total = sum(summary.values())
    failed = summary.get("FAILED", 0)
    done = (
        summary.get("EXTRACTED", 0)
        + summary.get("NEED_REVIEW", 0)
        + summary.get("SUBMITTED", 0)
        + summary.get("SKIPPED_DUPLICATE", 0)
        + summary.get("CANCELLED", 0)
        + failed
    )

    items = (
        IntakeItem.query.filter_by(job_id=job.id).order_by(IntakeItem.seq).all()
    )

    return jsonify(
        {
            "id": str(job.id),
            "status": job.status,
            "progress": {
                "total": total,
                "done": done,
                "failed": failed,
                "pending": summary.get("QUEUED", 0) + summary.get("PROCESSING", 0),
                "ready_for_submit_all": summary.get("EXTRACTED", 0),
                "needs_review": summary.get("NEED_REVIEW", 0),
            },
            "items": [
                {
                    "item_id": str(item.id),
                    "seq": item.seq,
                    "status": item.status,
                    "document_id": str(item.document_id) if item.document_id else None,
                    "draft": item.draft or {},
                    "provenance": item.provenance or {},
                    "last_error": item.last_error,
                }
                for item in items
            ],
            "paused_until": job.paused_until.isoformat() if job.paused_until else None,
        }
    ), 200


@intake_bp.route("/jobs/<uuid:job_id>/cancel", methods=["POST"])
@require_auth
@require_permission("promo.create")
def cancel_job(job_id):
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return jsonify({"error": "Job tidak ditemukan."}), 404
    if not _can_access_job(job):
        return jsonify({"error": "Job ini milik divisi lain."}), 403

    IntakeItem.query.filter_by(job_id=job.id, status="QUEUED").update(
        {"status": "CANCELLED"}
    )
    job.status = "CANCELLED"
    db.session.commit()

    return jsonify({"message": "Job berhasil dibatalkan.", "status": job.status}), 200


@intake_bp.route("/items/<uuid:item_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_kurasi_item(item_id):
    item = db.session.get(IntakeItem, item_id)
    if not item:
        return jsonify({"error": "Data kurasi tidak ditemukan."}), 404

    job = db.session.get(IntakeJob, item.job_id)
    if job and not _can_access_job(job):
        return jsonify({"error": "Item ini milik divisi lain."}), 403

    document = db.session.get(Document, item.document_id) if item.document_id else None

    return jsonify(
        {
            "id": str(item.id),
            "status": item.status,
            "draft": item.draft or {},
            "provenance": item.provenance or {},
            "last_error": item.last_error,
            "document": {
                "id": str(document.id) if document else None,
                "original_name": document.original_name if document else None,
                "preview_url": (
                    f"/api/promo/documents/{document.id}/preview" if document else None
                ),
            },
        }
    ), 200


@intake_bp.route("/items/<uuid:item_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def update_item(item_id):
    """Simpan hasil kurasi manual ke draft item."""
    item = db.session.get(IntakeItem, item_id)
    if not item:
        return jsonify({"error": "Item tidak ditemukan."}), 404

    job = db.session.get(IntakeJob, item.job_id)
    if job and not _can_access_job(job):
        return jsonify({"error": "Item ini milik divisi lain."}), 403

    if item.status not in ("EXTRACTED", "NEED_REVIEW"):
        return jsonify(
            {"error": f"Item berstatus {item.status} tidak bisa diubah."}
        ), 400

    fields = (request.get_json() or {}).get("fields") or {}
    if not fields:
        raise BadRequest("Kirim minimal satu field.")

    draft = dict(item.draft or {})
    provenance = dict(item.provenance or {})

    for key, value in fields.items():
        if key not in EDITABLE_DRAFT_FIELDS:
            continue
        if key == "ppn_type" and value not in (None, ""):
            value = validate_ppn_type_for_division(value, job.division_id if job else None)
        if key == "nominal":
            value = parse_amount(value)
        draft[key] = value
        provenance[key] = {"value": value, "source": "HUMAN", "confidence": 1.0}

    status, reasons, confidence_min = evaluate_status(draft, provenance)

    item.draft = draft
    item.provenance = provenance
    item.status = status
    item.confidence_min = confidence_min
    item.last_error = "; ".join(reasons) if reasons else None
    item.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    return jsonify(
        {
            "item_id": str(item.id),
            "status": item.status,
            "draft": draft,
            "provenance": provenance,
            "last_error": item.last_error,
        }
    ), 200
