import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app import db
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.realisasi import Realisasi, RealisasiBaris
from app.services.budget_service import ACTIVE_STATUSES, sync_realisasi_visibility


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

        # Ambil seluruh alokasi yang sudah ada di claim ini
        existing_alokasi_baris_ids = set(
            al.realisasi_baris_id for al in claim.alokasi
        )

        # Cari realisasi baris yang promo-nya cocok di divisi yang sama
        # dan realisasinya sudah APPROVED atau SUBMITTED
        query = (
            db.session.query(RealisasiBaris, Realisasi)
            .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
            .filter(
                RealisasiBaris.division_id == division_id,
                RealisasiBaris.promo_id.in_(claim_promos),
                Realisasi.status.in_(["APPROVED", "SUBMITTED"]),
            )
        )

        candidates = query.limit(100).all()

        results = []
        for baris, realisasi in candidates:
            # Only count active claims (ignore REJECTED claims)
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

            # Hitung skor kecocokan
            score = 60
            reasons = ["Program promo cocok"]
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
            kode_promo_str = baris.kode_principal or (baris.promo.kode_promo if hasattr(baris, "promo") and baris.promo else None)

            results.append({
                "realisasi_baris_id": str(baris.id),
                "realisasi_id": str(realisasi.id),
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

        results.sort(key=lambda x: x["confidence_score"], reverse=True)
        return results

    @staticmethod
    def allocate_claim(
        claim_id: uuid.UUID,
        realisasi_baris_id: uuid.UUID,
        nominal: Decimal,
        user_id: uuid.UUID,
        catatan: Optional[str] = None,
    ) -> Dict[str, Any]:
        claim = db.session.get(Claim, claim_id)
        if not claim:
            raise ValueError("Claim tidak ditemukan.")
        if claim.status not in ["DRAFT", "REJECTED"]:
            raise ValueError(f"Tidak dapat mengubah alokasi pada claim berstatus {claim.status}.")

        baris = db.session.get(RealisasiBaris, realisasi_baris_id)
        if not baris:
            raise ValueError("Baris realisasi tidak ditemukan.")

        if baris.division_id != claim.division_id:
            raise ValueError("Divisi baris realisasi tidak cocok dengan divisi claim.")

        if baris.realisasi and baris.realisasi.status != "APPROVED":
            raise ValueError(f"Header realisasi harus berstatus APPROVED, saat ini: {baris.realisasi.status}.")

        if nominal <= Decimal("0.00"):
            raise ValueError("Nominal alokasi harus lebih besar dari 0.")

        # Cek total alokasi saat ini di claim ini (selain alokasi ini sendiri jika edit)
        current_allocated = db.session.query(
            db.func.coalesce(db.func.sum(ClaimAlokasi.nominal), 0)
        ).filter(
            ClaimAlokasi.claim_id == claim_id,
            ClaimAlokasi.realisasi_baris_id != realisasi_baris_id,
        ).scalar()

        new_total_claim_allocation = Decimal(str(current_allocated)) + nominal
        if new_total_claim_allocation > claim.total_claim:
            raise ValueError(
                f"CLAIM_ALOKASI_OVER: Total alokasi (Rp {new_total_claim_allocation:,.2f}) "
                f"melebihi Total Claim (Rp {claim.total_claim:,.2f})."
            )

        # Cek alokasi baris realisasi tidak over-allocate terhadap nilai baris kwitansi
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

        # Upsert alokasi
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
                nominal=nominal,
                catatan=catatan,
                created_by=user_id,
            )
            db.session.add(alokasi)

        # Audit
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
        db.session.delete(alokasi)
        db.session.flush()
        if rel_id:
            sync_realisasi_visibility([rel_id])
        db.session.commit()
        return True
