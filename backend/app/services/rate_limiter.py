import time

from sqlalchemy import text

from app import db


class CoordinatedRateLimiter:
    @staticmethod
    def wait_for_pacing(key: str = "deepseek:vision", min_pacing_s: float = 1.5):
        while True:
            sql = text("""
                          INSERT INTO rate_bucket (key, tokens, refilled_at)
                          VALUES (:key, 0, NOW())
                          ON CONFLICT (key) DO UPDATE
                          SET refilled_at = NOW()
                          WHERE EXTRACT(EPOCH FROM (NOW() - rate_bucket.refilled_at)) >= :pacing
                          RETURNING refilled_at;
                      """)

            result = db.session.execute(
                sql, {"key": key, "pacing": min_pacing_s}
            ).fetchone()
            db.session.commit()

            if result:
                # If a value is returned, it means 1.5 seconds have passed and the permission token has been successfully obtained
                break

            time.sleep(0.5)
