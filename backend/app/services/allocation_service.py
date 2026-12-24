import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris
from app.services.budget_service import (
    ACTIVE_STATUSES,
    BUDGET_TOLERANCE,
    get_entri_usage_breakdown,
    sync_entri_visibility,
    sync_realisasi_visibility,
)
from app.utils.money import quantize_money


class AllocationService:
    @staticmethod
    def suggest_allocations(claim_id: uuid.UUID, division_id: uuid.UUID) -> List[Dict[str, Any]]:
        claim = db.session.get(Claim, claim_id)
        if not claim:
            raise ValueError("Claim tidak ditemukan.")

        # Dapatkan seluruh promo_id yang ditunjuk oleh claim ini
        claim_promos = [cp.promo_id for cp in claim.programs]
        if not claim_promos:
            return []

        existing_alokasi_baris_ids = {
            al.realisasi_baris_id for al in claim.alokasi if al.realisasi_baris_id
        }
        existing_alokasi_entri_ids = {
            al.promo_entri_id for al in claim.alokasi if al.promo_entri_id
        }

        # 1. RealisasiBaris candidates (from APPROVED or SUBMITTED Realisasi)
        candidates = (
            db.session.query(RealisasiBaris, Realisasi)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(
                RealisasiBaris.division_id == division_id,
                RealisasiBaris.promo_id.in_(claim_promos),
                Realisasi.status.in_(["APPROVED", "SUBMITTED"]),
            )
            .limit(100)
            .all()
        )

        results = []
        for baris, realisasi in candidates:
            total_allocated_to_baris = (
                db.session.query(db.func.coalesce(db.func.sum(ClaimAlokasi.nominal), 0))
                .join(Claim, ClaimAlokasi.claim_id == Claim.id)
                .filter(
                    ClaimAlokasi.realisasi_baris_id == baris.id,
                    Claim.status.in_(ACTIVE_STATUSES),
                )
                .scalar()
            )

            sisa_baris = baris.nilai_realisasi - Decimal(str(total_allocated_to_baris))
            is_already_in_this_claim = baris.id in existing_alokasi_baris_ids

            if sisa_baris <= Decimal("0.00") and not is_already_in_this_claim:
                continue

            score = 60
            reasons = ["Program promo cocok", "Via Realisasi"]
            if baris.tgl_invoice and claim.tgl_claim:
                diff_days = abs((claim.tgl_claim - baris.tgl_invoice).days)
                if diff_days <= 30:
                    score += 25
                    reasons.append("Tanggal berdekatan (<= 30 hari)")
                elif diff_days <= 60:
                    score += 15
                    reasons.append("Tanggal berdekatan (<= 60 hari)")

            if abs(baris.nilai_realisasi - claim.total_claim) < Decimal("500000"):
                score += 15
                reasons.append("Nominal mendekati total claim")

            remaining_val = float(max(Decimal("0.00"), sisa_baris))
            doc_label = baris.no_invoice or realisasi.no_nd or f"REAL-{str(realisasi.id)[:8].upper()}"
            kode_promo_str = baris.kode_principal or (
                baris.promo.kode_promo if hasattr(baris, "promo") and baris.promo else None
            )

            results.append({
                "target_type": "REALISASI_BARIS",
                "realisasi_baris_id": str(baris.id),
                "realisasi_id": str(realisasi.id),
                "promo_entri_id": None,
                "promo_id": str(baris.promo_id),
                "kode_promo": kode_promo_str,
                "no_invoice": baris.no_invoice,
                "no_dokumen": doc_label,
                "tgl_invoice": baris.tgl_invoice.isoformat() if baris.tgl_invoice else None,
                "outlet_name": baris.outlet_name,
                "outlet_code": baris.outlet_code,
                "nilai_realisasi": float(baris.nilai_realisasi),
                "sisa_dapat_dialokasikan": remaining_val,
                "remaining_unallocated": remaining_val,
                "is_already_allocated_here": is_already_in_this_claim,
                "confidence_score": min(100, score),
                "match_reasons": reasons,
            })

        # 2. Direct APPROVED PromoEntri candidates (claim without requiring prior Realisasi)
        entri_candidates = (
            db.session.query(PromoEntri, Promo)
            .join(Promo, PromoEntri.promo_id == Promo.id)
            .filter(
                PromoEntri.division_id == division_id,
                PromoEntri.promo_id.in_(claim_promos),
                PromoEntri.status == "APPROVED",
            )
            .order_by(PromoEntri.tgl_dokumen.desc(), PromoEntri.created_at.desc())
            .limit(100)
            .all()
        )
        entri_breakdown = get_entri_usage_breakdown([e.id for e, _ in entri_candidates])
        for entri, promo in entri_candidates:
            info = entri_breakdown.get(entri.id, {"total_used": Decimal("0.00")})
            sisa_entri = quantize_money(Decimal(str(entri.nominal)) - info["total_used"])
            is_already_in_this_claim = entri.id in existing_alokasi_entri_ids
            if sisa_entri <= BUDGET_TOLERANCE and not is_already_in_this_claim:
                continue

            score = 55
            reasons = ["Program promo cocok", "Langsung dari Entri Promo (tanpa Realisasi)"]
            if entri.tgl_dokumen and claim.tgl_claim:
                entri_date = entri.tgl_dokumen.date() if hasattr(entri.tgl_dokumen, "date") else entri.tgl_dokumen
                diff_days = abs((claim.tgl_claim - entri_date).days)
                if diff_days <= 30:
                    score += 25
                    reasons.append("Tanggal berdekatan (<= 30 hari)")
                elif diff_days <= 60:
                    score += 15
                    reasons.append("Tanggal berdekatan (<= 60 hari)")
            if abs(Decimal(str(entri.nominal)) - claim.total_claim) < Decimal("500000"):
                score += 15
                reasons.append("Nominal mendekati total claim")

            remaining_val = float(max(Decimal("0.00"), sisa_entri))
            doc_label = entri.no_dokumen or f"KW-{str(entri.id)[:8].upper()}"
            results.append({
                "target_type": "PROMO_ENTRI",
                "realisasi_baris_id": None,
                "realisasi_id": None,
                "promo_entri_id": str(entri.id),
                "promo_id": str(entri.promo_id),
                "kode_promo": promo.kode_promo if promo else None,
                "no_invoice": entri.no_dokumen,
                "no_dokumen": doc_label,
                "tgl_invoice": entri.tgl_dokumen.isoformat() if entri.tgl_dokumen else None,
                "outlet_name": entri.outlet_name,
                "outlet_code": entri.outlet_code,
                "nilai_realisasi": float(entri.nominal),
                "sisa_dapat_dialokasikan": remaining_val,
                "remaining_unallocated": remaining_val,
                "is_already_allocated_here": is_already_in_this_claim,
                "confidence_score": min(100, score),
                "match_reasons": reasons,
            })

        results.sort(key=lambda x: x["confidence_score"], reverse=True)
        return results

    @staticmethod
    def allocate_claim(
        claim_id: uuid.UUID,
        realisasi_baris_id: Optional[uuid.UUID],
        nominal: Decimal,
        user_id: uuid.UUID,
        catatan: Optional[str] = None,
        promo_entri_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        claim = db.session.get(Claim, claim_id)
        if not claim:
            raise ValueError("Claim tidak ditemukan.")
        if claim.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Tidak dapat mengubah alokasi pada claim berstatus {claim.status}.")

        if bool(realisasi_baris_id) == bool(promo_entri_id):
            raise ValueError("Pilih tepat satu target: realisasi_baris_id atau promo_entri_id.")

        nominal = quantize_money(nominal)
        if nominal <= Decimal("0.00"):
            raise ValueError("Nominal alokasi harus lebih besar dari 0.")

        if realisasi_baris_id is not None:
            baris = db.session.get(RealisasiBaris, realisasi_baris_id)
            if not baris:
                raise ValueError("Baris realisasi tidak ditemukan.")
            if baris.division_id != claim.division_id:
                raise ValueError("Divisi baris realisasi tidak cocok dengan divisi claim.")
            if baris.realisasi and baris.realisasi.status != "APPROVED":
                raise ValueError(
                    f"Header realisasi harus berstatus APPROVED, saat ini: {baris.realisasi.status}."
                )

            current_allocated = db.session.query(
                db.func.coalesce(db.func.sum(ClaimAlokasi.nominal), 0)
            ).filter(
                ClaimAlokasi.claim_id == claim_id,
                (ClaimAlokasi.realisasi_baris_id.is_(None)) | (ClaimAlokasi.realisasi_baris_id != realisasi_baris_id),
            ).scalar()

            new_total_claim_allocation = Decimal(str(current_allocated)) + nominal
            if new_total_claim_allocation > claim.total_claim:
                raise ValueError(
                    f"CLAIM_ALOKASI_OVER: Total alokasi (Rp {new_total_claim_allocation:,.2f}) "
                    f"melebihi Total Claim (Rp {claim.total_claim:,.2f})."
                )

            current_baris_allocated = (
                db.session.query(db.func.coalesce(db.func.sum(ClaimAlokasi.nominal), 0))
                .join(Claim, ClaimAlokasi.claim_id == Claim.id)
                .filter(
                    ClaimAlokasi.realisasi_baris_id == realisasi_baris_id,
                    ClaimAlokasi.claim_id != claim_id,
                    Claim.status.in_(ACTIVE_STATUSES),
                )
                .scalar()
            )
            new_total_baris_allocation = Decimal(str(current_baris_allocated)) + nominal
            if new_total_baris_allocation > baris.nilai_realisasi:
                raise ValueError(
                    f"BARIS_ALOKASI_OVER: Total alokasi (Rp {new_total_baris_allocation:,.2f}) "
                    f"melebihi nilai baris kwitansi (Rp {baris.nilai_realisasi:,.2f})."
                )

            alokasi = ClaimAlokasi.query.filter_by(
                claim_id=claim_id, realisasi_baris_id=realisasi_baris_id
            ).first()
            if alokasi:
                alokasi.nominal = nominal
                alokasi.catatan = catatan
            else:
                alokasi = ClaimAlokasi(
                    division_id=claim.division_id,
                    claim_id=claim_id,
                    realisasi_baris_id=realisasi_baris_id,
                    promo_entri_id=None,
                    nominal=nominal,
                    catatan=catatan,
                    created_by=user_id,
                )
                db.session.add(alokasi)

            audit = PromoAudit(
                division_id=claim.division_id,
                actor_id=user_id,
                entity="claim",
                entity_id=claim_id,
                action="ALLOCATE",
                detail={"realisasi_baris_id": str(realisasi_baris_id), "nominal": float(nominal)},
            )
            db.session.add(audit)
            db.session.flush()
            sync_realisasi_visibility([baris.realisasi_id])
            db.session.commit()
            return {
                "id": str(alokasi.id),
                "claim_id": str(claim_id),
                "realisasi_baris_id": str(realisasi_baris_id),
                "promo_entri_id": None,
                "nominal": float(nominal),
                "catatan": catatan,
            }

        # Direct PromoEntri allocation (without prior Realisasi)
        entri = db.session.get(PromoEntri, promo_entri_id)
        if not entri:
            raise ValueError("Entri promo tidak ditemukan.")
        if entri.division_id != claim.division_id:
            raise ValueError("Divisi entri promo tidak cocok dengan divisi claim.")
        if entri.status != "APPROVED":
            raise ValueError(
                f"Entri promo harus berstatus APPROVED, saat ini: {entri.status}."
            )

        current_allocated = db.session.query(
            db.func.coalesce(db.func.sum(ClaimAlokasi.nominal), 0)
        ).filter(
            ClaimAlokasi.claim_id == claim_id,
            ClaimAlokasi.promo_entri_id.is_(None) | (ClaimAlokasi.promo_entri_id != promo_entri_id),
        ).scalar()

        new_total_claim_allocation = Decimal(str(current_allocated)) + nominal
        if new_total_claim_allocation > claim.total_claim:
            raise ValueError(
                f"CLAIM_ALOKASI_OVER: Total alokasi (Rp {new_total_claim_allocation:,.2f}) "
                f"melebihi Total Claim (Rp {claim.total_claim:,.2f})."
            )

        breakdown = get_entri_usage_breakdown([entri.id], exclude_claim_id=claim_id)
        used_other = breakdown.get(entri.id, {"total_used": Decimal("0.00")})["total_used"]
        new_total_entri_used = used_other + nominal
        if new_total_entri_used > Decimal(str(entri.nominal)) + BUDGET_TOLERANCE:
            avail = max(Decimal("0.00"), Decimal(str(entri.nominal)) - used_other)
            raise ValueError(
                f"ENTRI_ALOKASI_OVER: Nominal alokasi (Rp {nominal:,.2f}) "
                f"melebihi sisa outstanding entri promo (Rp {avail:,.2f})."
            )

        alokasi = ClaimAlokasi.query.filter_by(
            claim_id=claim_id, promo_entri_id=promo_entri_id
        ).first()
        if alokasi:
            alokasi.nominal = nominal
            alokasi.catatan = catatan
        else:
            alokasi = ClaimAlokasi(
                division_id=claim.division_id,
                claim_id=claim_id,
                realisasi_baris_id=None,
                promo_entri_id=promo_entri_id,
                nominal=nominal,
                catatan=catatan,
                created_by=user_id,
            )
            db.session.add(alokasi)

        audit = PromoAudit(
            division_id=claim.division_id,
            actor_id=user_id,
            entity="claim",
            entity_id=claim_id,
            action="ALLOCATE_ENTRI",
            detail={"promo_entri_id": str(promo_entri_id), "nominal": float(nominal)},
        )
        db.session.add(audit)
        db.session.flush()
        sync_entri_visibility([entri.id])
        db.session.commit()

        return {
            "id": str(alokasi.id),
            "claim_id": str(claim_id),
            "realisasi_baris_id": None,
            "promo_entri_id": str(promo_entri_id),
            "nominal": float(nominal),
            "catatan": catatan,
        }

    @staticmethod
    def remove_alokasi(claim_id: uuid.UUID, alokasi_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        alokasi = db.session.get(ClaimAlokasi, alokasi_id)
        if not alokasi or alokasi.claim_id != claim_id:
            raise ValueError("Alokasi tidak ditemukan.")

        claim = alokasi.claim
        if claim.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Tidak dapat menghapus alokasi pada claim berstatus {claim.status}.")

        rel_id = alokasi.realisasi_baris.realisasi_id if alokasi.realisasi_baris else None
        entri_id = alokasi.promo_entri_id
        db.session.delete(alokasi)
        db.session.flush()
        if rel_id:
            sync_realisasi_visibility([rel_id])
        if entri_id:
            sync_entri_visibility([entri_id])
        db.session.commit()
        return True
