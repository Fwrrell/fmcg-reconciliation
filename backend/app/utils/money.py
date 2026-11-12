import re
from decimal import ROUND_HALF_UP, Decimal


def calculate_dpp(
    gross: float | Decimal, is_ppn_included: bool, ppn_rate: float | Decimal = 11.0
) -> float:
    gross_dec = Decimal(str(gross))
    rate_dec = Decimal(str(ppn_rate))

    if is_ppn_included:
        dpp = gross_dec / (Decimal("1") + (rate_dec / Decimal("100")))
    else:
        dpp = gross_dec

    return float(dpp.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def normalize_promo_code(code: str) -> str:
    if not code:
        return ""

    normalized = code.strip().casefold()
    normalized = re.sub(r"[\/\.\-\s_]+", "", normalized)

    return normalized
