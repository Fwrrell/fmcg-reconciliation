from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import func
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from app import db
from app.core.errors import ApiError
from app.models.promo import Promo, PromoEntri
from app.models.claim import ClaimProgram
from app.models.setting import DivisionSetting, GlobalSetting, PphRate
from app.models.user import Division
from app.utils.money import ALLOWED_PPN_TYPES, quantize_money


PPN_TYPE_CATALOG = (
    {
        "value": "PPN_KELUARAN",
        "label": "PPN Keluaran (Exclude PPN / DPP)",
        "is_ppn_included": False,
        "description": "Nominal input bersifat exclude PPN (DPP); di Claim ditambah PPN.",
        "ffi_only": False,
    },
    {
        "value": "PPN_MASUKAN",
        "label": "PPN Masukan (Include PPN, PPh Terpisah)",
        "is_ppn_included": True,
        "description": "Budget sudah include PPN (PPh terpisah); dipecah mundur ke DPP dengan 1 + PPN%.",
        "ffi_only": False,
    },
    {
        "value": "PPN_DIRECT",
        "label": "PPN Direct (Include PPN, PPN Claim Rp 0)",
        "is_ppn_included": True,
        "description": "Budget sudah include PPN (PPh terpisah); PPN Claim = Rp 0, Total Claim = DPP + PPN Info - PPh.",
        "ffi_only": False,
    },
    {
        "value": "TANPA_PPN",
        "label": "Tanpa PPN (Non-PKP / Bebas PPN)",
        "is_ppn_included": False,
        "description": "Tidak dikenakan PPN (Rp 0); jika ada PPh, Total Claim = DPP - PPh.",
        "ffi_only": False,
    },
    {
        "value": "PPN_MASUKAN_SELL_OUT_FFI",
        "label": "PPN Masukan Sell Out FFI",
        "is_ppn_included": False,
        "description": "Khusus divisi FFI. Perhitungan identik dengan PPN Keluaran (DPP + PPN - PPh).",
        "ffi_only": True,
    },
)


def _resolve_division_obj(division_or_id: Any) -> Optional[Division]:
    if division_or_id is None:
        return None
    if isinstance(division_or_id, Division):
        return division_or_id
    if isinstance(division_or_id, uuid.UUID):
        return db.session.get(Division, division_or_id)
    if isinstance(division_or_id, str):
        try:
            return db.session.get(Division, uuid.UUID(division_or_id))
        except ValueError:
            return None
    return None


def is_ffi_division(division_or_id: Any) -> bool:
    """Return True strictly for the canonical FFI division (not FFI_HORECA or others)."""
    division = _resolve_division_obj(division_or_id)
    if division is None:
        return False
    return (getattr(division, "code", "") or "").strip().upper() == "FFI"


def get_allowed_ppn_types(division_or_id: Any = None) -> List[Dict[str, Any]]:
    """Return PPN type options available for the given division."""
    allow_ffi = is_ffi_division(division_or_id)
    return [
        {
            "value": item["value"],
            "label": item["label"],
            "is_ppn_included": item["is_ppn_included"],
            "description": item["description"],
        }
        for item in PPN_TYPE_CATALOG
        if not item["ffi_only"] or allow_ffi
    ]


def validate_ppn_type_for_division(
    ppn_type: Optional[str],
    division_or_id: Any,
) -> Optional[str]:
    """Validate PPN type value and enforce division scoping (e.g. FFI-only Sell Out FFI)."""
    if ppn_type in (None, ""):
        return None
    clean = str(ppn_type).strip().upper()
    if clean not in ALLOWED_PPN_TYPES:
        raise ApiError("INVALID_PPN_TYPE", f"Jenis PPN tidak valid: {ppn_type}", 422)
    if clean == "PPN_MASUKAN_SELL_OUT_FFI" and not is_ffi_division(division_or_id):
        raise ApiError(
            "PPN_TYPE_DIVISION_FORBIDDEN",
            "Jenis PPN PPN Masukan Sell Out FFI hanya diizinkan untuk divisi FFI.",
            422,
        )
    return clean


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
    if raw is None or not isinstance(raw, (int, float, Decimal, str)):
        return default
    try:
        return Decimal(str(raw))
    except Exception:
        return default


def _validate_rate(raw_rate: Any, field_label: str = "Tarif") -> Decimal:
    if raw_rate is None or str(raw_rate).strip() == "":
        raise BadRequest(f"{field_label} wajib diisi.")
    try:
        dec = quantize_money(raw_rate)
    except Exception as exc:
        raise BadRequest(f"Format {field_label} tidak valid.") from exc
    if dec < Decimal("0.00") or dec > Decimal("100.00"):
        raise BadRequest(f"{field_label} harus antara 0% dan 100%.")
    return dec


def get_toleransi_cn(division_id) -> Decimal:
    raw = get_setting(division_id, "toleransi_cn")
    return _amount_from_value(raw, Decimal("1.00"))


def get_global_ppn_rate(default: Decimal = Decimal("11.00")) -> Decimal:
    row = GlobalSetting.query.filter_by(key="ppn_rate_default").first()
    if row is None:
        return quantize_money(default)
    return quantize_money(_amount_from_value(row.value, default))


def set_global_ppn_rate(rate: Any, user_id: Optional[uuid.UUID] = None) -> Decimal:
    rate_dec = _validate_rate(rate, "Tarif PPN global")
    row = GlobalSetting.query.filter_by(key="ppn_rate_default").first()
    if row is None:
        row = GlobalSetting(
            key="ppn_rate_default",
            value=float(rate_dec),
            updated_by=user_id,
        )
        db.session.add(row)
    else:
        row.value = float(rate_dec)
        if user_id is not None:
            row.updated_by = user_id
    db.session.commit()
    return rate_dec


def get_division_ppn_override(division_id: Optional[uuid.UUID]) -> Optional[Decimal]:
    if not division_id:
        return None
    raw = get_setting(division_id, "ppn_rate_default")
    if raw is None:
        return None
    return quantize_money(_amount_from_value(raw, Decimal("11.00")))


def set_division_ppn_override(
    division_id: uuid.UUID,
    rate: Any,
    user_id: Optional[uuid.UUID] = None,
) -> Optional[Decimal]:
    division = db.session.get(Division, division_id)
    if not division:
        raise NotFound("Divisi tidak ditemukan.")

    if rate is None or (isinstance(rate, str) and rate.strip() == ""):
        DivisionSetting.query.filter_by(
            division_id=division_id, key="ppn_rate_default"
        ).delete()
        db.session.commit()
        return None

    rate_dec = _validate_rate(rate, "Override tarif PPN")
    set_setting(division_id, "ppn_rate_default", float(rate_dec), user_id=user_id)
    return rate_dec


def get_effective_ppn_rate(
    division_id: Optional[uuid.UUID] = None,
    default: Decimal = Decimal("11.00"),
) -> Decimal:
    """Resolve PPN rate: division override first, then global setting, then 11.00%."""
    override = get_division_ppn_override(division_id)
    if override is not None:
        return override
    return get_global_ppn_rate(default=default)


def get_ppn_rate(division_id=None, default=Decimal("11.00")) -> Decimal:
    return get_effective_ppn_rate(division_id, default=default)


def get_pph_rate(division_id, default=Decimal("2.00")) -> Decimal:
    raw = get_setting(division_id, "pph_rate_default")
    return _amount_from_value(raw, default)


def serialize_pph_rate(item: PphRate) -> Dict[str, Any]:
    return {
        "id": str(item.id),
        "name": item.name,
        "rate": float(quantize_money(item.rate)),
        "is_active": bool(item.is_active),
        "sort_order": int(item.sort_order or 0),
        "is_default": bool(item.is_default),
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def list_pph_rates(include_inactive: bool = False) -> List[PphRate]:
    query = PphRate.query
    if not include_inactive:
        query = query.filter(PphRate.is_active.is_(True))
    return query.order_by(PphRate.sort_order.asc(), PphRate.name.asc()).all()


def get_default_pph_rate() -> Optional[PphRate]:
    row = (
        PphRate.query.filter_by(is_active=True, is_default=True)
        .order_by(PphRate.sort_order.asc())
        .first()
    )
    if isinstance(row, PphRate):
        return row
    fallback = (
        PphRate.query.filter_by(is_active=True)
        .order_by(PphRate.sort_order.asc(), PphRate.rate.asc())
        .first()
    )
    return fallback if isinstance(fallback, PphRate) else None


def get_zero_pph_rate() -> Optional[PphRate]:
    """Return active 0% PPh rate for Excel staging defaults."""
    row = (
        PphRate.query.filter(
            PphRate.is_active.is_(True),
            PphRate.rate == Decimal("0.00"),
        )
        .order_by(PphRate.sort_order.asc(), PphRate.created_at.asc())
        .first()
    )
    return row if isinstance(row, PphRate) else None


def create_pph_rate(data: Dict[str, Any], user_id: Optional[uuid.UUID] = None) -> PphRate:
    name = (data.get("name") or "").strip()
    if not name:
        raise BadRequest("Nama tarif PPh wajib diisi.")

    existing = PphRate.query.filter(
        func.lower(PphRate.name) == name.lower()
    ).first()
    if existing:
        raise Conflict(f"Tarif PPh '{name}' sudah ada.")

    rate_dec = _validate_rate(data.get("rate"), "Tarif PPh (%)")
    is_active = bool(data.get("is_active", True))
    is_default = bool(data.get("is_default", False))
    try:
        sort_order = int(data.get("sort_order", 0))
    except (ValueError, TypeError) as exc:
        raise BadRequest("Urutan (sort_order) harus berupa angka.") from exc

    if is_default:
        if not is_active:
            raise BadRequest("Tarif PPh default harus berstatus aktif.")
        PphRate.query.update({"is_default": False})

    item = PphRate(
        name=name,
        rate=rate_dec,
        is_active=is_active,
        sort_order=sort_order,
        is_default=is_default,
        created_by=user_id,
    )
    db.session.add(item)
    db.session.commit()
    return item


def update_pph_rate(
    rate_id: uuid.UUID,
    data: Dict[str, Any],
) -> PphRate:
    item = db.session.get(PphRate, rate_id)
    if not item:
        raise NotFound("Tarif PPh tidak ditemukan.")

    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            raise BadRequest("Nama tarif PPh wajib diisi.")
        dup = PphRate.query.filter(
            func.lower(PphRate.name) == name.lower(),
            PphRate.id != item.id,
        ).first()
        if dup:
            raise Conflict(f"Tarif PPh '{name}' sudah ada.")
        item.name = name

    if "rate" in data:
        item.rate = _validate_rate(data.get("rate"), "Tarif PPh (%)")

    if "sort_order" in data and data.get("sort_order") is not None:
        try:
            item.sort_order = int(data["sort_order"])
        except (ValueError, TypeError) as exc:
            raise BadRequest("Urutan (sort_order) harus berupa angka.") from exc

    if "is_active" in data:
        item.is_active = bool(data["is_active"])
        if not item.is_active and item.is_default:
            item.is_default = False

    if "is_default" in data:
        want_default = bool(data["is_default"])
        if want_default:
            if not item.is_active:
                raise BadRequest("Tarif PPh default harus berstatus aktif.")
            PphRate.query.filter(PphRate.id != item.id).update({"is_default": False})
        item.is_default = want_default

    db.session.commit()
    return item


def delete_pph_rate(rate_id: uuid.UUID) -> None:
    item = db.session.get(PphRate, rate_id)
    if not item:
        raise NotFound("Tarif PPh tidak ditemukan.")

    in_use = (
        db.session.query(Promo.id).filter_by(pph_rate_id=item.id).first() is not None
        or db.session.query(PromoEntri.id).filter_by(pph_rate_id=item.id).first() is not None
        or db.session.query(ClaimProgram.id).filter_by(pph_rate_id=item.id).first() is not None
    )
    if in_use:
        raise Conflict(
            "Tarif PPh sudah digunakan pada transaksi historis. Nonaktifkan statusnya alih-alih menghapus."
        )

    db.session.delete(item)
    db.session.commit()


DEFAULT_SETTINGS = {
    "toleransi_cn": {"amount": 1.0},
    "pph_rate_default": 2.0,
    "cn_penomoran": {"prefix": "USAGE", "format": "{prefix}-{div}-{yyyy}-{seq:03d}"},
    "aging_prioritas": [
        "SELESAI",
        "SUDAH_CN_BELUM_DIPAKAI",
        "SUDAH_CLAIM_BELUM_CN",
        "BELUM_CLAIM",
    ],
}


DEFAULT_PPH_RATES = [
    {"name": "Tanpa PPh (0%)", "rate": Decimal("0.00"), "is_default": True, "sort_order": 1},
    {"name": "PPh 23 (2%)", "rate": Decimal("2.00"), "is_default": False, "sort_order": 2},
    {"name": "PPh 4(2) Sewa (10%)", "rate": Decimal("10.00"), "is_default": False, "sort_order": 3},
]


def seed_tax_settings() -> None:
    if GlobalSetting.query.filter_by(key="ppn_rate_default").first() is None:
        db.session.add(GlobalSetting(key="ppn_rate_default", value=11.0))

    has_default = PphRate.query.filter_by(is_default=True).first() is not None
    for spec in DEFAULT_PPH_RATES:
        if PphRate.query.filter_by(name=spec["name"]).first() is None:
            db.session.add(
                PphRate(
                    name=spec["name"],
                    rate=spec["rate"],
                    is_active=True,
                    sort_order=spec["sort_order"],
                    is_default=(spec["is_default"] and not has_default),
                )
            )
    db.session.commit()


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
    seed_tax_settings()
    print(f"Division settings: {created} created.")
