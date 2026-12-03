import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from werkzeug.exceptions import Conflict, Forbidden, NotFound, UnprocessableEntity

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimProgram
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.services.budget_service import (
    budget_summary,
    get_budget_usage,
    get_claim_usage_for_promos,
    get_promo_entri_stats,
    sync_promo_visibility,
    validate_entri_budget,
    visibility_status_for,
)
from app.utils.money import calculate_dpp, normalize_promo_code, quantize_money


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
        budget_dpp = data.get("budget_dpp")
        is_ppn = bool(data.get("is_ppn_included", True))
        ppn_rate = float(data.get("ppn_rate", 11.0) or 11.0)

        if budget_gross is not None and float(budget_gross) > 0:
            budget_gross = float(quantize_money(budget_gross))
            budget_dpp = calculate_dpp(budget_gross, is_ppn, ppn_rate)
        elif budget_dpp is not None and float(budget_dpp) > 0:
            # UI modal submits budget_dpp directly; derive budget_gross so quota checks activate.
            dpp_dec = quantize_money(budget_dpp)
            budget_dpp = float(dpp_dec)
            if is_ppn:
                gross_dec = quantize_money(
                    dpp_dec * (Decimal("1") + Decimal(str(ppn_rate)) / Decimal("100"))
                )
            else:
                gross_dec = dpp_dec
            budget_gross = float(gross_dec)
        else:
            budget_gross = None
            budget_dpp = None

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

        validate_entri_budget(promo.id, quantize_money(nominal))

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
        sync_promo_visibility([promo.id])
        return entri

    @staticmethod
    def get_master_promo_detail(promo_id: uuid.UUID, user) -> dict:
        """Return master promo details with realisasi, claim, and entri allocations."""
        promo = db.session.get(Promo, promo_id)
        if not promo:
            raise NotFound("Master promo tidak ditemukan.")

        user_divisions = [m.division_id for m in user.division_memberships]
        if not user.is_admin and promo.division_id not in user_divisions and promo.division_id != user.last_division_id:
            raise Forbidden("Anda tidak memiliki akses ke divisi promo ini.")

        usage_map = get_budget_usage([promo.id])
        claim_map = get_claim_usage_for_promos([promo.id])
        stats_map = get_promo_entri_stats([promo.id])

        used = usage_map.get(promo.id, Decimal("0.00"))
        claim_used = claim_map.get(promo.id, Decimal("0.00"))
        summary = budget_summary(promo, used, claim_used=claim_used)
        stats = stats_map.get(promo.id, {"entri_count": 0, "entri_active_total": 0.0})

        real_rows = (
            db.session.query(RealisasiProgram, Realisasi)
            .join(Realisasi, RealisasiProgram.realisasi_id == Realisasi.id)
            .filter(RealisasiProgram.promo_id == promo.id)
            .order_by(Realisasi.created_at.desc())
            .all()
        )
        realisasi_allocations = [
            {
                "id": str(r.id),
                "no_dokumen": r.no_nd or f"REAL-{str(r.id)[:8].upper()}",
                "periode_month": r.periode_month,
                "kategori": r.kategori,
                "sumber": r.sumber,
                "tgl_input": r.tgl_input.isoformat() if r.tgl_input else None,
                "nominal": float(rp.nominal),
                "total_bruto": float(r.total_bruto),
                "status": r.status,
                "is_hidden": bool(r.is_hidden),
                "visibility_status": visibility_status_for(r.status, bool(r.is_hidden)),
            }
            for rp, r in real_rows
        ]

        claim_rows = (
            db.session.query(ClaimProgram, Claim)
            .join(Claim, ClaimProgram.claim_id == Claim.id)
            .filter(ClaimProgram.promo_id == promo.id)
            .order_by(Claim.created_at.desc())
            .all()
        )
        claim_allocations = [
            {
                "id": str(c.id),
                "no_claim": c.no_claim,
                "tgl_claim": c.tgl_claim.isoformat() if c.tgl_claim else None,
                "nominal": float(cp.nominal),
                "total_claim": float(c.total_claim),
                "status": c.status,
                "principal_status": c.principal_status,
                "is_hidden": bool(c.is_hidden),
                "visibility_status": visibility_status_for(c.status, bool(c.is_hidden)),
            }
            for cp, c in claim_rows
        ]

        rolled_entri_ids = {
            row[0]
            for row in db.session.query(RealisasiBaris.promo_entri_id)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(
                RealisasiBaris.promo_entri_id.isnot(None),
                Realisasi.status.in_(("DRAFT", "SUBMITTED", "APPROVED")),
            )
            .all()
        }
        entri_rows = (
            db.session.query(PromoEntri)
            .filter(PromoEntri.promo_id == promo.id)
            .order_by(PromoEntri.created_at.desc())
            .all()
        )
        entri_list = [
            {
                "id": str(e.id),
                "no_dokumen": e.no_dokumen,
                "outlet_name": e.outlet_name,
                "tgl_dokumen": e.tgl_dokumen.isoformat() if e.tgl_dokumen else None,
                "nominal": float(e.nominal),
                "status": e.status,
                "source": e.source,
                "is_realized": e.id in rolled_entri_ids,
                "is_hidden": bool(e.is_hidden),
                "visibility_status": visibility_status_for(e.status, bool(e.is_hidden)),
            }
            for e in entri_rows
        ]

        return {
            "id": str(promo.id),
            "division_id": str(promo.division_id),
            "kode_promo": promo.kode_promo,
            "nama_promo": promo.nama_promo,
            "jenis_promo": promo.jenis_promo,
            "periode_type": promo.periode_type,
            "periode_month": promo.periode_month,
            "periode_start": promo.periode_start.isoformat() if promo.periode_start else None,
            "periode_end": promo.periode_end.isoformat() if promo.periode_end else None,
            "is_ppn_included": bool(promo.is_ppn_included),
            "ppn_rate": float(promo.ppn_rate or 11.0),
            "budget_dpp": float(promo.budget_dpp) if promo.budget_dpp is not None else None,
            "budget_gross": summary["budget_gross"],
            "budget_soft": float(promo.budget_soft) if promo.budget_soft is not None else None,
            "budget_used": summary["budget_used"],
            "budget_remaining": summary["budget_remaining"],
            "claim_used": summary.get("claim_used", 0.0),
            "claim_remaining": summary.get("claim_remaining"),
            "entri_count": stats["entri_count"],
            "entri_active_total": stats["entri_active_total"],
            "is_claimable": promo.is_claimable,
            "status": promo.status,
            "is_hidden": bool(promo.is_hidden),
            "hidden_reason": promo.hidden_reason,
            "visibility_status": visibility_status_for(promo.status, bool(promo.is_hidden)),
            "created_at": promo.created_at.isoformat() if promo.created_at else None,
            "realisasi_allocations": realisasi_allocations,
            "claim_allocations": claim_allocations,
            "entri_list": entri_list,
        }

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
