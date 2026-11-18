import io
import re
import zipfile
from datetime import datetime
from typing import Any, Dict, List, Optional
import openpyxl


def parse_vermis_zip(
    zip_bytes: bytes, filename: str = ""
) -> Dict[str, Any]:
    """Mengekstrak dan mem-parse bundel Vermis (ZIP) untuk kategori CASH & OFF INVOICE KINO GT.
    
    Bundel berisi:
    - BP*.pdf (surat program)
    - EXL*.xlsx (daftar penerima insentif per outlet)
    - KW*.pdf (kwitansi bukti bayar)
    """
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        file_list = z.namelist()
        
        # Cari file Excel penerima (EXL*.xlsx atau *.xlsx apapun di zip)
        excel_name = None
        for name in file_list:
            if name.lower().endswith(".xlsx") and not name.startswith("__MACOSX"):
                excel_name = name
                break
                
        if not excel_name:
            raise ValueError("File Excel (.xlsx) tidak ditemukan di dalam bundel ZIP Vermis.")
            
        excel_bytes = z.read(excel_name)
        
        # Baca workbook
        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes), data_only=True)
        sheet = wb.active
        if sheet is None:
            raise ValueError("File Excel Vermis tidak memiliki sheet aktif.")
            
        # Temukan header row
        headers = {}
        header_row_idx = 1
        for row_idx in range(1, min(10, sheet.max_row + 1)):
            row_vals = [str(sheet.cell(row=row_idx, column=col).value or "").strip() for col in range(1, sheet.max_column + 1)]
            if any("promoid" in v.lower() or "programdescription" in v.lower() or "outletname" in v.lower() for v in row_vals):
                header_row_idx = row_idx
                for col_idx, val in enumerate(row_vals, start=1):
                    if val:
                        headers[val.lower().replace(" ", "").replace("_", "")] = col_idx
                break
                
        # Helper untuk ambil nilai kolom
        def get_val(r_idx: int, *keys: str) -> Optional[Any]:
            for k in keys:
                cleaned_k = k.lower().replace(" ", "").replace("_", "")
                if cleaned_k in headers:
                    col = headers[cleaned_k]
                    val = sheet.cell(row=r_idx, column=col).value
                    if val is not None:
                        return val
            return None

        # Kumpulkan master data dan baris entri
        master_kode = None
        master_nama = None
        master_start = None
        master_end = None
        jenis_hadiah_found = "UANG"

        entries: List[Dict[str, Any]] = []

        for r_idx in range(header_row_idx + 1, sheet.max_row + 1):
            p_id = get_val(r_idx, "promoid", "kodepromo", "bp")
            desc = get_val(r_idx, "programdescription", "namaprogram", "program")
            start_date = get_val(r_idx, "startprogram", "startdate", "periodeawal")
            end_date = get_val(r_idx, "endprogram", "enddate", "periodeakhir")
            reward = get_val(r_idx, "totalrewarduang", "nominal", "reward", "totalreward")
            no_kw = get_val(r_idx, "nokwitansi", "kwitansi", "nodokumen")
            outlet = get_val(r_idx, "outletname", "namaoutlet", "outlet")
            outlet_cd = get_val(r_idx, "outletcode", "kodeoutlet")
            hadiah = get_val(r_idx, "jenishadiah", "tipehadiah")

            if not p_id and not desc and not reward and not outlet:
                continue

            if p_id and not master_kode:
                master_kode = str(p_id).strip()
            if desc and not master_nama:
                master_nama = str(desc).strip()
            if start_date and not master_start:
                master_start = str(start_date)[:10]
            if end_date and not master_end:
                master_end = str(end_date)[:10]
            if hadiah:
                jenis_hadiah_found = str(hadiah).strip()

            # Normalisasi nominal
            nom = 0.0
            if reward is not None:
                try:
                    nom = float(str(reward).replace(",", ".").replace(" ", ""))
                except Exception:
                    nom = 0.0

            if nom <= 0:
                continue

            raw_row = {
                "PromoID": str(p_id) if p_id else "",
                "ProgramDescription": str(desc) if desc else "",
                "OutletName": str(outlet) if outlet else "",
                "NoKwitansi": str(no_kw) if no_kw else "",
                "TotalRewardUang": nom,
            }

            entries.append({
                "row_index": len(entries) + 1,
                "outlet_name": str(outlet).strip() if outlet else "OUTLET_VERMIS",
                "outlet_code": str(outlet_cd).strip() if outlet_cd else None,
                "no_dokumen": str(no_kw).strip() if no_kw else f"VERMIS-{len(entries) + 1}",
                "nominal": nom,
                "kriteria": jenis_hadiah_found,
                "raw_data": raw_row,
            })

        # Fallback master kode jika tidak terdeteksi
        if not master_kode:
            # Ambil dari nama zip atau bp di dalam zip
            match = re.search(r"(BP\d{6,14})", filename + " " + " ".join(file_list), re.IGNORECASE)
            master_kode = match.group(1).upper() if match else "CASH-VERMIS-" + datetime.now().strftime("%Y%m")

        if not master_nama:
            master_nama = f"Program Insentif Vermis {master_kode}"

        # Q5: jenis_promo = CASH jika JenisHadiah == 'UANG'
        jenis_promo = "CASH" if "uang" in jenis_hadiah_found.lower() else "OFF_INVOICE"

        total_nominal = sum(e["nominal"] for e in entries)

        return {
            "file_type": "PROMO_VERMIS",
            "master_promo": {
                "kode_promo": master_kode,
                "nama_promo": master_nama,
                "jenis_promo": jenis_promo,
                "periode_start": master_start,
                "periode_end": master_end,
                "periode_type": "RANGE" if master_start and master_end else "MONTH",
                "budget_gross": total_nominal,
                "budget_dpp": total_nominal,
            },
            "entries": entries,
            "summary": {
                "total_entries": len(entries),
                "total_nominal": total_nominal,
                "excel_source": excel_name,
                "zip_files_count": len(file_list),
            },
        }
