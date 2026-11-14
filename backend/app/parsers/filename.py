import os
import re


def parse_filename(original_filename: str) -> dict:
    # pola data: "<kode> <kriteria>.pdf" contoh "MT20826207 RAFAKSI.pdf"
    if not original_filename:
        return {}

    name_only = os.path.splitext(original_filename)[0].strip()

    pattern = r"^([A-Za-z0-9\.\-\/]+)[\s_]+([A-Za-z0-9]+)$"
    match = re.match(pattern, name_only)

    if not match:
        return {}

    kode_promo = match.group(1).strip()
    kriteria = match.group(2).strip().upper()

    # kode promo harus punya angka, supaya "kwitansi RAFAKSI.pdf" tidak
    # dianggap kode promo
    if not re.search(r"\d", kode_promo):
        return {}

    return {"kode_promo": kode_promo.upper(), "kriteria": kriteria}
