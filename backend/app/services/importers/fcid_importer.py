import io
import re
from datetime import datetime
from typing import Any, Dict, List, Optional
import openpyxl


def parse_fcid_excel(file_bytes: bytes, filename: str = "") -> Dict[str, Any]:
    """Mem-parse file Excel Monitoring FCID (ON INVOICE FFI) atau format master promo prinsipal.
    
    Sesuai Keputusan Terkunci Q1:
    - Hanya menghasilkan Master Promo (tabel promo).
    - TIDAK membuat promo_entri (realisasi baru dicocokkan di Tahap 3).
    
    Sesuai Keputusan Terkunci Q4:
    - promo_budget_hard -> budget_gross (dan dihitung budget_dpp)
    - promo_budget_soft -> budget_soft
    """
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    sheet = wb.active
    if sheet is None:
        raise ValueError("File Excel tidak memiliki sheet yang aktif.")

    # Deteksi baris header
    headers = {}
    header_row_idx = 1
    for r_idx in range(1, min(15, sheet.max_row + 1)):
        row_vals = [
            str(sheet.cell(row=r_idx, column=c).value or "").strip()
            for c in range(1, sheet.max_column + 1)
        ]
        # Cari kata kunci khas FCID / master promo
        has_code = any(
            "promotion_code" in v.lower()
            or "promotion code" in v.lower()
            or "kode promo" in v.lower()
            or "promo id" in v.lower()
            for v in row_vals
        )
        if has_code:
            header_row_idx = r_idx
            for c_idx, val in enumerate(row_vals, start=1):
                if val:
                    clean_key = (
                        val.lower().replace(" ", "").replace("_", "").replace(".", "")
                    )
                    headers[clean_key] = c_idx
            break

    # Helper baca cell
    def get_cell(r_idx: int, *keys: str) -> Optional[Any]:
        for k in keys:
            clean_k = k.lower().replace(" ", "").replace("_", "").replace(".", "")
            if clean_k in headers:
                col = headers[clean_k]
                val = sheet.cell(row=r_idx, column=col).value
                if val is not None:
                    return val
        return None

    promos: List[Dict[str, Any]] = []

    for r_idx in range(header_row_idx + 1, sheet.max_row + 1):
        raw_code = get_cell(
            r_idx, "promotioncode", "kodepromo", "promoid", "code", "kodeaju"
        )
        raw_desc = get_cell(
            r_idx, "promotiondesc", "namapromo", "programdesc", "namaprogram"
        )
        raw_start = get_cell(
            r_idx, "promostartdate", "startdate", "periodeawal", "start"
        )
        raw_end = get_cell(
            r_idx, "promoenddate", "enddate", "periodeakhir", "end"
        )
        raw_hard = get_cell(
            r_idx, "promobudgethard", "budgethard", "budgetgross", "budget"
        )
        raw_soft = get_cell(r_idx, "promobudgetsoft", "budgetsoft")

        # Abaikan baris kosong atau summary/total
        if not raw_code and not raw_desc:
            continue
        if raw_code and ("total" in str(raw_code).lower() or "report" in str(raw_code).lower()):
            continue

        kode = str(raw_code).strip() if raw_code else f"ON-INV-{len(promos) + 1}"
        nama = str(raw_desc).strip() if raw_desc else f"Promo ON INVOICE {kode}"

        # Parse tanggal
        def format_date(d: Any) -> Optional[str]:
            if not d:
                return None
            if isinstance(d, datetime):
                return d.strftime("%Y-%m-%d")
            ds = str(d).strip()
            # Coba ambil format YYYY-MM-DD
            m = re.search(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})", ds)
            if m:
                return m.group(1).replace("/", "-")
            return ds[:10]

        start_str = format_date(raw_start)
        end_str = format_date(raw_end)

        # Parse budget
        def parse_num(val: Any) -> Optional[float]:
            if val is None:
                return None
            try:
                clean = str(val).replace(",", ".").replace(" ", "")
                return float(clean)
            except Exception:
                return None

        budget_hard = parse_num(raw_hard)
        budget_soft = parse_num(raw_soft)

        raw_row = {
            "promotion_code": kode,
            "promotion_desc": nama,
            "promo_start_date": start_str,
            "promo_end_date": end_str,
            "promo_budget_hard": budget_hard,
            "promo_budget_soft": budget_soft,
        }

        promos.append({
            "row_index": len(promos) + 1,
            "kode_promo": kode,
            "nama_promo": nama,
            "jenis_promo": "ON_INVOICE",
            "periode_start": start_str,
            "periode_end": end_str,
            "periode_type": "RANGE" if start_str and end_str else "MONTH",
            "budget_gross": budget_hard,
            "budget_dpp": budget_hard,
            "budget_soft": budget_soft,
            "raw_data": raw_row,
        })

    total_budget = sum((p["budget_gross"] or 0.0) for p in promos)

    return {
        "file_type": "PROMO_FCID",
        "master_promos": promos,
        "entries": [],  # Sesuai Q1, ON INVOICE tidak membuat promo_entri di Tahap 2
        "summary": {
            "total_promos": len(promos),
            "total_budget": total_budget,
            "source_sheet": sheet.title,
        },
    }
