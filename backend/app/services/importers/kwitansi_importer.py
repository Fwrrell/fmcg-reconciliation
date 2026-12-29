import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

from app.utils.money import normalize_promo_code, quantize_money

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

_JENIS_PROMO_ALIASES = {
    "OFF INVOICE": "OFF_INVOICE",
    "OFF_INVOICE": "OFF_INVOICE",
    "OFF-INVOICE": "OFF_INVOICE",
    "ON INVOICE": "ON_INVOICE",
    "ON_INVOICE": "ON_INVOICE",
    "ON-INVOICE": "ON_INVOICE",
    "CASH": "CASH",
    "RETUR": "RETUR",
    "REMOVAL": "REMOVAL",
}


def _norm_text(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).strip().lower())


def _is_excel_error(val: Any) -> bool:
    if not isinstance(val, str):
        return False
    return val.strip().upper() in _EXCEL_ERRORS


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


def _parse_money(val: Any) -> Optional[Decimal]:
    """Parse monetary value including '-', accounting parentheses, and IDR formatting."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, Decimal):
        return quantize_money(val)
    if isinstance(val, (int, float)):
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
        # Handle Indonesian thousand-separated strings like "1.500.000"
        parts = raw.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3 and parts[0].isdigit()):
            raw = raw.replace(".", "")

    try:
        dec = Decimal(raw)
    except (InvalidOperation, ValueError):
        return None

    if negative:
        dec = -abs(dec)
    return quantize_money(dec)


def _extract_year_hint(filename: str, sheet_title: str, top_rows: List[List[Any]]) -> int:
    for source in [filename, sheet_title]:
        m = re.search(r"\b(20\d{2})\b", source or "")
        if m:
            return int(m.group(1))
    for row in top_rows:
        for cell in row:
            if isinstance(cell, (datetime, date)):
                return cell.year
            m = re.search(r"\b(20\d{2})\b", str(cell or ""))
            if m:
                return int(m.group(1))
    return datetime.now().year


def _parse_periode_month(val: Any, default_year: int) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.strftime("%Y-%m")

    text = str(val).strip()
    if not text:
        return None

    m_iso = re.search(r"\b(20\d{2})[-/](\d{1,2})\b", text)
    if m_iso:
        month = int(m_iso.group(2))
        if 1 <= month <= 12:
            return f"{int(m_iso.group(1)):04d}-{month:02d}"

    year = default_year
    m_year = re.search(r"\b(20\d{2})\b", text)
    if m_year:
        year = int(m_year.group(1))

    tokens = re.findall(r"[A-Za-z]+", text.lower())
    for tok in tokens:
        month = _MONTH_MAP.get(tok)
        if month:
            return f"{year:04d}-{month:02d}"

    return None


def _build_merged_grid(sheet) -> List[List[Any]]:
    """Expand merged header cells across rows 1..20 so 2-row group headers propagate cleanly."""
    max_row = min(sheet.max_row or 0, 20)
    max_col = sheet.max_column or 0
    grid: List[List[Any]] = []
    for r in range(1, max_row + 1):
        grid.append([sheet.cell(row=r, column=c).value for c in range(1, max_col + 1)])

    for merged_range in sheet.merged_cells.ranges:
        if merged_range.min_row > max_row:
            continue
        top_left_val = sheet.cell(row=merged_range.min_row, column=merged_range.min_col).value
        for r in range(merged_range.min_row, min(merged_range.max_row, max_row) + 1):
            for c in range(merged_range.min_col, merged_range.max_col + 1):
                if grid[r - 1][c - 1] is None:
                    grid[r - 1][c - 1] = top_left_val

    return grid


def _detect_headers(grid: List[List[Any]]) -> Tuple[Optional[int], Dict[str, int]]:
    """Locate the 1- or 2-row header and return (last_header_row_1based, col_map)."""
    max_scan = min(len(grid), 15)
    for idx in range(max_scan):
        row_norm = [_norm_text(v) for v in grid[idx]]
        next_norm = [_norm_text(v) for v in grid[idx + 1]] if idx + 1 < len(grid) else []

        has_bp = any(
            "no. bp" in h
            or "no bp" in h
            or "nomor bp" in h
            or "no kwitansi" in h
            or "no. kwitansi" in h
            for h in row_norm
        )
        has_nama = any("nama promo" in h or "program" in h for h in row_norm)
        has_kwitansi_group = any("nilai kwitansi" in h or "nominal kwitansi" in h for h in row_norm)
        if not (has_bp and (has_nama or has_kwitansi_group)):
            continue

        # Check whether row idx + 1 is the sub-header row (e.g. NOMINAL KWITANSI / Dpp / Ppn / Nominal)
        has_subheader = any(
            any(tok in sub for tok in ("nominal", "dpp", "ppn", "done", "no"))
            for sub in next_norm
            if sub
        )
        header_end_row = idx + 2 if has_subheader else idx + 1

        col_map: Dict[str, int] = {}
        width = max(len(row_norm), len(next_norm))
        for c in range(width):
            top = row_norm[c] if c < len(row_norm) else ""
            sub = next_norm[c] if (has_subheader and c < len(next_norm)) else ""

            if top in ("bulan", "periode", "month") and "bulan" not in col_map:
                col_map["bulan"] = c
            elif (
                "no. bp" in top
                or "no bp" in top
                or "nomor bp" in top
                or top == "bp"
            ) and "no_bp" not in col_map:
                col_map["no_bp"] = c
            elif ("no. kwitansi" in top or "no kwitansi" in top or "no dokumen" in top) and "no_kwitansi" not in col_map:
                col_map["no_kwitansi"] = c
            elif top in ("type", "tipe", "jenis", "jenis promo") and "type" not in col_map:
                col_map["type"] = c
            elif top in ("toko", "outlet", "nama toko", "nama outlet") and "toko" not in col_map:
                col_map["toko"] = c
            elif ("kode promo" in top or "kode_promo" in top or "promo code" in top) and "kode_promo" not in col_map:
                col_map["kode_promo"] = c
            elif ("nama promo" in top or "nama promo" in sub) and "nama_promo" not in col_map:
                col_map["nama_promo"] = c
            elif "nilai kwitansi" in top:
                if "adj" in sub and "nominal_adj" not in col_map:
                    col_map["nominal_adj"] = c
                elif ("kwitansi" in sub or "nominal" in sub) and "nominal_kwitansi" not in col_map:
                    col_map["nominal_kwitansi"] = c
            elif "nominal kwitansi" in top and "nominal_kwitansi" not in col_map:
                col_map["nominal_kwitansi"] = c
            elif "nominal adj" in top and "nominal_adj" not in col_map:
                col_map["nominal_adj"] = c
            elif "nsfp" in top or "faktur pajak" in top:
                if sub in ("no", "nomor", "no.", "nsfp") and "nsfp_no" not in col_map:
                    col_map["nsfp_no"] = c
                elif "dpp" in sub and "nsfp_dpp" not in col_map:
                    col_map["nsfp_dpp"] = c
                elif "ppn" in sub and "nsfp_ppn" not in col_map:
                    col_map["nsfp_ppn"] = c
            elif "pph" in top:
                if sub in ("nominal", "nilai", "rp") and "pph_nominal" not in col_map:
                    col_map["pph_nominal"] = c
                elif sub == "done" and "pph_done" not in col_map:
                    col_map["pph_done"] = c
                # Percentage column ('%') under PPH is intentionally ignored per client review.
            elif (sub == "done" or top == "done") and "pph_done" not in col_map:
                col_map["pph_done"] = c
            elif ("tanggal" in top or "tgl" in top) and "tgl_dokumen" not in col_map:
                col_map["tgl_dokumen"] = c

        return header_end_row, col_map

    return None, {}


def _is_footer_row(values: Dict[str, Any]) -> bool:
    for key in ("bulan", "no_bp", "no_kwitansi", "type", "toko", "nama_promo"):
        val = values.get(key)
        if val is None:
            continue
        upper = str(val).strip().upper()
        if upper.startswith("TOTAL") or upper.startswith("JUMLAH") or upper.startswith("GRAND TOTAL") or upper.startswith("NOTED"):
            return True
    return False


def _resolve_jenis_promo(type_val: Any, default_jenis_promo: Optional[str]) -> str:
    if type_val is not None:
        cleaned = str(type_val).strip().upper()
        if cleaned in _JENIS_PROMO_ALIASES:
            return _JENIS_PROMO_ALIASES[cleaned]
    if default_jenis_promo and str(default_jenis_promo).strip():
        return str(default_jenis_promo).strip().upper()
    return "OFF_INVOICE"


def parse_kwitansi_excel(
    file_bytes: bytes,
    filename: str = "",
    default_jenis_promo: Optional[str] = None,
) -> Dict[str, Any]:
    """Parse client Kwitansi Excel ('2. KWITANSI FFI ...') with 2-row merged headers.

    Skips pre-numbered blank template rows (where No. BP / Bulan exist but TOKO,
    Nama Promo, and all monetary columns are empty or zero) and ignores PPH '%'.
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    try:
        sheet = wb.active
        if sheet is None:
            raise ValueError("File Excel tidak memiliki sheet yang aktif.")

        grid = _build_merged_grid(sheet)
        header_end_row, col_map = _detect_headers(grid)
        if header_end_row is None or ("no_bp" not in col_map and "no_kwitansi" not in col_map):
            raise ValueError(
                "Header format Kwitansi (No. BP / Nama Promo / Nilai Kwitansi) tidak dikenali."
            )

        default_year = _extract_year_hint(filename, sheet.title or "", grid[:header_end_row])

        entries: List[Dict[str, Any]] = []
        valid_or_warn_count = 0
        error_count = 0
        skipped_template_count = 0

        for r_idx in range(header_end_row + 1, (sheet.max_row or 0) + 1):
            row_vals = [sheet.cell(row=r_idx, column=c).value for c in range(1, (sheet.max_column or 0) + 1)]
            mapped: Dict[str, Any] = {
                field: (row_vals[c_idx] if c_idx < len(row_vals) else None)
                for field, c_idx in col_map.items()
            }

            if _is_footer_row(mapped):
                continue

            raw_toko = str(mapped.get("toko") or "").strip()
            raw_nama = str(mapped.get("nama_promo") or "").strip()
            raw_kode = str(mapped.get("kode_promo") or "").strip()
            raw_type = str(mapped.get("type") or "").strip()
            raw_bp = str(mapped.get("no_bp") or "").strip()
            raw_kw = str(mapped.get("no_kwitansi") or "").strip()
            raw_nsfp_no = str(mapped.get("nsfp_no") or "").strip()

            nom_kw = _parse_money(mapped.get("nominal_kwitansi"))
            nom_adj = _parse_money(mapped.get("nominal_adj"))
            dpp_val = _parse_money(mapped.get("nsfp_dpp"))
            ppn_val = _parse_money(mapped.get("nsfp_ppn"))
            pph_val = _parse_money(mapped.get("pph_nominal"))

            has_descriptive_data = bool(
                raw_toko or raw_nama or raw_kode or raw_type or raw_nsfp_no or raw_kw
            )
            has_nonzero_money = any(
                val is not None and val != Decimal("0.00")
                for val in (nom_kw, nom_adj, dpp_val, ppn_val, pph_val)
            )
            has_error_cell = any(_is_excel_error(v) for v in mapped.values())

            # Pre-numbered blank template rows carry only BULAN and No. BP with zero/blank data.
            if not has_descriptive_data and not has_nonzero_money and not has_error_cell:
                skipped_template_count += 1
                continue

            kode_promo_val = raw_bp or raw_kode
            kode_promo_norm = normalize_promo_code(kode_promo_val) if kode_promo_val else ""
            no_dokumen = raw_kw or raw_bp
            nama_promo_val = raw_nama or raw_bp or raw_kode
            periode_month = _parse_periode_month(mapped.get("bulan"), default_year)
            jenis_promo = _resolve_jenis_promo(raw_type, default_jenis_promo)

            nominal_dec = nom_kw
            if (nominal_dec is None or nominal_dec <= Decimal("0.00")) and nom_adj is not None and nom_adj > Decimal("0.00"):
                nominal_dec = nom_adj

            err_fields = [k for k, v in mapped.items() if _is_excel_error(v)]
            row_error: Optional[str] = None
            if err_fields:
                row_error = f"Terdapat error Excel ({', '.join(err_fields)}) pada baris ini."
            elif nominal_dec is None or nominal_dec <= Decimal("0.00"):
                row_error = "Nominal Kwitansi harus lebih dari 0."
            elif not (raw_bp or raw_kw or raw_kode or raw_nama):
                row_error = "No. BP dan Nama Promo kosong."
            elif pph_val is not None and pph_val < Decimal("0.00"):
                row_error = "Nominal PPh tidak boleh negatif."

            pph_excel_dec = pph_val if pph_val is not None else Decimal("0.00")
            ppn_excel_dec = ppn_val if ppn_val is not None else Decimal("0.00")
            dpp_excel_dec = dpp_val if dpp_val is not None else Decimal("0.00")
            adj_amount_dec = nom_adj if nom_adj is not None else Decimal("0.00")

            # Excel uploads default to PPN_KELUARAN (exclude PPN / DPP) and PPh 0%;
            # raw Excel tax columns remain in raw_data/provenance for audit reference.
            raw_data = {k: _json_safe(v) for k, v in mapped.items()}
            pph_done_raw = mapped.get("pph_done")
            pph_done = str(pph_done_raw).strip() if pph_done_raw is not None else ""

            if row_error:
                error_count += 1
            else:
                valid_or_warn_count += 1

            entries.append(
                {
                    "row_index": r_idx,
                    "bulan": str(mapped.get("bulan") or "").strip(),
                    "periode_month": periode_month,
                    "no_bp": raw_bp,
                    "no_kwitansi": raw_kw or None,
                    "no_dokumen": no_dokumen or None,
                    "type": raw_type,
                    "jenis_promo": jenis_promo,
                    "kriteria": raw_type or jenis_promo,
                    "outlet_name": raw_toko or None,
                    "kode_promo": kode_promo_val,
                    "kode_promo_norm": kode_promo_norm,
                    "nama_promo": nama_promo_val,
                    "nominal_kwitansi": float(nom_kw) if nom_kw is not None else None,
                    "nominal_adj": float(adj_amount_dec),
                    "nominal": float(nominal_dec) if nominal_dec is not None else None,
                    "nsfp_no": raw_nsfp_no or None,
                    "nsfp_dpp": float(dpp_excel_dec),
                    "nsfp_ppn": float(ppn_excel_dec),
                    "excel_pph_amount": float(pph_excel_dec),
                    "ppn_type": "PPN_KELUARAN",
                    "is_ppn_included": False,
                    "pph_rate": 0.0,
                    "pph_amount": 0.0,
                    "pph_done": pph_done or None,
                    "row_status": "ERROR" if row_error else "OK",
                    "error_message": row_error,
                    "raw_data": raw_data,
                }
            )

        return {
            "file_type": "KWITANSI_BP",
            "entries": entries,
            "summary": {
                "filename": filename,
                "source_sheet": sheet.title,
                "total_rows": len(entries),
                "parsed_rows": valid_or_warn_count,
                "error_rows": error_count,
                "skipped_template_rows": skipped_template_count,
            },
        }
    finally:
        wb.close()
