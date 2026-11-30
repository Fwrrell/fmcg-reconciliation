import re
from decimal import ROUND_HALF_UP, Decimal

_TWO_PLACES = Decimal("0.01")


def _to_decimal(value) -> Decimal:
    # None is treated as zero: callers pass optional amounts that may be absent.
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def quantize_money(value) -> Decimal:
    return _to_decimal(value).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_dpp(
    gross, is_ppn_included: bool, ppn_rate=Decimal("11.00")
) -> Decimal:
    gross_dec = _to_decimal(gross)
    rate_dec = _to_decimal(ppn_rate)

    if is_ppn_included:
        dpp = gross_dec / (Decimal("1") + (rate_dec / Decimal("100")))
    else:
        dpp = gross_dec

    return quantize_money(dpp)


def total_claim(dpp, ppn_amount, pph_amount) -> Decimal:
    dpp_dec = _to_decimal(dpp)
    ppn_dec = _to_decimal(ppn_amount)
    pph_dec = _to_decimal(pph_amount)

    return quantize_money(dpp_dec + ppn_dec - pph_dec)


def selisih_cn(nominal_cn_alokasi, claim_total) -> Decimal:
    nominal_dec = _to_decimal(nominal_cn_alokasi)
    claim_dec = _to_decimal(claim_total)

    return quantize_money(nominal_dec - claim_dec)


def status_selisih(selisih, toleransi) -> str:
    selisih_dec = _to_decimal(selisih)
    tol = _to_decimal(toleransi)

    if abs(selisih_dec) < tol:
        return "PEMBULATAN"
    if abs(selisih_dec) <= tol:
        return "LUAR_BIASA"
    if selisih_dec > tol:
        return "LEBIH"

    return "KURANG"


def status_pembayaran_cn(total_terpakai, total_cn, toleransi) -> str:
    terpakai = _to_decimal(total_terpakai)
    cn = _to_decimal(total_cn)
    tol = _to_decimal(toleransi)

    if terpakai == 0:
        return "BELUM_DIPAKAI"
    if abs(terpakai - cn) <= tol:
        return "TERPAKAI_PENUH"
    if terpakai > cn + tol:
        return "LEBIH_PAKAI"

    return "SEBAGIAN"


def normalize_promo_code(code: str) -> str:
    if not code:
        return ""

    normalized = code.strip().casefold()
    normalized = re.sub(r"[\/\.\-\s_]+", "", normalized)

    return normalized
