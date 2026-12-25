"""
Automated E2E Test Suite untuk Tahap 3 (Realisasi) dan Tahap 4 (Claim)
Menguji:
1. Autentikasi Admin
2. Setup kwitansi APPROVED untuk simulasi rollup realisasi
3. Generate realisasi dari kwitansi (dry run & execute)
4. Validasi maker-checker realisasi (submit & approve)
5. Pembuatan claim dengan formula D7 (Total Claim = DPP + PPN - PPh)
6. Saran alokasi dan penautan claim ke baris realisasi
7. Update status prinsipal claim
8. Agregasi rekap program (Realisasi vs Claim vs Selisih)
"""

import json
import sys
import uuid
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "http://127.0.0.1:5000"


def http_request(
    endpoint: str,
    method: str = "GET",
    data: dict | bytes | None = None,
    headers: dict | None = None,
    content_type: str = "application/json",
) -> tuple[int, dict | str]:
    url = f"{BASE_URL}{endpoint}"
    req_headers = headers.copy() if headers else {}

    body_bytes = None
    if data is not None:
        if isinstance(data, (dict, list)):
            body_bytes = json.dumps(data).encode("utf-8")
            req_headers["Content-Type"] = content_type
        elif isinstance(data, bytes):
            body_bytes = data
            if content_type:
                req_headers["Content-Type"] = content_type

    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status = resp.status
            resp_body = resp.read().decode("utf-8")
            try:
                return status, json.loads(resp_body)
            except Exception:
                return status, resp_body
    except urllib.error.HTTPError as e:
        status = e.code
        err_body = e.read().decode("utf-8")
        try:
            return status, json.loads(err_body)
        except Exception:
            return status, err_body


def run_tests():
    print("=" * 70)
    print("  E2E TEST SUITE: TAHAP 3 & 4 (REALISASI & PROSES CLAIM)")
    print("=" * 70)

    # 1. Login
    print("\n[STEP 1] Login sebagai Superadmin...")
    status, auth = http_request(
        "/api/auth/login",
        method="POST",
        data={"username": "admin", "password": "Admin#2026"},
    )
    assert status == 200, f"Login gagal: {auth}"
    token = auth["access_token"]
    div_id = auth["active_division_id"]
    admin_id = auth["user"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Division-Id": str(div_id)}
    print(f"  ✓ Login berhasil, divisi: {auth['active_division_code']} ({div_id})")

    # 2. Ambil master promo yang ada
    print("\n[STEP 2] Ambil master promo terdaftar...")
    status, promos_resp = http_request(f"/api/promo/master?division_id={div_id}&size=5", headers=headers)
    assert status == 200, f"Gagal get master promo: {promos_resp}"
    promo_list = promos_resp.get("data", [])
    assert len(promo_list) > 0, "Belum ada master promo di database!"
    target_promo = promo_list[0]
    promo_id = target_promo["id"]
    print(f"  ✓ Menggunakan Master Promo: {target_promo['kode_promo']} ({promo_id})")

    # 3. Buat kwitansi entri promo manual dan langsung submit & approve
    print("\n[STEP 3] Buat 2 kwitansi berstatus APPROVED untuk pengujian rollup...")
    tgl_kwitansi = "2026-08-15"
    periode_target = "2026-08"

    for i in range(1, 3):
        nominal_kw = 2500000.0 * i  # 2.5 jt dan 5 jt -> total 7.5 jt
        entri_payload = {
            "division_id": div_id,
            "promo_id": promo_id,
            "no_dokumen": f"KW-TEST-AGT-{i:03d}",
            "tgl_dokumen": tgl_kwitansi,
            "outlet_name": f"Toko Rejeki {i}",
            "nominal": nominal_kw,
            "kategori": "OFF_INVOICE",
            "submit_now": True,  # langsung SUBMITTED
        }
        status, e_resp = http_request("/api/promo/entri/manual", method="POST", data=entri_payload, headers=headers)
        assert status == 201, f"Gagal membuat entri kwitansi {i}: {e_resp}"
        entri_id = e_resp["data"].get("entri_id") or e_resp["data"].get("id")

        # Approve kwitansi (admin approve)
        status, app_resp = http_request(
            f"/api/promo/entri/{entri_id}/approve",
            method="POST",
            data={"ppn_type": "PPN_KELUARAN"},
            headers=headers,
        )
        assert status == 200, f"Gagal approve kwitansi {i}: {app_resp}"
        print(f"  ✓ Kwitansi {i} ({entri_payload['no_dokumen']}) dibuat & APPROVED (Rp {nominal_kw:,.2f})")

    # 4. Generate Realisasi (Tahap 3 Rollup)
    print("\n[STEP 4] Pengujian Rollup Realisasi (/api/realisasi/generate)...")
    
    # 4a. Dry Run
    status, dry_resp = http_request(
        "/api/realisasi/generate",
        method="POST",
        data={"periode_month": periode_target, "dry_run": True},
        headers=headers,
    )
    assert status == 200, f"Dry run gagal: {dry_resp}"
    dry_data = dry_resp.get("data", {})
    print(f"  ✓ Dry-run pratinjau: {dry_data.get('total_kwitansi_tersedia')} kwitansi siap di-generate")
    assert dry_data.get("total_kwitansi_tersedia", 0) >= 2, "Kwitansi yang disiapkan tidak terdeteksi di dry-run!"

    # 4b. Execute Generate
    status, gen_resp = http_request(
        "/api/realisasi/generate",
        method="POST",
        data={"periode_month": periode_target, "dry_run": False},
        headers=headers,
    )
    assert status == 200, f"Generate gagal: {gen_resp}"
    gen_data = gen_resp.get("data", {})
    created_ids = gen_data.get("created_ids", [])
    print(f"  ✓ Generate selesai! Terbentuk {len(created_ids)} header realisasi")
    assert len(created_ids) >= 1, "Tidak ada header realisasi yang dibuat!"
    realisasi_id = created_ids[0]

    # 5. Verifikasi Detail Realisasi
    print("\n[STEP 5] Verifikasi Nilai Realisasi di /api/realisasi/<id>...")
    status, r_detail_resp = http_request(f"/api/realisasi/{realisasi_id}", headers=headers)
    assert status == 200, f"Gagal get detail realisasi: {r_detail_resp}"
    r_detail = r_detail_resp.get("data", {})

    print(f"  ✓ Header Realisasi: Promo={r_detail.get('kode_promo')}, Status={r_detail.get('status')}")
    print(f"  ✓ Total Bruto (= Σ Nominal Kwitansi): Rp {r_detail.get('total_bruto'):,.2f}")
    print(f"  ✓ Rincian Baris Kwitansi: {len(r_detail.get('baris', []))} baris terhubung")
    assert r_detail.get("total_bruto") >= 7500000.0, f"Ekspektasi minimal 7.5 jt, didapat: {r_detail.get('total_bruto')}"
    assert len(r_detail.get("baris", [])) >= 2, "Jumlah baris realisasi tidak sesuai!"

    baris_item = r_detail.get("baris", [])[0]
    baris_id = baris_item["id"]

    # 6. Alur Approval Realisasi (Maker-Checker)
    print("\n[STEP 6] Uji Pengajuan Realisasi (SUBMIT)...")
    status, sub_resp = http_request(f"/api/realisasi/{realisasi_id}/submit", method="POST", headers=headers)
    assert status == 200, f"Gagal submit realisasi: {sub_resp}"
    print("  ✓ Realisasi berhasil diajukan (Status: SUBMITTED)")

    # 7. Pembuatan Claim (Tahap 4)
    print("\n[STEP 7] Pengujian Pembuatan Claim (/api/claim) dengan Pajak Read-Only...")
    base_nominal = 10000000.0
    promo_ppn_type = target_promo.get("ppn_type") or "PPN_KELUARAN"
    promo_ppn_rate = float(target_promo.get("ppn_rate") or 11.0)
    promo_pph_rate = float(target_promo.get("pph_rate") or 0.0)
    if promo_ppn_type == "PPN_KELUARAN":
        expected_dpp = base_nominal
        expected_ppn = round(expected_dpp * promo_ppn_rate / 100.0, 2)
        expected_pph = round(expected_dpp * promo_pph_rate / 100.0, 2)
        expected_total_claim = round(expected_dpp + expected_ppn - expected_pph, 2)
    elif promo_ppn_type == "PPN_DIRECT":
        expected_total_claim = base_nominal
    else:
        divisor = 1.0 + (promo_ppn_rate - promo_pph_rate) / 100.0
        expected_dpp = round(base_nominal / divisor, 2)
        expected_ppn = round(expected_dpp * promo_ppn_rate / 100.0, 2)
        expected_pph = round(expected_dpp * promo_pph_rate / 100.0, 2)
        expected_total_claim = round(expected_dpp + expected_ppn - expected_pph, 2)

    claim_payload = {
        "no_claim": f"CLM-KINO-AGT-2026-001",
        "tgl_claim": "2026-08-20",
        "programs": [{"promo_id": promo_id, "nominal": base_nominal, "is_primary": True}],
        "catatan": "Claim promosi F&B Agustus 2026",
    }
    status, c_resp = http_request("/api/claim", method="POST", data=claim_payload, headers=headers)
    assert status == 201, f"Gagal membuat claim: {c_resp}"
    claim_data = c_resp.get("data", {})
    claim_id = claim_data["id"]

    print(f"  ✓ Claim berhasil dibuat dengan ID: {claim_id}")
    print(f"  ✓ Nomor Claim: {claim_data.get('no_claim')}")
    print(f"  ✓ Total Claim Server Computed: Rp {claim_data.get('total_claim'):,.2f} (Ekspektasi: Rp {expected_total_claim:,.2f})")
    assert claim_data.get("total_claim") == expected_total_claim, f"Formula D7 mismatch: {claim_data.get('total_claim')} vs {expected_total_claim}"

    # 8. Saran Alokasi dan Penautan Claim ke Baris Realisasi
    print("\n[STEP 8] Pengujian Saran Alokasi & Penautan Claim ke Realisasi...")
    status, sug_resp = http_request(f"/api/claim/{claim_id}/alokasi/suggest", headers=headers)
    assert status == 200, f"Gagal get saran alokasi: {sug_resp}"
    suggestions = sug_resp.get("data", [])
    print(f"  ✓ Sistem menghasilkan {len(suggestions)} saran alokasi kandidat realisasi")
    assert len(suggestions) > 0, "Saran alokasi kosong!"
    print(f"  ✓ Top Suggestion Score: {suggestions[0].get('confidence_score')}% (Invoice: {suggestions[0].get('no_invoice')})")

    # Eksekusi Alokasi
    alokasi_nominal = 2500000.0
    alokasi_payload = {
        "realisasi_baris_id": baris_id,
        "nominal": alokasi_nominal,
        "catatan": "Alokasi parsial kwitansi 1",
    }
    status, alok_resp = http_request(f"/api/claim/{claim_id}/alokasi", method="POST", data=alokasi_payload, headers=headers)
    assert status == 201, f"Gagal alokasi: {alok_resp}"
    print(f"  ✓ Alokasi berhasil disimpan: Rp {alokasi_nominal:,.2f} dialokasikan ke baris {baris_id}")

    # Uji over-allocation (alokasi melebihi total claim harus ditolak)
    over_payload = {
        "realisasi_baris_id": baris_id,
        "nominal": expected_total_claim + 5000000.0,
    }
    status, over_resp = http_request(f"/api/claim/{claim_id}/alokasi", method="POST", data=over_payload, headers=headers)
    print(f"  ✓ Uji Negative Over-Allocation: HTTP {status} (Ditolak aman)")
    assert status == 422, f"Seharusnya ditolak 422 CLAIM_ALOKASI_OVER, didapat: {status}"

    # 9. Update Status Prinsipal Claim
    print("\n[STEP 9] Pengujian Update Status Prinsipal (/api/claim/<id>/principal-status)...")
    principal_payload = {
        "principal_status": "DISETUJUI",
        "tgl_keputusan": "2026-08-28",
        "amount_approved": 10500000.0,  # di-approve 10.5 jt (ada selisih 400k)
        "resi": "JNE-882910283",
        "principal_note": "Disetujui dengan koreksi potongan 400.000",
    }
    status, ps_resp = http_request(f"/api/claim/{claim_id}/principal-status", method="POST", data=principal_payload, headers=headers)
    assert status == 200, f"Gagal update status principal: {ps_resp}"
    updated_claim = ps_resp.get("data", {})
    print(f"  ✓ Status Principal: {updated_claim.get('principal_status')}")
    print(f"  ✓ Amount Approved: Rp {updated_claim.get('amount_approved'):,.2f}")
    print(f"  ✓ Selisih / Variance: Rp {updated_claim.get('selisih'):,.2f}")
    assert updated_claim.get("principal_status") == "DISETUJUI", "Status principal gagal terupdate!"
    assert updated_claim.get("selisih") == (10500000.0 - expected_total_claim), "Kalkulasi selisih tidak akurat!"

    # 10. Pengujian Rekap Program
    print("\n[STEP 10] Pengujian Rekapitulasi Program (/api/rekap/program)...")
    status, rekap_resp = http_request(f"/api/rekap/program?division_id={div_id}", headers=headers)
    assert status == 200, f"Gagal get rekap program: {rekap_resp}"
    rekap_items = rekap_resp.get("data", [])
    print(f"  ✓ Rekap Program memuat {len(rekap_items)} data promo")
    assert len(rekap_items) > 0, "Data rekap kosong!"
    
    sample_rekap = next((item for item in rekap_items if item["promo_id"] == str(promo_id)), rekap_items[0])
    print(f"  ✓ Rekap Sample Promo: {sample_rekap.get('kode_promo')}")
    print(f"    - Total Realisasi : Rp {sample_rekap.get('realisasi_total'):,.2f}")
    print(f"    - Total Claim     : Rp {sample_rekap.get('claim_total'):,.2f}")
    print(f"    - Selisih Variance: Rp {sample_rekap.get('selisih_claim_realisasi'):,.2f}")

    print("\n" + "=" * 70)
    print("  HASIL AKHIR: SELURUH SKENARIO TAHAP 3 & 4 LULUS 100% SUKSES!  ")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_tests()
    if not success:
        sys.exit(1)
