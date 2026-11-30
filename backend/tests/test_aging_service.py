import io
import uuid
from datetime import date
from decimal import Decimal

import openpyxl
import pytest

from app import create_app, db
from app.core.errors import ApiError
from app.models.audit import PromoAudit
from app.models.claim import Claim, ClaimAlokasi, ClaimNoAlias, ClaimProgram
from app.models.cn import CnAlokasi, CnNoAlias, CreditNote
from app.models.cn_usage import CnUsage, CnUsageCn, CnUsageDo, CnUsageLink
from app.models.promo import Promo
from app.models.realisasi import Realisasi, RealisasiBaris, RealisasiProgram
from app.models.setting import DivisionSetting
from app.models.user import AppUser, Division, UserDivision
from app.services.aging_service import AgingService
from app.services.auth_service import create_access_token
from app.services.password_service import hash_password
from app.services.rekap_service import RekapService
from app.services.setting_service import set_setting
from app.utils.normalizer import normalize_cn_no


def _make_promo(division_id, user_id, code, name="Promo Demo", budget=Decimal("5000000.00")):
    p = Promo(
        division_id=division_id,
        jenis_promo="OFF_INVOICE",
        kode_promo=code,
        kode_promo_norm=code.lower(),
        nama_promo=name,
        periode_type="MONTH",
        periode_month="2026-05",
        budget_gross=budget,
        is_ppn_included=True,
        ppn_rate=Decimal("11.00"),
        status="APPROVED",
        created_by=user_id,
    )
    db.session.add(p)
    db.session.flush()
    return p


def _make_realisasi(
    division_id,
    promo_id,
    user_id,
    periode="2026-05",
    amount=Decimal("1000000.00"),
    sumber="MANUAL",
    status="APPROVED",
    is_ppn_included=True,
    dpp=None,
    ppn_amount=None,
    pph_amount=None,
    outlet_name=None,
):
    r = Realisasi(
        division_id=division_id,
        promo_id=promo_id,
        periode_month=periode,
        tgl_input=date(2026, 5, 10),
        kategori="KWITANSI",
        sumber=sumber,
        total_bruto=amount,
        porsi_principal=amount,
        porsi_distributor=Decimal("0.00"),
        is_ppn_included=is_ppn_included,
        ppn_rate=Decimal("11.00"),
        dpp=dpp,
        ppn_amount=ppn_amount,
        pph_rate=Decimal("2.00"),
        pph_amount=pph_amount,
        status=status,
        created_by=user_id,
    )
    db.session.add(r)
    db.session.flush()

    rp = RealisasiProgram(
        realisasi_id=r.id,
        division_id=division_id,
        promo_id=promo_id,
        nominal=amount,
        is_primary=True,
    )
    db.session.add(rp)
    if outlet_name is not None:
        rb = RealisasiBaris(
            realisasi_id=r.id,
            division_id=division_id,
            promo_id=promo_id,
            no_invoice=f"INV-{uuid.uuid4().hex[:6]}",
            tgl_invoice=date(2026, 5, 10),
            outlet_name=outlet_name,
            nilai_bruto=amount,
            porsi_principal=amount,
            porsi_distributor=Decimal("0.00"),
            nilai_realisasi=amount,
            basis_realisasi="KWITANSI",
        )
        db.session.add(rb)
    db.session.flush()
    return r


def _make_claim(division_id, promo_id, user_id, no_claim, tgl_claim, amount, status="APPROVED"):
    c = Claim(
        division_id=division_id,
        no_claim=no_claim,
        no_claim_norm=normalize_cn_no(no_claim),
        tgl_claim=tgl_claim,
        total_claim=amount,
        dpp=amount,
        ppn_amount=Decimal("0.00"),
        pph_amount=Decimal("0.00"),
        status=status,
        sumber="MANUAL",
        created_by=user_id,
    )
    db.session.add(c)
    db.session.flush()
    cp = ClaimProgram(
        claim_id=c.id,
        division_id=division_id,
        promo_id=promo_id,
        nominal=amount,
        is_primary=True,
    )
    db.session.add(cp)
    db.session.flush()
    return c


def _make_cn(
    division_id,
    user_id,
    no_cn,
    tgl_cn,
    amount,
    claim=None,
    alloc_div_id=None,
    status="APPROVED",
):
    cn = CreditNote(
        division_id=division_id,
        no_cn=no_cn,
        no_cn_norm=normalize_cn_no(no_cn),
        tgl_cn=tgl_cn,
        jenis="CN",
        total_cn=amount,
        status=status,
        sumber="MANUAL",
        created_by=user_id,
    )
    db.session.add(cn)
    db.session.flush()
    if claim is not None:
        al = CnAlokasi(
            credit_note_id=cn.id,
            division_id=alloc_div_id or division_id,
            claim_id=claim.id,
            nominal=amount,
            is_primary=True,
        )
        db.session.add(al)
        db.session.flush()
    return cn


def _make_usage(division_id, user_id, no_usage, tgl_bayar, cn, amount, status="APPROVED"):
    u = CnUsage(
        division_id=division_id,
        no_usage=no_usage,
        no_usage_norm=normalize_cn_no(no_usage),
        tgl_bayar=tgl_bayar,
        total=-amount,
        sign_convention="POTONGAN_NEGATIF",
        sumber="MANUAL",
        status=status,
        created_by=user_id,
    )
    db.session.add(u)
    db.session.flush()
    do = CnUsageDo(
        cn_usage_id=u.id,
        division_id=division_id,
        no_do=f"000000{uuid.uuid4().hex[:4]}",
        no_do_norm=f"000000{uuid.uuid4().hex[:4]}",
        nilai=-amount,
    )
    db.session.add(do)
    db.session.flush()
    ucn = CnUsageCn(
        cn_usage_id=u.id,
        credit_note_id=cn.id,
        division_id=division_id,
        nominal=amount,
    )
    db.session.add(ucn)
    db.session.flush()
    return u


@pytest.fixture
def aging_env():
    app = create_app()
    with app.app_context():
        suffix = uuid.uuid4().hex[:8].upper()
        div_a = Division(
            code=f"AG{suffix[:6]}",
            label=f"Aging Div A {suffix}",
            principal="DEMO_A",
            sort_order=91,
            is_active=True,
        )
        div_b = Division(
            code=f"BG{suffix[:6]}",
            label=f"Aging Div B {suffix}",
            principal="DEMO_B",
            sort_order=92,
            is_active=True,
        )
        db.session.add_all([div_a, div_b])
        db.session.flush()

        admin_user = AppUser(
            username=f"ag_admin_{suffix.lower()}",
            email=f"ag_admin_{suffix.lower()}@demo.local",
            full_name="Aging Admin",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_a.id,
        )
        other_user = AppUser(
            username=f"ag_other_{suffix.lower()}",
            email=f"ag_other_{suffix.lower()}@demo.local",
            full_name="Aging Other",
            status="ACTIVE",
            is_admin=False,
            password_hash=hash_password("DemoPass#2026!"),
            must_change_password=False,
            last_division_id=div_b.id,
        )
        db.session.add_all([admin_user, other_user])
        db.session.flush()

        db.session.add_all(
            [
                UserDivision(user_id=admin_user.id, division_id=div_a.id, role="ADMIN"),
                UserDivision(user_id=other_user.id, division_id=div_b.id, role="ADMIN"),
            ]
        )
        db.session.commit()

        yield {
            "app": app,
            "div_a": div_a,
            "div_b": div_b,
            "admin": admin_user,
            "other": other_user,
        }

        db.session.rollback()
        div_ids = [div_a.id, div_b.id]

        usage_ids = [r.id for r in CnUsage.query.filter(CnUsage.division_id.in_(div_ids)).all()]
        if usage_ids:
            do_ids = [r.id for r in CnUsageDo.query.filter(CnUsageDo.cn_usage_id.in_(usage_ids)).all()]
            if do_ids:
                CnUsageLink.query.filter(CnUsageLink.cn_usage_do_id.in_(do_ids)).delete(synchronize_session=False)
            CnUsageCn.query.filter(CnUsageCn.cn_usage_id.in_(usage_ids)).delete(synchronize_session=False)
            CnUsageDo.query.filter(CnUsageDo.cn_usage_id.in_(usage_ids)).delete(synchronize_session=False)
            CnUsage.query.filter(CnUsage.id.in_(usage_ids)).update({"koreksi_dari_id": None}, synchronize_session=False)
            CnUsage.query.filter(CnUsage.id.in_(usage_ids)).delete(synchronize_session=False)

        cn_ids = [r.id for r in CreditNote.query.filter(CreditNote.division_id.in_(div_ids)).all()]
        if cn_ids:
            CnNoAlias.query.filter(CnNoAlias.credit_note_id.in_(cn_ids)).delete(synchronize_session=False)
            CnAlokasi.query.filter(CnAlokasi.credit_note_id.in_(cn_ids)).delete(synchronize_session=False)
            CreditNote.query.filter(CreditNote.id.in_(cn_ids)).update({"koreksi_dari_id": None}, synchronize_session=False)
            CreditNote.query.filter(CreditNote.id.in_(cn_ids)).delete(synchronize_session=False)

        claim_ids = [r.id for r in Claim.query.filter(Claim.division_id.in_(div_ids)).all()]
        if claim_ids:
            ClaimAlokasi.query.filter(ClaimAlokasi.claim_id.in_(claim_ids)).delete(synchronize_session=False)
            ClaimNoAlias.query.filter(ClaimNoAlias.claim_id.in_(claim_ids)).delete(synchronize_session=False)
            ClaimProgram.query.filter(ClaimProgram.claim_id.in_(claim_ids)).delete(synchronize_session=False)
            Claim.query.filter(Claim.id.in_(claim_ids)).delete(synchronize_session=False)

        real_ids = [r.id for r in Realisasi.query.filter(Realisasi.division_id.in_(div_ids)).all()]
        if real_ids:
            RealisasiBaris.query.filter(RealisasiBaris.realisasi_id.in_(real_ids)).delete(synchronize_session=False)
            RealisasiProgram.query.filter(RealisasiProgram.realisasi_id.in_(real_ids)).delete(synchronize_session=False)
            Realisasi.query.filter(Realisasi.id.in_(real_ids)).delete(synchronize_session=False)

        Promo.query.filter(Promo.division_id.in_(div_ids)).delete(synchronize_session=False)
        DivisionSetting.query.filter(DivisionSetting.division_id.in_(div_ids)).delete(synchronize_session=False)
        PromoAudit.query.filter(PromoAudit.division_id.in_(div_ids)).delete(synchronize_session=False)
        UserDivision.query.filter(UserDivision.division_id.in_(div_ids)).delete(synchronize_session=False)
        AppUser.query.filter(AppUser.id.in_([admin_user.id, other_user.id])).delete(synchronize_session=False)
        Division.query.filter(Division.id.in_(div_ids)).delete(synchronize_session=False)
        db.session.commit()


def test_six_combinations_and_fixed_priority_order(aging_env):
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]

    p1 = _make_promo(div_a.id, admin.id, "P-BELUM", "Belum Claim")
    p2 = _make_promo(div_a.id, admin.id, "P-CLAIM", "Sudah Claim")
    p3 = _make_promo(div_a.id, admin.id, "P-CN", "Sudah CN")
    p4 = _make_promo(div_a.id, admin.id, "P-SELESAI", "Selesai")
    p5 = _make_promo(div_a.id, admin.id, "P-DIRTY-USAGE", "Usage Tanpa Claim")
    p6 = _make_promo(div_a.id, admin.id, "P-NO-REAL", "Claim Tanpa Realisasi")

    # 1. Realisasi only -> BELUM_CLAIM
    _make_realisasi(div_a.id, p1.id, admin.id, "2026-05", Decimal("1000000.00"))

    # 2. Realisasi + Claim -> SUDAH_CLAIM_BELUM_CN
    _make_realisasi(div_a.id, p2.id, admin.id, "2026-05", Decimal("2000000.00"))
    _make_claim(div_a.id, p2.id, admin.id, "CLM-2", date(2026, 5, 12), Decimal("1900000.00"))

    # 3. Realisasi + Claim + CN -> SUDAH_CN_BELUM_DIPAKAI
    _make_realisasi(div_a.id, p3.id, admin.id, "2026-05", Decimal("3000000.00"))
    c3 = _make_claim(div_a.id, p3.id, admin.id, "CLM-3", date(2026, 5, 12), Decimal("3000000.00"))
    _make_cn(div_a.id, admin.id, "CN-3", date(2026, 5, 15), Decimal("3000000.00"), claim=c3)

    # 4. Realisasi + Claim + CN + Usage (all apply at once -> SELESAI wins by priority)
    _make_realisasi(div_a.id, p4.id, admin.id, "2026-05", Decimal("4000000.00"))
    c4 = _make_claim(div_a.id, p4.id, admin.id, "CLM-4", date(2026, 5, 12), Decimal("4000000.00"))
    cn4 = _make_cn(div_a.id, admin.id, "CN-4", date(2026, 5, 15), Decimal("4000000.00"), claim=c4)
    _make_usage(div_a.id, admin.id, "USG-4", date(2026, 5, 20), cn4, Decimal("4000000.00"))

    # 5. Dirty 1 & 2: Realisasi for p5 + CN without allocation + Usage on that unallocated CN
    _make_realisasi(div_a.id, p5.id, admin.id, "2026-05", Decimal("500000.00"))
    cn_orphan = _make_cn(div_a.id, admin.id, "CN-ORPHAN", date(2026, 5, 16), Decimal("250000.00"), claim=None)
    _make_usage(div_a.id, admin.id, "USG-ORPHAN", date(2026, 5, 22), cn_orphan, Decimal("250000.00"))

    # 6. Claim without Realisasi -> SUDAH_CLAIM_BELUM_CN using Claim value
    _make_claim(div_a.id, p6.id, admin.id, "CLM-6", date(2026, 5, 18), Decimal("750000.00"))

    db.session.commit()

    # Override display order setting and confirm classification does not change
    set_setting(
        div_a.id,
        "aging_prioritas",
        ["BELUM_CLAIM", "SUDAH_CLAIM_BELUM_CN", "SUDAH_CN_BELUM_DIPAKAI", "SELESAI"],
        admin.id,
    )

    rows, meta, summary = AgingService.get_aging(div_a.id, periode_from="2026-05", periode_to="2026-05")
    by_code = {r["kode_promo"]: r for r in rows}

    assert by_code["P-BELUM"]["status_aging"] == "BELUM_CLAIM"
    assert by_code["P-BELUM"]["nilai_tertahan"] == 1000000.0
    assert by_code["P-CLAIM"]["status_aging"] == "SUDAH_CLAIM_BELUM_CN"
    assert by_code["P-CLAIM"]["nilai_tertahan"] == 2000000.0
    assert by_code["P-CN"]["status_aging"] == "SUDAH_CN_BELUM_DIPAKAI"
    assert by_code["P-CN"]["nilai_tertahan"] == 3000000.0
    assert by_code["P-SELESAI"]["status_aging"] == "SELESAI"
    assert by_code["P-SELESAI"]["nilai_tertahan"] == 4000000.0
    assert by_code["P-DIRTY-USAGE"]["status_aging"] == "BELUM_CLAIM"
    assert by_code["P-NO-REAL"]["status_aging"] == "SUDAH_CLAIM_BELUM_CN"
    assert by_code["P-NO-REAL"]["nilai_tertahan"] == 750000.0

    # Display order reflects setting while meanings remained fixed
    assert summary["status_order"][0] == "BELUM_CLAIM"
    assert summary["BELUM_CLAIM"]["nilai"] == 1500000.0
    assert summary["SUDAH_CLAIM_BELUM_CN"]["nilai"] == 2750000.0
    assert summary["SUDAH_CN_BELUM_DIPAKAI"]["nilai"] == 3000000.0
    assert summary["SELESAI"]["nilai"] == 4000000.0
    assert meta["total"] == 6


def test_drilldown_total_matches_recap_figure(aging_env):
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]

    p1 = _make_promo(div_a.id, admin.id, "DD-1")
    p2 = _make_promo(div_a.id, admin.id, "DD-2")
    _make_realisasi(div_a.id, p1.id, admin.id, "2026-05", Decimal("1234567.89"))
    _make_realisasi(div_a.id, p2.id, admin.id, "2026-05", Decimal("2345432.11"))
    db.session.commit()

    _, _, summary = AgingService.get_aging(div_a.id, periode_from="2026-05", periode_to="2026-05")
    detail_rows, _, detail_summary = AgingService.get_aging_detail(
        div_a.id,
        status="BELUM_CLAIM",
        periode_from="2026-05",
        periode_to="2026-05",
        size=100,
    )

    detail_sum = sum(Decimal(str(r["amount"])) for r in detail_rows)
    recap_val = Decimal(str(summary["BELUM_CLAIM"]["nilai"]))
    assert abs(detail_sum - recap_val) < Decimal("1.00")
    assert Decimal(str(detail_summary["total_amount"])) == recap_val
    assert all("ref" in r and r["ref"]["kind"] == "realisasi" for r in detail_rows)


def test_all_four_anomalies_detected_and_excluded_from_totals(aging_env):
    div_a = aging_env["div_a"]
    div_b = aging_env["div_b"]
    admin = aging_env["admin"]
    other = aging_env["other"]

    p_clean = _make_promo(div_a.id, admin.id, "CLEAN-1")
    _make_realisasi(div_a.id, p_clean.id, admin.id, "2026-05", Decimal("1000000.00"))

    # Anomaly 4: CN without allocation
    cn_no_alloc = _make_cn(div_a.id, admin.id, "CN-NO-ALLOC", date(2026, 5, 5), Decimal("300000.00"), claim=None)

    # Anomaly 1: Approved usage on CN without claim allocation
    _make_usage(div_a.id, admin.id, "USG-NO-CLAIM", date(2026, 5, 10), cn_no_alloc, Decimal("300000.00"))

    # Anomaly 2: cn_alokasi pointing at a claim in another division (div_b)
    p_other = _make_promo(div_b.id, other.id, "OTHER-P")
    claim_other = _make_claim(div_b.id, p_other.id, other.id, "CLM-OTHER", date(2026, 5, 2), Decimal("400000.00"))
    _make_cn(
        div_a.id,
        admin.id,
        "CN-CROSS-DIV",
        date(2026, 5, 8),
        Decimal("400000.00"),
        claim=claim_other,
        alloc_div_id=div_a.id,
    )

    # Anomaly 3: CN still BELUM_DIPAKAI (usage is DRAFT) with tgl_cn in 2026-04 before usage period 2026-05
    p_a3 = _make_promo(div_a.id, admin.id, "A3-PROMO")
    claim_a3 = _make_claim(div_a.id, p_a3.id, admin.id, "CLM-A3", date(2026, 4, 15), Decimal("600000.00"))
    cn_early = _make_cn(div_a.id, admin.id, "CN-EARLY", date(2026, 4, 20), Decimal("600000.00"), claim=claim_a3)
    _make_usage(div_a.id, admin.id, "USG-DRAFT-MAY", date(2026, 5, 12), cn_early, Decimal("600000.00"), status="DRAFT")

    db.session.commit()

    _, _, summary = AgingService.get_aging(div_a.id, periode_from="2026-05", periode_to="2026-05")
    anom_map = {a["kode"]: a for a in summary["anomali"]}

    assert anom_map["PEMAKAIAN_TANPA_CLAIM"]["jumlah"] == 1
    assert anom_map["PEMAKAIAN_TANPA_CLAIM"]["nilai"] == 300000.0
    assert anom_map["CN_ALOKASI_LINTAS_DIVISI"]["jumlah"] == 1
    assert anom_map["CN_ALOKASI_LINTAS_DIVISI"]["nilai"] == 400000.0
    assert anom_map["CN_BELUM_DIPAKAI_TGL_SEBELUM_PEMAKAIAN"]["jumlah"] == 1
    assert anom_map["CN_BELUM_DIPAKAI_TGL_SEBELUM_PEMAKAIAN"]["nilai"] == 600000.0
    assert anom_map["CN_TANPA_ALOKASI"]["jumlah"] == 1
    assert anom_map["CN_TANPA_ALOKASI"]["nilai"] == 300000.0
    assert summary["anomali_count"] == 4

    # Status totals must only reflect clean div_a transactions in 2026-05
    assert summary["BELUM_CLAIM"]["nilai"] == 1000000.0
    assert summary["SUDAH_CLAIM_BELUM_CN"]["nilai"] == 0.0
    assert summary["SUDAH_CN_BELUM_DIPAKAI"]["nilai"] == 0.0
    assert summary["SELESAI"]["nilai"] == 0.0


def test_unknown_status_raises_api_error(aging_env):
    div_a = aging_env["div_a"]
    with pytest.raises(ApiError) as exc:
        AgingService.get_aging(div_a.id, status="STATUS_ASAL")
    assert exc.value.code == "AGING_STATUS_TIDAK_DIKENAL"
    assert exc.value.http_status == 422


def test_division_isolation(aging_env):
    div_a = aging_env["div_a"]
    div_b = aging_env["div_b"]
    admin = aging_env["admin"]
    other = aging_env["other"]

    pa = _make_promo(div_a.id, admin.id, "ISO-A")
    pb = _make_promo(div_b.id, other.id, "ISO-B")
    _make_realisasi(div_a.id, pa.id, admin.id, "2026-05", Decimal("100000.00"))
    _make_realisasi(div_b.id, pb.id, other.id, "2026-05", Decimal("999000.00"))
    db.session.commit()

    rows, _, summary = AgingService.get_aging(div_a.id, periode_from="2026-05", periode_to="2026-05")
    codes = {r["kode_promo"] for r in rows}
    assert codes == {"ISO-A"}
    assert summary["total_nilai_tertahan"] == 100000.0


def test_rekap_program_regression_and_new_fields(aging_env):
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]

    p = _make_promo(div_a.id, admin.id, "REG-1", budget=Decimal("5000000.00"))
    _make_realisasi(div_a.id, p.id, admin.id, "2026-05", Decimal("1500000.00"))
    c = _make_claim(div_a.id, p.id, admin.id, "CLM-REG-1", date(2026, 5, 10), Decimal("1200000.00"))
    cn = _make_cn(div_a.id, admin.id, "CN-REG-1", date(2026, 5, 14), Decimal("1200000.00"), claim=c)
    _make_usage(div_a.id, admin.id, "USG-REG-1", date(2026, 5, 20), cn, Decimal("500000.00"))
    db.session.commit()

    rows, _, _ = RekapService.get_rekap_program(
        division_id=div_a.id,
        periode_from="2026-05",
        periode_to="2026-05",
    )
    assert len(rows) == 1
    row = rows[0]
    assert row["realisasi_total"] == 1500000.0
    assert row["claim_total"] == 1200000.0
    assert row["selisih_realisasi_vs_claim"] == 300000.0
    assert row["cn_total"] == 1200000.0
    assert row["cn_terpakai"] == 500000.0
    assert row["status_aging"] == "SELESAI"


def test_buku_besar_export_escaping_and_unsourced_columns(aging_env):
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]

    p = _make_promo(div_a.id, admin.id, "=HYPERLINK(\"http://bad\")", name="+FormulaPromo")
    _make_realisasi(
        div_a.id,
        p.id,
        admin.id,
        "2026-05",
        Decimal("1000000.00"),
        outlet_name="@EvilOutlet",
    )
    db.session.commit()

    xlsx_bytes = AgingService.export_buku_besar_excel(
        division_id=div_a.id,
        periode_from="2026-05",
        periode_to="2026-05",
    )
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert "Buku Besar" in wb.sheetnames
    assert "Keterangan" in wb.sheetnames

    ws = wb["Buku Besar"]
    headers = [ws.cell(row=2, column=c).value for c in range(1, ws.max_column + 1)]
    data_row = [ws.cell(row=3, column=c).value for c in range(1, ws.max_column + 1)]
    row_dict = dict(zip(headers, data_row))

    assert row_dict["Kode Promo"] == "'=HYPERLINK(\"http://bad\")"
    assert row_dict["Nama Promo"] == "'+FormulaPromo"
    assert row_dict["Outlet"] == "'@EvilOutlet"

    # Unsourced columns must be empty (None), never 0
    for unsourced in [
        "No Faktur Pajak",
        "Tanggal Faktur Pajak",
        "No Bukti Potong",
        "No Rekening / Giro",
        "Sisa Hutang AP",
        "No Jurnal AP",
        "Tanggal Jatuh Tempo AP",
    ]:
        assert row_dict[unsourced] is None

    ws_ket = wb["Keterangan"]
    listed = {ws_ket.cell(row=r, column=2).value for r in range(2, ws_ket.max_row + 1)}
    assert "Sisa Hutang AP" in listed
    assert "No Faktur Pajak" in listed


def test_selisih_definisi_legacy(aging_env):
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]

    p_diff = _make_promo(div_a.id, admin.id, "LEG-DIFF")
    p_same = _make_promo(div_a.id, admin.id, "LEG-SAME")

    # PPN included: kwitansi=111000, dpp=100000, ppn=11000, pph=2000 -> diff = 11000
    _make_realisasi(
        div_a.id,
        p_diff.id,
        admin.id,
        "2026-05",
        Decimal("111000.00"),
        sumber="LEGACY",
        is_ppn_included=True,
        dpp=Decimal("100000.00"),
        ppn_amount=Decimal("11000.00"),
        pph_amount=Decimal("2000.00"),
    )
    # PPN excluded: kwitansi=100000, dpp=100000, ppn=11000, pph=2000 -> agrees (0 diff)
    _make_realisasi(
        div_a.id,
        p_same.id,
        admin.id,
        "2026-05",
        Decimal("100000.00"),
        sumber="LEGACY",
        is_ppn_included=False,
        dpp=Decimal("100000.00"),
        ppn_amount=Decimal("11000.00"),
        pph_amount=Decimal("2000.00"),
    )
    db.session.commit()

    diffs = AgingService.get_selisih_definisi(div_a.id, periode_from="2026-05", periode_to="2026-05")
    assert len(diffs) == 1
    assert diffs[0]["kode_promo"] == "LEG-DIFF"
    assert diffs[0]["hasil_sistem"] == 109000.0
    assert diffs[0]["hasil_ledger_lama"] == 120000.0
    assert diffs[0]["selisih"] == 11000.0


def test_aging_http_endpoints(aging_env):
    app = aging_env["app"]
    div_a = aging_env["div_a"]
    admin = aging_env["admin"]
    client = app.test_client()

    # Unauthenticated -> 401 standard envelope
    res_unauth = client.get("/api/rekap/aging")
    assert res_unauth.status_code == 401
    assert "error" in res_unauth.get_json()

    token = create_access_token(admin, div_a.id)
    headers = {"Authorization": f"Bearer {token}", "X-Division-Id": str(div_a.id)}

    res_ok = client.get("/api/rekap/aging?periode_from=2026-05&periode_to=2026-05", headers=headers)
    assert res_ok.status_code == 200
    body = res_ok.get_json()
    assert set(["data", "meta", "summary"]).issubset(body.keys())

    res_bad = client.get("/api/rekap/aging?status=BOGUS", headers=headers)
    assert res_bad.status_code == 422
    assert res_bad.get_json()["error"]["code"] == "AGING_STATUS_TIDAK_DIKENAL"

    res_exp = client.get("/api/rekap/aging/export.xlsx", headers=headers)
    assert res_exp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(res_exp.data))
    assert "Rekap Aging" in wb.sheetnames
    assert "Definisi" in wb.sheetnames
