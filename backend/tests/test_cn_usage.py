import io
import os
import tempfile
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from app import create_app, db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn, CnUsageDo, CnUsageLink
from app.models.import_model import ImportBatch, ImportRow
from app.models.user import AppUser, Division, UserDivision
from app.services.auth_service import create_access_token
from app.services.cn_usage_service import CnUsageService
from app.services.credit_note_service import CreditNoteService
from app.services.import_engine import create_staging_batch, post_staging_batch
from app.services.importers.br4_importer import parse_br4_excel
from app.services.password_service import hash_password
from app.utils.normalizer import normalize_cn_no


def _build_br4_8col_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BR4_8COL"
    ws.append(["Schedule : Monday, 18 May 2026"])
    ws.append([])
    ws.append(
        [
            "BR",
            "Account",
            "Account Name",
            "Document Number",
            "Reference",
            "Document Header Text",
            "Text",
            "Total",
        ]
    )
    ws.append(
        [
            "BR4",
            "210001",
            "Demo Payable",
            "DOC-2026-0001",
            "CN000000-000001",
            "Potongan Promo",
            "CN000000-000001 Potongan Demo",
            -500000,
        ]
    )
    ws.append(
        [
            "BR4",
            "210001",
            "Demo Payable",
            "DOC-2026-0002",
            "INV-2026-0099",
            "Faktur Penjualan",
            "Invoice Demo Biasa",
            1200000,
        ]
    )
    ws.append(
        [
            "BR4",
            "210001",
            "Demo Payable",
            "DOC-2026-0003",
            "REF-999",
            "Potongan Text CN",
            "CN000000-000099 Belum Terdaftar",
            -250000,
        ]
    )
    ws.append(["TOTAL", "", "", "", "", "", "", 450000])
    ws.append(["NOTED : Baris catatan penutup"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_br4_14col_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BR4_14COL"
    ws.append(["Schedule : Tuesday, 19 May 2026"])
    ws.append(
        [
            "BR",
            "Account",
            "Account Name",
            "Document Number",
            "Reference",
            "Document Header Text",
            "Text",
            "Total",
            "Helper 1",
            "Helper 2",
            "Helper 3",
            "Helper 4",
            "Helper 5",
            "Helper 6",
        ]
    )
    ws.append(
        [
            "BR4",
            "210001",
            "Demo Payable",
            "DOC-2026-0010",
            "CN000000-000001",
            "Potongan 14 Col",
            "Pemakaian CN 1",
            -300000,
            "#N/A",
            "extra",
            1,
            2,
            3,
            4,
        ]
    )
    ws.append(
        [
            "BR4",
            "210001",
            "Demo Payable",
            "DOC-2026-0011",
            "INV-2026-0011",
            "Invoice Context",
            "Bukan CN",
            800000,
            None,
            None,
            None,
            None,
            None,
            None,
        ]
    )
    ws.append(["JUMLAH", "", "", "", "", "", "", 500000])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_master_perincian_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "MASTER_PERINCIAN"
    ws.append(["No", "Customer", "Outlet", "Nominal", "Keterangan"])
    ws.append([1, "CUST-001", "OUTLET-DEMO", 100000, "Master Perincian"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _ensure_fixtures() -> dict[str, Path]:
    # Built fresh each run so the repository never carries binary test output.
    custom_dir = os.environ.get("PYTEST_FIXTURE_DIR")
    FIXTURES_DIR = Path(custom_dir) if custom_dir else Path(tempfile.mkdtemp(prefix="cn_fixtures_"))
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "br4_8": FIXTURES_DIR / "br4_8col_demo.xlsx",
        "br4_14": FIXTURES_DIR / "br4_14col_demo.xlsx",
        "master": FIXTURES_DIR / "master_perincian_demo.xlsx",
    }
    files["br4_8"].write_bytes(_build_br4_8col_bytes())
    files["br4_14"].write_bytes(_build_br4_14col_bytes())
    files["master"].write_bytes(_build_master_perincian_bytes())
    return files


@pytest.fixture
def usage_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8].upper()
        div_a = Division(
            code=f"UA{suffix[:6]}",
            label=f"Usage Demo A {suffix}",
            principal="DEMO_A",
            sort_order=93,
            is_active=True,
        )
        div_b = Division(
            code=f"UB{suffix[:6]}",
            label=f"Usage Demo B {suffix}",
            principal="DEMO_B",
            sort_order=94,
            is_active=True,
        )
        db.session.add_all([div_a, div_b])
        db.session.flush()

        maker = AppUser(
            username=f"u_maker_{suffix.lower()}",
            email=f"u_maker_{suffix.lower()}@demo.local",
            full_name="Usage Maker",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        checker = AppUser(
            username=f"u_checker_{suffix.lower()}",
            email=f"u_checker_{suffix.lower()}@demo.local",
            full_name="Usage Checker",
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

        claim_a = Claim(
            division_id=div_a.id,
            no_claim=f"CLM-U-{suffix}-A",
            no_claim_norm=normalize_cn_no(f"CLM-U-{suffix}-A"),
            tgl_claim=date(2026, 5, 1),
            total_claim=Decimal("5000000.00"),
            dpp=Decimal("5000000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=maker.id,
        )
        claim_b = Claim(
            division_id=div_b.id,
            no_claim=f"CLM-U-{suffix}-B",
            no_claim_norm=normalize_cn_no(f"CLM-U-{suffix}-B"),
            tgl_claim=date(2026, 5, 1),
            total_claim=Decimal("1000000.00"),
            dpp=Decimal("1000000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=maker.id,
        )
        db.session.add_all([claim_a, claim_b])
        db.session.commit()

        cn1 = CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-000001",
                "tgl_cn": "2026-05-05",
                "total_cn": "1000000.00",
                "alokasi": [{"claim_id": str(claim_a.id), "nominal": "1000000.00"}],
            },
        )
        cn2 = CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-000002",
                "tgl_cn": "2026-05-06",
                "total_cn": "1500000.00",
                "alokasi": [{"claim_id": str(claim_a.id), "nominal": "1500000.00"}],
            },
        )
        cn3 = CreditNoteService.create_credit_note(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-000003",
                "tgl_cn": "2026-05-07",
                "total_cn": "500000.00",
                "alokasi": [{"claim_id": str(claim_a.id), "nominal": "500000.00"}],
            },
        )
        cn_b = CreditNoteService.create_credit_note(
            division_id=div_b.id,
            user_id=maker.id,
            data={
                "no_cn": "CN000000-999999",
                "tgl_cn": "2026-05-08",
                "total_cn": "800000.00",
                "alokasi": [{"claim_id": str(claim_b.id), "nominal": "800000.00"}],
            },
        )

        # Approve seeded CNs so they are eligible for CnUsage consumption.
        for cid, div in [
            (cn1["id"], div_a.id),
            (cn2["id"], div_a.id),
            (cn3["id"], div_a.id),
            (cn_b["id"], div_b.id),
        ]:
            CreditNoteService.submit_credit_note(uuid.UUID(cid), maker.id, div)
            CreditNoteService.approve_credit_note(uuid.UUID(cid), checker.id, div)

        yield {
            "app": app,
            "div_a": div_a,
            "div_b": div_b,
            "maker": maker,
            "checker": checker,
            "cn1": uuid.UUID(cn1["id"]),
            "cn2": uuid.UUID(cn2["id"]),
            "cn3": uuid.UUID(cn3["id"]),
            "cn_b": uuid.UUID(cn_b["id"]),
        }

        db.session.rollback()
        div_ids = [div_a.id, div_b.id]

        usage_ids = [
            row.id
            for row in CnUsage.query.filter(CnUsage.division_id.in_(div_ids)).all()
        ]
        if usage_ids:
            do_ids = [
                row.id
                for row in CnUsageDo.query.filter(
                    CnUsageDo.cn_usage_id.in_(usage_ids)
                ).all()
            ]
            if do_ids:
                CnUsageLink.query.filter(
                    CnUsageLink.cn_usage_do_id.in_(do_ids)
                ).delete(synchronize_session=False)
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
            for row in ImportBatch.query.filter(
                ImportBatch.division_id.in_(div_ids)
            ).all()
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


def test_create_usage_10_do_and_3_cn_stores_signed_negative(usage_env):
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    cn1, cn2, cn3 = usage_env["cn1"], usage_env["cn2"], usage_env["cn3"]

    items = [
        {"no_do": f"000000000{i}" if i < 10 else "0000000010", "nilai": "300000.00"}
        for i in range(1, 11)
    ]
    detail = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_usage": "USAGE-DEMO-2026-001",
            "tgl_bayar": "2026-05-20",
            "items": items,
            "cn_ids": [str(cn1), str(cn2), str(cn3)],
            "cn_amounts": {
                str(cn1): "1000000.00",
                str(cn2): "1500000.00",
                str(cn3): "500000.00",
            },
        },
    )

    assert detail["total"] == -3000000.0
    assert detail["sum_do"] == 3000000.0
    assert detail["sum_cn"] == 3000000.0
    assert detail["selisih"] == 0.0
    assert len(detail["baris"]) == 10
    assert len(detail["cn_dipakai"]) == 3
    assert all(b["nilai"] == -300000.0 for b in detail["baris"])
    assert all(b["jenis_dokumen"] == "DO" for b in detail["baris"])


def test_unbalanced_sum_and_mixed_signs_raise_expected_errors(usage_env):
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    cn1 = usage_env["cn1"]

    with pytest.raises(ApiError) as exc_unbal:
        CnUsageService.create_usage(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "tgl_bayar": "2026-05-20",
                "items": [{"no_do": "0000000001", "nilai": "500000.00"}],
                "cn_ids": [str(cn1)],
                "cn_amounts": {str(cn1): "400000.00"},
            },
        )
    assert exc_unbal.value.code == "CN_USAGE_TIDAK_SEIMBANG"
    assert exc_unbal.value.http_status == 422

    with pytest.raises(ApiError) as exc_mix:
        CnUsageService.create_usage(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "tgl_bayar": "2026-05-20",
                "items": [
                    {"no_do": "0000000001", "nilai": "500000.00"},
                    {"no_do": "0000000002", "nilai": "-200000.00"},
                ],
                "cn_ids": [str(cn1)],
            },
        )
    assert exc_mix.value.code == "CN_USAGE_SIGN_TIDAK_KONSISTEN"
    assert exc_mix.value.http_status == 422


def test_duplicate_no_usage_and_auto_numbering(usage_env):
    div_a = usage_env["div_a"]
    div_b = usage_env["div_b"]
    maker = usage_env["maker"]
    cn1 = usage_env["cn1"]
    cn_b = usage_env["cn_b"]

    CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "no_usage": "USAGE-DEMO-2026-001",
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "KI0001", "nilai": "100000.00"}],
            "cn_ids": [str(cn1)],
        },
    )

    with pytest.raises(ApiError) as dup_exc:
        CnUsageService.create_usage(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "no_usage": "usage.demo/2026-001",
                "tgl_bayar": "2026-05-20",
                "items": [{"no_do": "KI0002", "nilai": "100000.00"}],
                "cn_ids": [str(cn1)],
            },
        )
    assert dup_exc.value.code == "CN_USAGE_NOMOR_DUPLIKAT"
    assert dup_exc.value.http_status == 409

    # Same number in another division is allowed
    other = CnUsageService.create_usage(
        division_id=div_b.id,
        user_id=maker.id,
        data={
            "no_usage": "USAGE-DEMO-2026-001",
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "KI0003", "nilai": "100000.00"}],
            "cn_ids": [str(cn_b)],
        },
    )
    assert other["division_id"] == str(div_b.id)

    auto1 = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-21",
            "items": [{"no_do": "0000000001", "nilai": "100000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    auto2 = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-22",
            "items": [{"no_do": "0000000002", "nilai": "100000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    assert auto1["no_usage"] == f"USAGE-{div_a.code}-2026-001"
    assert auto2["no_usage"] == f"USAGE-{div_a.code}-2026-002"
    assert auto1["no_usage"] != auto2["no_usage"]


def test_suggest_and_confirm_links(usage_env):
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    checker = usage_env["checker"]
    cn1 = usage_env["cn1"]

    created = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "0000000001", "nilai": "1000000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    usage_id = uuid.UUID(created["id"])

    suggestions = CnUsageService.suggest_links(usage_id, div_a.id)
    assert len(suggestions) >= 1
    assert all(s["status"] == "SARAN" for s in suggestions)

    link_id = uuid.UUID(suggestions[0]["id"])
    with pytest.raises(ApiError) as nom_exc:
        CnUsageService.confirm_link(
            usage_id, link_id, div_a.id, "DIKONFIRMASI", "500000.00", checker.id
        )
    assert nom_exc.value.code == "VALIDATION_ERROR"
    assert nom_exc.value.http_status == 422

    confirmed = CnUsageService.confirm_link(
        usage_id, link_id, div_a.id, "DIKONFIRMASI", None, checker.id
    )
    assert confirmed["status"] == "DIKONFIRMASI"
    assert confirmed["confirmed_by"] == str(checker.id)
    assert confirmed["confirmed_at"] is not None


def test_derived_payment_status_lifecycle_and_reversal(usage_env):
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    checker = usage_env["checker"]
    cn1 = usage_env["cn1"]  # total_cn = 1,000,000

    assert CnUsageService.status_pembayaran_cn(cn1)["status"] == "BELUM_DIPAKAI"

    u1 = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "0000000001", "nilai": "400000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    u1_id = uuid.UUID(u1["id"])
    CnUsageService.submit_usage(u1_id, maker.id, div_a.id)
    CnUsageService.approve_usage(u1_id, checker.id, div_a.id)
    assert CnUsageService.status_pembayaran_cn(cn1)["status"] == "SEBAGIAN"

    u2 = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-21",
            "items": [{"no_do": "0000000002", "nilai": "600000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    u2_id = uuid.UUID(u2["id"])
    CnUsageService.submit_usage(u2_id, maker.id, div_a.id)
    CnUsageService.approve_usage(u2_id, checker.id, div_a.id)
    assert CnUsageService.status_pembayaran_cn(cn1)["status"] == "TERPAKAI_PENUH"

    br4_batch = ImportBatch(
        division_id=div_a.id,
        file_type="CN_BR4",
        filename="br4_over_lifecycle.xlsx",
        file_hash=uuid.uuid4().hex,
        status="POSTED",
        total_rows=1,
        valid_rows=1,
        warning_rows=0,
        error_rows=0,
        created_by=checker.id,
    )
    db.session.add(br4_batch)
    db.session.flush()
    u3 = CnUsageService.create_usage_from_import(
        division_id=div_a.id,
        user_id=checker.id,
        import_batch_id=br4_batch.id,
        tgl_bayar=date(2026, 5, 22),
        items=[
            {
                "no_do": "0000000003",
                "no_do_norm": "0000000003",
                "jenis_dokumen": "DO",
                "tgl_dokumen": date(2026, 5, 22),
                "nilai": Decimal("-200000.00"),
            }
        ],
        cn_rows_by_do=[{"credit_note_id": cn1}],
        allow_over_usage=True,
    )
    db.session.commit()
    u3_id = u3.id
    with pytest.raises(ApiError) as over_manual_exc:
        CnUsageService.create_usage(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "tgl_bayar": "2026-05-22",
                "items": [{"no_do": "0000000004", "nilai": "200000.00"}],
                "cn_ids": [str(cn1)],
            },
        )
    assert over_manual_exc.value.code == "CN_SALDO_TIDAK_CUKUP"
    assert over_manual_exc.value.http_status == 422

    # Simulate approved BR4 admin-override usage -> LEBIH_PAKAI
    u3.status = "APPROVED"
    u3.approved_by = checker.id
    db.session.commit()
    assert CnUsageService.status_pembayaran_cn(cn1)["status"] == "LEBIH_PAKAI"

    # Reversal of u3 steps status back to TERPAKAI_PENUH
    kor = CnUsageService.create_koreksi(u3_id, div_a.id, {}, maker.id)
    kor_id = uuid.UUID(kor["id"])
    assert kor["total"] == 200000.0
    CnUsageService.submit_usage(kor_id, maker.id, div_a.id)
    CnUsageService.approve_usage(kor_id, checker.id, div_a.id)
    st = CnUsageService.status_pembayaran_cn(cn1)
    assert st["total_terpakai"] == 1000000.0
    assert st["status"] == "TERPAKAI_PENUH"


def test_maker_checker_and_division_isolation(usage_env):
    div_a = usage_env["div_a"]
    div_b = usage_env["div_b"]
    maker = usage_env["maker"]
    checker = usage_env["checker"]
    cn1 = usage_env["cn1"]
    cn_b = usage_env["cn_b"]

    with pytest.raises(ApiError) as cross_cn_exc:
        CnUsageService.create_usage(
            division_id=div_a.id,
            user_id=maker.id,
            data={
                "tgl_bayar": "2026-05-20",
                "items": [{"no_do": "0000000001", "nilai": "100000.00"}],
                "cn_ids": [str(cn_b)],
            },
        )
    assert cross_cn_exc.value.code == "DIVISION_FORBIDDEN"
    assert cross_cn_exc.value.http_status == 403

    created = CnUsageService.create_usage(
        division_id=div_a.id,
        user_id=maker.id,
        data={
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "0000000001", "nilai": "100000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    usage_id = uuid.UUID(created["id"])

    with pytest.raises(ApiError) as not_found_exc:
        CnUsageService.get_usage_detail(usage_id, div_b.id)
    assert not_found_exc.value.http_status == 404

    CnUsageService.submit_usage(usage_id, maker.id, div_a.id)
    with pytest.raises(ApiError) as self_exc:
        CnUsageService.approve_usage(usage_id, maker.id, div_a.id)
    assert self_exc.value.code == "CN_SELF_APPROVAL"
    assert self_exc.value.http_status == 403

    CnUsageService.approve_usage(usage_id, checker.id, div_a.id)
    with pytest.raises(ApiError) as edit_exc:
        CnUsageService.update_usage(
            usage_id, div_a.id, {"catatan": "Edit setelah approved"}, maker.id
        )
    assert edit_exc.value.code == "CN_USAGE_NOT_EDITABLE"
    assert edit_exc.value.http_status == 409


def test_br4_parser_and_idempotent_import(usage_env):
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    fixtures = _ensure_fixtures()

    parsed_8 = parse_br4_excel(fixtures["br4_8"].read_bytes(), fixtures["br4_8"].name)
    assert parsed_8["file_type"] == "CN_BR4"
    assert parsed_8["tgl_dokumen"] == "2026-05-18"
    cn_entries_8 = [e for e in parsed_8["entries"] if e["is_cn"]]
    inv_entries_8 = [e for e in parsed_8["entries"] if e["row_status"] == "INVOICE"]
    ign_entries_8 = [e for e in parsed_8["entries"] if e["row_status"] == "IGNORED"]
    assert len(cn_entries_8) == 2
    assert len(inv_entries_8) == 1
    assert len(ign_entries_8) == 2
    assert cn_entries_8[0]["total"] == -500000.0

    parsed_14 = parse_br4_excel(fixtures["br4_14"].read_bytes(), fixtures["br4_14"].name)
    assert parsed_14["file_type"] == "CN_BR4"
    cn_entries_14 = [e for e in parsed_14["entries"] if e["is_cn"]]
    assert len(cn_entries_14) == 1
    assert cn_entries_14[0]["total"] == -300000.0
    assert cn_entries_14[0]["row_status"] == "CN"

    # #N/A in a mapped column of a CN row -> ERROR
    wb_err = openpyxl.Workbook()
    ws_err = wb_err.active
    ws_err.append(["BR", "Account", "Account Name", "Document Number", "Reference", "Document Header Text", "Text", "Total"])
    ws_err.append(["BR4", "210001", "Demo", "DOC-ERR", "CN000000-000001", "Hdr", "Txt", "#N/A"])
    err_buf = io.BytesIO()
    wb_err.save(err_buf)
    parsed_err = parse_br4_excel(err_buf.getvalue(), "err.xlsx")
    assert parsed_err["entries"][0]["row_status"] == "ERROR"

    with pytest.raises(ValueError) as bad_exc:
        parse_br4_excel(fixtures["master"].read_bytes(), fixtures["master"].name)
    assert (
        str(bad_exc.value)
        == "File ini tidak memuat nomor CN. Format BR4 tidak dikenali."
    )

    batch = create_staging_batch(
        division_id=div_a.id,
        user_id=maker.id,
        filename=fixtures["br4_8"].name,
        file_bytes=fixtures["br4_8"].read_bytes(),
        forced_file_type="CN_BR4",
    )
    assert batch.file_type == "CN_BR4"
    assert batch.valid_rows == 1
    assert batch.warning_rows == 1
    assert batch.error_rows == 0

    post_res = post_staging_batch(batch.id, maker.id)
    assert post_res["created_usages"] == 1
    assert CnUsage.query.filter_by(import_batch_id=batch.id).count() == 1

    # Posting twice must not create a second usage document
    with pytest.raises(ValueError):
        post_staging_batch(batch.id, maker.id)
    assert CnUsage.query.filter_by(import_batch_id=batch.id).count() == 1


def test_http_endpoints_auth_and_cn_pemakaian(usage_env):
    app = usage_env["app"]
    div_a = usage_env["div_a"]
    maker = usage_env["maker"]
    checker = usage_env["checker"]
    cn1 = usage_env["cn1"]
    client = app.test_client()

    unauth = client.get("/api/cn-terpakai")
    assert unauth.status_code == 401
    assert "error" in unauth.get_json()

    maker_token = create_access_token(maker, div_a.id)
    checker_token = create_access_token(checker, div_a.id)

    create_resp = client.post(
        "/api/cn-terpakai",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
        json={
            "tgl_bayar": "2026-05-20",
            "items": [{"no_do": "0000000001", "nilai": "250000.00"}],
            "cn_ids": [str(cn1)],
        },
    )
    assert create_resp.status_code == 201
    usage_id = create_resp.get_json()["data"]["id"]

    client.post(
        f"/api/cn-terpakai/{usage_id}/submit",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    client.post(
        f"/api/cn-terpakai/{usage_id}/approve",
        headers={
            "Authorization": f"Bearer {checker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )

    list_resp = client.get(
        "/api/cn-terpakai",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert list_resp.status_code == 200
    body = list_resp.get_json()
    assert "data" in body and "meta" in body
    assert any(row["id"] == usage_id for row in body["data"])

    cn_resp = client.get(
        f"/api/cn/{cn1}",
        headers={
            "Authorization": f"Bearer {maker_token}",
            "X-Division-Id": str(div_a.id),
        },
    )
    assert cn_resp.status_code == 200
    cn_data = cn_resp.get_json()["data"]
    assert cn_data["status_pembayaran"] == "SEBAGIAN"
    assert any(p["usage_id"] == usage_id for p in cn_data["pemakaian"])
