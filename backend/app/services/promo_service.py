import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Tuple

from werkzeug.exceptions import Conflict, Forbidden, NotFound, UnprocessableEntity

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimProgram
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.setting import PphRate
from app.services.budget_service import (
    budget_summary,
    estimate_entri_dpp_for_budget,
    get_budget_usage,
    get_claim_usage_for_promos,
    get_promo_entri_stats,
    sync_auto_promo_budget,
    sync_promo_visibility,
    validate_entri_budget,
    visibility_status_for,
)
from app.services.setting_service import (
    get_default_pph_rate,
    get_effective_ppn_rate,
    validate_ppn_type_for_division,
)
from app.utils.money import (
    ALLOWED_PPN_TYPES,
    budget_gross_from_tax_breakdown,
    calculate_claim_from_dpp,
    calculate_dpp,
    calculate_tax_breakdown,
    is_ppn_inclusive_type,
    normalize_promo_code,
    quantize_money,
)


def _to_date(value):
    # draft menyimpan tanggal sebagai string ISO
    if value is None or isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def resolve_pph_choice(
    raw_pph_rate_id,
    fallback_default: bool = True,
    allow_inactive_id: Optional[uuid.UUID] = None,
) -> Tuple[Optional[uuid.UUID], Decimal]:
    """Resolve pph_rate_id from request/draft into (id, quantized_rate)."""
    if raw_pph_rate_id not in (None, ""):
        try:
            rate_uuid = (
                raw_pph_rate_id
                if isinstance(raw_pph_rate_id, uuid.UUID)
                else uuid.UUID(str(raw_pph_rate_id))
            )
        except ValueError as exc:
            raise UnprocessableEntity("Format pph_rate_id tidak valid.") from exc

        item = db.session.get(PphRate, rate_uuid)
        if not item:
            raise UnprocessableEntity("Tarif PPh tidak ditemukan.")
        if not item.is_active and allow_inactive_id != item.id:
            raise UnprocessableEntity(f"Tarif PPh '{item.name}' sudah nonaktif.")
        return item.id, quantize_money(item.rate)

    if fallback_default:
        default_item = get_default_pph_rate()
        if default_item is not None:
            return default_item.id, quantize_money(default_item.rate)

    return None, Decimal("0.00")


def resolve_ppn_type_input(
    raw_ppn_type,
    is_ppn_included_fallback: Optional[bool] = None,
    default: str = "PPN_KELUARAN",
) -> str:
    if raw_ppn_type not in (None, ""):
        clean = str(raw_ppn_type).strip().upper()
        if clean not in ALLOWED_PPN_TYPES:
            raise UnprocessableEntity(f"Jenis PPN tidak valid: {raw_ppn_type}")
        return clean
    if is_ppn_included_fallback is not None:
        return "PPN_MASUKAN" if bool(is_ppn_included_fallback) else "PPN_KELUARAN"
    return default


def compute_entri_tax_fields(
    division_id: uuid.UUID,
    jenis_promo: str,
    nominal_dec: Decimal,
    raw_ppn_type=None,
    raw_pph_rate_id=None,
    ppn_rate_override: Optional[Decimal] = None,
    force_ppn_type_when_off_invoice: bool = False,
    allow_inactive_pph_id: Optional[uuid.UUID] = None,
) -> dict:
    """Compute centralized tax snapshot fields for PromoEntri.

    OFF_INVOICE entries from manual/AI scan start with ppn_type=None until Admin approval.
    """
    ppn_rate_dec = (
        quantize_money(ppn_rate_override)
        if ppn_rate_override is not None
        else get_effective_ppn_rate(division_id)
    )
    pph_id, pph_rate_dec = resolve_pph_choice(
        raw_pph_rate_id,
        fallback_default=True,
        allow_inactive_id=allow_inactive_pph_id,
    )

    if jenis_promo == "OFF_INVOICE" and not force_ppn_type_when_off_invoice and raw_ppn_type in (None, ""):
        pph_amt = quantize_money(nominal_dec * pph_rate_dec / Decimal("100"))
        return {
            "ppn_type": None,
            "is_ppn_included": False,
            "ppn_rate": float(ppn_rate_dec),
            "dpp_amount": float(nominal_dec),
            "ppn_amount": 0.0,
            "pph_rate_id": pph_id,
            "pph_rate": float(pph_rate_dec),
            "pph_amount": float(pph_amt),
        }

    ppn_type = resolve_ppn_type_input(raw_ppn_type, default="PPN_KELUARAN")
    validate_ppn_type_for_division(ppn_type, division_id)
    bd = calculate_tax_breakdown(nominal_dec, ppn_type, ppn_rate_dec, pph_rate_dec)
    return {
        "ppn_type": ppn_type,
        "is_ppn_included": is_ppn_inclusive_type(ppn_type),
        "ppn_rate": float(ppn_rate_dec),
        "dpp_amount": float(bd.dpp),
        "ppn_amount": float(bd.ppn_included_info),
        "pph_rate_id": pph_id,
        "pph_rate": float(pph_rate_dec),
        "pph_amount": float(bd.pph_amount),
    }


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

        ppn_type = resolve_ppn_type_input(
            data.get("ppn_type"),
            is_ppn_included_fallback=data.get("is_ppn_included"),
            default="PPN_KELUARAN",
        )
        validate_ppn_type_for_division(ppn_type, division_id)
        is_ppn = is_ppn_inclusive_type(ppn_type)

        if data.get("_force_ppn_rate") is not None:
            ppn_rate_dec = quantize_money(data["_force_ppn_rate"])
        else:
            ppn_rate_dec = get_effective_ppn_rate(division_id)
        ppn_rate = float(ppn_rate_dec)

        pph_fallback_default = bool(data.get("_pph_fallback_default", True))
        pph_rate_id, pph_rate_dec = resolve_pph_choice(
            data.get("pph_rate_id"), fallback_default=pph_fallback_default
        )
        pph_rate = float(pph_rate_dec)

        budget_gross = data.get("budget_gross")
        budget_dpp = data.get("budget_dpp")

        has_gross = (
            budget_gross is not None
            and str(budget_gross).strip() != ""
            and float(budget_gross) > 0
        )
        has_dpp = (
            budget_dpp is not None
            and str(budget_dpp).strip() != ""
            and float(budget_dpp) > 0
        )

        ppn_amount_val = None
        pph_amount_val = None

        if has_dpp and not has_gross:
            bd = calculate_claim_from_dpp(budget_dpp, ppn_type, ppn_rate_dec, pph_rate_dec)
            budget_dpp = float(bd.dpp)
            budget_gross = float(budget_gross_from_tax_breakdown(bd))
            ppn_amount_val = float(bd.ppn_included_info)
            pph_amount_val = float(bd.pph_amount)
        elif has_gross and has_dpp:
            if is_ppn_inclusive_type(ppn_type):
                bd = calculate_tax_breakdown(budget_gross, ppn_type, ppn_rate_dec, pph_rate_dec)
                budget_gross = float(budget_gross_from_tax_breakdown(bd))
                budget_dpp = float(bd.dpp)
            else:
                bd = calculate_claim_from_dpp(budget_dpp, ppn_type, ppn_rate_dec, pph_rate_dec)
                budget_dpp = float(bd.dpp)
                budget_gross = float(budget_gross_from_tax_breakdown(bd))
            ppn_amount_val = float(bd.ppn_included_info)
            pph_amount_val = float(bd.pph_amount)
        elif has_gross:
            bd = calculate_tax_breakdown(budget_gross, ppn_type, ppn_rate_dec, pph_rate_dec)
            budget_dpp = float(bd.dpp)
            budget_gross = float(budget_gross_from_tax_breakdown(bd))
            ppn_amount_val = float(bd.ppn_included_info)
            pph_amount_val = float(bd.pph_amount)
        else:
            budget_gross = None
            budget_dpp = None

        periode_type = data.get("periode_type", "MONTH")
        allow_multi_entri = bool(data.get("allow_multi_entri", False))
        raw_max_entri = data.get("max_entri")
        if allow_multi_entri:
            if raw_max_entri in (None, ""):
                max_entri = None
            else:
                max_entri = int(raw_max_entri)
                if max_entri < 1:
                    raise UnprocessableEntity("Maksimal entri minimal harus 1.")
        else:
            max_entri = 1

        if "is_budget_locked" in data and data.get("is_budget_locked") is not None:
            is_budget_locked = bool(data["is_budget_locked"])
        else:
            is_budget_locked = bool(budget_gross is not None and budget_gross > 0)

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
            ppn_type=ppn_type,
            ppn_rate=ppn_rate,
            budget_dpp=budget_dpp,
            ppn_amount=ppn_amount_val,
            pph_rate_id=pph_rate_id,
            pph_rate=pph_rate,
            pph_amount=pph_amount_val,
            is_claimable=data.get("is_claimable", True),
            allow_multi_entri=allow_multi_entri,
            max_entri=max_entri,
            is_budget_locked=is_budget_locked,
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
    def get_or_create_auto_promo(
        data: dict,
        initial_nominal,
        user_id: uuid.UUID,
    ) -> tuple[Promo, bool]:
        """Find Promo by normalized code, or auto-create an unlocked 1-entry promo from first entry."""
        kode_norm = normalize_promo_code(data.get("kode_promo"))
        existing = (
            db.session.query(Promo)
            .filter_by(division_id=data["division_id"], kode_promo_norm=kode_norm)
            .first()
        )
        if existing:
            return existing, False

        jenis = data.get("jenis_promo") or "OFF_INVOICE"
        ppn_type = data.get("ppn_type") or (
            "PPN_KELUARAN"
            if jenis == "OFF_INVOICE"
            else resolve_ppn_type_input(
                None,
                is_ppn_included_fallback=data.get("is_ppn_included"),
                default="PPN_KELUARAN",
            )
        )
        validate_ppn_type_for_division(ppn_type, data["division_id"])
        auto_payload = {
            "division_id": data["division_id"],
            "kode_promo": data.get("kode_promo"),
            "jenis_promo": jenis,
            "nama_promo": data.get("nama_promo") or "-",
            "periode_type": data.get("periode_type") or "MONTH",
            "periode_month": data.get("periode_month"),
            "periode_start": data.get("periode_start"),
            "periode_end": data.get("periode_end"),
            "ppn_type": ppn_type,
            "pph_rate_id": data.get("pph_rate_id"),
            "budget_gross": initial_nominal,
            "is_budget_locked": False,
            "allow_multi_entri": bool(data.get("allow_multi_entri", False)),
            "max_entri": data.get("max_entri", 1),
        }
        promo = PromoService.create_master_promo(auto_payload, user_id)
        PromoService.log_audit("promo", promo.id, "CREATE", user_id, data["division_id"])
        return promo, True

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

        nominal_dec = quantize_money(nominal)
        promo_data = {
            "division_id": division_id,
            "kode_promo": kode_promo,
            "jenis_promo": draft.get("jenis_promo") or "OFF_INVOICE",
            "nama_promo": draft.get("nama_promo") or "-",
            "periode_type": draft.get("periode_type") or "MONTH",
            "periode_month": draft.get("periode_month"),
            "periode_start": draft.get("periode_start"),
            "periode_end": draft.get("periode_end"),
            "ppn_type": draft.get("ppn_type"),
            "pph_rate_id": draft.get("pph_rate_id"),
        }
        promo, _created = PromoService.get_or_create_auto_promo(
            promo_data, nominal_dec, user_id
        )

        tax_fields = compute_entri_tax_fields(
            division_id=division_id,
            jenis_promo=promo.jenis_promo,
            nominal_dec=nominal_dec,
            raw_ppn_type=None if promo.jenis_promo == "OFF_INVOICE" else (draft.get("ppn_type") or promo.ppn_type),
            raw_pph_rate_id=draft.get("pph_rate_id") or promo.pph_rate_id,
        )

        # Legacy draft fallback if explicit pph_amount was supplied without pph_rate_id
        if draft.get("pph_rate_id") in (None, "") and draft.get("pph_amount") not in (None, ""):
            pph_amt_dec = quantize_money(draft.get("pph_amount"))
            if pph_amt_dec < Decimal("0.00"):
                raise ValueError("Nominal PPh tidak boleh negatif.")
            tax_fields["pph_amount"] = float(pph_amt_dec)

        dpp_to_validate = estimate_entri_dpp_for_budget(
            promo,
            nominal_dec,
            tax_fields["ppn_type"],
            tax_fields["dpp_amount"],
            Decimal(str(tax_fields["pph_rate"])),
        )
        validate_entri_budget(promo.id, dpp_to_validate)

        entri = PromoEntri(
            promo_id=promo.id,
            division_id=division_id,
            outlet_name=draft.get("outlet_name"),
            no_dokumen=draft.get("no_dokumen"),
            tgl_dokumen=_to_date(draft.get("tgl_dokumen")),
            periode_month=draft.get("periode_month"),
            nominal=float(nominal_dec),
            is_ppn_included=tax_fields["is_ppn_included"],
            ppn_type=tax_fields["ppn_type"],
            ppn_rate=tax_fields["ppn_rate"],
            dpp_amount=tax_fields["dpp_amount"],
            ppn_amount=tax_fields["ppn_amount"],
            kriteria=draft.get("kriteria") or "UMUM",
            source=source,
            status=status,
            pph_rate_id=tax_fields["pph_rate_id"],
            pph_rate=tax_fields["pph_rate"],
            pph_amount=tax_fields["pph_amount"],
            confidence_min=None,
            provenance=draft.get("provenance") or {},
            created_by=user_id,
            submitted_at=datetime.now(timezone.utc) if status == "SUBMITTED" else None,
        )

        db.session.add(entri)
        db.session.flush()
        sync_auto_promo_budget(promo.id)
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

        pph_item = db.session.get(PphRate, promo.pph_rate_id) if promo.pph_rate_id else None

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
            **PromoService.serialize_master_promo(
                promo, summary, stats, pph_name=pph_item.name if pph_item else None
            ),
            "division_id": str(promo.division_id),
            "realisasi_allocations": realisasi_allocations,
            "claim_allocations": claim_allocations,
            "entri_list": entri_list,
        }

    @staticmethod
    def serialize_master_promo(
        promo: Promo,
        summary: dict,
        stats: dict,
        pph_name: Optional[str] = None,
    ) -> dict:
        """Serialize a Master Promo row with quota summaries, tax snapshot, and multi-entry rules."""
        if pph_name is None and promo.pph_rate_id:
            pph_obj = db.session.get(PphRate, promo.pph_rate_id)
            pph_name = pph_obj.name if pph_obj else None

        return {
            "id": str(promo.id),
            "kode_promo": promo.kode_promo,
            "nama_promo": promo.nama_promo,
            "jenis_promo": promo.jenis_promo,
            "periode_type": promo.periode_type,
            "periode_month": promo.periode_month,
            "periode_start": promo.periode_start.isoformat() if promo.periode_start else None,
            "periode_end": promo.periode_end.isoformat() if promo.periode_end else None,
            "is_ppn_included": bool(promo.is_ppn_included),
            "ppn_type": getattr(promo, "ppn_type", None) or (
                "PPN_MASUKAN" if promo.is_ppn_included else "PPN_KELUARAN"
            ),
            "ppn_rate": float(promo.ppn_rate if promo.ppn_rate is not None else 11.0),
            "ppn_amount": float(promo.ppn_amount) if getattr(promo, "ppn_amount", None) is not None else None,
            "pph_rate_id": str(promo.pph_rate_id) if getattr(promo, "pph_rate_id", None) else None,
            "pph_rate": float(promo.pph_rate) if getattr(promo, "pph_rate", None) is not None else 0.0,
            "pph_amount": float(promo.pph_amount) if getattr(promo, "pph_amount", None) is not None else None,
            "pph_name": pph_name,
            "budget_dpp": summary.get("budget_dpp")
            if summary.get("budget_dpp") is not None
            else (float(promo.budget_dpp) if promo.budget_dpp is not None else None),
            "budget_gross": summary["budget_gross"],
            "budget_soft": float(promo.budget_soft) if promo.budget_soft is not None else None,
            "budget_used": summary["budget_used"],
            "budget_remaining": summary["budget_remaining"],
            "realisasi_used": summary.get("realisasi_used"),
            "realisasi_remaining": summary.get("realisasi_remaining"),
            "claim_used": summary.get("claim_used", 0.0),
            "claim_remaining": summary.get("claim_remaining"),
            "entri_count": stats["entri_count"],
            "entri_active_total": stats["entri_active_total"],
            "is_claimable": promo.is_claimable,
            "allow_multi_entri": bool(getattr(promo, "allow_multi_entri", False)),
            "max_entri": getattr(promo, "max_entri", 1),
            "is_budget_locked": bool(getattr(promo, "is_budget_locked", False)),
            "status": promo.status,
            "is_hidden": bool(promo.is_hidden),
            "hidden_reason": promo.hidden_reason,
            "visibility_status": visibility_status_for(promo.status, bool(promo.is_hidden)),
            "created_at": promo.created_at.isoformat() if promo.created_at else None,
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
