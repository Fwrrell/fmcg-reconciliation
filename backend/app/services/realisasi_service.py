import io
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import or_

from app import db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiNd, RealisasiProgram
from app.models.user import AppUser
from app.services.budget_service import (
    BUDGET_TOLERANCE,
    get_budget_errors,
    get_entri_usage_breakdown,
    get_realisasi_claim_usage,
    realisasi_amount_to_dpp,
    sync_entri_visibility,
    sync_promo_visibility,
    sync_realisasi_visibility,
    validate_budget,
    visibility_status_for,
)
from app.utils.money import quantize_money


def _clean_optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned else None


def _parse_optional_money(
    value: Any,
    field_name: str,
    allow_negative: bool = False,
) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    try:
        dec = quantize_money(value)
    except Exception as exc:
        raise ValueError(f"Format nominal {field_name} tidak valid.") from exc
    if not allow_negative and dec < Decimal("0.00"):
        raise ValueError(f"Nominal {field_name} tidak boleh bernilai negatif.")
    return dec


def _parse_optional_iso_date(value: Any, field_name: str) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    cleaned = str(value).strip()
    if not cleaned:
        return None
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Format {field_name} tidak valid (gunakan YYYY-MM-DD).") from exc


def _serialize_nd_item(item: RealisasiNd) -> Dict[str, Any]:
    return {
        "id": str(item.id),
        "no_nd": item.no_nd,
        "nilai_pembanding": (
            float(quantize_money(item.nilai_pembanding))
            if item.nilai_pembanding is not None
            else None
        ),
        "nomor_faktur": getattr(item, "nomor_faktur", None),
        "tanggal_pelunasan_nd": (
            item.tanggal_pelunasan_nd.isoformat()
            if getattr(item, "tanggal_pelunasan_nd", None)
            else None
        ),
        "rupiah_pelunasan_nd": (
            float(quantize_money(item.rupiah_pelunasan_nd))
            if getattr(item, "rupiah_pelunasan_nd", None) is not None
            else None
        ),
        "catatan": item.catatan,
    }


def _summarize_pembanding(
    r: Realisasi,
    baris_items: List[RealisasiBaris],
    nd_items: Optional[List[RealisasiNd]] = None,
) -> Dict[str, Any]:
    """Compute comparison totals from baris, multi ND items, then header."""
    if nd_items is None:
        nd_items = list(r.nd_items or [])

    baris_with_comp = [b for b in baris_items if b.nilai_pembanding is not None]
    if baris_with_comp:
        total_pembanding = sum(
            (b.nilai_pembanding for b in baris_with_comp if b.nilai_pembanding is not None),
            Decimal("0.00"),
        )
        selisih = sum(
            (b.nilai_realisasi - b.nilai_pembanding for b in baris_with_comp if b.nilai_pembanding is not None),
            Decimal("0.00"),
        )
        has_pembanding = True
    elif nd_items:
        nd_values = [
            n.nilai_pembanding for n in nd_items if n.nilai_pembanding is not None
        ]
        if nd_values:
            total_pembanding = sum(nd_values, Decimal("0.00"))
            selisih = r.total_bruto - total_pembanding
            has_pembanding = True
        else:
            total_pembanding = Decimal("0.00")
            selisih = Decimal("0.00")
            has_pembanding = False
    elif r.total_pembanding is not None:
        total_pembanding = r.total_pembanding
        selisih = r.total_bruto - r.total_pembanding
        has_pembanding = True
    else:
        total_pembanding = Decimal("0.00")
        selisih = Decimal("0.00")
        has_pembanding = False

    nd_list: List[str] = []
    seen_nd: set[str] = set()
    for raw_no_nd in (
        r.no_nd,
        *(item.no_nd for item in nd_items),
        *(b.no_nd for b in baris_items),
    ):
        cleaned = _clean_optional_str(raw_no_nd)
        if cleaned and cleaned.casefold() not in seen_nd:
            seen_nd.add(cleaned.casefold())
            nd_list.append(cleaned)

    if not nd_list:
        no_nd_display: Optional[str] = None
    elif len(nd_list) == 1:
        no_nd_display = nd_list[0]
    else:
        no_nd_display = f"{nd_list[0]} (+{len(nd_list) - 1})"

    pelunasan_values = [
        n.rupiah_pelunasan_nd
        for n in nd_items
        if getattr(n, "rupiah_pelunasan_nd", None) is not None
    ]
    total_pelunasan_nd = quantize_money(sum(pelunasan_values, Decimal("0.00")))

    return {
        "no_nd": no_nd_display,
        "header_no_nd": r.no_nd,
        "header_total_pembanding": (
            float(quantize_money(r.total_pembanding))
            if r.total_pembanding is not None
            else None
        ),
        "nd_list": nd_list,
        "nd_items": [_serialize_nd_item(item) for item in nd_items],
        "has_pembanding": has_pembanding,
        "total_pembanding": float(quantize_money(total_pembanding)) if has_pembanding else None,
        "has_pelunasan_nd": bool(pelunasan_values),
        "total_rupiah_pelunasan_nd": float(total_pelunasan_nd),
        "selisih": float(quantize_money(selisih)),
    }


def _entry_dpp_share(entry: PromoEntri, nominal_share: Decimal) -> Decimal:
    entri_nom = Decimal(str(entry.nominal or 0))
    entri_dpp = (
        Decimal(str(entry.dpp_amount))
        if getattr(entry, "dpp_amount", None) is not None
        else entri_nom
    )
    if entri_nom > Decimal("0") and entri_dpp != entri_nom:
        return quantize_money(nominal_share * entri_dpp / entri_nom)
    return quantize_money(nominal_share)


def _serialize_program(rp: RealisasiProgram) -> Dict[str, Any]:
    p = rp.promo
    return {
        "id": str(rp.id),
        "promo_id": str(rp.promo_id),
        "kode_promo": p.kode_promo if p else None,
        "nama_promo": p.nama_promo if p else None,
        "nominal": float(rp.nominal),
        "is_primary": rp.is_primary,
    }


class RealisasiService:
    @staticmethod
    def log_audit(
        entity_id: uuid.UUID,
        action: str,
        actor_id: uuid.UUID,
        division_id: uuid.UUID,
        old_val: Optional[Dict] = None,
        new_val: Optional[Dict] = None,
    ) -> None:
        audit = PromoAudit(
            division_id=division_id,
            actor_id=actor_id,
            entity="realisasi",
            entity_id=entity_id,
            action=action,
            detail={"old": old_val, "new": new_val} if (old_val or new_val) else None,
        )
        db.session.add(audit)

    @staticmethod
    def list_realisasi(
        division_id: uuid.UUID,
        promo_id: Optional[uuid.UUID] = None,
        periode_month: Optional[str] = None,
        status: Optional[str] = None,
        kategori: Optional[str] = None,
        sumber: Optional[str] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        query = Realisasi.query.filter_by(division_id=division_id)

        if promo_id:
            query = query.filter_by(promo_id=promo_id)
        if periode_month:
            query = query.filter_by(periode_month=periode_month)
        if status == "HIDDEN":
            query = query.filter(Realisasi.is_hidden.is_(True))
        elif status:
            query = query.filter_by(status=status)
            if not q:
                query = query.filter(Realisasi.is_hidden.is_(False))
        elif not q:
            query = query.filter(Realisasi.is_hidden.is_(False))
        if kategori:
            query = query.filter_by(kategori=kategori)
        if sumber:
            query = query.filter_by(sumber=sumber)

        if q:
            term = f"%{q.strip()}%"
            query = query.join(Promo, Realisasi.promo_id == Promo.id).filter(
                or_(
                    Promo.kode_promo.ilike(term),
                    Promo.nama_promo.ilike(term),
                    Realisasi.no_nd.ilike(term),
                    Realisasi.baris.any(RealisasiBaris.no_nd.ilike(term)),
                    Realisasi.nd_items.any(
                        or_(
                            RealisasiNd.no_nd.ilike(term),
                            RealisasiNd.nomor_faktur.ilike(term),
                        )
                    ),
                )
            )

        total = query.count()
        items = (
            query.order_by(Realisasi.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

        # Collect user labels for created_by / approved_by
        user_map = {
            u.id: (u.full_name or u.username)
            for u in db.session.query(AppUser).all()
        }
        claimed_map = get_realisasi_claim_usage([r.id for r in items])

        data = []
        for r in items:
            p = r.promo
            baris_list = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
            pembanding_info = _summarize_pembanding(r, baris_list)
            claimed = claimed_map.get(r.id, Decimal("0.00"))
            claim_remaining = max(Decimal("0.00"), Decimal(str(r.total_bruto)) - claimed)

            programs = [_serialize_program(rp) for rp in r.programs]

            data.append({
                "id": str(r.id),
                "division_id": str(r.division_id),
                "promo_id": str(r.promo_id),
                "kode_promo": p.kode_promo if p else None,
                "nama_promo": p.nama_promo if p else None,
                "periode_month": r.periode_month,
                "tgl_input": r.tgl_input.isoformat() if r.tgl_input else None,
                "kategori": r.kategori,
                "sumber": r.sumber,
                "total_bruto": float(r.total_bruto),
                "total_claimed": float(claimed),
                "claim_remaining": float(claim_remaining),
                "porsi_principal": float(r.porsi_principal),
                "porsi_distributor": float(r.porsi_distributor),
                "dpp": float(r.dpp) if r.dpp is not None else None,
                "ppn_amount": float(r.ppn_amount) if r.ppn_amount is not None else None,
                "pph_amount": float(r.pph_amount) if r.pph_amount is not None else None,
                "total_net": float(r.total_net) if r.total_net is not None else None,
                "has_baris": r.has_baris,
                "is_claimable": r.is_claimable,
                "is_locked": r.is_locked,
                "status": r.status,
                "is_hidden": bool(r.is_hidden),
                "hidden_reason": r.hidden_reason,
                "visibility_status": visibility_status_for(r.status, bool(r.is_hidden)),
                "catatan": r.catatan,
                "created_by": str(r.created_by),
                "created_by_name": user_map.get(r.created_by),
                "approved_by_name": user_map.get(r.approved_by) if r.approved_by else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                "programs": programs,
                "no_nd": pembanding_info["no_nd"],
                "header_no_nd": pembanding_info["header_no_nd"],
                "nd_list": pembanding_info["nd_list"],
                "nd_items": pembanding_info["nd_items"],
                "has_pembanding": pembanding_info["has_pembanding"],
                "total_pembanding": pembanding_info["total_pembanding"],
                "total_rupiah_pelunasan_nd": pembanding_info["total_rupiah_pelunasan_nd"],
                "selisih": pembanding_info["selisih"],
                "void_reason": r.void_reason,
                "voided_by_name": user_map.get(r.voided_by) if r.voided_by else None,
                "voided_at": r.voided_at.isoformat() if r.voided_at else None,
            })

        meta = {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": (total + size - 1) // size if total > 0 else 1,
        }
        return data, meta

    @staticmethod
    def get_realisasi_detail(realisasi_id: uuid.UUID, division_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if division_id and r.division_id != division_id:
            raise PermissionError("Akses ditolak: realisasi berada di divisi berbeda.")

        p = r.promo
        baris_items = (
            RealisasiBaris.query.filter_by(realisasi_id=r.id)
            .order_by(RealisasiBaris.created_at.asc(), RealisasiBaris.id.asc())
            .all()
        )

        baris_data = []
        for b in baris_items:
            selisih_baris = None
            if b.nilai_pembanding is not None:
                selisih_baris = float(b.nilai_realisasi - b.nilai_pembanding)
            baris_data.append({
                "id": str(b.id),
                "promo_entri_id": str(b.promo_entri_id) if b.promo_entri_id else None,
                "no_invoice": b.no_invoice,
                "no_nd": b.no_nd,
                "tgl_invoice": b.tgl_invoice.isoformat() if b.tgl_invoice else None,
                "outlet_code": b.outlet_code,
                "outlet_name": b.outlet_name,
                "salesman": b.salesman,
                "kode_principal": b.kode_principal,
                "nilai_bruto": float(b.nilai_bruto),
                "porsi_principal": float(b.porsi_principal),
                "porsi_distributor": float(b.porsi_distributor),
                "nilai_realisasi": float(b.nilai_realisasi),
                "nilai_pembanding": float(b.nilai_pembanding) if b.nilai_pembanding is not None else None,
                "nilai_adjustment": float(b.nilai_adjustment) if b.nilai_adjustment is not None else None,
                "selisih_pembanding": selisih_baris,
                "basis_realisasi": b.basis_realisasi,
                "catatan": b.catatan,
            })

        nd_items = (
            RealisasiNd.query.filter_by(realisasi_id=r.id)
            .order_by(RealisasiNd.created_at.asc(), RealisasiNd.id.asc())
            .all()
        )
        pembanding_info = _summarize_pembanding(r, baris_items, nd_items)

        user_map = {
            u.id: (u.full_name or u.username)
            for u in db.session.query(AppUser).all()
        }

        programs = [_serialize_program(rp) for rp in r.programs]
        claimed_map = get_realisasi_claim_usage([r.id])
        claimed = claimed_map.get(r.id, Decimal("0.00"))
        claim_remaining = max(Decimal("0.00"), Decimal(str(r.total_bruto)) - claimed)

        claim_rows = (
            db.session.query(Claim, ClaimAlokasi.nominal)
            .join(ClaimAlokasi, ClaimAlokasi.claim_id == Claim.id)
            .join(RealisasiBaris, ClaimAlokasi.realisasi_baris_id == RealisasiBaris.id)
            .filter(RealisasiBaris.realisasi_id == r.id)
            .all()
        )
        claim_totals_by_id: Dict[uuid.UUID, Dict[str, Any]] = {}
        for claim_obj, alloc_nom in claim_rows:
            entry = claim_totals_by_id.setdefault(
                claim_obj.id,
                {
                    "id": str(claim_obj.id),
                    "no_claim": claim_obj.no_claim,
                    "status": claim_obj.status,
                    "nominal": 0.0,
                },
            )
            entry["nominal"] = float(Decimal(str(entry["nominal"])) + Decimal(str(alloc_nom)))

        return {
            "id": str(r.id),
            "division_id": str(r.division_id),
            "promo_id": str(r.promo_id),
            "kode_promo": p.kode_promo if p else None,
            "nama_promo": p.nama_promo if p else None,
            "periode_month": r.periode_month,
            "tgl_input": r.tgl_input.isoformat() if r.tgl_input else None,
            "kategori": r.kategori,
            "sumber": r.sumber,
            "total_bruto": float(r.total_bruto),
            "total_claimed": float(claimed),
            "claim_remaining": float(claim_remaining),
            "porsi_principal": float(r.porsi_principal),
            "porsi_distributor": float(r.porsi_distributor),
            "is_ppn_included": r.is_ppn_included,
            "ppn_rate": float(r.ppn_rate),
            "dpp": float(r.dpp) if r.dpp is not None else None,
            "ppn_amount": float(r.ppn_amount) if r.ppn_amount is not None else None,
            "pph_rate": float(r.pph_rate) if r.pph_rate is not None else None,
            "pph_amount": float(r.pph_amount) if r.pph_amount is not None else None,
            "total_net": float(r.total_net) if r.total_net is not None else None,
            "has_baris": r.has_baris,
            "is_claimable": r.is_claimable,
            "is_locked": r.is_locked,
            "status": r.status,
            "is_hidden": bool(r.is_hidden),
            "hidden_reason": r.hidden_reason,
            "visibility_status": visibility_status_for(r.status, bool(r.is_hidden)),
            "claim_links": list(claim_totals_by_id.values()),
            "catatan": r.catatan,
            "reject_reason": r.reject_reason,
            "created_by": str(r.created_by),
            "created_by_name": user_map.get(r.created_by),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "approved_by": str(r.approved_by) if r.approved_by else None,
            "approved_by_name": user_map.get(r.approved_by) if r.approved_by else None,
            "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "programs": programs,
            "no_nd": pembanding_info["no_nd"],
            "header_no_nd": pembanding_info["header_no_nd"],
            "header_total_pembanding": pembanding_info["header_total_pembanding"],
            "nd_list": pembanding_info["nd_list"],
            "nd_items": pembanding_info["nd_items"],
            "has_pembanding": pembanding_info["has_pembanding"],
            "total_pembanding": pembanding_info["total_pembanding"],
            "total_rupiah_pelunasan_nd": pembanding_info["total_rupiah_pelunasan_nd"],
            "selisih": pembanding_info["selisih"],
            "baris": baris_data,
            "void_reason": r.void_reason,
            "voided_by_name": user_map.get(r.voided_by) if r.voided_by else None,
            "voided_at": r.voided_at.isoformat() if r.voided_at else None,
        }

    @staticmethod
    def generate_from_kwitansi(
        division_id: uuid.UUID,
        periode_month: str,
        user_id: uuid.UUID,
        promo_ids: Optional[List[uuid.UUID]] = None,
        dry_run: bool = False,
        selected_entries: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """Rollup approved PromoEntri rows (full or selected partial amounts) into one Realisasi."""
        query = PromoEntri.query.filter_by(
            division_id=division_id,
            status="APPROVED",
        )

        if promo_ids:
            query = query.filter(PromoEntri.promo_id.in_(promo_ids))

        all_approved = query.order_by(PromoEntri.tgl_dokumen.asc(), PromoEntri.created_at.asc()).all()
        period_candidates: List[PromoEntri] = []
        for entri in all_approved:
            entri_periode = periode_month
            if entri.tgl_dokumen:
                entri_periode = entri.tgl_dokumen.strftime("%Y-%m")
            elif entri.periode_month:
                entri_periode = entri.periode_month

            if entri_periode != periode_month:
                continue
            period_candidates.append(entri)

        breakdown_map = get_entri_usage_breakdown([e.id for e in period_candidates])
        eligible_items: List[Tuple[PromoEntri, Decimal, Dict[str, Decimal]]] = []
        skipped_count = 0

        for entri in period_candidates:
            info = breakdown_map.get(
                entri.id,
                {"realized": Decimal("0.00"), "direct_claimed": Decimal("0.00"), "total_used": Decimal("0.00")},
            )
            rem = quantize_money(Decimal(str(entri.nominal)) - info["total_used"])
            if rem <= BUDGET_TOLERANCE:
                skipped_count += 1
                continue
            eligible_items.append((entri, rem, info))

        if dry_run:
            promo_cache: Dict[uuid.UUID, Optional[Promo]] = {}
            grouped: Dict[uuid.UUID, List[Tuple[PromoEntri, Decimal]]] = {}
            entries_preview = []
            exclude_allocs: Dict[uuid.UUID, Decimal] = {}

            for e, rem, info in eligible_items:
                if e.promo_id not in promo_cache:
                    promo_cache[e.promo_id] = db.session.get(Promo, e.promo_id)
                promo = promo_cache[e.promo_id]
                grouped.setdefault(e.promo_id, []).append((e, rem))
                exclude_allocs[e.id] = rem
                entries_preview.append({
                    "entri_id": str(e.id),
                    "promo_id": str(e.promo_id),
                    "kode_promo": promo.kode_promo if promo else "UNKNOWN",
                    "nama_promo": promo.nama_promo if promo else "",
                    "no_dokumen": e.no_dokumen,
                    "tgl_dokumen": e.tgl_dokumen.isoformat() if e.tgl_dokumen else None,
                    "outlet_name": e.outlet_name,
                    "nominal_total": float(e.nominal),
                    "realized_amount": float(info["realized"]),
                    "direct_claimed_amount": float(info["direct_claimed"]),
                    "remaining_nominal": float(rem),
                })

            programs_summary = []
            for p_id, items_for_promo in grouped.items():
                promo = promo_cache.get(p_id)
                total_nominal = sum((rem for _, rem in items_for_promo), Decimal("0.00"))
                programs_summary.append({
                    "promo_id": str(p_id),
                    "kode_promo": promo.kode_promo if promo else "UNKNOWN",
                    "nama_promo": promo.nama_promo if promo else "",
                    "jumlah_kwitansi": len(items_for_promo),
                    "total_nominal": float(total_nominal),
                })

            total_nom = sum(p["total_nominal"] for p in programs_summary)
            programs_for_budget = [
                {
                    "promo_id": p_id,
                    "nominal": sum((_entry_dpp_share(e, rem) for e, rem in items_for_promo), Decimal("0.00")),
                }
                for p_id, items_for_promo in grouped.items()
            ]
            budget_errors = get_budget_errors(
                programs_for_budget, exclude_entri_allocations=exclude_allocs
            )
            return {
                "dry_run": True,
                "periode_month": periode_month,
                "entries": entries_preview,
                "programs": programs_summary,
                "per_promo": programs_summary,
                "total_program_tercakup": len(programs_summary),
                "total_kwitansi_tersedia": len(entries_preview),
                "total_nominal": float(total_nom),
                "kwitansi_sudah_terpakai": skipped_count,
                "budget_errors": budget_errors,
                "budget_ok": not budget_errors,
            }

        # Filter to selected_entries when caller explicitly selects/eliminates rows
        selected_pairs: List[Tuple[PromoEntri, Decimal]] = []
        if selected_entries is not None:
            if len(selected_entries) == 0:
                raise ValueError("Pilih minimal 1 kwitansi untuk di-generate.")
            eligible_by_id = {e.id: (e, rem) for e, rem, _ in eligible_items}
            seen_sel = set()
            for item in selected_entries:
                if isinstance(item, dict):
                    raw_id = item.get("entri_id")
                    raw_nom = item.get("nominal")
                else:
                    raw_id = item
                    raw_nom = None
                if not raw_id:
                    continue
                eid = uuid.UUID(str(raw_id))
                if eid in seen_sel:
                    continue
                seen_sel.add(eid)
                if eid not in eligible_by_id:
                    raise ValueError(f"Kwitansi {eid} tidak tersedia atau sisa saldonya sudah habis.")
                entri_obj, rem = eligible_by_id[eid]
                taken = quantize_money(Decimal(str(raw_nom))) if raw_nom is not None else rem
                if taken <= Decimal("0.00"):
                    raise ValueError(f"Nominal diambil pada kwitansi {entri_obj.no_dokumen or eid} harus > 0.")
                if taken > rem + BUDGET_TOLERANCE:
                    raise ValueError(
                        f"Nominal diambil (Rp {taken:,.2f}) melebihi sisa kwitansi {entri_obj.no_dokumen or eid} (Rp {rem:,.2f})."
                    )
                selected_pairs.append((entri_obj, min(taken, rem)))
        else:
            selected_pairs = [(e, rem) for e, rem, _ in eligible_items]

        if not selected_pairs:
            db.session.commit()
            return {
                "dry_run": False,
                "created_count": 0,
                "created_ids": [],
                "created_program_count": 0,
                "skipped_already_used": skipped_count,
            }

        grouped_exec: Dict[uuid.UUID, List[Tuple[PromoEntri, Decimal]]] = {}
        exclude_allocs_exec: Dict[uuid.UUID, Decimal] = {}
        for e, taken in selected_pairs:
            grouped_exec.setdefault(e.promo_id, []).append((e, taken))
            exclude_allocs_exec[e.id] = taken

        programs_for_budget = [
            {
                "promo_id": p_id,
                "nominal": sum((_entry_dpp_share(e, taken) for e, taken in items_for_promo), Decimal("0.00")),
            }
            for p_id, items_for_promo in grouped_exec.items()
        ]
        validate_budget(programs_for_budget, exclude_entri_allocations=exclude_allocs_exec)

        # Enforce 1 Realisasi = 1 Program: create one Realisasi header per program
        created_ids: List[str] = []
        created_uuid_ids: List[uuid.UUID] = []
        for p_id, items_for_promo in grouped_exec.items():
            promo = db.session.get(Promo, p_id)
            group_total = quantize_money(
                sum((taken for _, taken in items_for_promo), Decimal("0.00"))
            )

            realisasi = Realisasi(
                division_id=division_id,
                promo_id=p_id,
                periode_month=periode_month,
                tgl_input=date.today(),
                kategori="KWITANSI",
                sumber="KWITANSI",
                total_bruto=group_total,
                porsi_principal=group_total,
                porsi_distributor=Decimal("0.00"),
                is_ppn_included=False,
                ppn_rate=Decimal("0.00"),
                dpp=None,
                ppn_amount=None,
                pph_rate=None,
                pph_amount=None,
                total_net=None,
                has_baris=True,
                status="DRAFT",
                catatan=f"Generated otomatis periode {periode_month}",
                created_by=user_id,
            )
            db.session.add(realisasi)
            db.session.flush()

            rp = RealisasiProgram(
                realisasi_id=realisasi.id,
                division_id=division_id,
                promo_id=p_id,
                nominal=group_total,
                is_primary=True,
            )
            db.session.add(rp)

            for e, taken in items_for_promo:
                baris = RealisasiBaris(
                    realisasi_id=realisasi.id,
                    division_id=division_id,
                    promo_id=p_id,
                    promo_entri_id=e.id,
                    no_invoice=e.no_dokumen,
                    tgl_invoice=e.tgl_dokumen,
                    outlet_code=e.outlet_code,
                    outlet_name=e.outlet_name,
                    salesman=None,
                    kode_principal=promo.kode_promo if promo else None,
                    jenis_dokumen="KWITANSI",
                    nilai_bruto=taken,
                    porsi_principal=taken,
                    porsi_distributor=Decimal("0.00"),
                    nilai_realisasi=taken,
                    basis_realisasi="KWITANSI",
                )
                db.session.add(baris)

            RealisasiService.log_audit(
                entity_id=realisasi.id,
                action="GENERATE_FROM_KWITANSI",
                actor_id=user_id,
                division_id=division_id,
                new_val={
                    "total_nominal": float(group_total),
                    "program_count": 1,
                    "kwitansi_count": len(items_for_promo),
                },
            )
            created_ids.append(str(realisasi.id))
            created_uuid_ids.append(realisasi.id)

        rolled_entri_ids = [e.id for e, _ in selected_pairs]
        db.session.flush()
        sync_entri_visibility(rolled_entri_ids)
        sync_promo_visibility(grouped_exec.keys())
        sync_realisasi_visibility(created_uuid_ids)

        db.session.commit()
        return {
            "dry_run": False,
            "created_count": len(created_ids),
            "created_ids": created_ids,
            "created_program_count": len(created_ids),
            "skipped_already_used": skipped_count,
        }

    @staticmethod
    def create_manual_realisasi(
        division_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        programs_input = data.get("programs") or []

        if programs_input:
            if len(programs_input) != 1:
                raise ValueError("Satu Realisasi hanya boleh terkait dengan 1 program promo.")
            # Validate program belongs to this division and has positive nominal
            validated_programs = []
            for item in programs_input:
                promo_id = uuid.UUID(str(item["promo_id"]))
                nominal = Decimal(str(item["nominal"]))
                if nominal <= 0:
                    raise ValueError(f"Nominal program harus lebih besar dari 0.")
                promo = db.session.get(Promo, promo_id)
                if not promo or promo.division_id != division_id:
                    raise ValueError(f"Promo {promo_id} tidak ditemukan atau bukan milik divisi ini.")
                validated_programs.append({"promo_id": promo_id, "nominal": nominal})

            total_bruto = sum(p["nominal"] for p in validated_programs)
            primary_promo_id = validated_programs[0]["promo_id"]
            if "total_bruto" in data and data["total_bruto"] is not None:
                supplied_bruto = quantize_money(Decimal(str(data["total_bruto"])))
                if abs(quantize_money(total_bruto) - supplied_bruto) > Decimal("0.01"):
                    raise ApiError(
                        "REALISASI_TOTAL_MISMATCH",
                        f"Jumlah nominal program ({quantize_money(total_bruto)}) tidak sesuai dengan total_bruto ({supplied_bruto}).",
                        422,
                    )
        else:
            promo_id_raw = data.get("promo_id")
            if not promo_id_raw:
                raise ValueError("promo_id atau programs wajib diisi.")
            primary_promo_id = uuid.UUID(str(promo_id_raw))
            promo = db.session.get(Promo, primary_promo_id)
            if not promo or promo.division_id != division_id:
                raise ValueError(f"Promo {primary_promo_id} tidak ditemukan atau bukan milik divisi ini.")
            total_bruto = Decimal(str(data["total_bruto"]))
            if total_bruto <= 0:
                raise ValueError("Nominal realisasi harus lebih besar dari 0.")
            validated_programs = [{"promo_id": primary_promo_id, "nominal": total_bruto}]

        items_input = data.get("items") or []
        parsed_items = []
        exclude_entri_allocs: Dict[uuid.UUID, Decimal] = {}
        linked_entri_ids: List[uuid.UUID] = []

        if items_input:
            requested_entri_ids: List[uuid.UUID] = []
            for item in items_input:
                raw_item_pid = item.get("promo_id")
                if raw_item_pid:
                    item_pid = uuid.UUID(str(raw_item_pid))
                    if item_pid != primary_promo_id:
                        raise ApiError(
                            "REALISASI_PROMO_MISMATCH",
                            "Setiap baris realisasi harus mengarah ke program promo yang sama.",
                            422,
                        )
                raw_eid = item.get("promo_entri_id")
                if raw_eid:
                    requested_entri_ids.append(uuid.UUID(str(raw_eid)))
            entri_breakdown = get_entri_usage_breakdown(requested_entri_ids)

            for item in items_input:
                nilai_rel = _parse_optional_money(item.get("nilai_realisasi"), "nilai_realisasi")
                if nilai_rel is None or nilai_rel <= Decimal("0.00"):
                    raise ValueError("nilai_realisasi pada item baris wajib diisi (> 0).")

                raw_eid = item.get("promo_entri_id")
                entri_obj = None
                if raw_eid:
                    eid = uuid.UUID(str(raw_eid))
                    entri_obj = db.session.get(PromoEntri, eid)
                    if not entri_obj or entri_obj.division_id != division_id:
                        raise ValueError(f"Entri promo {eid} tidak ditemukan pada divisi ini.")
                    if entri_obj.status != "APPROVED":
                        raise ValueError("Hanya Entri Promo berstatus APPROVED yang dapat direalisasikan.")
                    if entri_obj.promo_id != primary_promo_id:
                        raise ApiError(
                            "REALISASI_PROMO_MISMATCH",
                            "Kwitansi tertaut harus berasal dari program promo yang sama.",
                            422,
                        )
                    info = entri_breakdown.get(eid, {"total_used": Decimal("0.00")})
                    already_taken_here = exclude_entri_allocs.get(eid, Decimal("0.00"))
                    rem_entri = quantize_money(
                        Decimal(str(entri_obj.nominal)) - info["total_used"] - already_taken_here
                    )
                    if nilai_rel > rem_entri + BUDGET_TOLERANCE:
                        raise ValueError(
                            f"Nominal realisasi untuk kwitansi {entri_obj.no_dokumen or eid} "
                            f"(Rp {nilai_rel:,.2f}) melebihi sisa outstanding (Rp {max(Decimal('0.00'), rem_entri):,.2f})."
                        )
                    exclude_entri_allocs[eid] = already_taken_here + nilai_rel
                    linked_entri_ids.append(eid)

                parsed_items.append((item, nilai_rel, entri_obj))

            items_sum = quantize_money(
                sum((nilai_rel for _, nilai_rel, _ in parsed_items), Decimal("0.00"))
            )
            if abs(items_sum - quantize_money(total_bruto)) > Decimal("0.01"):
                raise ApiError(
                    "REALISASI_TOTAL_MISMATCH",
                    f"Jumlah nilai_realisasi items ({items_sum}) tidak sesuai dengan total_bruto ({quantize_money(total_bruto)}).",
                    422,
                )
            prog_nom = quantize_money(Decimal(str(validated_programs[0]["nominal"])))
            if abs(prog_nom - quantize_money(total_bruto)) > Decimal("0.01"):
                raise ApiError(
                    "REALISASI_TOTAL_MISMATCH",
                    f"Nominal program ({prog_nom}) tidak sesuai dengan total_bruto ({quantize_money(total_bruto)}).",
                    422,
                )

        promo_obj = db.session.get(Promo, primary_promo_id)
        linked_nom_sum = Decimal("0.00")
        linked_dpp_sum = Decimal("0.00")
        for _, nilai_rel, entri_obj in parsed_items:
            if entri_obj is not None:
                linked_nom_sum += nilai_rel
                linked_dpp_sum += _entry_dpp_share(entri_obj, nilai_rel)
        unlinked_manual = max(Decimal("0.00"), quantize_money(total_bruto - linked_nom_sum))
        unlinked_dpp = (
            realisasi_amount_to_dpp(promo_obj, unlinked_manual, division_id)
            if unlinked_manual > Decimal("0.00")
            else Decimal("0.00")
        )
        budget_dpp_total = quantize_money(linked_dpp_sum + unlinked_dpp)

        validate_budget(
            [{"promo_id": primary_promo_id, "nominal": budget_dpp_total}],
            exclude_entri_allocations=exclude_entri_allocs or None,
        )

        porsi_p = Decimal(str(data.get("porsi_principal", total_bruto)))
        porsi_d = Decimal(str(data.get("porsi_distributor", 0)))
        periode_month = data.get("periode_month", datetime.now().strftime("%Y-%m"))
        tgl_input = (
            datetime.strptime(data["tgl_input"], "%Y-%m-%d").date()
            if "tgl_input" in data else date.today()
        )

        no_nd = _clean_optional_str(data.get("no_nd"))
        total_pembanding = _parse_optional_money(data.get("total_pembanding"), "total_pembanding")

        r = Realisasi(
            division_id=division_id,
            promo_id=primary_promo_id,
            periode_month=periode_month,
            tgl_input=tgl_input,
            kategori=data.get("kategori", "KWITANSI"),
            sumber="MANUAL",
            total_bruto=total_bruto,
            porsi_principal=porsi_p,
            porsi_distributor=porsi_d,
            no_nd=no_nd,
            total_pembanding=total_pembanding,
            is_ppn_included=False,
            ppn_rate=Decimal("0.00"),
            dpp=None,
            ppn_amount=None,
            pph_rate=None,
            pph_amount=None,
            total_net=None,
            has_baris=bool(parsed_items),
            status="DRAFT",
            catatan=data.get("catatan"),
            created_by=user_id,
        )
        db.session.add(r)
        db.session.flush()

        for idx, prog in enumerate(validated_programs):
            rp = RealisasiProgram(
                realisasi_id=r.id,
                division_id=division_id,
                promo_id=prog["promo_id"],
                nominal=prog["nominal"],
                is_primary=(idx == 0),
            )
            db.session.add(rp)

        for item, nilai_rel, entri_obj in parsed_items:
            nilai_pemb = _parse_optional_money(item.get("nilai_pembanding"), "nilai_pembanding")
            nilai_adj = _parse_optional_money(
                item.get("nilai_adjustment"), "nilai_adjustment", allow_negative=True
            )
            tgl_dok_str = item.get("tgl_dokumen") or item.get("tgl_invoice")
            if tgl_dok_str:
                tgl_dok = datetime.strptime(tgl_dok_str, "%Y-%m-%d").date()
            elif entri_obj and entri_obj.tgl_dokumen:
                tgl_dok = entri_obj.tgl_dokumen
            else:
                tgl_dok = None

            baris_promo_id = entri_obj.promo_id if entri_obj else primary_promo_id
            baris = RealisasiBaris(
                realisasi_id=r.id,
                division_id=division_id,
                promo_id=baris_promo_id,
                promo_entri_id=entri_obj.id if entri_obj else None,
                no_invoice=_clean_optional_str(item.get("no_dokumen") or item.get("no_invoice"))
                or (entri_obj.no_dokumen if entri_obj else None),
                no_nd=_clean_optional_str(item.get("no_nd")) or no_nd,
                tgl_invoice=tgl_dok,
                outlet_code=entri_obj.outlet_code if entri_obj else None,
                outlet_name=_clean_optional_str(item.get("outlet_name"))
                or (entri_obj.outlet_name if entri_obj else None),
                nilai_bruto=nilai_rel,
                porsi_principal=nilai_rel,
                porsi_distributor=Decimal("0.00"),
                nilai_realisasi=nilai_rel,
                nilai_pembanding=nilai_pemb,
                nilai_adjustment=nilai_adj,
                basis_realisasi="KWITANSI" if entri_obj else "MANUAL",
                catatan=_clean_optional_str(item.get("keterangan") or item.get("catatan")),
            )
            db.session.add(baris)

        RealisasiService.log_audit(
            entity_id=r.id,
            action="CREATE_MANUAL",
            actor_id=user_id,
            division_id=division_id,
            new_val={
                "total_bruto": float(total_bruto),
                "no_nd": no_nd,
                "total_pembanding": float(total_pembanding) if total_pembanding is not None else None,
            },
        )
        db.session.flush()
        if linked_entri_ids:
            sync_entri_visibility(linked_entri_ids)
        sync_promo_visibility([p["promo_id"] for p in validated_programs])
        sync_realisasi_visibility([r.id])
        db.session.commit()
        return RealisasiService.get_realisasi_detail(r.id)

    @staticmethod
    def update_realisasi(
        realisasi_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status != "DRAFT":
            raise ValueError(f"Realisasi berstatus {r.status} tidak dapat diubah.")
        if r.is_locked:
            raise ValueError("Data ini terkunci dan tidak dapat diubah.")

        editable = (
            "periode_month", "tgl_input", "kategori", "catatan",
            "porsi_principal", "porsi_distributor", "no_nd", "total_pembanding",
        )
        for field in editable:
            if field in data:
                val = data[field]
                if field == "tgl_input" and isinstance(val, str):
                    val = datetime.strptime(val, "%Y-%m-%d").date()
                elif field in ("porsi_principal", "porsi_distributor"):
                    val = Decimal(str(val))
                elif field == "no_nd":
                    val = _clean_optional_str(val)
                elif field == "total_pembanding":
                    val = _parse_optional_money(val, "total_pembanding")
                setattr(r, field, val)

        old_promo_ids = [rp.promo_id for rp in r.programs]
        all_baris = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
        programs_input = data.get("programs")
        if programs_input is not None:
            if len(programs_input) != 1:
                raise ValueError("Satu Realisasi hanya boleh terkait dengan 1 program promo.")
            # Validate program
            validated = []
            for item in programs_input:
                promo_id = uuid.UUID(str(item["promo_id"]))
                nominal = Decimal(str(item["nominal"]))
                if nominal <= 0:
                    raise ValueError("Nominal program harus lebih besar dari 0.")
                promo = db.session.get(Promo, promo_id)
                if not promo or promo.division_id != r.division_id:
                    raise ValueError(f"Promo {promo_id} tidak ditemukan atau bukan milik divisi ini.")
                validated.append({"promo_id": promo_id, "nominal": nominal})

            target_promo_id = validated[0]["promo_id"]
            if (all_baris or r.sumber == "KWITANSI") and target_promo_id != r.promo_id:
                raise ApiError(
                    "REALISASI_PROMO_LOCKED",
                    "Program promo tidak dapat dipindahkan pada realisasi KWITANSI atau yang sudah memiliki baris rincian.",
                    422,
                )

            new_total = sum(p["nominal"] for p in validated)
            if all_baris:
                baris_sum = quantize_money(
                    sum((Decimal(str(b.nilai_realisasi or 0)) for b in all_baris), Decimal("0.00"))
                )
                if abs(quantize_money(new_total) - baris_sum) > Decimal("0.01"):
                    raise ApiError(
                        "REALISASI_TOTAL_MISMATCH",
                        f"Nominal program ({quantize_money(new_total)}) harus sama dengan jumlah nilai_realisasi baris ({baris_sum}).",
                        422,
                    )

            if "total_bruto" in data and data["total_bruto"] is not None:
                supplied = quantize_money(Decimal(str(data["total_bruto"])))
                if abs(quantize_money(new_total) - supplied) > Decimal("0.01"):
                    raise ApiError(
                        "REALISASI_TOTAL_MISMATCH",
                        f"Jumlah nominal program ({quantize_money(new_total)}) tidak sesuai dengan total_bruto ({supplied}).",
                        422,
                    )
            r.total_bruto = new_total

            target_promo = db.session.get(Promo, target_promo_id)
            linked_nom = Decimal("0.00")
            linked_dpp = Decimal("0.00")
            for b in all_baris:
                if b.promo_entri_id is not None:
                    val_dec = quantize_money(Decimal(str(b.nilai_realisasi or 0)))
                    linked_nom += val_dec
                    linked_dpp += (
                        _entry_dpp_share(b.promo_entri, val_dec)
                        if b.promo_entri is not None
                        else val_dec
                    )
            unlinked_nom = max(Decimal("0.00"), quantize_money(new_total - linked_nom))
            unlinked_dpp = (
                realisasi_amount_to_dpp(target_promo, unlinked_nom, r.division_id)
                if unlinked_nom > Decimal("0.00")
                else Decimal("0.00")
            )
            validate_budget(
                [{"promo_id": target_promo_id, "nominal": quantize_money(linked_dpp + unlinked_dpp)}],
                exclude_realisasi_id=r.id,
            )

            # Replace program rows
            RealisasiProgram.query.filter_by(realisasi_id=r.id).delete()
            db.session.flush()
            for idx, prog in enumerate(validated):
                rp = RealisasiProgram(
                    realisasi_id=r.id,
                    division_id=r.division_id,
                    promo_id=prog["promo_id"],
                    nominal=prog["nominal"],
                    is_primary=(idx == 0),
                )
                db.session.add(rp)

            r.promo_id = target_promo_id
        elif "total_bruto" in data:
            new_total = quantize_money(Decimal(str(data["total_bruto"])))
            if new_total <= Decimal("0.00"):
                raise ValueError("Nominal realisasi harus lebih besar dari 0.")
            existing_programs = RealisasiProgram.query.filter_by(realisasi_id=r.id).all()
            if not existing_programs:
                raise ValueError(
                    "Tidak ada program yang terdaftar; gunakan field 'programs' untuk memperbarui."
                )
            if all_baris:
                baris_sum = quantize_money(
                    sum((Decimal(str(b.nilai_realisasi or 0)) for b in all_baris), Decimal("0.00"))
                )
                if abs(new_total - baris_sum) > Decimal("0.01"):
                    raise ApiError(
                        "REALISASI_TOTAL_MISMATCH",
                        f"total_bruto ({new_total}) harus sama dengan jumlah nilai_realisasi baris ({baris_sum}).",
                        422,
                    )
            else:
                if len(existing_programs) != 1:
                    raise ApiError(
                        "SINGLE_PROGRAM_REQUIRED",
                        "Satu Realisasi hanya boleh terkait dengan 1 program promo.",
                        422,
                    )
                existing_programs[0].nominal = new_total

            r.total_bruto = new_total
            linked_by_promo: Dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
            for b in all_baris:
                if b.promo_entri_id is not None:
                    val_dec = quantize_money(Decimal(str(b.nilai_realisasi or 0)))
                    dpp_part = (
                        _entry_dpp_share(b.promo_entri, val_dec)
                        if b.promo_entri is not None
                        else val_dec
                    )
                    cn, cd = linked_by_promo.get(b.promo_id, (Decimal("0.00"), Decimal("0.00")))
                    linked_by_promo[b.promo_id] = (quantize_money(cn + val_dec), quantize_money(cd + dpp_part))

            programs_for_budget = []
            for rp in existing_programs:
                ln, ld = linked_by_promo.get(rp.promo_id, (Decimal("0.00"), Decimal("0.00")))
                unlinked = max(Decimal("0.00"), quantize_money(Decimal(str(rp.nominal or 0)) - ln))
                unlinked_dpp = (
                    realisasi_amount_to_dpp(rp.promo or db.session.get(Promo, rp.promo_id), unlinked, r.division_id)
                    if unlinked > Decimal("0.00")
                    else Decimal("0.00")
                )
                programs_for_budget.append(
                    {"promo_id": rp.promo_id, "nominal": quantize_money(ld + unlinked_dpp)}
                )
            validate_budget(programs_for_budget, exclude_realisasi_id=r.id)

        r.dpp = None
        r.ppn_amount = None
        r.pph_rate = None
        r.pph_amount = None
        r.total_net = None

        RealisasiService.log_audit(
            entity_id=r.id,
            action="UPDATE",
            actor_id=user_id,
            division_id=r.division_id,
            new_val={"total_bruto": float(r.total_bruto)},
        )
        db.session.flush()
        affected_promos = old_promo_ids + [rp.promo_id for rp in r.programs]
        sync_promo_visibility(affected_promos)
        sync_realisasi_visibility([r.id])
        db.session.commit()
        return RealisasiService.get_realisasi_detail(r.id)

    @staticmethod
    def update_nd_pembanding(
        realisasi_id: uuid.UUID,
        division_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Update Nomor ND and pembanding amounts on header and/or baris.

        Allowed for DRAFT, SUBMITTED, APPROVED, and REJECTED realizations
        (only blocked when CANCELLED or is_locked), because ND comparison data
        does not alter total_bruto or tax amounts.
        """
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.division_id != division_id:
            raise PermissionError("Akses ditolak: realisasi berada di divisi berbeda.")
        if r.is_locked:
            raise ValueError("Data saldo awal (LEGACY) terkunci dan tidak dapat diubah.")
        if r.status == "CANCELLED":
            raise ValueError("Realisasi berstatus CANCELLED tidak dapat diubah.")

        old_baris = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
        old_summary = _summarize_pembanding(r, old_baris)

        nd_items_provided = "nd_items" in data
        parsed_nd_items: List[Dict[str, Any]] = []
        if nd_items_provided:
            raw_nd_items = data.get("nd_items")
            if not isinstance(raw_nd_items, list):
                raise ValueError("Format 'nd_items' harus berupa array.")
            seen_no_nd: set[str] = set()
            for idx, raw_item in enumerate(raw_nd_items):
                if not isinstance(raw_item, dict):
                    raise ValueError(f"Item nd_items ke-{idx + 1} harus berupa objek.")
                item_no_nd = _clean_optional_str(raw_item.get("no_nd"))
                if not item_no_nd:
                    raise ValueError(f"Nomor ND pada nd_items ke-{idx + 1} wajib diisi.")
                if len(item_no_nd) > 100:
                    raise ValueError(
                        f"Nomor ND pada nd_items ke-{idx + 1} melebihi 100 karakter."
                    )
                norm_no_nd = item_no_nd.casefold()
                if norm_no_nd in seen_no_nd:
                    raise ValueError(
                        f"Nomor ND duplikat pada nd_items: {item_no_nd}."
                    )
                seen_no_nd.add(norm_no_nd)
                item_value = _parse_optional_money(
                    raw_item.get("nilai_pembanding"),
                    f"nilai_pembanding pada nd_items ke-{idx + 1}",
                )
                item_faktur = _clean_optional_str(raw_item.get("nomor_faktur"))
                if item_faktur and len(item_faktur) > 100:
                    raise ValueError(
                        f"Nomor Faktur pada nd_items ke-{idx + 1} melebihi 100 karakter."
                    )
                item_tgl_pelunasan = _parse_optional_iso_date(
                    raw_item.get("tanggal_pelunasan_nd"),
                    f"tanggal_pelunasan_nd pada nd_items ke-{idx + 1}",
                )
                item_rupiah_pelunasan = _parse_optional_money(
                    raw_item.get("rupiah_pelunasan_nd"),
                    f"rupiah_pelunasan_nd pada nd_items ke-{idx + 1}",
                )
                parsed_nd_items.append(
                    {
                        "no_nd": item_no_nd,
                        "nilai_pembanding": item_value,
                        "nomor_faktur": item_faktur,
                        "tanggal_pelunasan_nd": item_tgl_pelunasan,
                        "rupiah_pelunasan_nd": item_rupiah_pelunasan,
                        "catatan": _clean_optional_str(raw_item.get("catatan")),
                    }
                )

        clear_baris_pembanding = data.get("clear_baris_pembanding", False)
        if not isinstance(clear_baris_pembanding, bool):
            raise ValueError("Nilai 'clear_baris_pembanding' harus boolean.")

        if not nd_items_provided:
            if "no_nd" in data:
                r.no_nd = _clean_optional_str(data.get("no_nd"))
            if "total_pembanding" in data:
                r.total_pembanding = _parse_optional_money(
                    data.get("total_pembanding"), "total_pembanding"
                )

        if clear_baris_pembanding:
            for b in old_baris:
                b.nilai_pembanding = None

        baris_updates = data.get("baris")
        if baris_updates is not None:
            if not isinstance(baris_updates, list):
                raise ValueError("Format 'baris' harus berupa array.")
            baris_map = {b.id: b for b in old_baris}
            for item in baris_updates:
                raw_id = item.get("id")
                if not raw_id:
                    raise ValueError("Setiap item pada 'baris' wajib menyertakan 'id'.")
                try:
                    baris_uuid = uuid.UUID(str(raw_id))
                except ValueError as exc:
                    raise ValueError(f"Format ID baris tidak valid: {raw_id}") from exc
                b = baris_map.get(baris_uuid)
                if not b:
                    raise ValueError(f"Baris realisasi {raw_id} tidak ditemukan pada realisasi ini.")
                if "no_nd" in item:
                    b.no_nd = _clean_optional_str(item.get("no_nd"))
                if "nilai_pembanding" in item:
                    b.nilai_pembanding = _parse_optional_money(
                        item.get("nilai_pembanding"), "nilai_pembanding"
                    )
                if "nilai_adjustment" in item:
                    b.nilai_adjustment = _parse_optional_money(
                        item.get("nilai_adjustment"),
                        "nilai_adjustment",
                        allow_negative=True,
                    )

        if nd_items_provided:
            RealisasiNd.query.filter_by(realisasi_id=r.id).delete(
                synchronize_session=False
            )
            db.session.flush()
            base_ts = datetime.now(timezone.utc)
            for idx, parsed_item in enumerate(parsed_nd_items):
                item_ts = base_ts + timedelta(microseconds=idx)
                db.session.add(
                    RealisasiNd(
                        realisasi_id=r.id,
                        division_id=r.division_id,
                        no_nd=parsed_item["no_nd"],
                        nilai_pembanding=parsed_item["nilai_pembanding"],
                        nomor_faktur=parsed_item["nomor_faktur"],
                        tanggal_pelunasan_nd=parsed_item["tanggal_pelunasan_nd"],
                        rupiah_pelunasan_nd=parsed_item["rupiah_pelunasan_nd"],
                        catatan=parsed_item["catatan"],
                        created_at=item_ts,
                        updated_at=item_ts,
                    )
                )
            r.no_nd = parsed_nd_items[0]["no_nd"] if parsed_nd_items else None
            nd_pembanding_values = [
                item["nilai_pembanding"]
                for item in parsed_nd_items
                if item["nilai_pembanding"] is not None
            ]
            r.total_pembanding = (
                quantize_money(sum(nd_pembanding_values, Decimal("0.00")))
                if nd_pembanding_values
                else None
            )

        db.session.flush()
        new_baris = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
        new_nd_items = (
            RealisasiNd.query.filter_by(realisasi_id=r.id)
            .order_by(RealisasiNd.created_at.asc(), RealisasiNd.id.asc())
            .all()
        )
        new_summary = _summarize_pembanding(r, new_baris, new_nd_items)

        RealisasiService.log_audit(
            entity_id=r.id,
            action="UPDATE_ND_PEMBANDING",
            actor_id=user_id,
            division_id=r.division_id,
            old_val={
                "no_nd": old_summary["no_nd"],
                "total_pembanding": old_summary["total_pembanding"],
                "total_rupiah_pelunasan_nd": old_summary["total_rupiah_pelunasan_nd"],
            },
            new_val={
                "no_nd": new_summary["no_nd"],
                "total_pembanding": new_summary["total_pembanding"],
                "total_rupiah_pelunasan_nd": new_summary["total_rupiah_pelunasan_nd"],
            },
        )
        db.session.commit()
        return RealisasiService.get_realisasi_detail(r.id, division_id)

    @staticmethod
    def export_to_xlsx(
        division_id: uuid.UUID,
        periode_month: Optional[str] = None,
        status: Optional[str] = None,
        q: Optional[str] = None,
    ) -> bytes:
        """Build an XLSX export of Realisasi rows and return the bytes."""
        query = Realisasi.query.filter_by(division_id=division_id)
        if periode_month:
            query = query.filter_by(periode_month=periode_month)
        if status == "HIDDEN":
            query = query.filter(Realisasi.is_hidden.is_(True))
        elif status:
            query = query.filter_by(status=status)
        if q:
            term = f"%{q.strip()}%"
            query = query.join(Promo, Realisasi.promo_id == Promo.id).filter(
                or_(
                    Promo.kode_promo.ilike(term),
                    Promo.nama_promo.ilike(term),
                    Realisasi.no_nd.ilike(term),
                    Realisasi.baris.any(RealisasiBaris.no_nd.ilike(term)),
                    Realisasi.nd_items.any(
                        or_(
                            RealisasiNd.no_nd.ilike(term),
                            RealisasiNd.nomor_faktur.ilike(term),
                        )
                    ),
                )
            )
        rows = query.order_by(Realisasi.created_at.desc()).all()

        wb = Workbook()
        ws = wb.active
        ws.title = "Data Realisasi"

        headers = [
            "Tanggal Input", "Periode", "Program", "Nomor ND", "Nomor Faktur",
            "Tanggal Pelunasan ND", "Total Bruto", "Pembanding ND",
            "Rupiah Pelunasan ND", "Selisih Variance",
            "Status", "Sumber", "Catatan", "Alasan Void",
        ]
        ws.append(headers)

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            ws.column_dimensions[cell.column_letter].width = 18

        for r in rows:
            programs = r.programs
            kode_list = ", ".join(
                rp.promo.kode_promo for rp in programs if rp.promo
            ) or (r.promo.kode_promo if r.promo else "-")
            baris_list = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
            nd_items = (
                RealisasiNd.query.filter_by(realisasi_id=r.id)
                .order_by(RealisasiNd.created_at.asc(), RealisasiNd.id.asc())
                .all()
            )
            pembanding_info = _summarize_pembanding(r, baris_list, nd_items)
            faktur_list = ", ".join(
                dict.fromkeys(
                    item.nomor_faktur.strip()
                    for item in nd_items
                    if getattr(item, "nomor_faktur", None) and item.nomor_faktur.strip()
                )
            )
            tgl_pelunasan_list = ", ".join(
                dict.fromkeys(
                    item.tanggal_pelunasan_nd.isoformat()
                    for item in nd_items
                    if getattr(item, "tanggal_pelunasan_nd", None)
                )
            )
            ws.append([
                r.tgl_input.isoformat() if r.tgl_input else "",
                r.periode_month or "",
                kode_list,
                ", ".join(pembanding_info["nd_list"]),
                faktur_list,
                tgl_pelunasan_list,
                float(r.total_bruto),
                pembanding_info["total_pembanding"] if pembanding_info["has_pembanding"] else "",
                pembanding_info["total_rupiah_pelunasan_nd"] if pembanding_info["has_pelunasan_nd"] else "",
                pembanding_info["selisih"] if pembanding_info["has_pembanding"] else "",
                r.status,
                r.sumber,
                r.catatan or "",
                r.void_reason or "",
            ])

        money_cols = [7, 8, 9, 10]
        for row in ws.iter_rows(min_row=2):
            for idx in money_cols:
                row[idx - 1].number_format = "#,##0.00"

        ws.freeze_panes = "A2"

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.read()

    @staticmethod
    def submit_realisasi(realisasi_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Realisasi berstatus {r.status} tidak dapat diajukan.")
        if r.is_locked:
            raise ValueError("Data saldo awal (LEGACY) terkunci dan tidak dapat diubah.")

        if not r.programs and r.promo_id:
            p_obj = db.session.get(Promo, r.promo_id)
            programs_for_budget = [
                {
                    "promo_id": r.promo_id,
                    "nominal": realisasi_amount_to_dpp(p_obj, quantize_money(Decimal(str(r.total_bruto or 0))), r.division_id),
                }
            ]
        else:
            existing_baris = RealisasiBaris.query.filter(
                RealisasiBaris.realisasi_id == r.id,
                RealisasiBaris.promo_entri_id.isnot(None),
            ).all()
            linked_by_promo: Dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
            for b in existing_baris:
                val_dec = quantize_money(Decimal(str(b.nilai_realisasi or 0)))
                dpp_part = _entry_dpp_share(b.promo_entri, val_dec) if b.promo_entri is not None else val_dec
                cn, cd = linked_by_promo.get(b.promo_id, (Decimal("0.00"), Decimal("0.00")))
                linked_by_promo[b.promo_id] = (quantize_money(cn + val_dec), quantize_money(cd + dpp_part))

            programs_for_budget = []
            for rp in r.programs:
                ln, ld = linked_by_promo.get(rp.promo_id, (Decimal("0.00"), Decimal("0.00")))
                unlinked = max(Decimal("0.00"), quantize_money(Decimal(str(rp.nominal or 0)) - ln))
                p_obj = rp.promo or db.session.get(Promo, rp.promo_id)
                ud = realisasi_amount_to_dpp(p_obj, unlinked, r.division_id) if unlinked > Decimal("0.00") else Decimal("0.00")
                programs_for_budget.append({"promo_id": rp.promo_id, "nominal": quantize_money(ld + ud)})
        validate_budget(programs_for_budget, exclude_realisasi_id=r.id)

        r.status = "SUBMITTED"
        r.submitted_at = datetime.now(timezone.utc)
        RealisasiService.log_audit(
            entity_id=r.id,
            action="SUBMIT",
            actor_id=user_id,
            division_id=r.division_id,
        )
        db.session.flush()
        sync_promo_visibility([p["promo_id"] for p in programs_for_budget])
        sync_realisasi_visibility([r.id])
        db.session.commit()
        return {"status": "SUBMITTED", "id": str(r.id)}

    @staticmethod
    def approve_realisasi(realisasi_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status != "SUBMITTED":
            raise ValueError(f"Hanya realisasi berstatus SUBMITTED yang dapat disetujui (status saat ini: {r.status}).")

        if r.created_by == user_id:
            raise PermissionError("Maker-checker violation: Anda tidak dapat menyetujui realisasi yang Anda buat sendiri.")

        r.status = "APPROVED"
        r.approved_by = user_id
        r.approved_at = datetime.now(timezone.utc)
        r.reject_reason = None

        RealisasiService.log_audit(
            entity_id=r.id,
            action="APPROVE",
            actor_id=user_id,
            division_id=r.division_id,
        )
        db.session.commit()
        return {"status": "APPROVED", "id": str(r.id)}

    @staticmethod
    def reject_realisasi(realisasi_id: uuid.UUID, user_id: uuid.UUID, reason: str) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status != "SUBMITTED":
            raise ValueError("Hanya realisasi berstatus SUBMITTED yang dapat ditolak.")
        if not reason or len(reason.strip()) < 10:
            raise ValueError("Alasan penolakan wajib diisi minimal 10 karakter.")

        r.status = "REJECTED"
        r.reject_reason = reason.strip()

        RealisasiService.log_audit(
            entity_id=r.id,
            action="REJECT",
            actor_id=user_id,
            division_id=r.division_id,
            new_val={"reason": reason},
        )
        db.session.flush()
        promo_ids = [rp.promo_id for rp in r.programs] or ([r.promo_id] if r.promo_id else [])
        entri_ids = [b.promo_entri_id for b in r.baris if b.promo_entri_id]
        sync_entri_visibility(entri_ids)
        sync_promo_visibility(promo_ids)
        sync_realisasi_visibility([r.id])
        db.session.commit()
        return {"status": "REJECTED", "id": str(r.id), "reason": reason}

    @staticmethod
    def void_realisasi(
        realisasi_id: uuid.UUID,
        user_id: uuid.UUID,
        reason: str,
    ) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status not in ("SUBMITTED", "APPROVED"):
            raise ValueError(
                f"Hanya realisasi berstatus SUBMITTED atau APPROVED yang dapat dibatalkan (status saat ini: {r.status})."
            )
        if not reason or len(reason.strip()) < 5:
            raise ValueError("Alasan pembatalan wajib diisi minimal 5 karakter.")

        # Block void when any claim allocation references a baris of this realisasi
        alloc_count = (
            db.session.query(ClaimAlokasi)
            .join(RealisasiBaris, ClaimAlokasi.realisasi_baris_id == RealisasiBaris.id)
            .filter(RealisasiBaris.realisasi_id == realisasi_id)
            .count()
        )
        if alloc_count > 0:
            raise ValueError(
                "Realisasi sudah dialokasikan ke claim dan tidak dapat dibatalkan."
            )

        old_status = r.status
        r.status = "CANCELLED"
        r.void_reason = reason.strip()
        r.voided_by = user_id
        r.voided_at = datetime.now(timezone.utc)

        RealisasiService.log_audit(
            entity_id=r.id,
            action="VOID",
            actor_id=user_id,
            division_id=r.division_id,
            old_val={"status": old_status},
            new_val={"status": "CANCELLED", "reason": reason.strip()},
        )
        db.session.flush()
        promo_ids = [rp.promo_id for rp in r.programs] or ([r.promo_id] if r.promo_id else [])
        entri_ids = [b.promo_entri_id for b in r.baris if b.promo_entri_id]
        sync_entri_visibility(entri_ids)
        sync_promo_visibility(promo_ids)
        sync_realisasi_visibility([r.id])
        db.session.commit()
        return RealisasiService.get_realisasi_detail(r.id)
