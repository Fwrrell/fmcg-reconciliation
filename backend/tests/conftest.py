import os

import pytest
import sqlalchemy as sa
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()

_base_url = make_url(os.environ["DATABASE_URL"])
_test_db_name = os.environ.get("TEST_DATABASE_NAME") or f"{_base_url.database}_test"
_admin_url = _base_url.set(database="postgres")
_admin_engine = sa.create_engine(_admin_url, isolation_level="AUTOCOMMIT")

try:
    with _admin_engine.connect() as conn:
        exists = conn.execute(
            sa.text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": _test_db_name},
        ).scalar()
        if not exists:
            conn.exec_driver_sql(f'CREATE DATABASE "{_test_db_name}"')
finally:
    _admin_engine.dispose()

os.environ["DATABASE_URL"] = _base_url.set(database=_test_db_name).render_as_string(
    hide_password=False
)


@pytest.fixture(scope="session", autouse=True)
def _prepare_test_database():
    from app import create_app, db
    from seed import seed_divisions
    from app.services.setting_service import seed_division_settings

    app = create_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        seed_divisions()
        seed_division_settings()

    yield
