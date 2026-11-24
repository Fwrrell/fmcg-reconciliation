import os
import sys
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

# Add backend and site-packages to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "venv", "Lib", "site-packages")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.models.import_model import ImportBatch, ImportRow
from app.services.import_engine import (
    NORMALIZE_FILE_TYPE,
    create_staging_batch,
    normalize_file_type,
    post_staging_batch,
)


def run_tests():
    print("--- Starting Import File Type Fix Verification ---")

    # 1. Test normalize_file_type
    print("\n1. Testing normalize_file_type...")
    assert normalize_file_type("FCID_MONITORING") == "PROMO_FCID"
    assert normalize_file_type("fcid_monitoring") == "PROMO_FCID"
    assert normalize_file_type("  FCID_MONITORING  ") == "PROMO_FCID"
    assert normalize_file_type("VERMIS_GT") == "PROMO_VERMIS"
    assert normalize_file_type("vermis_gt") == "PROMO_VERMIS"
    assert normalize_file_type("RETUR_DIGITAL") == "NOTA_RETUR"
    assert normalize_file_type("retur_digital") == "NOTA_RETUR"
    assert normalize_file_type("PROMO_FCID") == "PROMO_FCID"
    assert normalize_file_type("PROMO_BP") == "PROMO_BP"
    assert normalize_file_type("PROMO_VERMIS") == "PROMO_VERMIS"
    assert normalize_file_type("NOTA_RETUR") == "NOTA_RETUR"
    assert normalize_file_type(None) == "PROMO_FCID"
    print("✓ normalize_file_type passes all checks!")

    division_id = uuid.uuid4()
    user_id = uuid.uuid4()
    batch_id = uuid.uuid4()

    # 2. Test create_staging_batch normalizes forced_file_type to canonical
    print("\n2. Testing create_staging_batch normalization...")
    with patch("app.services.import_engine.db.session") as mock_session, \
         patch("app.services.import_engine.parse_fcid_excel") as mock_parse_fcid:
        
        mock_parse_fcid.return_value = {
            "master_promos": [{
                "row_index": 1,
                "kode_promo": "PROMO-001",
                "nama_promo": "Promo Test",
                "jenis_promo": "ON_INVOICE",
                "raw_data": {},
            }],
            "summary": {"total_promos": 1},
        }

        batch = create_staging_batch(
            division_id=division_id,
            user_id=user_id,
            filename="monitoring.xlsx",
            file_bytes=b"fake-bytes",
            forced_file_type="FCID_MONITORING",
        )
        assert batch.file_type == "PROMO_FCID", f"Expected PROMO_FCID, got {batch.file_type}"
        print("✓ create_staging_batch saved batch.file_type as canonical PROMO_FCID!")

    # 3. Test post_staging_batch with batch.file_type = "FCID_MONITORING"
    print("\n3. Testing post_staging_batch with file_type='FCID_MONITORING'...")
    mock_batch = MagicMock(spec=ImportBatch)
    mock_batch.id = batch_id
    mock_batch.division_id = division_id
    mock_batch.file_type = "FCID_MONITORING"
    mock_batch.status = "STAGED"
    mock_batch.summary = {}

    mock_row = MagicMock(spec=ImportRow)
    mock_row.id = uuid.uuid4()
    mock_row.row_index = 1
    mock_row.is_ignored = False
    mock_row.parsed_data = {
        "kode_promo": "PROMO-001",
        "nama_promo": "Promo Test FCID",
        "jenis_promo": "ON_INVOICE",
        "periode_type": "MONTH",
        "budget_gross": 1000000.0,
        "budget_dpp": 1000000.0,
        "budget_soft": 100000.0,
    }

    mock_promo = MagicMock()
    mock_promo.id = uuid.uuid4()

    with patch("app.services.import_engine.db.session") as mock_session, \
         patch("app.services.import_engine.ImportRow.query") as mock_query, \
         patch("app.services.import_engine.PromoService.get_or_create_promo", return_value=mock_promo) as mock_get_promo:
        
        mock_session.get.return_value = mock_batch
        mock_query.filter_by.return_value.order_by.return_value.all.return_value = [mock_row]

        result = post_staging_batch(batch_id, user_id)

        assert result["status"] == "POSTED"
        assert result["created_promos"] == 1
        assert result["created_entries"] == 0
        assert mock_batch.file_type == "PROMO_FCID"
        assert mock_row.resolved_promo_id == mock_promo.id
        print("✓ post_staging_batch successfully created 1 master promo for 'FCID_MONITORING'!")

    # 4. Test re-posting on stuck batch (status == 'POSTED' and 0 promos & 0 entries)
    print("\n4. Testing re-posting on stuck POSTED batch with 0 promos and 0 entries...")
    mock_stuck_batch = MagicMock(spec=ImportBatch)
    mock_stuck_batch.id = batch_id
    mock_stuck_batch.division_id = division_id
    mock_stuck_batch.file_type = "FCID_MONITORING"
    mock_stuck_batch.status = "POSTED"
    mock_stuck_batch.summary = {"created_promos": 0, "created_entries": 0}

    mock_stuck_row = MagicMock(spec=ImportRow)
    mock_stuck_row.id = uuid.uuid4()
    mock_stuck_row.row_index = 1
    mock_stuck_row.is_ignored = False
    mock_stuck_row.parsed_data = {
        "kode_promo": "PROMO-STUCK",
        "nama_promo": "Stuck Promo Rescued",
        "jenis_promo": "ON_INVOICE",
    }

    with patch("app.services.import_engine.db.session") as mock_session, \
         patch("app.services.import_engine.ImportRow.query") as mock_query, \
         patch("app.services.import_engine.PromoService.get_or_create_promo", return_value=mock_promo):
        
        mock_session.get.return_value = mock_stuck_batch
        mock_query.filter_by.return_value.order_by.return_value.all.return_value = [mock_stuck_row]

        result_repost = post_staging_batch(batch_id, user_id)

        assert result_repost["status"] == "POSTED"
        assert result_repost["created_promos"] == 1
        assert mock_stuck_batch.file_type == "PROMO_FCID"
        print("✓ Stuck POSTED batch successfully re-posted without rejection!")

    # 5. Test rejection of re-posting when batch already has promos (> 0)
    print("\n5. Testing rejection of re-posting when batch has already posted promos...")
    mock_already_posted = MagicMock(spec=ImportBatch)
    mock_already_posted.id = batch_id
    mock_already_posted.status = "POSTED"
    mock_already_posted.summary = {"created_promos": 5, "created_entries": 0}

    with patch("app.services.import_engine.db.session") as mock_session:
        mock_session.get.return_value = mock_already_posted

        try:
            post_staging_batch(batch_id, user_id)
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "tidak dapat diposting" in str(e)
            print("✓ Correctly rejected re-posting of populated POSTED batch.")

    # 6. Test smart fallback for unknown file_type
    print("\n6. Testing smart fallback when file_type is unknown but row has kode_promo & nama_promo...")
    mock_unknown_batch = MagicMock(spec=ImportBatch)
    mock_unknown_batch.id = batch_id
    mock_unknown_batch.division_id = division_id
    mock_unknown_batch.file_type = "SOME_CUSTOM_PROFILE"
    mock_unknown_batch.status = "STAGED"
    mock_unknown_batch.summary = {}

    mock_fallback_row = MagicMock(spec=ImportRow)
    mock_fallback_row.is_ignored = False
    mock_fallback_row.parsed_data = {
        "kode_promo": "PROMO-FALLBACK",
        "nama_promo": "Fallback Promo",
        "jenis_promo": "ON_INVOICE",
    }

    with patch("app.services.import_engine.db.session") as mock_session, \
         patch("app.services.import_engine.ImportRow.query") as mock_query, \
         patch("app.services.import_engine.PromoService.get_or_create_promo", return_value=mock_promo):
        
        mock_session.get.return_value = mock_unknown_batch
        mock_query.filter_by.return_value.order_by.return_value.all.return_value = [mock_fallback_row]

        result_fallback = post_staging_batch(batch_id, user_id)

        assert result_fallback["status"] == "POSTED"
        assert result_fallback["created_promos"] == 1
        assert mock_unknown_batch.file_type == "PROMO_FCID"
        print("✓ Smart fallback correctly resolved unknown file type to PROMO_FCID and created promo!")

    print("\n==========================================")
    print(" ALL 6 VERIFICATION SUITES PASSED (100%)! ")
    print("==========================================")


if __name__ == "__main__":
    run_tests()
