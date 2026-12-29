import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, Literal, Optional

_TWO_PLACES = Decimal("0.01")
_HUNDRED = Decimal("100")

PpnType = Literal[
    "PPN_KELUARAN",
    "PPN_MASUKAN",
    "PPN_DIRECT",
    "TANPA_PPN",
    "PPN_MASUKAN_SELL_OUT_FFI",
]
ALLOWED_PPN_TYPES = (
    "PPN_KELUARAN",
    "PPN_MASUKAN",
    "PPN_DIRECT",
    "TANPA_PPN",
    "PPN_MASUKAN_SELL_OUT_FFI",
)
PPN_INCLUSIVE_TYPES = ("PPN_MASUKAN", "PPN_DIRECT")
PPN_TYPE_LABELS: Dict[str, str] = {
    "PPN_KELUARAN": "PPN Keluaran",
    "PPN_MASUKAN": "PPN Masukan",
    "PPN_DIRECT": "PPN Direct",
    "TANPA_PPN": "Tanpa PPN",
    "PPN_MASUKAN_SELL_OUT_FFI": "PPN Masukan Sell Out FFI",
}


def is_ppn_inclusive_type(ppn_type: Optional[str]) -> bool:
    """Return True only when input/kwitansi amounts already include PPN."""
    return ppn_type in PPN_INCLUSIVE_TYPES


def format_ppn_type_label(ppn_type: Optional[str]) -> str:
    if not ppn_type:
        return ""
    if ppn_type == "MIXED":
        return "MIXED"
    return PPN_TYPE_LABELS.get(ppn_type, ppn_type)


@dataclass(frozen=True)
class TaxBreakdown:
    """Normalized tax breakdown computed centrally with Decimal ROUND_HALF_UP."""

    input_amount: Decimal
    ppn_type: str
    ppn_rate: Decimal
    pph_rate: Decimal
    dpp: Decimal
    ppn_included_info: Decimal
    ppn_claim: Decimal
    pph_amount: Decimal
    claim_total: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            "input_amount": float(self.input_amount),
            "ppn_type": self.ppn_type,
            "ppn_rate": float(self.ppn_rate),
            "pph_rate": float(self.pph_rate),
            "dpp": float(self.dpp),
            "ppn_included_info": float(self.ppn_included_info),
            "ppn_claim": float(self.ppn_claim),
            "pph_amount": float(self.pph_amount),
            "claim_total": float(self.claim_total),
        }


def _to_decimal(value) -> Decimal:
    # None is treated as zero: callers pass optional amounts that may be absent.
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def quantize_money(value) -> Decimal:
    return _to_decimal(value).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _validate_tax_inputs(
    amount, ppn_type: str, ppn_rate, pph_rate
) -> tuple[Decimal, Decimal, Decimal]:
    if ppn_type not in ALLOWED_PPN_TYPES:
        raise ValueError(f"Jenis PPN tidak valid: {ppn_type}")
    amt = quantize_money(amount)
    if amt < Decimal("0.00"):
        raise ValueError("Nominal tidak boleh negatif.")
    ppn_r = quantize_money(ppn_rate)
    pph_r = quantize_money(pph_rate)
    if ppn_r < Decimal("0.00") or ppn_r > _HUNDRED:
        raise ValueError("Tarif PPN harus antara 0% dan 100%.")
    if pph_r < Decimal("0.00") or pph_r > _HUNDRED:
        raise ValueError("Tarif PPh harus antara 0% dan 100%.")
    return amt, ppn_r, pph_r


def _reverse_split_rumus_2(
    amount: Decimal, ppn_rate: Decimal, pph_rate: Decimal
) -> Decimal:
    """Split inclusive amount back to DPP using Rumus 2: amount / (1 + PPN% - PPh%).

    Isolated in one function so client revisions to PPN_MASUKAN / PPN_DIRECT
    reverse-splitting require changing only this helper.
    """
    divisor = Decimal("1") + (ppn_rate - pph_rate) / _HUNDRED
    if divisor <= Decimal("0"):
        raise ValueError("Kombinasi tarif PPN dan PPh menghasilkan pembagi <= 0.")
    return quantize_money(amount / divisor)


def calculate_tax_breakdown(
    amount,
    ppn_type: str,
    ppn_rate=Decimal("11.00"),
    pph_rate=Decimal("0.00"),
) -> TaxBreakdown:
    """Compute DPP, PPN info, PPN claim, PPh, and Claim total from an input/kwitansi amount."""
    amt, ppn_r, pph_r = _validate_tax_inputs(amount, ppn_type, ppn_rate, pph_rate)

    if ppn_type == "TANPA_PPN":
        dpp = amt
        pph_val = quantize_money(dpp * pph_r / _HUNDRED)
        claim_total = quantize_money(dpp - pph_val)
        return TaxBreakdown(
            input_amount=amt,
            ppn_type=ppn_type,
            ppn_rate=Decimal("0.00"),
            pph_rate=pph_r,
            dpp=dpp,
            ppn_included_info=Decimal("0.00"),
            ppn_claim=Decimal("0.00"),
            pph_amount=pph_val,
            claim_total=claim_total,
        )

    if ppn_type in ("PPN_KELUARAN", "PPN_MASUKAN_SELL_OUT_FFI"):
        dpp = amt
        ppn_val = quantize_money(dpp * ppn_r / _HUNDRED)
        pph_val = quantize_money(dpp * pph_r / _HUNDRED)
        claim_total = quantize_money(dpp + ppn_val - pph_val)
        return TaxBreakdown(
            input_amount=amt,
            ppn_type=ppn_type,
            ppn_rate=ppn_r,
            pph_rate=pph_r,
            dpp=dpp,
            ppn_included_info=ppn_val,
            ppn_claim=ppn_val,
            pph_amount=pph_val,
            claim_total=claim_total,
        )

    if ppn_type == "PPN_MASUKAN":
        dpp = _reverse_split_rumus_2(amt, ppn_r, pph_r)
        ppn_val = quantize_money(dpp * ppn_r / _HUNDRED)
        pph_val = quantize_money(dpp * pph_r / _HUNDRED)
        claim_total = quantize_money(dpp + ppn_val - pph_val)
        return TaxBreakdown(
            input_amount=amt,
            ppn_type=ppn_type,
            ppn_rate=ppn_r,
            pph_rate=pph_r,
            dpp=dpp,
            ppn_included_info=ppn_val,
            ppn_claim=ppn_val,
            pph_amount=pph_val,
            claim_total=claim_total,
        )

    # PPN_DIRECT: input already includes PPN (and PPh if any); Claim adds zero PPN
    # so claim_total equals the input/kwitansi amount while budget tracks DPP.
    dpp = _reverse_split_rumus_2(amt, ppn_r, pph_r)
    ppn_info = quantize_money(dpp * ppn_r / _HUNDRED)
    pph_val = quantize_money(dpp * pph_r / _HUNDRED)
    return TaxBreakdown(
        input_amount=amt,
        ppn_type=ppn_type,
        ppn_rate=ppn_r,
        pph_rate=pph_r,
        dpp=dpp,
        ppn_included_info=ppn_info,
        ppn_claim=Decimal("0.00"),
        pph_amount=pph_val,
        claim_total=amt,
    )


def calculate_claim_from_dpp(
    dpp_amount,
    ppn_type: str,
    ppn_rate=Decimal("11.00"),
    pph_rate=Decimal("0.00"),
) -> TaxBreakdown:
    """Compute Claim tax components from a pure DPP program amount."""
    dpp, ppn_r, pph_r = _validate_tax_inputs(dpp_amount, ppn_type, ppn_rate, pph_rate)

    if ppn_type == "TANPA_PPN":
        pph_val = quantize_money(dpp * pph_r / _HUNDRED)
        claim_total = quantize_money(dpp - pph_val)
        return TaxBreakdown(
            input_amount=dpp,
            ppn_type=ppn_type,
            ppn_rate=Decimal("0.00"),
            pph_rate=pph_r,
            dpp=dpp,
            ppn_included_info=Decimal("0.00"),
            ppn_claim=Decimal("0.00"),
            pph_amount=pph_val,
            claim_total=claim_total,
        )

    ppn_info = quantize_money(dpp * ppn_r / _HUNDRED)
    pph_val = quantize_money(dpp * pph_r / _HUNDRED)

    if ppn_type == "PPN_DIRECT":
        # Reconstruct inclusive nett kwitansi value; Claim bills no extra PPN.
        claim_total = quantize_money(dpp + ppn_info - pph_val)
        return TaxBreakdown(
            input_amount=claim_total,
            ppn_type=ppn_type,
            ppn_rate=ppn_r,
            pph_rate=pph_r,
            dpp=dpp,
            ppn_included_info=ppn_info,
            ppn_claim=Decimal("0.00"),
            pph_amount=pph_val,
            claim_total=claim_total,
        )

    claim_total = quantize_money(dpp + ppn_info - pph_val)
    return TaxBreakdown(
        input_amount=dpp,
        ppn_type=ppn_type,
        ppn_rate=ppn_r,
        pph_rate=pph_r,
        dpp=dpp,
        ppn_included_info=ppn_info,
        ppn_claim=ppn_info,
        pph_amount=pph_val,
        claim_total=claim_total,
    )


def budget_gross_from_tax_breakdown(bd: TaxBreakdown) -> Decimal:
    """Return canonical budget_gross matching the Promo tax type's input convention."""
    return bd.claim_total if is_ppn_inclusive_type(bd.ppn_type) else bd.dpp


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
