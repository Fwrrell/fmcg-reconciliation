import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app import create_app, db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.promo import Promo
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.user import AppUser, AuthEvent, AuthSession, Division, UserDivision
from app.services.password_service import hash_password
from app.services.promo_service import normalize_promo_code


@pytest.fixture
def decimal_claim_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"DCL{suffix[:5]}",
            label=f"Decimal Claim {suffix}",
            principal="DEMO",
            sort_order=97,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        staff = AppUser(
            username=f"dcl_staff_{suffix}",
            email=f"dcl_staff_{suffix}@demo.local",
            full_name="Decimal Claim Staff",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        db.session.add(staff)
        db.session.flush()
        db.session.add(
            UserDivision(user_id=staff.id, division_id=div.id, role="STAFF")
        )

        kode = f"CLAIMDEC-{suffix}"
        promo = Promo(
            division_id=div.id,
            jenis_promo="OFF_INVOICE",
            kode_promo=kode,
            kode_promo_norm=normalize_promo_code(kode),
            nama_promo=f"Promo Decimal Claim {suffix}",
            periode_type="MONTHLY",
            periode_month="2026-09",
            budget_gross=Decimal("50000000.00"),
            ppn_type="PPN_KELUARAN",
            is_ppn_included=False,
            ppn_rate=Decimal("11.00"),
            pph_rate=Decimal("0.00"),
            is_claimable=True,
            status="APPROVED",
            created_by=staff.id,
        )
        db.session.add(promo)
        db.session.commit()

        client = app.test_client()
        login_resp = client.post(
            "/api/auth/login",
            json={"username": staff.username, "password": "DemoPass#2026!"},
        )
        assert login_resp.status_code == 200, login_resp.get_json()
        headers = {
            "Authorization": f"Bearer {login_resp.get_json()['access_token']}",
            "X-Division-Id": str(div.id),
        }

        now = datetime.now(timezone.utc)
        realisasi = Realisasi(
            division_id=div.id,
            promo_id=promo.id,
            periode_month="2026-09",
            kategori="KWITANSI",
            sumber="MANUAL",
            total_bruto=Decimal("1573272.45"),
            porsi_principal=Decimal("1573272.45"),
            porsi_distributor=Decimal("0.00"),
            has_baris=True,
            status="APPROVED",
            created_by=staff.id,
            approved_by=staff.id,
            approved_at=now,
        )
        db.session.add(realisasi)
        db.session.flush()
        db.session.add(
            RealisasiProgram(
                realisasi_id=realisasi.id,
                division_id=div.id,
                promo_id=promo.id,
                nominal=Decimal("1573272.45"),
                is_primary=True,
            )
        )
        baris_a = RealisasiBaris(
            realisasi_id=realisasi.id,
            division_id=div.id,
            promo_id=promo.id,
            no_invoice=f"INV-DEC-A-{suffix}",
            outlet_name="Outlet Decimal A",
            nilai_bruto=Decimal("786636.00"),
            nilai_realisasi=Decimal("786636.00"),
        )
        baris_b = RealisasiBaris(
            realisasi_id=realisasi.id,
            division_id=div.id,
            promo_id=promo.id,
            no_invoice=f"INV-DEC-B-{suffix}",
            outlet_name="Outlet Decimal B",
            nilai_bruto=Decimal("786636.45"),
            nilai_realisasi=Decimal("786636.45"),
        )
        db.session.add_all([baris_a, baris_b])
        db.session.commit()

        yield {
            "app": app,
            "client": client,
            "headers": headers,
            "div": div,
            "staff": staff,
            "promo": promo,
            "baris_a": baris_a,
            "baris_b": baris_b,
            "suffix": suffix,
        }

        db.session.rollback()
        ClaimAlokasi.query.filter_by(division_id=div.id).delete(
            synchronize_session=False
        )
        ClaimProgram.query.filter_by(division_id=div.id).delete(
            synchronize_session=False
        )
        Claim.query.filter_by(division_id=div.id).delete(synchronize_session=False)
        real_ids = [
            row.id for row in Realisasi.query.filter_by(division_id=div.id).all()
        ]
        if real_ids:
            RealisasiBaris.query.filter(
                RealisasiBaris.realisasi_id.in_(real_ids)
            ).delete(synchronize_session=False)
            RealisasiProgram.query.filter(
                RealisasiProgram.realisasi_id.in_(real_ids)
            ).delete(synchronize_session=False)
            Realisasi.query.filter(Realisasi.id.in_(real_ids)).delete(
                synchronize_session=False
            )
        PromoAudit.query.filter_by(division_id=div.id).delete(
            synchronize_session=False
        )
        Promo.query.filter_by(division_id=div.id).delete(synchronize_session=False)
        AuthEvent.query.filter_by(user_id=staff.id).delete(synchronize_session=False)
        AuthSession.query.filter_by(user_id=staff.id).delete(
            synchronize_session=False
        )
        UserDivision.query.filter_by(user_id=staff.id).delete(
            synchronize_session=False
        )
        AppUser.query.filter_by(id=staff.id).delete(synchronize_session=False)
        Division.query.filter_by(id=div.id).delete(synchronize_session=False)
        db.session.commit()


def test_claim_decimal_creation_principal_and_allocation(decimal_claim_env):
    client = decimal_claim_env["client"]
    headers = decimal_claim_env["headers"]
    promo = decimal_claim_env["promo"]
    suffix = decimal_claim_env["suffix"]

    create_a = client.post(
        "/api/claim",
        json={
            "no_claim": f"CLM-DEC-A-{suffix}",
            "tgl_claim": "2026-09-15",
            "dpp": 786636,
            # Attempted client-side tax tampering must be ignored
            "ppn": 999999,
            "ppn_amount": 999999,
            "pph": 500000,
            "pph_amount": 500000,
            "total_claim": 1000,
            "programs": [
                {"promo_id": str(promo.id), "nominal": 786636, "is_primary": True}
            ],
        },
        headers=headers,
    )
    assert create_a.status_code == 201, create_a.get_json()
    claim_a = create_a.get_json()["data"]
    assert claim_a["ppn_type"] == "PPN_KELUARAN"
    assert claim_a["dpp"] == pytest.approx(786636.0)
    assert claim_a["ppn_amount"] == pytest.approx(86529.96)
    assert claim_a["pph_amount"] == pytest.approx(0.0)
    assert claim_a["total_claim"] == pytest.approx(873165.96)
    assert claim_a["programs"][0]["nominal"] == pytest.approx(873165.96)

    create_b = client.post(
        "/api/claim",
        json={
            "no_claim": f"CLM-DEC-B-{suffix}",
            "tgl_claim": "2026-09-16",
            "programs": [
                {"promo_id": str(promo.id), "nominal": 786636.45, "is_primary": True}
            ],
        },
        headers=headers,
    )
    assert create_b.status_code == 201, create_b.get_json()
    claim_b = create_b.get_json()["data"]
    assert claim_b["dpp"] == pytest.approx(786636.45)
    assert claim_b["total_claim"] == pytest.approx(873166.46)

    principal_a = client.post(
        f"/api/claim/{claim_a['id']}/principal-status",
        json={
            "status_principal": "DISETUJUI",
            "amount_approved_principal": 873165.45,
            "tgl_persetujuan_principal": "2026-09-20",
        },
        headers=headers,
    )
    assert principal_a.status_code == 200, principal_a.get_json()
    principal_a_data = principal_a.get_json()["data"]
    assert principal_a_data["amount_approved"] == pytest.approx(873165.45)
    assert principal_a_data["selisih"] == pytest.approx(-0.51)

    principal_b = client.post(
        f"/api/claim/{claim_b['id']}/principal-status",
        json={
            "status_principal": "DISETUJUI",
            "amount_approved_principal": 873000.25,
            "tgl_persetujuan_principal": "2026-09-20",
        },
        headers=headers,
    )
    assert principal_b.status_code == 200, principal_b.get_json()
    principal_b_data = principal_b.get_json()["data"]
    assert principal_b_data["amount_approved"] == pytest.approx(873000.25)
    assert principal_b_data["selisih"] == pytest.approx(-166.21)

    allocate_a = client.post(
        f"/api/claim/{claim_a['id']}/alokasi",
        json={
            "realisasi_baris_id": str(decimal_claim_env["baris_a"].id),
            "nominal": 786636,
        },
        headers=headers,
    )
    assert allocate_a.status_code == 201, allocate_a.get_json()
    assert allocate_a.get_json()["data"]["nominal"] == pytest.approx(786636.0)

    detail_a = client.get(f"/api/claim/{claim_a['id']}", headers=headers)
    assert detail_a.status_code == 200
    detail_a_data = detail_a.get_json()["data"]
    assert detail_a_data["total_alokasi"] == pytest.approx(786636.0)
    assert detail_a_data["sisa_alokasi"] == pytest.approx(86529.96)
    assert detail_a_data["alokasi"][0]["nominal"] == pytest.approx(786636.0)

    allocate_b = client.post(
        f"/api/claim/{claim_b['id']}/alokasi",
        json={
            "realisasi_baris_id": str(decimal_claim_env["baris_b"].id),
            "nominal": 786636.45,
        },
        headers=headers,
    )
    assert allocate_b.status_code == 201, allocate_b.get_json()
    assert allocate_b.get_json()["data"]["nominal"] == pytest.approx(786636.45)

    detail_b = client.get(f"/api/claim/{claim_b['id']}", headers=headers)
    assert detail_b.status_code == 200
    detail_b_data = detail_b.get_json()["data"]
    assert detail_b_data["total_alokasi"] == pytest.approx(786636.45)
    assert detail_b_data["sisa_alokasi"] == pytest.approx(86530.01)


def test_claim_multi_program_mixed_tax_types_readonly(decimal_claim_env):
    from app.models.setting import PphRate

    client = decimal_claim_env["client"]
    headers = decimal_claim_env["headers"]
    div = decimal_claim_env["div"]
    staff = decimal_claim_env["staff"]
    suffix = decimal_claim_env["suffix"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    pph0 = PphRate.query.filter_by(is_default=True).first()
    assert pph23 is not None

    p_keluaran = Promo(
        division_id=div.id,
        jenis_promo="ON_INVOICE",
        kode_promo=f"CLM-KEL-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-KEL-{suffix}"),
        nama_promo="Promo PPN Keluaran",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("10000000.00"),
        budget_gross=Decimal("10000000.00"),
        ppn_type="PPN_KELUARAN",
        is_ppn_included=False,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph23.id,
        pph_rate=Decimal("2.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    p_masukan = Promo(
        division_id=div.id,
        jenis_promo="OFF_INVOICE",
        kode_promo=f"CLM-MAS-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-MAS-{suffix}"),
        nama_promo="Promo PPN Masukan",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("10000000.00"),
        budget_gross=Decimal("10000000.00"),
        ppn_type="PPN_MASUKAN",
        is_ppn_included=True,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph23.id,
        pph_rate=Decimal("2.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    p_direct = Promo(
        division_id=div.id,
        jenis_promo="OFF_INVOICE",
        kode_promo=f"CLM-DIR-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-DIR-{suffix}"),
        nama_promo="Promo PPN Direct",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("10000000.00"),
        budget_gross=Decimal("10000000.00"),
        ppn_type="PPN_DIRECT",
        is_ppn_included=True,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph0.id if pph0 else None,
        pph_rate=Decimal("0.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    db.session.add_all([p_keluaran, p_masukan, p_direct])
    db.session.commit()

    resp = client.post(
        "/api/claim",
        headers=headers,
        json={
            "no_claim": f"CLM-MIX-{suffix}",
            "tgl_claim": "2026-09-18",
            "ppn_amount": 12345,
            "pph_amount": 67890,
            "programs": [
                {"promo_id": str(p_keluaran.id), "nominal": 1000000, "is_primary": True},
                {"promo_id": str(p_masukan.id), "nominal": 1090000},
                {"promo_id": str(p_direct.id), "nominal": 1110000},
            ],
        },
    )
    assert resp.status_code == 201, resp.get_json()
    c = resp.get_json()["data"]
    assert c["ppn_type"] == "MIXED"
    # DPP: 1,000,000 + 1,000,000 + 1,000,000 = 3,000,000
    assert c["dpp"] == pytest.approx(3000000.0)
    # PPN claim: 110,000 + 110,000 + 0 (PPN_DIRECT) = 220,000
    assert c["ppn_amount"] == pytest.approx(220000.0)
    # PPh: 20,000 + 20,000 + 0 = 40,000
    assert c["pph_amount"] == pytest.approx(40000.0)
    # Total Claim: 1,090,000 + 1,090,000 + 1,110,000 = 3,290,000
    assert c["total_claim"] == pytest.approx(3290000.0)
    by_code = {p["kode_promo"]: p for p in c["programs"]}
    assert by_code[p_direct.kode_promo]["ppn_amount"] == pytest.approx(0.0)
    assert by_code[p_direct.kode_promo]["dpp"] == pytest.approx(1000000.0)
    assert by_code[p_direct.kode_promo]["nominal"] == pytest.approx(1110000.0)

    exp_resp = client.get("/api/claim/export.xlsx", headers=headers)
    assert exp_resp.status_code == 200
    import io as _io
    import openpyxl as _openpyxl

    wb = _openpyxl.load_workbook(_io.BytesIO(exp_resp.data))
    ws = wb.active
    header_row = [cell.value for cell in ws[1]]
    assert "Jenis PPN" in header_row
    assert "Tarif PPN (%)" in header_row
    assert "Tarif PPh (%)" in header_row
    data_rows = list(ws.iter_rows(min_row=2, values_only=True))
    mixed_row = next(r for r in data_rows if r[1] == f"CLM-MIX-{suffix}")
    assert mixed_row[header_row.index("Jenis PPN")] == "MIXED"


def test_claim_tanpa_ppn_and_sell_out_ffi_and_xlsx_labels(decimal_claim_env):
    import io as _io
    import openpyxl as _openpyxl
    from app.models.setting import PphRate

    client = decimal_claim_env["client"]
    headers = decimal_claim_env["headers"]
    div = decimal_claim_env["div"]
    staff = decimal_claim_env["staff"]
    suffix = decimal_claim_env["suffix"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    pph0 = PphRate.query.filter_by(is_default=True).first()
    assert pph23 is not None

    p_tanpa_0 = Promo(
        division_id=div.id,
        jenis_promo="CASH",
        kode_promo=f"CLM-TP0-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-TP0-{suffix}"),
        nama_promo="Tanpa PPN 0%",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("5000000.00"),
        budget_gross=Decimal("5000000.00"),
        ppn_type="TANPA_PPN",
        is_ppn_included=False,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph0.id if pph0 else None,
        pph_rate=Decimal("0.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    p_tanpa_2 = Promo(
        division_id=div.id,
        jenis_promo="CASH",
        kode_promo=f"CLM-TP2-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-TP2-{suffix}"),
        nama_promo="Tanpa PPN 2%",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("5000000.00"),
        budget_gross=Decimal("5000000.00"),
        ppn_type="TANPA_PPN",
        is_ppn_included=False,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph23.id,
        pph_rate=Decimal("2.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    p_sell_out = Promo(
        division_id=div.id,
        jenis_promo="ON_INVOICE",
        kode_promo=f"CLM-SO-{suffix}",
        kode_promo_norm=normalize_promo_code(f"CLM-SO-{suffix}"),
        nama_promo="Sell Out FFI Claim",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_dpp=Decimal("5000000.00"),
        budget_gross=Decimal("5000000.00"),
        ppn_type="PPN_MASUKAN_SELL_OUT_FFI",
        is_ppn_included=False,
        ppn_rate=Decimal("11.00"),
        pph_rate_id=pph23.id,
        pph_rate=Decimal("2.00"),
        is_claimable=True,
        status="APPROVED",
        created_by=staff.id,
    )
    db.session.add_all([p_tanpa_0, p_tanpa_2, p_sell_out])
    db.session.commit()

    r_tp0 = client.post(
        "/api/claim",
        headers=headers,
        json={
            "no_claim": f"CLM-TP0-{suffix}",
            "tgl_claim": "2026-09-21",
            "programs": [{"promo_id": str(p_tanpa_0.id), "nominal": 1000000, "is_primary": True}],
        },
    )
    assert r_tp0.status_code == 201, r_tp0.get_json()
    d_tp0 = r_tp0.get_json()["data"]
    assert d_tp0["ppn_type"] == "TANPA_PPN"
    assert d_tp0["is_ppn_included"] is False
    assert d_tp0["ppn_amount"] == pytest.approx(0.0)
    assert d_tp0["pph_amount"] == pytest.approx(0.0)
    assert d_tp0["total_claim"] == pytest.approx(1000000.0)

    r_tp2 = client.post(
        "/api/claim",
        headers=headers,
        json={
            "no_claim": f"CLM-TP2-{suffix}",
            "tgl_claim": "2026-09-22",
            "programs": [{"promo_id": str(p_tanpa_2.id), "nominal": 1000000, "is_primary": True}],
        },
    )
    assert r_tp2.status_code == 201, r_tp2.get_json()
    d_tp2 = r_tp2.get_json()["data"]
    assert d_tp2["ppn_type"] == "TANPA_PPN"
    assert d_tp2["is_ppn_included"] is False
    assert d_tp2["dpp"] == pytest.approx(1000000.0)
    assert d_tp2["ppn_amount"] == pytest.approx(0.0)
    assert d_tp2["pph_amount"] == pytest.approx(20000.0)
    assert d_tp2["total_claim"] == pytest.approx(980000.0)

    r_so = client.post(
        "/api/claim",
        headers=headers,
        json={
            "no_claim": f"CLM-SO-{suffix}",
            "tgl_claim": "2026-09-23",
            "programs": [{"promo_id": str(p_sell_out.id), "nominal": 1000000, "is_primary": True}],
        },
    )
    assert r_so.status_code == 201, r_so.get_json()
    d_so = r_so.get_json()["data"]
    assert d_so["ppn_type"] == "PPN_MASUKAN_SELL_OUT_FFI"
    assert d_so["is_ppn_included"] is False
    assert d_so["dpp"] == pytest.approx(1000000.0)
    assert d_so["ppn_amount"] == pytest.approx(110000.0)
    assert d_so["pph_amount"] == pytest.approx(20000.0)
    assert d_so["total_claim"] == pytest.approx(1090000.0)

    exp_resp = client.get("/api/claim/export.xlsx", headers=headers)
    assert exp_resp.status_code == 200
    wb = _openpyxl.load_workbook(_io.BytesIO(exp_resp.data))
    ws = wb.active
    header_row = [cell.value for cell in ws[1]]
    ppn_col = header_row.index("Jenis PPN")
    data_rows = list(ws.iter_rows(min_row=2, values_only=True))
    tp_row = next(r for r in data_rows if r[1] == f"CLM-TP2-{suffix}")
    so_row = next(r for r in data_rows if r[1] == f"CLM-SO-{suffix}")
    assert tp_row[ppn_col] == "Tanpa PPN"
    assert so_row[ppn_col] == "PPN Masukan Sell Out FFI"
