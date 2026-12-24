import os
import sys
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + "/.."))

from app import create_app, db
from app.models.user import AppUser
from app.services.password_service import hash_password

app = create_app()
with app.app_context():
    admin = AppUser.query.filter_by(username="admin").first()
    if admin:
        admin.password_hash = hash_password("Admin#2026")
        admin.status = "ACTIVE"
        admin.failed_login_count = 0
        admin.locked_until = None
        admin.must_change_password = False
        db.session.commit()
        print("SUCCESS: Admin password updated to Admin#2026")
    else:
        print("ERROR: Admin user not found")
