import logging
import uuid

from flask import Blueprint, g, jsonify, request
from werkzeug.exceptions import BadRequest, Forbidden, NotFound

from app import db
from app.core.errors import ApiError
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoEntri
from app.models.user import AppUser
from app.services.budget_service import ACTIVE_STATUSES
from app.services.import_engine import (
    FCID_FILE_TYPES,
    approve_and_post_fcid_batch,
    bulk_update_staging_tax,
    cancel_staging_batch,
    create_staging_batch,
    normalize_file_type,
    post_staging_batch,
    reject_fcid_batch,
    submit_fcid_batch_for_approval,
    update_staging_row_item,
)
from app.utils.money import normalize_promo_code
from app.utils.security import assert_division_access, require_auth, require_permission

logger = logging.getLogger(__name__)

import_bp = Blueprint("imports", __name__, url_prefix="/api/imports")


def _build_user_map(batches: list[ImportBatch]) -> dict[uuid.UUID, AppUser]:
    uids = {
        uid
        for b in batches
        for uid in (b.created_by, b.submitted_by, b.approved_by)
        if uid is not None
    }
    if not uids:
        return {}
    return {u.id: u for u in AppUser.query.filter(AppUser.id.in_(uids)).all()}


def _approval_meta(b: ImportBatch, user_map: dict[uuid.UUID, AppUser]) -> dict:
    creator = user_map.get(b.created_by)
    submitter = user_map.get(b.submitted_by) if b.submitted_by else None
    approver = user_map.get(b.approved_by) if b.approved_by else None
    return {
        "created_by": str(b.created_by) if b.created_by else None,
        "created_by_name": (creator.full_name or creator.username) if creator else None,
        "submitted_by": str(b.submitted_by) if b.submitted_by else None,
        "submitted_by_name": (submitter.full_name or submitter.username)
        if submitter
        else None,
        "submitted_at": b.submitted_at.isoformat() if b.submitted_at else None,
        "approved_by": str(b.approved_by) if b.approved_by else None,
        "approved_by_name": (approver.full_name or approver.username)
        if approver
        else None,
        "approved_at": b.approved_at.isoformat() if b.approved_at else None,
        "reject_reason": b.reject_reason,
    }


@import_bp.route("", methods=["POST"])
@require_auth
@require_permission("promo.create")
def upload_and_stage():
    """Upload dokumen (XLSX/ZIP/PDF) dan parse ke dalam tabel staging."""
    if "file" not in request.files:
        raise BadRequest("File dokumen wajib diunggah.")

    file = request.files["file"]
    if not file or not file.filename:
        raise BadRequest("Nama file tidak valid.")

    division_id_str = request.form.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib disertakan.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    assert_division_access(g.user, division_id)

    # Validate file extension: only xlsx/xls accepted
    fname_lower = (file.filename or "").lower()
    if not (fname_lower.endswith(".xlsx") or fname_lower.endswith(".xls")):
        raise BadRequest(
            "Hanya file Excel (.xlsx atau .xls) yang dapat diunggah. "
            "File ZIP, PDF, dan format lain tidak diterima."
        )

    forced_type = request.form.get("file_type")
    # Accept FCID_MONITORING, PROMO_FCID, KWITANSI_BP, or PEMBAYARAN_DCV; default to FCID_MONITORING
    allowed_types = {
        "FCID_MONITORING",
        "PROMO_FCID",
        "KWITANSI_BP",
        "PEMBAYARAN_DCV",
        "DCV_PAYMENT",
        "ND_PEMBAYARAN_DCV",
    }
    if forced_type and forced_type not in allowed_types:
        raise BadRequest(
            f"Tipe file '{forced_type}' tidak diizinkan. "
            "Gunakan FCID_MONITORING, PROMO_FCID, KWITANSI_BP, atau PEMBAYARAN_DCV."
        )
    if not forced_type:
        forced_type = "FCID_MONITORING"

    forced_jenis_promo = request.form.get("jenis_promo")
    forced_jenis_pembayaran = request.form.get("jenis_pembayaran") or request.form.get(
        "jenis"
    )

    if normalize_file_type(forced_type) == "PEMBAYARAN_DCV":
        forced_jenis_pembayaran = (forced_jenis_pembayaran or "").strip().upper()
        if forced_jenis_pembayaran not in ("CN", "TF"):
            raise BadRequest("Jenis pembayaran wajib dipilih ('CN' atau 'TF').")

    file_bytes = file.read()
    if len(file_bytes) == 0:
        raise BadRequest("File yang diunggah kosong.")

    # Validate magic bytes: must start with PK (XLSX/ZIP) or OLE signature (legacy XLS)
    is_valid_xlsx = file_bytes[:2] == b"PK"
    is_valid_xls = file_bytes[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # OLE2
    if not (is_valid_xlsx or is_valid_xls):
        raise BadRequest(
            "File yang diunggah bukan Excel yang valid. "
            "Pastikan file adalah .xlsx atau .xls asli, bukan PDF atau file lain yang diubah ekstensinya."
        )

    try:
        batch = create_staging_batch(
            division_id=division_id,
            user_id=g.user.id,
            filename=file.filename,
            file_bytes=file_bytes,
            forced_file_type=forced_type,
            forced_jenis_promo=forced_jenis_promo,
            forced_jenis_pembayaran=forced_jenis_pembayaran,
        )
    except Exception as e:
        logger.exception("Gagal mem-parse file impor: %s", str(e))
        raise BadRequest(f"Gagal memproses file: {str(e)}")

    return jsonify(
        {
            "message": "Dokumen berhasil diparse ke antrean staging.",
            "data": {
                "batch_id": str(batch.id),
                "file_type": batch.file_type,
                "filename": batch.filename,
                "total_rows": batch.total_rows,
                "status": batch.status,
                "summary": batch.summary,
            },
        }
    ), 201


@import_bp.route("", methods=["GET"])
@require_auth
@require_permission("promo.read")
def list_batches():
    """Melihat daftar batch impor per divisi."""
    division_id_str = request.args.get("division_id")
    if not division_id_str:
        raise BadRequest("division_id wajib disertakan.")

    try:
        division_id = uuid.UUID(division_id_str)
    except ValueError:
        raise BadRequest("Format division_id tidak valid.")

    assert_division_access(g.user, division_id)

    query = ImportBatch.query.filter_by(division_id=division_id)

    status_filter = (request.args.get("status") or "").strip().upper()
    if status_filter:
        query = query.filter(ImportBatch.status == status_filter)

    file_type_filter = (request.args.get("file_type") or "").strip()
    if file_type_filter:
        normalized_type = normalize_file_type(file_type_filter)
        if normalized_type in FCID_FILE_TYPES:
            query = query.filter(ImportBatch.file_type.in_(FCID_FILE_TYPES))
        else:
            query = query.filter(ImportBatch.file_type == normalized_type)

    keyword = (request.args.get("q") or "").strip()
    if keyword:
        query = query.filter(ImportBatch.filename.ilike(f"%{keyword}%"))

    batches = query.order_by(ImportBatch.created_at.desc()).limit(50).all()
    user_map = _build_user_map(batches)

    data = [
        {
            "id": str(b.id),
            "file_type": b.file_type,
            "filename": b.filename,
            "status": b.status,
            "total_rows": b.total_rows,
            "valid_rows": b.valid_rows,
            "warning_rows": b.warning_rows,
            "error_rows": b.error_rows,
            "created_at": b.created_at.isoformat() if b.created_at else None,
            "posted_at": b.posted_at.isoformat() if b.posted_at else None,
            "summary": b.summary,
            **_approval_meta(b, user_map),
        }
        for b in batches
    ]

    return jsonify({"data": data}), 200


@import_bp.route("/<uuid:batch_id>", methods=["GET"])
@require_auth
@require_permission("promo.read")
def get_batch(batch_id):
    """Melihat detail satu batch impor."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")

    assert_division_access(g.user, batch.division_id)

    existing_promo_warning = None
    if batch.status == "STAGED" and batch.file_type in (
        "PROMO_VERMIS",
        "VERMIS_GT",
        "NOTA_RETUR",
        "RETUR_DIGITAL",
    ):
        first_row = (
            ImportRow.query.filter_by(batch_id=batch.id, is_ignored=False)
            .order_by(ImportRow.row_index.asc())
            .first()
        )
        sample_master = (
            (first_row.parsed_data or {}).get("master_promo") if first_row else None
        ) or {}
        kode = (sample_master.get("kode_promo") or "").strip()
        if kode:
            existing = Promo.query.filter_by(
                division_id=batch.division_id,
                kode_promo_norm=normalize_promo_code(kode),
            ).first()
            if existing:
                active_cnt = PromoEntri.query.filter(
                    PromoEntri.promo_id == existing.id,
                    PromoEntri.status.in_(ACTIVE_STATUSES),
                ).count()
                existing_promo_warning = {
                    "promo_id": str(existing.id),
                    "kode_promo": existing.kode_promo,
                    "nama_promo": existing.nama_promo,
                    "entri_count": active_cnt,
                    "allow_multi_entri": bool(
                        getattr(existing, "allow_multi_entri", False)
                    ),
                    "max_entri": getattr(existing, "max_entri", 1),
                }

    user_map = _build_user_map([batch])

    return jsonify(
        {
            "data": {
                "id": str(batch.id),
                "division_id": str(batch.division_id),
                "file_type": batch.file_type,
                "filename": batch.filename,
                "file_hash": batch.file_hash,
                "status": batch.status,
                "total_rows": batch.total_rows,
                "valid_rows": batch.valid_rows,
                "warning_rows": batch.warning_rows,
                "error_rows": batch.error_rows,
                "summary": batch.summary,
                "existing_promo_warning": existing_promo_warning,
                "created_at": batch.created_at.isoformat()
                if batch.created_at
                else None,
                "posted_at": batch.posted_at.isoformat() if batch.posted_at else None,
                **_approval_meta(batch, user_map),
            }
        }
    ), 200


@import_bp.route("/<uuid:batch_id>/rows", methods=["GET"])
@require_auth
@require_permission("promo.read")
def list_batch_rows(batch_id):
    """Melihat daftar baris staging untuk review."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")

    assert_division_access(g.user, batch.division_id)

    page = max(1, int(request.args.get("page", 1)))
    size = min(200, max(1, int(request.args.get("size", 50))))

    query = ImportRow.query.filter_by(batch_id=batch.id)
    total = query.count()
    rows = (
        query.order_by(ImportRow.row_index.asc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    data = [
        {
            "id": str(r.id),
            "row_index": r.row_index,
            "raw_data": r.raw_data,
            "parsed_data": r.parsed_data,
            "validation_status": r.validation_status,
            "validation_message": r.validation_message,
            "is_ignored": r.is_ignored,
            "resolved_promo_id": str(r.resolved_promo_id)
            if r.resolved_promo_id
            else None,
            "resolved_claim_id": str(r.resolved_claim_id)
            if r.resolved_claim_id
            else None,
        }
        for r in rows
    ]

    return jsonify(
        {
            "data": data,
            "meta": {
                "total": total,
                "page": page,
                "size": size,
                "total_pages": (total + size - 1) // size if total > 0 else 1,
            },
            "counts": {
                "total": batch.total_rows,
                "valid": batch.valid_rows,
                "warning": batch.warning_rows,
                "error": batch.error_rows,
            },
        }
    ), 200


@import_bp.route("/<uuid:batch_id>/rows/<uuid:row_id>", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def update_staging_row(batch_id, row_id):
    """Mengedit atau mengabaikan (ignore) baris staging sebelum posting."""
    row = db.session.get(ImportRow, row_id)
    if not row or row.batch_id != batch_id:
        raise NotFound("Baris staging tidak ditemukan.")

    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    payload = request.get_json() or {}
    try:
        update_staging_row_item(batch, row, payload)
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))

    return jsonify(
        {
            "message": "Baris staging berhasil diperbarui.",
            "data": {
                "id": str(row.id),
                "is_ignored": row.is_ignored,
                "validation_status": row.validation_status,
                "validation_message": row.validation_message,
                "parsed_data": row.parsed_data,
                "resolved_promo_id": str(row.resolved_promo_id)
                if row.resolved_promo_id
                else None,
                "resolved_claim_id": str(row.resolved_claim_id)
                if row.resolved_claim_id
                else None,
            },
        }
    ), 200


@import_bp.route("/<uuid:batch_id>/rows/bulk-tax", methods=["PATCH"])
@require_auth
@require_permission("promo.create")
def bulk_update_staging_rows_tax(batch_id):
    """Mengubah Jenis PPN dan/atau Tarif PPh secara massal pada baris staging."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    payload = request.get_json() or {}
    try:
        res = bulk_update_staging_tax(batch, payload)
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))

    return jsonify(
        {
            "message": f"Pengaturan pajak berhasil diterapkan ke {res['updated_rows']} baris.",
            "data": res,
        }
    ), 200


@import_bp.route("/<uuid:batch_id>/post", methods=["POST"])
@require_auth
@require_permission("promo.create")
def post_batch(batch_id):
    """Mengeksekusi posting data staging ke master promo dan promo entri."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    payload = request.get_json(silent=True) or {}
    allow_over_usage = bool(payload.get("allow_over_usage", False))
    override_reason = str(payload.get("override_reason") or "").strip()
    use_sum_alokasi = bool(payload.get("use_sum_alokasi", False))
    confirm_over_claim = bool(payload.get("confirm_over_claim", False))

    if allow_over_usage:
        if not g.user.is_admin:
            raise ApiError(
                "FORBIDDEN",
                "Hanya Admin atau Superadmin yang dapat melakukan override saldo CN BR4.",
                403,
            )
        if len(override_reason) < 5:
            raise ApiError(
                "VALIDATION_ERROR",
                "Alasan override wajib diisi minimal 5 karakter.",
                422,
            )

    try:
        result = post_staging_batch(
            batch_id,
            g.user.id,
            allow_over_usage=allow_over_usage,
            override_reason=override_reason or None,
            use_sum_alokasi=use_sum_alokasi,
            confirm_over_claim=confirm_over_claim,
        )
        return jsonify(
            {
                "message": "Seluruh baris staging berhasil diposting ke database.",
                "data": result,
            }
        ), 200
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))
    except Exception as e:
        logger.exception("Gagal memposting batch impor: %s", str(e))
        raise BadRequest(f"Gagal memposting: {str(e)}")


@import_bp.route("/<uuid:batch_id>/submit", methods=["POST"])
@require_auth
@require_permission("promo.create")
def submit_batch_for_approval(batch_id):
    """Mengajukan batch Monitoring FCID ke antrean approval admin."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    try:
        result = submit_fcid_batch_for_approval(batch_id, g.user.id)
        return jsonify(
            {
                "message": "Batch Monitoring FCID berhasil diajukan ke antrean approval.",
                "data": result,
            }
        ), 200
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))


@import_bp.route("/<uuid:batch_id>/approve", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def approve_batch(batch_id):
    """Menyetujui dan memposting batch Monitoring FCID."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    try:
        result = approve_and_post_fcid_batch(batch_id, g.user)
        return jsonify(
            {
                "message": "Batch Monitoring FCID berhasil disetujui dan diposting.",
                "data": result,
            }
        ), 200
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))
    except Exception as e:
        logger.exception("Gagal menyetujui batch impor: %s", str(e))
        raise BadRequest(f"Gagal menyetujui batch: {str(e)}")


@import_bp.route("/<uuid:batch_id>/reject", methods=["POST"])
@require_auth
@require_permission("promo.approve")
def reject_batch(batch_id):
    """Menolak batch Monitoring FCID dengan alasan."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    payload = request.get_json(silent=True) or {}
    reason = str(payload.get("reason") or "")

    try:
        result = reject_fcid_batch(batch_id, g.user, reason)
        return jsonify(
            {
                "message": "Batch Monitoring FCID berhasil ditolak.",
                "data": result,
            }
        ), 200
    except ApiError:
        raise
    except ValueError as e:
        raise BadRequest(str(e))


@import_bp.route("/<uuid:batch_id>/cancel", methods=["POST"])
@require_auth
@require_permission("promo.create")
def cancel_batch(batch_id):
    """Membatalkan batch staging."""
    batch = db.session.get(ImportBatch, batch_id)
    if not batch:
        raise NotFound("Batch impor tidak ditemukan.")
    assert_division_access(g.user, batch.division_id)

    try:
        result = cancel_staging_batch(batch_id, g.user.id)
        return jsonify(
            {
                "message": "Batch impor berhasil dibatalkan.",
                "data": result,
            }
        ), 200
    except ValueError as e:
        raise BadRequest(str(e))
