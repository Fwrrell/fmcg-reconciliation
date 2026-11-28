import uuid
from datetime import date
from decimal import Decimal

import pytest

from app import create_app, db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.user import AppUser, Division, UserDivision
from app.services.auth_service import create_access_token
from app.services.credit_note_service import CreditNoteService
from app.services.password_service import hash_password
from app.utils.money import selisih_cn
from app.utils.normalizer import normalize_cn_no, normalize_do_no


@pytest.fixture
def cn_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div_a = Division(
            code=f"DIVA_{suffix}",
            label=f"Demo Division A {suffix}",
            principal="DEMO_A",
            sort_order=91,
            is_active=True,
        )
        div_b = Division(
            code=f"DIVB_{suffix}",
            label=f"Demo Division B {suffix}",
            principal="DEMO_B",
            sort_order=92,
            is_active=True,
        )
        db.session.add_all([div_a, div_b])
        db.session.flush()

        maker = AppUser(
            username=f"cn_maker_{suffix}",
            email=f"cn_maker_{suffix}@demo.local",
            full_name="Demo Maker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        checker = AppUser(
            username=f"cn_checker_{suffix}",
            email=f"cn_checker_{suffix}@demo.local",
            full_name="Demo Checker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        db.session.add_all([maker, checker])
        db.session.flush()

        db.session.add_all(
            [
                UserDivision(user_id=maker.id, division_id=div_a.id, role="STAFF"),
                UserDivision(user_id=checker.id, division_id=div_a.id, role="ADMIN"),
            ]
        )

        claim_a1 = Claim(
            division_id=div_a.id,
            no_claim=f"CLM-DEMO-{suffix}-01",
            no_claim_norm=normalize_cn_no(f"CLM-DEMO-{suffix}-01"),
            tgl_claim=date(2026, 5, 10),
            total_claim=Decimal("1000000.00"),
            dpp=Decimal("1000000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=maker.id,
        )
        claim_a2 = Claim(
            division_id=div_a.id,
            no_claim=f"CLM-DEMO-{suffix}-02",
            no_claim_norm=normalize_cn_no(f"CLM-DEMO-{suffix}-02"),
            tgl_claim=date(2026, 5, 12),
            total_claim=Decimal("500000.00"),
            dpp=Decimal("500000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=maker.id,
        )
        claim_b1 = Claim(
            division_id=div_b.id,
            no_claim=f"CLM-DEMO-{suffix}-B1",
            no_claim_norm=normalize_cn_no(f"CLM-DEMO-{suffix}-B1"),
            tgl_claim=date(2026, 5, 15),
            total_claim=Decimal("750000.00"),
            dpp=Decimal("750000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=maker.id,
        )
        db.session.add_all([claim_a1, claim_a2, claim_b1])
        db.session.commit()

        yield {
            "app": app,
            "div_a": div_a,
            "div_b": div_b,
            "maker": maker,
            "checker": checker,
            "claim_a1": claim_a1,
            "claim_a2": claim_a2,
            "claim_b1": claim_b1,
            "suffix": suffix,
        }

        db.session.rollback()
        div_ids = [div_a.id, div_b.id]
        cn_ids = [
            row.id
            for row in CreditNote.query.filter(CreditNote.division_id.in_(div_ids)).all()
        ]
        if cn_ids:
            CnNoAlias.query.filter(CnNoAlias.credit_note_id.in_(cn_ids)).delete(
                synchronize_session=False
            )
            CnAlokasi.query.filter(CnAlokasi.credit_note_id.in_(cn_ids)).delete(
                synchronize_session=False
            )
            CreditNote.query.filter(CreditNote.id.in_(cn_ids)).update(
                {"koreksi_dari_id": None}, synchronize_session=False
            )
            CreditNote.query.filter(CreditNote.id.in_(cn_ids)).delete(
                synchronize_session=False
            )
        PromoAudit.query.filter(PromoAudit.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        Claim.query.filter(Claim.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        UserDivision.query.filter(UserDivision.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        AppUser.query.filter(AppUser.id.in_([maker.id, checker.id])).delete(
            synchronize_session=False
        )
        Division.query.filter(Division.id.in_(div_ids)).delete(
            synchronize_session=False
        )
        db.session.commit()


def test_normalizers():
    assert normalize_cn_no(" cn-000.001 / a_b ") == "CN000001AB"
    assert normalize_cn_no("") == ""
    assert normalize_cn_no(None) == ""
    assert normalize_do_no(" ki 001-23 ") == "KI001-23"
    assert normalize_do_no(None) == ""


def test_create_single_claim_defaults_nominal_and_stores_selisih(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    claim_a1 = cn_env["claim_a1"]

    detail = CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN000000-000001",
            "tgl_cn": "2026-05-20",
            "total_cn": "950000.00",
            "alokasi": [{"claim_id": str(claim_a1.id)}],
        },
    )

    assert detail["total_cn"] == 950000.0
    assert len(detail["alokasi"]) == 1
    al = detail["alokasi"][0]
    assert al["nominal"] == 950000.0
    assert al["is_primary"] is True
    expected_selisih = selisih_cn(Decimal("950000.00"), claim_a1.total_claim)
    assert Decimal(str(al["selisih"])) == expected_selisih
    assert expected_selisih == Decimal("-50000.00")

    stored_al = db.session.get(CnAlokasi, uuid.UUID(al["id"]))
    assert stored_al.selisih == expected_selisih


def test_create_two_claims_validates_sum(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    claim_a1 = cn_env["claim_a1"]
    claim_a2 = cn_env["claim_a2"]

    detail = CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN000000-000002",
            "tgl_cn": "2026-05-21",
            "total_cn": "1500000.00",
            "alokasi": [
                {"claim_id": str(claim_a1.id), "nominal": "1000000.00"},
                {"claim_id": str(claim_a2.id), "nominal": "500000.00"},
            ],
        },
    )
    assert len(detail["alokasi"]) == 2

    with pytest.raises(ApiError) as exc_info:
        CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-000003",
                "tgl_cn": "2026-05-21",
                "total_cn": "1500000.00",
                "alokasi": [
                    {"claim_id": str(claim_a1.id), "nominal": "900000.00"},
                    {"claim_id": str(claim_a2.id), "nominal": "500000.00"},
                ],
            },
        )
    assert exc_info.value.code == "CN_ALOKASI_TIDAK_LENGKAP"


def test_duplicate_no_cn_scoped_per_division(cn_env):
    div_a = cn_env["div_a"]
    div_b = cn_env["div_b"]
    maker = cn_env["maker"]
    claim_a1 = cn_env["claim_a1"]
    claim_b1 = cn_env["claim_b1"]

    CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN-000000-000004",
            "tgl_cn": "2026-05-22",
            "total_cn": "1000000.00",
            "alokasi": [{"claim_id": str(claim_a1.id)}],
        },
    )

    with pytest.raises(ApiError) as exc_info:
        CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "cn.000000/000004",
                "tgl_cn": "2026-05-22",
                "total_cn": "1000000.00",
                "alokasi": [{"claim_id": str(claim_a1.id)}],
            },
        )
    assert exc_info.value.code == "CN_DUPLICATE"
    assert exc_info.value.http_status == 409

    # Same no_cn in a different division is allowed
    other_div_cn = CreditNoteService.create_credit_note(
        division_id=div_b.id,
        user_id=maker.id,
        data={
            "no_cn": "CN-000000-000004",
            "tgl_cn": "2026-05-22",
            "total_cn": "750000.00",
            "alokasi": [{"claim_id": str(claim_b1.id)}],
        },
    )
    assert other_div_cn["division_id"] == str(div_b.id)


def test_workflow_self_approval_and_locked_update(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    checker = cn_env["checker"]
    claim_a1 = cn_env["claim_a1"]

    created = CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN000000-000005",
            "tgl_cn": "2026-05-23",
            "total_cn": "1000000.00",
            "alokasi": [{"claim_id": str(claim_a1.id)}],
        },
    )
    cn_id = uuid.UUID(created["id"])

    submitted = CreditNoteService.submit_credit_note(cn_id, maker.id, div_a.id)
    assert submitted["status"] == "SUBMITTED"

    with pytest.raises(ApiError) as self_exc:
        CreditNoteService.approve_credit_note(cn_id, maker.id, div_a.id)
    assert self_exc.value.code == "CN_SELF_APPROVAL"
    assert self_exc.value.http_status == 403

    approved = CreditNoteService.approve_credit_note(cn_id, checker.id, div_a.id)
    assert approved["status"] == "APPROVED"

    with pytest.raises(ApiError) as edit_exc:
        CreditNoteService.update_credit_note(
            cn_id, div_a.id, {"catatan": "Ubah setelah approve"}, maker.id
        )
    assert edit_exc.value.code == "CN_NOT_EDITABLE"
    assert edit_exc.value.http_status == 409


def test_remove_last_alokasi_raises_error(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    claim_a1 = cn_env["claim_a1"]

    created = CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN000000-000006",
            "tgl_cn": "2026-05-24",
            "total_cn": "1000000.00",
            "alokasi": [{"claim_id": str(claim_a1.id)}],
        },
    )
    cn_id = uuid.UUID(created["id"])
    alokasi_id = uuid.UUID(created["alokasi"][0]["id"])

    with pytest.raises(ApiError) as exc_info:
        CreditNoteService.remove_alokasi(cn_id, alokasi_id, div_a.id, maker.id)
    assert exc_info.value.code == "CN_ALOKASI_LAST"
    assert exc_info.value.http_status == 409


def test_koreksi_negates_total_and_links_source(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    claim_a1 = cn_env["claim_a1"]
    claim_a2 = cn_env["claim_a2"]

    orig = CreditNoteService.create_credit_note(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_cn": "CN000000-000007",
            "tgl_cn": "2026-05-25",
            "total_cn": "1500000.00",
            "alokasi": [
                {"claim_id": str(claim_a1.id), "nominal": "1000000.00"},
                {"claim_id": str(claim_a2.id), "nominal": "500000.00"},
            ],
        },
    )
    orig_id = uuid.UUID(orig["id"])

    kor = CreditNoteService.create_koreksi(orig_id, div_a.id, {}, maker.id)
    assert kor["koreksi_dari_id"] == str(orig_id)
    assert kor["total_cn"] == -1500000.0
    assert len(kor["alokasi"]) == 2
    assert sum(a["nominal"] for a in kor["alokasi"]) == -1500000.0

    with pytest.raises(ApiError) as exc_info:
        CreditNoteService.create_koreksi(
            uuid.UUID(kor["id"]), div_a.id, {}, maker.id
        )
    assert exc_info.value.code == "CN_KOREKSI_INVALID"
    assert exc_info.value.http_status == 422


def test_division_isolation_blocks_cross_division_claim(cn_env):
    div_a = cn_env["div_a"]
    maker = cn_env["maker"]
    claim_b1 = cn_env["claim_b1"]

    with pytest.raises(ApiError) as exc_info:
        CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-000008",
                "tgl_cn": "2026-05-26",
                "total_cn": "750000.00",
                "alokasi": [{"claim_id": str(claim_b1.id)}],
            },
        )
    assert exc_info.value.code == "DIVISION_FORBIDDEN"
    assert exc_info.value.http_status == 403


def test_cn_routes_auth_and_permissions(cn_env):
    app = cn_env["app"]
    div_a = cn_env["div_a"]
    div_b = cn_env["div_b"]
    maker = cn_env["maker"]
    checker = cn_env["checker"]
    claim_a1 = cn_env["claim_a1"]
    client = app.test_client()

    # Unauthenticated request fails with 401
    resp = client.get("/api/cn")
    assert resp.status_code == 401

    maker_token = create_access_token(maker, div_a.id)
    checker_token = create_access_token(checker, div_a.id)

    # Maker cannot access div_b
    resp = client.get(
        "/api/cn",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_b.id),
        },
    )
    assert resp.status_code == 403

    # Maker creates and submits via HTTP
    resp = client.post(
        "/api/cn",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
        json={
            "no_cn": "CN000000-000009",
            "tgl_cn": "2026-05-27",
            "total_cn": "1000000.00",
            "alokasi": [{"claim_id": str(claim_a1.id)}],
        },
    )
    assert resp.status_code == 201
    cn_id = resp.get_json()["data"]["id"]

    resp = client.post(
        f"/api/cn/{cn_id}/submit",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert resp.status_code == 200

    # Maker lacks cn.approve permission
    resp = client.post(
        f"/api/cn/{cn_id}/approve",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert resp.status_code == 403

    # Checker approves
    resp = client.post(
        f"/api/cn/{cn_id}/approve",
        headers={
            "Authorization": f"Bearer {checker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["data"]["status"] == "APPROVED"

    # List returns standard envelope
    resp = client.get(
        "/api/cn",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "data" in body and "meta" in body
    assert any(row["id"] == cn_id for row in body["data"])
