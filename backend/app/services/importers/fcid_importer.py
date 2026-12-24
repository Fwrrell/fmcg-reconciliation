import io
import math
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

from app.utils.money import quantize_money

_EXCEL_ERRORS = {
    "#N/A",
    "#VALUE!",
    "#REF!",
    "#DIV/0!",
    "#NAME?",
    "#NUM!",
    "#NULL!",
    "#GETTING_DATA",
    "#SPILL!",
    "#CALC!",
}

_LEGACY_BUDGET_KEYS = ("promobudgethard", "budgethard", "budgetgross", "budget")
_LEGACY_BUDGET_LABELS = {
    "promobudgethard": "promo_budget_hard",
    "budgethard": "budget_hard",
    "budgetgross": "budget_gross",
    "budget": "budget",
}


def _clean_header_key(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"[^a-z0-9]", "", str(val).strip().lower())


def _is_excel_error(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    return val.strip().upper() in _EXCEL_ERRORS


def _parse_num(val: Any) -> Optional[Decimal]:
    """Parse numeric cell values safely across native numbers and formatted strings."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, Decimal):
        if not val.is_finite():
            return None
        return quantize_money(val)
    if isinstance(val, int):
        return quantize_money(Decimal(val))
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None
        return quantize_money(Decimal(str(val)))

    raw = str(val).strip()
    if not raw or _is_excel_error(raw):
        return None
    if raw in ("-", "--", "–"):
        return Decimal("0.00")

    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()
    elif raw.endswith("-"):
        negative = True
        raw = raw[:-1].strip()

    raw = re.sub(r"^(?:RP|IDR)\s*", "", raw, flags=re.IGNORECASE)
    raw = raw.replace(" ", "")

    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            # Indonesian format: 1.250.000,50
            raw = raw.replace(".", "").replace(",", ".")
        else:
            # US/ERP format: 1,250,000.50
            raw = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2) and parts[0].lstrip("-").isdigit():
            raw = raw.replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "." in raw:
        parts = raw.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and parts[0].lstrip("-").isdigit()):
            raw = raw.replace(".", "")

    try:
        dec = Decimal(raw)
        if not dec.is_finite():
            return None
    except (InvalidOperation, ValueError):
        return None

    if negative:
        dec = -abs(dec)
    return quantize_money(dec)


def _format_date(val: Any) -> Optional[str]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")

    ds = str(val).strip()
    m_iso = re.search(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})", ds)
    if m_iso:
        parts = re.split(r"[-/]", m_iso.group(1))
        return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"

    m_dmy = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", ds)
    if m_dmy:
        return f"{int(m_dmy.group(3)):04d}-{int(m_dmy.group(2)):02d}-{int(m_dmy.group(1)):02d}"

    return ds[:10]


def _resolve_effective_jenis(jenis_promo: Optional[str], filename: str) -> str:
    if jenis_promo and str(jenis_promo).strip():
        return str(jenis_promo).strip().upper()
    upper_name = (filename or "").upper()
    if "KAS" in upper_name or "CASH" in upper_name:
        return "CASH"
    return "ON_INVOICE"


def _resolve_budget_column(
    headers: Dict[str, int],
    effective_jenis: str,
) -> Tuple[Optional[int], Optional[str]]:
    """Resolve the budget column once at the header level so empty values never leak across columns."""
    if effective_jenis == "ON_INVOICE" and "promoclaimamount" in headers:
        return headers["promoclaimamount"], "promo_claim_amount"

    if effective_jenis == "CASH" and "promoclaimbalance" in headers:
        return headers["promoclaimbalance"], "promo_claim_balance"

    for key in _LEGACY_BUDGET_KEYS:
        if key in headers:
            return headers[key], _LEGACY_BUDGET_LABELS[key]

    return None, None


def parse_fcid_excel(
    file_bytes: bytes,
    filename: str = "",
    jenis_promo: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse principal Monitoring FCID Excel files into Master Promo staging rows.

    - ON_INVOICE uses ``promo_claim_amount`` as budget (falls back to legacy hard budget
      headers only when ``promo_claim_amount`` is absent from the sheet header).
    - CASH uses ``promo_claim_balance`` as budget (falls back to legacy hard budget
      headers only when ``promo_claim_balance`` is absent from the sheet header).
    - All Monitoring FCID amounts are DPP / non-PPN (``is_ppn_included=False``).
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    try:
        sheet = wb.active
        if sheet is None:
            raise ValueError("File Excel tidak memiliki sheet yang aktif.")

        effective_jenis = _resolve_effective_jenis(jenis_promo, filename)

        headers: Dict[str, int] = {}
        header_row_idx = 1
        for r_idx in range(1, min(30, (sheet.max_row or 0) + 1)):
            row_vals = [
                str(sheet.cell(row=r_idx, column=c).value or "").strip()
                for c in range(1, (sheet.max_column or 0) + 1)
            ]
            cleaned_row = [_clean_header_key(v) for v in row_vals]
            has_code = any(
                "promotioncode" in k or "kodepromo" in k or "promoid" in k
                for k in cleaned_row
            )
            if has_code:
                header_row_idx = r_idx
                for c_idx, clean_key in enumerate(cleaned_row, start=1):
                    if clean_key and clean_key not in headers:
                        headers[clean_key] = c_idx
                break

        def get_cell(r_idx: int, *keys: str) -> Optional[Any]:
            for k in keys:
                clean_k = _clean_header_key(k)
                if clean_k in headers:
                    col = headers[clean_k]
                    val = sheet.cell(row=r_idx, column=col).value
                    if val is not None:
                        return val
            return None

        budget_col_idx, budget_source_col = _resolve_budget_column(headers, effective_jenis)

        promos: List[Dict[str, Any]] = []

        for r_idx in range(header_row_idx + 1, (sheet.max_row or 0) + 1):
            raw_code = get_cell(
                r_idx, "promotioncode", "kodepromo", "promoid", "code", "kodeaju"
            )
            raw_desc = get_cell(
                r_idx, "promotiondesc", "promodesc", "namapromo", "programdesc", "namaprogram"
            )
            raw_start = get_cell(
                r_idx, "promostartdate", "startdate", "periodeawal", "start"
            )
            raw_end = get_cell(
                r_idx, "promoenddate", "enddate", "periodeakhir", "end"
            )
            raw_soft = get_cell(r_idx, "promobudgetsoft", "budgetsoft")
            raw_claim_amount = get_cell(r_idx, "promoclaimamount")
            raw_claim_balance = get_cell(r_idx, "promoclaimbalance")
            raw_hard = get_cell(r_idx, *_LEGACY_BUDGET_KEYS)

            if not raw_code and not raw_desc:
                continue
            if raw_code and ("total" in str(raw_code).lower() or "report" in str(raw_code).lower()):
                continue

            kode = str(raw_code).strip() if raw_code else f"ON-INV-{len(promos) + 1}"
            nama = str(raw_desc).strip() if raw_desc else f"Promo {effective_jenis} {kode}"

            start_str = _format_date(raw_start)
            end_str = _format_date(raw_end)

            raw_selected_budget = (
                sheet.cell(row=r_idx, column=budget_col_idx).value
                if budget_col_idx is not None
                else None
            )
            selected_budget_dec = _parse_num(raw_selected_budget)
            budget_soft_dec = _parse_num(raw_soft)
            claim_amount_dec = _parse_num(raw_claim_amount)
            claim_balance_dec = _parse_num(raw_claim_balance)
            hard_dec = _parse_num(raw_hard)

            has_positive_budget = (
                selected_budget_dec is not None and selected_budget_dec > Decimal("0.00")
            )
            budget_val = float(selected_budget_dec) if has_positive_budget else None
            budget_soft_val = (
                float(budget_soft_dec)
                if budget_soft_dec is not None and budget_soft_dec > Decimal("0.00")
                else None
            )

            raw_row = {
                "promotion_code": kode,
                "promotion_desc": nama,
                "promo_start_date": start_str,
                "promo_end_date": end_str,
                "promo_claim_amount": float(claim_amount_dec) if claim_amount_dec is not None else None,
                "promo_claim_balance": float(claim_balance_dec) if claim_balance_dec is not None else None,
                "promo_budget_hard": float(hard_dec) if hard_dec is not None else None,
                "promo_budget_soft": budget_soft_val,
                "budget_source_column": budget_source_col,
                "selected_budget_raw": float(selected_budget_dec) if selected_budget_dec is not None else None,
            }

            promos.append({
                "row_index": len(promos) + 1,
                "kode_promo": kode,
                "nama_promo": nama,
                "jenis_promo": effective_jenis,
                "periode_start": start_str,
                "periode_end": end_str,
                "periode_type": "RANGE" if start_str and end_str else "MONTH",
                "ppn_type": "PPN_KELUARAN",
                "is_ppn_included": False,
                "pph_rate": 0.0,
                "pph_amount": 0.0,
                "budget_gross": budget_val,
                "budget_dpp": budget_val,
                "budget_soft": budget_soft_val,
                "is_budget_locked": has_positive_budget,
                "budget_source_column": budget_source_col,
                "budget_warning": not has_positive_budget,
                "raw_data": raw_row,
            })

        total_budget = sum((p["budget_gross"] or 0.0) for p in promos)

        return {
            "file_type": "PROMO_FCID",
            "master_promos": promos,
            "entries": [],  # FCID Monitoring only produces Master Promo records
            "summary": {
                "total_promos": len(promos),
                "total_budget": total_budget,
                "source_sheet": sheet.title,
                "jenis_promo": effective_jenis,
                "budget_source_column": budget_source_col,
            },
        }
    finally:
        wb.close()
