import io
import math
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

from app.utils.money import normalize_promo_code, quantize_money
from app.utils.normalizer import normalize_cn_no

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

_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "januari": 1,
    "feb": 2,
    "february": 2,
    "februari": 2,
    "mar": 3,
    "march": 3,
    "maret": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "mei": 5,
    "jun": 6,
    "june": 6,
    "juni": 6,
    "jul": 7,
    "july": 7,
    "juli": 7,
    "aug": 8,
    "august": 8,
    "agu": 8,
    "agt": 8,
    "agustus": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "okt": 10,
    "oktober": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
    "des": 12,
    "desember": 12,
}

_FOOTER_RE = re.compile(
    r"^(?:GRAND\s+)?(?:SUB[\s\-]?)?TOTAL\b|^JUMLAH\b", re.IGNORECASE
)


def _norm_header(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def _is_excel_error(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    return val.strip().upper() in _EXCEL_ERRORS


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _json_safe(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()[:10]
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (int, float, bool, str)):
        return val
    return str(val)


def _parse_date(val: Any) -> Tuple[Optional[str], bool]:
    """Parse Excel date/datetime or supported date strings into ISO YYYY-MM-DD.

    Returns (iso_date_or_none, has_parse_error).
    """
    if val is None:
        return None, False
    if isinstance(val, datetime):
        return val.date().isoformat(), False
    if isinstance(val, date):
        return val.isoformat(), False

    raw = str(val).strip()
    if not raw:
        return None, False
    if _is_excel_error(raw):
        return None, True

    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s].*)?$", raw)
    if m_iso:
        try:
            parsed = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            return parsed.isoformat(), False
        except ValueError:
            return None, True

    m_dmy = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?:[T\s].*)?$", raw)
    if m_dmy:
        try:
            parsed = date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
            return parsed.isoformat(), False
        except ValueError:
            return None, True

    m_named = re.match(r"^(\d{1,2})[\s-]+([A-Za-z]+)[\s-]+(\d{4})$", raw)
    if m_named:
        month = _MONTH_MAP.get(m_named.group(2).lower())
        if month:
            try:
                parsed = date(int(m_named.group(3)), month, int(m_named.group(1)))
                return parsed.isoformat(), False
            except ValueError:
                return None, True

    return None, True


def _parse_money(val: Any) -> Tuple[Optional[Decimal], bool]:
    """Parse monetary value via Decimal + quantize_money.

    Returns (quantized_decimal_or_none, has_parse_error).
    """
    if val is None or isinstance(val, bool):
        return None, False
    if isinstance(val, Decimal):
        if not val.is_finite():
            return None, True
        return quantize_money(val), False
    if isinstance(val, int):
        return quantize_money(Decimal(val)), False
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return None, True
        return quantize_money(Decimal(str(val))), False

    raw = str(val).strip()
    if not raw:
        return None, False
    if _is_excel_error(raw):
        return None, True
    if raw in ("-", "--", "–"):
        return Decimal("0.00"), False

    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()
    elif raw.endswith("-"):
        negative = True
        raw = raw[:-1].strip()

    raw = raw.lstrip()
    if raw.startswith("-"):
        negative = True
        raw = raw[1:].lstrip()
    elif raw.startswith("+"):
        raw = raw[1:].lstrip()

    raw = re.sub(r"^(?:RP\.?|IDR)\s*", "", raw, flags=re.IGNORECASE)
    raw = raw.replace(" ", "")

    if raw.startswith("-"):
        negative = True
        raw = raw[1:]
    elif raw.startswith("+"):
        raw = raw[1:]

    if not raw:
        return None, True

    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            raw = raw.replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "." in raw:
        parts = raw.split(".")
        if len(parts) > 2 or (
            len(parts) == 2 and len(parts[1]) == 3 and parts[0].isdigit()
        ):
            raw = raw.replace(".", "")

    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None, True

    if not dec.is_finite():
        return None, True

    if negative:
        dec = -abs(dec)
    return quantize_money(dec), False


def _detect_header(sheet) -> Tuple[Optional[int], Dict[str, int]]:
    """Scan rows 1..25 for the DCV payment header and map its 14 columns."""
    max_scan = min(sheet.max_row or 0, 25)
    max_col = sheet.max_column or 0

    for r_idx in range(1, max_scan + 1):
        row_vals = [
            sheet.cell(row=r_idx, column=c).value for c in range(1, max_col + 1)
        ]
        normed = [_norm_header(v) for v in row_vals]

        has_doc = any(h in ("document no", "document no.") for h in normed)
        has_dcv = any(
            h in ("dcv number", "dcv number.", "dcv no", "dcv no.") for h in normed
        )
        has_paid = any(h in ("amount paid", "paid") for h in normed)
        if not (has_doc and has_dcv and has_paid):
            continue

        col_map: Dict[str, int] = {}
        remark_indices: List[int] = []

        for idx, h in enumerate(normed):
            if not h:
                continue
            if h in ("document no", "document no.") and "no_cn" not in col_map:
                col_map["no_cn"] = idx
            elif h == "date" and "tgl_cn" not in col_map:
                col_map["tgl_cn"] = idx
            elif h == "vendor" and "vendor" not in col_map:
                col_map["vendor"] = idx
            elif (
                h in ("cn number", "cn number.", "cn no", "cn no.")
                and "cn_number_alias" not in col_map
            ):
                col_map["cn_number_alias"] = idx
            elif h == "transfer account" and "transfer_account" not in col_map:
                col_map["transfer_account"] = idx
            elif h == "amount paid" and "header_amount_paid" not in col_map:
                col_map["header_amount_paid"] = idx
            elif (
                h in ("dcv number", "dcv number.", "dcv no", "dcv no.")
                and "no_claim" not in col_map
            ):
                col_map["no_claim"] = idx
            elif h == "dcv date" and "dcv_date" not in col_map:
                col_map["dcv_date"] = idx
            elif h in ("remark", "remarks"):
                remark_indices.append(idx)
            elif h == "amount" and "amount" not in col_map:
                col_map["amount"] = idx
            elif h == "paid" and "nominal_klaim" not in col_map:
                col_map["nominal_klaim"] = idx
            elif h == "adjustment" and "adjustment" not in col_map:
                col_map["adjustment"] = idx
            elif (
                h in ("adj account", "adj. account", "adjustment account")
                and "adj_account" not in col_map
            ):
                col_map["adj_account"] = idx

        if len(remark_indices) >= 2:
            col_map["header_remark"] = remark_indices[0]
            col_map["line_remark"] = remark_indices[-1]
        elif len(remark_indices) == 1:
            col_map["line_remark"] = remark_indices[0]

        return r_idx, col_map

    return None, {}


def _matches_footer(val: Any) -> bool:
    if val is None or isinstance(val, (datetime, date, int, float, Decimal)):
        return False
    text = str(val).strip()
    return bool(text and _FOOTER_RE.match(text))


def _is_footer_row(mapped: Dict[str, Any]) -> bool:
    no_cn = _clean_str(mapped.get("no_cn"))
    no_claim = _clean_str(mapped.get("no_claim"))
    if _matches_footer(no_cn) or _matches_footer(no_claim):
        return True
    if no_cn and no_claim:
        return False
    for key in (
        "no_cn",
        "tgl_cn",
        "vendor",
        "cn_number_alias",
        "transfer_account",
        "no_claim",
        "dcv_date",
    ):
        if _matches_footer(mapped.get(key)):
            return True
    return False


def parse_dcv_payment_excel(
    file_bytes: bytes,
    filename: str = "",
    default_jenis: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse PEMBAYARAN_DCV Excel workbook supporting FFI 1:N (TF) and non-FFI 1:1 (CN)."""
    resolved_jenis = (
        (str(default_jenis) if default_jenis is not None else "").strip().upper()
    )
    if resolved_jenis not in ("CN", "TF"):
        raise ValueError("Jenis pembayaran wajib diisi ('CN' atau 'TF').")

    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    try:
        sheet = wb.active
        if sheet is None:
            raise ValueError("File Excel tidak memiliki sheet yang aktif.")

        header_row, col_map = _detect_header(sheet)
        if header_row is None or "no_cn" not in col_map or "no_claim" not in col_map:
            raise ValueError(
                "Header format Pembayaran DCV (Document No / DCV Number / Amount Paid / Paid) tidak dikenali."
            )

        max_col = sheet.max_column or 0
        raw_entries: List[Dict[str, Any]] = []
        skipped_footer_rows = 0
        current_header: Optional[Dict[str, Any]] = None

        for r_idx in range(header_row + 1, (sheet.max_row or 0) + 1):
            row_vals = [
                sheet.cell(row=r_idx, column=c).value for c in range(1, max_col + 1)
            ]
            if all(v is None or str(v).strip() == "" for v in row_vals):
                continue

            mapped: Dict[str, Any] = {
                field: (row_vals[c_idx] if c_idx < len(row_vals) else None)
                for field, c_idx in col_map.items()
            }

            if _is_footer_row(mapped):
                skipped_footer_rows += 1
                continue

            raw_no_cn = _clean_str(mapped.get("no_cn"))
            raw_no_claim = _clean_str(mapped.get("no_claim"))
            tgl_cn_str, tgl_err = _parse_date(mapped.get("tgl_cn"))
            raw_vendor = _clean_str(mapped.get("vendor")) or None
            raw_cn_alias = _clean_str(mapped.get("cn_number_alias")) or None
            raw_tf_acc = _clean_str(mapped.get("transfer_account")) or None
            amt_paid_dec, amt_paid_err = _parse_money(mapped.get("header_amount_paid"))
            raw_header_remark = _clean_str(mapped.get("header_remark")) or None
            raw_dcv_date_iso, _ = _parse_date(mapped.get("dcv_date"))
            raw_dcv_date = raw_dcv_date_iso or (
                _clean_str(mapped.get("dcv_date")) or None
            )
            amount_dec, amount_err = _parse_money(mapped.get("amount"))
            paid_dec, paid_err = _parse_money(mapped.get("nominal_klaim"))
            adj_dec, adj_err = _parse_money(mapped.get("adjustment"))
            raw_adj_acc = _clean_str(mapped.get("adj_account")) or None
            raw_line_remark = _clean_str(mapped.get("line_remark")) or None

            # Support both repeated header rows and forward-fill when Document No is blank.
            if raw_no_cn and not _is_excel_error(raw_no_cn):
                no_cn_norm = normalize_cn_no(raw_no_cn)
                if current_header is None or current_header["no_cn_norm"] != no_cn_norm:
                    current_header = {
                        "no_cn": raw_no_cn,
                        "no_cn_norm": no_cn_norm,
                        "tgl_cn": tgl_cn_str,
                        "vendor": raw_vendor,
                        "cn_number_alias": raw_cn_alias,
                        "transfer_account": raw_tf_acc,
                        "header_amount_paid": amt_paid_dec,
                        "header_remark": raw_header_remark,
                    }
                else:
                    if tgl_cn_str and not current_header["tgl_cn"]:
                        current_header["tgl_cn"] = tgl_cn_str
                    if raw_vendor and not current_header["vendor"]:
                        current_header["vendor"] = raw_vendor
                    if raw_cn_alias and not current_header["cn_number_alias"]:
                        current_header["cn_number_alias"] = raw_cn_alias
                    if raw_tf_acc and not current_header["transfer_account"]:
                        current_header["transfer_account"] = raw_tf_acc
                    if (
                        amt_paid_dec is not None
                        and amt_paid_dec > Decimal("0.00")
                        and current_header["header_amount_paid"] is None
                    ):
                        current_header["header_amount_paid"] = amt_paid_dec
                    if raw_header_remark and not current_header["header_remark"]:
                        current_header["header_remark"] = raw_header_remark
            elif not raw_no_cn and current_header is not None:
                raw_no_cn = current_header["no_cn"]
                no_cn_norm = current_header["no_cn_norm"]
                if not tgl_cn_str and not tgl_err:
                    tgl_cn_str = current_header["tgl_cn"]
                if not raw_vendor:
                    raw_vendor = current_header["vendor"]
                if not raw_cn_alias:
                    raw_cn_alias = current_header["cn_number_alias"]
                if not raw_tf_acc:
                    raw_tf_acc = current_header["transfer_account"]
                if amt_paid_dec is None and not amt_paid_err:
                    amt_paid_dec = current_header["header_amount_paid"]
                if not raw_header_remark:
                    raw_header_remark = current_header["header_remark"]
            else:
                no_cn_norm = ""

            excel_err_cols = [k for k, v in mapped.items() if _is_excel_error(v)]

            raw_entries.append(
                {
                    "row_index": r_idx,
                    "no_cn": raw_no_cn,
                    "no_cn_norm": no_cn_norm,
                    "tgl_cn": tgl_cn_str,
                    "vendor": raw_vendor,
                    "cn_number_alias": raw_cn_alias,
                    "transfer_account": raw_tf_acc,
                    "_amt_paid_dec": amt_paid_dec,
                    "no_claim": raw_no_claim,
                    "no_claim_norm": normalize_promo_code(raw_no_claim),
                    "dcv_date": raw_dcv_date,
                    "header_remark": raw_header_remark,
                    "amount": float(amount_dec) if amount_dec is not None else None,
                    "_paid_dec": paid_dec,
                    "adjustment": float(adj_dec) if adj_dec is not None else None,
                    "adj_account": raw_adj_acc,
                    "line_remark": raw_line_remark,
                    "excel_error_fields": excel_err_cols,
                    "_excel_err_cols": excel_err_cols,
                    "_tgl_err": tgl_err,
                    "_amt_paid_err": amt_paid_err,
                    "_amount_err": amount_err,
                    "_paid_err": paid_err,
                    "_adj_err": adj_err,
                    "raw_data": {k: _json_safe(v) for k, v in mapped.items()},
                }
            )

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for entry in raw_entries:
            key = entry["no_cn_norm"]
            if key:
                grouped.setdefault(key, []).append(entry)

        # Harmonize group-level header values, compute nominal_klaim/sum_paid/total_cn, and validate.
        for key, grp in grouped.items():
            group_size = len(grp)
            grp_tgl_cn = next((e["tgl_cn"] for e in grp if e["tgl_cn"]), None)
            grp_vendor = next((e["vendor"] for e in grp if e["vendor"]), None)
            grp_alias = next(
                (e["cn_number_alias"] for e in grp if e["cn_number_alias"]), None
            )
            grp_tf_acc = next(
                (e["transfer_account"] for e in grp if e["transfer_account"]), None
            )
            grp_header_remark = next(
                (e["header_remark"] for e in grp if e["header_remark"]), None
            )
            grp_amt_paid = next(
                (
                    e["_amt_paid_dec"]
                    for e in grp
                    if e["_amt_paid_dec"] is not None
                    and e["_amt_paid_dec"] > Decimal("0.00")
                ),
                next(
                    (e["_amt_paid_dec"] for e in grp if e["_amt_paid_dec"] is not None),
                    None,
                ),
            )
            grp_jenis = resolved_jenis

            for e in grp:
                if not e["tgl_cn"] and not e["_tgl_err"]:
                    e["tgl_cn"] = grp_tgl_cn
                if not e["vendor"]:
                    e["vendor"] = grp_vendor
                if not e["cn_number_alias"]:
                    e["cn_number_alias"] = grp_alias
                if not e["transfer_account"]:
                    e["transfer_account"] = grp_tf_acc
                if not e["header_remark"]:
                    e["header_remark"] = grp_header_remark

                paid = e["_paid_dec"]
                if (
                    group_size == 1
                    and (paid is None or paid == Decimal("0.00"))
                    and grp_amt_paid is not None
                    and grp_amt_paid > Decimal("0.00")
                ):
                    e["_nom_dec"] = grp_amt_paid
                else:
                    e["_nom_dec"] = paid

            sum_paid_dec = quantize_money(
                sum(
                    (e["_nom_dec"] for e in grp if e["_nom_dec"] is not None),
                    Decimal("0.00"),
                )
            )
            total_cn_dec = (
                grp_amt_paid
                if (grp_amt_paid is not None and grp_amt_paid > Decimal("0.00"))
                else sum_paid_dec
            )

            has_explicit_amt_paid = bool(
                grp_amt_paid is not None and grp_amt_paid > Decimal("0.00")
            )
            for e in grp:
                e["header_amount_paid"] = (
                    float(grp_amt_paid) if grp_amt_paid is not None else None
                )
                e["has_explicit_amount_paid"] = has_explicit_amt_paid
                e["nominal_klaim"] = (
                    float(e["_nom_dec"]) if e["_nom_dec"] is not None else None
                )
                e["sum_paid"] = float(sum_paid_dec)
                e["total_cn"] = float(total_cn_dec)
                e["group_size"] = group_size
                e["jenis"] = grp_jenis

        entries: List[Dict[str, Any]] = []
        parsed_rows_count = 0
        error_rows_count = 0

        for e in raw_entries:
            if not e["no_cn_norm"]:
                paid = e["_paid_dec"]
                amt_paid = e["_amt_paid_dec"]
                nom = paid if paid is not None else amt_paid
                e["header_amount_paid"] = (
                    float(amt_paid) if amt_paid is not None else None
                )
                e["has_explicit_amount_paid"] = bool(
                    amt_paid is not None and amt_paid > Decimal("0.00")
                )
                e["nominal_klaim"] = float(nom) if nom is not None else None
                e["sum_paid"] = float(nom) if nom is not None else 0.0
                e["total_cn"] = float(amt_paid or nom or Decimal("0.00"))
                e["group_size"] = 1
                e["jenis"] = resolved_jenis

            err_msg: Optional[str] = None
            if e["_excel_err_cols"]:
                err_msg = f"Terdapat error Excel ({', '.join(e['_excel_err_cols'])}) pada baris ini."
            elif not e["no_cn"] or not e["no_cn_norm"]:
                err_msg = "Document No wajib diisi."
            elif e["_tgl_err"] or not e["tgl_cn"]:
                err_msg = (
                    "Tanggal pembayaran (Date) wajib diisi dan berformat tanggal valid."
                )
            elif (
                e["_paid_err"]
                or e["_amt_paid_err"]
                or e["_amount_err"]
                or e["_adj_err"]
            ):
                err_msg = "Format nominal pada baris ini tidak valid."
            elif e["nominal_klaim"] is None or Decimal(
                str(e["nominal_klaim"])
            ) <= Decimal("0.00"):
                err_msg = "Nominal Paid harus lebih dari 0."

            if err_msg:
                e["row_status"] = "ERROR"
                e["error_message"] = err_msg
                error_rows_count += 1
            else:
                e["row_status"] = "OK"
                e["error_message"] = None
                parsed_rows_count += 1

            cleaned = {k: v for k, v in e.items() if not k.startswith("_")}
            entries.append(cleaned)

        return {
            "file_type": "PEMBAYARAN_DCV",
            "entries": entries,
            "summary": {
                "filename": filename,
                "source_sheet": sheet.title,
                "total_rows": len(entries),
                "parsed_rows": parsed_rows_count,
                "error_rows": error_rows_count,
                "total_groups": len(grouped),
                "skipped_footer_rows": skipped_footer_rows,
            },
        }
    finally:
        wb.close()
