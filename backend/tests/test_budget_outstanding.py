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


def test_master_promo_dpp_sync_and_ocr_null_budget(budget_env):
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

    # OCR auto-created promo must leave budget_gross and budget_dpp NULL
    ocr_entri = PromoService.create_entri_from_draft(
        {
            "kode_promo": "OCR-NOBUDGET-01",
            "nama_promo": "Auto Created From Scan",
            "jenis_promo": "OFF_INVOICE",
            "periode_month": "2026-09",
            "nominal": 5000000,
        },
        div.id,
        maker.id,
    )
    ocr_promo = db.session.get(Promo, ocr_entri.promo_id)
    assert ocr_promo.budget_gross is None
    assert ocr_promo.budget_dpp is None
    assert ocr_promo.is_hidden is False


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
    assert client.post(f"/api/promo/entri/{e1_id}/approve", headers=checker_hdr).status_code == 200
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

    # Rekap & Aging must still include Claim even though Claim.is_hidden == True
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
