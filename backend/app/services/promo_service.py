import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from werkzeug.exceptions import Conflict, UnprocessableEntity

from app import db
from app.models.audit import PromoAudit
from app.models.promo import Promo, PromoEntri
from app.utils.money import calculate_dpp, normalize_promo_code


def _to_date(value):
    # draft menyimpan tanggal sebagai string ISO
    if value is None or isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _compute_pph(gross: float, is_ppn_included: bool, ppn_rate: float, pph_rate: float) -> float:
    """Hitung PPh dari gross.

    DPP = gross / (1 + PPN/100) bila PPN sudah termasuk; DPP = gross bila belum.
    PPh = DPP * pph_rate / 100, dibulatkan 2 desimal.
    """
    dpp = Decimal(str(gross)) / (Decimal("1") + Decimal(str(ppn_rate)) / Decimal("100")) \
        if is_ppn_included \
        else Decimal(str(gross))
    pph = (dpp * Decimal(str(pph_rate)) / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(pph)


class PromoService:
    @staticmethod
    def log_audit(
        entity,
        entity_id,
        action,
        actor_id,
        division_id=None,
        field=None,
        old_value=None,
        new_value=None,
    ):
        db.session.add(
            PromoAudit(
                ts=datetime.now(timezone.utc),
                entity=entity,
                entity_id=entity_id,
                action=action,
                field=field,
                old_value=None if old_value is None else str(old_value),
                new_value=None if new_value is None else str(new_value),
                actor_id=actor_id,
                division_id=division_id,
            )
        )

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

        periode_type = data.get("periode_type", "MONTH")

        new_promo = Promo(
            division_id=division_id,
            jenis_promo=jenis_promo,
            kode_promo=kode_promo,
            kode_promo_norm=kode_norm,
            nama_promo=data.get("nama_promo", "-"),
            periode_type=periode_type,
            periode_month=data.get("periode_month"),
            periode_start=_to_date(data.get("periode_start")),
            periode_end=_to_date(data.get("periode_end")),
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
    def get_or_create_promo(data: dict, user_id: uuid.UUID) -> Promo:
        """Ambil master promo berdasarkan kode, buat kalau belum ada."""
        kode_norm = normalize_promo_code(data.get("kode_promo"))
        existing = (
            db.session.query(Promo)
            .filter_by(division_id=data["division_id"], kode_promo_norm=kode_norm)
            .first()
        )
        if existing:
            return existing
        return PromoService.create_master_promo(data, user_id)

    @staticmethod
    def create_entri_from_draft(draft: dict, division_id, user_id, source="SCAN", status="SUBMITTED"):
        """Ubah draft hasil scan menjadi Master Promo + Entri Promo.

        Melempar ValueError kalau data wajib tidak lengkap.
        """
        kode_promo = draft.get("kode_promo")
        nominal = draft.get("nominal")

        if not kode_promo:
            raise ValueError("Kode promo belum ada.")
        if not nominal or float(nominal) <= 0:
            raise ValueError("Nominal belum valid.")

        promo_data = {
            "division_id": division_id,
            "kode_promo": kode_promo,
            "jenis_promo": draft.get("jenis_promo") or "OFF_INVOICE",
            "nama_promo": draft.get("nama_promo") or "-",
            "periode_type": draft.get("periode_type") or "MONTH",
            "periode_month": draft.get("periode_month"),
            "periode_start": draft.get("periode_start"),
            "periode_end": draft.get("periode_end"),
        }
        promo = PromoService.get_or_create_promo(promo_data, user_id)

        pph_rate = draft.get("pph_rate")
        if pph_rate is None or pph_rate == "":
            pph_rate = 2.0
        pph_amount = draft.get("pph_amount")
        if pph_amount == "":
            pph_amount = None

        # Compute pph_amount when rate is available but amount is not
        if pph_rate is not None and pph_amount is None:
            is_ppn = draft.get("is_ppn_included", True)
            ppn_rate = float(draft.get("ppn_rate", 11.0) or 11.0)
            pph_amount = _compute_pph(float(nominal), bool(is_ppn), ppn_rate, float(pph_rate))

        entri = PromoEntri(
            promo_id=promo.id,
            division_id=division_id,
            outlet_name=draft.get("outlet_name"),
            no_dokumen=draft.get("no_dokumen"),
            tgl_dokumen=_to_date(draft.get("tgl_dokumen")),
            periode_month=draft.get("periode_month"),
            nominal=nominal,
            is_ppn_included=draft.get("is_ppn_included", True),
            kriteria=draft.get("kriteria") or "UMUM",
            source=source,
            status=status,
            pph_rate=float(pph_rate) if pph_rate is not None else None,
            pph_amount=float(pph_amount) if pph_amount is not None else None,
            confidence_min=None,
            provenance=draft.get("provenance") or {},
            created_by=user_id,
            submitted_at=datetime.now(timezone.utc) if status == "SUBMITTED" else None,
        )

        db.session.add(entri)
        db.session.flush()
        return entri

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
