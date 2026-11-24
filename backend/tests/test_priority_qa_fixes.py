import uuid
from decimal import Decimal

from app import create_app, db
from app.core.security import (
    ROLE_PERMISSIONS,
    assert_division_access,
)
from app.core.errors import AuthError
from app.models.user import AppUser, UserDivision, Division
from app.services.rekap_service import RekapService


def test_role_permissions_contain_priority_modules():
    admin_perms = ROLE_PERMISSIONS["ADMIN"]
    staff_perms = ROLE_PERMISSIONS["STAFF"]

    # Verify realisasi perms
    assert "realisasi.read" in admin_perms
    assert "realisasi.approve" in admin_perms
    assert "realisasi.read" in staff_perms
    assert "realisasi.create" in staff_perms
    assert "realisasi.approve" not in staff_perms  # STAFF cannot approve

    # Verify claim perms
    assert "claim.read" in admin_perms
    assert "claim.approve" in admin_perms
    assert "claim.read" in staff_perms
    assert "claim.create" in staff_perms
    assert "claim.approve" not in staff_perms  # STAFF cannot approve

    # Verify rekap perms
    assert "rekap.read" in admin_perms
    assert "rekap.read" in staff_perms


def test_assert_division_access():
    app = create_app()
    with app.app_context():
        # Superadmin always passes
        superadmin = AppUser(
            username="test_superadmin",
            email="super@test.local",
            is_admin=True,
            status="ACTIVE",
        )
        assert_division_access(superadmin, uuid.uuid4())

        # Regular user with division passes for their division
        div_id = uuid.uuid4()
        other_div_id = uuid.uuid4()
        user = AppUser(
            username="test_staff",
            email="staff@test.local",
            is_admin=False,
            status="ACTIVE",
        )
        membership = UserDivision(division_id=div_id, role="STAFF")
        user.division_memberships.append(membership)

        assert_division_access(user, div_id)

        # Regular user fails for another division
        try:
            assert_division_access(user, other_div_id)
            assert False, "Should have raised AuthError"
        except AuthError as e:
            assert e.code == "FORBIDDEN"
            assert e.http_status == 403


def test_rekap_summary_structure():
    app = create_app()
    with app.app_context():
        div = Division.query.first()
        if div:
            data, meta, summary = RekapService.get_rekap_program(
                division_id=div.id,
                periode_from="2026-05-01",  # Test normalization from YYYY-MM-DD
                periode_to="2026-05-31",
                page=1,
                size=5,
            )
            assert isinstance(data, list)
            assert isinstance(meta, dict)
            assert isinstance(summary, dict)
            assert "total_anggaran" in summary
            assert "total_realisasi" in summary
            assert "total_claim" in summary
            assert "selisih_total" in summary
            assert "program_count" in summary
            if len(data) > 0:
                row = data[0]
                assert "anggaran" in row
                assert "total_realisasi" in row
                assert "total_claim" in row
                assert "selisih_realisasi_vs_claim" in row
                assert "status_reconciled" in row


if __name__ == "__main__":
    print("Testing role permissions...")
    test_role_permissions_contain_priority_modules()
    print("Testing division access assertions...")
    test_assert_division_access()
    print("Testing rekap summary structure...")
    test_rekap_summary_structure()
    print("ALL PRIORITY QA TESTS PASSED SUCCESSFULLY!")
