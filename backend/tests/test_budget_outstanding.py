import uuid
from datetime import date
from decimal import Decimal

import pytest

from app import create_app, db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn, CnUsageDo, CnUsageLink
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.user import AppUser, Division, UserDivision
from app.services.aging_service import AgingService
from app.services.allocation_service import AllocationService
from app.services.auth_service import create_access_token
from app.services.budget_service import get_budget_usage
from app.services.claim_service import ClaimService
from app.services.cn_usage_service import CnUsageService
from app.services.credit_note_service import CreditNoteService
from app.services.import_engine import post_staging_batch
from app.services.password_service import hash_password
from app.services.promo_service import PromoService
from app.services.realisasi_service import RealisasiService
from app.services.rekap_service import RekapService
from app.utils.money import normalize_promo_code
from app.utils.normalizer import normalize_cn_no


@pytest.fixture
def budget_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"BG{suffix[:6]}",
            label=f"Budget Demo {suffix}",
            principal="DEMO",
            sort_order=95,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        maker = AppUser(
            username=f"bg_maker_{suffix}",
            email=f"bg_maker_{suffix}@demo.local",
            full_name="Budget Maker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        checker = AppUser(
            username=f"bg_checker_{suffix}",
            email=f"bg_checker_{suffix}@demo.local",
            full_name="Budget Checker",
            status="ACTIVE",
            is_admin=True,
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

        yield {
            "app": app,
            "div": div,
            "maker": maker,
            "checker": checker,
            "suffix": suffix,
        }

        db.session.rollback()
        div_ids = [div.id]

        usage_ids = [
            row.id for row in CnUsage.query.filter(CnUsage.division_id.in_(div_ids)).all()
        ]
        if usage_ids:
            do_ids = [
                row.id
                for row in CnUsageDo.query.filter(CnUsageDo.cn_usage_id.in_(usage_ids)).all()
            ]
            if do_ids:
                CnUsageLink.query.filter(CnUsageLink.cn_usage_do_id.in_(do_ids)).delete(
                    synchronize_session=False
                )
            CnUsageCn.query.filter(CnUsageCn.cn_usage_id.in_(usage_ids)).delete(
                synchronize_session=False
            )
            CnUsageDo.query.filter(CnUsageDo.cn_usage_id.in_(usage_ids)).delete(
                synchronize_session=False
            )
            CnUsage.query.filter(CnUsage.id.in_(usage_ids)).update(
                {"koreksi_dari_id": None}, synchronize_session=False
            )
            CnUsage.query.filter(CnUsage.id.in_(usage_ids)).delete(
                synchronize_session=False
            )

        batch_ids = [
            row.id
            for row in ImportBatch.query.filter(ImportBatch.division_id.in_(div_ids)).all()
        ]
        if batch_ids:
            ImportRow.query.filter(ImportRow.batch_id.in_(batch_ids)).delete(
                synchronize_session=False
            )
            ImportBatch.query.filter(ImportBatch.id.in_(batch_ids)).delete(
                synchronize_session=False
            )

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

        ClaimAlokasi.query.filter(ClaimAlokasi.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        ClaimProgram.query.filter(ClaimProgram.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        Claim.query.filter(Claim.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        RealisasiBaris.query.filter(RealisasiBaris.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        RealisasiProgram.query.filter(RealisasiProgram.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        Realisasi.query.filter(Realisasi.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        PromoEntri.query.filter(PromoEntri.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        Promo.query.filter(Promo.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        PromoAudit.query.filter(PromoAudit.division_id.in_(div_ids)).delete(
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


def test_master_promo_dpp_sync_and_auto_promo_accumulation(budget_env):
    div = budget_env["div"]
    maker = budget_env["maker"]

    promo = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": "UI-DPP-01",
            "nama_promo": "Promo From UI DPP",
            "jenis_promo": "OFF_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 10000000,
            "is_ppn_included": True,
            "ppn_rate": 11.0,
        },
        maker.id,
    )
    assert float(promo.budget_dpp) == 10000000.0
    assert float(promo.budget_gross) == 11100000.0
    assert promo.is_budget_locked is True

    # OCR auto-created promo defaults budget_gross from first entry (unlocked, max 1 entri)
    ocr_entri = PromoService.create_entri_from_draft(
        {
            "kode_promo": "OCR-AUTO-01",
            "nama_promo": "Auto Created From Scan",
            "jenis_promo": "OFF_INVOICE",
            "periode_month": "2026-09",
            "nominal": 5000000,
            "pph_amount": 0,
        },
        div.id,
        maker.id,
    )
    ocr_promo = db.session.get(Promo, ocr_entri.promo_id)
    assert float(ocr_promo.budget_gross) == 5000000.0
    assert ocr_promo.is_budget_locked is False
    assert ocr_promo.allow_multi_entri is False
    assert ocr_promo.max_entri == 1
    assert ocr_promo.is_hidden is False


def test_auto_promo_multi_entri_dropdown_limit_and_admin_controls(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]
    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    checker_tok = create_access_token(checker, div.id)
    maker_hdr = {"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)}
    checker_hdr = {"Authorization": f"Bearer {checker_tok}", "X-Division-Id": str(div.id)}

    # 1. First manual entry without Master Promo auto-creates Master Promo (1 entri cap, unlocked: budget_gross = DPP + PPN)
    r1 = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "periode_type": "MONTH",
            "periode_month": "2026-10",
            "nominal": 5000000,
            "submit_now": True,
        },
    )
    assert r1.status_code == 201
    promo_id = r1.get_json()["data"]["promo_id"]

    # Must NOT appear in Entri autocomplete dropdown while allow_multi_entri is False
    entri_dropdown = client.get(
        f"/api/promo/master?division_id={div.id}&for_assign=true&assign_context=entri",
        headers=maker_hdr,
    ).get_json()["data"]
    assert all(row["id"] != promo_id for row in entri_dropdown)

    # check-code shows exists=True, can_add_entri=False
    chk1 = client.get(
        f"/api/promo/master/check-code?division_id={div.id}&kode_promo=CASH-STAGE-01",
        headers=maker_hdr,
    ).get_json()["data"]
    assert chk1["exists"] is True
    assert chk1["can_add_entri"] is False
    assert chk1["promo"]["budget_dpp"] == 5000000.0
    assert chk1["promo"]["budget_gross"] == 5550000.0

    # 2nd entry is rejected with ENTRI_LIMIT_REACHED
    r2_blocked = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "nominal": 3000000,
        },
    )
    assert r2_blocked.status_code == 422
    assert r2_blocked.get_json()["error"]["code"] == "ENTRI_LIMIT_REACHED"

    # Staff (maker) cannot modify Master Promo settings
    staff_patch = client.patch(
        f"/api/promo/master/{promo_id}",
        headers=maker_hdr,
        json={"allow_multi_entri": True, "max_entri": 2},
    )
    assert staff_patch.status_code == 403

    # Admin (checker) enables multi-entri (max 2) keeping budget unlocked -> auto-accumulates!
    admin_patch = client.patch(
        f"/api/promo/master/{promo_id}",
        headers=checker_hdr,
        json={"allow_multi_entri": True, "max_entri": 2, "is_budget_locked": False},
    )
    assert admin_patch.status_code == 200
    assert admin_patch.get_json()["data"]["allow_multi_entri"] is True
    assert admin_patch.get_json()["data"]["max_entri"] == 2

    # Now it appears in Entri autocomplete dropdown & check-code allows entry #2
    entri_dropdown2 = client.get(
        f"/api/promo/master?division_id={div.id}&for_assign=true&assign_context=entri",
        headers=maker_hdr,
    ).get_json()["data"]
    assert any(row["id"] == promo_id for row in entri_dropdown2)

    chk2 = client.get(
        f"/api/promo/master/check-code?division_id={div.id}&kode_promo=CASH-STAGE-01",
        headers=maker_hdr,
    ).get_json()["data"]
    assert chk2["exists"] is True
    assert chk2["can_add_entri"] is True

    # 2nd confirmed entry (3M) succeeds and budget_dpp accumulates to 8M (budget_gross = DPP + 11% PPN = 8.88M)
    r2_ok = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "nominal": 3000000,
            "submit_now": True,
            "confirm_existing_promo": True,
        },
    )
    assert r2_ok.status_code == 201
    db.session.expire_all()
    acc_promo = db.session.get(Promo, uuid.UUID(promo_id))
    assert float(acc_promo.budget_dpp) == 8000000.0
    assert float(acc_promo.budget_gross) == 8880000.0

    # Once 2/2 slots used, 3rd entry hits ENTRI_LIMIT_REACHED & vanishes from dropdown
    r3_blocked = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "nominal": 2000000,
        },
    )
    assert r3_blocked.status_code == 422
    assert r3_blocked.get_json()["error"]["code"] == "ENTRI_LIMIT_REACHED"

    # Admin raises max_entri to 3 and locks budget at 10M -> 3M fails BUDGET_EXCEEDED, 2M passes
    assert client.patch(
        f"/api/promo/master/{promo_id}",
        headers=checker_hdr,
        json={"allow_multi_entri": True, "max_entri": 3, "budget_gross": 10000000},
    ).status_code == 200

    r3_over = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "nominal": 3000000,
            "confirm_existing_promo": True,
        },
    )
    assert r3_over.status_code == 422
    assert r3_over.get_json()["error"]["code"] == "BUDGET_EXCEEDED"

    r3_ok = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "kode_promo": "CASH-STAGE-01",
            "nama_promo": "Cash Pembayaran Bertahap",
            "jenis_promo": "CASH",
            "nominal": 2000000,
            "confirm_existing_promo": True,
        },
    )
    assert r3_ok.status_code == 201


def test_entri_realisasi_claim_separate_quotas_hidden_and_detail(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]
    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    checker_tok = create_access_token(checker, div.id)
    maker_hdr = {"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)}
    checker_hdr = {"Authorization": f"Bearer {checker_tok}", "X-Division-Id": str(div.id)}

    promo = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": "PRM-QUOTA-01",
            "nama_promo": "Quota Split Program",
            "jenis_promo": "OFF_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_gross": 10000000,
            "allow_multi_entri": True,
            "max_entri": None,
            "status": "APPROVED",
        },
        maker.id,
    )
    db.session.commit()

    # 1. Create Entri Promo 6,000,000 -> reduces remaining to 4,000,000
    r_e1 = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo.id),
            "no_dokumen": "KW-001",
            "tgl_dokumen": "2026-09-10",
            "nominal": 6000000,
            "submit_now": True,
        },
    )
    assert r_e1.status_code == 201
    e1_id = uuid.UUID(r_e1.get_json()["data"]["entri_id"])
    assert get_budget_usage([promo.id])[promo.id] == Decimal("6000000.00")

    # 2. Second Entri 5,000,000 must fail with 422 BUDGET_EXCEEDED
    r_over = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo.id),
            "no_dokumen": "KW-002",
            "nominal": 5000000,
        },
    )
    assert r_over.status_code == 422
    assert r_over.get_json()["error"]["code"] == "BUDGET_EXCEEDED"

    # 3. Approve E1 and roll it up to Realisasi -> no double counting; entri hidden; Realisasi 6M + Manual Realisasi 4M = 10M
    assert client.post(
        f"/api/promo/entri/{e1_id}/approve",
        json={"ppn_type": "PPN_KELUARAN"},
        headers=checker_hdr,
    ).status_code == 200
    gen_res = RealisasiService.generate_from_kwitansi(div.id, "2026-09", maker.id, [promo.id])
    assert gen_res["created_count"] == 1
    assert get_budget_usage([promo.id])[promo.id] == Decimal("6000000.00")

    db.session.refresh(db.session.get(PromoEntri, e1_id))
    assert db.session.get(PromoEntri, e1_id).is_hidden is True

    # Remaining 4,000,000 used by second manual Realisasi
    real2 = RealisasiService.create_manual_realisasi(
        div.id,
        maker.id,
        {
            "promo_id": str(promo.id),
            "total_bruto": 4000000,
            "periode_month": "2026-09",
        },
    )
    assert get_budget_usage([promo.id])[promo.id] == Decimal("10000000.00")

    # Promo now exhausted for realisasi assign dropdown, STILL available for claim assign dropdown
    real_opts = client.get(
        f"/api/promo/master?division_id={div.id}&for_assign=true&assign_context=realisasi",
        headers=maker_hdr,
    ).get_json()["data"]
    assert all(row["id"] != str(promo.id) for row in real_opts)

    claim_opts = client.get(
        f"/api/promo/master?division_id={div.id}&for_assign=true&assign_context=claim",
        headers=maker_hdr,
    ).get_json()["data"]
    assert any(row["id"] == str(promo.id) for row in claim_opts)

    # 4. Create Claim 10,000,000 -> exhausts claim quota too -> Promo becomes HIDDEN
    c1 = ClaimService.create_claim(
        div.id,
        maker.id,
        {
            "no_claim": "CLM-QUOTA-01",
            "total_claim": 10000000,
            "programs": [{"promo_id": str(promo.id), "nominal": 10000000}],
        },
    )
    db.session.expire_all()
    assert db.session.get(Promo, promo.id).is_hidden is True

    default_list = client.get(
        f"/api/promo/master?division_id={div.id}", headers=maker_hdr
    ).get_json()["data"]
    assert all(row["id"] != str(promo.id) for row in default_list)

    search_list = client.get(
        f"/api/promo/master?division_id={div.id}&q=PRM-QUOTA-01", headers=maker_hdr
    ).get_json()["data"]
    assert len(search_list) == 1 and search_list[0]["is_hidden"] is True

    hidden_list = client.get(
        f"/api/promo/master?division_id={div.id}&status=HIDDEN", headers=maker_hdr
    ).get_json()["data"]
    assert any(row["id"] == str(promo.id) for row in hidden_list)

    # 5. Master Promo Detail returns linked realisasi & claim badges
    detail = client.get(f"/api/promo/master/{promo.id}", headers=maker_hdr).get_json()["data"]
    assert len(detail["realisasi_allocations"]) == 2
    assert len(detail["claim_allocations"]) == 1
    assert detail["claim_allocations"][0]["no_claim"] == "CLM-QUOTA-01"

    # 6. Export Excel still contains rolled-up/hidden entry
    export_resp = client.get(f"/api/promo/export.xlsx?division_id={div.id}", headers=checker_hdr)
    assert export_resp.status_code == 200
    assert len(export_resp.data) > 0

    # 7. Rejecting claim releases claim quota & un-hides Promo
    ClaimService.submit_claim(uuid.UUID(c1["id"]), maker.id)
    ClaimService.reject_claim(uuid.UUID(c1["id"]), checker.id, "Ditolak untuk pengujian kuota")
    db.session.expire_all()
    assert db.session.get(Promo, promo.id).is_hidden is False


def test_cn_fr66_warning_hidden_claim_and_rekap_preservation(budget_env):
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]

    promo = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": "PRM-CN-01",
            "nama_promo": "Claim CN Aging Test",
            "jenis_promo": "OFF_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_gross": 10000000,
            "status": "APPROVED",
        },
        maker.id,
    )
    claim = ClaimService.create_claim(
        div.id,
        maker.id,
        {
            "no_claim": "CLM-CN-01",
            "dpp": "1000000.00",
            "ppn": "0.00",
            "pph": "0.00",
            "programs": [{"promo_id": str(promo.id), "nominal": 1000000}],
        },
    )
    claim_id = uuid.UUID(claim["id"])

    # DRAFT Claim cannot be allocated to Credit Note
    with pytest.raises(ApiError) as draft_exc:
        CreditNoteService.create_credit_note(
            div.id,
            {
                "no_cn": "CN-DRAFT-BLOCK",
                "tgl_cn": "2026-09-12",
                "total_cn": "500000.00",
                "alokasi": [{"claim_id": str(claim_id)}],
            },
            maker.id,
        )
    assert draft_exc.value.code == "CLAIM_BELUM_APPROVED"

    ClaimService.submit_claim(claim_id, maker.id)
    ClaimService.approve_claim(claim_id, checker.id)
    # Principal approves 800,000 -> ceiling for FR-66 becomes 800,000
    ClaimService.update_principal_status(
        claim_id,
        checker.id,
        {"principal_status": "DISETUJUI", "amount_approved": 800000},
    )

    cn1 = CreditNoteService.create_credit_note(
        div.id,
        {
            "no_cn": "CN-OK-01",
            "tgl_cn": "2026-09-15",
            "total_cn": "800000.00",
            "alokasi": [{"claim_id": str(claim_id)}],
        },
        maker.id,
    )
    db.session.expire_all()
    # Claim is now fully covered up to amount_approved -> hidden
    assert db.session.get(Claim, claim_id).is_hidden is True

    # Exceeding ceiling triggers FR-66 warning confirmation requirement
    with pytest.raises(ApiError) as warn_exc:
        CreditNoteService.create_credit_note(
            div.id,
            {
                "no_cn": "CN-OVER-02",
                "tgl_cn": "2026-09-16",
                "total_cn": "100000.00",
                "alokasi": [{"claim_id": str(claim_id)}],
            },
            maker.id,
        )
    assert warn_exc.value.code == "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED"
    assert warn_exc.value.http_status == 422

    # Confirmed FR-66 succeeds and records audit
    cn2 = CreditNoteService.create_credit_note(
        div.id,
        {
            "no_cn": "CN-OVER-02",
            "tgl_cn": "2026-09-16",
            "total_cn": "100000.00",
            "confirm_over_claim": True,
            "alokasi": [{"claim_id": str(claim_id)}],
        },
        maker.id,
    )
    assert cn2["total_cn"] == 100000.0
    fr66_audit = PromoAudit.query.filter_by(
        entity="credit_note",
        entity_id=uuid.UUID(cn2["id"]),
        action="FR66_OVER_CLAIM_CONFIRMED",
    ).first()
    assert fr66_audit is not None

    # Rekap & Aging must still include Claim even though Claim.is_hidden == True (DPP basis)
    rekap_rows, _, _ = RekapService.get_rekap_program(div.id)
    assert any(row["promo_id"] == str(promo.id) and row["total_claim"] == 1000000.0 for row in rekap_rows)
    aging_rows, _, _ = AgingService.get_aging(div.id)
    assert any(row["promo_id"] == str(promo.id) for row in aging_rows)


def test_br4_block_and_admin_override(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]
    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    checker_tok = create_access_token(checker, div.id)

    claim = Claim(
        division_id=div.id,
        no_claim=f"CLM-BR4-{budget_env['suffix']}",
        no_claim_norm=normalize_cn_no(f"CLM-BR4-{budget_env['suffix']}"),
        tgl_claim=date(2026, 9, 1),
        total_claim=Decimal("500000.00"),
        dpp=Decimal("500000.00"),
        ppn_amount=Decimal("0.00"),
        pph_amount=Decimal("0.00"),
        status="APPROVED",
        sumber="MANUAL",
        created_by=maker.id,
    )
    db.session.add(claim)
    db.session.flush()

    cn = CreditNoteService.create_credit_note(
        div.id,
        {
            "no_cn": "CN000000-000777",
            "tgl_cn": "2026-09-05",
            "total_cn": "500000.00",
            "alokasi": [{"claim_id": str(claim.id)}],
        },
        maker.id,
    )
    cn_id = uuid.UUID(cn["id"])
    CreditNoteService.submit_credit_note(cn_id, maker.id, div.id)
    CreditNoteService.approve_credit_note(cn_id, checker.id, div.id)

    batch = ImportBatch(
        division_id=div.id,
        file_type="CN_BR4",
        filename="br4_over.xlsx",
        file_hash=uuid.uuid4().hex,
        status="STAGED",
        total_rows=1,
        valid_rows=1,
        warning_rows=0,
        error_rows=0,
        created_by=maker.id,
        summary={"tgl_dokumen": "2026-09-20"},
    )
    db.session.add(batch)
    db.session.flush()
    db.session.add(
        ImportRow(
            batch_id=batch.id,
            row_index=1,
            raw_data={},
            parsed_data={
                "is_cn": True,
                "no_cn": "CN000000-000777",
                "document_number": "DOC-BR4-OVER-1",
                "total": -700000.0,
            },
            validation_status="VALID",
        )
    )
    db.session.commit()

    # Normal post blocked with 422 CN_SALDO_TIDAK_CUKUP
    with pytest.raises(ApiError) as over_exc:
        post_staging_batch(batch.id, maker.id)
    assert over_exc.value.code == "CN_SALDO_TIDAK_CUKUP"

    # STAFF override blocked with 403
    staff_resp = client.post(
        f"/api/imports/{batch.id}/post",
        headers={"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)},
        json={"allow_over_usage": True, "override_reason": "Mencoba override staff"},
    )
    assert staff_resp.status_code == 403

    # ADMIN override succeeds & marks payment status LEBIH_PAKAI (approved by another admin for maker-checker)
    approver = AppUser(
        username=f"bg_approver_{budget_env['suffix']}",
        email=f"bg_approver_{budget_env['suffix']}@demo.local",
        full_name="Budget Approver 2",
        status="ACTIVE",
        is_admin=True,
        password_hash=hash_password("DemoPass#2026!"),
        must_change_password=False,
        last_division_id=div.id,
    )
    db.session.add(approver)
    db.session.flush()
    db.session.add(UserDivision(user_id=approver.id, division_id=div.id, role="ADMIN"))
    db.session.commit()

    admin_resp = client.post(
        f"/api/imports/{batch.id}/post",
        headers={"Authorization": f"Bearer {checker_tok}", "X-Division-Id": str(div.id)},
        json={"allow_over_usage": True, "override_reason": "Koreksi mutasi GL BR4 disetujui"},
    )
    assert admin_resp.status_code == 200
    usage_id = uuid.UUID(admin_resp.get_json()["data"]["usage_id"])
    CnUsageService.approve_usage(usage_id, approver.id, div.id)
    assert CnUsageService.status_pembayaran_cn(cn_id)["status"] == "LEBIH_PAKAI"

    # Cleanup approver before fixture teardown deletes division
    CnUsage.query.filter(CnUsage.id == usage_id).update({"approved_by": None})
    PromoAudit.query.filter(PromoAudit.actor_id == approver.id).delete(
        synchronize_session=False
    )
    UserDivision.query.filter(UserDivision.user_id == approver.id).delete()
    AppUser.query.filter(AppUser.id == approver.id).delete()
    db.session.commit()


def test_entri_partial_realisasi_and_direct_claim_outstanding(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]

    kode_promo = f"ENT-OUT-{budget_env['suffix']}"
    promo = Promo(
        division_id=div.id,
        kode_promo=kode_promo,
        kode_promo_norm=normalize_promo_code(kode_promo),
        nama_promo="Entri Outstanding Demo",
        jenis_promo="OFF_INVOICE",
        periode_type="MONTH",
        periode_month="2026-07",
        budget_gross=Decimal("2000000.00"),
        status="APPROVED",
        created_by=maker.id,
    )
    db.session.add(promo)
    db.session.flush()

    entri = PromoEntri(
        promo_id=promo.id,
        division_id=div.id,
        outlet_name="Toko Sinar",
        no_dokumen=f"KWT-PARTIAL-{budget_env['suffix']}",
        periode_month="2026-07",
        nominal=Decimal("1000000.00"),
        is_ppn_included=True,
        kriteria="UMUM",
        source="MANUAL",
        status="APPROVED",
        pph_amount=Decimal("0.00"),
        created_by=maker.id,
    )
    db.session.add(entri)
    db.session.commit()

    client = app.test_client()
    tok = create_access_token(maker, div.id)
    headers = {"Authorization": f"Bearer {tok}", "X-Division-Id": str(div.id)}

    list_resp = client.get("/api/promo/entri?for_assign=true", headers=headers)
    assert list_resp.status_code == 200
    rows = [r for r in list_resp.get_json()["data"] if r["id"] == str(entri.id)]
    assert len(rows) == 1
    assert rows[0]["outstanding_amount"] == 1000000.0
    assert rows[0]["realized_amount"] == 0.0

    # Partial Realisasi #1 takes 400,000 of 1,000,000
    gen1 = RealisasiService.generate_from_kwitansi(
        div.id,
        "2026-07",
        maker.id,
        dry_run=False,
        selected_entries=[{"entri_id": str(entri.id), "nominal": 400000}],
    )
    assert gen1["created_count"] == 1

    db.session.refresh(entri)
    assert entri.is_hidden is False

    det1 = client.get(f"/api/promo/entri/{entri.id}", headers=headers).get_json()["data"]
    assert det1["realized_amount"] == 400000.0
    assert det1["outstanding_amount"] == 600000.0
    assert len(det1["realisasi_links"]) == 1

    # Direct Claim without waiting for Realisasi takes 350,000
    claim_res = ClaimService.create_claim(
        div.id,
        maker.id,
        {
            "no_claim": f"CLM-DIR-{budget_env['suffix']}",
            "tgl_claim": "2026-07-15",
            "periode_claim": "2026-07",
            "dpp": 350000,
            "ppn": 0,
            "pph_amount": 0,
            "programs": [{"promo_id": str(promo.id), "nominal": 350000}],
        },
    )
    claim_id = uuid.UUID(claim_res["id"])
    AllocationService.allocate_claim(
        claim_id=claim_id,
        realisasi_baris_id=None,
        promo_entri_id=entri.id,
        nominal=Decimal("350000.00"),
        user_id=maker.id,
    )

    det2 = client.get(f"/api/promo/entri/{entri.id}", headers=headers).get_json()["data"]
    assert det2["direct_claimed_amount"] == 350000.0
    assert det2["claimed_amount"] == 350000.0
    assert det2["outstanding_amount"] == 250000.0
    assert len(det2["claim_links"]) == 1
    assert det2["claim_links"][0]["source"] == "DIRECT"

    # Overflow direct claim must fail with 422 ENTRI_ALOKASI_OVER
    claim2 = ClaimService.create_claim(
        div.id,
        maker.id,
        {
            "no_claim": f"CLM-OVR-{budget_env['suffix']}",
            "tgl_claim": "2026-07-16",
            "periode_claim": "2026-07",
            "dpp": 300000,
            "ppn": 0,
            "pph_amount": 0,
            "programs": [{"promo_id": str(promo.id), "nominal": 300000}],
        },
    )
    with pytest.raises(ValueError, match="ENTRI_ALOKASI_OVER"):
        AllocationService.allocate_claim(
            claim_id=uuid.UUID(claim2["id"]),
            realisasi_baris_id=None,
            promo_entri_id=entri.id,
            nominal=Decimal("300000.00"),
            user_id=maker.id,
        )

    # Second Realisasi consumes remaining 250,000 -> Entri becomes HIDDEN
    gen2 = RealisasiService.generate_from_kwitansi(
        div.id,
        "2026-07",
        maker.id,
        dry_run=False,
        selected_entries=[{"entri_id": str(entri.id), "nominal": 250000}],
    )
    r2_id = uuid.UUID(gen2["created_ids"][0])
    db.session.refresh(entri)
    assert entri.is_hidden is True

    assign_after = client.get("/api/promo/entri?for_assign=true", headers=headers).get_json()["data"]
    assert all(r["id"] != str(entri.id) for r in assign_after)

    hidden_list = client.get("/api/promo/entri?status=HIDDEN", headers=headers).get_json()["data"]
    assert any(r["id"] == str(entri.id) for r in hidden_list)

    # Voiding Realisasi #2 restores 250,000 outstanding and un-hides Entri
    RealisasiService.submit_realisasi(r2_id, maker.id)
    RealisasiService.void_realisasi(r2_id, checker.id, "Revisi pembagian dana")
    db.session.refresh(entri)
    assert entri.is_hidden is False

    det3 = client.get(f"/api/promo/entri/{entri.id}", headers=headers).get_json()["data"]
    assert det3["outstanding_amount"] == 250000.0


def test_generate_kwitansi_elimination_and_accumulation(budget_env):
    div = budget_env["div"]
    maker = budget_env["maker"]

    kode_promo = f"GEN-ELIM-{budget_env['suffix']}"
    promo = Promo(
        division_id=div.id,
        kode_promo=kode_promo,
        kode_promo_norm=normalize_promo_code(kode_promo),
        nama_promo="Generate Elim Promo",
        jenis_promo="OFF_INVOICE",
        periode_type="MONTH",
        periode_month="2026-08",
        budget_gross=Decimal("1000000.00"),
        status="APPROVED",
        created_by=maker.id,
    )
    db.session.add(promo)
    db.session.flush()

    e1 = PromoEntri(
        promo_id=promo.id,
        division_id=div.id,
        outlet_name="Outlet A",
        no_dokumen=f"KWT-E1-{budget_env['suffix']}",
        periode_month="2026-08",
        nominal=Decimal("500000.00"),
        is_ppn_included=True,
        kriteria="UMUM",
        source="MANUAL",
        status="APPROVED",
        pph_amount=Decimal("10000.00"),
        created_by=maker.id,
    )
    e2 = PromoEntri(
        promo_id=promo.id,
        division_id=div.id,
        outlet_name="Outlet B",
        no_dokumen=f"KWT-E2-{budget_env['suffix']}",
        periode_month="2026-08",
        nominal=Decimal("300000.00"),
        is_ppn_included=True,
        kriteria="UMUM",
        source="MANUAL",
        status="APPROVED",
        pph_amount=Decimal("0.00"),
        created_by=maker.id,
    )
    db.session.add_all([e1, e2])
    db.session.commit()

    preview = RealisasiService.generate_from_kwitansi(div.id, "2026-08", maker.id, dry_run=True)
    entry_ids = {item["entri_id"] for item in preview["entries"]}
    assert str(e1.id) in entry_ids
    assert str(e2.id) in entry_ids

    # Eliminate E2 by selecting only E1
    res = RealisasiService.generate_from_kwitansi(
        div.id,
        "2026-08",
        maker.id,
        dry_run=False,
        selected_entries=[{"entri_id": str(e1.id), "nominal": 500000}],
    )
    assert res["created_count"] == 1
    real = db.session.get(Realisasi, uuid.UUID(res["created_ids"][0]))
    assert float(real.total_bruto) == 500000.0
    assert real.pph_amount is None
    assert real.ppn_amount is None
    assert real.dpp is None

    db.session.refresh(e1)
    db.session.refresh(e2)
    assert e1.is_hidden is True
    assert e2.is_hidden is False


def test_realisasi_no_taxes_and_single_program_lock(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]

    p1 = Promo(
        division_id=div.id,
        kode_promo=f"RP1-{budget_env['suffix']}",
        kode_promo_norm=normalize_promo_code(f"RP1-{budget_env['suffix']}"),
        nama_promo="Realisasi Promo 1",
        jenis_promo="OFF_INVOICE",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_gross=Decimal("2000000.00"),
        budget_dpp=Decimal("2000000.00"),
        status="APPROVED",
        created_by=maker.id,
    )
    p2 = Promo(
        division_id=div.id,
        kode_promo=f"RP2-{budget_env['suffix']}",
        kode_promo_norm=normalize_promo_code(f"RP2-{budget_env['suffix']}"),
        nama_promo="Realisasi Promo 2",
        jenis_promo="OFF_INVOICE",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_gross=Decimal("2000000.00"),
        budget_dpp=Decimal("2000000.00"),
        status="APPROVED",
        created_by=maker.id,
    )
    db.session.add_all([p1, p2])
    db.session.commit()

    client = app.test_client()
    tok = create_access_token(maker, div.id)
    headers = {"Authorization": f"Bearer {tok}", "X-Division-Id": str(div.id)}

    multi_resp = client.post(
        "/api/realisasi",
        headers=headers,
        json={
            "periode_month": "2026-09",
            "programs": [
                {"promo_id": str(p1.id), "nominal": 100000},
                {"promo_id": str(p2.id), "nominal": 100000},
            ],
        },
    )
    assert multi_resp.status_code == 400
    assert "1 program promo" in multi_resp.get_json()["error"]["message"]

    single_resp = client.post(
        "/api/realisasi",
        headers=headers,
        json={
            "periode_month": "2026-09",
            "programs": [{"promo_id": str(p1.id), "nominal": 250000}],
            "is_ppn_included": True,
            "ppn_rate": 11,
            "pph_amount": 5000,
        },
    )
    assert single_resp.status_code == 201, single_resp.get_json()
    created_data = single_resp.get_json()["data"]
    assert created_data["dpp"] is None
    assert created_data["ppn_amount"] is None
    assert created_data["pph_amount"] is None
    assert created_data["total_net"] is None


def test_manual_pph_required_accepts_zero_and_rejects_empty(budget_env):
    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]

    kode_promo = f"PPH-MAN-{budget_env['suffix']}"
    promo = Promo(
        division_id=div.id,
        kode_promo=kode_promo,
        kode_promo_norm=normalize_promo_code(kode_promo),
        nama_promo="Manual PPh Promo",
        jenis_promo="OFF_INVOICE",
        periode_type="MONTH",
        periode_month="2026-09",
        budget_gross=Decimal("1000000.00"),
        status="APPROVED",
        created_by=maker.id,
    )
    db.session.add(promo)
    db.session.commit()

    client = app.test_client()
    tok = create_access_token(maker, div.id)
    headers = {"Authorization": f"Bearer {tok}", "X-Division-Id": str(div.id)}

    # Invalid pph_rate_id fails 422
    bad_pph_id = client.post(
        "/api/promo/entri/manual",
        headers=headers,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo.id),
            "nominal": 200000,
            "pph_rate_id": "not-a-uuid",
            "submit_now": True,
        },
    )
    assert bad_pph_id.status_code == 422

    # Submit with negative pph_amount fails 422
    bad_neg = client.post(
        "/api/promo/entri/manual",
        headers=headers,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo.id),
            "nominal": 200000,
            "pph_amount": -500,
            "submit_now": True,
        },
    )
    assert bad_neg.status_code == 422

    # Submit without pph_rate_id defaults to 0% PPh
    ok_zero = client.post(
        "/api/promo/entri/manual",
        headers=headers,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo.id),
            "nominal": 200000,
            "submit_now": True,
        },
    )
    assert ok_zero.status_code == 201
    entri_id = uuid.UUID(ok_zero.get_json()["data"]["entri_id"])
    saved = db.session.get(PromoEntri, entri_id)
    assert float(saved.pph_amount) == 0.0
    assert float(saved.pph_rate) == 0.0


def test_dpp_basis_budget_outstanding_rekap_and_fr66_gross_ceiling(budget_env):
    from app.models.setting import PphRate

    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # Promo 1: PPN_KELUARAN, budget_dpp = 1,000,000 (11% PPN, 2% PPh) -> Claim gross = 1,090,000
    promo_kel = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"DPP-KEL-{budget_env['suffix']}",
            "nama_promo": "Promo DPP Keluaran",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_KELUARAN",
            "pph_rate_id": str(pph23.id),
            "status": "APPROVED",
        },
        checker.id,
    )

    # Promo 2: PPN_MASUKAN, budget_dpp = 1,000,000 (budget_gross = 1,090,000)
    promo_mas = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"DPP-MAS-{budget_env['suffix']}",
            "nama_promo": "Promo DPP Masukan",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
            "status": "APPROVED",
        },
        checker.id,
    )
    db.session.commit()

    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    maker_hdr = {"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)}

    # PPN_MASUKAN kwitansi 1,110,000 has DPP 1,000,000 (11% PPN only) -> must NOT exceed 1,000,000 budget_dpp
    entri_resp = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(promo_mas.id),
            "no_dokumen": f"KW-MAS-{budget_env['suffix']}",
            "nominal": 1110000,
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
            "submit_now": True,
        },
    )
    assert entri_resp.status_code == 201, entri_resp.get_json()
    assert get_budget_usage([promo_mas.id])[promo_mas.id] == Decimal("1000000.00")

    # Claim on promo_kel 1,000,000 DPP -> total_claim 1,090,000 must NOT exceed 1,000,000 budget_dpp
    c_kel = ClaimService.create_claim(
        div.id,
        maker.id,
        {
            "no_claim": f"CLM-DPP-{budget_env['suffix']}",
            "tgl_claim": "2026-09-20",
            "programs": [{"promo_id": str(promo_kel.id), "nominal": 1000000}],
        },
    )
    assert c_kel["dpp"] == 1000000.0
    assert c_kel["total_claim"] == 1090000.0

    claim_id = uuid.UUID(c_kel["id"])
    ClaimService.submit_claim(claim_id, maker.id)
    ClaimService.approve_claim(claim_id, checker.id)

    # Rekap uses DPP basis: anggaran = 1,000,000 and total_claim = 1,000,000
    rekap_rows, _, _ = RekapService.get_rekap_program(div.id, promo_id=promo_kel.id)
    assert len(rekap_rows) == 1
    assert rekap_rows[0]["anggaran"] == 1000000.0
    assert rekap_rows[0]["total_claim"] == 1000000.0

    # FR-66 CN ceiling STILL uses Claim.total_claim (1,090,000.00), NOT DPP (1,000,000.00)
    cn = CreditNoteService.create_credit_note(
        div.id,
        {
            "no_cn": f"CN-GROSS-{budget_env['suffix']}",
            "tgl_cn": "2026-09-22",
            "total_cn": "1090000.00",
            "alokasi": [{"claim_id": str(claim_id)}],
        },
        maker.id,
    )
    assert cn["total_cn"] == 1090000.0


def test_manual_realisasi_dpp_and_ppn_direct_exact_auto_budget(budget_env):
    from app.models.setting import PphRate

    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]
    suffix = budget_env["suffix"]

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    # 1. Manual Realisasi on PPN_MASUKAN Promo converts inclusive 1,110,000 -> 1,000,000 DPP (PPh separate)
    promo_mas = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"MAN-MAS-{suffix}",
            "nama_promo": "Manual Realisasi DPP Masukan",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
            "status": "APPROVED",
        },
        checker.id,
    )
    db.session.commit()

    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    maker_hdr = {"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)}
    checker_tok = create_access_token(checker, div.id)
    checker_hdr = {"Authorization": f"Bearer {checker_tok}", "X-Division-Id": str(div.id)}

    r_resp = client.post(
        "/api/realisasi",
        headers=maker_hdr,
        json={
            "periode_month": "2026-09",
            "programs": [{"promo_id": str(promo_mas.id), "nominal": 1110000}],
        },
    )
    assert r_resp.status_code == 201, r_resp.get_json()
    real_id = uuid.UUID(r_resp.get_json()["data"]["id"])
    assert get_budget_usage([promo_mas.id])[promo_mas.id] == Decimal("1000000.00")

    RealisasiService.submit_realisasi(real_id, maker.id)
    RealisasiService.approve_realisasi(real_id, checker.id)
    rekap_rows, _, _ = RekapService.get_rekap_program(div.id, promo_id=promo_mas.id)
    assert rekap_rows[0]["total_realisasi"] == 1000000.0

    # 2. PPN_DIRECT auto-budget stores exact entry nominal sum in budget_gross without ±0.01 drift
    auto_promo = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"AUTO-DIR-{suffix}",
            "nama_promo": "Auto PPN Direct Exact",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-09",
            "ppn_type": "PPN_DIRECT",
            "status": "APPROVED",
        },
        checker.id,
    )
    db.session.commit()

    e_resp = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(auto_promo.id),
            "no_dokumen": f"KW-DIR-{suffix}",
            "nominal": 105,
            "ppn_type": "PPN_DIRECT",
            "submit_now": True,
        },
    )
    assert e_resp.status_code == 201, e_resp.get_json()
    db.session.expire_all()
    refreshed = db.session.get(Promo, auto_promo.id)
    assert float(refreshed.budget_gross) == 105.0
    assert float(refreshed.budget_dpp) == 94.59

    assert checker_hdr is not None


def test_interrogate_findings_realisasi_integrity_assign_and_legacy_rekap(budget_env):
    from app.models.realisasi import Realisasi
    from app.services.promo_service import PromoService
    from app.services.rekap_service import RekapService

    app = budget_env["app"]
    div = budget_env["div"]
    maker = budget_env["maker"]
    checker = budget_env["checker"]
    suffix = budget_env["suffix"]

    client = app.test_client()
    maker_tok = create_access_token(maker, div.id)
    maker_hdr = {"Authorization": f"Bearer {maker_tok}", "X-Division-Id": str(div.id)}
    checker_tok = create_access_token(checker, div.id)
    checker_hdr = {"Authorization": f"Bearer {checker_tok}", "X-Division-Id": str(div.id)}

    p_main = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"INT-R1-{suffix}",
            "nama_promo": "Interrogate Realisasi 1",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-10",
            "budget_dpp": 1000000,
            "ppn_type": "PPN_KELUARAN",
            "allow_multi_entri": True,
            "max_entri": 5,
            "status": "APPROVED",
        },
        checker.id,
    )
    p_other = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"INT-R2-{suffix}",
            "nama_promo": "Interrogate Realisasi 2",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-10",
            "budget_dpp": 2000000,
            "ppn_type": "PPN_KELUARAN",
            "status": "APPROVED",
        },
        checker.id,
    )
    db.session.commit()

    # Finding #9: APPROVED PromoEntri fully consumes entri_used, yet Promo must remain in assign_context=realisasi
    r_entri = client.post(
        "/api/promo/entri/manual",
        headers=maker_hdr,
        json={
            "division_id": str(div.id),
            "promo_id": str(p_main.id),
            "no_dokumen": f"KW-R9-{suffix}",
            "nominal": 1000000,
            "submit_now": True,
        },
    )
    assert r_entri.status_code == 201
    entri_id = r_entri.get_json()["data"]["entri_id"]
    assert (
        client.post(
            f"/api/promo/entri/{entri_id}/approve",
            json={"ppn_type": "PPN_KELUARAN"},
            headers=checker_hdr,
        ).status_code
        == 200
    )

    real_opts = client.get(
        f"/api/promo/master?division_id={div.id}&for_assign=true&assign_context=realisasi",
        headers=maker_hdr,
    ).get_json()["data"]
    matched_main = next((row for row in real_opts if row["id"] == str(p_main.id)), None)
    assert matched_main is not None
    assert matched_main["realisasi_remaining"] == 1000000.0

    # Finding #8: POST /api/realisasi rejects items/total_bruto mismatch with 422 REALISASI_TOTAL_MISMATCH
    r_mismatch = client.post(
        "/api/realisasi",
        headers=maker_hdr,
        json={
            "periode_month": "2026-10",
            "programs": [{"promo_id": str(p_main.id), "nominal": 1000000}],
            "total_bruto": 1000000,
            "items": [{"promo_entri_id": entri_id, "nilai_realisasi": 400000}],
        },
    )
    assert r_mismatch.status_code == 422, r_mismatch.get_json()
    assert r_mismatch.get_json()["error"]["code"] == "REALISASI_TOTAL_MISMATCH"

    # Valid linked realisasi of 600,000
    r_linked = client.post(
        "/api/realisasi",
        headers=maker_hdr,
        json={
            "periode_month": "2026-10",
            "programs": [{"promo_id": str(p_main.id), "nominal": 600000}],
            "total_bruto": 600000,
            "items": [{"promo_entri_id": entri_id, "nilai_realisasi": 600000}],
        },
    )
    assert r_linked.status_code == 201, r_linked.get_json()
    linked_id = r_linked.get_json()["data"]["id"]

    # Finding #7: PATCH moving promo_id on realisasi with RealisasiBaris is blocked 422 REALISASI_PROMO_LOCKED
    r_move = client.patch(
        f"/api/realisasi/{linked_id}",
        headers=maker_hdr,
        json={"programs": [{"promo_id": str(p_other.id), "nominal": 600000}]},
    )
    assert r_move.status_code == 422, r_move.get_json()
    assert r_move.get_json()["error"]["code"] == "REALISASI_PROMO_LOCKED"

    # Finding #6: PATCH total_bruto on realisasi with RealisasiBaris mismatched against baris sum is 422
    r_baris_mismatch = client.patch(
        f"/api/realisasi/{linked_id}",
        headers=maker_hdr,
        json={"total_bruto": 500000},
    )
    assert r_baris_mismatch.status_code == 422
    assert r_baris_mismatch.get_json()["error"]["code"] == "REALISASI_TOTAL_MISMATCH"

    # Finding #6 on manual realisasi without baris: PATCH total_bruto syncs RealisasiProgram and validates DPP
    r_manual = client.post(
        "/api/realisasi",
        headers=maker_hdr,
        json={
            "periode_month": "2026-10",
            "programs": [{"promo_id": str(p_other.id), "nominal": 1000000}],
        },
    )
    assert r_manual.status_code == 201
    manual_id = r_manual.get_json()["data"]["id"]

    r_manual_over = client.patch(
        f"/api/realisasi/{manual_id}",
        headers=maker_hdr,
        json={"total_bruto": 2500000},
    )
    assert r_manual_over.status_code == 400, r_manual_over.get_json()
    assert "melebihi sisa budget" in r_manual_over.get_json()["error"]["message"]

    r_manual_ok = client.patch(
        f"/api/realisasi/{manual_id}",
        headers=maker_hdr,
        json={"total_bruto": 1500000},
    )
    assert r_manual_ok.status_code == 200
    assert r_manual_ok.get_json()["data"]["programs"][0]["nominal"] == 1500000.0

    # Finding #13: LEGACY realisasi without RealisasiProgram rows uses Realisasi.dpp or converted DPP in Rekap & budget
    p_legacy = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": f"INT-LEG-{suffix}",
            "nama_promo": "Interrogate Legacy DPP",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "periode_month": "2026-10",
            "ppn_type": "PPN_MASUKAN",
            "status": "APPROVED",
        },
        checker.id,
    )
    db.session.flush()
    legacy_r = Realisasi(
        division_id=div.id,
        promo_id=p_legacy.id,
        periode_month="2026-10",
        kategori="KWITANSI",
        sumber="LEGACY",
        total_bruto=Decimal("1110000.00"),
        porsi_principal=Decimal("1110000.00"),
        porsi_distributor=Decimal("0.00"),
        dpp=Decimal("1000000.00"),
        is_locked=True,
        status="APPROVED",
        created_by=checker.id,
    )
    db.session.add(legacy_r)
    db.session.commit()

    assert get_budget_usage([p_legacy.id])[p_legacy.id] == Decimal("1000000.00")
    rekap_rows, _, _ = RekapService.get_rekap_program(div.id, promo_id=p_legacy.id)
    assert rekap_rows[0]["total_realisasi"] == 1000000.0
