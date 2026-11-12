import uuid
from datetime import datetime, timezone

from werkzeug.exceptions import Conflict, UnprocessableEntity

from app import db
from app.models.promo import Promo, PromoEntri
from app.utils.money import calculate_dpp, normalize_promo_code


class PromoService:
    @staticmethod
    def create_master_promo(data: dict, user_id: uuid.UUID) -> Promo:
        """Mendaftarkan Master Promo baru (Resep) dari input manual atau scan."""
        division_id = data.get("division_id")
        kode_promo = data.get("kode_promo")
        jenis_promo = data.get("jenis_promo")

        if not all([division_id, kode_promo, jenis_promo]):
            raise UnprocessableEntity(
                "division_id, kode_promo, dan jenis_promo wajib diisi."
            )

        kode_norm = normalize_promo_code(kode_promo)

        existing = (
            db.session.query(Promo)
            .filter_by(division_id=division_id, kode_promo_norm=kode_norm)
            .first()
        )

        if existing:
            raise Conflict(f"Kode promo '{kode_promo}' sudah terdaftar di divisi ini.")

        budget_gross = data.get("budget_gross")
        budget_dpp = None
        is_ppn = data.get("is_ppn_included", True)
        ppn_rate = data.get("ppn_rate", 11.0)

        if budget_gross is not None and budget_gross > 0:
            budget_dpp = calculate_dpp(budget_gross, is_ppn, ppn_rate)

        # FR-05: Penanganan Periode (MONTH vs RANGE)
        periode_type = data.get("periode_type", "MONTH")

        new_promo = Promo(
            division_id=division_id,
            jenis_promo=jenis_promo,
            kode_promo=kode_promo,
            kode_promo_norm=kode_norm,
            nama_promo=data.get("nama_promo", "-"),
            periode_type=periode_type,
            periode_month=data.get("periode_month"),
            periode_start=data.get("periode_start"),
            periode_end=data.get("periode_end"),
            budget_gross=budget_gross,
            is_ppn_included=is_ppn,
            ppn_rate=ppn_rate,
            budget_dpp=budget_dpp,
            is_claimable=data.get("is_claimable", True),
            status=data.get("status", "DRAFT"),
            created_by=user_id,
        )

        db.session.add(new_promo)
        db.session.flush()
        return new_promo

    @staticmethod
    def search_master(division_id: uuid.UUID, query: str = "", jenis: str = ""):
        """Pencarian Typeahead untuk dropdown form input manual."""
        stmt = db.session.query(Promo).filter_by(division_id=division_id)

        if jenis:
            stmt = stmt.filter_by(jenis_promo=jenis)

        if query:
            q_norm = normalize_promo_code(query)
            stmt = stmt.filter(
                (Promo.kode_promo_norm.ilike(f"%{q_norm}%"))
                | (Promo.nama_promo.ilike(f"%{query}%"))
            )

        return stmt.order_by(Promo.created_at.desc()).limit(20).all()
