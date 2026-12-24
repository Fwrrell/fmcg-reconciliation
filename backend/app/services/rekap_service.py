import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from sqlalchemy import func, or_

from app import db
from app.models.claim import Claim, ClaimProgram
from app.models.promo import Promo, PromoEntri
from app.models.realisasi import Realisasi, RealisasiBaris
from app.services.aging_service import get_promo_aging_summary_map
from app.utils.money import quantize_money


class RekapService:
    @staticmethod
    def get_rekap_program(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        promo_id: Optional[uuid.UUID] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
        # Normalisasi periode ke YYYY-MM
        if periode_from and len(periode_from) > 7:
            periode_from = periode_from[:7]
        if periode_to and len(periode_to) > 7:
            periode_to = periode_to[:7]

        # Query master promos for division
        promo_query = Promo.query.filter_by(division_id=division_id)

        if promo_id:
            promo_query = promo_query.filter_by(id=promo_id)

        if q:
            term = f"%{q.strip().lower()}%"
            promo_query = promo_query.filter(
                or_(
                    Promo.kode_promo.ilike(term),
                    Promo.nama_promo.ilike(term),
                )
            )

        total_promos = promo_query.count()
        promos = (
            promo_query.order_by(Promo.kode_promo.asc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )
        aging_map = get_promo_aging_summary_map(
            division_id=division_id,
            promo_ids=[p.id for p in promos],
            periode_from=periode_from,
            periode_to=periode_to,
        )

        results = []
        for p in promos:
            # 1. Agregasi Realisasi APPROVED
            realisasi_subq = (
                db.session.query(
                    func.coalesce(func.sum(Realisasi.porsi_principal), 0).label("porsi_p"),
                    func.coalesce(func.sum(Realisasi.porsi_distributor), 0).label("porsi_d"),
                    func.coalesce(func.sum(Realisasi.total_bruto), 0).label("total_r"),
                    func.bool_or(Realisasi.sumber == "LEGACY").label("is_legacy"),
                )
                .filter(
                    Realisasi.promo_id == p.id,
                    Realisasi.status == "APPROVED",
                )
            )
            if periode_from:
                realisasi_subq = realisasi_subq.filter(Realisasi.periode_month >= periode_from)
            if periode_to:
                realisasi_subq = realisasi_subq.filter(Realisasi.periode_month <= periode_to)

            r_data = realisasi_subq.first()
            porsi_p = Decimal(str(r_data.porsi_p)) if r_data else Decimal("0.00")
            porsi_d = Decimal(str(r_data.porsi_d)) if r_data else Decimal("0.00")
            total_r = Decimal(str(r_data.total_r)) if r_data else Decimal("0.00")
            is_legacy = bool(r_data.is_legacy) if r_data else False

            # Convert kwitansi-backed RealisasiBaris back to PromoEntri DPP basis for Rekap consistency
            baris_subq = (
                db.session.query(
                    RealisasiBaris.nilai_realisasi,
                    PromoEntri.nominal,
                    PromoEntri.dpp_amount,
                )
                .join(Realisasi, RealisasiBaris.realisasi_id == Realisasi.id)
                .join(PromoEntri, RealisasiBaris.promo_entri_id == PromoEntri.id)
                .filter(
                    RealisasiBaris.promo_id == p.id,
                    Realisasi.status == "APPROVED",
                    PromoEntri.dpp_amount.isnot(None),
                )
            )
            if periode_from:
                baris_subq = baris_subq.filter(Realisasi.periode_month >= periode_from)
            if periode_to:
                baris_subq = baris_subq.filter(Realisasi.periode_month <= periode_to)
            for b_val, e_nom, e_dpp in baris_subq.all():
                nom_dec = Decimal(str(e_nom or 0))
                dpp_dec = Decimal(str(e_dpp or 0))
                if nom_dec > Decimal("0") and dpp_dec != nom_dec:
                    val_dec = Decimal(str(b_val or 0))
                    diff = quantize_money(val_dec * dpp_dec / nom_dec) - quantize_money(val_dec)
                    total_r = max(Decimal("0.00"), quantize_money(total_r + diff))

            # 2. Agregasi Claim APPROVED (DPP basis)
            claim_subq = (
                db.session.query(
                    func.coalesce(
                        func.sum(func.coalesce(ClaimProgram.dpp, ClaimProgram.nominal)),
                        0,
                    ).label("total_claim"),
                    func.count(func.distinct(Claim.id)).label("claim_count"),
                )
                .join(Claim, ClaimProgram.claim_id == Claim.id)
                .filter(
                    ClaimProgram.promo_id == p.id,
                    Claim.status == "APPROVED",
                )
            )
            if periode_from:
                claim_subq = claim_subq.filter(func.to_char(Claim.tgl_claim, 'YYYY-MM') >= periode_from)
            if periode_to:
                claim_subq = claim_subq.filter(func.to_char(Claim.tgl_claim, 'YYYY-MM') <= periode_to)

            c_data = claim_subq.first()
            claim_total = Decimal(str(c_data.total_claim)) if c_data else Decimal("0.00")
            claim_count = int(c_data.claim_count) if c_data else (1 if claim_total > 0 else 0)

            selisih = claim_total - total_r
            selisih_realisasi_claim = total_r - claim_total
            budget_val = (
                float(p.budget_dpp)
                if p.budget_dpp is not None
                else (float(p.budget_gross) if p.budget_gross else 0.0)
            )

            aging_info = aging_map.get(
                p.id,
                {"cn_total": 0.0, "cn_terpakai": 0.0, "status_aging": "BELUM_CLAIM"},
            )

            results.append({
                "id": str(p.id),
                "promo_id": str(p.id),
                "kode_promo": p.kode_promo,
                "nama_promo": p.nama_promo,
                "jenis_promo": p.jenis_promo,
                "kategori": p.jenis_promo or "UMUM",
                "periode_month": periode_from or "-",
                "budget_dpp": budget_val,
                "budget_gross": float(p.budget_gross) if p.budget_gross else 0.0,
                "anggaran": budget_val,
                "realisasi_principal": float(porsi_p),
                "realisasi_distributor": float(porsi_d),
                "realisasi_total": float(total_r),
                "total_realisasi": float(total_r),
                "claim_total": float(claim_total),
                "total_claim": float(claim_total),
                "selisih_claim_realisasi": float(selisih),
                "selisih_realisasi_vs_claim": float(selisih_realisasi_claim),
                "selisih_anggaran_vs_claim": budget_val - float(claim_total),
                "status_reconciled": abs(float(selisih_realisasi_claim)) < 0.01,
                "claim_count": claim_count,
                "termasuk_saldo_awal": is_legacy,
                "cn_total": aging_info["cn_total"],
                "cn_terpakai": aging_info["cn_terpakai"],
                "status_aging": aging_info["status_aging"],
            })

        meta = {
            "total": total_promos,
            "page": page,
            "size": size,
            "total_pages": (total_promos + size - 1) // size if total_promos > 0 else 1,
        }

        summary = {
            "total_anggaran": sum(r["anggaran"] for r in results),
            "total_realisasi": sum(r["total_realisasi"] for r in results),
            "total_claim": sum(r["total_claim"] for r in results),
            "selisih_total": sum(r["selisih_realisasi_vs_claim"] for r in results),
            "program_count": total_promos,
        }

        return results, meta, summary

    @staticmethod
    def export_rekap_excel(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
    ) -> bytes:
        data, _, _ = RekapService.get_rekap_program(
            division_id=division_id,
            periode_from=periode_from,
            periode_to=periode_to,
            page=1,
            size=10000,
        )

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Rekap Program"

        headers = [
            "Kode Promo",
            "Nama Promo",
            "Jenis Promo",
            "Anggaran (DPP)",
            "Realisasi (DPP)",
            "Claim Principal (DPP)",
            "Selisih Realisasi vs Claim",
            "Status Rekonsiliasi",
        ]
        ws.append(headers)

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")

        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

        for r in data:
            ws.append([
                r["kode_promo"],
                r["nama_promo"],
                r["jenis_promo"],
                r["anggaran"],
                r["total_realisasi"],
                r["total_claim"],
                r["selisih_realisasi_vs_claim"],
                "SEIMBANG" if r["status_reconciled"] else "VARIANCE",
            ])

        for row_idx in range(2, len(data) + 2):
            for col_idx in [4, 5, 6, 7]:
                cell = ws.cell(row=row_idx, column=col_idx)
                cell.number_format = "#,##0.00"

        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = col[0].column_letter
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

        import io
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return out.getvalue()
