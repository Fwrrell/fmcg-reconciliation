import time

from sqlalchemy import select, text

from app import db
from app.models.document import Document
from app.models.intake import IntakeItem, IntakeJob
from app.services.intake_service import IntakeService
from app.services.rate_limiter import CoordinatedRateLimiter

DONE_STATUSES = ("EXTRACTED", "NEED_REVIEW", "SUBMITTED", "SKIPPED_DUPLICATE", "CANCELLED")


def claim_batch(limit):
    rows = db.session.execute(
        text(
            "UPDATE intake_item SET status = 'PROCESSING' "
            "WHERE id IN ("
            "  SELECT id FROM intake_item WHERE status = 'QUEUED' "
            "  ORDER BY created_at LIMIT :limit FOR UPDATE SKIP LOCKED"
            ") RETURNING id, job_id"
        ),
        {"limit": limit},
    ).fetchall()
    db.session.commit()
    return rows


def process_batch(limit=3, pacing_s=1.5):
    rows = claim_batch(limit)
    if not rows:
        return []

    job_ids = {row.job_id for row in rows}

    for row in rows:
        item = db.session.get(IntakeItem, row.id)
        document = (
            db.session.get(Document, item.document_id)
            if item and item.document_id
            else None
        )

        if not document:
            db.session.execute(
                text(
                    "UPDATE intake_item SET status = 'FAILED', "
                    "last_error = 'Dokumen tidak ditemukan.' WHERE id = :id"
                ),
                {"id": row.id},
            )
            db.session.commit()
            continue

        CoordinatedRateLimiter.wait_for_pacing(min_pacing_s=pacing_s)

        try:
            IntakeService.process_extracted_document(
                row.id,
                document.storage_path,
                document.mime_detected,
                document.original_name,
            )
        except Exception:
            db.session.rollback()

    for job_id in job_ids:
        refresh_job(job_id)

    return [row.id for row in rows]


def refresh_job(job_id):
    job = db.session.get(IntakeJob, job_id)
    if not job:
        return

    total = IntakeItem.query.filter_by(job_id=job_id).count()
    done = IntakeItem.query.filter(
        IntakeItem.job_id == job_id, IntakeItem.status.in_(DONE_STATUSES)
    ).count()
    failed = IntakeItem.query.filter_by(job_id=job_id, status="FAILED").count()
    processing = IntakeItem.query.filter_by(
        job_id=job_id, status="PROCESSING"
    ).count()

    job.total_items = total
    job.done_items = done
    job.failed_items = failed

    if job.status == "CANCELLED":
        pass
    elif done + failed >= total:
        job.status = "COMPLETED"
    elif processing:
        job.status = "RUNNING"
    else:
        job.status = "QUEUED"

    db.session.commit()


def pending_count():
    return IntakeItem.query.filter_by(status="QUEUED").count()


def run_forever(sleep_idle=2.5, batch=3):
    while True:
        processed = process_batch(batch)
        if not processed:
            time.sleep(sleep_idle)
        else:
            time.sleep(0.5)
