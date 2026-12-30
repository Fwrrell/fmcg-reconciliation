import uuid
from decimal import Decimal

import pytest

from app import create_app, db
from app.models.promo import Promo
from app.models.setting import DivisionSetting, GlobalSetting, PphRate
from app.models.user import AppUser, Division, UserDivision
from app.services.password_service import hash_password
from app.services.setting_service import (
    get_effective_ppn_rate,
    get_global_ppn_rate,
    is_ffi_division,
    validate_ppn_type_for_division,
)
from app.utils.money import (
    budget_gross_from_tax_breakdown,
    calculate_claim_from_dpp,
    calculate_tax_breakdown,
    is_ppn_inclusive_type,
    normalize_promo_code,
)


def test_calculate_tax_breakdown_ppn_keluaran():
    res = calculate_tax_breakdown(
        Decimal("10000000.00"),
        "PPN_KELUARAN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res.dpp == Decimal("10000000.00")
    assert res.ppn_included_info == Decimal("1100000.00")
    assert res.ppn_claim == Decimal("1100000.00")
    assert res.pph_amount == Decimal("200000.00")
    assert res.claim_total == Decimal("10900000.00")


def test_calculate_tax_breakdown_ppn_masukan_rumus_1():
    res_1110 = calculate_tax_breakdown(
        Decimal("1110000.00"),
        "PPN_MASUKAN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res_1110.dpp == Decimal("1000000.00")
    assert res_1110.ppn_included_info == Decimal("110000.00")
    assert res_1110.ppn_claim == Decimal("110000.00")
    assert budget_gross_from_tax_breakdown(res_1110) == Decimal("1110000.00")
    assert res_1110.pph_amount == Decimal("20000.00")
    assert res_1110.claim_total == Decimal("1090000.00")

    res_1090 = calculate_tax_breakdown(
        Decimal("1090000.00"),
        "PPN_MASUKAN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res_1090.dpp == Decimal("981981.98")
    assert res_1090.ppn_included_info == Decimal("108018.02")
    assert res_1090.ppn_claim == Decimal("108018.02")
    assert budget_gross_from_tax_breakdown(res_1090) == Decimal("1090000.00")
    assert res_1090.pph_amount == Decimal("19639.64")
    assert res_1090.claim_total == Decimal("1070360.36")


def test_calculate_tax_breakdown_ppn_direct_zero_and_nonzero_pph():
    res_no_pph = calculate_tax_breakdown(
        Decimal("1110000.00"),
        "PPN_DIRECT",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("0.00"),
    )
    assert res_no_pph.dpp == Decimal("1000000.00")
    assert res_no_pph.ppn_included_info == Decimal("110000.00")
    assert res_no_pph.ppn_claim == Decimal("0.00")
    assert budget_gross_from_tax_breakdown(res_no_pph) == Decimal("1110000.00")
    assert res_no_pph.pph_amount == Decimal("0.00")
    assert res_no_pph.claim_total == Decimal("1110000.00")

    res_with_pph = calculate_tax_breakdown(
        Decimal("1110000.00"),
        "PPN_DIRECT",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res_with_pph.dpp == Decimal("1000000.00")
    assert res_with_pph.ppn_included_info == Decimal("110000.00")
    assert res_with_pph.ppn_claim == Decimal("0.00")
    assert budget_gross_from_tax_breakdown(res_with_pph) == Decimal("1110000.00")
    assert res_with_pph.pph_amount == Decimal("20000.00")
    assert res_with_pph.claim_total == Decimal("1090000.00")


def test_calculate_claim_from_dpp_and_rounding():
    res_direct = calculate_claim_from_dpp(
        Decimal("10000000.00"),
        "PPN_DIRECT",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res_direct.dpp == Decimal("10000000.00")
    assert res_direct.ppn_included_info == Decimal("1100000.00")
    assert res_direct.ppn_claim == Decimal("0.00")
    assert budget_gross_from_tax_breakdown(res_direct) == Decimal("11100000.00")
    assert res_direct.pph_amount == Decimal("200000.00")
    assert res_direct.claim_total == Decimal("10900000.00")

    # ROUND_HALF_UP check: 100.05 * 11% = 11.0055 -> 11.01
    res_round = calculate_tax_breakdown(
        Decimal("100.05"),
        "PPN_KELUARAN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("0.00"),
    )
    assert res_round.ppn_claim == Decimal("11.01")
    assert res_round.claim_total == Decimal("111.06")
    assert budget_gross_from_tax_breakdown(res_round) == Decimal("111.06")

    with pytest.raises(ValueError):
        calculate_tax_breakdown(Decimal("1000"), "INVALID_TYPE", Decimal("11"), Decimal("0"))
    with pytest.raises(ValueError):
        calculate_tax_breakdown(Decimal("-1"), "PPN_KELUARAN", Decimal("11"), Decimal("0"))
    with pytest.raises(ValueError):
        calculate_tax_breakdown(Decimal("1000"), "PPN_MASUKAN", Decimal("11"), Decimal("101"))


@pytest.fixture
def tax_admin_env():
    app = create_app()
    with app.app_context():
        original_global = GlobalSetting.query.filter_by(key="ppn_rate_default").first()
        original_global_val = original_global.value if original_global else 11.0
        original_global_updated_by = original_global.updated_by if original_global else None

        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"TX{suffix[:6]}",
            label=f"Tax Div {suffix}",
            principal="DEMO",
            sort_order=98,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        superadmin = AppUser(
            username=f"tax_sa_{suffix}",
            email=f"tax_sa_{suffix}@demo.local",
            full_name="Tax Superadmin",
            status="ACTIVE",
            is_admin=True,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        staff = AppUser(
            username=f"tax_st_{suffix}",
            email=f"tax_st_{suffix}@demo.local",
            full_name="Tax Staff",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        db.session.add_all([superadmin, staff])
        db.session.flush()
        db.session.add_all(
            [
                UserDivision(user_id=superadmin.id, division_id=div.id, role="ADMIN"),
                UserDivision(user_id=staff.id, division_id=div.id, role="STAFF"),
            ]
        )
        db.session.commit()

        client = app.test_client()
        sa_login = client.post(
            "/api/auth/login",
            json={"username": superadmin.username, "password": "DemoPass#2026!"},
        )
        st_login = client.post(
            "/api/auth/login",
            json={"username": staff.username, "password": "DemoPass#2026!"},
        )
        sa_headers = {
            "Authorization": f"Bearer {sa_login.get_json()['access_token']}",
            "X-Division-Id": str(div.id),
        }
        st_headers = {
            "Authorization": f"Bearer {st_login.get_json()['access_token']}",
            "X-Division-Id": str(div.id),
        }

        created_pph_ids = []
        created_promo_ids = []

        yield {
            "client": client,
            "div": div,
            "superadmin": superadmin,
            "staff": staff,
            "sa_headers": sa_headers,
            "st_headers": st_headers,
            "created_pph_ids": created_pph_ids,
            "created_promo_ids": created_promo_ids,
        }

        # Cleanup
        row = GlobalSetting.query.filter_by(key="ppn_rate_default").first()
        if row:
            row.value = original_global_val
            row.updated_by = original_global_updated_by
            db.session.flush()
        for pid in created_promo_ids:
            Promo.query.filter_by(id=pid).delete()
        for rid in created_pph_ids:
            PphRate.query.filter_by(id=rid).delete()
        DivisionSetting.query.filter_by(division_id=div.id).delete()
        UserDivision.query.filter_by(division_id=div.id).delete()
        db.session.execute(
            db.text("DELETE FROM auth_event WHERE user_id IN (:u1, :u2)"),
            {"u1": superadmin.id, "u2": staff.id},
        )
        db.session.execute(
            db.text("DELETE FROM auth_session WHERE user_id IN (:u1, :u2)"),
            {"u1": superadmin.id, "u2": staff.id},
        )
        AppUser.query.filter(AppUser.id.in_([superadmin.id, staff.id])).delete()
        Division.query.filter_by(id=div.id).delete()
        db.session.commit()


def test_tax_settings_global_division_override_and_pph_crud(tax_admin_env):
    client = tax_admin_env["client"]
    div = tax_admin_env["div"]
    sa_headers = tax_admin_env["sa_headers"]
    st_headers = tax_admin_env["st_headers"]

    # Seeded defaults exist
    assert get_global_ppn_rate() == Decimal("11.00")
    assert get_effective_ppn_rate(div.id) == Decimal("11.00")
    seeded_names = {r.name for r in PphRate.query.all()}
    assert {"Tanpa PPh (0%)", "PPh 23 (2%)", "PPh 4(2) Sewa (10%)"}.issubset(seeded_names)

    # Non-superadmin cannot mutate admin tax settings
    forbidden_res = client.get("/api/admin/tax-settings", headers=st_headers)
    assert forbidden_res.status_code == 403

    # Update global PPN to 12%
    r_glob = client.patch(
        "/api/admin/tax-settings/global",
        json={"ppn_rate_default": 12.0},
        headers=sa_headers,
    )
    assert r_glob.status_code == 200
    assert get_effective_ppn_rate(div.id) == Decimal("12.00")

    # Set division override to 11.5%
    r_div = client.patch(
        f"/api/admin/tax-settings/divisions/{div.id}",
        json={"ppn_rate_override": 11.5},
        headers=sa_headers,
    )
    assert r_div.status_code == 200
    assert r_div.get_json()["data"]["effective_ppn_rate"] == 11.5
    assert get_effective_ppn_rate(div.id) == Decimal("11.50")

    # Reset division override -> falls back to global 12%
    r_reset = client.patch(
        f"/api/admin/tax-settings/divisions/{div.id}",
        json={"ppn_rate_override": None},
        headers=sa_headers,
    )
    assert r_reset.status_code == 200
    assert r_reset.get_json()["data"]["effective_ppn_rate"] == 12.0

    # Create PPh rate, snapshot on a Promo, verify changing master PPh preserves snapshot & blocks delete
    pph_name = f"PPh Khusus {uuid.uuid4().hex[:6]}"
    r_pph = client.post(
        "/api/admin/pph-rates",
        json={"name": pph_name, "rate": 1.5, "sort_order": 99, "is_active": True},
        headers=sa_headers,
    )
    assert r_pph.status_code == 201
    pph_id = uuid.UUID(r_pph.get_json()["data"]["id"])
    tax_admin_env["created_pph_ids"].append(pph_id)

    kode = f"SNAP-{uuid.uuid4().hex[:6]}"
    promo = Promo(
        division_id=div.id,
        jenis_promo="ON_INVOICE",
        kode_promo=kode,
        kode_promo_norm=normalize_promo_code(kode),
        nama_promo="Snapshot Test",
        periode_type="MONTH",
        periode_month="2026-12",
        ppn_type="PPN_KELUARAN",
        ppn_rate=12.0,
        pph_rate_id=pph_id,
        pph_rate=Decimal("1.50"),
        created_by=tax_admin_env["superadmin"].id,
    )
    db.session.add(promo)
    db.session.commit()
    tax_admin_env["created_promo_ids"].append(promo.id)

    # Update master PPh rate -> promo snapshot remains 1.50
    r_upd = client.patch(
        f"/api/admin/pph-rates/{pph_id}",
        json={"rate": 3.0, "is_active": False},
        headers=sa_headers,
    )
    assert r_upd.status_code == 200
    db.session.refresh(promo)
    assert Decimal(str(promo.pph_rate)) == Decimal("1.50")

    # Cannot delete in-use PPh rate
    r_del = client.delete(f"/api/admin/pph-rates/{pph_id}", headers=sa_headers)
    assert r_del.status_code == 409

    # Staff can fetch /api/tax/options, which only includes active PPh rates
    r_opt = client.get("/api/tax/options", headers=st_headers)
    assert r_opt.status_code == 200
    opt_data = r_opt.get_json()["data"]
    assert opt_data["effective_ppn_rate"] == 12.0
    assert all(item["id"] != str(pph_id) for item in opt_data["pph_rates"])
    # Non-FFI division does NOT expose PPN_MASUKAN_SELL_OUT_FFI, but DOES expose TANPA_PPN
    ppn_vals = [item["value"] for item in opt_data["ppn_types"]]
    assert "TANPA_PPN" in ppn_vals
    assert "PPN_MASUKAN_SELL_OUT_FFI" not in ppn_vals


def test_calculate_tax_breakdown_tanpa_ppn_zero_and_with_pph():
    assert is_ppn_inclusive_type("TANPA_PPN") is False

    res_no_pph = calculate_tax_breakdown(
        Decimal("10000000.00"),
        "TANPA_PPN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("0.00"),
    )
    assert res_no_pph.dpp == Decimal("10000000.00")
    assert res_no_pph.ppn_included_info == Decimal("0.00")
    assert res_no_pph.ppn_claim == Decimal("0.00")
    assert res_no_pph.pph_amount == Decimal("0.00")
    assert res_no_pph.claim_total == Decimal("10000000.00")
    assert budget_gross_from_tax_breakdown(res_no_pph) == Decimal("10000000.00")

    res_with_pph = calculate_tax_breakdown(
        Decimal("10000000.00"),
        "TANPA_PPN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert res_with_pph.dpp == Decimal("10000000.00")
    assert res_with_pph.ppn_included_info == Decimal("0.00")
    assert res_with_pph.ppn_claim == Decimal("0.00")
    assert res_with_pph.pph_amount == Decimal("200000.00")
    assert res_with_pph.claim_total == Decimal("9800000.00")

    from_dpp = calculate_claim_from_dpp(
        Decimal("10000000.00"),
        "TANPA_PPN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert from_dpp == res_with_pph
    assert budget_gross_from_tax_breakdown(from_dpp) == Decimal("10000000.00")


def test_calculate_tax_breakdown_ppn_masukan_sell_out_ffi_matches_keluaran():
    assert is_ppn_inclusive_type("PPN_MASUKAN_SELL_OUT_FFI") is False

    kel = calculate_tax_breakdown(
        Decimal("10000000.00"),
        "PPN_KELUARAN",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    sell_out = calculate_tax_breakdown(
        Decimal("10000000.00"),
        "PPN_MASUKAN_SELL_OUT_FFI",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert sell_out.dpp == kel.dpp == Decimal("10000000.00")
    assert sell_out.ppn_included_info == kel.ppn_included_info == Decimal("1100000.00")
    assert sell_out.ppn_claim == kel.ppn_claim == Decimal("1100000.00")
    assert sell_out.pph_amount == kel.pph_amount == Decimal("200000.00")
    assert sell_out.claim_total == kel.claim_total == Decimal("10900000.00")
    assert budget_gross_from_tax_breakdown(sell_out) == Decimal("11100000.00")

    from_dpp_sell_out = calculate_claim_from_dpp(
        Decimal("10000000.00"),
        "PPN_MASUKAN_SELL_OUT_FFI",
        ppn_rate=Decimal("11.00"),
        pph_rate=Decimal("2.00"),
    )
    assert from_dpp_sell_out.claim_total == Decimal("10900000.00")
    assert budget_gross_from_tax_breakdown(from_dpp_sell_out) == Decimal("11100000.00")


def test_tax_options_division_scoping_ffi_vs_non_ffi(tax_admin_env):
    from app.core.errors import ApiError

    client = tax_admin_env["client"]
    sa_headers = tax_admin_env["sa_headers"]
    ffi_div = Division.query.filter_by(code="FFI").first()
    horeca_div = Division.query.filter_by(code="FFI_HORECA").first()
    non_ffi_div = tax_admin_env["div"]
    assert ffi_div is not None

    assert is_ffi_division(ffi_div) is True
    assert is_ffi_division(non_ffi_div) is False
    if horeca_div is not None:
        assert is_ffi_division(horeca_div) is False

    r_ffi = client.get(
        f"/api/tax/options?division_id={ffi_div.id}", headers=sa_headers
    )
    assert r_ffi.status_code == 200
    ffi_vals = [x["value"] for x in r_ffi.get_json()["data"]["ppn_types"]]
    assert ffi_vals == [
        "PPN_KELUARAN",
        "PPN_MASUKAN",
        "PPN_DIRECT",
        "TANPA_PPN",
        "PPN_MASUKAN_SELL_OUT_FFI",
    ]

    if horeca_div is not None:
        r_horeca = client.get(
            f"/api/tax/options?division_id={horeca_div.id}", headers=sa_headers
        )
        assert r_horeca.status_code == 200
        horeca_vals = [x["value"] for x in r_horeca.get_json()["data"]["ppn_types"]]
        assert "TANPA_PPN" in horeca_vals
        assert "PPN_MASUKAN_SELL_OUT_FFI" not in horeca_vals

    with pytest.raises(ApiError) as exc_info:
        validate_ppn_type_for_division("PPN_MASUKAN_SELL_OUT_FFI", non_ffi_div)
    assert exc_info.value.http_status == 422
