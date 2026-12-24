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
            "budget_gross": 11000000,
        },
    )
    assert r_create.status_code == 201, r_create.get_json()
    created = r_create.get_json()["data"]
    assert created["ppn_type"] == "PPN_MASUKAN"
    assert created["ppn_rate"] == 12.0
    assert created["pph_rate"] == 2.0
    # Rumus 2: 11,000,000 / (1 + 0.12 - 0.02) = 10,000,000
    assert created["budget_dpp"] == 10000000.0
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
            "nominal": 10900000,
            "submit_now": True,
        },
    )
    assert r_off.status_code == 201, r_off.get_json()
    entri_off_id = r_off.get_json()["data"]["entri_id"]
    promo_off_id = r_off.get_json()["data"]["promo_id"]

    det_before = client.get(f"/api/promo/entri/{entri_off_id}", headers=checker_hdr).get_json()["data"]
    assert det_before["ppn_type"] is None
    assert det_before["dpp_amount"] == 10900000.0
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
