import hashlib
import uuid
from app import create_app, db
from app.models.user import AppUser, AuthSession, Division, LoginRateLimit, PasswordToken, UserDivision
from app.models.promo import Promo, PromoEntri
from app.models.audit import PromoAudit
from app.services.password_service import hash_password, check_password_policy


def test_gap_evaluation():
    app = create_app()
    client = app.test_client()

    with app.app_context():
        # Setup test divisions
        div_ffi = Division.query.filter_by(code="FFI").first()
        if not div_ffi:
            div_ffi = Division(code="FFI", label="Frisian Flag Indonesia", principal="FFI", sort_order=1, is_active=True)
            db.session.add(div_ffi)
            db.session.commit()

        div_kino = Division.query.filter_by(code="KINO_MT").first()
        if not div_kino:
            div_kino = Division(code="KINO_MT", label="Kino Modern Trade", principal="KINO", sort_order=2, is_active=True)
            db.session.add(div_kino)
            db.session.commit()

        # Setup superadmin
        admin = AppUser.query.filter_by(username="admin").first()
        if not admin:
            admin = AppUser(
                username="admin",
                email="admin@fmcg-rekon.local",
                full_name="Super Administrator",
                status="ACTIVE",
                is_admin=True,
                password_hash=hash_password("Admin#PintuTiga2026"),
                must_change_password=False,
            )
            db.session.add(admin)
            db.session.commit()
            db.session.add(UserDivision(user_id=admin.id, division_id=div_ffi.id, role="DIVISION_ADMIN"))
            db.session.commit()
        else:
            admin.status = "ACTIVE"
            admin.password_hash = hash_password("Admin#PintuTiga2026")
            db.session.commit()

        # Admin login
        res = client.post("/api/auth/login", json={"username": "admin", "password": "Admin#PintuTiga2026"})
        assert res.status_code == 200, f"Admin login failed: {res.data}"
        admin_token = res.get_json()["access_token"]

        # ====================================================================
        # TEST 0 & 2: Invitation Flow (Admin creates user without password)
        # ====================================================================
        print("\n--- TEST 0: Invitation Flow ---")
        test_email = "budi.test.invite@pintutiga.co.id"
        # Clean up existing
        old = AppUser.query.filter_by(email=test_email).first()
        if old:
            PromoAudit.query.filter_by(actor_id=old.id).delete()
            PromoEntri.query.filter_by(created_by=old.id).delete()
            promos = Promo.query.filter_by(created_by=old.id).all()
            for p in promos:
                PromoAudit.query.filter_by(entity_id=p.id).delete()
                PromoEntri.query.filter_by(promo_id=p.id).delete()
                db.session.delete(p)
            UserDivision.query.filter_by(user_id=old.id).delete()
            PasswordToken.query.filter_by(user_id=old.id).delete()
            AuthSession.query.filter_by(user_id=old.id).delete()
            db.session.delete(old)
            db.session.commit()

        res = client.post(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": test_email,
                "full_name": "Budi Santoso",
                "division_id": str(div_ffi.id),
                "role": "FINANCE_STAFF",
            },
        )
        assert res.status_code == 201, f"Create user invite failed: {res.data}"
        inv_data = res.get_json()
        assert "invite_token" in inv_data, "invite_token must be present in response"
        assert "invite_url" in inv_data, "invite_url must be present in response"
        raw_token = inv_data["invite_token"]
        created_user_id = inv_data["data"]["id"]

        user_in_db = db.session.get(AppUser, uuid.UUID(created_user_id))
        assert user_in_db.status == "INVITED", "Status must be INVITED"
        assert user_in_db.password_hash is None, "Password hash must be NULL"

        # Check GET /api/auth/invite/{token}
        res = client.get(f"/api/auth/invite/{raw_token}")
        assert res.status_code == 200
        info = res.get_json()
        assert info["email"] == test_email
        assert info["kind"] == "INVITE"

        # Check invalid token
        res = client.get("/api/auth/invite/randominvalidtoken123")
        assert res.status_code == 404

        # Reject weak password (< 12 chars)
        res = client.post("/api/auth/invite/accept", json={"token": raw_token, "password": "weak"})
        assert res.status_code == 422, f"Short password should be rejected: {res.data}"

        # Reject common password
        res = client.post("/api/auth/invite/accept", json={"token": raw_token, "password": "pintutiga#2026"})
        assert res.status_code == 422, f"Common password should be rejected: {res.data}"

        # Accept with strong password >= 12 chars
        valid_pass = "Budi#PintuTiga2026!"
        res = client.post("/api/auth/invite/accept", json={"token": raw_token, "password": valid_pass})
        assert res.status_code == 200, f"Accept invite failed: {res.data}"
        accept_data = res.get_json()
        assert "access_token" in accept_data, "Accept invite must issue access_token"
        budi_token = accept_data["access_token"]
        assert accept_data["user"]["status"] == "ACTIVE"

        user_in_db = db.session.get(AppUser, uuid.UUID(created_user_id))
        assert user_in_db.status == "ACTIVE"
        assert user_in_db.password_hash is not None

        # Trying to reuse token -> 410
        res = client.post("/api/auth/invite/accept", json={"token": raw_token, "password": valid_pass})
        assert res.status_code == 410, "Used token must return 410"
        print(" -> TEST 0 PASSED!")

        # ====================================================================
        # TEST 2: Admin Reset Password
        # ====================================================================
        print("\n--- TEST 2: Reset Password Flow ---")
        res = client.post(
            f"/api/admin/users/{created_user_id}/reset-password",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert res.status_code == 200, f"Reset password failed: {res.data}"
        reset_data = res.get_json()
        assert "reset_token" in reset_data
        reset_token = reset_data["reset_token"]

        # Accept reset with new password
        new_pass = "Budi#Baru2026Pintu!"
        res = client.post("/api/auth/invite/accept", json={"token": reset_token, "password": new_pass})
        assert res.status_code == 200
        budi_token = res.get_json()["access_token"]
        print(" -> TEST 2 PASSED!")

        # ====================================================================
        # TEST 1: Admin Suspend user revokes session and prevents refresh
        # ====================================================================
        print("\n--- TEST 1: Suspend User Session Invalidation ---")
        old_version = user_in_db.token_version
        res = client.patch(
            f"/api/admin/users/{created_user_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"status": "SUSPENDED"},
        )
        assert res.status_code == 200
        db.session.refresh(user_in_db)
        assert user_in_db.status == "SUSPENDED"
        assert user_in_db.token_version > old_version, "token_version must increment"

        # Refresh must fail when account is SUSPENDED
        res = client.post("/api/auth/refresh")
        assert res.status_code in (401, 403), f"Refresh should fail for suspended user: {res.status_code}"

        # Unsuspend for further tests
        user_in_db.status = "ACTIVE"
        db.session.commit()
        # Login again as budi
        res = client.post("/api/auth/login", json={"username": user_in_db.username, "password": new_pass})
        assert res.status_code == 200
        budi_token = res.get_json()["access_token"]
        print(" -> TEST 1 PASSED!")

        # ====================================================================
        # TEST 4: Division Scoping for List & Export
        # ====================================================================
        print("\n--- TEST 4: Division Scoping ---")
        # Budi only belongs to FFI. Try to list KINO_MT -> 403
        res = client.get(
            f"/api/promo/entri?division_id={str(div_kino.id)}",
            headers={"Authorization": f"Bearer {budi_token}"},
        )
        assert res.status_code == 403, f"Non-member listing other division must return 403, got {res.status_code}"

        # Try to export KINO_MT -> 403
        res = client.get(
            f"/api/promo/export.xlsx?division_id={str(div_kino.id)}",
            headers={"Authorization": f"Bearer {budi_token}"},
        )
        assert res.status_code == 403, f"Non-member exporting other division must return 403, got {res.status_code}"

        # List FFI -> 200
        res = client.get(
            f"/api/promo/entri?division_id={str(div_ffi.id)}",
            headers={"Authorization": f"Bearer {budi_token}"},
        )
        assert res.status_code == 200
        print(" -> TEST 4 PASSED!")

        # ====================================================================
        # TEST 5: Manual entry status cannot be APPROVED by client
        # ====================================================================
        print("\n--- TEST 5: Manual Entry Status Bypass Prevention ---")
        res = client.post(
            "/api/promo/entri/manual",
            headers={"Authorization": f"Bearer {budi_token}"},
            json={
                "division_id": str(div_ffi.id),
                "kode_promo": "TEST-BYPASS-01",
                "nama_promo": "Test Bypass Promo",
                "jenis_promo": "OFF_INVOICE",
                "nominal": 500000,
                "status": "APPROVED",  # Attempt to bypass approval!
            },
        )
        assert res.status_code == 201, f"Manual entry failed: {res.data}"
        entri_id = res.get_json()["data"]["entri_id"]
        created_entri = db.session.get(PromoEntri, uuid.UUID(entri_id))
        assert created_entri.status == "DRAFT", f"Entry status must be DRAFT, but got: {created_entri.status}"
        print(" -> TEST 5 PASSED!")

        # ====================================================================
        # TEST 6: Change password enforces 12 chars
        # ====================================================================
        print("\n--- TEST 6: Password Policy Enforcement in change_password ---")
        res = client.post(
            "/api/auth/password",
            headers={"Authorization": f"Bearer {budi_token}"},
            json={"current_password": new_pass, "new_password": "short8ch"},
        )
        assert res.status_code == 422, f"8-char password should be rejected with 422, got {res.status_code}"
        print(" -> TEST 6 PASSED!")

        # ====================================================================
        # TEST 7: Logout All
        # ====================================================================
        print("\n--- TEST 7: Logout All ---")
        res = client.post("/api/auth/logout-all", headers={"Authorization": f"Bearer {budi_token}"})
        assert res.status_code == 200
        # Check that sessions are revoked
        active_sess = AuthSession.query.filter_by(user_id=user_in_db.id, revoked_at=None).count()
        assert active_sess == 0, f"Expected 0 active sessions, got {active_sess}"
        print(" -> TEST 7 PASSED!")

        # ====================================================================
        # TEST 3: Login Rate Limit per IP (20 failures -> 429)
        # ====================================================================
        print("\n--- TEST 3: IP Rate Limiting ---")
        test_ip = "192.168.100.55"
        LoginRateLimit.query.filter_by(ip=test_ip).delete()
        db.session.commit()

        # Simulate 20 failed logins from test_ip
        for i in range(20):
            res = client.post(
                "/api/auth/login",
                environ_base={"REMOTE_ADDR": test_ip},
                json={"username": f"nonexistent_{i}", "password": "wrongpassword123"},
            )
            assert res.status_code in (401, 429), f"Attempt {i} got {res.status_code}"

        # 21st attempt should be 429 Too Many Requests
        res = client.post(
            "/api/auth/login",
            environ_base={"REMOTE_ADDR": test_ip},
            json={"username": "admin", "password": "Admin#PintuTiga2026"},
        )
        assert res.status_code == 429, f"Expected 429 Too Many Requests, got {res.status_code}: {res.data}"
        print(" -> TEST 3 PASSED!")

        # Clean up rate limit for test_ip
        LoginRateLimit.query.filter_by(ip=test_ip).delete()
        db.session.commit()

        print("\n==========================================")
        print("ALL EVALUATION GAP TESTS PASSED 100%!")
        print("==========================================")


if __name__ == "__main__":
    test_gap_evaluation()
