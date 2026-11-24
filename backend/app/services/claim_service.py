import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimBaris, ClaimNoAlias, ClaimProgram
from app.models.promo import Promo
from app.models.realisasi import RealisasiBaris
from app.models.user import AppUser
from app.services.promo_service import normalize_promo_code


class ClaimService:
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
            entity="claim",
            entity_id=entity_id,
            action=action,
            detail={"old": old_val, "new": new_val} if (old_val or new_val) else None,
        )
        db.session.add(audit)

    @staticmethod
    def list_claims(
        division_id: uuid.UUID,
        promo_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        principal_status: Optional[str] = None,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        query = Claim.query.filter_by(division_id=division_id)

        if promo_id:
            query = query.join(ClaimProgram, Claim.id == ClaimProgram.claim_id).filter(
                ClaimProgram.promo_id == promo_id
            )
        if status:
            query = query.filter(Claim.status == status)
        if principal_status:
            query = query.filter(Claim.principal_status == principal_status)
        if periode_from:
            query = query.filter(Claim.tgl_claim >= datetime.strptime(periode_from, "%Y-%m-%d").date())
        if periode_to:
            query = query.filter(Claim.tgl_claim <= datetime.strptime(periode_to, "%Y-%m-%d").date())

        if q:
            term = f"%{q.strip().lower()}%"
            # Search by no_claim or no_claim alias
            query = query.outerjoin(ClaimNoAlias, Claim.id == ClaimNoAlias.claim_id).filter(
                or_(
                    Claim.no_claim.ilike(term),
                    Claim.no_claim_norm.ilike(term),
                    ClaimNoAlias.code.ilike(term),
                    ClaimNoAlias.code_norm.ilike(term),
                )
            ).distinct()

        total = query.count()
        items = (
            query.order_by(Claim.tgl_claim.desc(), Claim.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

        data = []
        for c in items:
            progs = [
                {
                    "promo_id": str(cp.promo_id),
                    "kode_promo": cp.promo.kode_promo if cp.promo else None,
                    "nama_promo": cp.promo.nama_promo if cp.promo else None,
                    "nominal": float(cp.nominal),
                    "is_primary": cp.is_primary,
                }
                for cp in c.programs
            ]
            primary_prog = next((p for p in progs if p["is_primary"]), progs[0] if progs else None)

            data.append({
                "id": str(c.id),
                "division_id": str(c.division_id),
                "no_claim": c.no_claim,
                "tgl_claim": c.tgl_claim.isoformat() if c.tgl_claim else None,
                "total_claim": float(c.total_claim),
                "dpp": float(c.dpp) if c.dpp is not None else None,
                "ppn_amount": float(c.ppn_amount) if c.ppn_amount is not None else None,
                "pph_amount": float(c.pph_amount) if c.pph_amount is not None else None,
                "amount_approved": float(c.amount_approved) if c.amount_approved is not None else None,
                "selisih": float(c.selisih) if c.selisih is not None else None,
                "status": c.status,
                "principal_status": c.principal_status,
                "status_principal": c.principal_status,
                "amount_approved_principal": float(c.amount_approved) if c.amount_approved is not None else None,
                "ppn": float(c.ppn_amount) if c.ppn_amount is not None else None,
                "pph": float(c.pph_amount) if c.pph_amount is not None else None,
                "periode_claim": c.tgl_claim.strftime("%Y-%m") if c.tgl_claim else None,
                "sumber": c.sumber,
                "programs": progs,
                "primary_program": primary_prog,
                "created_by": str(c.created_by),
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })

        meta = {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": (total + size - 1) // size if total > 0 else 1,
        }
        return data, meta

    @staticmethod
    def get_claim_detail(claim_id: uuid.UUID, division_id: Optional[uuid.UUID] = None) -> Dict[str, Any]:
        c = db.session.get(Claim, claim_id)
        if not c:
            raise ValueError("Claim tidak ditemukan.")
        if division_id and c.division_id != division_id:
            raise PermissionError("Akses ditolak: claim berada di divisi berbeda.")

        programs_data = [
            {
                "id": str(cp.id),
                "promo_id": str(cp.promo_id),
                "kode_promo": cp.promo.kode_promo if cp.promo else None,
                "nama_promo": cp.promo.nama_promo if cp.promo else None,
                "nominal": float(cp.nominal),
                "is_primary": cp.is_primary,
            }
            for cp in c.programs
        ]

        aliases_data = [
            {
                "id": str(a.id),
                "source": a.source,
                "code": a.code,
            }
            for a in c.aliases
        ]

        alokasi_data = [
            {
                "id": str(al.id),
                "realisasi_baris_id": str(al.realisasi_baris_id),
                "no_invoice": al.realisasi_baris.no_invoice if al.realisasi_baris else None,
                "outlet_name": al.realisasi_baris.outlet_name if al.realisasi_baris else None,
                "nominal": float(al.nominal),
                "catatan": al.catatan,
            }
            for al in c.alokasi
        ]
        total_alokasi = sum(a["nominal"] for a in alokasi_data)

        baris_data = [
            {
                "id": str(b.id),
                "no_invoice": b.no_invoice,
                "tgl_invoice": b.tgl_invoice.isoformat() if b.tgl_invoice else None,
                "outlet_code": b.outlet_code,
                "outlet_name": b.outlet_name,
                "dpp_distributor": float(b.dpp_distributor) if b.dpp_distributor is not None else None,
                "ppn_distributor": float(b.ppn_distributor) if b.ppn_distributor is not None else None,
                "pph_distributor": float(b.pph_distributor) if b.pph_distributor is not None else None,
                "amount_diajukan": float(b.amount_diajukan) if b.amount_diajukan is not None else None,
                "amount_approved": float(b.amount_approved) if b.amount_approved is not None else None,
            }
            for b in c.baris
        ]

        return {
            "id": str(c.id),
            "division_id": str(c.division_id),
            "no_claim": c.no_claim,
            "tgl_claim": c.tgl_claim.isoformat() if c.tgl_claim else None,
            "total_claim": float(c.total_claim),
            "is_ppn_included": c.is_ppn_included,
            "ppn_rate": float(c.ppn_rate) if c.ppn_rate is not None else None,
            "dpp": float(c.dpp) if c.dpp is not None else None,
            "ppn_amount": float(c.ppn_amount) if c.ppn_amount is not None else None,
            "pph_rate": float(c.pph_rate) if c.pph_rate is not None else None,
            "pph_amount": float(c.pph_amount) if c.pph_amount is not None else None,
            "amount_approved": float(c.amount_approved) if c.amount_approved is not None else None,
            "selisih": float(c.selisih) if c.selisih is not None else None,
            "status": c.status,
            "principal_status": c.principal_status,
            "status_principal": c.principal_status,
            "amount_approved_principal": float(c.amount_approved) if c.amount_approved is not None else None,
            "ppn": float(c.ppn_amount) if c.ppn_amount is not None else None,
            "pph": float(c.pph_amount) if c.pph_amount is not None else None,
            "periode_claim": c.tgl_claim.strftime("%Y-%m") if c.tgl_claim else None,
            "status_source": c.status_source,
            "tgl_pengajuan": c.tgl_pengajuan.isoformat() if c.tgl_pengajuan else None,
            "tgl_keputusan": c.tgl_keputusan.isoformat() if c.tgl_keputusan else None,
            "no_surat_tolakan": c.no_surat_tolakan,
            "tgl_surat_tolakan": c.tgl_surat_tolakan.isoformat() if c.tgl_surat_tolakan else None,
            "resi": c.resi,
            "tgl_terima": c.tgl_terima.isoformat() if c.tgl_terima else None,
            "catatan": c.catatan,
            "principal_note": c.principal_note,
            "sumber": c.sumber,
            "is_locked": c.is_locked,
            "created_by": str(c.created_by),
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "approved_at": c.approved_at.isoformat() if c.approved_at else None,
            "programs": programs_data,
            "aliases": aliases_data,
            "baris": baris_data,
            "alokasi": alokasi_data,
            "total_alokasi": total_alokasi,
            "sisa_alokasi": float(c.total_claim) - total_alokasi,
        }

    @staticmethod
    def create_claim(
        division_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        no_claim = str(data["no_claim"]).strip()
        no_claim_norm = normalize_promo_code(no_claim)

        # Cek keunikan no_claim di divisi ini
        existing = Claim.query.filter_by(division_id=division_id, no_claim_norm=no_claim_norm).first()
        if existing:
            raise ValueError(f"Nomor claim '{no_claim}' sudah terdaftar pada batch/claim ID: {existing.id}.")

        tgl_claim = datetime.strptime(data["tgl_claim"], "%Y-%m-%d").date() if "tgl_claim" in data else date.today()

        # Formula Resmi D7: Total Claim = DPP + PPN - PPh
        dpp = Decimal(str(data.get("dpp", 0)))
        raw_ppn = data.get("ppn_amount") if data.get("ppn_amount") is not None else data.get("ppn", 0)
        raw_pph = data.get("pph_amount") if data.get("pph_amount") is not None else data.get("pph", 0)
        ppn_amount = Decimal(str(raw_ppn))
        pph_amount = Decimal(str(raw_pph))

        # Jika total_claim diisi langsung (mis. input manual tanpa komponen pajak)
        if "total_claim" in data and dpp == 0 and ppn_amount == 0:
            total_claim = Decimal(str(data["total_claim"]))
            ppn_rate = Decimal(str(data.get("ppn_rate", "11.00")))
            pph_rate = Decimal(str(data.get("pph_rate", "2.00")))
            dpp = round(total_claim / (Decimal("1") + ppn_rate / Decimal("100")), 2)
            ppn_amount = total_claim - dpp
            pph_amount = round(dpp * pph_rate / Decimal("100"), 2)
            total_claim = dpp + ppn_amount - pph_amount
        else:
            total_claim = dpp + ppn_amount - pph_amount

        if total_claim <= Decimal("0.00"):
            raise ValueError("Total claim harus lebih besar dari 0.")

        amount_approved = Decimal(str(data["amount_approved"])) if "amount_approved" in data and data["amount_approved"] is not None else None
        selisih = (amount_approved - total_claim) if amount_approved is not None else None

        claim = Claim(
            division_id=division_id,
            no_claim=no_claim,
            no_claim_norm=no_claim_norm,
            tgl_claim=tgl_claim,
            total_claim=total_claim,
            dpp=dpp,
            ppn_amount=ppn_amount,
            pph_amount=pph_amount,
            amount_approved=amount_approved,
            selisih=selisih,
            status="DRAFT",
            principal_status=data.get("principal_status") or data.get("status_principal", "BELUM_DIAJUKAN"),
            sumber=data.get("sumber", "MANUAL"),
            catatan=data.get("catatan"),
            created_by=user_id,
        )
        db.session.add(claim)
        db.session.flush()

        # Program association (multi-promo D5)
        programs_input = data.get("programs", [])
        if not programs_input and "promo_id" in data:
            programs_input = [{"promo_id": data["promo_id"], "nominal": total_claim, "is_primary": True}]

        if not programs_input:
            raise ValueError("Klaim harus memiliki minimal 1 program terkait.")

        if len(programs_input) == 1:
            p_nom_raw = programs_input[0].get("nominal") if programs_input[0].get("nominal") is not None else programs_input[0].get("nominal_diajukan")
            if p_nom_raw is None or Decimal(str(p_nom_raw)) == 0:
                programs_input[0]["nominal"] = total_claim
            else:
                programs_input[0]["nominal"] = Decimal(str(p_nom_raw))

        for idx, p_item in enumerate(programs_input):
            p_uuid = uuid.UUID(str(p_item["promo_id"]))
            p_nom_raw = p_item.get("nominal") if p_item.get("nominal") is not None else p_item.get("nominal_diajukan", total_claim)
            p_nom = Decimal(str(p_nom_raw))
            is_prim = p_item.get("is_primary", (idx == 0))

            cp = ClaimProgram(
                claim_id=claim.id,
                division_id=division_id,
                promo_id=p_uuid,
                nominal=p_nom,
                is_primary=is_prim,
            )
            db.session.add(cp)

        # Alias mapping jika ada
        if "aliases" in data:
            for al in data["aliases"]:
                code_str = al.get("code") or al.get("alias_value")
                if not code_str:
                    continue
                alias_obj = ClaimNoAlias(
                    claim_id=claim.id,
                    division_id=division_id,
                    source=al.get("source") or al.get("alias_type", "DISTRIBUTOR_CLAIM"),
                    code=code_str,
                    code_norm=normalize_promo_code(code_str),
                )
                db.session.add(alias_obj)

        ClaimService.log_audit(
            entity_id=claim.id,
            action="CREATE_CLAIM",
            actor_id=user_id,
            division_id=division_id,
            new_val={"no_claim": no_claim, "total_claim": float(total_claim)},
        )
        db.session.commit()
        return ClaimService.get_claim_detail(claim.id)

    @staticmethod
    def submit_claim(claim_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        c = db.session.get(Claim, claim_id)
        if not c:
            raise ValueError("Claim tidak ditemukan.")
        if c.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Claim berstatus {c.status} tidak dapat diajukan.")

        # Validasi multi-program: bila >1 program, total nominal program harus cocok dengan total_claim
        if len(c.programs) > 1:
            total_prog = sum(p.nominal for p in c.programs)
            if abs(total_prog - c.total_claim) > Decimal("0.05"):
                raise ValueError(f"Total nominal program (Rp {total_prog:,.2f}) tidak sama dengan Total Claim (Rp {c.total_claim:,.2f}).")

        c.status = "SUBMITTED"
        c.submitted_at = datetime.now(timezone.utc)
        ClaimService.log_audit(
            entity_id=c.id,
            action="SUBMIT",
            actor_id=user_id,
            division_id=c.division_id,
        )
        db.session.commit()
        return {"status": "SUBMITTED", "id": str(c.id)}

    @staticmethod
    def approve_claim(claim_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        c = db.session.get(Claim, claim_id)
        if not c:
            raise ValueError("Claim tidak ditemukan.")
        if c.status != "SUBMITTED":
            raise ValueError(f"Hanya claim berstatus SUBMITTED yang dapat disetujui (status saat ini: {c.status}).")
        
        # Maker-checker validation
        if c.created_by == user_id:
            raise PermissionError("Maker-checker violation: Anda tidak dapat menyetujui claim yang Anda buat sendiri.")

        c.status = "APPROVED"
        c.approved_by = user_id
        c.approved_at = datetime.now(timezone.utc)
        c.reject_reason = None

        ClaimService.log_audit(
            entity_id=c.id,
            action="APPROVE",
            actor_id=user_id,
            division_id=c.division_id,
        )
        db.session.commit()
        return {"status": "APPROVED", "id": str(c.id)}

    @staticmethod
    def reject_claim(claim_id: uuid.UUID, user_id: uuid.UUID, reason: str) -> Dict[str, Any]:
        c = db.session.get(Claim, claim_id)
        if not c:
            raise ValueError("Claim tidak ditemukan.")
        if c.status != "SUBMITTED":
            raise ValueError(f"Hanya claim berstatus SUBMITTED yang dapat ditolak.")
        if not reason or len(reason.strip()) < 10:
            raise ValueError("Alasan penolakan wajib diisi minimal 10 karakter.")

        c.status = "REJECTED"
        c.reject_reason = reason.strip()

        ClaimService.log_audit(
            entity_id=c.id,
            action="REJECT",
            actor_id=user_id,
            division_id=c.division_id,
            new_val={"reason": reason},
        )
        db.session.commit()
        return {"status": "REJECTED", "id": str(c.id), "reason": reason}

    @staticmethod
    def update_principal_status(
        claim_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        c = db.session.get(Claim, claim_id)
        if not c:
            raise ValueError("Claim tidak ditemukan.")

        new_status = data.get("principal_status") or data.get("status_principal")
        if not new_status or new_status not in ["BELUM_DIAJUKAN", "DIAJUKAN", "DIVERIFIKASI", "DISETUJUI", "DITOLAK"]:
            raise ValueError(f"Status prinsipal tidak valid: {new_status}")

        old_status = c.principal_status
        if old_status in ("DISETUJUI", "DITOLAK") and new_status in ("BELUM_DIAJUKAN", "DIAJUKAN"):
            raise ValueError(f"Tidak dapat mengubah status principal dari {old_status} kembali ke {new_status}.")

        c.principal_status = new_status

        tgl_kep = data.get("tgl_keputusan") or data.get("tgl_persetujuan_principal")
        if tgl_kep:
            c.tgl_keputusan = datetime.strptime(str(tgl_kep)[:10], "%Y-%m-%d").date()
        tgl_peng = data.get("tgl_pengajuan") or data.get("tgl_pengajuan_principal")
        if tgl_peng:
            c.tgl_pengajuan = datetime.strptime(str(tgl_peng)[:10], "%Y-%m-%d").date()
        if "no_surat_tolakan" in data:
            c.no_surat_tolakan = data["no_surat_tolakan"]
        if "resi" in data:
            c.resi = data["resi"]

        appr_val = data.get("amount_approved") if "amount_approved" in data else data.get("amount_approved_principal")
        if appr_val is not None:
            c.amount_approved = Decimal(str(appr_val))
            c.selisih = c.amount_approved - c.total_claim

        p_note = data.get("principal_note") if "principal_note" in data else data.get("catatan_principal")
        if p_note is not None:
            c.principal_note = p_note

        ClaimService.log_audit(
            entity_id=c.id,
            action="UPDATE_PRINCIPAL_STATUS",
            actor_id=user_id,
            division_id=c.division_id,
            old_val={"principal_status": old_status},
            new_val={"principal_status": new_status, "amount_approved": float(c.amount_approved) if c.amount_approved else None},
        )
        db.session.commit()
        return ClaimService.get_claim_detail(c.id)
