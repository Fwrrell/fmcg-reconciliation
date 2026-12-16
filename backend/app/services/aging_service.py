import calendar
import io
import uuid
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import exists, or_
from sqlalchemy.orm import joinedload

from app import db
from app.core.errors import ApiError
from app.models.claim import Claim, ClaimAlokasi, ClaimProgram
from app.models.cn import CnAlokasi, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn, CnUsageDo, CnUsageLink
from app.models.promo import Promo
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.user import Division
from app.services.cn_usage_service import _spent_by_cn_map
from app.services.setting_service import get_setting
from app.utils.money import calculate_dpp, quantize_money, total_claim

AGING_STATUS_ORDER = [
    "SELESAI",
    "SUDAH_CN_BELUM_DIPAKAI",
    "SUDAH_CLAIM_BELUM_CN",
    "BELUM_CLAIM",
]
ALLOWED_AGING_STATUSES = set(AGING_STATUS_ORDER)

AGING_STATUS_LABELS = {
    "SELESAI": "Selesai",
    "SUDAH_CN_BELUM_DIPAKAI": "Sudah CN, Belum Dipakai",
    "SUDAH_CLAIM_BELUM_CN": "Sudah Claim, Belum CN",
    "BELUM_CLAIM": "Belum Claim",
}

ANOMALY_DEFS = [
    ("PEMAKAIAN_TANPA_CLAIM", "Pemakaian tanpa claim"),
    ("CN_ALOKASI_LINTAS_DIVISI", "Alokasi CN lintas divisi"),
    ("CN_BELUM_DIPAKAI_TGL_SEBELUM_PEMAKAIAN", "CN belum dipakai sebelum periode pemakaian"),
    ("CN_TANPA_ALOKASI", "Credit Note tanpa alokasi"),
]

BUKU_BESAR_UNSOURCED_COLUMNS = [
    ("Pajak / Faktur", "No Faktur Pajak", "Sistem belum menyimpan nomor seri faktur pajak terpisah."),
    ("Pajak / Faktur", "Tanggal Faktur Pajak", "Sistem belum menyimpan tanggal penerbitan faktur pajak."),
    ("PEMBAYARAN CLAIM", "No Bukti Potong", "Nomor bukti potong PPh belum dicatat di modul Pembayaran Klaim (CN/TF)."),
    ("PEMBAYARAN CLAIM", "No Rekening / Giro", "Referensi rekening/giro bank tidak tersedia pada data CN."),
    ("AP", "Sisa Hutang AP", "Saldo sub-ledger AP ERP tidak disimpan di aplikasi ini."),
    ("AP", "No Jurnal AP", "Nomor posting jurnal AP ERP berada di luar sistem ini."),
    ("AP", "Tanggal Jatuh Tempo AP", "Tanggal jatuh tempo AP dari ERP belum tersedia."),
]


def _escape_excel_text(value: Any) -> Any:
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _normalize_period(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip()
    if len(cleaned) > 7:
        cleaned = cleaned[:7]
    if len(cleaned) != 7 or cleaned[4] != "-":
        raise ApiError("VALIDATION_ERROR", "Format periode harus YYYY-MM.", 422)
    try:
        year = int(cleaned[:4])
        month = int(cleaned[5:7])
        if month < 1 or month > 12 or year < 1900:
            raise ValueError("out of range")
    except ValueError:
        raise ApiError("VALIDATION_ERROR", "Format periode harus YYYY-MM.", 422)
    return cleaned


def _period_bounds(
    periode_from: Optional[str], periode_to: Optional[str]
) -> Tuple[Optional[date], Optional[date]]:
    start_date = None
    end_date = None
    if periode_from:
        y, m = int(periode_from[:4]), int(periode_from[5:7])
        start_date = date(y, m, 1)
    if periode_to:
        y, m = int(periode_to[:4]), int(periode_to[5:7])
        last_day = calendar.monthrange(y, m)[1]
        end_date = date(y, m, last_day)
    return start_date, end_date


def _in_period(period: str, p_from: Optional[str], p_to: Optional[str]) -> bool:
    if p_from and period < p_from:
        return False
    if p_to and period > p_to:
        return False
    return True


def _resolve_display_order(division_id: uuid.UUID) -> List[str]:
    raw = get_setting(division_id, "aging_prioritas")
    if isinstance(raw, list):
        valid = [s for s in raw if s in ALLOWED_AGING_STATUSES]
        seen = set(valid)
        for fallback in AGING_STATUS_ORDER:
            if fallback not in seen:
                valid.append(fallback)
        if valid:
            return valid
    return list(AGING_STATUS_ORDER)


def classify_aging_status(
    ada_pemakaian: bool, ada_cn: bool, ada_claim: bool
) -> str:
    if ada_pemakaian:
        return "SELESAI"
    if ada_cn:
        return "SUDAH_CN_BELUM_DIPAKAI"
    if ada_claim:
        return "SUDAH_CLAIM_BELUM_CN"
    return "BELUM_CLAIM"


def _split_amount_by_weights(
    total_amount: Decimal, weighted_items: List[Tuple[Any, Decimal]]
) -> List[Tuple[Any, Decimal]]:
    if not weighted_items:
        return []
    if len(weighted_items) == 1:
        return [(weighted_items[0][0], quantize_money(total_amount))]

    weight_sum = sum((w for _, w in weighted_items), Decimal("0.00"))
    if weight_sum == Decimal("0.00"):
        return []

    allocations: List[Tuple[Any, Decimal]] = []
    assigned = Decimal("0.00")
    for idx, (key, weight) in enumerate(weighted_items):
        if idx == len(weighted_items) - 1:
            part = quantize_money(total_amount - assigned)
        else:
            part = quantize_money(total_amount * weight / weight_sum)
            assigned = quantize_money(assigned + part)
        allocations.append((key, part))
    return allocations


def _new_bucket() -> Dict[str, Any]:
    return {
        "realisasi_total": Decimal("0.00"),
        "claim_total": Decimal("0.00"),
        "cn_total": Decimal("0.00"),
        "cn_terpakai": Decimal("0.00"),
        "has_realisasi": False,
        "has_claim": False,
        "has_cn": False,
        "has_pemakaian": False,
        "realisasi_docs": [],
        "claim_docs": [],
        "cn_docs": [],
        "usage_docs": [],
    }


def _collect_pair_buckets(
    division_id: uuid.UUID,
    periode_from: Optional[str],
    periode_to: Optional[str],
    promo_filter_ids: Optional[set[uuid.UUID]],
) -> Dict[Tuple[uuid.UUID, str], Dict[str, Any]]:
    buckets: Dict[Tuple[uuid.UUID, str], Dict[str, Any]] = defaultdict(_new_bucket)
    start_date, end_date = _period_bounds(periode_from, periode_to)

    # 1. Realisasi APPROVED
    r_query = (
        Realisasi.query.options(joinedload(Realisasi.programs))
        .filter(Realisasi.division_id == division_id, Realisasi.status == "APPROVED")
    )
    if periode_from:
        r_query = r_query.filter(Realisasi.periode_month >= periode_from)
    if periode_to:
        r_query = r_query.filter(Realisasi.periode_month <= periode_to)

    for r in r_query.all():
        periode = r.periode_month
        if r.programs:
            for rp in r.programs:
                if promo_filter_ids is not None and rp.promo_id not in promo_filter_ids:
                    continue
                amt = quantize_money(rp.nominal)
                b = buckets[(rp.promo_id, periode)]
                b["has_realisasi"] = True
                b["realisasi_total"] = quantize_money(b["realisasi_total"] + amt)
                b["realisasi_docs"].append((r, amt))
        else:
            if promo_filter_ids is not None and r.promo_id not in promo_filter_ids:
                continue
            amt = quantize_money(r.total_bruto)
            b = buckets[(r.promo_id, periode)]
            b["has_realisasi"] = True
            b["realisasi_total"] = quantize_money(b["realisasi_total"] + amt)
            b["realisasi_docs"].append((r, amt))

    # 2. Claim APPROVED
    c_query = (
        Claim.query.options(joinedload(Claim.programs))
        .filter(Claim.division_id == division_id, Claim.status == "APPROVED")
    )
    if start_date:
        c_query = c_query.filter(Claim.tgl_claim >= start_date)
    if end_date:
        c_query = c_query.filter(Claim.tgl_claim <= end_date)

    for c in c_query.all():
        periode = c.tgl_claim.strftime("%Y-%m")
        for cp in c.programs:
            if promo_filter_ids is not None and cp.promo_id not in promo_filter_ids:
                continue
            amt = quantize_money(cp.nominal)
            b = buckets[(cp.promo_id, periode)]
            b["has_claim"] = True
            b["claim_total"] = quantize_money(b["claim_total"] + amt)
            b["claim_docs"].append((c, amt))

    # 3. CreditNote APPROVED + same-division CnAlokasi
    cn_query = (
        CreditNote.query.options(
            joinedload(CreditNote.alokasi)
            .joinedload(CnAlokasi.claim)
            .joinedload(Claim.programs)
        )
        .filter(CreditNote.division_id == division_id, CreditNote.status == "APPROVED")
    )
    if start_date:
        cn_query = cn_query.filter(CreditNote.tgl_cn >= start_date)
    if end_date:
        cn_query = cn_query.filter(CreditNote.tgl_cn <= end_date)

    for cn in cn_query.all():
        try:
            if not cn.alokasi:
                continue
            periode = cn.tgl_cn.strftime("%Y-%m")
            for al in cn.alokasi:
                if al.division_id != division_id or not al.claim:
                    continue
                if al.claim.division_id != division_id:
                    continue
                if not al.claim.programs:
                    continue
                weights = [(cp.promo_id, quantize_money(cp.nominal)) for cp in al.claim.programs]
                for p_id, part_amt in _split_amount_by_weights(quantize_money(al.nominal), weights):
                    if promo_filter_ids is not None and p_id not in promo_filter_ids:
                        continue
                    b = buckets[(p_id, periode)]
                    b["has_cn"] = True
                    b["cn_total"] = quantize_money(b["cn_total"] + part_amt)
                    b["cn_docs"].append((cn, part_amt))
        except Exception:
            continue

    # 4. CnUsage APPROVED consumed against CNs allocated to same-division claims
    u_query = (
        CnUsage.query.options(
            joinedload(CnUsage.pemakaian_cn)
            .joinedload(CnUsageCn.credit_note)
            .joinedload(CreditNote.alokasi)
            .joinedload(CnAlokasi.claim)
            .joinedload(Claim.programs)
        )
        .filter(CnUsage.division_id == division_id, CnUsage.status == "APPROVED")
    )
    if start_date:
        u_query = u_query.filter(CnUsage.tgl_bayar >= start_date)
    if end_date:
        u_query = u_query.filter(CnUsage.tgl_bayar <= end_date)

    for usage in u_query.all():
        periode = usage.tgl_bayar.strftime("%Y-%m")
        sign = Decimal("-1") if usage.koreksi_dari_id is not None else Decimal("1")
        for ucn in usage.pemakaian_cn:
            try:
                cn = ucn.credit_note
                if not cn or cn.division_id != division_id or not cn.alokasi:
                    continue
                valid_alokasi = [
                    al
                    for al in cn.alokasi
                    if al.division_id == division_id
                    and al.claim is not None
                    and al.claim.division_id == division_id
                    and al.claim.programs
                ]
                if not valid_alokasi:
                    continue
                signed_nominal = quantize_money(ucn.nominal * sign)
                al_weights = [(al, quantize_money(al.nominal)) for al in valid_alokasi]
                for al, al_part in _split_amount_by_weights(signed_nominal, al_weights):
                    prog_weights = [
                        (cp.promo_id, quantize_money(cp.nominal))
                        for cp in al.claim.programs
                    ]
                    for p_id, part_amt in _split_amount_by_weights(al_part, prog_weights):
                        if promo_filter_ids is not None and p_id not in promo_filter_ids:
                            continue
                        b = buckets[(p_id, periode)]
                        b["cn_terpakai"] = quantize_money(b["cn_terpakai"] + part_amt)
                        b["usage_docs"].append((usage, part_amt))
                        if b["cn_terpakai"] > Decimal("0.00"):
                            b["has_pemakaian"] = True
            except Exception:
                continue

    return buckets


def _compute_anomalies(
    division_id: uuid.UUID,
    periode_from: Optional[str],
    periode_to: Optional[str],
) -> List[Dict[str, Any]]:
    start_date, end_date = _period_bounds(periode_from, periode_to)

    # 1. Approved cn_usage whose CN is not allocated to any claim
    a1_usage_ids: set[uuid.UUID] = set()
    a1_nilai = Decimal("0.00")
    u_query = (
        CnUsage.query.options(joinedload(CnUsage.pemakaian_cn))
        .filter(CnUsage.division_id == division_id, CnUsage.status == "APPROVED")
    )
    if start_date:
        u_query = u_query.filter(CnUsage.tgl_bayar >= start_date)
    if end_date:
        u_query = u_query.filter(CnUsage.tgl_bayar <= end_date)

    usages = u_query.all()
    cn_ids_used = {
        ucn.credit_note_id
        for u in usages
        for ucn in u.pemakaian_cn
    }
    allocated_cn_ids: set[uuid.UUID] = set()
    if cn_ids_used:
        allocated_cn_ids = {
            row[0]
            for row in db.session.query(CnAlokasi.credit_note_id)
            .filter(CnAlokasi.credit_note_id.in_(cn_ids_used))
            .distinct()
            .all()
        }

    for u in usages:
        sign = Decimal("-1") if u.koreksi_dari_id is not None else Decimal("1")
        if not u.pemakaian_cn:
            a1_usage_ids.add(u.id)
            a1_nilai = quantize_money(a1_nilai + abs(quantize_money(u.total)))
            continue
        for ucn in u.pemakaian_cn:
            if ucn.credit_note_id not in allocated_cn_ids:
                a1_usage_ids.add(u.id)
                a1_nilai = quantize_money(a1_nilai + quantize_money(ucn.nominal * sign))

    # 2. cn_alokasi pointing at a claim in another division
    a2_query = (
        db.session.query(CnAlokasi)
        .join(CreditNote, CnAlokasi.credit_note_id == CreditNote.id)
        .join(Claim, CnAlokasi.claim_id == Claim.id)
        .filter(
            or_(
                CnAlokasi.division_id == division_id,
                CreditNote.division_id == division_id,
            ),
            Claim.division_id != division_id,
        )
    )
    if start_date:
        a2_query = a2_query.filter(CreditNote.tgl_cn >= start_date)
    if end_date:
        a2_query = a2_query.filter(CreditNote.tgl_cn <= end_date)
    a2_rows = a2_query.all()
    a2_count = len(a2_rows)
    a2_nilai = quantize_money(sum((al.nominal for al in a2_rows), Decimal("0.00")))

    # 3. CN still BELUM_DIPAKAI whose tgl_cn falls before the usage period
    all_div_cns = CreditNote.query.filter(
        CreditNote.division_id == division_id,
        CreditNote.status != "REJECTED",
    ).all()
    spent_map = _spent_by_cn_map([cn.id for cn in all_div_cns])
    belum_dipakai_cns = {
        cn.id: cn
        for cn in all_div_cns
        if quantize_money(spent_map.get(cn.id, Decimal("0.00"))) == Decimal("0.00")
    }

    a3_cn_ids: set[uuid.UUID] = set()
    if belum_dipakai_cns:
        target_ids = list(belum_dipakai_cns.keys())
        ucn_pairs = (
            db.session.query(CnUsageCn.credit_note_id, CnUsage.tgl_bayar)
            .join(CnUsage, CnUsageCn.cn_usage_id == CnUsage.id)
            .filter(
                CnUsageCn.credit_note_id.in_(target_ids),
                CnUsage.division_id == division_id,
                CnUsage.status != "REJECTED",
            )
            .all()
        )
        link_pairs = (
            db.session.query(CnUsageLink.credit_note_id, CnUsage.tgl_bayar)
            .join(CnUsageDo, CnUsageLink.cn_usage_do_id == CnUsageDo.id)
            .join(CnUsage, CnUsageDo.cn_usage_id == CnUsage.id)
            .filter(
                CnUsageLink.credit_note_id.in_(target_ids),
                CnUsage.division_id == division_id,
                CnUsage.status != "REJECTED",
            )
            .all()
        )
        for cn_id, tgl_bayar in [*ucn_pairs, *link_pairs]:
            cn = belum_dipakai_cns.get(cn_id)
            if not cn or not cn.tgl_cn or not tgl_bayar:
                continue
            cn_period = cn.tgl_cn.strftime("%Y-%m")
            usage_period = tgl_bayar.strftime("%Y-%m")
            if cn_period < usage_period:
                if _in_period(cn_period, periode_from, periode_to) or _in_period(
                    usage_period, periode_from, periode_to
                ):
                    a3_cn_ids.add(cn_id)

    a3_nilai = quantize_money(
        sum((belum_dipakai_cns[cid].total_cn for cid in a3_cn_ids), Decimal("0.00"))
    )

    # 4. credit_note with no allocation at all
    a4_query = CreditNote.query.filter(
        CreditNote.division_id == division_id,
        CreditNote.status != "REJECTED",
        ~exists().where(CnAlokasi.credit_note_id == CreditNote.id),
    )
    if start_date:
        a4_query = a4_query.filter(CreditNote.tgl_cn >= start_date)
    if end_date:
        a4_query = a4_query.filter(CreditNote.tgl_cn <= end_date)
    a4_rows = a4_query.all()
    a4_count = len(a4_rows)
    a4_nilai = quantize_money(sum((cn.total_cn for cn in a4_rows), Decimal("0.00")))

    counts_values = {
        "PEMAKAIAN_TANPA_CLAIM": (len(a1_usage_ids), a1_nilai),
        "CN_ALOKASI_LINTAS_DIVISI": (a2_count, a2_nilai),
        "CN_BELUM_DIPAKAI_TGL_SEBELUM_PEMAKAIAN": (len(a3_cn_ids), a3_nilai),
        "CN_TANPA_ALOKASI": (a4_count, a4_nilai),
    }

    return [
        {
            "kode": kode,
            "label": label,
            "jumlah": counts_values[kode][0],
            "nilai": float(counts_values[kode][1]),
        }
        for kode, label in ANOMALY_DEFS
    ]


def _resolve_bucket_value_and_source(
    bucket: Dict[str, Any]
) -> Tuple[Decimal, str, List[Tuple[Any, Decimal]]]:
    if bucket["has_realisasi"]:
        return bucket["realisasi_total"], "realisasi", bucket["realisasi_docs"]
    if bucket["has_claim"]:
        return bucket["claim_total"], "claim", bucket["claim_docs"]
    if bucket["has_cn"]:
        return bucket["cn_total"], "credit_note", bucket["cn_docs"]
    if bucket["usage_docs"]:
        return bucket["cn_terpakai"], "cn_usage", bucket["usage_docs"]
    return Decimal("0.00"), "realisasi", []


def _pair_status(bucket: Dict[str, Any]) -> str:
    return classify_aging_status(
        ada_pemakaian=bucket["has_pemakaian"],
        ada_cn=bucket["has_cn"],
        ada_claim=bucket["has_claim"],
    )


def get_promo_aging_summary_map(
    division_id: uuid.UUID,
    promo_ids: List[uuid.UUID],
    periode_from: Optional[str] = None,
    periode_to: Optional[str] = None,
) -> Dict[uuid.UUID, Dict[str, Any]]:
    if not promo_ids:
        return {}
    norm_from = _normalize_period(periode_from)
    norm_to = _normalize_period(periode_to)
    buckets = _collect_pair_buckets(division_id, norm_from, norm_to, set(promo_ids))

    per_promo: Dict[uuid.UUID, Dict[str, Any]] = {
        pid: {
            "cn_total": Decimal("0.00"),
            "cn_terpakai": Decimal("0.00"),
            "has_pemakaian": False,
            "has_cn": False,
            "has_claim": False,
        }
        for pid in promo_ids
    }
    for (p_id, _periode), bucket in buckets.items():
        if p_id not in per_promo:
            continue
        entry = per_promo[p_id]
        entry["cn_total"] = quantize_money(entry["cn_total"] + bucket["cn_total"])
        entry["cn_terpakai"] = quantize_money(entry["cn_terpakai"] + bucket["cn_terpakai"])
        entry["has_pemakaian"] = entry["has_pemakaian"] or bucket["has_pemakaian"]
        entry["has_cn"] = entry["has_cn"] or bucket["has_cn"]
        entry["has_claim"] = entry["has_claim"] or bucket["has_claim"]

    return {
        pid: {
            "cn_total": float(info["cn_total"]),
            "cn_terpakai": float(info["cn_terpakai"]),
            "status_aging": classify_aging_status(
                ada_pemakaian=info["has_pemakaian"],
                ada_cn=info["has_cn"],
                ada_claim=info["has_claim"],
            ),
        }
        for pid, info in per_promo.items()
    }


def _load_promos_map(
    division_id: uuid.UUID,
    promo_id: Optional[uuid.UUID] = None,
    q: Optional[str] = None,
) -> Dict[uuid.UUID, Promo]:
    query = Promo.query.filter_by(division_id=division_id)
    if promo_id:
        query = query.filter_by(id=promo_id)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(Promo.kode_promo.ilike(term), Promo.nama_promo.ilike(term))
        )
    return {p.id: p for p in query.all()}


def _build_pair_records(
    division_id: uuid.UUID,
    periode_from: Optional[str] = None,
    periode_to: Optional[str] = None,
    promo_id: Optional[uuid.UUID] = None,
    q: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], Dict[uuid.UUID, Promo]]:
    promos_map = _load_promos_map(division_id, promo_id=promo_id, q=q)
    filter_ids = set(promos_map.keys()) if (promo_id or (q and q.strip())) else None
    buckets = _collect_pair_buckets(division_id, periode_from, periode_to, filter_ids)

    records: List[Dict[str, Any]] = []
    for (p_id, periode), bucket in buckets.items():
        promo = promos_map.get(p_id)
        if not promo:
            continue
        status_aging = _pair_status(bucket)
        nilai_tertahan, value_source, source_docs = _resolve_bucket_value_and_source(bucket)
        records.append(
            {
                "promo": promo,
                "promo_id": p_id,
                "periode": periode,
                "status_aging": status_aging,
                "nilai_tertahan": nilai_tertahan,
                "realisasi_total": bucket["realisasi_total"],
                "claim_total": bucket["claim_total"],
                "cn_total": bucket["cn_total"],
                "cn_terpakai": bucket["cn_terpakai"],
                "value_source": value_source,
                "source_docs": source_docs,
            }
        )

    records.sort(key=lambda item: (item["periode"], item["promo"].kode_promo), reverse=False)
    records.sort(key=lambda item: item["periode"], reverse=True)
    return records, promos_map


def _make_cell(ws, value: Any, *, bold: bool = False, font_color: str = "000000", fill_color: Optional[str] = None, num_format: Optional[str] = None, center: bool = False) -> WriteOnlyCell:
    cell = WriteOnlyCell(ws, value=value)
    if bold or font_color != "000000":
        cell.font = Font(bold=bold, color=font_color)
    if fill_color:
        cell.fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type="solid")
    if num_format:
        cell.number_format = num_format
    if center:
        cell.alignment = Alignment(horizontal="center", vertical="center")
    return cell


class AgingService:
    @staticmethod
    def get_aging(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        promo_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        q: Optional[str] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
        norm_from = _normalize_period(periode_from)
        norm_to = _normalize_period(periode_to)
        if status and status not in ALLOWED_AGING_STATUSES:
            raise ApiError(
                "AGING_STATUS_TIDAK_DIKENAL",
                f"Status aging '{status}' tidak dikenal.",
                422,
            )

        records, _ = _build_pair_records(
            division_id=division_id,
            periode_from=norm_from,
            periode_to=norm_to,
            promo_id=promo_id,
            q=q,
        )

        status_totals: Dict[str, Dict[str, Any]] = {
            code: {"jumlah": 0, "nilai": Decimal("0.00")}
            for code in AGING_STATUS_ORDER
        }
        total_nilai = Decimal("0.00")
        for rec in records:
            st = rec["status_aging"]
            status_totals[st]["jumlah"] += 1
            status_totals[st]["nilai"] = quantize_money(
                status_totals[st]["nilai"] + rec["nilai_tertahan"]
            )
            total_nilai = quantize_money(total_nilai + rec["nilai_tertahan"])

        filtered = [rec for rec in records if not status or rec["status_aging"] == status]
        total = len(filtered)
        offset = (page - 1) * size
        page_items = filtered[offset : offset + size]

        rows = [
            {
                "promo_id": str(rec["promo_id"]),
                "kode_promo": rec["promo"].kode_promo,
                "nama_promo": rec["promo"].nama_promo,
                "periode": rec["periode"],
                "nilai_tertahan": float(rec["nilai_tertahan"]),
                "status_aging": rec["status_aging"],
                "realisasi_total": float(rec["realisasi_total"]),
                "claim_total": float(rec["claim_total"]),
                "cn_total": float(rec["cn_total"]),
                "cn_terpakai": float(rec["cn_terpakai"]),
            }
            for rec in page_items
        ]

        display_order = _resolve_display_order(division_id)
        anomalies = _compute_anomalies(division_id, norm_from, norm_to)

        summary: Dict[str, Any] = {
            code: {
                "jumlah": status_totals[code]["jumlah"],
                "nilai": float(status_totals[code]["nilai"]),
            }
            for code in AGING_STATUS_ORDER
        }
        summary["status_order"] = display_order
        summary["statuses"] = [
            {
                "status": code,
                "label": AGING_STATUS_LABELS[code],
                "jumlah": status_totals[code]["jumlah"],
                "nilai": float(status_totals[code]["nilai"]),
            }
            for code in display_order
        ]
        summary["total_nilai_tertahan"] = float(total_nilai)
        summary["anomali_count"] = sum(a["jumlah"] for a in anomalies)
        summary["anomali"] = anomalies

        meta = {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": (total + size - 1) // size if total > 0 else 1,
        }
        return rows, meta, summary

    @staticmethod
    def get_aging_detail(
        division_id: uuid.UUID,
        status: Optional[str] = None,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        promo_id: Optional[uuid.UUID] = None,
        page: int = 1,
        size: int = 25,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any]]:
        norm_from = _normalize_period(periode_from)
        norm_to = _normalize_period(periode_to)
        if status and status not in ALLOWED_AGING_STATUSES:
            raise ApiError(
                "AGING_STATUS_TIDAK_DIKENAL",
                f"Status aging '{status}' tidak dikenal.",
                422,
            )

        records, _ = _build_pair_records(
            division_id=division_id,
            periode_from=norm_from,
            periode_to=norm_to,
            promo_id=promo_id,
        )

        detail_items: List[Dict[str, Any]] = []
        total_amount = Decimal("0.00")

        for rec in records:
            if status and rec["status_aging"] != status:
                continue
            source = rec["value_source"]
            promo = rec["promo"]
            periode = rec["periode"]

            # Group multiple splits of the same document within the same (promo, periode)
            doc_grouped: Dict[uuid.UUID, Tuple[Any, Decimal]] = {}
            for doc, amt in rec["source_docs"]:
                if doc.id in doc_grouped:
                    prev_doc, prev_amt = doc_grouped[doc.id]
                    doc_grouped[doc.id] = (prev_doc, quantize_money(prev_amt + amt))
                else:
                    doc_grouped[doc.id] = (doc, quantize_money(amt))

            for doc, amt in doc_grouped.values():
                total_amount = quantize_money(total_amount + amt)
                if source == "realisasi":
                    identifier = f"{promo.kode_promo} ({doc.periode_month})"
                    doc_date = doc.tgl_input.isoformat() if doc.tgl_input else None
                elif source == "claim":
                    identifier = doc.no_claim
                    doc_date = doc.tgl_claim.isoformat() if doc.tgl_claim else None
                elif source == "credit_note":
                    identifier = doc.no_cn
                    doc_date = doc.tgl_cn.isoformat() if doc.tgl_cn else None
                else:
                    identifier = doc.no_usage
                    doc_date = doc.tgl_bayar.isoformat() if doc.tgl_bayar else None

                detail_items.append(
                    {
                        "id": str(doc.id),
                        "kind": source,
                        "source": source,
                        "identifier": identifier,
                        "date": doc_date,
                        "periode": periode,
                        "promo_id": str(promo.id),
                        "kode_promo": promo.kode_promo,
                        "nama_promo": promo.nama_promo,
                        "amount": float(amt),
                        "status_dokumen": doc.status,
                        "ref": {"id": str(doc.id), "kind": source},
                    }
                )

        total = len(detail_items)
        offset = (page - 1) * size
        paged = detail_items[offset : offset + size]
        meta = {
            "total": total,
            "page": page,
            "size": size,
            "total_pages": (total + size - 1) // size if total > 0 else 1,
        }
        summary = {
            "total_amount": float(total_amount),
            "count": total,
        }
        return paged, meta, summary

    @staticmethod
    def get_selisih_definisi(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        norm_from = _normalize_period(periode_from)
        norm_to = _normalize_period(periode_to)

        r_query = (
            Realisasi.query.options(joinedload(Realisasi.programs), joinedload(Realisasi.promo))
            .filter(
                Realisasi.division_id == division_id,
                Realisasi.status == "APPROVED",
                Realisasi.sumber == "LEGACY",
            )
        )
        if norm_from:
            r_query = r_query.filter(Realisasi.periode_month >= norm_from)
        if norm_to:
            r_query = r_query.filter(Realisasi.periode_month <= norm_to)

        legacy_rows = r_query.all()
        if not legacy_rows:
            return []

        promos_map = _load_promos_map(division_id)
        grouped: Dict[Tuple[uuid.UUID, str], Dict[str, Decimal]] = defaultdict(
            lambda: {
                "kwitansi": Decimal("0.00"),
                "dpp": Decimal("0.00"),
                "ppn": Decimal("0.00"),
                "pph": Decimal("0.00"),
            }
        )

        for r in legacy_rows:
            r_bruto = quantize_money(r.total_bruto)
            r_dpp = (
                quantize_money(r.dpp)
                if r.dpp is not None
                else calculate_dpp(r_bruto, r.is_ppn_included, r.ppn_rate)
            )
            if r.ppn_amount is not None:
                r_ppn = quantize_money(r.ppn_amount)
            elif r.is_ppn_included:
                r_ppn = quantize_money(r_bruto - r_dpp)
            else:
                r_ppn = quantize_money(r_dpp * quantize_money(r.ppn_rate) / Decimal("100"))

            if r.pph_amount is not None:
                r_pph = quantize_money(r.pph_amount)
            else:
                rate_pph = quantize_money(r.pph_rate) if r.pph_rate is not None else Decimal("0.00")
                r_pph = quantize_money(r_dpp * rate_pph / Decimal("100"))

            if r.programs:
                weights = [(rp.promo_id, quantize_money(rp.nominal)) for rp in r.programs]
            else:
                weights = [(r.promo_id, r_bruto if r_bruto != Decimal("0.00") else Decimal("1.00"))]

            kw_parts = dict(_split_amount_by_weights(r_bruto, weights))
            dpp_parts = dict(_split_amount_by_weights(r_dpp, weights))
            ppn_parts = dict(_split_amount_by_weights(r_ppn, weights))
            pph_parts = dict(_split_amount_by_weights(r_pph, weights))

            for p_id, _ in weights:
                agg = grouped[(p_id, r.periode_month)]
                agg["kwitansi"] = quantize_money(agg["kwitansi"] + kw_parts.get(p_id, Decimal("0.00")))
                agg["dpp"] = quantize_money(agg["dpp"] + dpp_parts.get(p_id, Decimal("0.00")))
                agg["ppn"] = quantize_money(agg["ppn"] + ppn_parts.get(p_id, Decimal("0.00")))
                agg["pph"] = quantize_money(agg["pph"] + pph_parts.get(p_id, Decimal("0.00")))

        results: List[Dict[str, Any]] = []
        for (p_id, periode), agg in sorted(
            grouped.items(), key=lambda item: (item[0][1], str(item[0][0]))
        ):
            promo = promos_map.get(p_id)
            if not promo:
                continue
            hasil_sistem = total_claim(agg["dpp"], agg["ppn"], agg["pph"])
            hasil_lama = quantize_money((agg["kwitansi"] + agg["ppn"]) - agg["pph"])
            selisih = quantize_money(hasil_lama - hasil_sistem)
            if abs(selisih) < Decimal("0.01"):
                continue
            results.append(
                {
                    "promo_id": str(p_id),
                    "kode_promo": promo.kode_promo,
                    "nama_promo": promo.nama_promo,
                    "periode": periode,
                    "kwitansi_total": float(agg["kwitansi"]),
                    "dpp": float(agg["dpp"]),
                    "ppn": float(agg["ppn"]),
                    "pph": float(agg["pph"]),
                    "hasil_sistem": float(hasil_sistem),
                    "hasil_ledger_lama": float(hasil_lama),
                    "selisih": float(selisih),
                    "penjelasan": (
                        "Ledger lama memakai (kwitansi + PPN) - PPh sehingga PPN terhitung ganda saat kwitansi sudah termasuk PPN."
                    ),
                }
            )
        return results

    @staticmethod
    def export_aging_excel(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
        promo_id: Optional[uuid.UUID] = None,
        status: Optional[str] = None,
        q: Optional[str] = None,
    ) -> bytes:
        norm_from = _normalize_period(periode_from)
        norm_to = _normalize_period(periode_to)
        if status and status not in ALLOWED_AGING_STATUSES:
            raise ApiError(
                "AGING_STATUS_TIDAK_DIKENAL",
                f"Status aging '{status}' tidak dikenal.",
                422,
            )

        records, _ = _build_pair_records(
            division_id=division_id,
            periode_from=norm_from,
            periode_to=norm_to,
            promo_id=promo_id,
            q=q,
        )
        anomalies = _compute_anomalies(division_id, norm_from, norm_to)

        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet(title="Rekap Aging")

        headers = [
            "Kode Promo",
            "Nama Promo",
            "Periode",
            "Status Aging",
            "Nilai Tertahan",
            "Realisasi Approved",
            "Claim Approved",
            "CN Approved",
            "CN Terpakai",
        ]
        ws.append(
            [
                _make_cell(ws, h, bold=True, font_color="FFFFFF", fill_color="1E3A8A", center=True)
                for h in headers
            ]
        )

        for rec in records:
            if status and rec["status_aging"] != status:
                continue
            ws.append(
                [
                    _escape_excel_text(rec["promo"].kode_promo),
                    _escape_excel_text(rec["promo"].nama_promo),
                    _escape_excel_text(rec["periode"]),
                    _escape_excel_text(AGING_STATUS_LABELS.get(rec["status_aging"], rec["status_aging"])),
                    _make_cell(ws, float(rec["nilai_tertahan"]), num_format="#,##0.00"),
                    _make_cell(ws, float(rec["realisasi_total"]), num_format="#,##0.00"),
                    _make_cell(ws, float(rec["claim_total"]), num_format="#,##0.00"),
                    _make_cell(ws, float(rec["cn_total"]), num_format="#,##0.00"),
                    _make_cell(ws, float(rec["cn_terpakai"]), num_format="#,##0.00"),
                ]
            )

        ws.append([])
        ws.append([_make_cell(ws, "Anomali (Terpisah dari Total Status)", bold=True)])
        ws.append(
            [
                _make_cell(ws, h, bold=True, fill_color="FEF3C7")
                for h in ["Kode Anomali", "Keterangan", "Jumlah", "Nilai"]
            ]
        )
        for anom in anomalies:
            ws.append(
                [
                    _escape_excel_text(anom["kode"]),
                    _escape_excel_text(anom["label"]),
                    anom["jumlah"],
                    _make_cell(ws, float(anom["nilai"]), num_format="#,##0.00"),
                ]
            )

        ws_def = wb.create_sheet(title="Definisi")
        ws_def.append(
            [
                _make_cell(ws_def, h, bold=True, font_color="FFFFFF", fill_color="1E3A8A")
                for h in ["Aspek", "Kode / Rumus", "Penjelasan"]
            ]
        )
        definitions = [
            ("Status Aging (Urutan Tetap 1)", "SELESAI", "Terdapat minimal 1 dokumen cn_usage berstatus APPROVED yang memakai CN milik klaim promo dan periode ini."),
            ("Status Aging (Urutan Tetap 2)", "SUDAH_CN_BELUM_DIPAKAI", "Terdapat minimal 1 alokasi CN berstatus APPROVED pada klaim promo dan periode ini, namun belum ada pemakaian APPROVED."),
            ("Status Aging (Urutan Tetap 3)", "SUDAH_CLAIM_BELUM_CN", "Terdapat minimal 1 klaim berstatus APPROVED untuk promo dan periode ini, namun belum ada CN APPROVED."),
            ("Status Aging (Urutan Tetap 4)", "BELUM_CLAIM", "Belum ada klaim, CN, maupun pemakaian CN berstatus APPROVED untuk promo dan periode ini."),
            ("Nilai Tertahan", "Realisasi -> Claim -> CN", "Diambil dari realisasi APPROVED pada (promo, periode); bila tidak ada realisasi maka memakai nilai claim atau CN yang tersedia."),
            ("Penentuan Periode", "YYYY-MM", "Realisasi memakai periode_month; Claim memakai tgl_claim; Credit Note memakai tgl_cn; Pemakaian CN memakai tgl_bayar."),
            ("Selisih Definisi (Sistem)", "total_claim = dpp + ppn - pph", "Rumus resmi sistem atas transaksi promo."),
            ("Selisih Definisi (Ledger Lama)", "(kwitansi + ppn) - pph", "Rumus ledger lama; menghasilkan selisih sebesar PPN ketika kwitansi sudah termasuk PPN."),
        ]
        for aspect, code, desc in definitions:
            ws_def.append(
                [
                    _escape_excel_text(aspect),
                    _escape_excel_text(code),
                    _escape_excel_text(desc),
                ]
            )

        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return out.getvalue()

    @staticmethod
    def export_buku_besar_excel(
        division_id: uuid.UUID,
        periode_from: Optional[str] = None,
        periode_to: Optional[str] = None,
    ) -> bytes:
        norm_from = _normalize_period(periode_from)
        norm_to = _normalize_period(periode_to)

        division = db.session.get(Division, division_id)
        div_label = division.label if division else str(division_id)

        records, _ = _build_pair_records(
            division_id=division_id,
            periode_from=norm_from,
            periode_to=norm_to,
        )
        pair_lookup = {
            (rec["promo_id"], rec["periode"]): (rec["status_aging"], rec["nilai_tertahan"])
            for rec in records
        }

        wb = openpyxl.Workbook(write_only=True)
        ws = wb.create_sheet(title="Buku Besar")

        block_headers = [
            "IDENTITAS / ENTRI", "", "", "", "", "", "", "", "", "",
            "PAJAK / FAKTUR", "", "", "", "", "", "", "",
            "CLAIM", "", "", "", "", "", "", "",
            "PEMBAYARAN CLAIM", "", "", "", "", "", "", "",
            "AP", "", "", "", "",
        ]
        ws.append(
            [
                _make_cell(ws, b, bold=True, font_color="FFFFFF", fill_color="0F172A", center=True)
                for b in block_headers
            ]
        )

        col_headers = [
            # Identitas / Entri (10)
            "Divisi", "Periode", "Tanggal Input", "Kode Promo", "Nama Promo",
            "Jenis Promo", "Kategori Realisasi", "Sumber", "Outlet", "Salesman",
            # Pajak / Faktur (8)
            "No Invoice / Dokumen", "Tanggal Invoice", "Nominal Kwitansi", "DPP",
            "PPN", "PPh", "No Faktur Pajak", "Tanggal Faktur Pajak",
            # CLAIM (8)
            "No Claim", "Tanggal Claim", "Total Claim", "Status Claim",
            "Status Principal", "Nominal Disetujui Principal",
            "Tanggal Pengajuan Principal", "No Surat Tolakan",
            # PEMBAYARAN CLAIM (8)
            "No CN", "Tanggal CN", "Nominal CN", "No Pemakaian CN",
            "Tanggal Pemakaian", "Nominal Pemakaian",
            "No Bukti Potong", "No Rekening / Giro",
            # AP (5)
            "Status Aging", "Nilai Tertahan", "Sisa Hutang AP",
            "No Jurnal AP", "Tanggal Jatuh Tempo AP",
        ]
        ws.append(
            [
                _make_cell(ws, h, bold=True, font_color="FFFFFF", fill_color="1E3A8A", center=True)
                for h in col_headers
            ]
        )

        # Stream realisasi IDs first, then fetch chunks of 500 to bound memory
        id_query = db.session.query(Realisasi.id).filter(
            Realisasi.division_id == division_id,
            Realisasi.status == "APPROVED",
        )
        if norm_from:
            id_query = id_query.filter(Realisasi.periode_month >= norm_from)
        if norm_to:
            id_query = id_query.filter(Realisasi.periode_month <= norm_to)
        id_query = id_query.order_by(Realisasi.periode_month.asc(), Realisasi.created_at.asc())

        chunk_size = 500
        for row_ids in _iter_chunks((row[0] for row in id_query.yield_per(chunk_size)), chunk_size):
            realisasi_chunk = (
                Realisasi.query.options(
                    joinedload(Realisasi.promo),
                    joinedload(Realisasi.programs).joinedload(RealisasiProgram.promo),
                )
                .filter(Realisasi.id.in_(row_ids))
                .order_by(Realisasi.periode_month.asc(), Realisasi.created_at.asc())
                .all()
            )
            baris_by_realisasi: Dict[uuid.UUID, List[RealisasiBaris]] = defaultdict(list)
            for b in (
                RealisasiBaris.query.filter(RealisasiBaris.realisasi_id.in_(row_ids))
                .order_by(RealisasiBaris.created_at.asc())
                .all()
            ):
                baris_by_realisasi[b.realisasi_id].append(b)

            baris_ids = [b.id for b_list in baris_by_realisasi.values() for b in b_list]
            claim_by_baris: Dict[uuid.UUID, Claim] = {}
            if baris_ids:
                for ca in (
                    ClaimAlokasi.query.options(joinedload(ClaimAlokasi.claim))
                    .filter(
                        ClaimAlokasi.division_id == division_id,
                        ClaimAlokasi.realisasi_baris_id.in_(baris_ids),
                    )
                    .all()
                ):
                    if ca.claim and ca.claim.division_id == division_id and ca.claim.status == "APPROVED":
                        claim_by_baris.setdefault(ca.realisasi_baris_id, ca.claim)

            promo_ids_chunk = {
                r.promo_id for r in realisasi_chunk
            } | {
                rp.promo_id for r in realisasi_chunk for rp in r.programs
            }
            claim_by_promo_periode: Dict[Tuple[uuid.UUID, str], Claim] = {}
            if promo_ids_chunk:
                for cp in (
                    ClaimProgram.query.options(joinedload(ClaimProgram.claim))
                    .join(Claim, ClaimProgram.claim_id == Claim.id)
                    .filter(
                        Claim.division_id == division_id,
                        Claim.status == "APPROVED",
                        ClaimProgram.promo_id.in_(promo_ids_chunk),
                    )
                    .order_by(Claim.tgl_claim.asc())
                    .all()
                ):
                    if cp.claim:
                        key = (cp.promo_id, cp.claim.tgl_claim.strftime("%Y-%m"))
                        claim_by_promo_periode.setdefault(key, cp.claim)

            for r in realisasi_chunk:
                b_list = baris_by_realisasi.get(r.id) or []
                if b_list:
                    for b in b_list:
                        promo = (
                            next((rp.promo for rp in r.programs if rp.promo_id == b.promo_id), None)
                            or r.promo
                        )
                        p_id = b.promo_id
                        claim = claim_by_baris.get(b.id) or claim_by_promo_periode.get((p_id, r.periode_month))
                        _append_ledger_row(
                            ws=ws,
                            div_label=div_label,
                            r=r,
                            promo=promo,
                            outlet_name=b.outlet_name,
                            salesman=b.salesman,
                            no_invoice=b.no_invoice,
                            tgl_invoice=b.tgl_invoice,
                            kwitansi_val=quantize_money(b.nilai_realisasi),
                            claim=claim,
                            pair_lookup=pair_lookup,
                            division_id=division_id,
                        )
                elif r.programs:
                    for rp in r.programs:
                        claim = claim_by_promo_periode.get((rp.promo_id, r.periode_month))
                        _append_ledger_row(
                            ws=ws,
                            div_label=div_label,
                            r=r,
                            promo=rp.promo or r.promo,
                            outlet_name=None,
                            salesman=None,
                            no_invoice=None,
                            tgl_invoice=None,
                            kwitansi_val=quantize_money(rp.nominal),
                            claim=claim,
                            pair_lookup=pair_lookup,
                            division_id=division_id,
                        )
                else:
                    claim = claim_by_promo_periode.get((r.promo_id, r.periode_month))
                    _append_ledger_row(
                        ws=ws,
                        div_label=div_label,
                        r=r,
                        promo=r.promo,
                        outlet_name=None,
                        salesman=None,
                        no_invoice=None,
                        tgl_invoice=None,
                        kwitansi_val=quantize_money(r.total_bruto),
                        claim=claim,
                        pair_lookup=pair_lookup,
                        division_id=division_id,
                    )

        ws_ket = wb.create_sheet(title="Keterangan")
        ws_ket.append(
            [
                _make_cell(ws_ket, h, bold=True, font_color="FFFFFF", fill_color="1E3A8A")
                for h in ["Blok", "Nama Kolom", "Alasan Kolom Dikosongkan"]
            ]
        )
        for blok, col_name, reason in BUKU_BESAR_UNSOURCED_COLUMNS:
            ws_ket.append(
                [
                    _escape_excel_text(blok),
                    _escape_excel_text(col_name),
                    _escape_excel_text(reason),
                ]
            )

        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return out.getvalue()


def _iter_chunks(iterable: Iterable[Any], chunk_size: int) -> Iterable[List[Any]]:
    chunk: List[Any] = []
    for item in iterable:
        chunk.append(item)
        if len(chunk) >= chunk_size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _append_ledger_row(
    ws,
    div_label: str,
    r: Realisasi,
    promo: Optional[Promo],
    outlet_name: Optional[str],
    salesman: Optional[str],
    no_invoice: Optional[str],
    tgl_invoice: Optional[date],
    kwitansi_val: Decimal,
    claim: Optional[Claim],
    pair_lookup: Dict[Tuple[uuid.UUID, str], Tuple[str, Decimal]],
    division_id: uuid.UUID,
) -> None:
    p_id = promo.id if promo else r.promo_id
    aging_status, nilai_tertahan = pair_lookup.get(
        (p_id, r.periode_month), ("BELUM_CLAIM", kwitansi_val)
    )

    cn_obj: Optional[CreditNote] = None
    cn_al_nominal: Optional[Decimal] = None
    usage_obj: Optional[CnUsage] = None
    usage_nominal: Optional[Decimal] = None

    if claim:
        al = (
            CnAlokasi.query.options(joinedload(CnAlokasi.credit_note))
            .join(CreditNote, CnAlokasi.credit_note_id == CreditNote.id)
            .filter(
                CnAlokasi.claim_id == claim.id,
                CnAlokasi.division_id == division_id,
                CreditNote.division_id == division_id,
                CreditNote.status == "APPROVED",
            )
            .order_by(CreditNote.tgl_cn.asc())
            .first()
        )
        if al and al.credit_note:
            cn_obj = al.credit_note
            cn_al_nominal = quantize_money(al.nominal)
            ucn = (
                CnUsageCn.query.options(joinedload(CnUsageCn.cn_usage))
                .join(CnUsage, CnUsageCn.cn_usage_id == CnUsage.id)
                .filter(
                    CnUsageCn.credit_note_id == cn_obj.id,
                    CnUsage.division_id == division_id,
                    CnUsage.status == "APPROVED",
                )
                .order_by(CnUsage.tgl_bayar.asc())
                .first()
            )
            if ucn and ucn.cn_usage:
                usage_obj = ucn.cn_usage
                sign = Decimal("-1") if usage_obj.koreksi_dari_id is not None else Decimal("1")
                usage_nominal = quantize_money(ucn.nominal * sign)

    def _money_cell(val: Optional[Decimal]):
        if val is None:
            return None
        return _make_cell(ws, float(val), num_format="#,##0.00")

    row = [
        # Identitas / Entri
        _escape_excel_text(div_label),
        _escape_excel_text(r.periode_month),
        r.tgl_input.isoformat() if r.tgl_input else None,
        _escape_excel_text(promo.kode_promo if promo else None),
        _escape_excel_text(promo.nama_promo if promo else None),
        _escape_excel_text(promo.jenis_promo if promo else None),
        _escape_excel_text(r.kategori),
        _escape_excel_text(r.sumber),
        _escape_excel_text(outlet_name),
        _escape_excel_text(salesman),
        # Pajak / Faktur
        _escape_excel_text(no_invoice),
        tgl_invoice.isoformat() if tgl_invoice else None,
        _money_cell(kwitansi_val),
        _money_cell(quantize_money(r.dpp)) if r.dpp is not None else None,
        _money_cell(quantize_money(r.ppn_amount)) if r.ppn_amount is not None else None,
        _money_cell(quantize_money(r.pph_amount)) if r.pph_amount is not None else None,
        None,  # No Faktur Pajak (no source)
        None,  # Tanggal Faktur Pajak (no source)
        # CLAIM
        _escape_excel_text(claim.no_claim) if claim else None,
        claim.tgl_claim.isoformat() if (claim and claim.tgl_claim) else None,
        _money_cell(quantize_money(claim.total_claim)) if claim else None,
        _escape_excel_text(claim.status) if claim else None,
        _escape_excel_text(claim.principal_status) if claim else None,
        _money_cell(quantize_money(claim.amount_approved))
        if (claim and claim.amount_approved is not None)
        else None,
        claim.tgl_pengajuan.isoformat() if (claim and claim.tgl_pengajuan) else None,
        _escape_excel_text(claim.no_surat_tolakan) if (claim and claim.no_surat_tolakan) else None,
        # PEMBAYARAN CLAIM
        _escape_excel_text(cn_obj.no_cn) if cn_obj else None,
        cn_obj.tgl_cn.isoformat() if (cn_obj and cn_obj.tgl_cn) else None,
        _money_cell(cn_al_nominal),
        _escape_excel_text(usage_obj.no_usage) if usage_obj else None,
        usage_obj.tgl_bayar.isoformat() if (usage_obj and usage_obj.tgl_bayar) else None,
        _money_cell(usage_nominal),
        None,  # No Bukti Potong (no source)
        None,  # No Rekening / Giro (no source)
        # AP
        _escape_excel_text(AGING_STATUS_LABELS.get(aging_status, aging_status)),
        _money_cell(nilai_tertahan),
        None,  # Sisa Hutang AP (no source)
        None,  # No Jurnal AP (no source)
        None,  # Tanggal Jatuh Tempo AP (no source)
    ]
    ws.append(row)
