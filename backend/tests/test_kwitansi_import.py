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
from app.models.promo import Promo, PromoEntri
from app.models.setting import PphRate
from app.models.user import AppUser, Division, UserDivision
from app.services.auth_service import create_access_token
from app.services.import_engine import (
    create_staging_batch,
    normalize_file_type,
    post_staging_batch,
    update_staging_row_item,
)
from app.services.importers.kwitansi_importer import parse_kwitansi_excel
from app.services.password_service import hash_password
from app.utils.money import normalize_promo_code


def _build_kwitansi_xlsx(rows_data: list[list[object]]) -> bytes:
    """Build a 2-row merged header workbook matching 2. KWITANSI FFI OKT 2026."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "KWITANSI"

    # Row 1 (group headers)
    ws.append(
        [
            "BULAN",
            "No. BP",
            "TYPE",
            "TOKO",
            "Nama Promo",
            "Nilai Kwitansi",
            None,
            "NSFP",
            None,
            None,
            "PPH",
            None,
            None,
        ]
    )
    # Row 2 (sub-headers)
    ws.append(
        [
            None,
            None,
            None,
            None,
            "Nama Promo",
            "NOMINAL KWITANSI",
            "NOMINAL ADJ",
            "No",
            "Dpp",
            "Ppn",
            "%",
            "Nominal",
            "done",
        ]
    )

    for col_letter in ("A", "B", "C", "D"):
        ws.merge_cells(f"{col_letter}1:{col_letter}2")
    ws.merge_cells("F1:G1")
    ws.merge_cells("H1:J1")
    ws.merge_cells("K1:M1")

    for r in rows_data:
        ws.append(r)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def kwitansi_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8]
        div = Division(
            code=f"KWT_{suffix}",
            label=f"Kwitansi Div {suffix}",
            principal="FFI",
            sort_order=97,
            is_active=True,
        )
        db.session.add(div)
        db.session.flush()

        staff = AppUser(
            username=f"kwt_staff_{suffix}",
            email=f"kwt_staff_{suffix}@demo.local",
            full_name="Kwitansi Staff",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        db.session.add(staff)
        admin_user = AppUser(
            username=f"kwt_admin_{suffix}",
            email=f"kwt_admin_{suffix}@demo.local",
            full_name="Kwitansi Admin",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div.id,
        )
        db.session.add(admin_user)
        db.session.flush()
        db.session.add(UserDivision(user_id=staff.id, division_id=div.id, role="STAFF"))
        db.session.add(UserDivision(user_id=admin_user.id, division_id=div.id, role="ADMIN"))

        promo = Promo(
            division_id=div.id,
            jenis_promo="OFF_INVOICE",
            kode_promo=f"PRM-KWT-{suffix}",
            kode_promo_norm=normalize_promo_code(f"PRM-KWT-{suffix}"),
            nama_promo=f"Display Susu Kental {suffix}",
            periode_type="MONTH",
            periode_month="2026-10",
            budget_gross=Decimal("10000000.00"),
            is_ppn_included=True,
            ppn_rate=Decimal("11.00"),
            allow_multi_entri=True,
            max_entri=10,
            is_budget_locked=True,
            status="APPROVED",
            created_by=staff.id,
        )
        promo_alt = Promo(
            division_id=div.id,
            jenis_promo="CASH",
            kode_promo=f"PRM-ALT-{suffix}",
            kode_promo_norm=normalize_promo_code(f"PRM-ALT-{suffix}"),
            nama_promo=f"Insentif Toko {suffix}",
            periode_type="MONTH",
            periode_month="2026-10",
            budget_gross=Decimal("5000000.00"),
            is_ppn_included=True,
            ppn_rate=Decimal("11.00"),
            allow_multi_entri=True,
            max_entri=10,
            is_budget_locked=True,
            status="APPROVED",
            created_by=staff.id,
        )
        db.session.add_all([promo, promo_alt])
        db.session.commit()

        token = create_access_token(staff, div.id)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Division-Id": str(div.id),
        }
        admin_token = create_access_token(admin_user, div.id)
        admin_headers = {
            "Authorization": f"Bearer {admin_token}",
            "X-Division-Id": str(div.id),
        }

        yield {
            "app": app,
            "client": app.test_client(),
            "div": div,
            "staff": staff,
            "admin": admin_user,
            "promo": promo,
            "promo_alt": promo_alt,
            "headers": headers,
            "admin_headers": admin_headers,
        }

        promo_ids = [p.id for p in Promo.query.filter_by(division_id=div.id).all()]
        entri_ids = [e.id for e in PromoEntri.query.filter_by(division_id=div.id).all()]
        if promo_ids or entri_ids:
            PromoAudit.query.filter(PromoAudit.division_id == div.id).delete()
        PromoEntri.query.filter_by(division_id=div.id).delete()
        batches = ImportBatch.query.filter_by(division_id=div.id).all()
        for b in batches:
            ImportRow.query.filter_by(batch_id=b.id).delete()
            db.session.delete(b)
        Promo.query.filter_by(division_id=div.id).delete()
        UserDivision.query.filter_by(division_id=div.id).delete()
        db.session.flush()
        db.session.expire_all()
        AppUser.query.filter(AppUser.id.in_([staff.id, admin_user.id])).delete(
            synchronize_session=False
        )
        Division.query.filter_by(id=div.id).delete(synchronize_session=False)
        db.session.commit()


def test_parse_kwitansi_excel_merged_headers_and_template_skip():
    assert normalize_file_type("KWITANSI_BP") == "KWITANSI_BP"
    assert normalize_file_type("kwitansi_ffi") == "KWITANSI_BP"

    xlsx = _build_kwitansi_xlsx(
        [
            [
                "OKTOBER",
                "MT2.10/26.001",
                "OFF INVOICE",
                "TOKO BERKAH",
                "Display Susu Kental",
                1110000,
                "-",
                "010.000-26.000001",
                1000000,
                110000,
                "2%",
                20000,
                "OK",
            ],
            # Row with Excel error -> ERROR
            [
                "OKTOBER",
                "MT2.10/26.002",
                "CASH",
                "TOKO ERROR",
                "Program Error",
                "#N/A",
                "-",
                None,
                "-",
                "-",
                "-",
                "-",
                None,
            ],
            # Pre-numbered blank template rows (should be skipped completely)
            ["DESEMBER", "MT2.12/26.334", None, None, None, None, "-", None, "-", "-", None, "-", None],
            ["DESEMBER", "MT2.12/26.335", None, None, None, None, "-", None, "-", "-", None, "-", None],
            ["DESEMBER", None, None, None, None, None, None, None, None, None, None, None, None],
        ]
    )

    parsed = parse_kwitansi_excel(xlsx, "2. KWITANSI FFI OKT 2026.xlsx")
    assert parsed["file_type"] == "KWITANSI_BP"
    assert parsed["summary"]["skipped_template_rows"] == 3
    assert len(parsed["entries"]) == 2

    e0 = parsed["entries"][0]
    assert e0["no_bp"] == "MT2.10/26.001"
    assert e0["kode_promo"] == "MT2.10/26.001"
    assert e0["kode_promo_norm"] == "mt21026001"
    assert e0["no_dokumen"] == "MT2.10/26.001"
    assert e0["periode_month"] == "2026-10"
    assert e0["outlet_name"] == "TOKO BERKAH"
    assert e0["jenis_promo"] == "OFF_INVOICE"
    assert e0["nominal"] == 1110000.0
    assert e0["ppn_type"] == "PPN_KELUARAN"
    assert e0["pph_amount"] == 0.0
    assert e0["pph_rate"] == 0.0
    assert e0["excel_pph_amount"] == 20000.0
    assert e0["nsfp_no"] == "010.000-26.000001"
    assert e0["pph_done"] == "OK"
    assert e0["row_status"] == "OK"

    e1 = parsed["entries"][1]
    assert e1["row_status"] == "ERROR"


def test_parse_kwitansi_aliases_separate_kwitansi_and_nama_fallback():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["BULAN", "Nomor BP", "No. Kwitansi", "TYPE", "TOKO", "Nama Promo", "Nilai Kwitansi"])
    ws.append(["DESEMBER", "BP-ALIAS-001", "KW-9001", "ON INVOICE", "TOKO SATU", None, 750000])
    ws.append(["DESEMBER", "BP-ALIAS-002", None, "CASH", "TOKO DUA", "Promo Eksplisit", 500000])
    buf = io.BytesIO()
    wb.save(buf)

    parsed = parse_kwitansi_excel(buf.getvalue(), "kwitansi_2026.xlsx")
    assert len(parsed["entries"]) == 2
    r0, r1 = parsed["entries"]
    assert r0["kode_promo"] == "BP-ALIAS-001"
    assert r0["kode_promo_norm"] == "bpalias001"
    assert r0["no_dokumen"] == "KW-9001"
    assert r0["nama_promo"] == "BP-ALIAS-001"
    assert r0["raw_data"]["no_bp"] == "BP-ALIAS-001"
    assert r1["kode_promo"] == "BP-ALIAS-002"
    assert r1["no_dokumen"] == "BP-ALIAS-002"
    assert r1["nama_promo"] == "Promo Eksplisit"


def test_kwitansi_engine_staging_and_post_mocked():
    app = create_app()
    div_id = uuid.uuid4()
    user_id = uuid.uuid4()
    promo_id = uuid.uuid4()

    promo_obj = SimpleNamespace(
        id=promo_id,
        division_id=div_id,
        kode_promo="PRM-001",
        kode_promo_norm="prm001",
        nama_promo="Display Susu Kental",
        jenis_promo="OFF_INVOICE",
        allow_multi_entri=True,
        max_entri=5,
        is_hidden=False,
    )

    xlsx = _build_kwitansi_xlsx(
        [
            [
                "OKTOBER",
                "PRM-001",
                "OFF INVOICE",
                "TOKO JAYA",
                "Display Susu Kental",
                1000000,
                "-",
                "010.000-26.010",
                900900,
                99100,
                "2%",
                18000,
                "DONE",
            ],
            [
                "OKTOBER",
                None,
                "CASH",
                "TOKO BARU",
                "Promo Tanpa No BP",
                500000,
                "-",
                None,
                "-",
                "-",
                "2%",
                10000,
                None,
            ],
        ]
    )

    with app.app_context():
        with patch("app.services.import_engine.db.session") as mock_session, \
             patch("app.services.import_engine._build_division_promo_lookup") as mock_lookup, \
             patch("app.services.import_engine._existing_active_doc_norms", return_value=set()):
            mock_session.get.return_value = SimpleNamespace(code="FFI")
            mock_lookup.return_value = (
                {"prm001": promo_obj},
                {},
                {},
            )

            batch = create_staging_batch(
                division_id=div_id,
                user_id=user_id,
                filename="2. KWITANSI FFI OKT 2026.xlsx",
                file_bytes=xlsx,
                forced_file_type="KWITANSI_BP",
            )
            assert batch.file_type == "KWITANSI_BP"
            assert batch.total_rows == 2
            assert batch.valid_rows == 1
            assert batch.warning_rows == 1
            assert batch.error_rows == 0

            inserted_rows = mock_session.bulk_save_objects.call_args[0][0]
            assert inserted_rows[0].validation_status == "VALID"
            assert inserted_rows[0].resolved_promo_id == promo_id
            assert inserted_rows[0].parsed_data["will_auto_create_promo"] is False
            assert inserted_rows[1].validation_status == "WARNING"
            assert inserted_rows[1].resolved_promo_id is None
            assert inserted_rows[1].parsed_data["will_auto_create_promo"] is False

        # Verify update_staging_row_item assigns Master Promo and promotes WARNING -> VALID
        row_warn = inserted_rows[1]
        batch_obj = SimpleNamespace(
            id=uuid.uuid4(),
            division_id=div_id,
            file_type="KWITANSI_BP",
            filename="2. KWITANSI FFI OKT 2026.xlsx",
            status="STAGED",
            summary={},
            valid_rows=1,
            warning_rows=1,
            error_rows=0,
        )
        with patch("app.services.import_engine.db.session") as mock_session, \
             patch("app.services.import_engine.ImportRow.query") as mock_row_q:
            mock_session.get.return_value = promo_obj
            mock_row_q.filter_by.return_value.all.return_value = inserted_rows
            update_staging_row_item(batch_obj, row_warn, {"resolved_promo_id": str(promo_id)})
            assert row_warn.resolved_promo_id == promo_id
            assert row_warn.validation_status == "VALID"
            assert batch_obj.valid_rows == 2
            assert batch_obj.warning_rows == 0

        # Verify post_staging_batch creates PromoEntri with tax defaults from staging
        added_objects = []
        with patch("app.services.import_engine.db.session") as mock_session, \
             patch("app.services.import_engine.ImportRow.query") as mock_row_q, \
             patch("app.services.import_engine._build_division_promo_lookup") as mock_lookup, \
             patch("app.services.import_engine._validate_existing_promo_for_batch") as mock_val, \
             patch("app.services.import_engine.sync_auto_promo_budget") as mock_sync_b, \
             patch("app.services.import_engine.sync_promo_visibility") as mock_sync_v:
            def _get_side_effect(model, obj_id):
                if model is ImportBatch:
                    return batch_obj
                if model is Promo and obj_id == promo_id:
                    return promo_obj
                return None

            mock_session.get.side_effect = _get_side_effect
            mock_session.add.side_effect = added_objects.append
            mock_row_q.filter_by.return_value.order_by.return_value.all.return_value = inserted_rows
            mock_lookup.return_value = ({"prm001": promo_obj}, {}, {})

            res = post_staging_batch(batch_obj.id, user_id)
            assert res["status"] == "POSTED"
            assert res["created_entries"] == 2
            assert res["created_promos"] == 0
            mock_val.assert_called_once()
            mock_sync_b.assert_called_once_with(promo_id)
            mock_sync_v.assert_called_once_with([promo_id])
            assert len(added_objects) == 2
            assert all(isinstance(o, PromoEntri) for o in added_objects)
            assert added_objects[0].no_dokumen == "PRM-001"
            assert added_objects[0].ppn_type == "PPN_KELUARAN"
            assert float(added_objects[0].pph_rate) == 0.0
            assert float(added_objects[0].pph_amount) == 0.0
            assert inserted_rows[0].parsed_data.get("excel_pph_amount") == 18000.0
            assert added_objects[0].status == "SUBMITTED"
            assert added_objects[0].source == "IMPORT"


def test_import_route_rejects_cn_br4_and_accepts_kwitansi_bp():
    app = create_app()
    client = app.test_client()
    div_id = uuid.uuid4()
    user_id = uuid.uuid4()

    fake_user = SimpleNamespace(
        id=user_id,
        is_admin=True,
        last_division_id=div_id,
        division_memberships=[],
    )
    xlsx = _build_kwitansi_xlsx(
        [
            [
                "OKTOBER",
                "MT2.10/26.501",
                "OFF INVOICE",
                "TOKO TEST",
                "Promo Test",
                100000,
                "-",
                None,
                "-",
                "-",
                "-",
                "-",
                None,
            ]
        ]
    )

    with patch("app.core.security._read_claims", return_value={"sub": str(user_id), "ver": 1}), \
         patch("app.core.security._load_user", return_value=fake_user):
        resp_br4 = client.post(
            "/api/imports",
            headers={"Authorization": "Bearer dummy-token"},
            data={
                "division_id": str(div_id),
                "file_type": "CN_BR4",
                "file": (io.BytesIO(xlsx), "br4.xlsx"),
            },
            content_type="multipart/form-data",
        )
        assert resp_br4.status_code == 400
        assert "CN_BR4" in str(resp_br4.get_json())

        fake_batch = SimpleNamespace(
            id=uuid.uuid4(),
            file_type="KWITANSI_BP",
            filename="2. KWITANSI FFI OKT 2026.xlsx",
            total_rows=1,
            status="STAGED",
            summary={"parsed_rows": 1},
        )
        with patch("app.routes.import_routes.create_staging_batch", return_value=fake_batch) as mock_stage:
            resp_kwt = client.post(
                "/api/imports",
                headers={"Authorization": "Bearer dummy-token"},
                data={
                    "division_id": str(div_id),
                    "file_type": "KWITANSI_BP",
                    "file": (io.BytesIO(xlsx), "2. KWITANSI FFI OKT 2026.xlsx"),
                },
                content_type="multipart/form-data",
            )
            assert resp_kwt.status_code == 201
            payload = resp_kwt.get_json()["data"]
            assert payload["file_type"] == "KWITANSI_BP"
            assert payload["total_rows"] == 1
            mock_stage.assert_called_once()


def test_kwitansi_upload_rejects_br4_and_posts_valid_entries(kwitansi_env):
    client = kwitansi_env["client"]
    div = kwitansi_env["div"]
    promo = kwitansi_env["promo"]
    promo_alt = kwitansi_env["promo_alt"]
    headers = kwitansi_env["headers"]

    dummy_xlsx = _build_kwitansi_xlsx(
        [
            [
                "OKTOBER",
                promo.kode_promo,
                "OFF INVOICE",
                "TOKO JAYA",
                promo.nama_promo,
                1500000,
                "-",
                "010.000-26.111",
                1351351,
                148649,
                "2%",
                27000,
                "DONE",
            ],
            [
                "OKTOBER",
                None,
                "CASH",
                "TOKO BARU",
                "Tanpa No BP",
                500000,
                "-",
                None,
                "-",
                "-",
                "2%",
                10000,
                None,
            ],
            [
                "OKTOBER",
                "MT2.10/26.103",
                "CASH",
                "TOKO RUSAK",
                promo_alt.nama_promo,
                0,
                "-",
                None,
                "-",
                "-",
                "-",
                "-",
                None,
            ],
            ["DESEMBER", "MT2.12/26.340", None, None, None, None, "-", None, "-", "-", None, "-", None],
        ]
    )

    # 1. CN_BR4 upload is rejected
    br4_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div.id),
            "file_type": "CN_BR4",
            "file": (io.BytesIO(dummy_xlsx), "br4.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert br4_resp.status_code == 400

    # 2. KWITANSI_BP upload auto-matches existing No. BP (VALID) and flags blank No. BP (WARNING)
    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div.id),
            "file_type": "KWITANSI_BP",
            "file": (io.BytesIO(dummy_xlsx), "2. KWITANSI FFI OKT 2026.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201, up_resp.get_json()
    batch_id = up_resp.get_json()["data"]["batch_id"]

    batch_detail = client.get(f"/api/imports/{batch_id}", headers=headers).get_json()["data"]
    assert batch_detail["file_type"] == "KWITANSI_BP"
    assert batch_detail["total_rows"] == 3
    assert batch_detail["valid_rows"] == 1
    assert batch_detail["warning_rows"] == 1
    assert batch_detail["error_rows"] == 1

    rows_data = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()["data"]
    matched_row = next(r for r in rows_data if r["validation_status"] == "VALID")
    assert matched_row["resolved_promo_id"] == str(promo.id)
    assert matched_row["parsed_data"]["will_auto_create_promo"] is False

    warn_row = next(r for r in rows_data if r["validation_status"] == "WARNING")
    assert warn_row["resolved_promo_id"] is None
    assert warn_row["parsed_data"]["will_auto_create_promo"] is False

    # 3. Posting fails while row with blank No. BP still lacks Master Promo
    fail_post = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert fail_post.status_code == 400

    # 4. Assign Master Promo on WARNING row -> becomes VALID
    patch_resp = client.patch(
        f"/api/imports/{batch_id}/rows/{warn_row['id']}",
        headers=headers,
        json={"resolved_promo_id": str(promo_alt.id)},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["data"]["validation_status"] == "VALID"

    # 4.5 Bulk update tax & per-row preview via staging tax endpoints
    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None
    bulk_resp = client.patch(
        f"/api/imports/{batch_id}/rows/bulk-tax",
        headers=headers,
        json={
            "row_ids": [str(warn_row["id"])],
            "ppn_type": "PPN_MASUKAN",
            "pph_rate_id": str(pph23.id),
        },
    )
    assert bulk_resp.status_code == 200, bulk_resp.get_json()
    bulk_data = bulk_resp.get_json()["data"]
    assert bulk_data["updated_count"] == 1
    warn_parsed = bulk_data["rows"][0]["parsed_data"]
    assert warn_parsed["ppn_type"] == "PPN_MASUKAN"
    assert Decimal(str(warn_parsed["dpp_amount"])) == Decimal("450450.45")
    assert Decimal(str(warn_parsed["ppn_amount"])) == Decimal("49549.55")
    assert Decimal(str(warn_parsed["pph_amount"])) == Decimal("9009.01")

    # 5. Post batch -> creates 2 PromoEntri (ERROR row skipped) with staging tax snapshots
    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["created_entries"] == 2
    assert post_data["created_promos"] == 0

    entris = PromoEntri.query.filter_by(division_id=div.id).all()
    assert len(entris) == 2
    by_promo = {e.promo_id: e for e in entris}
    assert Decimal(str(by_promo[promo.id].nominal)) == Decimal("1500000.00")
    assert by_promo[promo.id].ppn_type == "PPN_KELUARAN"
    assert Decimal(str(by_promo[promo.id].pph_amount)) == Decimal("0.00")
    assert Decimal(str(by_promo[promo.id].pph_rate)) == Decimal("0.00")
    assert by_promo[promo.id].status == "SUBMITTED"
    assert by_promo[promo.id].source == "IMPORT"
    assert by_promo[promo_alt.id].ppn_type == "PPN_MASUKAN"
    assert Decimal(str(by_promo[promo_alt.id].dpp_amount)) == Decimal("450450.45")
    assert Decimal(str(by_promo[promo_alt.id].ppn_amount)) == Decimal("49549.55")
    assert Decimal(str(by_promo[promo_alt.id].pph_amount)) == Decimal("9009.01")

    # 6. Re-upload exact same No. BP + TOKO triggers duplicate WARNING
    dup_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div.id),
            "file_type": "KWITANSI_BP",
            "file": (io.BytesIO(dummy_xlsx), "2. KWITANSI FFI OKT 2026.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert dup_resp.status_code == 201
    dup_batch_id = dup_resp.get_json()["data"]["batch_id"]
    dup_rows = client.get(f"/api/imports/{dup_batch_id}/rows", headers=headers).get_json()["data"]
    first_dup = next(r for r in dup_rows if r["parsed_data"].get("no_bp") == promo.kode_promo)
    assert first_dup["validation_status"] == "WARNING"
    assert "sudah terdaftar" in (first_dup["validation_message"] or "")


def test_kwitansi_no_bp_auto_create_multi_outlet_and_approval_sync(kwitansi_env):
    client = kwitansi_env["client"]
    div = kwitansi_env["div"]
    promo_alt = kwitansi_env["promo_alt"]
    headers = kwitansi_env["headers"]
    admin_headers = kwitansi_env["admin_headers"]

    new_bp = f"MT2.12/26.{uuid.uuid4().hex[:4].upper()}"
    override_bp = f"MT2.12/26.{uuid.uuid4().hex[:4].upper()}"
    xlsx = _build_kwitansi_xlsx(
        [
            [
                "DESEMBER",
                new_bp,
                "OFF INVOICE",
                "TOKO ALFA",
                "Promo Auto BP Baru",
                1000000,
                "-",
                None,
                "-",
                "-",
                "2%",
                20000,
                None,
            ],
            [
                "DESEMBER",
                new_bp,
                "OFF INVOICE",
                "TOKO BETA",
                "Promo Auto BP Baru",
                2000000,
                "-",
                None,
                "-",
                "-",
                "2%",
                40000,
                None,
            ],
            [
                "DESEMBER",
                override_bp,
                "CASH",
                "TOKO OVERRIDE",
                "Promo Override Manual",
                500000,
                "-",
                None,
                "-",
                "-",
                "-",
                "-",
                None,
            ],
        ]
    )

    up_resp = client.post(
        "/api/imports",
        headers=headers,
        data={
            "division_id": str(div.id),
            "file_type": "KWITANSI_BP",
            "file": (io.BytesIO(xlsx), "2. KWITANSI FFI DES 2026.xlsx"),
        },
        content_type="multipart/form-data",
    )
    assert up_resp.status_code == 201, up_resp.get_json()
    batch_id = up_resp.get_json()["data"]["batch_id"]

    # 1. All 3 rows are VALID with will_auto_create_promo=True (no false multi-outlet duplicate)
    detail = client.get(f"/api/imports/{batch_id}", headers=headers).get_json()["data"]
    assert detail["valid_rows"] == 3
    assert detail["warning_rows"] == 0
    assert detail["error_rows"] == 0

    rows_data = client.get(f"/api/imports/{batch_id}/rows", headers=headers).get_json()["data"]
    assert all(r["resolved_promo_id"] is None for r in rows_data)
    assert all(r["parsed_data"]["will_auto_create_promo"] is True for r in rows_data)

    # 2. Override row 3 manually to promo_alt, clear back to auto-create, then set promo_alt again
    row_override = next(r for r in rows_data if r["parsed_data"]["no_bp"] == override_bp)
    set_override = client.patch(
        f"/api/imports/{batch_id}/rows/{row_override['id']}",
        headers=headers,
        json={"resolved_promo_id": str(promo_alt.id)},
    )
    assert set_override.status_code == 200
    assert set_override.get_json()["data"]["parsed_data"]["will_auto_create_promo"] is False

    clear_override = client.patch(
        f"/api/imports/{batch_id}/rows/{row_override['id']}",
        headers=headers,
        json={"resolved_promo_id": None},
    )
    assert clear_override.status_code == 200
    assert clear_override.get_json()["data"]["validation_status"] == "VALID"
    assert clear_override.get_json()["data"]["parsed_data"]["will_auto_create_promo"] is True

    reapply_override = client.patch(
        f"/api/imports/{batch_id}/rows/{row_override['id']}",
        headers=headers,
        json={"resolved_promo_id": str(promo_alt.id)},
    )
    assert reapply_override.status_code == 200
    assert reapply_override.get_json()["data"]["parsed_data"]["will_auto_create_promo"] is False

    # 3. Post batch -> creates exact 1 Master Promo for new_bp, none for override_bp
    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["created_promos"] == 1
    assert post_data["created_entries"] == 3

    auto_promo = Promo.query.filter_by(
        division_id=div.id, kode_promo_norm=normalize_promo_code(new_bp)
    ).first()
    assert auto_promo is not None
    assert auto_promo.kode_promo == new_bp
    assert auto_promo.status == "APPROVED"
    assert auto_promo.is_budget_locked is False
    assert auto_promo.allow_multi_entri is True
    assert Decimal(str(auto_promo.budget_dpp)) == Decimal("3000000.00")
    assert Decimal(str(auto_promo.budget_gross)) == Decimal("3330000.00")

    override_promo = Promo.query.filter_by(
        division_id=div.id, kode_promo_norm=normalize_promo_code(override_bp)
    ).first()
    assert override_promo is None

    auto_audit = PromoAudit.query.filter_by(
        entity="promo", entity_id=auto_promo.id, action="CREATE"
    ).first()
    assert auto_audit is not None

    auto_entries = (
        PromoEntri.query.filter_by(promo_id=auto_promo.id)
        .order_by(PromoEntri.nominal.asc())
        .all()
    )
    assert len(auto_entries) == 2
    assert all(e.status == "SUBMITTED" for e in auto_entries)

    override_entry = PromoEntri.query.filter_by(
        promo_id=promo_alt.id, no_dokumen=override_bp
    ).first()
    assert override_entry is not None

    # 4. Admin curates & approves OFF_INVOICE entries under auto_promo -> syncs ppn_type & pph_rate to Master Promo
    pph23 = PphRate.query.filter_by(name="PPh 23 (2%)").first()
    assert pph23 is not None
    for entri in auto_entries:
        app_resp = client.post(
            f"/api/promo/entri/{entri.id}/approve",
            headers=admin_headers,
            json={"ppn_type": "PPN_MASUKAN", "pph_rate_id": str(pph23.id)},
        )
        assert app_resp.status_code == 200, app_resp.get_json()

    db.session.expire_all()
    refreshed_promo = db.session.get(Promo, auto_promo.id)
    assert refreshed_promo.ppn_type == "PPN_MASUKAN"
    assert refreshed_promo.is_ppn_included is True
    assert refreshed_promo.pph_rate_id == pph23.id
    assert Decimal(str(refreshed_promo.pph_rate)) == Decimal("2.00")
    assert Decimal(str(refreshed_promo.budget_gross)) == Decimal("3000000.00")
    # Rumus 1 (11% PPN only, PPh separate): 1,000,000/1.11 + 2,000,000/1.11 = 900,900.90 + 1,801,801.80
    assert Decimal(str(refreshed_promo.budget_dpp)) == Decimal("2702702.70")
