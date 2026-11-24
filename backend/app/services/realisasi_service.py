import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_

from app import db
from app.models.audit import PromoAudit
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris
from app.models.user import AppUser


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
        if status:
            query = query.filter_by(status=status)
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
                )
            )

        total = query.count()
        items = (
            query.order_by(Realisasi.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

        data = []
        for r in items:
            p = r.promo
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
                "catatan": r.catatan,
                "created_by": str(r.created_by),
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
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
            .order_by(RealisasiBaris.created_at.asc())
            .all()
        )

        baris_data = []
        for b in baris_items:
            baris_data.append({
                "id": str(b.id),
                "promo_entri_id": str(b.promo_entri_id) if b.promo_entri_id else None,
                "no_invoice": b.no_invoice,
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
                "selisih_pembanding": (float(b.nilai_realisasi) - float(b.nilai_pembanding)) if b.nilai_pembanding is not None else None,
                "basis_realisasi": b.basis_realisasi,
                "catatan": b.catatan,
            })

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
            "catatan": r.catatan,
            "reject_reason": r.reject_reason,
            "created_by": str(r.created_by),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "approved_by": str(r.approved_by) if r.approved_by else None,
            "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "baris": baris_data,
        }

    @staticmethod
    def generate_from_kwitansi(
        division_id: uuid.UUID,
        periode_month: str,
        user_id: uuid.UUID,
        promo_ids: Optional[List[uuid.UUID]] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Rollup kwitansi (promo_entri berstatus APPROVED) menjadi draft Realisasi per program.
        
        Keputusan Terkunci D4: Nilai realisasi = nominal kwitansi (promo_entri.nominal).
        """
        # 1. Cari seluruh kwitansi APPROVED di divisi ini
        query = PromoEntri.query.filter_by(
            division_id=division_id,
            status="APPROVED",
        )

        if promo_ids:
            query = query.filter(PromoEntri.promo_id.in_(promo_ids))

        # Dapatkan ID kwitansi yang sudah pernah masuk ke realisasi_baris aktif (abaikan yang REJECTED/CANCELLED)
        used_entri_ids = set(
            row[0] for row in db.session.query(RealisasiBaris.promo_entri_id)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(RealisasiBaris.promo_entri_id.isnot(None))
            .filter(RealisasiBaris.division_id == division_id)
            .filter(~Realisasi.status.in_(["REJECTED", "CANCELLED"]))
            .all()
        )

        all_approved = query.all()

        # Kelompokkan kwitansi per promo_id
        grouped: Dict[uuid.UUID, List[PromoEntri]] = {}
        skipped_count = 0

        for entri in all_approved:
            if entri.id in used_entri_ids:
                skipped_count += 1
                continue

            # Periksa kecocokan periode kwitansi bila ada
            # Jika tgl_dokumen ada, ekstrak 'YYYY-MM', jika tidak gunakan periode_month aktif
            entri_periode = periode_month
            if entri.tgl_dokumen:
                entri_periode = entri.tgl_dokumen.strftime("%Y-%m")
            
            # Jika periode kwitansi berbeda dengan periode_month target, lewati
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
            return {
                "dry_run": True,
                "periode_month": periode_month,
                "programs": programs_summary,
                "per_promo": programs_summary,
                "total_program_tercakup": len(programs_summary),
                "total_kwitansi_tersedia": total_kw,
                "total_nominal": float(total_nom),
                "kwitansi_sudah_terpakai": skipped_count,
            }

        # Eksekusi pembuatan draft realisasi
        created_realisasi_list = []
        for p_id, entries in grouped.items():
            promo = db.session.get(Promo, p_id)
            total_nominal = sum(e.nominal for e in entries)

            # Hitung perpajakan standar
            ppn_rate = Decimal("11.00")
            pph_rate = Decimal("2.00")
            dpp = round(total_nominal / (Decimal("1") + ppn_rate / Decimal("100")), 2)
            ppn_amount = total_nominal - dpp
            pph_amount = round(dpp * pph_rate / Decimal("100"), 2)
            total_net = dpp + ppn_amount - pph_amount

            realisasi = Realisasi(
                division_id=division_id,
                promo_id=p_id,
                periode_month=periode_month,
                tgl_input=date.today(),
                kategori="KWITANSI",
                sumber="KWITANSI",
                total_bruto=total_nominal,
                porsi_principal=total_nominal,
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
                catatan=f"Generated otomatis dari {len(entries)} kwitansi periode {periode_month}",
                created_by=user_id,
            )
            db.session.add(realisasi)
            db.session.flush()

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
                new_val={"total_nominal": float(total_nominal), "kwitansi_count": len(entries)},
            )
            created_realisasi_list.append(str(realisasi.id))

        db.session.commit()
        return {
            "dry_run": False,
            "created_count": len(created_realisasi_list),
            "created_ids": created_realisasi_list,
            "skipped_already_used": skipped_count,
        }

    @staticmethod
    def create_manual_realisasi(
        division_id: uuid.UUID,
        user_id: uuid.UUID,
        data: Dict[str, Any],
    ) -> Dict[str, Any]:
        promo_id = uuid.UUID(data["promo_id"])
        total_bruto = Decimal(str(data["total_bruto"]))
        porsi_p = Decimal(str(data.get("porsi_principal", total_bruto)))
        porsi_d = Decimal(str(data.get("porsi_distributor", 0)))
        periode_month = data.get("periode_month", datetime.now().strftime("%Y-%m"))
        tgl_input = datetime.strptime(data["tgl_input"], "%Y-%m-%d").date() if "tgl_input" in data else date.today()

        ppn_rate = Decimal(str(data.get("ppn_rate", "11.00")))
        pph_rate = Decimal(str(data.get("pph_rate", "2.00")))
        is_ppn_included = data.get("is_ppn_included", True)

        if is_ppn_included:
            dpp = round(total_bruto / (Decimal("1") + ppn_rate / Decimal("100")), 2)
            ppn_amount = total_bruto - dpp
        else:
            dpp = total_bruto
            ppn_amount = round(dpp * ppn_rate / Decimal("100"), 2)

        pph_amount = round(dpp * pph_rate / Decimal("100"), 2)
        total_net = dpp + ppn_amount - pph_amount

        r = Realisasi(
            division_id=division_id,
            promo_id=promo_id,
            periode_month=periode_month,
            tgl_input=tgl_input,
            kategori=data.get("kategori", "KWITANSI"),
            sumber="MANUAL",
            total_bruto=total_bruto,
            porsi_principal=porsi_p,
            porsi_distributor=porsi_d,
            is_ppn_included=is_ppn_included,
            ppn_rate=ppn_rate,
            dpp=dpp,
            ppn_amount=ppn_amount,
            pph_rate=pph_rate,
            pph_amount=pph_amount,
            total_net=total_net,
            has_baris=False,
            status="DRAFT",
            catatan=data.get("catatan"),
            created_by=user_id,
        )
        db.session.add(r)
        db.session.flush()

        RealisasiService.log_audit(
            entity_id=r.id,
            action="CREATE_MANUAL",
            actor_id=user_id,
            division_id=division_id,
            new_val={"total_bruto": float(total_bruto)},
        )
        db.session.commit()
        return RealisasiService.get_realisasi_detail(r.id)

    @staticmethod
    def submit_realisasi(realisasi_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Realisasi berstatus {r.status} tidak dapat diajukan.")
        if r.is_locked:
            raise ValueError("Data saldo awal (LEGACY) terkunci dan tidak dapat diubah.")

        r.status = "SUBMITTED"
        r.submitted_at = datetime.now(timezone.utc)
        RealisasiService.log_audit(
            entity_id=r.id,
            action="SUBMIT",
            actor_id=user_id,
            division_id=r.division_id,
        )
        db.session.commit()
        return {"status": "SUBMITTED", "id": str(r.id)}

    @staticmethod
    def approve_realisasi(realisasi_id: uuid.UUID, user_id: uuid.UUID) -> Dict[str, Any]:
        r = db.session.get(Realisasi, realisasi_id)
        if not r:
            raise ValueError("Realisasi tidak ditemukan.")
        if r.status != "SUBMITTED":
            raise ValueError(f"Hanya realisasi berstatus SUBMITTED yang dapat disetujui (status saat ini: {r.status}).")
        
        # Maker-checker rule: pembuat tidak boleh approve record sendiri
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
            raise ValueError(f"Hanya realisasi berstatus SUBMITTED yang dapat ditolak.")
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
        db.session.commit()
        return {"status": "REJECTED", "id": str(r.id), "reason": reason}
