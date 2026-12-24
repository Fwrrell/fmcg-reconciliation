"""
Automated E2E Quality Assurance (QA) Test Suite (Zero Dependencies - standard urllib)
Menguji alur lengkap:
1. Autentikasi superadmin (admin / Admin#2026) dan verifikasi divisi aktif FFI
2. Pembuatan dan unggah file Excel Monitoring FCID 195 baris ke POST /api/imports
3. Validasi Batch Staging & Paginasi (195 total rows vs 50 per page, verifikasi navigasi halaman 1-4 dan size=200)
4. Verifikasi posting batch (195 master promo berhasil dibuat, TIDAK 0 promo)
5. Verifikasi data master promo tersimpan di database (/api/promos)
6. Verifikasi proteksi re-posting (batch yang sudah terisi tidak boleh di-post ganda)
7. Verifikasi riwayat batch dokumen menampilkan angka valid yang tepat (/api/imports)
"""

import io
import json
import os
import sys
import uuid
import urllib.error
import urllib.parse
import urllib.request
import openpyxl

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


def upload_multipart(
    endpoint: str,
    fields: dict,
    filename: str,
    file_bytes: bytes,
    headers: dict | None = None,
) -> tuple[int, dict | str]:
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    body = io.BytesIO()

    # Regular form fields
    for k, v in fields.items():
        body.write(f"--{boundary}\r\n".encode("utf-8"))
        body.write(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        body.write(f"{v}\r\n".encode("utf-8"))

    # File field
    body.write(f"--{boundary}\r\n".encode("utf-8"))
    body.write(
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode("utf-8")
    )
    body.write(
        b"Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet\r\n\r\n"
    )
    body.write(file_bytes)
    body.write(b"\r\n")

    # Closing boundary
    body.write(f"--{boundary}--\r\n".encode("utf-8"))
    payload = body.getvalue()

    req_headers = headers.copy() if headers else {}
    req_headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req_headers["Content-Length"] = str(len(payload))

    req = urllib.request.Request(
        f"{BASE_URL}{endpoint}", data=payload, headers=req_headers, method="POST"
    )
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


def generate_fcid_excel_195() -> bytes:
    """Membuat file Excel FCID dengan tepat 195 baris valid."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FCID_MONITORING"

    headers = [
        "Promotion Code",
        "Promotion Desc",
        "Promo Start Date",
        "Promo End Date",
        "Promo Budget Hard",
        "Promo Budget Soft",
        "Principal",
        "Division",
    ]
    ws.append(headers)

    for i in range(1, 196):
        code = f"PROMO-FCID-2026-{i:04d}"
        desc = f"Program Promosi Nasional FFI {i:03d} Diskon Khusus"
        start_date = "2026-03-01"
        end_date = "2026-03-31"
        budget_hard = 10000000.0 + (i * 50000)
        budget_soft = 1000000.0 + (i * 10000)
        principal = "FFI"
        division = "FFI"
        ws.append([code, desc, start_date, end_date, budget_hard, budget_soft, principal, division])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def run_qa_suite():
    print("=" * 70)
    print("  AUTOMATED END-TO-END QA SUITE: FMCG DOCUMENT IMPORT & PROMO POSTING")
    print("=" * 70)

    # -------------------------------------------------------------
    # TC-01: Autentikasi Superadmin & Divisi FFI
    # -------------------------------------------------------------
    print("\n[TC-01] Autentikasi & Verifikasi Divisi Aktif...")
    status, auth_data = http_request(
        "/api/auth/login",
        method="POST",
        data={"username": "admin", "password": "Admin#2026"},
    )
    assert status == 200, f"Login gagal ({status}): {auth_data}"
    token = auth_data["access_token"]
    active_div_code = auth_data.get("active_division_code")
    active_div_id = auth_data.get("active_division_id")

    assert token, "Token JWT tidak ditemukan!"
    assert active_div_code == "FFI", f"Ekspektasi divisi aktif FFI, didapat: {active_div_code}"
    print(f"  ✓ Berhasil login sebagai: {auth_data['user']['full_name']} (Role Admin: {auth_data['user']['is_admin']})")
    print(f"  ✓ Divisi aktif terverifikasi: {active_div_code} (ID: {active_div_id})")

    headers = {
        "Authorization": f"Bearer {token}",
        "X-Division-Id": str(active_div_id),
    }

    # -------------------------------------------------------------
    # TC-02: Generate & Upload Dokumen Monitoring FCID (195 Baris)
    # -------------------------------------------------------------
    print("\n[TC-02] Upload Dokumen Monitoring FCID (195 Baris Valid) ke POST /api/imports...")
    excel_bytes = generate_fcid_excel_195()
    print(f"  ✓ File Excel dibuat di memory ({len(excel_bytes)} bytes, 195 baris data)")

    fields = {
        "file_type": "FCID_MONITORING",
        "division_id": str(active_div_id),
    }
    status, upload_json = upload_multipart(
        "/api/imports",
        fields=fields,
        filename="monitoring_fcid_195_test.xlsx",
        file_bytes=excel_bytes,
        headers=headers,
    )
    assert status in (200, 201), f"Upload gagal ({status}): {upload_json}"
    batch = upload_json.get("data") or upload_json.get("batch")
    batch_id = batch["batch_id"] if "batch_id" in batch else batch["id"]

    print(f"  ✓ Batch berhasil dibuat dengan ID: {batch_id}")
    print(f"  ✓ File Type tersimpan: {batch.get('file_type')} (Ternormalisasi ke canonical PROMO_FCID)")
    print(f"  ✓ Status Batch: {batch.get('status')}")
    print(f"  ✓ Total Rows di Upload Response: {batch.get('total_rows')}")

    assert batch.get("total_rows") == 195, f"Ekspektasi 195 total rows, didapat: {batch.get('total_rows')}"
    assert batch.get("file_type") == "PROMO_FCID", f"Ekspektasi PROMO_FCID, didapat: {batch.get('file_type')}"

    # Verifikasi detail batch di GET /api/imports/<batch_id>
    status, batch_detail_json = http_request(f"/api/imports/{batch_id}", headers=headers)
    assert status == 200, f"Gagal get detail batch: {batch_detail_json}"
    batch_detail = batch_detail_json.get("data", {})
    print(f"  ✓ Detail Batch di DB: Total={batch_detail.get('total_rows')}, Valid={batch_detail.get('valid_rows')}, Status={batch_detail.get('status')}")
    assert batch_detail.get("valid_rows") == 195, f"Ekspektasi 195 valid rows, didapat: {batch_detail.get('valid_rows')}"

    # -------------------------------------------------------------
    # TC-03: Verifikasi Paginasi & Metadata Review Staging
    # -------------------------------------------------------------
    print("\n[TC-03] Pengujian Paginasi & Metadata Halaman Review (/api/imports/<batch_id>/rows)...")

    # Halaman 1 (size=50)
    status, p1_data = http_request(f"/api/imports/{batch_id}/rows?page=1&size=50", headers=headers)
    assert status == 200, f"Gagal get page 1: {p1_data}"
    p1_rows = p1_data.get("data", [])
    p1_meta = p1_data.get("meta", {})
    p1_counts = p1_data.get("counts", {})
    assert len(p1_rows) == 50, f"Ekspektasi 50 baris di page 1, didapat: {len(p1_rows)}"
    print(f"  ✓ Halaman 1 (Page Size 50): Mendapatkan {len(p1_rows)} baris data, Total Halaman: {p1_meta.get('total_pages')}")
    print(f"  ✓ Counts Metadata: Total={p1_counts.get('total')}, Valid={p1_counts.get('valid')}")
    assert p1_counts.get("valid") == 195, f"Ekspektasi valid count 195, didapat: {p1_counts.get('valid')}"

    # Halaman 4 (size=50) -> sisa 45 baris
    status, p4_data = http_request(f"/api/imports/{batch_id}/rows?page=4&size=50", headers=headers)
    assert status == 200, f"Gagal get page 4: {p4_data}"
    p4_rows = p4_data.get("data", [])
    assert len(p4_rows) == 45, f"Ekspektasi 45 baris di page 4, didapat: {len(p4_rows)}"
    print(f"  ✓ Halaman 4 (Page Size 50): Mendapatkan sisa {len(p4_rows)} baris data (50x3 + 45 = 195 total)")

    # All rows (size=200)
    status, all_data = http_request(f"/api/imports/{batch_id}/rows?page=1&size=200", headers=headers)
    assert status == 200, f"Gagal get all rows: {all_data}"
    all_rows = all_data.get("data", [])
    assert len(all_rows) == 195, f"Ekspektasi 195 baris dengan size=200, didapat: {len(all_rows)}"
    print(f"  ✓ Request dengan Page Size 200: Berhasil memuat seluruh {len(all_rows)} baris sekaligus tanpa terpotong")

    # -------------------------------------------------------------
    # TC-04: Ajukan Approval lalu Posting Batch ke Master Promo
    # -------------------------------------------------------------
    print("\n[TC-04] Ajukan Batch ke Antrean Approval (/api/imports/<batch_id>/submit)...")
    status, submit_resp = http_request(
        f"/api/imports/{batch_id}/submit", method="POST", headers=headers
    )
    assert status == 200, f"Gagal mengajukan approval batch ({status}): {submit_resp}"
    assert submit_resp.get("data", {}).get("status") == "PENDING_APPROVAL"
    print("  ✓ Batch berhasil masuk antrean approval admin")

    print("\n[TC-04b] Setujui dan Posting Batch ke Sistem Master Promo (/api/imports/<batch_id>/approve)...")
    status, post_resp = http_request(f"/api/imports/{batch_id}/approve", method="POST", headers=headers)
    assert status == 200, f"Gagal approve/posting batch ({status}): {post_resp}"
    post_result = post_resp.get("data", {})

    created_promos = post_result.get("created_promos", 0)
    created_entries = post_result.get("created_entries", 0)
    post_status = post_result.get("status")

    print(f"  ✓ Status pasca posting: {post_status}")
    print(f"  ✓ Master Promo dibuat: {created_promos} (Ekspektasi: 195)")
    print(f"  ✓ Promo Entri dibuat: {created_entries} (Ekspektasi: 0 - Monitoring FCID hanya membuat Master Promo)")

    assert post_status == "POSTED", f"Ekspektasi status POSTED, didapat: {post_status}"
    assert created_promos == 195, f"Ekspektasi 195 promo dibuat, didapat: {created_promos}"
    assert created_entries == 0, f"Ekspektasi 0 promo entri dibuat, didapat: {created_entries}"

    # Verifikasi bahwa alert '0 promo' TIDAK TERJADI
    assert created_promos > 0, "FATAL BUG: 0 promo tersimpan!"
    print("  ✓ Verifikasi ALERT: Terkonfirmasi 195 promo berhasil disimpan (BUG '0 promo' TERATASI)!")

    # -------------------------------------------------------------
    # TC-05: Verifikasi Data Master Promo Tersimpan di Database
    # -------------------------------------------------------------
    print("\n[TC-05] Verifikasi Query Master Promo di /api/promo/master...")
    status, promos_data = http_request(f"/api/promo/master?division_id={active_div_id}&size=10", headers=headers)
    assert status == 200, f"Gagal mengambil promos: {promos_data}"

    meta = promos_data.get("meta", {})
    total_promos_db = meta.get("total", 0)
    print(f"  ✓ Total Master Promo di Database untuk Divisi FFI: {total_promos_db} data")
    assert total_promos_db >= 195, f"Ekspektasi minimal 195 promo di DB, didapat: {total_promos_db}"

    # Verifikasi sampel data promo yang tersimpan
    sample_promo = promos_data.get("data", [])[0]
    print(f"  ✓ Sampel Master Promo Terdaftar: Kode={sample_promo.get('kode_promo')}, Nama='{sample_promo.get('nama_promo')}', Jenis={sample_promo.get('jenis_promo')}")

    # -------------------------------------------------------------
    # TC-06: Proteksi Pencegahan Double-Posting
    # -------------------------------------------------------------
    print("\n[TC-06] Uji Proteksi Pencegahan Double-Posting...")
    status, repost_result = http_request(f"/api/imports/{batch_id}/post", method="POST", headers=headers)
    print(f"  ✓ Respons posting ulang batch yang sudah terisi: HTTP {status}")
    assert status in (400, 409, 422), f"Seharusnya ditolak, tetapi return: {status}"
    print(f"  ✓ Pesan penolakan aman: {repost_result}")

    # -------------------------------------------------------------
    # TC-07: Riwayat Batch Dokumen Menampilkan Angka Valid yang Tepat
    # -------------------------------------------------------------
    print("\n[TC-07] Verifikasi Riwayat Batch Dokumen (/api/imports?division_id=...)...")
    status, batches_resp = http_request(f"/api/imports?division_id={active_div_id}", headers=headers)
    assert status == 200, f"Gagal get batches: {batches_resp}"
    batches_list = batches_resp.get("data", []) or batches_resp.get("batches", [])
    current_batch = next((b for b in batches_list if b["id"] == str(batch_id)), None)
    assert current_batch is not None, "Batch tidak ditemukan di riwayat!"

    print(f"  ✓ Batch di riwayat: ID={current_batch.get('id')}, Status={current_batch.get('status')}")
    print(f"  ✓ Kolom Riwayat: Total={current_batch.get('total_rows')}, Valid={current_batch.get('valid_rows')}, Warning={current_batch.get('warning_rows')}, Error={current_batch.get('error_rows')}")
    assert current_batch.get("valid_rows") == 195, f"Ekspektasi valid_rows 195 di riwayat, didapat: {current_batch.get('valid_rows')}"

    print("\n" + "=" * 70)
    print("  HASIL AKHIR: SELURUH 7/7 TEST CASE QA E2E BERHASIL 100% SUKSES!  ")
    print("=" * 70)
    return True


if __name__ == "__main__":
    success = run_qa_suite()
    if not success:
        sys.exit(1)
