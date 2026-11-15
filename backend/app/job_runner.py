import os
import time

from sqlalchemy import text

from app import create_app, db
from app.services.intake_service import IntakeService
from app.services.rate_limiter import CoordinatedRateLimiter


def process_intake_queue(app):
    with app.app_context():
        while True:
            sql = text("""
                          SELECT id, document_id
                          FROM intake_item
                          WHERE status = 'QUEUED'
                          FOR UPDATE SKIP LOCKED
                          LIMIT 5;
                      """)

            items = db.session.execute(sql).fetchall()

            if not items:
                db.session.rollback()
                time.sleep(2.5)
                continue

            for item in items:
                item_id = item.id

                db.session.execute(
                    text("UPDATE intake_item SET status = 'PROCESSING' WHERE id = :id"),
                    {"id": item_id},
                )
                db.session.commit()

                try:
                    doc = db.session.execute(
                        text(
                            "SELECT original_name, storage_path, mime_detected FROM document WHERE id = :doc_id"
                        ),
                        {"doc_id": item.document_id},
                    ).fetchone()

                    if not doc:
                        raise ValueError("Dokumen fisik tidak ditemukan")

                    CoordinatedRateLimiter.wait_for_pacing(
                        key="deepseek:vision", min_pacing_s=1.5
                    )

                    IntakeService.process_extracted_document(
                        item_id,
                        file_path=doc.storage_path,
                        mime_type=doc.mime_detected,
                        original_filename=doc.original_name,
                    )

                except Exception as e:
                    db.session.execute(
                        text(
                            "UPDATE intake_item SET status = 'FAILED', last_error = :err WHERE id = :id"
                        ),
                        {"err": str(e), "id": item_id},
                    )
                    db.session.commit()

                time.sleep(0.5)


if __name__ == "__main__":
    app = create_app()
    print("Starting background job runner for Intake Pipelines")
    try:
        process_intake_queue(app)
    except:
        print("\nJob Runner dihentikan.")
