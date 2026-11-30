from decimal import Decimal

from app import db
from app.models.setting import DivisionSetting
from app.models.user import Division


def get_setting(division_id, key, default=None):
    row = DivisionSetting.query.filter_by(division_id=division_id, key=key).first()
    if row is None:
        return default
    return row.value


def set_setting(division_id, key, value, user_id=None):
    row = DivisionSetting.query.filter_by(division_id=division_id, key=key).first()

    if row is None:
        row = DivisionSetting(division_id=division_id, key=key, value=value)
        db.session.add(row)
    else:
        row.value = value

    if user_id is not None:
        row.updated_by = user_id

    db.session.commit()
    return row


def _amount_from_value(raw, default: Decimal) -> Decimal:
    # Values are stored either as {"amount": 1.0} or as a bare number.
    if raw is None:
        return default
    if isinstance(raw, dict):
        raw = raw.get("amount")
    if raw is None:
        return default
    return Decimal(str(raw))


def get_toleransi_cn(division_id) -> Decimal:
    raw = get_setting(division_id, "toleransi_cn")
    return _amount_from_value(raw, Decimal("1.00"))


def get_ppn_rate(division_id, default=Decimal("12.00")) -> Decimal:
    raw = get_setting(division_id, "ppn_rate_default")
    return _amount_from_value(raw, default)


def get_pph_rate(division_id, default=Decimal("2.00")) -> Decimal:
    raw = get_setting(division_id, "pph_rate_default")
    return _amount_from_value(raw, default)


DEFAULT_SETTINGS = {
    "toleransi_cn": {"amount": 1.0},
    "ppn_rate_default": 12.0,
    "pph_rate_default": 2.0,
    "cn_penomoran": {"prefix": "USAGE", "format": "{prefix}-{div}-{yyyy}-{seq:03d}"},
    "aging_prioritas": [
        "SELESAI",
        "SUDAH_CN_BELUM_DIPAKAI",
        "SUDAH_CLAIM_BELUM_CN",
        "BELUM_CLAIM",
    ],
}


def seed_division_settings() -> None:
    divisions = Division.query.filter_by(is_active=True).all()
    created = 0

    for division in divisions:
        for key, value in DEFAULT_SETTINGS.items():
            exists = DivisionSetting.query.filter_by(
                division_id=division.id, key=key
            ).first()
            if exists is None:
                db.session.add(
                    DivisionSetting(
                        division_id=division.id,
                        key=key,
                        value=value,
                    )
                )
                created += 1

    db.session.commit()
    print(f"Division settings: {created} created.")
