from sqlalchemy.orm import configure_mappers

from app import create_app
from app.services.password_service import hash_password, verify_password

VALID_PASSWORD = "Rekon#Test-2026"


def test_app_starts_and_answers_status():
    app = create_app()
    configure_mappers()

    response = app.test_client().get("/api/status")

    assert response.status_code == 200
    assert response.get_json()["status"] == "OK"


def test_password_hash_roundtrip():
    hashed = hash_password(VALID_PASSWORD)

    assert verify_password(hashed, VALID_PASSWORD) is True
    assert verify_password(hashed, "wrong-password") is False


def test_password_from_another_algorithm_is_rejected():
    scrypt_hash = "scrypt:32768:8:1$abcdef$0123456789abcdef"

    assert verify_password(scrypt_hash, "anything") is False


def test_missing_hash_is_rejected():
    assert verify_password(None, "anything") is False
