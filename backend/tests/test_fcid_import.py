import io
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import openpyxl
import pytest

from app import create_app, db
from app.models.audit import PromoAudit
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo
from app.models.user import AppUser, Division, UserDivision
from app.services.auth_service import create_access_token
from app.services.import_engine import (
    create_staging_batch,
    post_staging_batch,
    update_staging_row_item,
)
from app.services.importers.fcid_importer import parse_fcid_excel
from app.services.password_service import hash_password
from app.services.promo_service import PromoService


def _build_fcid_xlsx(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "FCID"
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_fcid_on_invoice_uses_promo_claim_amount_without_leak():
    xlsx = _build_fcid_xlsx(
        [
            "promotion_code",
            "promotion_desc",
            "promo_start_date",
            "promo_end_date",
            "promo_claim_amount",
            "promo_claim_balance",
            "promo_budget_hard",
            "promo_budget_soft",
        ],
        [
            [
                "FFI-OI-001",
                "Program On Invoice Oktober",
                "2026-10-01",
                "2026-10-31",
                "1,250,000.50",
                9999999,
                777777,
                "500,000",
            ],
            # Zero claim amount must NOT leak to promo_budget_hard
            [
                "FFI-OI-002",
                "Program Budget Kosong",
                "2026-10-01",
                "2026-10-31",
                0,
                500000,
                888888,
                None,
            ],
        ],
    )

    parsed = parse_fcid_excel(xlsx, "ON INVOICE FFI OKT 2026.xlsx", jenis_promo="ON_INVOICE")
    assert parsed["summary"]["budget_source_column"] == "promo_claim_amount"
    promos = parsed["master_promos"]
    assert len(promos) == 2

    p0 = promos[0]
    assert p0["jenis_promo"] == "ON_INVOICE"
    assert p0["is_ppn_included"] is False
    assert p0["budget_gross"] == 1250000.5
    assert p0["budget_dpp"] == 1250000.5
    assert p0["budget_soft"] == 500000.0
    assert p0["is_budget_locked"] is True
    assert p0["budget_warning"] is False

    p1 = promos[1]
    assert p1["budget_gross"] is None
    assert p1["budget_dpp"] is None
    assert p1["is_budget_locked"] is False
    assert p1["budget_warning"] is True
    assert p1["raw_data"]["promo_claim_amount"] == 0.0
    assert p1["raw_data"]["promo_budget_hard"] == 888888.0


def test_parse_fcid_cash_uses_promo_claim_balance_and_legacy_fallback():
    xlsx_cash = _build_fcid_xlsx(
        [
            "promotion_code",
            "promo_desc",
            "promo_start_date",
            "promo_end_date",
            "promo_claim_amount",
            "promo_claim_balance",
            "promo_budget_hard",
        ],
        [
            [
                "FFI-CSH-001",
                "Program Kas Oktober",
                "01/10/2026",
                "31/10/2026",
                900000,
                "2.500.000,75",
                100000,
            ],
            [
                "FFI-CSH-002",
                "Program Kas Saldo Nol",
                "01/10/2026",
                "31/10/2026",
                900000,
                "-",
                500000,
            ],
        ],
    )

    parsed_cash = parse_fcid_excel(xlsx_cash, "KAS FFI OKT 2026.xlsx", jenis_promo="CASH")
    assert parsed_cash["summary"]["budget_source_column"] == "promo_claim_balance"
    assert parsed_cash["master_promos"][0]["jenis_promo"] == "CASH"
    assert parsed_cash["master_promos"][0]["budget_gross"] == 2500000.75
    assert parsed_cash["master_promos"][0]["budget_dpp"] == 2500000.75
    assert parsed_cash["master_promos"][0]["periode_start"] == "2026-10-01"
    assert parsed_cash["master_promos"][1]["budget_gross"] is None
    assert parsed_cash["master_promos"][1]["budget_warning"] is True

    # Legacy sheet without promo_claim_amount / promo_claim_balance falls back to Promo Budget Hard
    xlsx_legacy = _build_fcid_xlsx(
        ["Promotion Code", "Promotion Desc", "Promo Budget Hard"],
        [["LEGACY-01", "Legacy FCID", 10000000]],
    )
    parsed_legacy = parse_fcid_excel(xlsx_legacy, "fcid.xlsx")
    assert parsed_legacy["summary"]["budget_source_column"] == "promo_budget_hard"
    assert parsed_legacy["master_promos"][0]["budget_gross"] == 10000000.0


def test_fcid_staging_warning_counts_and_unignore():
    app = create_app()
    div_id = uuid.uuid4()
    user_id = uuid.uuid4()

    xlsx = _build_fcid_xlsx(
        ["promotion_code", "promotion_desc", "promo_claim_amount"],
        [
            ["FCID-OK-1", "Program Valid", 3000000],
            ["FCID-ZERO-2", "Program Budget Nol", 0],
        ],
    )

    with app.app_context():
        with patch("app.services.import_engine.db.session") as mock_session, \
             patch("app.services.import_engine._existing_locked_promo_map", return_value={}):
            mock_session.get.return_value = SimpleNamespace(code="FFI")
            batch = create_staging_batch(
                division_id=div_id,
                user_id=user_id,
                filename="ON INVOICE FFI OKT 2026.xlsx",
                file_bytes=xlsx,
                forced_file_type="FCID_MONITORING",
                forced_jenis_promo="ON_INVOICE",
            )
            assert batch.file_type == "PROMO_FCID"
            assert batch.total_rows == 2
            assert batch.valid_rows == 1
            assert batch.warning_rows == 1
            assert batch.error_rows == 0

            rows = mock_session.bulk_save_objects.call_args[0][0]
            assert rows[0].validation_status == "VALID"
            assert rows[1].validation_status == "WARNING"

        # Toggling ignore off restores WARNING for zero-budget FCID row
        warn_row = rows[1]
        batch_obj = SimpleNamespace(
            id=uuid.uuid4(),
            division_id=div_id,
            file_type="PROMO_FCID",
            status="STAGED",
            valid_rows=1,
            warning_rows=1,
            error_rows=0,
        )
        with patch("app.services.import_engine.db.session"), \
             patch("app.services.import_engine.ImportRow.query") as mock_rq:
            mock_rq.filter_by.return_value.all.return_value = rows
            update_staging_row_item(batch_obj, warn_row, {"is_ignored": True})
            assert warn_row.validation_status == "IGNORED"
            assert batch_obj.warning_rows == 0

            update_staging_row_item(batch_obj, warn_row, {"is_ignored": False})
            assert warn_row.validation_status == "WARNING"
            assert batch_obj.warning_rows == 1


def test_fcid_selective_reimport_create_update_and_skip_locked():
    app = create_app()
    div_id = uuid.uuid4()
    user_id = uuid.uuid4()
    batch_id = uuid.uuid4()

    batch_obj = SimpleNamespace(
        id=batch_id,
        division_id=div_id,
        file_type="PROMO_FCID",
        filename="ON INVOICE FFI OKT 2026.xlsx",
        status="STAGED",
        summary={},
        valid_rows=3,
        warning_rows=1,
        error_rows=0,
    )

    # 1) New promo with positive budget
    row_new = SimpleNamespace(
        id=uuid.uuid4(),
        row_index=1,
        is_ignored=False,
        resolved_promo_id=None,
        validation_status="VALID",
        validation_message=None,
        parsed_data={
            "kode_promo": "NEW-001",
            "nama_promo": "Promo Baru",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "budget_gross": 4000000.0,
            "budget_dpp": 4000000.0,
            "budget_soft": 500000.0,
        },
    )
    # 2) New promo with zero/empty budget -> unlocked
    row_zero = SimpleNamespace(
        id=uuid.uuid4(),
        row_index=2,
        is_ignored=False,
        resolved_promo_id=None,
        validation_status="WARNING",
        validation_message="Nilai budget kosong/0",
        parsed_data={
            "kode_promo": "ZERO-002",
            "nama_promo": "Promo Kosong",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "budget_gross": None,
            "budget_dpp": None,
        },
    )
    # 3) Existing unlocked promo (budget 0) -> selective UPDATE
    unlocked_promo = SimpleNamespace(
        id=uuid.uuid4(),
        division_id=div_id,
        kode_promo="UPD-003",
        kode_promo_norm="upd003",
        is_budget_locked=False,
        budget_gross=0.0,
        budget_dpp=0.0,
        budget_soft=None,
        is_ppn_included=True,
        updated_at=None,
    )
    row_update = SimpleNamespace(
        id=uuid.uuid4(),
        row_index=3,
        is_ignored=False,
        resolved_promo_id=None,
        validation_status="VALID",
        validation_message=None,
        parsed_data={
            "kode_promo": "UPD-003",
            "nama_promo": "Promo Diperbarui",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "budget_gross": 7500000.0,
            "budget_dpp": 7500000.0,
            "budget_soft": 1000000.0,
        },
    )
    # 4) Existing locked promo (> 0) -> SKIP
    locked_promo = SimpleNamespace(
        id=uuid.uuid4(),
        division_id=div_id,
        kode_promo="LOCK-004",
        kode_promo_norm="lock004",
        is_budget_locked=True,
        budget_gross=9000000.0,
        budget_dpp=9000000.0,
    )
    row_skip = SimpleNamespace(
        id=uuid.uuid4(),
        row_index=4,
        is_ignored=False,
        resolved_promo_id=None,
        validation_status="VALID",
        validation_message=None,
        parsed_data={
            "kode_promo": "LOCK-004",
            "nama_promo": "Promo Terkunci",
            "jenis_promo": "ON_INVOICE",
            "periode_type": "MONTH",
            "budget_gross": 12000000.0,
            "budget_dpp": 12000000.0,
        },
    )

    all_rows = [row_new, row_zero, row_update, row_skip]
    existing_by_norm = {
        "upd003": unlocked_promo,
        "lock004": locked_promo,
    }

    created_payloads = []
    added_audits = []

    def _create_master_stub(payload, uid):
        created_payloads.append(payload)
        return SimpleNamespace(
            id=uuid.uuid4(),
            budget_soft=payload.get("budget_soft"),
        )

    with app.app_context():
        with patch("app.services.import_engine.db.session") as mock_session, \
             patch("app.services.import_engine.ImportRow.query") as mock_rq, \
             patch("app.services.import_engine.PromoService.create_master_promo", side_effect=_create_master_stub), \
             patch("app.services.import_engine.PromoService.log_audit"), \
             patch("app.services.import_engine.sync_promo_visibility") as mock_vis:
            mock_session.get.return_value = batch_obj
            mock_session.add.side_effect = added_audits.append

            def _filter_by(**kwargs):
                res = MagicMock()
                res.first.return_value = existing_by_norm.get(kwargs.get("kode_promo_norm"))
                return res

            mock_session.query.return_value.filter_by.side_effect = _filter_by
            mock_rq.filter_by.return_value.order_by.return_value.all.return_value = all_rows
            mock_rq.filter_by.return_value.all.return_value = all_rows

            with pytest.raises(ValueError, match="wajib diajukan"):
                post_staging_batch(batch_id, user_id)

            batch_obj.status = "PENDING_APPROVAL"
            res = post_staging_batch(batch_id, user_id, _from_approval=True)

            assert res["created_promos"] == 2
            assert res["updated_promos"] == 1
            assert res["skipped_promos"] == 1

            # Verify created payloads enforced is_ppn_included=False and unlocked for zero budget
            assert created_payloads[0]["is_ppn_included"] is False
            assert created_payloads[0]["ppn_type"] == "PPN_KELUARAN"
            assert created_payloads[0]["budget_gross"] == 4000000.0
            assert "budget_dpp" not in created_payloads[0]
            assert created_payloads[0]["is_budget_locked"] is True

            assert created_payloads[1]["is_ppn_included"] is False
            assert created_payloads[1]["budget_gross"] is None
            assert "budget_dpp" not in created_payloads[1]
            assert created_payloads[1]["is_budget_locked"] is False

            # Verify selective update on unlocked promo (budget_gross = DPP + PPN 11%)
            assert unlocked_promo.budget_dpp == 7500000.0
            assert unlocked_promo.budget_gross == 8325000.0
            assert unlocked_promo.ppn_amount == 825000.0
            assert unlocked_promo.is_ppn_included is False
            assert unlocked_promo.is_budget_locked is True
            assert unlocked_promo.budget_soft == 1000000.0
            mock_vis.assert_called_once_with([unlocked_promo.id])
            assert any(
                isinstance(a, PromoAudit) and a.action == "FCID_BUDGET_UPDATE"
                for a in added_audits
            )

            # Verify locked promo skipped & marked WARNING
            assert locked_promo.budget_gross == 9000000.0
            assert row_skip.validation_status == "WARNING"
            assert "budget terkunci" in (row_skip.validation_message or "").lower()

        # Reposting must fail when updated_promos > 0
        with patch("app.services.import_engine.db.session") as mock_session:
            batch_only_updated = SimpleNamespace(
                id=batch_id,
                status="POSTED",
                summary={"created_promos": 0, "updated_promos": 1, "created_entries": 0, "created_usages": 0},
            )
            mock_session.get.return_value = batch_only_updated
            with pytest.raises(ValueError):
                post_staging_batch(batch_id, user_id)


def test_master_promo_default_non_ppn_and_plus_ppn_consistency():
    app = create_app()
    div_id = uuid.uuid4()
    user_id = uuid.uuid4()

    with app.app_context():
        with patch("app.services.promo_service.db.session") as mock_session:
            mock_session.query.return_value.filter_by.return_value.first.return_value = None

            # Default create without is_ppn_included -> PPN_KELUARAN (budget_gross = DPP + PPN 11%)
            p_default = PromoService.create_master_promo(
                {
                    "division_id": div_id,
                    "kode_promo": "DEF-DPP-01",
                    "nama_promo": "Default DPP",
                    "jenis_promo": "OFF_INVOICE",
                    "budget_dpp": 50000000,
                },
                user_id,
            )
            assert p_default.is_ppn_included is False
            assert float(p_default.budget_dpp) == 50000000.0
            assert float(p_default.budget_gross) == 55500000.0

            # Checked "Budget plus PPN" -> budget_gross = budget_dpp * 1.11
            p_plus = PromoService.create_master_promo(
                {
                    "division_id": div_id,
                    "kode_promo": "PLUS-PPN-01",
                    "nama_promo": "Budget Plus PPN",
                    "jenis_promo": "OFF_INVOICE",
                    "is_ppn_included": True,
                    "budget_dpp": 50000000,
                },
                user_id,
            )
            assert p_plus.is_ppn_included is True
            assert float(p_plus.budget_dpp) == 50000000.0
            assert float(p_plus.budget_gross) == 55500000.0


@pytest.fixture
def fcid_approval_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"FCA{suffix[:5]}",
            label=f"FCID Approval {suffix}",
            principal="FFI",
            sort_order=96,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        def _user(prefix: str) -> AppUser:
            user = AppUser(
                username=f"{prefix}_{suffix}",
                email=f"{prefix}_{suffix}@demo.local",
                full_name=f"{prefix.title()} FCID {suffix}",
                status="ACTIVE",
                is_admin=False,
                password_hash=hash_password("DemoPass#2026!"),
                must_change_password=False,
                last_division_id=div.id,
            )
            db.session.add(user)
            db.session.flush()
            return user

        maker = _user("maker")
        checker = _user("checker")
        self_approver = _user("self")
        db.session.add_all(
            [
                UserDivision(user_id=maker.id, division_id=div.id, role="STAFF"),
                UserDivision(user_id=checker.id, division_id=div.id, role="ADMIN"),
                UserDivision(
                    user_id=self_approver.id, division_id=div.id, role="ADMIN"
                ),
            ]
        )
        db.session.commit()

        def _headers(user: AppUser) -> dict[str, str]:
            token = create_access_token(user, div.id)
            return {
                "Authorization": f"Bearer {token}",
                "X-Division-Id": str(div.id),
            }

        yield {
            "app": app,
            "client": app.test_client(),
            "div": div,
            "maker": maker,
            "checker": checker,
            "self_approver": self_approver,
            "maker_headers": _headers(maker),
            "checker_headers": _headers(checker),
            "self_headers": _headers(self_approver),
        }

        PromoAudit.query.filter_by(division_id=div.id).delete(synchronize_session=False)
        batches = ImportBatch.query.filter_by(division_id=div.id).all()
        for batch in batches:
            ImportRow.query.filter_by(batch_id=batch.id).delete(
                synchronize_session=False
            )
            db.session.delete(batch)
        Promo.query.filter_by(division_id=div.id).delete(synchronize_session=False)
        UserDivision.query.filter_by(division_id=div.id).delete(
            synchronize_session=False
        )
        AppUser.query.filter(
            AppUser.id.in_([maker.id, checker.id, self_approver.id])
        ).delete(synchronize_session=False)
        db.session.delete(div)
        db.session.commit()


def test_fcid_approval_routes_submit_approve_reject_and_maker_checker(
    fcid_approval_env,
):
    env = fcid_approval_env
    client = env["client"]
    div = env["div"]
    maker_headers = env["maker_headers"]
    checker_headers = env["checker_headers"]
    self_headers = env["self_headers"]

    xlsx = _build_fcid_xlsx(
        ["promotion_code", "promotion_desc", "promo_claim_amount"],
        [["APR-001", "Program Approval", 1000000]],
    )
    upload = client.post(
        "/api/imports",
        headers=maker_headers,
        data={
            "division_id": str(div.id),
            "file_type": "FCID_MONITORING",
            "jenis_promo": "ON_INVOICE",
            "file": (io.BytesIO(xlsx), "fcid approval.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201, upload.get_json()
    batch_id = upload.get_json()["data"]["batch_id"]

    direct_post = client.post(
        f"/api/imports/{batch_id}/post", headers=maker_headers, json={}
    )
    assert direct_post.status_code == 400
    assert "wajib diajukan" in direct_post.get_json()["error"]["message"]

    submit = client.post(f"/api/imports/{batch_id}/submit", headers=maker_headers)
    assert submit.status_code == 200, submit.get_json()
    assert submit.get_json()["data"]["status"] == "PENDING_APPROVAL"

    detail = client.get(f"/api/imports/{batch_id}", headers=maker_headers).get_json()[
        "data"
    ]
    assert detail["status"] == "PENDING_APPROVAL"
    assert detail["submitted_by_name"] == env["maker"].full_name
    assert detail["created_by_name"] == env["maker"].full_name
    assert detail["submitted_at"] is not None

    pending_list = client.get(
        f"/api/imports?division_id={div.id}&status=PENDING_APPROVAL&file_type=FCID_MONITORING&q=approval",
        headers=checker_headers,
    )
    assert pending_list.status_code == 200
    pending_data = pending_list.get_json()["data"]
    assert len(pending_data) == 1
    assert pending_data[0]["id"] == batch_id
    assert pending_data[0]["submitted_by_name"] == env["maker"].full_name

    staff_approve = client.post(
        f"/api/imports/{batch_id}/approve", headers=maker_headers
    )
    assert staff_approve.status_code == 403

    approve = client.post(f"/api/imports/{batch_id}/approve", headers=checker_headers)
    assert approve.status_code == 200, approve.get_json()
    assert approve.get_json()["data"]["status"] == "POSTED"
    assert approve.get_json()["data"]["created_promos"] == 1

    posted_detail = client.get(
        f"/api/imports/{batch_id}", headers=checker_headers
    ).get_json()["data"]
    assert posted_detail["status"] == "POSTED"
    assert posted_detail["approved_by_name"] == env["checker"].full_name
    assert posted_detail["approved_at"] is not None
    promo = Promo.query.filter_by(
        division_id=div.id, kode_promo_norm="apr001"
    ).first()
    assert promo is not None
    assert float(promo.budget_dpp) == 1000000.0

    xlsx_self = _build_fcid_xlsx(
        ["promotion_code", "promotion_desc", "promo_claim_amount"],
        [["APR-002", "Program Self Approval", 2000000]],
    )
    upload_self = client.post(
        "/api/imports",
        headers=self_headers,
        data={
            "division_id": str(div.id),
            "file_type": "FCID_MONITORING",
            "jenis_promo": "ON_INVOICE",
            "file": (io.BytesIO(xlsx_self), "fcid self approval.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert upload_self.status_code == 201, upload_self.get_json()
    self_batch_id = upload_self.get_json()["data"]["batch_id"]
    assert client.post(
        f"/api/imports/{self_batch_id}/submit", headers=self_headers
    ).status_code == 200

    self_approve = client.post(
        f"/api/imports/{self_batch_id}/approve", headers=self_headers
    )
    assert self_approve.status_code == 403
    assert self_approve.get_json()["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"

    short_reject = client.post(
        f"/api/imports/{self_batch_id}/reject",
        headers=checker_headers,
        json={"reason": "pendek"},
    )
    assert short_reject.status_code == 422
    assert short_reject.get_json()["error"]["code"] == "VALIDATION_ERROR"

    reject = client.post(
        f"/api/imports/{self_batch_id}/reject",
        headers=checker_headers,
        json={"reason": "Budget program belum sesuai kesepakatan principal."},
    )
    assert reject.status_code == 200, reject.get_json()
    assert reject.get_json()["data"]["status"] == "REJECTED"
    rejected_detail = client.get(
        f"/api/imports/{self_batch_id}", headers=checker_headers
    ).get_json()["data"]
    assert rejected_detail["reject_reason"] == "Budget program belum sesuai kesepakatan principal."
    assert rejected_detail["approved_by_name"] == env["checker"].full_name

    resubmit = client.post(
        f"/api/imports/{self_batch_id}/submit", headers=self_headers
    )
    assert resubmit.status_code == 400


def test_fcid_approved_batch_with_only_skipped_promos_cannot_be_reposted(
    fcid_approval_env,
):
    env = fcid_approval_env
    client = env["client"]
    div = env["div"]
    maker_headers = env["maker_headers"]
    checker_headers = env["checker_headers"]

    locked_promo = PromoService.create_master_promo(
        {
            "division_id": div.id,
            "kode_promo": "LOCK-REPOST-01",
            "nama_promo": "Program Terkunci",
            "jenis_promo": "ON_INVOICE",
            "budget_dpp": 5000000,
            "is_ppn_included": False,
            "status": "APPROVED",
        },
        env["checker"].id,
    )
    locked_promo.is_budget_locked = True
    db.session.commit()

    xlsx = _build_fcid_xlsx(
        ["promotion_code", "promotion_desc", "promo_claim_amount"],
        [["LOCK-REPOST-01", "Program Terkunci Baru", 8000000]],
    )
    upload = client.post(
        "/api/imports",
        headers=maker_headers,
        data={
            "division_id": str(div.id),
            "file_type": "FCID_MONITORING",
            "jenis_promo": "ON_INVOICE",
            "file": (io.BytesIO(xlsx), "fcid skipped only.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201, upload.get_json()
    batch_id = upload.get_json()["data"]["batch_id"]

    assert (
        client.post(f"/api/imports/{batch_id}/submit", headers=maker_headers).status_code
        == 200
    )
    approve = client.post(f"/api/imports/{batch_id}/approve", headers=checker_headers)
    assert approve.status_code == 200, approve.get_json()
    approve_data = approve.get_json()["data"]
    assert approve_data["created_promos"] == 0
    assert approve_data["updated_promos"] == 0
    assert approve_data["skipped_promos"] == 1

    # Staff must NOT be able to re-post the already-approved batch via /post
    repost = client.post(
        f"/api/imports/{batch_id}/post", headers=maker_headers, json={}
    )
    assert repost.status_code == 400
    assert "tidak dapat diposting" in repost.get_json()["error"]["message"].lower()

    with pytest.raises(ValueError):
        post_staging_batch(uuid.UUID(batch_id), env["maker"].id)


def test_fcid_staging_bulk_tax_and_approval_snapshots(fcid_approval_env):
    env = fcid_approval_env
    client = env["client"]
    div = env["div"]
    maker_headers = env["maker_headers"]
    checker_headers = env["checker_headers"]

    from app.models.setting import PphRate

    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None

    xlsx = _build_fcid_xlsx(
        ["promotion_code", "promotion_desc", "promo_claim_amount"],
        [["FCID-TAX-01", "Promo FCID Tax Staging", 11100000]],
    )
    upload = client.post(
        "/api/imports",
        headers=maker_headers,
        data={
            "division_id": str(div.id),
            "file_type": "FCID_MONITORING",
            "jenis_promo": "ON_INVOICE",
            "file": (io.BytesIO(xlsx), "fcid tax.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert upload.status_code == 201, upload.get_json()
    batch_id = upload.get_json()["data"]["batch_id"]

    rows = client.get(f"/api/imports/{batch_id}/rows", headers=maker_headers).get_json()["data"]
    assert len(rows) == 1
    assert rows[0]["parsed_data"]["ppn_type"] == "PPN_KELUARAN"
    assert rows[0]["parsed_data"]["pph_rate"] == 0.0

    bulk_resp = client.patch(
        f"/api/imports/{batch_id}/rows/bulk-tax",
        headers=maker_headers,
        json={
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
        },
    )
    assert bulk_resp.status_code == 200, bulk_resp.get_json()
    parsed = bulk_resp.get_json()["data"]["rows"][0]["parsed_data"]
    assert parsed["ppn_type"] == "PPN_MASUKAN"
    assert parsed["dpp_amount"] == 10000000.0
    assert parsed["ppn_amount"] == 1100000.0
    assert parsed["pph_amount"] == 200000.0

    assert (
        client.post(f"/api/imports/{batch_id}/submit", headers=maker_headers).status_code
        == 200
    )
    approve = client.post(f"/api/imports/{batch_id}/approve", headers=checker_headers)
    assert approve.status_code == 200, approve.get_json()

    promo = Promo.query.filter_by(division_id=div.id, kode_promo="FCID-TAX-01").first()
    assert promo is not None
    assert promo.ppn_type == "PPN_MASUKAN"
    assert promo.pph_rate_id == pph23.id
    assert float(promo.pph_rate) == 2.0
    assert float(promo.budget_dpp) == 10000000.0
    assert float(promo.budget_gross) == 11100000.0

