import io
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

_POSITIONAL_FIELDS = [
    "br",
    "account",
    "account_name",
    "document_number",
    "reference",
    "document_header_text",
    "text",
    "total",
]


def _norm_header(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def _is_excel_error(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    cleaned = val.strip().upper()
    return cleaned in _EXCEL_ERRORS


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


def _parse_date_from_cell(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val

    text = str(val).strip()
    if not text:
        return None

    # Match "<DD> <Month> <YYYY>" e.g. "Schedule : Monday, 15 May 2026"
    m_named = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
    if m_named:
        day = int(m_named.group(1))
        month_key = m_named.group(2).lower()
        year = int(m_named.group(3))
        month = _MONTH_MAP.get(month_key)
        if month:
            try:
                return date(year, month, day)
            except ValueError:
                pass

    m_iso = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass

    m_dmy = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", text)
    if m_dmy:
        try:
            return date(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        except ValueError:
            pass

    return None


def _parse_signed_decimal(val: Any) -> Optional[Decimal]:
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, Decimal):
        return quantize_money(val)
    if isinstance(val, (int, float)):
        return quantize_money(Decimal(str(val)))

    raw = str(val).strip()
    if not raw or _is_excel_error(raw):
        return None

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
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            raw = raw.replace(",", ".")
        else:
            raw = raw.replace(",", "")

    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None

    if negative:
        dec = -abs(dec)
    return quantize_money(dec)


def _match_header_row(row_vals: Tuple[Any, ...]) -> Optional[Dict[str, int]]:
    normed = [_norm_header(v) for v in row_vals]

    has_br = any(h == "br" or h.startswith("br ") or h.startswith("br.") or h == "br4" for h in normed)
    has_account = any(h == "account" for h in normed)
    has_reference = any(h == "reference" for h in normed)
    has_total = any(h == "total" or h.startswith("total ") for h in normed)

    if not (has_br and has_account and has_reference and has_total):
        return None

    col_map: Dict[str, int] = {}
    for idx, h in enumerate(normed):
        if not h:
            continue
        if (h == "br" or h.startswith("br ") or h.startswith("br.") or h == "br4") and "br" not in col_map:
            col_map["br"] = idx
        elif h == "account" and "account" not in col_map:
            col_map["account"] = idx
        elif h in ("account name", "accountname") and "account_name" not in col_map:
            col_map["account_name"] = idx
        elif h in ("document number", "doc number", "document no", "doc no") and "document_number" not in col_map:
            col_map["document_number"] = idx
        elif h == "reference" and "reference" not in col_map:
            col_map["reference"] = idx
        elif h in ("document header text", "doc header text", "header text") and "document_header_text" not in col_map:
            col_map["document_header_text"] = idx
        elif h == "text" and "text" not in col_map:
            col_map["text"] = idx
        elif (h == "total" or h.startswith("total ")) and "total" not in col_map:
            col_map["total"] = idx

    # Positional fallback to the first 8 columns when normalized name is missing.
    for pos, field in enumerate(_POSITIONAL_FIELDS):
        if field not in col_map and pos < len(row_vals):
            col_map[field] = pos

    return col_map


def _is_footer_text(val: Any) -> bool:
    if val is None:
        return False
    upper = str(val).strip().upper()
    return (
        upper.startswith("TOTAL")
        or upper.startswith("JUMLAH")
        or upper.startswith("NOTED")
    )


def _extract_no_cn(reference: str, text: str) -> str:
    ref_clean = reference.strip()
    if ref_clean.upper().startswith("CN"):
        return ref_clean
    text_clean = text.strip()
    if text_clean.upper().startswith("CN"):
        match = re.match(r"^(CN[A-Za-z0-9\-/._]*)", text_clean, re.IGNORECASE)
        if match:
            return match.group(1)
        return text_clean
    return ""


def parse_br4_excel(file_bytes: bytes, filename: str = "") -> Dict[str, Any]:
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
    try:
        sheet = wb.active
        if sheet is None:
            raise ValueError("File Excel tidak memiliki sheet yang aktif.")

        all_rows: List[Tuple[int, Tuple[Any, ...]]] = []
        for idx, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            all_rows.append((idx, row))

        header_idx: Optional[int] = None
        col_map: Optional[Dict[str, int]] = None
        for pos, (r_num, row_vals) in enumerate(all_rows[:40]):
            matched = _match_header_row(row_vals)
            if matched and "reference" in matched and "total" in matched:
                header_idx = pos
                col_map = matched
                break

        if header_idx is None or col_map is None:
            raise ValueError(
                "File ini tidak memuat nomor CN. Format BR4 tidak dikenali."
            )

        # Row 1 Schedule date first, then fall back to first parsable date above header.
        tgl_dokumen: Optional[date] = None
        for _, row_vals in all_rows[:header_idx]:
            for cell_val in row_vals:
                parsed_dt = _parse_date_from_cell(cell_val)
                if parsed_dt is not None:
                    tgl_dokumen = parsed_dt
                    break
            if tgl_dokumen is not None:
                break

        data_rows = all_rows[header_idx + 1 :]
        # Trim trailing completely empty rows so blank Excel padding is not emitted.
        while data_rows and all(
            v is None or str(v).strip() == "" for v in data_rows[-1][1]
        ):
            data_rows.pop()

        entries: List[Dict[str, Any]] = []
        cn_count = 0
        invoice_count = 0
        ignored_count = 0
        error_count = 0

        for r_num, row_vals in data_rows:
            mapped_vals: Dict[str, Any] = {}
            for field, c_idx in col_map.items():
                mapped_vals[field] = row_vals[c_idx] if c_idx < len(row_vals) else None

            raw_data = {field: _json_safe(val) for field, val in mapped_vals.items()}

            is_empty = all(
                v is None or str(v).strip() == "" for v in mapped_vals.values()
            )
            if is_empty:
                ignored_count += 1
                entries.append(
                    {
                        "row_index": r_num,
                        "reference": "",
                        "text": "",
                        "no_cn": "",
                        "total": None,
                        "total_decimal": None,
                        "document_number": "",
                        "is_cn": False,
                        "row_status": "IGNORED",
                        "error_message": "Baris kosong diabaikan.",
                        "raw_data": raw_data,
                    }
                )
                continue

            is_footer = any(
                _is_footer_text(mapped_vals.get(k))
                for k in (
                    "br",
                    "account",
                    "account_name",
                    "document_number",
                    "reference",
                    "document_header_text",
                    "text",
                )
            )
            if is_footer:
                ignored_count += 1
                entries.append(
                    {
                        "row_index": r_num,
                        "reference": str(mapped_vals.get("reference") or "").strip(),
                        "text": str(mapped_vals.get("text") or "").strip(),
                        "no_cn": "",
                        "total": _json_safe(_parse_signed_decimal(mapped_vals.get("total"))),
                        "total_decimal": None,
                        "document_number": str(
                            mapped_vals.get("document_number") or ""
                        ).strip(),
                        "is_cn": False,
                        "row_status": "IGNORED",
                        "error_message": "Baris total/catatan diabaikan.",
                        "raw_data": raw_data,
                    }
                )
                continue

            ref_str = str(mapped_vals.get("reference") or "").strip()
            text_str = str(mapped_vals.get("text") or "").strip()
            doc_num_str = str(mapped_vals.get("document_number") or "").strip()

            is_cn = ref_str.upper().startswith("CN") or text_str.upper().startswith("CN")
            no_cn = _extract_no_cn(ref_str, text_str) if is_cn else ""

            if not is_cn:
                invoice_count += 1
                parsed_total = _parse_signed_decimal(mapped_vals.get("total"))
                entries.append(
                    {
                        "row_index": r_num,
                        "reference": ref_str,
                        "text": text_str,
                        "no_cn": "",
                        "total": float(parsed_total) if parsed_total is not None else None,
                        "total_decimal": str(parsed_total) if parsed_total is not None else None,
                        "document_number": doc_num_str,
                        "is_cn": False,
                        "row_status": "INVOICE",
                        "error_message": None,
                        "raw_data": raw_data,
                    }
                )
                continue

            # CN row: Excel error markers in any mapped column fail this row.
            err_fields = [
                field for field, val in mapped_vals.items() if _is_excel_error(val)
            ]
            parsed_total = _parse_signed_decimal(mapped_vals.get("total"))

            if err_fields or parsed_total is None:
                error_count += 1
                if err_fields:
                    err_msg = (
                        f"Terdapat nilai error Excel ({', '.join(err_fields)}) pada baris CN."
                    )
                else:
                    err_msg = "Kolom Total pada baris CN tidak dapat dibaca."
                entries.append(
                    {
                        "row_index": r_num,
                        "reference": ref_str,
                        "text": text_str,
                        "no_cn": no_cn,
                        "total": None,
                        "total_decimal": None,
                        "document_number": doc_num_str,
                        "is_cn": True,
                        "row_status": "ERROR",
                        "error_message": err_msg,
                        "raw_data": raw_data,
                    }
                )
                continue

            cn_count += 1
            entries.append(
                {
                    "row_index": r_num,
                    "reference": ref_str,
                    "text": text_str,
                    "no_cn": no_cn,
                    "total": float(parsed_total),
                    "total_decimal": str(parsed_total),
                    "document_number": doc_num_str,
                    "is_cn": True,
                    "row_status": "CN",
                    "error_message": None,
                    "raw_data": raw_data,
                }
            )

        return {
            "file_type": "CN_BR4",
            "tgl_dokumen": tgl_dokumen.isoformat() if tgl_dokumen else None,
            "entries": entries,
            "summary": {
                "filename": filename,
                "tgl_dokumen": tgl_dokumen.isoformat() if tgl_dokumen else None,
                "total_rows": len(entries),
                "cn_rows": cn_count,
                "invoice_rows": invoice_count,
                "ignored_rows": ignored_count,
                "error_rows": error_count,
            },
        }
    finally:
        wb.close()
