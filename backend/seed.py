from shutil import unregister_unpack_format
from sqlalchemy.dialects.postgresql.psycopg import AsyncAdapt_psycopg_cursor
from app import create_app, db
from app.models.user import AppUser, Division, UserDivision
from werkzeug.security import generate_password_hash


def seed_database():
    app = create_app()
    with app.app_context():
        print("Seeding Processing...")

        divisions_data = [
            {"code": "FFI", "label": "FFI", "principal": "FFI", "sort_order": 1},
            {
                "code": "FFI_HORECA",
                "label": "FFI Horeca",
                "principal": "FFI",
                "sort_order": 2,
            },
            {"code": "ULI", "label": "ULI", "principal": "ULI", "sort_order": 3},
            {"code": "UFS", "label": "UFS", "principal": "UFS", "sort_order": 4},
            {
                "code": "UNIPRO",
                "label": "UNIPRO",
                "principal": "UNIPRO",
                "sort_order": 5,
            },
            {
                "code": "KINO_MT",
                "label": "KINO MT",
                "principal": "KINO",
                "sort_order": 6,
            },
            {
                "code": "KINO_GT",
                "label": "KINO GT",
                "principal": "KINO",
                "sort_order": 7,
            },
            {
                "code": "KINO_PET",
                "label": "KINO PET",
                "principal": "KINO",
                "sort_order": 8,
            },
        ]

        if Division.query.count() == 0:
            for div in divisions_data:
                new_div = Division(**div)
                db.session.add(new_div)
            db.session.commit()
            print("Success! added 8 Division")
        else:
            print("Division has been added")

        if AppUser.query.filter_by(username="admin").first() is None:
            admin_user = AppUser(
                username="admin",
                email="admin@fmcg-rekon.local",
                full_name="Super Administrator",
                status="ACTIVE",
                is_admin=True,
                password_hash=generate_password_hash("admin123!")
            )
            db.session.add(admin_user)
            db.session.commit()
            print("Success! Main Admin Created (admin / admin123!)")

            first_div = Division.query.filter_by(code="FFI").first()
            if first_div:
                admin_membership = UserDivision(
                    user_id=admin_user.id,
                    division_id=first_div.id,
                    role="DIVISION_ADMIN"
                )
                db.session.add(admin_membership)
                db.session.commit()
                print("Success! linked Admin to FFI Division")
        else:
            print("Admin account already exist, user seeding skipped!")

    print("Seeding Completed!")

if __name__ == "__main__":
    seed_database()
