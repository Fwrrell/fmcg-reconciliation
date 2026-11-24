import os
import sys
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + "/.."))

from app import create_app, db
from app.models import (
    Realisasi, RealisasiBaris,
    Claim, ClaimProgram, ClaimBaris, ClaimNoAlias, ClaimAlokasi,
    DivisionSetting
)

app = create_app()
with app.app_context():
    print("Creating tables for Tahap 3 & 4...")
    db.create_all()
    print("SUCCESS: Tables created successfully!")
