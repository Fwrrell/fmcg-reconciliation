import io
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import openpyxl
import pytest

from app import create_app, db
from app.models.audit import PromoAudit
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiNd, RealisasiProgram
from app.models.user import AppUser, AuthEvent, AuthSession, Division, UserDivision
from app.services.password_service import hash_password
from app.services.promo_service import normalize_promo_code


@pytest.fixture
def nd_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div_a = Division(
            code=f"NDA_{suffix}",
            label=f"ND Div A {suffix}",
            principal="FFI",
            sort_order=95,
            is_active=True,
        )
        div_b = Division(
            code=f"NDB_{suffix}",
            label=f"ND Div B {suffix}",
            principal="KINO",
            sort_order=96,
            is_active=True,
        )
        db.session.add_all([div_a, div_b])
        db.session.flush()

        staff = AppUser(
            username=f"nd_staff_{suffix}",
            email=f"nd_staff_{suffix}@demo.local",
            full_name="ND Staff",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        checker = AppUser(
            username=f"nd_admin_{suffix}",
            email=f"nd_admin_{suffix}@demo.local",
            full_name="ND Admin",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        other_user = AppUser(
            username=f"nd_other_{suffix}",
            email=f"nd_other_{suffix}@demo.local",
            full_name="ND Other",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_b.id,
        )
        db.session.add_all([staff, checker, other_user])
        db.session.flush()

        db.session.add_all([
            UserDivision(user_id=staff.id, division_id=div_a.id, role="STAFF"),
            UserDivision(user_id=checker.id, division_id=div_a.id, role="ADMIN"),
            UserDivision(user_id=other_user.id, division_id=div_b.id, role="STAFF"),
        ])

        kode = f"NDTEST-{suffix}"
        promo = Promo(
            division_id=div_a.id,
            jenis_promo="OFF_INVOICE",
            kode_promo=kode,
            kode_promo_norm=normalize_promo_code(kode),
            nama_promo=f"Promo ND Test {suffix}",
            periode_type="MONTHLY",
            periode_month="2026-07",
            budget_gross=Decimal("50000000.00"),
            is_ppn_included=True,
            ppn_rate=Decimal("11.00"),
            is_claimable=True,
            status="APPROVED",
            created_by=checker.id,
        )
        db.session.add(promo)
        db.session.flush()

        e1 = PromoEntri(
            promo_id=promo.id,
            division_id=div_a.id,
            outlet_name="TOKO MAJU",
            no_dokumen=f"KW-ND-1-{suffix}",
            tgl_dokumen=datetime(2026, 7, 15),
            periode_month="2026-07",
            nominal=Decimal("1000000.00"),
            source="MANUAL",
            status="APPROVED",
            created_by=staff.id,
            approved_by=checker.id,
        )
        e2 = PromoEntri(
            promo_id=promo.id,
            division_id=div_a.id,
            outlet_name="TOKO JAYA",
            no_dokumen=f"KW-ND-2-{suffix}",
            tgl_dokumen=datetime(2026, 7, 20),
            periode_month="2026-07",
            nominal=Decimal("500000.00"),
            source="MANUAL",
            status="APPROVED",
            created_by=staff.id,
            approved_by=checker.id,
        )
        db.session.add_all([e1, e2])
        db.session.commit()

        client = app.test_client()

        def login_headers(username: str, div_id: uuid.UUID) -> dict[str, str]:
            r = client.post(
                "/api/auth/login",
                json={"username": username, "password": "DemoPass#2026!"},
            )
            assert r.status_code == 200, r.get_json()
            token = r.get_json()["access_token"]
            return {
                "Authorization": f"Bearer {token}",
                "X-Division-Id": str(div_id),
            }

        staff_headers = login_headers(staff.username, div_a.id)
        checker_headers = login_headers(checker.username, div_a.id)
        other_headers = login_headers(other_user.username, div_b.id)

        yield {
            "app": app,
            "client": client,
            "div_a": div_a,
            "div_b": div_b,
            "promo": promo,
            "staff": staff,
            "checker": checker,
            "staff_headers": staff_headers,
            "checker_headers": checker_headers,
            "other_headers": other_headers,
            "suffix": suffix,
        }

        # Cleanup test records in dependency order
        db.session.rollback()
        user_ids = [staff.id, checker.id, other_user.id]
        real_ids = [
            r.id for r in Realisasi.query.filter_by(division_id=div_a.id).all()
        ]
        if real_ids:
            RealisasiNd.query.filter(RealisasiNd.realisasi_id.in_(real_ids)).delete(
                synchronize_session=False
            )
            RealisasiBaris.query.filter(RealisasiBaris.realisasi_id.in_(real_ids)).delete(
                synchronize_session=False
            )
            RealisasiProgram.query.filter(RealisasiProgram.realisasi_id.in_(real_ids)).delete(
                synchronize_session=False
            )
            Realisasi.query.filter(Realisasi.id.in_(real_ids)).delete(
                synchronize_session=False
            )
        PromoAudit.query.filter_by(division_id=div_a.id).delete(synchronize_session=False)
        PromoEntri.query.filter_by(division_id=div_a.id).delete(synchronize_session=False)
        Promo.query.filter_by(division_id=div_a.id).delete(synchronize_session=False)
        AuthEvent.query.filter(AuthEvent.user_id.in_(user_ids)).delete(
            synchronize_session=False
        )
        AuthSession.query.filter(AuthSession.user_id.in_(user_ids)).delete(
            synchronize_session=False
        )
        UserDivision.query.filter(
            UserDivision.division_id.in_([div_a.id, div_b.id])
        ).delete(synchronize_session=False)
        AppUser.query.filter(AppUser.id.in_(user_ids)).delete(
            synchronize_session=False
        )
        Division.query.filter(
            Division.id.in_([div_a.id, div_b.id])
        ).delete(synchronize_session=False)
        db.session.commit()


def test_manual_realisasi_with_header_nd_and_zero_pembanding(nd_env):
    client = nd_env["client"]
    headers = nd_env["staff_headers"]
    promo = nd_env["promo"]

    # Create manual realisasi with no_nd and total_pembanding = 0 (rejected by principal)
    resp = client.post(
        "/api/realisasi",
        json={
            "periode_month": "2026-07",
            "tgl_input": "2026-07-31",
            "kategori": "KWITANSI",
            "no_nd": "ND-MANUAL-001",
            "total_pembanding": 0,
            "programs": [{"promo_id": str(promo.id), "nominal": 250000}],
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.get_json()
    data = resp.get_json()["data"]
    assert data["no_nd"] == "ND-MANUAL-001"
    assert data["header_no_nd"] == "ND-MANUAL-001"
    assert data["has_pembanding"] is True
    assert data["total_pembanding"] == 0.0
    assert data["selisih"] == 250000.0

    # Update header ND & pembanding via PATCH /api/realisasi/<id>
    resp_upd = client.patch(
        f"/api/realisasi/{data['id']}",
        json={
            "no_nd": "ND-MANUAL-001-REV",
            "total_pembanding": 200000,
        },
        headers=headers,
    )
    assert resp_upd.status_code == 200, resp_upd.get_json()
    updated = resp_upd.get_json()["data"]
    assert updated["no_nd"] == "ND-MANUAL-001-REV"
    assert updated["total_pembanding"] == 200000.0
    assert updated["selisih"] == 50000.0


def test_rollup_realisasi_nd_per_baris_even_after_approved(nd_env):
    client = nd_env["client"]
    staff_headers = nd_env["staff_headers"]
    checker_headers = nd_env["checker_headers"]
    other_headers = nd_env["other_headers"]
    suffix = nd_env["suffix"]

    # 1. Generate from kwitansi
    gen_resp = client.post(
        "/api/realisasi/generate",
        json={"periode_month": "2026-07", "dry_run": False},
        headers=staff_headers,
    )
    assert gen_resp.status_code == 200, gen_resp.get_json()
    real_id = gen_resp.get_json()["data"]["created_ids"][0]

    # 2. Submit & Approve BEFORE ND arrives (Option A workflow)
    sub_resp = client.post(f"/api/realisasi/{real_id}/submit", headers=staff_headers)
    assert sub_resp.status_code == 200
    app_resp = client.post(f"/api/realisasi/{real_id}/approve", headers=checker_headers)
    assert app_resp.status_code == 200

    # 3. Fetch detail and get baris IDs
    det_resp = client.get(f"/api/realisasi/{real_id}", headers=staff_headers)
    assert det_resp.status_code == 200
    detail = det_resp.get_json()["data"]
    assert detail["status"] == "APPROVED"
    assert len(detail["baris"]) == 2
    assert detail["has_pembanding"] is False

    b1, b2 = detail["baris"][0], detail["baris"][1]

    # Cross-division guard check
    forbidden_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={"no_nd": "ND-HACK"},
        headers=other_headers,
    )
    assert forbidden_resp.status_code == 403

    # 4. Input ND & pembanding per baris on APPROVED realisasi
    nd_no = f"ND-FFI-{suffix}"
    nd_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "no_nd": nd_no,
            "baris": [
                {
                    "id": b1["id"],
                    "no_nd": nd_no,
                    "nilai_pembanding": 950000,
                    "nilai_adjustment": -50000,
                },
                {
                    "id": b2["id"],
                    "no_nd": nd_no,
                    "nilai_pembanding": 500000,
                    "nilai_adjustment": 0,
                },
            ],
        },
        headers=staff_headers,
    )
    assert nd_resp.status_code == 200, nd_resp.get_json()
    nd_data = nd_resp.get_json()["data"]

    assert nd_data["no_nd"] == nd_no
    assert nd_data["has_pembanding"] is True
    assert nd_data["total_bruto"] == 1500000.0
    assert nd_data["total_pembanding"] == 1450000.0
    assert nd_data["selisih"] == 50000.0
    baris_by_id = {b["id"]: b for b in nd_data["baris"]}
    assert baris_by_id[b1["id"]]["no_nd"] == nd_no
    assert baris_by_id[b1["id"]]["nilai_pembanding"] == 950000.0
    assert baris_by_id[b1["id"]]["nilai_adjustment"] == -50000.0
    assert baris_by_id[b1["id"]]["selisih_pembanding"] == b1["nilai_realisasi"] - 950000.0
    assert baris_by_id[b2["id"]]["no_nd"] == nd_no
    assert baris_by_id[b2["id"]]["nilai_pembanding"] == 500000.0

    # 5. Search in list by ND number
    list_resp = client.get(f"/api/realisasi?q={nd_no}", headers=staff_headers)
    assert list_resp.status_code == 200
    rows = list_resp.get_json()["data"]
    assert len(rows) == 1
    assert rows[0]["id"] == real_id
    assert rows[0]["no_nd"] == nd_no
    assert rows[0]["total_pembanding"] == 1450000.0

    # 6. Verify audit trail
    audit = PromoAudit.query.filter_by(
        entity="realisasi",
        entity_id=uuid.UUID(real_id),
        action="UPDATE_ND_PEMBANDING",
    ).first()
    assert audit is not None
    assert audit.detail["new"]["no_nd"] == nd_no
    assert audit.detail["new"]["total_pembanding"] == 1450000.0

    # 7. Verify export XLSX includes ND columns
    exp_resp = client.get(f"/api/realisasi/export.xlsx?q={nd_no}", headers=staff_headers)
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    ws = wb.active
    headers_row = [cell.value for cell in ws[1]]
    assert "Nomor ND" in headers_row
    assert "Pembanding ND" in headers_row
    assert "Selisih Variance" in headers_row
    nd_col_idx = headers_row.index("Nomor ND") + 1
    assert ws.cell(row=2, column=nd_col_idx).value == nd_no


def test_multi_nd_items_dynamic_update_search_export_and_legacy(nd_env):
    client = nd_env["client"]
    headers = nd_env["staff_headers"]
    suffix = nd_env["suffix"]

    gen_resp = client.post(
        "/api/realisasi/generate",
        json={"periode_month": "2026-07", "dry_run": False},
        headers=headers,
    )
    assert gen_resp.status_code == 200, gen_resp.get_json()
    real_id = gen_resp.get_json()["data"]["created_ids"][0]

    detail_resp = client.get(f"/api/realisasi/{real_id}", headers=headers)
    assert detail_resp.status_code == 200
    detail = detail_resp.get_json()["data"]
    assert len(detail["baris"]) == 2
    b1, b2 = detail["baris"][0], detail["baris"][1]

    seed_baris = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "baris": [
                {"id": b1["id"], "nilai_pembanding": 1450000.00},
                {"id": b2["id"], "nilai_pembanding": 500000.00},
            ]
        },
        headers=headers,
    )
    assert seed_baris.status_code == 200, seed_baris.get_json()
    seeded = seed_baris.get_json()["data"]
    assert seeded["total_pembanding"] == pytest.approx(1950000.00)
    assert seeded["has_pembanding"] is True

    nd_a = f"ND-A-{suffix}"
    nd_b = f"ND-B-{suffix}"
    multi_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {
                    "no_nd": nd_a,
                    "nilai_pembanding": 400000.25,
                    "catatan": "Cicilan pertama",
                },
                {"no_nd": nd_b, "nilai_pembanding": 300000.10},
            ],
            "clear_baris_pembanding": True,
        },
        headers=headers,
    )
    assert multi_resp.status_code == 200, multi_resp.get_json()
    multi = multi_resp.get_json()["data"]
    assert multi["header_no_nd"] == nd_a
    assert multi["no_nd"] == f"{nd_a} (+1)"
    assert multi["nd_list"] == [nd_a, nd_b]
    assert len(multi["nd_items"]) == 2
    assert multi["nd_items"][0]["no_nd"] == nd_a
    assert multi["nd_items"][0]["nilai_pembanding"] == pytest.approx(400000.25)
    assert multi["nd_items"][0]["catatan"] == "Cicilan pertama"
    assert multi["nd_items"][1]["no_nd"] == nd_b
    assert multi["nd_items"][1]["nilai_pembanding"] == pytest.approx(300000.10)
    assert multi["header_total_pembanding"] == pytest.approx(700000.35)
    assert multi["total_pembanding"] == pytest.approx(700000.35)
    assert multi["selisih"] == pytest.approx(1500000.00 - 700000.35)
    assert multi["has_pembanding"] is True
    assert all(row["nilai_pembanding"] is None for row in multi["baris"])

    dup_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {"no_nd": nd_a, "nilai_pembanding": 1000},
                {"no_nd": nd_a.lower(), "nilai_pembanding": 2000},
            ]
        },
        headers=headers,
    )
    assert dup_resp.status_code == 400
    assert "duplikat" in dup_resp.get_json()["error"]["message"].lower()

    empty_no_nd_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={"nd_items": [{"no_nd": "   ", "nilai_pembanding": 1000}]},
        headers=headers,
    )
    assert empty_no_nd_resp.status_code == 400

    negative_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={"nd_items": [{"no_nd": "ND-NEG", "nilai_pembanding": -1}]},
        headers=headers,
    )
    assert negative_resp.status_code == 400

    bad_flag_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [{"no_nd": "ND-FLAG", "nilai_pembanding": 1000}],
            "clear_baris_pembanding": "yes",
        },
        headers=headers,
    )
    assert bad_flag_resp.status_code == 400

    unchanged = client.get(f"/api/realisasi/{real_id}", headers=headers)
    assert unchanged.status_code == 200
    unchanged_data = unchanged.get_json()["data"]
    assert [item["no_nd"] for item in unchanged_data["nd_items"]] == [nd_a, nd_b]

    nd_c = f"ND-C-{suffix}"
    updated_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {"no_nd": nd_a, "nilai_pembanding": 450000.50, "catatan": "Revisi"},
                {"no_nd": nd_c},
            ]
        },
        headers=headers,
    )
    assert updated_resp.status_code == 200, updated_resp.get_json()
    updated = updated_resp.get_json()["data"]
    assert [item["no_nd"] for item in updated["nd_items"]] == [nd_a, nd_c]
    assert updated["nd_items"][0]["nilai_pembanding"] == pytest.approx(450000.50)
    assert updated["nd_items"][1]["nilai_pembanding"] is None
    assert updated["header_no_nd"] == nd_a
    assert updated["no_nd"] == f"{nd_a} (+1)"
    assert updated["nd_list"] == [nd_a, nd_c]
    assert updated["header_total_pembanding"] == pytest.approx(450000.50)
    assert updated["total_pembanding"] == pytest.approx(450000.50)
    assert updated["selisih"] == pytest.approx(1500000.00 - 450000.50)
    assert updated["has_pembanding"] is True

    list_resp = client.get(f"/api/realisasi?q={nd_c}", headers=headers)
    assert list_resp.status_code == 200
    rows = list_resp.get_json()["data"]
    assert len(rows) == 1
    assert rows[0]["id"] == real_id
    assert [item["no_nd"] for item in rows[0]["nd_items"]] == [nd_a, nd_c]

    exp_resp = client.get(f"/api/realisasi/export.xlsx?q={nd_c}", headers=headers)
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    ws = wb.active
    headers_row = [cell.value for cell in ws[1]]
    nd_col_idx = headers_row.index("Nomor ND") + 1
    pembanding_col_idx = headers_row.index("Pembanding ND") + 1
    selisih_col_idx = headers_row.index("Selisih Variance") + 1
    assert ws.cell(row=2, column=nd_col_idx).value == f"{nd_a}, {nd_c}"
    assert ws.cell(row=2, column=pembanding_col_idx).value == pytest.approx(450000.50)
    assert ws.cell(row=2, column=selisih_col_idx).value == pytest.approx(
        1500000.00 - 450000.50
    )

    clear_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={"nd_items": []},
        headers=headers,
    )
    assert clear_resp.status_code == 200, clear_resp.get_json()
    cleared = clear_resp.get_json()["data"]
    assert cleared["nd_items"] == []
    assert cleared["header_no_nd"] is None
    assert cleared["no_nd"] is None
    assert cleared["has_pembanding"] is False
    assert cleared["total_pembanding"] is None
    assert cleared["selisih"] == pytest.approx(0.0)

    legacy_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={"no_nd": f"ND-LEGACY-{suffix}", "total_pembanding": 123456.78},
        headers=headers,
    )
    assert legacy_resp.status_code == 200, legacy_resp.get_json()
    legacy = legacy_resp.get_json()["data"]
    assert legacy["header_no_nd"] == f"ND-LEGACY-{suffix}"
    assert legacy["no_nd"] == f"ND-LEGACY-{suffix}"
    assert legacy["total_pembanding"] == pytest.approx(123456.78)
    assert legacy["selisih"] == pytest.approx(1500000.00 - 123456.78)
    assert legacy["nd_items"] == []


def test_realisasi_nd_faktur_and_settlement_fields(nd_env):
    client = nd_env["client"]
    headers = nd_env["staff_headers"]
    promo = nd_env["promo"]
    suffix = nd_env["suffix"]

    create_resp = client.post(
        "/api/realisasi",
        json={
            "periode_month": "2026-07",
            "tgl_input": "2026-07-18",
            "kategori": "KWITANSI",
            "programs": [{"promo_id": str(promo.id), "nominal": 1500000}],
        },
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.get_json()
    real_id = create_resp.get_json()["data"]["id"]

    # Negative rupiah_pelunasan_nd & bad date rejected 400
    bad_amt = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {
                    "no_nd": f"ND-SET-{suffix}-1",
                    "rupiah_pelunasan_nd": -100,
                }
            ]
        },
        headers=headers,
    )
    assert bad_amt.status_code == 400

    bad_date = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {
                    "no_nd": f"ND-SET-{suffix}-1",
                    "tanggal_pelunasan_nd": "25-12-2026",
                }
            ]
        },
        headers=headers,
    )
    assert bad_date.status_code == 400

    faktur_1 = f"FAK-{suffix}-001"
    faktur_2 = f"FAK-{suffix}-002"
    save_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {
                    "no_nd": f"ND-SET-{suffix}-1",
                    "nilai_pembanding": 1000000,
                    "nomor_faktur": faktur_1,
                    "tanggal_pelunasan_nd": "2026-08-05",
                    "rupiah_pelunasan_nd": 450000.75,
                    "catatan": "Pelunasan tahap 1",
                },
                {
                    "no_nd": f"ND-SET-{suffix}-2",
                    "nilai_pembanding": 500000,
                    "nomor_faktur": faktur_2,
                    "tanggal_pelunasan_nd": "2026-08-12",
                    "rupiah_pelunasan_nd": 549999.25,
                },
            ]
        },
        headers=headers,
    )
    assert save_resp.status_code == 200, save_resp.get_json()
    saved = save_resp.get_json()["data"]
    assert saved["total_rupiah_pelunasan_nd"] == pytest.approx(1000000.00)
    assert saved["nd_items"][0]["nomor_faktur"] == faktur_1
    assert saved["nd_items"][0]["tanggal_pelunasan_nd"] == "2026-08-05"
    assert saved["nd_items"][0]["rupiah_pelunasan_nd"] == pytest.approx(450000.75)
    assert saved["nd_items"][1]["nomor_faktur"] == faktur_2
    assert saved["nd_items"][1]["tanggal_pelunasan_nd"] == "2026-08-12"
    assert saved["nd_items"][1]["rupiah_pelunasan_nd"] == pytest.approx(549999.25)

    # Search by nomor_faktur in GET /api/realisasi
    list_resp = client.get(f"/api/realisasi?q={faktur_2}", headers=headers)
    assert list_resp.status_code == 200
    list_rows = list_resp.get_json()["data"]
    assert len(list_rows) == 1
    assert list_rows[0]["id"] == real_id
    assert list_rows[0]["total_rupiah_pelunasan_nd"] == pytest.approx(1000000.00)

    # XLSX Export contains Nomor Faktur, Tanggal Pelunasan ND, Rupiah Pelunasan ND
    exp_resp = client.get(f"/api/realisasi/export.xlsx?q={faktur_1}", headers=headers)
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    ws = wb.active
    headers_row = [cell.value for cell in ws[1]]
    assert ws.cell(row=2, column=headers_row.index("Nomor Faktur") + 1).value == f"{faktur_1}, {faktur_2}"
    assert ws.cell(row=2, column=headers_row.index("Tanggal Pelunasan ND") + 1).value == "2026-08-05, 2026-08-12"
    assert ws.cell(row=2, column=headers_row.index("Rupiah Pelunasan ND") + 1).value == pytest.approx(1000000.00)

    # Finding #10: nd_items without nilai_pembanding must persist and return None (not 0.0)
    no_pemb_resp = client.patch(
        f"/api/realisasi/{real_id}/nd",
        json={
            "nd_items": [
                {
                    "no_nd": f"ND-NOPEMB-{suffix}",
                    "nomor_faktur": f"FAK-NP-{suffix}",
                    "rupiah_pelunasan_nd": 250000,
                }
            ]
        },
        headers=headers,
    )
    assert no_pemb_resp.status_code == 200, no_pemb_resp.get_json()
    no_pemb = no_pemb_resp.get_json()["data"]
    assert no_pemb["has_pembanding"] is False
    assert no_pemb["total_pembanding"] is None
    assert no_pemb["header_total_pembanding"] is None
    assert no_pemb["total_rupiah_pelunasan_nd"] == pytest.approx(250000.00)
