"""
End-to-end demo flow verification:
1. Login as Superadmin.
2. Create Staff user ('staff.demo') and Supervisor user ('spv.demo') assigned to division FFI.
3. Login as staff.demo -> Submit a promo entry.
4. Verify staff cannot self-approve (HTTP 403).
5. Login as spv.demo -> Approve the promo entry (HTTP 200).
6. Verify entry status is APPROVED and audit trail is recorded.
"""

import json
from app import create_app, db
from app.models.user import AppUser, Division, UserDivision
from app.models.promo import Promo, PromoEntri
from app.models.audit import PromoAudit
from app.services.password_service import hash_password

def run_e2e_test():
    app = create_app()
    client = app.test_client()

    with app.app_context():
        # Ensure FFI division exists
        ffi = Division.query.filter_by(code="FFI").first()
        if not ffi:
            ffi = Division(code="FFI", label="Frisian Flag Indonesia", principal="FFI", sort_order=1, is_active=True)
            db.session.add(ffi)
            db.session.commit()

        # Ensure admin exists
        admin = AppUser.query.filter_by(username="admin").first()
        if not admin:
            admin = AppUser(
                username="admin",
                email="admin@fmcg-rekon.local",
                full_name="Super Administrator",
                status="ACTIVE",
                is_admin=True,
                password_hash=hash_password("Admin#2026"),
                must_change_password=False,
            )
            db.session.add(admin)
            db.session.commit()
            db.session.add(UserDivision(user_id=admin.id, division_id=ffi.id, role="DIVISION_ADMIN"))
            db.session.commit()
        else:
            admin.status = "ACTIVE"
            admin.password_hash = hash_password("Admin#2026")
            admin.must_change_password = False
            db.session.commit()

        print("[1] Logging in as Superadmin...")
        res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin#2026"})
        assert res.status_code == 200, f"Admin login failed: {res.data}"
        admin_data = res.get_json()
        admin_token = admin_data["access_token"]
        assert admin_data["user"]["is_admin"] is True
        print(" -> Superadmin login SUCCESS.")

        print("[2] Creating demo staff user ('staff.demo') via admin API...")
        # Clean up previous demo users if any
        existing_users = AppUser.query.filter(AppUser.username.in_(["staff.demo", "spv.demo"])).all()
        for u in existing_users:
            PromoAudit.query.filter_by(actor_id=u.id).delete()
            PromoEntri.query.filter((PromoEntri.created_by == u.id) | (PromoEntri.approved_by == u.id)).delete()
            promos = Promo.query.filter_by(created_by=u.id).all()
            for p in promos:
                PromoAudit.query.filter_by(entity_id=p.id).delete()
                PromoEntri.query.filter_by(promo_id=p.id).delete()
                db.session.delete(p)
            UserDivision.query.filter_by(user_id=u.id).delete()
            db.session.delete(u)
        db.session.commit()

        res = client.post(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "username": "staff.demo",
                "full_name": "Budi Staff Demo",
                "email": "staff.demo@pintutiga.co.id",
                "division_id": str(ffi.id),
                "role": "FINANCE_STAFF",
            },
        )
        assert res.status_code == 201, f"Create staff failed: {res.data}"
        staff_invite_token = res.get_json()["invite_token"]
        print(" -> Staff user invited SUCCESS.")

        # Activate staff.demo using invite link
        res = client.post(
            "/api/auth/invite/accept",
            json={"token": staff_invite_token, "password": "Staff#Password123"},
        )
        assert res.status_code == 200, f"Activate staff failed: {res.data}"
        print(" -> Staff user activated SUCCESS.")

        print("[3] Creating demo supervisor user ('spv.demo') via admin API...")
        res = client.post(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "username": "spv.demo",
                "full_name": "Siti Supervisor Demo",
                "email": "spv.demo@pintutiga.co.id",
                "division_id": str(ffi.id),
                "role": "APPROVER",
            },
        )
        assert res.status_code == 201, f"Create supervisor failed: {res.data}"
        spv_invite_token = res.get_json()["invite_token"]
        print(" -> Supervisor user invited SUCCESS.")

        # Activate spv.demo using invite link
        res = client.post(
            "/api/auth/invite/accept",
            json={"token": spv_invite_token, "password": "Spv#Password123"},
        )
        assert res.status_code == 200, f"Activate supervisor failed: {res.data}"
        print(" -> Supervisor user activated SUCCESS.")

        print("[4] Logging in as staff.demo...")
        res = client.post("/api/auth/login", json={"username": "staff.demo", "password": "Staff#Password123"})
        assert res.status_code == 200, f"Staff login failed: {res.data}"
        staff_data = res.get_json()
        staff_token = staff_data["access_token"]
        print(" -> Staff login SUCCESS. Divisi:", staff_data.get("active_division_code"))

        print("[5] Submitting manual promo entry as staff.demo...")
        res = client.post(
            "/api/promo/entri/manual",
            headers={"Authorization": f"Bearer {staff_token}"},
            json={
                "division_id": str(ffi.id),
                "kode_promo": "MT2.08/26.DEMO",
                "nama_promo": "Promo Display FFI Borma",
                "jenis_promo": "OFF_INVOICE",
                "periode_month": "2026-06",
                "outlet_name": "Borma Cijerah Group",
                "no_dokumen": "KW-DEMO-001",
                "nominal": 25000000,
                "is_ppn_included": True,
                "kriteria": "DISPLAY",
            },
        )
        assert res.status_code == 201, f"Manual entry failed: {res.data}"
        entri_id = res.get_json()["data"]["entri_id"]
        print(f" -> Promo entry created SUCCESS (id: {entri_id}).")

        # Staff submits the entry for approval
        res = client.post(
            f"/api/promo/entri/{entri_id}/submit",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        assert res.status_code == 200, f"Submit entry failed: {res.data}"
        print(" -> Promo entry transitioned to SUBMITTED.")

        print("[6] Testing Maker-Checker protection: Staff attempting self-approval...")
        res = client.post(
            f"/api/promo/entri/{entri_id}/approve",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        # Should be rejected with 403
        assert res.status_code in [403, 401], f"Expected 403, got {res.status_code}"
        print(" -> Self-approval successfully BLOCKED (HTTP 403 Maker-Checker guard).")

        print("[7] Logging in as spv.demo (Supervisor/Checker)...")
        res = client.post("/api/auth/login", json={"username": "spv.demo", "password": "Spv#Password123"})
        assert res.status_code == 200, f"Supervisor login failed: {res.data}"
        spv_token = res.get_json()["access_token"]
        print(" -> Supervisor login SUCCESS.")

        print("[8] Supervisor approving promo entry...")
        res = client.post(
            f"/api/promo/entri/{entri_id}/approve",
            json={"ppn_type": "PPN_MASUKAN"},
            headers={"Authorization": f"Bearer {spv_token}"},
        )
        assert res.status_code == 200, f"Supervisor approve failed: {res.data}"
        print(" -> Promo entry APPROVED by Supervisor SUCCESS.")

        print("[9] Verifying entry detail and audit trail...")
        res = client.get(
            f"/api/promo/entri/{entri_id}",
            headers={"Authorization": f"Bearer {spv_token}"},
        )
        assert res.status_code == 200
        detail = res.get_json()["data"]
        assert detail["status"] == "APPROVED"
        assert len(detail["audit_trail"]) >= 2
        print(" -> Entry status confirmed APPROVED. Audit trail length:", len(detail["audit_trail"]))

        print("\n==========================================")
        print(" ALL END-TO-END DEMO TESTS PASSED! (100%)")
        print("==========================================")

if __name__ == "__main__":
    run_e2e_test()
