import uuid
from decimal import Decimal

import pytest

from app import create_app, db
from app.models.audit import PromoAudit
from app.models.promo import Promo, PromoEntri
from app.models.setting import DivisionSetting, GlobalSetting, PphRate
from app.models.user import AppUser, Division, UserDivision
from app.services.password_service import hash_password


@pytest.fixture
def promo_tax_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"PTX{suffix[:5]}",
            label=f"Promo Tax {suffix}",
            principal="DEMO",
            sort_order=96,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        maker = AppUser(
            username=f"ptx_maker_{suffix}",
            email=f"ptx_maker_{suffix}@demo.local",
            full_name="Promo Tax Maker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        checker = AppUser(
            username=f"ptx_checker_{suffix}",
            email=f"ptx_checker_{suffix}@demo.local",
            full_name="Promo Tax Checker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        db.session.add_all([maker, checker])
        db.session.flush()
        db.session.add_all(
            [
                UserDivision(user_id=maker.id, division_id=div.id, role="STAFF"),
                UserDivision(user_id=checker.id, division_id=div.id, role="ADMIN"),
            ]
        )
        db.session.commit()

        client = app.test_client()
        m_login = client.post(
            "/api/auth/login",
            json={"username": maker.username, "password": "DemoPass#2026!"},
        )
        c_login = client.post(
            "/api/auth/login",
            json={"username": checker.username, "password": "DemoPass#2026!"},
        )
        maker_hdr = {
            "Authorization": f"Bearer {m_login.get_json()['access_token']}",
            "X-Division-Id": str(div.id),
        }
        checker_hdr = {
            "Authorization": f"Bearer {c_login.get_json()['access_token']}",
            "X-Division-Id": str(div.id),
        }

        yield {
            "client": client,
            "div": div,
            "maker": maker,
            "checker": checker,
            "maker_hdr": maker_hdr,
            "checker_hdr": checker_hdr,
        }

        from app.models.claim import Claim, ClaimProgram

        ClaimProgram.query.filter_by(division_id=div.id).delete()
        Claim.query.filter_by(division_id=div.id).delete()
        PromoAudit.query.filter_by(division_id=div.id).delete()
        PromoEntri.query.filter_by(division_id=div.id).delete()
        Promo.query.filter_by(division_id=div.id).delete()
        DivisionSetting.query.filter_by(division_id=div.id).delete()
        UserDivision.query.filter_by(division_id=div.id).delete()
        db.session.execute(
            db.text("DELETE FROM auth_event WHERE user_id IN (:u1, :u2)"),
            {"u1": maker.id, "u2": checker.id},
        )
        db.session.execute(
            db.text("DELETE FROM auth_session WHERE user_id IN (:u1, :u2)"),
            {"u1": maker.id, "u2": checker.id},
        )
        AppUser.query.filter(AppUser.id.in_([maker.id, checker.id])).delete()
        Division.query.filter_by(id=div.id).delete()
        db.session.commit()


def test_master_promo_preserves_ppn_snapshot_and_uses_pph_dropdown(promo_tax_env):
    client = promo_tax_env["client"]
    div = promo_tax_env["div"]
    checker_hdr = promo_tax_env["checker_hdr"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # Set division override PPN = 12%
    DivisionSetting.query.filter_by(division_id=div.id, key="ppn_rate_default").delete()
    db.session.add(DivisionSetting(division_id=div.id, key="ppn_rate_default", value=12.0))
    db.session.commit()

    # Client passes bogus ppn_rate=5; server ignores it and snapshots effective 12%
    r_create = client.post(
        "/api/promo/master",
        headers=checker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"MST-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Master Snapshot",
            "jenis_promo": "ON_INVOICE",
            "ppn_type": "PPN_MASUKAN",
            "ppn_rate": 5.0,
            "pph_rate_id": str(pph23.id),
            "budget_gross": 11200000,
        },
    )
    assert r_create.status_code == 201, r_create.get_json()
    created = r_create.get_json()["data"]
    assert created["ppn_type"] == "PPN_MASUKAN"
    assert created["ppn_rate"] == 12.0
    assert created["pph_rate"] == 2.0
    # Rumus 1 (PPN-only): 11,200,000 / (1 + 0.12) = 10,000,000; PPh separate = 200,000
    assert created["budget_dpp"] == 10000000.0
    assert created["budget_gross"] == 11200000.0
    assert created["ppn_amount"] == 1200000.0
    assert created["pph_amount"] == 200000.0

    # Change division setting to 11%; editing Master Promo preserves 12% snapshot
    DivisionSetting.query.filter_by(division_id=div.id, key="ppn_rate_default").delete()
    db.session.commit()

    r_patch = client.patch(
        f"/api/promo/master/{created['id']}",
        headers=checker_hdr,
        json={"nama_promo": "Master Updated", "ppn_rate": 11.0},
    )
    assert r_patch.status_code == 200
    updated = r_patch.get_json()["data"]
    assert updated["ppn_rate"] == 12.0
    assert updated["budget_dpp"] == 10000000.0


def test_off_invoice_approval_gate_and_non_off_invoice_default(promo_tax_env):
    client = promo_tax_env["client"]
    div = promo_tax_env["div"]
    maker_hdr = promo_tax_env["maker_hdr"]
    checker_hdr = promo_tax_env["checker_hdr"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # 1. OFF_INVOICE manual entry starts with ppn_type = None
    kode_off = f"OFF-{uuid.uuid4().hex[:6]}"
    r_off = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": kode_off,
            "nama_promo": "Off Invoice Entry",
            "jenis_promo": "OFF_INVOICE",
            "nominal": 11100000,
            "submit_now": True,
        },
    )
    assert r_off.status_code == 201, r_off.get_json()
    entri_off_id = r_off.get_json()["data"]["entri_id"]
    promo_off_id = r_off.get_json()["data"]["promo_id"]

    det_before = client.get(f"/api/promo/entri/{entri_off_id}", headers=checker_hdr).get_json()["data"]
    assert det_before["ppn_type"] is None
    assert det_before["dpp_amount"] == 11100000.0
    assert det_before["ppn_amount"] == 0.0

    # Self-approval still 403
    assert client.post(
        f"/api/promo/entri/{entri_off_id}/approve",
        json={"ppn_type": "PPN_MASUKAN"},
        headers=maker_hdr,
    ).status_code == 403

    # Approve OFF_INVOICE without ppn_type -> blocked 422 PPN_TYPE_REQUIRED
    r_blk = client.post(
        f"/api/promo/entri/{entri_off_id}/approve",
        headers=checker_hdr,
    )
    assert r_blk.status_code == 422
    assert r_blk.get_json()["error"]["code"] == "PPN_TYPE_REQUIRED"

    # Approve OFF_INVOICE with PPN_MASUKAN + PPh 2% -> recomputes via money.py and syncs auto Promo
    r_ok = client.post(
        f"/api/promo/entri/{entri_off_id}/approve",
        json={"ppn_type": "PPN_MASUKAN", "pph_rate_id": str(pph23.id)},
        headers=checker_hdr,
    )
    assert r_ok.status_code == 200, r_ok.get_json()

    det_after = client.get(f"/api/promo/entri/{entri_off_id}", headers=checker_hdr).get_json()["data"]
    assert det_after["status"] == "APPROVED"
    assert det_after["ppn_type"] == "PPN_MASUKAN"
    assert det_after["dpp_amount"] == 10000000.0
    assert det_after["ppn_amount"] == 1100000.0
    assert det_after["pph_amount"] == 200000.0
    assert det_after["pph_rate"] == 2.0

    parent_promo = db.session.get(Promo, uuid.UUID(promo_off_id))
    assert parent_promo.ppn_type == "PPN_MASUKAN"
    assert parent_promo.pph_rate_id == pph23.id

    # 2. Non-OFF_INVOICE (CASH) defaults to PPN_KELUARAN and approves without specifying ppn_type
    r_cash = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"CSH-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Cash Promo Entry",
            "jenis_promo": "CASH",
            "nominal": 5000000,
            "submit_now": True,
        },
    )
    assert r_cash.status_code == 201
    entri_cash_id = r_cash.get_json()["data"]["entri_id"]
    det_cash = client.get(f"/api/promo/entri/{entri_cash_id}", headers=checker_hdr).get_json()["data"]
    assert det_cash["ppn_type"] == "PPN_KELUARAN"
    assert det_cash["dpp_amount"] == 5000000.0

    assert client.post(
        f"/api/promo/entri/{entri_cash_id}/approve",
        headers=checker_hdr,
    ).status_code == 200


def test_approve_entri_validates_locked_budget_and_syncs_visibility(promo_tax_env):
    from app.services.promo_service import PromoService

    env = promo_tax_env
    client = env["client"]
    div = env["div"]
    maker = env["maker"]
    maker_hdr = env["maker_hdr"]
    checker_hdr = env["checker_hdr"]

    locked_off = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"LOCK-OFF-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Locked Off Invoice Approval Sync",
            "jenis_promo": "OFF_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_MASUKAN",
            "allow_multi_entri": True,
            "max_entri": 5,
            "status": "APPROVED",
        },
        maker.id,
    )
    db.session.commit()

    # Submit OFF_INVOICE entry of 1,110,000 -> starts ppn_type=None, dpp_amount=1,110,000
    # Submit fails against 1,000,000 cap if 1,110,000, so test 1,000,000 exact cap exhaustion -> sync_promo_visibility
    r_entri = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(locked_off.id),
            "no_dokumen": f"KW-SYNC-{uuid.uuid4().hex[:6]}",
            "nominal": 1000000,
            "submit_now": True,
        },
    )
    assert r_entri.status_code == 201, r_entri.get_json()
    entri_id = r_entri.get_json()["data"]["entri_id"]

    # Approve with PPN_KELUARAN keeps dpp_amount=1,000,000 == budget_dpp (sync_promo_visibility runs)
    app_resp = client.post(
        f"/api/promo/entri/{entri_id}/approve",
        json={"ppn_type": "PPN_KELUARAN"},
        headers=checker_hdr,
    )
    assert app_resp.status_code == 200, app_resp.get_json()

    # Claim 1,110,000 gross (1,000,000 DPP on PPN_MASUKAN) -> Promo becomes hidden via visibility sync
    c_resp = client.post(
        "/api/claim",
        headers=maker_hdr,
        json={
            "no_claim": f"CLM-SYNC-{uuid.uuid4().hex[:6]}",
            "tgl_claim": "2026-09-25",
            "programs": [{"promo_id": str(locked_off.id), "nominal": 1110000}],
        },
    )
    assert c_resp.status_code == 201, c_resp.get_json()
    db.session.expire_all()
    assert db.session.get(Promo, locked_off.id).is_hidden is True

    # Lowering locked budget_dpp below existing submitted entry blocks approve_entri with 422 BUDGET_EXCEEDED
    locked_off.budget_dpp = Decimal("500000.00")
    locked_off.is_hidden = False
    r_entri_2 = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(locked_off.id),
            "no_dokumen": f"KW-SYNC2-{uuid.uuid4().hex[:6]}",
            "nominal": 100000,
            "submit_now": True,
        },
    )
    assert r_entri_2.status_code == 422
    assert r_entri_2.get_json()["error"]["code"] == "BUDGET_EXCEEDED"

    # Simulate pre-existing submitted entry when locked budget is tightened before approval
    e_over = PromoEntri(
        promo_id=locked_off.id,
        division_id=div.id,
        no_dokumen=f"KW-LOCK-OVR-{uuid.uuid4().hex[:6]}",
        nominal=Decimal("800000.00"),
        dpp_amount=Decimal("800000.00"),
        ppn_type=None,
        status="SUBMITTED",
        source="MANUAL",
        created_by=maker.id,
    )
    locked_off.budget_dpp = Decimal("1200000.00")
    db.session.add(e_over)
    db.session.commit()

    fail_approve = client.post(
        f"/api/promo/entri/{e_over.id}/approve",
        json={"ppn_type": "PPN_KELUARAN"},
        headers=checker_hdr,
    )
    assert fail_approve.status_code == 422, fail_approve.get_json()
    assert fail_approve.get_json()["error"]["code"] == "BUDGET_EXCEEDED"


def test_finding1_and_2_off_invoice_pre_curation_dpp_and_promo_tax_sync(promo_tax_env):
    from app.services.promo_service import PromoService

    env = promo_tax_env
    client = env["client"]
    div = env["div"]
    maker = env["maker"]
    maker_hdr = env["maker_hdr"]
    checker_hdr = env["checker_hdr"]
    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # Finding #1: locked OFF_INVOICE Promo with PPN_MASUKAN (budget_dpp=1,000,000; gross=1,110,000)
    locked_masukan = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"F1-OFF-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Finding 1 Off Invoice",
            "jenis_promo": "OFF_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_MASUKAN",
            "allow_multi_entri": True,
            "max_entri": 5,
            "status": "APPROVED",
        },
        maker.id,
    )
    db.session.commit()

    # Submit nominal 1,110,000 (inclusive PPN 11% -> 1,000,000 DPP): should NOT falsely fail pre-curation
    r_entri = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(locked_masukan.id),
            "no_dokumen": f"KW-F1-{uuid.uuid4().hex[:6]}",
            "nominal": 1110000,
            "submit_now": True,
        },
    )
    assert r_entri.status_code == 201, r_entri.get_json()
    entri_id = r_entri.get_json()["data"]["entri_id"]
    entri_row = db.session.get(PromoEntri, uuid.UUID(entri_id))
    assert entri_row.ppn_type is None

    # Gate 422 still enforced
    assert (
        client.post(f"/api/promo/entri/{entri_id}/approve", headers=checker_hdr).status_code
        == 422
    )
    # Approving with PPN_KELUARAN re-validates final DPP (1,110,000 > 1,000,000) -> 422 BUDGET_EXCEEDED
    r_keluaran = client.post(
        f"/api/promo/entri/{entri_id}/approve",
        json={"ppn_type": "PPN_KELUARAN"},
        headers=checker_hdr,
    )
    assert r_keluaran.status_code == 422
    assert r_keluaran.get_json()["error"]["code"] == "BUDGET_EXCEEDED"

    # Approving with PPN_MASUKAN resolves final DPP = 1,000,000 <= budget_dpp -> 200
    r_ok = client.post(
        f"/api/promo/entri/{entri_id}/approve",
        json={"ppn_type": "PPN_MASUKAN"},
        headers=checker_hdr,
    )
    assert r_ok.status_code == 200, r_ok.get_json()

    # Finding #2: auto OFF_INVOICE Promo updates promo.ppn_amount & promo.pph_amount on curation
    r_auto = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"F2-AUTO-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Finding 2 Auto Sync",
            "jenis_promo": "OFF_INVOICE",
            "nominal": 11100000,
            "submit_now": True,
        },
    )
    assert r_auto.status_code == 201
    auto_entri_id = r_auto.get_json()["data"]["entri_id"]
    auto_promo_id = uuid.UUID(r_auto.get_json()["data"]["promo_id"])

    r_auto_app = client.post(
        f"/api/promo/entri/{auto_entri_id}/approve",
        json={"ppn_type": "PPN_MASUKAN", "pph_rate_id": str(pph23.id)},
        headers=checker_hdr,
    )
    assert r_auto_app.status_code == 200, r_auto_app.get_json()
    db.session.expire_all()
    auto_promo = db.session.get(Promo, auto_promo_id)
    assert float(auto_promo.budget_dpp) == 10000000.0
    assert float(auto_promo.budget_gross) == 11100000.0
    assert float(auto_promo.ppn_amount) == 1100000.0
    assert float(auto_promo.pph_amount) == 200000.0


def test_finding3_master_patch_unlocked_and_tax_recompute(promo_tax_env):
    env = promo_tax_env
    client = env["client"]
    div = env["div"]
    checker_hdr = env["checker_hdr"]
    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    r_create = client.post(
        "/api/promo/master",
        headers=checker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"F3-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Finding 3 Master Unlocked",
            "jenis_promo": "ON_INVOICE",
            "ppn_type": "PPN_KELUARAN",
            "budget_gross": 10900000,
        },
    )
    assert r_create.status_code == 201
    promo_id = r_create.get_json()["data"]["id"]

    # Explicit budget_dpp + is_budget_locked=False must keep explicit budget instead of resetting to None
    r_explicit = client.patch(
        f"/api/promo/master/{promo_id}",
        headers=checker_hdr,
        json={"budget_dpp": 5000000, "is_budget_locked": False},
    )
    assert r_explicit.status_code == 200, r_explicit.get_json()
    d1 = r_explicit.get_json()["data"]
    assert d1["is_budget_locked"] is False
    assert d1["budget_dpp"] == 5000000.0
    assert d1["budget_gross"] == 5550000.0

    # Changing ppn_type + pph_rate_id with is_budget_locked=False recomputes budget_dpp, ppn_amount, pph_amount
    r_tax = client.patch(
        f"/api/promo/master/{promo_id}",
        headers=checker_hdr,
        json={
            "is_budget_locked": False,
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
        },
    )
    assert r_tax.status_code == 200, r_tax.get_json()
    d2 = r_tax.get_json()["data"]
    # Existing budget_gross was 5,550,000 -> Rumus 1 at 11% PPN: 5,550,000 / 1.11 = 5,000,000; PPh 2% = 100,000
    assert d2["is_budget_locked"] is False
    assert d2["ppn_type"] == "PPN_MASUKAN"
    assert d2["budget_dpp"] == 5000000.0
    assert d2["budget_gross"] == 5550000.0
    assert d2["ppn_amount"] == 550000.0
    assert d2["pph_amount"] == 100000.0


def test_finding4_staging_always_zero_pph_despite_non_zero_default(promo_tax_env):
    import io
    from openpyxl import Workbook
    from app.models.import_model import ImportBatch, ImportRow
    from app.services.import_engine import create_staging_batch

    env = promo_tax_env
    div = env["div"]
    maker = env["maker"]

    pph0 = PphRate.query.filter_by(name="Tanpa PPh (0%)").first()
    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph0 is not None and pph23 is not None

    # Temporarily make PPh 23 (2%) the global default
    pph0.is_default = False
    pph23.is_default = True
    db.session.commit()

    try:
        wb_fcid = Workbook()
        ws_f = wb_fcid.active
        ws_f.append(["Activity Type", "Promo Id", "Promo Name", "Promo Status", "Promo Mechanism", "Start Date", "End Date", "Promo Claim Amount", "Promo Claim Balance"])
        ws_f.append(["ON_INVOICE", f"FCID-Z-{uuid.uuid4().hex[:6]}", "FCID Zero Test", "Approved", "ON_INVOICE", "2026-09-01", "2026-09-30", 1000000, 1000000])
        f_buf = io.BytesIO()
        wb_fcid.save(f_buf)

        batch = create_staging_batch(
            division_id=div.id,
            user_id=maker.id,
            filename="fcid_zero_test.xlsx",
            file_bytes=f_buf.getvalue(),
            forced_file_type="PROMO_FCID",
        )
        rows = ImportRow.query.filter_by(batch_id=batch.id).all()
        assert len(rows) == 1
        assert rows[0].parsed_data["ppn_type"] == "PPN_KELUARAN"
        assert rows[0].parsed_data["pph_rate"] == 0.0
        assert rows[0].parsed_data["pph_amount"] == 0.0
        assert rows[0].parsed_data["pph_rate_id"] == str(pph0.id)

        ImportRow.query.filter_by(batch_id=batch.id).delete()
        ImportBatch.query.filter_by(id=batch.id).delete()
        db.session.commit()
    finally:
        pph23.is_default = False
        pph0.is_default = True
        db.session.commit()


def test_finding5_patch_entri_allows_historical_inactive_pph(promo_tax_env):
    env = promo_tax_env
    client = env["client"]
    div = env["div"]
    maker_hdr = env["maker_hdr"]

    custom_pph = PphRate(
        name=f"PPh Custom Hist {uuid.uuid4().hex[:6]}",
        rate=Decimal("1.50"),
        is_active=True,
        sort_order=99,
        is_default=False,
    )
    other_inactive = PphRate(
        name=f"PPh Other Inactive {uuid.uuid4().hex[:6]}",
        rate=Decimal("4.00"),
        is_active=False,
        sort_order=100,
        is_default=False,
    )
    db.session.add_all([custom_pph, other_inactive])
    db.session.commit()

    try:
        r_create = client.post(
            "/api/promo/entri/manual",
            headers=maker_hdr,
            json={
                "division_id": str(div.id),
                "kode_promo": f"F5-{uuid.uuid4().hex[:6]}",
                "nama_promo": "Finding 5 Hist PPh",
                "jenis_promo": "CASH",
                "nominal": 2000000,
                "pph_rate_id": str(custom_pph.id),
                "submit_now": False,
            },
        )
        assert r_create.status_code == 201, r_create.get_json()
        entri_id = r_create.get_json()["data"]["entri_id"]

        # Deactivate custom_pph after entry creation
        custom_pph.is_active = False
        db.session.commit()

        # Non-tax edit (no_dokumen / nominal) keeping historical pph_rate_id must succeed
        r_patch_ok = client.patch(
            f"/api/promo/entri/{entri_id}",
            headers=maker_hdr,
            json={"no_dokumen": "KW-HIST-001", "nominal": 2500000},
        )
        assert r_patch_ok.status_code == 200, r_patch_ok.get_json()
        entri_db = db.session.get(PromoEntri, uuid.UUID(entri_id))
        assert entri_db.pph_rate_id == custom_pph.id
        assert float(entri_db.pph_rate) == 1.5

        # Switching to a DIFFERENT inactive PPh rate must still be rejected 422
        r_patch_bad = client.patch(
            f"/api/promo/entri/{entri_id}",
            headers=maker_hdr,
            json={"pph_rate_id": str(other_inactive.id)},
        )
        assert r_patch_bad.status_code == 422
    finally:
        PromoAudit.query.filter_by(division_id=div.id).delete()
        PromoEntri.query.filter_by(division_id=div.id).delete()
        Promo.query.filter_by(division_id=div.id).delete()
        PphRate.query.filter(PphRate.id.in_([custom_pph.id, other_inactive.id])).delete()
        db.session.commit()


def test_tanpa_ppn_master_and_ffi_sell_out_division_scoping(promo_tax_env):
    import io
    import openpyxl
    from app.models.import_model import ImportBatch, ImportRow
    from app.models.user import Division, UserDivision
    from app.services.auth_service import create_access_token
    from app.services.import_engine import create_staging_batch

    env = promo_tax_env
    client = env["client"]
    div = env["div"]
    maker = env["maker"]
    checker = env["checker"]
    maker_hdr = env["maker_hdr"]
    checker_hdr = env["checker_hdr"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # 1. TANPA_PPN on non-FFI division: is_ppn_included=False, ppn_amount=0, budget_gross == budget_dpp
    kode_tanpa = f"TANPA-{uuid.uuid4().hex[:6]}"
    r_tanpa = client.post(
        "/api/promo/master",
        headers=checker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": kode_tanpa,
            "nama_promo": "Promo Non-PKP",
            "jenis_promo": "CASH",
            "periode_type": "MONTH",
            "periode_month": "2026-12",
            "ppn_type": "TANPA_PPN",
            "pph_rate_id": str(pph23.id),
            "budget_dpp": 5000000,
        },
    )
    assert r_tanpa.status_code == 201, r_tanpa.get_json()
    d_tanpa = r_tanpa.get_json()["data"]
    assert d_tanpa["ppn_type"] == "TANPA_PPN"
    assert d_tanpa["is_ppn_included"] is False
    assert float(d_tanpa["budget_dpp"]) == 5000000.0
    assert float(d_tanpa["budget_gross"]) == 5000000.0
    assert float(d_tanpa["ppn_amount"]) == 0.0
    assert float(d_tanpa["pph_amount"]) == 100000.0

    # 2. PPN_MASUKAN_SELL_OUT_FFI must be blocked 422 on non-FFI division
    r_block_master = client.post(
        "/api/promo/master",
        headers=checker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"BLK-M-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Blocked Sell Out",
            "jenis_promo": "ON_INVOICE",
            "ppn_type": "PPN_MASUKAN_SELL_OUT_FFI",
            "budget_gross": 1000000,
        },
    )
    assert r_block_master.status_code == 422

    r_block_entri = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"BLK-E-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Blocked Entri",
            "jenis_promo": "CASH",
            "nominal": 1000000,
            "ppn_type": "PPN_MASUKAN_SELL_OUT_FFI",
        },
    )
    assert r_block_entri.status_code == 422

    # OFF_INVOICE approve with PPN_MASUKAN_SELL_OUT_FFI on non-FFI -> blocked 422
    r_off = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": f"BLK-OFF-{uuid.uuid4().hex[:6]}",
            "nama_promo": "Off Inv Non-FFI",
            "jenis_promo": "OFF_INVOICE",
            "nominal": 1000000,
            "submit_now": True,
        },
    )
    assert r_off.status_code == 201
    off_entri_id = r_off.get_json()["data"]["entri_id"]
    r_block_app = client.post(
        f"/api/promo/entri/{off_entri_id}/approve",
        headers=checker_hdr,
        json={"ppn_type": "PPN_MASUKAN_SELL_OUT_FFI"},
    )
    assert r_block_app.status_code == 422

    # Staging bulk-tax with PPN_MASUKAN_SELL_OUT_FFI on non-FFI -> blocked 422
    wb_non = openpyxl.Workbook()
    ws_non = wb_non.active
    ws_non.append(["promo_id", "promo_claim_amount"])
    ws_non.append([f"BLK-IMP-{uuid.uuid4().hex[:6]}", 1000000])
    non_buf = io.BytesIO()
    wb_non.save(non_buf)
    batch_non = create_staging_batch(
        division_id=div.id,
        user_id=maker.id,
        filename="nonffi_sellout.xlsx",
        file_bytes=non_buf.getvalue(),
        forced_file_type="PROMO_FCID",
    )
    r_block_bulk = client.patch(
        f"/api/imports/{batch_non.id}/rows/bulk-tax",
        headers=maker_hdr,
        json={"ppn_type": "PPN_MASUKAN_SELL_OUT_FFI"},
    )
    assert r_block_bulk.status_code == 422

    # 3. FFI division MUST allow PPN_MASUKAN_SELL_OUT_FFI with is_ppn_included=False
    ffi_div = Division.query.filter_by(code="FFI").first()
    assert ffi_div is not None
    ffi_memberships = [
        UserDivision(user_id=maker.id, division_id=ffi_div.id, role="STAFF"),
        UserDivision(user_id=checker.id, division_id=ffi_div.id, role="ADMIN"),
    ]
    db.session.add_all(ffi_memberships)
    maker.last_division_id = ffi_div.id
    checker.last_division_id = ffi_div.id
    db.session.commit()
    ffi_checker_hdr = {
        "Authorization": f"Bearer {create_access_token(checker, ffi_div.id)}",
        "X-Division-Id": str(ffi_div.id),
    }
    ffi_maker_hdr = {
        "Authorization": f"Bearer {create_access_token(maker, ffi_div.id)}",
        "X-Division-Id": str(ffi_div.id),
    }

    try:
        kode_ffi = f"FFI-SO-{uuid.uuid4().hex[:6]}"
        r_ffi_master = client.post(
            "/api/promo/master",
            headers=ffi_checker_hdr,
            json={
                "division_id": str(ffi_div.id),
                "kode_promo": kode_ffi,
                "nama_promo": "Sell Out FFI Promo",
                "jenis_promo": "ON_INVOICE",
                "periode_type": "MONTH",
                "periode_month": "2026-12",
                "ppn_type": "PPN_MASUKAN_SELL_OUT_FFI",
                "pph_rate_id": str(pph23.id),
                "budget_gross": 10000000,
            },
        )
        assert r_ffi_master.status_code == 201, r_ffi_master.get_json()
        d_ffi = r_ffi_master.get_json()["data"]
        assert d_ffi["ppn_type"] == "PPN_MASUKAN_SELL_OUT_FFI"
        assert d_ffi["is_ppn_included"] is False
        assert float(d_ffi["budget_dpp"]) == 10000000.0
        assert float(d_ffi["budget_gross"]) == 11100000.0
        assert float(d_ffi["ppn_amount"]) == 1100000.0
        assert float(d_ffi["pph_amount"]) == 200000.0

        r_ffi_off = client.post(
            "/api/promo/entri/manual",
            headers=ffi_maker_hdr,
            json={
                "division_id": str(ffi_div.id),
                "kode_promo": f"FFI-OFF-{uuid.uuid4().hex[:6]}",
                "nama_promo": "Off Inv FFI",
                "jenis_promo": "OFF_INVOICE",
                "nominal": 2000000,
                "submit_now": True,
            },
        )
        assert r_ffi_off.status_code == 201
        ffi_entri_id = r_ffi_off.get_json()["data"]["entri_id"]
        r_ffi_app = client.post(
            f"/api/promo/entri/{ffi_entri_id}/approve",
            headers=ffi_checker_hdr,
            json={"ppn_type": "PPN_MASUKAN_SELL_OUT_FFI", "pph_rate_id": str(pph23.id)},
        )
        assert r_ffi_app.status_code == 200, r_ffi_app.get_json()
        approved_ffi_entri = db.session.get(PromoEntri, uuid.UUID(ffi_entri_id))
        assert approved_ffi_entri.ppn_type == "PPN_MASUKAN_SELL_OUT_FFI"
        assert approved_ffi_entri.is_ppn_included is False
    finally:
        ImportRow.query.filter_by(batch_id=batch_non.id).delete()
        ImportBatch.query.filter_by(id=batch_non.id).delete()
        PromoAudit.query.filter_by(division_id=div.id).delete()
        PromoEntri.query.filter_by(division_id=div.id).delete()
        Promo.query.filter_by(division_id=div.id).delete()
        PromoAudit.query.filter_by(division_id=ffi_div.id, actor_id=maker.id).delete()
        PromoAudit.query.filter_by(division_id=ffi_div.id, actor_id=checker.id).delete()
        PromoEntri.query.filter_by(division_id=ffi_div.id, created_by=maker.id).delete()
        Promo.query.filter(Promo.division_id == ffi_div.id, Promo.created_by.in_([maker.id, checker.id])).delete(synchronize_session=False)
        maker.last_division_id = div.id
        checker.last_division_id = div.id
        UserDivision.query.filter(
            UserDivision.division_id == ffi_div.id,
            UserDivision.user_id.in_([maker.id, checker.id]),
        ).delete(synchronize_session=False)
        db.session.commit()
