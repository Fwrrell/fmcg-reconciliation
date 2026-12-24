import io
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import openpyxl
import pytest

from app import create_app, db
from app.models.import_model import ImportBatch, ImportRow
from app.models.promo import Promo, PromoEntri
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
        db.session.flush()
        db.session.add(UserDivision(user_id=staff.id, division_id=div.id, role="STAFF"))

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

        yield {
            "app": app,
            "client": app.test_client(),
            "div": div,
            "staff": staff,
            "promo": promo,
            "promo_alt": promo_alt,
            "headers": headers,
        }

        PromoEntri.query.filter_by(division_id=div.id).delete()
        batches = ImportBatch.query.filter_by(division_id=div.id).all()
        for b in batches:
            ImportRow.query.filter_by(batch_id=b.id).delete()
            db.session.delete(b)
        Promo.query.filter_by(division_id=div.id).delete()
        UserDivision.query.filter_by(division_id=div.id).delete()
        db.session.delete(staff)
        db.session.delete(div)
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
                "MT2.10/26.010",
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
                "MT2.10/26.011",
                "CASH",
                "TOKO BARU",
                "Promo Belum Terdaftar",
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
                {"display susu kental": [promo_obj]},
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
            assert inserted_rows[1].validation_status == "WARNING"
            assert inserted_rows[1].resolved_promo_id is None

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

        # Verify post_staging_batch creates PromoEntri with pph_rate=None and pph_amount from Excel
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
            assert added_objects[0].no_dokumen == "MT2.10/26.010"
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
                "MT2.10/26.101",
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
                "MT2.10/26.102",
                "CASH",
                "TOKO BARU",
                "Nama Promo Tidak Terdaftar",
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

    # 2. KWITANSI_BP upload stages rows accurately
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
    warn_row = next(r for r in rows_data if r["validation_status"] == "WARNING")
    assert warn_row["resolved_promo_id"] is None

    # 3. Posting fails while WARNING row still lacks Master Promo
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
    from app.models.setting import PphRate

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
    assert Decimal(str(warn_parsed["dpp_amount"])) == Decimal("458715.60")
    assert Decimal(str(warn_parsed["pph_amount"])) == Decimal("9174.31")

    # 5. Post batch -> creates 2 PromoEntri (ERROR row skipped) with staging tax snapshots
    post_resp = client.post(f"/api/imports/{batch_id}/post", headers=headers, json={})
    assert post_resp.status_code == 200, post_resp.get_json()
    post_data = post_resp.get_json()["data"]
    assert post_data["created_entries"] == 2
    assert post_data["created_promos"] == 0

    entris = PromoEntri.query.filter_by(division_id=div.id).all()
    assert len(entris) == 2
    by_doc = {e.no_dokumen: e for e in entris}
    assert Decimal(str(by_doc["MT2.10/26.101"].nominal)) == Decimal("1500000.00")
    assert by_doc["MT2.10/26.101"].ppn_type == "PPN_KELUARAN"
    assert Decimal(str(by_doc["MT2.10/26.101"].pph_amount)) == Decimal("0.00")
    assert Decimal(str(by_doc["MT2.10/26.101"].pph_rate)) == Decimal("0.00")
    assert by_doc["MT2.10/26.101"].status == "SUBMITTED"
    assert by_doc["MT2.10/26.101"].source == "IMPORT"
    assert by_doc["MT2.10/26.102"].promo_id == promo_alt.id
    assert by_doc["MT2.10/26.102"].ppn_type == "PPN_MASUKAN"
    assert Decimal(str(by_doc["MT2.10/26.102"].dpp_amount)) == Decimal("458715.60")
    assert Decimal(str(by_doc["MT2.10/26.102"].pph_amount)) == Decimal("9174.31")

    # 6. Re-upload with same No. BP triggers duplicate WARNING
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
    first_dup = next(r for r in dup_rows if r["parsed_data"].get("no_dokumen") == "MT2.10/26.101")
    assert first_dup["validation_status"] == "WARNING"
    assert "sudah terdaftar" in (first_dup["validation_message"] or "")
