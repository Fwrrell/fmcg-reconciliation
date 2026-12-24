import io
import uuid
from datetime import date, datetime
from decimal import Decimal

import openpyxl
import pytest

from app import create_app, db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimNoAlias
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.import_model import ImportBatch, ImportRow
from app.models.user import AppUser, Division, UserDivision
from app.services.auth_service import create_access_token
from app.services.credit_note_service import CreditNoteService
from app.services.import_engine import normalize_file_type
from app.services.importers.dcv_payment_importer import parse_dcv_payment_excel
from app.services.password_service import hash_password
from app.utils.money import normalize_promo_code
from app.utils.normalizer import normalize_cn_no

DCV_HEADERS_14 = [
    "Document No",
    "Date",
    "Vendor",
    "CN Number",
    "Transfer Account",
    "Amount Paid",
    "DCV Number",
    "DCV Date",
    "Remark",
    "Amount",
    "Paid",
    "Adjustment",
    "Adj Account",
    "Remark",
]


def _build_dcv_xlsx(
    rows_data: list[list[object]],
    *,
    headers: list[str] | None = None,
    preamble_rows: list[list[object]] | None = None,
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DCV Payment"

    for pre in preamble_rows or []:
        ws.append(pre)
    ws.append(headers or DCV_HEADERS_14)
    for row in rows_data:
        ws.append(row)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def dcv_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div_ffi = Division(
            code=f"FFI_{suffix}",
            label=f"FFI Test {suffix}",
            principal="FFI",
            sort_order=95,
            is_active=True,
        )
        div_kino = Division(
            code=f"KINO_{suffix}",
            label=f"KINO Test {suffix}",
            principal="KINO",
            sort_order=96,
            is_active=True,
        )
        db.session.add_all([div_ffi, div_kino])
        db.session.flush()

        staff = AppUser(
            username=f"dcv_staff_{suffix}",
            email=f"dcv_staff_{suffix}@demo.local",
            full_name="DCV Staff",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_ffi.id,
        )
        checker = AppUser(
            username=f"dcv_checker_{suffix}",
            email=f"dcv_checker_{suffix}@demo.local",
            full_name="DCV Checker",
            status="ACTIVE",
            is_admin=True,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_ffi.id,
        )
        db.session.add_all([staff, checker])
        db.session.flush()

        db.session.add_all(
            [
                UserDivision(user_id=staff.id, division_id=div_ffi.id, role="STAFF"),
                UserDivision(user_id=staff.id, division_id=div_kino.id, role="STAFF"),
                UserDivision(user_id=checker.id, division_id=div_ffi.id, role="ADMIN"),
                UserDivision(user_id=checker.id, division_id=div_kino.id, role="ADMIN"),
            ]
        )

        clm_ffi_1 = Claim(
            division_id=div_ffi.id,
            no_claim=f"DCV-FFI-{suffix}-01",
            no_claim_norm=normalize_promo_code(f"DCV-FFI-{suffix}-01"),
            tgl_claim=date(2026, 9, 10),
            total_claim=Decimal("1250000.50"),
            dpp=Decimal("1250000.50"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=staff.id,
        )
        clm_ffi_2 = Claim(
            division_id=div_ffi.id,
            no_claim=f"DCV-FFI-{suffix}-02",
            no_claim_norm=normalize_promo_code(f"DCV-FFI-{suffix}-02"),
            tgl_claim=date(2026, 9, 12),
            total_claim=Decimal("2500000.75"),
            dpp=Decimal("2500000.75"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=staff.id,
        )
        clm_ffi_3 = Claim(
            division_id=div_ffi.id,
            no_claim=f"DCV-FFI-{suffix}-03",
            no_claim_norm=normalize_promo_code(f"DCV-FFI-{suffix}-03"),
            tgl_claim=date(2026, 9, 15),
            total_claim=Decimal("600000.00"),
            dpp=Decimal("600000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=staff.id,
        )
        clm_ffi_draft = Claim(
            division_id=div_ffi.id,
            no_claim=f"DCV-FFI-{suffix}-DRAFT",
            no_claim_norm=normalize_promo_code(f"DCV-FFI-{suffix}-DRAFT"),
            tgl_claim=date(2026, 9, 16),
            total_claim=Decimal("100000.00"),
            dpp=Decimal("100000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="DRAFT",
            sumber="MANUAL",
            created_by=staff.id,
        )
        clm_kino_1 = Claim(
            division_id=div_kino.id,
            no_claim=f"DCV-KINO-{suffix}-01",
            no_claim_norm=normalize_promo_code(f"DCV-KINO-{suffix}-01"),
            tgl_claim=date(2026, 9, 20),
            total_claim=Decimal("900000.00"),
            dpp=Decimal("900000.00"),
            ppn_amount=Decimal("0.00"),
            pph_amount=Decimal("0.00"),
            status="APPROVED",
            sumber="MANUAL",
            created_by=staff.id,
        )
        db.session.add_all([clm_ffi_1, clm_ffi_2, clm_ffi_3, clm_ffi_draft, clm_kino_1])
        db.session.flush()

        clm_kino_alias = ClaimNoAlias(
            claim_id=clm_kino_1.id,
            division_id=div_kino.id,
            source="DMS_CLAIM",
            code=f"DMS-{suffix}-99",
            code_norm=normalize_promo_code(f"DMS-{suffix}-99"),
        )
        db.session.add(clm_kino_alias)
        db.session.commit()

        token_ffi = create_access_token(staff, div_ffi.id)
        headers_ffi = {
            "Authorization": f"Bearer {token_ffi}",
            "X-Division-Id": str(div_ffi.id),
        }
        token_kino = create_access_token(staff, div_kino.id)
        headers_kino = {
            "Authorization": f"Bearer {token_kino}",
            "X-Division-Id": str(div_kino.id),
        }

        yield {
            "app": app,
            "client": app.test_client(),
            "div_ffi": div_ffi,
            "div_kino": div_kino,
            "staff": staff,
            "checker": checker,
            "clm_ffi_1": clm_ffi_1,
            "clm_ffi_2": clm_ffi_2,
            "clm_ffi_3": clm_ffi_3,
            "clm_ffi_draft": clm_ffi_draft,
            "clm_kino_1": clm_kino_1,
            "headers_ffi": headers_ffi,
            "headers_kino": headers_kino,
            "suffix": suffix,
        }

        db.session.rollback()
        div_ids = [div_ffi.id, div_kino.id]
        cn_ids = [
            r.id
            for r in CreditNote.query.filter(CreditNote.division_id.in_(div_ids)).all()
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

        batch_ids = [
            b.id
            for b in ImportBatch.query.filter(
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

        PromoAudit.query.filter(PromoAudit.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        ClaimNoAlias.query.filter(ClaimNoAlias.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        Claim.query.filter(Claim.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        UserDivision.query.filter(UserDivision.division_id.in_(div_ids)).delete(
            synchronize_session=False
        )
        AppUser.query.filter(AppUser.id.in_([staff.id, checker.id])).delete(
            synchronize_session=False
        )
        Division.query.filter(Division.id.in_(div_ids)).delete(
            synchronize_session=False
        )
        db.session.commit()


def test_parse_dcv_payment_ffi_1_to_n_repeated_and_forward_fill_and_formats():
    assert normalize_file_type("PEMBAYARAN_DCV") == "PEMBAYARAN_DCV"
    assert normalize_file_type("dcv_payment") == "PEMBAYARAN_DCV"
    assert normalize_file_type("nd_pembayaran_dcv") == "PEMBAYARAN_DCV"

    xlsx = _build_dcv_xlsx(
        preamble_rows=[
            ["LAPORAN PEMBAYARAN KLAIM"],
            ["Periode Oktober 2026"],
            [],
        ],
        rows_data=[
            # Row before any Document No -> keeps no_cn="" -> ERROR
            [
                None,
                "2026-10-01",
                "PT FFI",
                None,
                None,
                "100,000",
                "DCV-ORPHAN",
                "2026-09-01",
                "Header orphan",
                "100,000",
                "100,000",
                "-",
                None,
                "Line orphan",
            ],
            # Empty row (should be skipped)
            [None] * 14,
            # Group 1 (repeated header rows + mixed money/date formats)
            [
                "TF-FFI-001",
                "15/10/2026",
                "FRISIAN FLAG",
                "TF-FFI-001",
                "BCA 123-456-7890",
                "Rp 3,750,001.25",
                "DCV-001",
                "10/09/2026",
                "Header note 1",
                "1,250,000.50",
                "1,250,000.50",
                "-",
                None,
                "Line note A",
            ],
            [
                "TF-FFI-001",
                "15-10-2026",
                "FRISIAN FLAG",
                None,
                "BCA 123-456-7890",
                "Rp 3,750,001.25",
                "DCV-002",
                "12-09-2026",
                "Header note ignored",
                "2.500.000,75",
                "2.500.000,75",
                "(50,000)",
                "ADJ-01",
                "Line note B",
            ],
            # Group 2 (forward-fill blank Document No on subsequent row)
            [
                "TF-FFI-002",
                "20 Oct 2026",
                "FRISIAN FLAG",
                None,
                "MANDIRI 998877",
                "IDR 500.000,00",
                "DCV-003",
                datetime(2026, 9, 18),
                "Header group 2",
                300000,
                300000,
                "-",
                None,
                "Forward head note",
            ],
            [
                None,
                None,
                None,
                None,
                None,
                None,
                "DCV-004",
                "19-Sep-2026",
                None,
                200000,
                200000,
                "-",
                None,
                "Forward child note",
            ],
            # Footer rows (should be skipped)
            [
                "Grand Total",
                None,
                None,
                None,
                None,
                4250001.25,
                None,
                None,
                None,
                None,
                4250001.25,
            ],
            ["Subtotal", None, None, None, None, 500000],
        ],
    )

    parsed = parse_dcv_payment_excel(xlsx, "pembayaran_claims.xlsx", default_jenis="TF")
    assert parsed["file_type"] == "PEMBAYARAN_DCV"
    assert parsed["summary"]["total_rows"] == 5
    assert parsed["summary"]["parsed_rows"] == 4
    assert parsed["summary"]["error_rows"] == 1
    assert parsed["summary"]["total_groups"] == 2
    assert parsed["summary"]["skipped_footer_rows"] == 2

    e_orphan, e1, e2, e3, e4 = parsed["entries"]
    assert e_orphan["no_cn"] == ""
    assert e_orphan["row_status"] == "ERROR"

    # Group 1 checks
    assert e1["no_cn"] == "TF-FFI-001"
    assert e1["tgl_cn"] == "2026-10-15"
    assert e1["jenis"] == "TF"
    assert e1["transfer_account"] == "BCA 123-456-7890"
    assert e1["nominal_klaim"] == 1250000.50
    assert e1["header_remark"] == "Header note 1"
    assert e1["line_remark"] == "Line note A"
    assert e1["total_cn"] == 3750001.25
    assert e1["sum_paid"] == 3750001.25
    assert e1["group_size"] == 2

    assert e2["nominal_klaim"] == 2500000.75
    assert e2["adjustment"] == -50000.0
    assert e2["adj_account"] == "ADJ-01"
    assert e2["line_remark"] == "Line note B"
    assert e2["group_size"] == 2

    # Group 2 forward-fill checks
    assert e3["tgl_cn"] == "2026-10-20"
    assert e4["no_cn"] == "TF-FFI-002"
    assert e4["tgl_cn"] == "2026-10-20"
    assert e4["transfer_account"] == "MANDIRI 998877"
    assert e4["nominal_klaim"] == 200000.0
    assert e4["total_cn"] == 500000.0
    assert e4["sum_paid"] == 500000.0
    assert e4["group_size"] == 2
    assert e4["line_remark"] == "Forward child note"


def test_parse_dcv_payment_excel_errors_and_single_row_fallback():
    xlsx = _build_dcv_xlsx(
        headers=[
            "Document No",
            "Date",
            "Vendor",
            "CN Number",
            "Transfer Account",
            "Amount Paid",
            "DCV Number",
            "DCV Date",
            "Amount",
            "Paid",
            "Adjustment",
            "Adj Account",
            "Remark",
        ],
        rows_data=[
            # 1-row group where Paid is "-" -> falls back to Amount Paid
            [
                "CN-KINO-100",
                "10.10.2026",
                "KINO",
                "CN-ALIAS-100",
                None,
                "900.000,00",
                "DCV-K1",
                "01.10.2026",
                "900.000,00",
                "-",
                "-",
                None,
                "Single remark only",
            ],
            # Excel error cell -> ERROR
            [
                "CN-ERR-101",
                "2026-10-10",
                "KINO",
                None,
                None,
                500000,
                "DCV-ERR",
                "2026-10-01",
                500000,
                "#N/A",
                "-",
                None,
                "Bad paid",
            ],
        ],
    )

    parsed = parse_dcv_payment_excel(
        xlsx, "draft_kino_october.xlsx", default_jenis="CN"
    )
    assert parsed["summary"]["total_rows"] == 2
    assert parsed["summary"]["parsed_rows"] == 1
    assert parsed["summary"]["error_rows"] == 1

    ok_row, err_row = parsed["entries"]
    assert ok_row["jenis"] == "CN"
    assert ok_row["tgl_cn"] == "2026-10-10"
    assert ok_row["nominal_klaim"] == 900000.0
    assert ok_row["total_cn"] == 900000.0
    assert ok_row["header_remark"] is None
    assert ok_row["line_remark"] == "Single remark only"
    assert err_row["row_status"] == "ERROR"


def test_dcv_ffi_1_to_n_upload_post_and_transfer_account_exposure(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm2 = dcv_env["clm_ffi_2"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    doc_no = f"TF-FFI-{suffix}-01"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            [
                doc_no,
                "2026-10-15",
                "FRISIAN FLAG",
                doc_no,
                "BCA 001-998877",
                "3,750,001.25",
                clm1.no_claim,
                "2026-09-10",
                "Batch Transfer Okt",
                "1,250,000.50",
                "1,250,000.50",
                "-",
                None,
                "Pembayaran klaim 1",
            ],
            [
                None,
                None,
                None,
                None,
                None,
                None,
                clm2.no_claim,
                "2026-09-12",
                None,
                "2.500.000,75",
                "2.500.000,75",
                "-",
                None,
                "Pembayaran klaim 2",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "pembayaran_ffi_okt.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201, up_resp.get_json()
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows_resp = client.get(f"/api/imports/{batch_id}/rows", headers=headers)
    assert rows_resp.status_code == 200
    rows = rows_resp.get_json()["data"]
    assert len(rows) == 2
    assert all(r["validation_status"] == "VALID" for r in rows)
    assert rows[0]["resolved_claim_id"] == str(clm1.id)
    assert rows[1]["resolved_claim_id"] == str(clm2.id)

    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["created_cns"] == 1
    assert post_data["created_alokasi"] == 2
    assert post_data["skipped_cns"] == 0

    cn = CreditNote.query.filter_by(
        division_id=div_ffi.id, no_cn_norm=normalize_cn_no(doc_no)
    ).one()
    assert cn.jenis == "TF"
    assert cn.transfer_account == "BCA 001-998877"
    assert cn.status == "SUBMITTED"
    assert cn.sumber == "IMPORT"
    assert cn.total_cn == Decimal("3750001.25")
    assert len(cn.alokasi) == 2

    al_by_claim = {al.claim_id: al for al in cn.alokasi}
    assert al_by_claim[clm1.id].nominal == Decimal("1250000.50")
    assert al_by_claim[clm1.id].is_primary is True
    assert al_by_claim[clm1.id].catatan == "Pembayaran klaim 1"
    assert al_by_claim[clm2.id].nominal == Decimal("2500000.75")
    assert al_by_claim[clm2.id].is_primary is False
    assert al_by_claim[clm2.id].catatan == "Pembayaran klaim 2"

    # Verify transfer_account exposed in list, detail, search, and koreksi
    list_res, _ = CreditNoteService.list_credit_notes(div_ffi.id)
    assert any(
        item["id"] == str(cn.id) and item["transfer_account"] == "BCA 001-998877"
        for item in list_res
    )
    detail_res = CreditNoteService.get_credit_note_detail(cn.id, div_ffi.id)
    assert detail_res["transfer_account"] == "BCA 001-998877"

    kor = CreditNoteService.create_koreksi(cn.id, div_ffi.id, {}, dcv_env["checker"].id)
    assert kor["transfer_account"] == "BCA 001-998877"


def test_dcv_kino_1_to_1_creates_cn_and_principal_alias(dcv_env):
    client = dcv_env["client"]
    div_kino = dcv_env["div_kino"]
    clm_kino = dcv_env["clm_kino_1"]
    headers = dcv_env["headers_kino"]
    suffix = dcv_env["suffix"]

    doc_no = f"DOC-KINO-{suffix}"
    cn_alias = f"CN-PRINCIPAL-{suffix}"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            [
                doc_no,
                "25-10-2026",
                "KINO INDONESIA",
                cn_alias,
                None,
                "850,000.00",
                f"DMS-{suffix}-99",  # matches via ClaimNoAlias
                "2026-09-20",
                None,
                "900,000.00",
                "-",  # 1-row fallback to Amount Paid
                "-50,000.00",
                "ADJ-PROMO",
                "Potongan administrasi",
            ]
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_kino.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "CN",
            "file": (io.BytesIO(xlsx), "kino_payment_oct.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201, up_resp.get_json()
    batch_id = up_resp.get_json()["data"]["batch_id"]

    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    assert post_resp.get_json()["data"]["created_cns"] == 1

    cn = CreditNote.query.filter_by(
        division_id=div_kino.id, no_cn_norm=normalize_cn_no(doc_no)
    ).one()
    assert cn.jenis == "CN"
    assert cn.transfer_account is None
    assert cn.total_cn == Decimal("850000.00")
    assert len(cn.alokasi) == 1
    assert cn.alokasi[0].claim_id == clm_kino.id
    assert cn.alokasi[0].selisih == Decimal("-50000.00")

    alias = CnNoAlias.query.filter_by(credit_note_id=cn.id).one()
    assert alias.source == "PRINCIPAL_DMS"
    assert alias.code == cn_alias
    assert alias.code_norm == normalize_cn_no(cn_alias)


def test_dcv_unmatched_claim_warning_then_patch_and_duplicate_skip(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm3 = dcv_env["clm_ffi_3"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    # Seed an existing CN to test duplicate skip
    existing_no = f"TF-EXIST-{suffix}"
    existing_cn = CreditNote(
        division_id=div_ffi.id,
        no_cn=existing_no,
        no_cn_norm=normalize_cn_no(existing_no),
        tgl_cn=date(2026, 10, 1),
        jenis="TF",
        transfer_account="BCA OLD",
        total_cn=Decimal("1250000.50"),
        total_net=Decimal("1250000.50"),
        status="APPROVED",
        sumber="MANUAL",
        created_by=dcv_env["staff"].id,
    )
    db.session.add(existing_cn)
    db.session.commit()

    new_no = f"TF-PATCH-{suffix}"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            # Duplicate existing CN
            [
                existing_no,
                "2026-10-10",
                "FFI",
                None,
                "BCA NEW",
                1250000.50,
                clm1.no_claim,
                "2026-09-10",
                None,
                1250000.50,
                1250000.50,
                "-",
                None,
                "Dup note",
            ],
            # Unmatched claim
            [
                new_no,
                "2026-10-12",
                "FFI",
                None,
                "BCA PATCH",
                600000,
                "DCV-UNKNOWN-999",
                "2026-09-15",
                None,
                600000,
                600000,
                "-",
                None,
                "Matched manually",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "ffi_patch_dup.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()[
        "data"
    ]
    dup_row = next(r for r in rows if r["parsed_data"]["no_cn"] == existing_no)
    unmatched_row = next(r for r in rows if r["parsed_data"]["no_cn"] == new_no)

    assert dup_row["validation_status"] == "WARNING"
    assert dup_row["parsed_data"]["already_exists"] is True
    assert unmatched_row["validation_status"] == "WARNING"
    assert unmatched_row["resolved_claim_id"] is None

    # Posting fails while unmatched_row has no resolved_claim_id
    fail_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert fail_resp.status_code == 422
    assert fail_resp.get_json()["error"]["code"] == "DCV_CLAIM_UNRESOLVED"

    # Manually resolve claim via PATCH
    patch_resp = client.patch(
        f"/api/imports/{batch_id}/rows/{unmatched_row['id']}",
        headers=headers,
        json={"resolved_claim_id": str(clm3.id)},
    )
    assert patch_resp.status_code == 200
    patch_data = patch_resp.get_json()["data"]
    assert patch_data["resolved_claim_id"] == str(clm3.id)
    assert patch_data["validation_status"] == "VALID"

    # Post succeeds: skips duplicate, creates new CN
    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["skipped_cns"] == 1
    assert post_data["created_cns"] == 1
    assert post_data["created_alokasi"] == 1

    db.session.refresh(existing_cn)
    assert existing_cn.transfer_account == "BCA OLD"  # untouched

    created_cn = CreditNote.query.filter_by(
        division_id=div_ffi.id, no_cn_norm=normalize_cn_no(new_no)
    ).one()
    assert created_cn.transfer_account == "BCA PATCH"
    assert created_cn.alokasi[0].claim_id == clm3.id


def test_dcv_amount_mismatch_guard_and_use_sum_alokasi_override(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm3 = dcv_env["clm_ffi_3"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    doc_no = f"TF-MISMATCH-{suffix}"
    # Amount Paid = 2,000,000 vs SUM(Paid) = 1,250,000.50 + 600,000 = 1,850,000.50
    xlsx = _build_dcv_xlsx(
        rows_data=[
            [
                doc_no,
                "2026-10-18",
                "FFI",
                None,
                "BCA 777",
                2000000,
                clm1.no_claim,
                "2026-09-10",
                None,
                1250000.50,
                1250000.50,
                "-",
                None,
                "Line 1",
            ],
            [
                None,
                None,
                None,
                None,
                None,
                None,
                clm3.no_claim,
                "2026-09-15",
                None,
                600000,
                600000,
                "-",
                None,
                "Line 2",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "ffi_mismatch.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()[
        "data"
    ]
    assert all(r["validation_status"] == "WARNING" for r in rows)

    # Blocked by default
    blocked_resp = client.post(
        f"/api/imports/{batch_id}/post", headers=headers, json={}
    )
    assert blocked_resp.status_code == 422
    assert blocked_resp.get_json()["error"]["code"] == "DCV_AMOUNT_MISMATCH"

    # Succeeds with use_sum_alokasi=True
    ok_resp = client.post(
        f"/api/imports/{batch_id}/post",
        headers=headers,
        json={"use_sum_alokasi": True},
    )
    assert ok_resp.status_code == 200, ok_resp.get_json()
    assert ok_resp.get_json()["data"]["created_cns"] == 1

    cn = CreditNote.query.filter_by(
        division_id=div_ffi.id, no_cn_norm=normalize_cn_no(doc_no)
    ).one()
    assert cn.total_cn == Decimal("1850000.50")
    assert cn.total_net == Decimal("1850000.50")


def test_parse_dcv_parser_edge_cases():
    # A.6.1 negative Paid on 1-row group does NOT fall back to Amount Paid
    # A.6.2 "DCV No" header accepted
    # A.6.3 "Total Energies" vendor NOT dropped as footer when no_cn and no_claim present
    # A.6.4 trailing timestamps on DD/MM/YYYY
    # A.6.5 leading '-' before currency prefix ('-Rp 50,000', '- IDR 50.000')
    xlsx = _build_dcv_xlsx(
        headers=[
            "Document No",
            "Date",
            "Vendor",
            "CN Number",
            "Transfer Account",
            "Amount Paid",
            "DCV No",
            "DCV Date",
            "Amount",
            "Paid",
            "Adjustment",
            "Adj Account",
            "Remark",
        ],
        rows_data=[
            [
                "CN-TE-001",
                "15/10/2026 00:00:00",
                "Total Energies",
                None,
                None,
                "500,000",
                "DCV-TE-01",
                "10/10/2026 00:00:00",
                "550,000",
                "500,000",
                "-Rp 50,000",
                "ADJ-TE",
                "Valid row with Total vendor",
            ],
            [
                "CN-NEG-002",
                "16/10/2026 08:30:00",
                "Vendor Neg",
                None,
                None,
                "500,000",
                "DCV-NEG-01",
                "10/10/2026",
                "500,000",
                "- IDR 50.000",
                "-",
                None,
                "Negative paid should fail",
            ],
        ],
    )

    parsed = parse_dcv_payment_excel(xlsx, "office_cn.xlsx", default_jenis="CN")
    assert parsed["summary"]["skipped_footer_rows"] == 0
    assert parsed["summary"]["total_rows"] == 2
    assert parsed["summary"]["parsed_rows"] == 1
    assert parsed["summary"]["error_rows"] == 1

    ok_row, neg_row = parsed["entries"]
    assert ok_row["jenis"] == "CN"
    assert ok_row["vendor"] == "Total Energies"
    assert ok_row["tgl_cn"] == "2026-10-15"
    assert ok_row["dcv_date"] == "2026-10-10"
    assert ok_row["nominal_klaim"] == 500000.0
    assert ok_row["adjustment"] == -50000.0
    assert ok_row["has_explicit_amount_paid"] is True
    assert ok_row["row_status"] == "OK"

    assert neg_row["nominal_klaim"] == -50000.0
    assert neg_row["row_status"] == "ERROR"


def test_dcv_group_with_error_blocks_partial_post_and_patch_fixes_error(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm3 = dcv_env["clm_ffi_3"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    doc_no = f"TF-ERRGRP-{suffix}"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            [
                doc_no,
                "2026-10-20",
                "FFI",
                None,
                "BCA 888",
                1850000.50,
                clm1.no_claim,
                "2026-09-10",
                None,
                1250000.50,
                1250000.50,
                "-",
                None,
                "Row valid",
            ],
            [
                doc_no,
                "2026-10-20",
                "FFI",
                None,
                "BCA 888",
                1850000.50,
                clm3.no_claim,
                "2026-09-15",
                None,
                600000,
                "#N/A",
                "-",
                None,
                "Row error NA",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "ffi_err_group.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()[
        "data"
    ]
    ok_row, err_row = rows[0], rows[1]
    assert err_row["validation_status"] == "ERROR"
    assert "nominal_klaim" in err_row["parsed_data"]["excel_error_fields"]
    assert ok_row["validation_status"] == "WARNING"
    assert (
        "Terdapat baris ERROR pada Document No yang sama"
        in ok_row["validation_message"]
    )

    # Posting must fail with DCV_GROUP_HAS_ERROR (no partial CN created)
    fail_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert fail_resp.status_code == 422
    assert fail_resp.get_json()["error"]["code"] == "DCV_GROUP_HAS_ERROR"
    assert (
        CreditNote.query.filter_by(
            division_id=div_ffi.id, no_cn_norm=normalize_cn_no(doc_no)
        ).first()
        is None
    )

    # Patching non-numeric total_cn does not raise 500
    bad_tot_resp = client.patch(
        f"/api/imports/{batch_id}/rows/{ok_row['id']}",
        headers=headers,
        json={"parsed_data": {"total_cn": "not-a-number"}},
    )
    assert bad_tot_resp.status_code == 200

    # Restore total_cn and fix ERROR row via PATCH parsed_data
    client.patch(
        f"/api/imports/{batch_id}/rows/{ok_row['id']}",
        headers=headers,
        json={"parsed_data": {"total_cn": 1850000.50}},
    )
    patch_err = client.patch(
        f"/api/imports/{batch_id}/rows/{err_row['id']}",
        headers=headers,
        json={"parsed_data": {"nominal_klaim": 600000}},
    )
    assert patch_err.status_code == 200
    assert patch_err.get_json()["data"]["validation_status"] == "VALID"

    rows_after = client.get(
        f"/api/imports/{batch_id}/rows", headers=headers
    ).get_json()["data"]
    assert all(r["validation_status"] == "VALID" for r in rows_after)

    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["created_cns"] == 1
    assert post_data["created_alokasi"] == 2
    assert post_data["created_jenis"] == ["TF"]


def test_dcv_omitted_amount_paid_dynamic_total_cn_on_ignore(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm3 = dcv_env["clm_ffi_3"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    doc_no = f"TF-NOAMT-{suffix}"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            [
                doc_no,
                "2026-10-21",
                "FFI",
                None,
                "BCA 900",
                None,  # Omitted Amount Paid
                clm1.no_claim,
                "2026-09-10",
                None,
                1250000.50,
                1250000.50,
                "-",
                None,
                "Keep row",
            ],
            [
                doc_no,
                "2026-10-21",
                "FFI",
                None,
                "BCA 900",
                None,
                clm3.no_claim,
                "2026-09-15",
                None,
                600000,
                600000,
                "-",
                None,
                "Ignore row",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "ffi_no_amt_paid.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()[
        "data"
    ]
    assert rows[0]["parsed_data"]["has_explicit_amount_paid"] is False
    assert rows[0]["parsed_data"]["total_cn"] == 1850000.50

    # Ignore row 2 -> row 1 total_cn must dynamically drop to 1250000.50 with NO mismatch warning
    ign_resp = client.patch(
        f"/api/imports/{batch_id}/rows/{rows[1]['id']}",
        headers=headers,
        json={"is_ignored": True},
    )
    assert ign_resp.status_code == 200
    assert ign_resp.get_json()["data"]["validation_status"] == "IGNORED"

    rows_after = client.get(
        f"/api/imports/{batch_id}/rows", headers=headers
    ).get_json()["data"]
    assert rows_after[0]["parsed_data"]["total_cn"] == 1250000.50
    assert rows_after[0]["validation_status"] == "VALID"

    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    cn = CreditNote.query.filter_by(
        division_id=div_ffi.id, no_cn_norm=normalize_cn_no(doc_no)
    ).one()
    assert cn.total_cn == Decimal("1250000.50")


def test_dcv_duplicate_cn_no_alias_skipped_and_fr66_over_claim_flow(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm3 = dcv_env["clm_ffi_3"]  # total_claim = 600,000
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    # Seed existing CN with a CnNoAlias
    base_cn = CreditNote(
        division_id=div_ffi.id,
        no_cn=f"CN-BASE-{suffix}",
        no_cn_norm=normalize_cn_no(f"CN-BASE-{suffix}"),
        tgl_cn=date(2026, 10, 1),
        jenis="CN",
        total_cn=Decimal("100000.00"),
        total_net=Decimal("100000.00"),
        status="APPROVED",
        sumber="MANUAL",
        created_by=dcv_env["staff"].id,
    )
    db.session.add(base_cn)
    db.session.flush()
    alias_code = f"ALIAS-DUP-{suffix}"
    db.session.add(
        CnNoAlias(
            credit_note_id=base_cn.id,
            division_id=div_ffi.id,
            source="GL_BR4",
            code=alias_code,
            code_norm=normalize_cn_no(alias_code),
        )
    )
    db.session.commit()

    over_doc = f"TF-OVER-{suffix}"
    xlsx = _build_dcv_xlsx(
        rows_data=[
            # Matches existing CnNoAlias -> already_exists=True (WARNING), skipped on post
            [
                alias_code,
                "2026-10-22",
                "FFI",
                None,
                "BCA 111",
                100000,
                clm3.no_claim,
                "2026-09-15",
                None,
                100000,
                100000,
                "-",
                None,
                "Duplicate via alias",
            ],
            # Exceeds clm3.total_claim (600,000) -> 700,000 triggers FR-66 warning
            [
                over_doc,
                "2026-10-22",
                "FFI",
                alias_code,  # also matches existing alias; must not duplicate insert
                "BCA 222",
                700000,
                clm3.no_claim,
                "2026-09-15",
                None,
                700000,
                700000,
                "-",
                None,
                "Over claim amount",
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div_ffi.id),
            "file_type": "PEMBAYARAN_DCV",
            "jenis_pembayaran": "TF",
            "file": (io.BytesIO(xlsx), "ffi_alias_fr66.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201
    batch_id = up_resp.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()[
        "data"
    ]
    dup_row, over_row = rows[0], rows[1]
    assert dup_row["parsed_data"]["already_exists"] is True
    assert dup_row["validation_status"] == "WARNING"
    assert over_row["validation_status"] == "WARNING"
    assert "melebihi plafon klaim" in over_row["validation_message"]

    # Post blocked without confirm_over_claim=True
    blocked = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert blocked.status_code == 422
    blocked_err = blocked.get_json()["error"]
    assert blocked_err["code"] == "CLAIM_ALLOCATION_WARNING_CONFIRM_REQUIRED"
    assert len(blocked_err["details"]["warnings"]) == 1

    # Confirm over-claim succeeds, skips alias duplicate, and records audit
    confirmed = client.post(
        f"/api/imports/{batch_id}/post",
        headers=headers,
        json={"confirm_over_claim": True},
    )
    assert confirmed.status_code == 200, confirmed.get_json()
    c_data = confirmed.get_json()["data"]
    assert c_data["skipped_cns"] == 1
    assert c_data["created_cns"] == 1
    assert c_data["created_jenis"] == ["TF"]

    over_cn = CreditNote.query.filter_by(
        division_id=div_ffi.id, no_cn_norm=normalize_cn_no(over_doc)
    ).one()
    fr66_audit = PromoAudit.query.filter_by(
        entity="credit_note",
        entity_id=over_cn.id,
        action="FR66_OVER_CLAIM_CONFIRMED",
    ).first()
    assert fr66_audit is not None


def test_cn_list_jenis_filter_and_export_xlsx(dcv_env):
    client = dcv_env["client"]
    div_ffi = dcv_env["div_ffi"]
    clm1 = dcv_env["clm_ffi_1"]
    clm3 = dcv_env["clm_ffi_3"]
    headers = dcv_env["headers_ffi"]
    suffix = dcv_env["suffix"]

    cn_only = CreditNote(
        division_id=div_ffi.id,
        no_cn=f"CN-FILT-{suffix}",
        no_cn_norm=normalize_cn_no(f"CN-FILT-{suffix}"),
        tgl_cn=date(2026, 10, 5),
        jenis="CN",
        total_cn=Decimal("600000.00"),
        total_net=Decimal("600000.00"),
        status="APPROVED",
        sumber="MANUAL",
        created_by=dcv_env["staff"].id,
    )
    tf_only = CreditNote(
        division_id=div_ffi.id,
        no_cn=f"TF-FILT-{suffix}",
        no_cn_norm=normalize_cn_no(f"TF-FILT-{suffix}"),
        tgl_cn=date(2026, 10, 6),
        jenis="TF",
        transfer_account="BCA 555-666",
        total_cn=Decimal("1250000.50"),
        total_net=Decimal("1250000.50"),
        status="SUBMITTED",
        sumber="IMPORT",
        created_by=dcv_env["staff"].id,
    )
    db.session.add_all([cn_only, tf_only])
    db.session.flush()
    db.session.add_all(
        [
            CnAlokasi(
                credit_note_id=cn_only.id,
                division_id=div_ffi.id,
                claim_id=clm3.id,
                nominal=Decimal("600000.00"),
                selisih=Decimal("0.00"),
                is_primary=True,
            ),
            CnAlokasi(
                credit_note_id=tf_only.id,
                division_id=div_ffi.id,
                claim_id=clm1.id,
                nominal=Decimal("1250000.50"),
                selisih=Decimal("0.00"),
                is_primary=True,
            ),
        ]
    )
    db.session.commit()

    resp_tf = client.get("/api/cn?jenis=TF", headers=headers)
    assert resp_tf.status_code == 200
    tf_items = resp_tf.get_json()["data"]
    assert len(tf_items) >= 1
    assert all(item["jenis"] == "TF" for item in tf_items)
    assert any(item["no_cn"] == tf_only.no_cn for item in tf_items)

    resp_cn = client.get("/api/cn?jenis=cn", headers=headers)
    assert resp_cn.status_code == 200
    cn_items = resp_cn.get_json()["data"]
    assert len(cn_items) >= 1
    assert all(item["jenis"] == "CN" for item in cn_items)
    assert any(item["no_cn"] == cn_only.no_cn for item in cn_items)

    resp_bad = client.get("/api/cn?jenis=INVALID", headers=headers)
    assert resp_bad.status_code == 422

    exp_resp = client.get("/api/cn/export.xlsx?jenis=TF", headers=headers)
    assert exp_resp.status_code == 200
    assert (
        exp_resp.mimetype
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    ws = wb.active
    excel_rows = list(ws.iter_rows(values_only=True))
    assert list(excel_rows[0]) == [
        "No Dokumen",
        "Tanggal",
        "Jenis",
        "No. Rekening",
        "Total",
        "Terpakai",
        "Sisa",
        "Klaim",
        "Selisih",
        "Status",
        "Status Pembayaran",
    ]
    data_rows = excel_rows[1:]
    assert len(data_rows) >= 1
    assert all(r[2] == "TF" for r in data_rows)
    tf_row = next(r for r in data_rows if r[0] == tf_only.no_cn)
    assert tf_row[3] == "BCA 555-666"
    assert tf_row[4] == pytest.approx(1250000.50)
    assert tf_row[5] == pytest.approx(0.0)
    assert tf_row[6] == pytest.approx(1250000.50)
    assert clm1.no_claim in tf_row[7]
    assert tf_row[8] == pytest.approx(0.0)
    assert tf_row[9] == "SUBMITTED"
