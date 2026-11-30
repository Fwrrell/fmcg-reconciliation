import os
import secrets

from app import create_app, db
from app.models.user import AppUser, Division, UserDivision
from app.services.password_service import hash_password
from app.services.setting_service import seed_division_settings

ADMIN_USERNAME = "admin"
ADMIN_EMAIL = "admin@fmcg-rekon.local"

DIVISIONS = [
    {"code": "FFI", "label": "FFI", "principal": "FFI", "sort_order": 1},
    {"code": "FFI_HORECA", "label": "FFI Horeca", "principal": "FFI", "sort_order": 2},
    {"code": "ULI", "label": "ULI", "principal": "ULI", "sort_order": 3},
    {"code": "UFS", "label": "UFS", "principal": "UFS", "sort_order": 4},
    {"code": "UNIPRO", "label": "UNIPRO", "principal": "UNIPRO", "sort_order": 5},
    {"code": "KINO_MT", "label": "KINO MT", "principal": "KINO", "sort_order": 6},
    {"code": "KINO_GT", "label": "KINO GT", "principal": "KINO", "sort_order": 7},
    {"code": "KINO_PET", "label": "KINO PET", "principal": "KINO", "sort_order": 8},
]


def _new_admin_password() -> str:
    password = secrets.token_urlsafe(12)
    print("SEED_ADMIN_PASSWORD is not set. A random admin password was created:")
    print(f"    {password}")
    print("Save it now: it will not be shown again.")
    return password


def seed_divisions() -> None:
    created = 0

    for data in DIVISIONS:
        if Division.query.filter_by(code=data["code"]).first() is None:
            db.session.add(Division(**data))
            created += 1

    db.session.commit()
    print(f"Divisions: {created} created, {len(DIVISIONS) - created} already existed.")


def seed_admin() -> None:
    admin = AppUser.query.filter_by(username=ADMIN_USERNAME).first()
    password = os.environ.get("SEED_ADMIN_PASSWORD")

    if admin is None:
        admin = AppUser(
            username=ADMIN_USERNAME,
            email=ADMIN_EMAIL,
            full_name="Super Administrator",
            status="ACTIVE",
            is_admin=True,
            password_hash=hash_password(password or _new_admin_password()),
            must_change_password=True,
        )
        db.session.add(admin)
        db.session.commit()
        print("Admin: created.")
    elif password:
        admin.password_hash = hash_password(password)
        admin.must_change_password = True
        db.session.commit()
        print("Admin: password updated.")
    else:
        print("Admin: already exists. Set SEED_ADMIN_PASSWORD to reset its password.")
        return

    # loop for apply all division
    for div_data in DIVISIONS:
        division = Division.query.filter_by(code=div_data["code"]).first()
        if division is None:
            continue;

        membership = UserDivision.query.filter_by(
          user_id=admin.id, division_id=division.id
        ).first()

        if membership is None:
          db.session.add(
              UserDivision(
                  user_id=admin.id,
                  division_id=division.id,
                  role="DIVISION_ADMIN"
              )
          )
          db.session.commit()
          print(f"Admin: linked to the {div_data['code']} division.")


def seed_database() -> None:
    app = create_app()

    with app.app_context():
        if os.environ.get("RESET_DB") == "true":
            print("Resetting database: Delete all table...")
            db.drop_all()
            print("Recreate the table")
            db.create_all()
            print("Database successfully reset")

        seed_divisions()
        seed_admin()
        seed_division_settings()

    print("Seeding finished.")


if __name__ == "__main__":
    seed_database()
