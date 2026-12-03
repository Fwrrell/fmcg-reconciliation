import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import or_

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.user import AppUser
from app.services.budget_service import (
    get_budget_errors,
    get_realisasi_claim_usage,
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


def _summarize_pembanding(
    r: Realisasi,
    baris_items: List[RealisasiBaris],
) -> Dict[str, Any]:
    """Compute ND and comparison totals from baris first, falling back to header."""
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
    elif r.total_pembanding is not None:
        total_pembanding = r.total_pembanding
        selisih = r.total_bruto - r.total_pembanding
        has_pembanding = True
    else:
        total_pembanding = Decimal("0.00")
        selisih = Decimal("0.00")
        has_pembanding = False

    nd_list: List[str] = []
    if r.no_nd:
        nd_list.append(r.no_nd)
    for b in baris_items:
        if b.no_nd and b.no_nd not in nd_list:
            nd_list.append(b.no_nd)

    if r.no_nd:
        no_nd_display: Optional[str] = r.no_nd
    elif len(nd_list) == 1:
        no_nd_display = nd_list[0]
    elif len(nd_list) > 1:
        no_nd_display = f"{nd_list[0]} (+{len(nd_list) - 1})"
    else:
        no_nd_display = None

    return {
        "no_nd": no_nd_display,
        "header_no_nd": r.no_nd,
        "header_total_pembanding": float(r.total_pembanding) if r.total_pembanding is not None else None,
        "nd_list": nd_list,
        "has_pembanding": has_pembanding,
        "total_pembanding": float(quantize_money(total_pembanding)),
        "selisih": float(quantize_money(selisih)),
    }


def _compute_taxes(
    total_bruto: Decimal,
    is_ppn_included: bool,
    ppn_rate: Decimal,
    pph_rate: Decimal,
) -> Tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (dpp, ppn_amount, pph_amount, total_net)."""
    if is_ppn_included:
        dpp = round(total_bruto / (Decimal("1") + ppn_rate / Decimal("100")), 2)
        ppn_amount = total_bruto - dpp
    else:
        dpp = total_bruto
        ppn_amount = round(dpp * ppn_rate / Decimal("100"), 2)
    pph_amount = round(dpp * pph_rate / Decimal("100"), 2)
    total_net = dpp + ppn_amount - pph_amount
    return dpp, ppn_amount, pph_amount, total_net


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
                "has_pembanding": pembanding_info["has_pembanding"],
                "total_pembanding": pembanding_info["total_pembanding"],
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

        pembanding_info = _summarize_pembanding(r, baris_items)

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
            "has_pembanding": pembanding_info["has_pembanding"],
            "total_pembanding": pembanding_info["total_pembanding"],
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
    ) -> Dict[str, Any]:
        """Rollup kwitansi (promo_entri berstatus APPROVED) menjadi satu draft Realisasi per periode.

        Keputusan Terkunci D4: Nilai realisasi = nominal kwitansi (promo_entri.nominal).
        Satu header Realisasi per periode; satu RealisasiProgram per promo dalam periode tersebut.
        """
        query = PromoEntri.query.filter_by(
            division_id=division_id,
            status="APPROVED",
        )

        if promo_ids:
            query = query.filter(PromoEntri.promo_id.in_(promo_ids))

        used_entri_ids = set(
            row[0] for row in db.session.query(RealisasiBaris.promo_entri_id)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(RealisasiBaris.promo_entri_id.isnot(None))
            .filter(RealisasiBaris.division_id == division_id)
            .filter(~Realisasi.status.in_(["REJECTED", "CANCELLED"]))
            .all()
        )

        all_approved = query.all()

        grouped: Dict[uuid.UUID, List[PromoEntri]] = {}
        skipped_count = 0

        for entri in all_approved:
            if entri.id in used_entri_ids:
                skipped_count += 1
                continue

            entri_periode = periode_month
            if entri.tgl_dokumen:
                entri_periode = entri.tgl_dokumen.strftime("%Y-%m")

            if entri_periode != periode_month:
                continue

            p_id = entri.promo_id
            if p_id not in grouped:
                grouped[p_id] = []
            grouped[p_id].append(entri)

        if dry_run:
            programs_summary = []
            for p_id, entries in grouped.items():
                promo = db.session.get(Promo, p_id)
                total_nominal = sum(e.nominal for e in entries)
                programs_summary.append({
                    "promo_id": str(p_id),
                    "kode_promo": promo.kode_promo if promo else "UNKNOWN",
                    "nama_promo": promo.nama_promo if promo else "",
                    "jumlah_kwitansi": len(entries),
                    "total_nominal": float(total_nominal),
                })
            total_nom = sum(p["total_nominal"] for p in programs_summary)
            total_kw = sum(len(v) for v in grouped.values())
            rolled_entri_ids = [e.id for entries in grouped.values() for e in entries]
            programs_for_budget = [
                {"promo_id": p_id, "nominal": Decimal(str(sum(e.nominal for e in entries)))}
                for p_id, entries in grouped.items()
            ]
            budget_errors = get_budget_errors(
                programs_for_budget, exclude_entri_ids=rolled_entri_ids
            )
            return {
                "dry_run": True,
                "periode_month": periode_month,
                "programs": programs_summary,
                "per_promo": programs_summary,
                "total_program_tercakup": len(programs_summary),
                "total_kwitansi_tersedia": total_kw,
                "total_nominal": float(total_nom),
                "kwitansi_sudah_terpakai": skipped_count,
                "budget_errors": budget_errors,
                "budget_ok": not budget_errors,
            }

        if not grouped:
            db.session.commit()
            return {
                "dry_run": False,
                "created_count": 0,
                "created_ids": [],
                "created_program_count": 0,
                "skipped_already_used": skipped_count,
            }

        # Build ONE Realisasi header for the whole period
        combined_total = sum(
            sum(e.nominal for e in entries) for entries in grouped.values()
        )

        # Enforce budget per promo before creating
        programs_for_budget = [
            {"promo_id": p_id, "nominal": Decimal(str(sum(e.nominal for e in entries)))}
            for p_id, entries in grouped.items()
        ]
        rolled_entri_ids = [e.id for entries in grouped.values() for e in entries]
        validate_budget(programs_for_budget, exclude_entri_ids=rolled_entri_ids)

        ppn_rate = Decimal("11.00")
        pph_rate = Decimal("2.00")
        dpp, ppn_amount, pph_amount, total_net = _compute_taxes(
            Decimal(str(combined_total)), True, ppn_rate, pph_rate
        )

        # Primary promo = first grouped promo
        primary_promo_id = next(iter(grouped))

        realisasi = Realisasi(
            division_id=division_id,
            promo_id=primary_promo_id,
            periode_month=periode_month,
            tgl_input=date.today(),
            kategori="KWITANSI",
            sumber="KWITANSI",
            total_bruto=Decimal(str(combined_total)),
            porsi_principal=Decimal(str(combined_total)),
            porsi_distributor=Decimal("0.00"),
            is_ppn_included=True,
            ppn_rate=ppn_rate,
            dpp=dpp,
            ppn_amount=ppn_amount,
            pph_rate=pph_rate,
            pph_amount=pph_amount,
            total_net=total_net,
            has_baris=True,
            status="DRAFT",
            catatan=f"Generated otomatis periode {periode_month}",
            created_by=user_id,
        )
        db.session.add(realisasi)
        db.session.flush()

        program_count = 0
        for p_id, entries in grouped.items():
            promo = db.session.get(Promo, p_id)
            group_total = sum(e.nominal for e in entries)
            rp = RealisasiProgram(
                realisasi_id=realisasi.id,
                division_id=division_id,
                promo_id=p_id,
                nominal=Decimal(str(group_total)),
                is_primary=(p_id == primary_promo_id),
            )
            db.session.add(rp)
            program_count += 1

            for e in entries:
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
                    nilai_bruto=e.nominal,
                    porsi_principal=e.nominal,
                    porsi_distributor=Decimal("0.00"),
                    nilai_realisasi=e.nominal,
                    basis_realisasi="KWITANSI",
                )
                db.session.add(baris)

        RealisasiService.log_audit(
            entity_id=realisasi.id,
            action="GENERATE_FROM_KWITANSI",
            actor_id=user_id,
            division_id=division_id,
            new_val={"total_nominal": float(combined_total), "program_count": program_count},
        )

        rolled_entri_ids = [e.id for entries in grouped.values() for e in entries]
        db.session.flush()
        sync_entri_visibility(rolled_entri_ids)
        sync_promo_visibility(grouped.keys())
        sync_realisasi_visibility([realisasi.id])

        db.session.commit()
        return {
            "dry_run": False,
            "created_count": 1,
            "created_ids": [str(realisasi.id)],
            "created_program_count": program_count,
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
            # Validate every program belongs to this division and has positive nominal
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
        else:
            promo_id_raw = data.get("promo_id")
            if not promo_id_raw:
                raise ValueError("promo_id atau programs wajib diisi.")
            primary_promo_id = uuid.UUID(str(promo_id_raw))
            total_bruto = Decimal(str(data["total_bruto"]))
            validated_programs = [{"promo_id": primary_promo_id, "nominal": total_bruto}]

        validate_budget(validated_programs)

        porsi_p = Decimal(str(data.get("porsi_principal", total_bruto)))
        porsi_d = Decimal(str(data.get("porsi_distributor", 0)))
        periode_month = data.get("periode_month", datetime.now().strftime("%Y-%m"))
        tgl_input = (
            datetime.strptime(data["tgl_input"], "%Y-%m-%d").date()
            if "tgl_input" in data else date.today()
        )

        ppn_rate = Decimal(str(data.get("ppn_rate", "11.00")))
        pph_rate = Decimal(str(data.get("pph_rate", "2.00")))
        is_ppn_included = data.get("is_ppn_included", True)
        no_nd = _clean_optional_str(data.get("no_nd"))
        total_pembanding = _parse_optional_money(data.get("total_pembanding"), "total_pembanding")
        items_input = data.get("items") or []

        dpp, ppn_amount, pph_amount, total_net = _compute_taxes(
            total_bruto, is_ppn_included, ppn_rate, pph_rate
        )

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
            is_ppn_included=is_ppn_included,
            ppn_rate=ppn_rate,
            dpp=dpp,
            ppn_amount=ppn_amount,
            pph_rate=pph_rate,
            pph_amount=pph_amount,
            total_net=total_net,
            has_baris=bool(items_input),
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

        for item in items_input:
            nilai_rel = _parse_optional_money(item.get("nilai_realisasi"), "nilai_realisasi")
            if nilai_rel is None:
                raise ValueError("nilai_realisasi pada item baris wajib diisi.")
            nilai_pemb = _parse_optional_money(item.get("nilai_pembanding"), "nilai_pembanding")
            nilai_adj = _parse_optional_money(
                item.get("nilai_adjustment"), "nilai_adjustment", allow_negative=True
            )
            tgl_dok_str = item.get("tgl_dokumen") or item.get("tgl_invoice")
            tgl_dok = (
                datetime.strptime(tgl_dok_str, "%Y-%m-%d").date()
                if tgl_dok_str else None
            )
            baris = RealisasiBaris(
                realisasi_id=r.id,
                division_id=division_id,
                promo_id=primary_promo_id,
                no_invoice=_clean_optional_str(item.get("no_dokumen") or item.get("no_invoice")),
                no_nd=_clean_optional_str(item.get("no_nd")) or no_nd,
                tgl_invoice=tgl_dok,
                outlet_name=_clean_optional_str(item.get("outlet_name")),
                nilai_bruto=nilai_rel,
                porsi_principal=nilai_rel,
                porsi_distributor=Decimal("0.00"),
                nilai_realisasi=nilai_rel,
                nilai_pembanding=nilai_pemb,
                nilai_adjustment=nilai_adj,
                basis_realisasi="MANUAL",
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
            "porsi_principal", "porsi_distributor", "is_ppn_included",
            "ppn_rate", "pph_rate", "no_nd", "total_pembanding",
        )
        for field in editable:
            if field in data:
                val = data[field]
                if field == "tgl_input" and isinstance(val, str):
                    val = datetime.strptime(val, "%Y-%m-%d").date()
                elif field in ("porsi_principal", "porsi_distributor", "ppn_rate", "pph_rate"):
                    val = Decimal(str(val))
                elif field == "is_ppn_included":
                    val = bool(val)
                elif field == "no_nd":
                    val = _clean_optional_str(val)
                elif field == "total_pembanding":
                    val = _parse_optional_money(val, "total_pembanding")
                setattr(r, field, val)

        old_promo_ids = [rp.promo_id for rp in r.programs]
        programs_input = data.get("programs")
        if programs_input is not None:
            # Validate programs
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

            new_total = sum(p["nominal"] for p in validated)

            if "total_bruto" in data:
                supplied = Decimal(str(data["total_bruto"]))
                if abs(new_total - supplied) > Decimal("0.01"):
                    raise ValueError(
                        f"Jumlah nominal program ({new_total}) tidak sesuai dengan total_bruto ({supplied})."
                    )
            r.total_bruto = new_total

            validate_budget(validated, exclude_realisasi_id=r.id)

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

            r.promo_id = validated[0]["promo_id"]
        elif "total_bruto" in data:
            r.total_bruto = Decimal(str(data["total_bruto"]))
            # Validate budget using existing program rows with the unchanged nominals
            existing_programs = RealisasiProgram.query.filter_by(realisasi_id=r.id).all()
            if not existing_programs:
                raise ValueError(
                    "Tidak ada program yang terdaftar; gunakan field 'programs' untuk memperbarui."
                )
            programs_for_budget = [
                {"promo_id": rp.promo_id, "nominal": rp.nominal}
                for rp in existing_programs
            ]
            validate_budget(programs_for_budget, exclude_realisasi_id=r.id)

        # Recompute taxes
        dpp, ppn_amount, pph_amount, total_net = _compute_taxes(
            r.total_bruto,
            bool(r.is_ppn_included),
            Decimal(str(r.ppn_rate)),
            Decimal(str(r.pph_rate)),
        )
        r.dpp = dpp
        r.ppn_amount = ppn_amount
        r.pph_amount = pph_amount
        r.total_net = total_net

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

        if "no_nd" in data:
            r.no_nd = _clean_optional_str(data.get("no_nd"))
        if "total_pembanding" in data:
            r.total_pembanding = _parse_optional_money(
                data.get("total_pembanding"), "total_pembanding"
            )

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

        db.session.flush()
        new_baris = RealisasiBaris.query.filter_by(realisasi_id=r.id).all()
        new_summary = _summarize_pembanding(r, new_baris)

        RealisasiService.log_audit(
            entity_id=r.id,
            action="UPDATE_ND_PEMBANDING",
            actor_id=user_id,
            division_id=r.division_id,
            old_val={
                "no_nd": old_summary["no_nd"],
                "total_pembanding": old_summary["total_pembanding"],
            },
            new_val={
                "no_nd": new_summary["no_nd"],
                "total_pembanding": new_summary["total_pembanding"],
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
                )
            )
        rows = query.order_by(Realisasi.created_at.desc()).all()

        wb = Workbook()
        ws = wb.active
        ws.title = "Data Realisasi"

        headers = [
            "Tanggal Input", "Periode", "Program", "Nomor ND", "Total Bruto",
            "Pembanding ND", "Selisih Variance",
            "DPP", "PPN", "PPh", "Total Net", "Status", "Sumber", "Catatan", "Alasan Void",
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
            pembanding_info = _summarize_pembanding(r, baris_list)
            ws.append([
                r.tgl_input.isoformat() if r.tgl_input else "",
                r.periode_month or "",
                kode_list,
                pembanding_info["no_nd"] or "",
                float(r.total_bruto),
                pembanding_info["total_pembanding"] if pembanding_info["has_pembanding"] else "",
                pembanding_info["selisih"] if pembanding_info["has_pembanding"] else "",
                float(r.dpp) if r.dpp is not None else "",
                float(r.ppn_amount) if r.ppn_amount is not None else "",
                float(r.pph_amount) if r.pph_amount is not None else "",
                float(r.total_net) if r.total_net is not None else "",
                r.status,
                r.sumber,
                r.catatan or "",
                r.void_reason or "",
            ])

        money_cols = [5, 6, 7, 8, 9, 10, 11]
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

        programs_for_budget = [
            {"promo_id": rp.promo_id, "nominal": rp.nominal}
            for rp in r.programs
        ]
        if not programs_for_budget and r.promo_id:
            programs_for_budget = [{"promo_id": r.promo_id, "nominal": r.total_bruto}]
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
