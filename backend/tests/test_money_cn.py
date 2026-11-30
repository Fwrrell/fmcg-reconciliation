from decimal import Decimal

from app.utils.money import (
    calculate_dpp,
    selisih_cn,
    status_pembayaran_cn,
    status_selisih,
    total_claim,
)


def test_calculate_dpp_returns_decimal_when_ppn_included():
    result = calculate_dpp(Decimal("1110000.00"), True, Decimal("11.00"))

    assert isinstance(result, Decimal)
    assert result == Decimal("1000000.00")


def test_calculate_dpp_returns_decimal_when_ppn_excluded():
    result = calculate_dpp(Decimal("1000000.00"), False, Decimal("11.00"))

    assert isinstance(result, Decimal)
    assert result == Decimal("1000000.00")


def test_calculate_dpp_rounds_half_up():
    # 0.125 must round up to 0.13 under ROUND_HALF_UP.
    result = calculate_dpp(Decimal("0.125"), False)

    assert result == Decimal("0.13")


def test_total_claim_adds_ppn_and_subtracts_pph():
    result = total_claim(Decimal("1000.00"), Decimal("110.00"), Decimal("20.00"))

    assert isinstance(result, Decimal)
    assert result == Decimal("1090.00")


def test_selisih_cn_is_nominal_minus_claim():
    result = selisih_cn(Decimal("1090.00"), Decimal("1000.00"))

    assert isinstance(result, Decimal)
    assert result == Decimal("90.00")


def test_status_selisih_pembulatan():
    assert status_selisih(Decimal("0.50"), Decimal("1.00")) == "PEMBULATAN"


def test_status_selisih_luar_biasa():
    assert status_selisih(Decimal("1.00"), Decimal("1.00")) == "LUAR_BIASA"


def test_status_selisih_lebih():
    assert status_selisih(Decimal("5.00"), Decimal("1.00")) == "LEBIH"


def test_status_selisih_kurang():
    assert status_selisih(Decimal("-5.00"), Decimal("1.00")) == "KURANG"


def test_status_pembayaran_cn_belum_dipakai():
    assert status_pembayaran_cn(Decimal("0"), Decimal("1000.00"), Decimal("1.00")) == "BELUM_DIPAKAI"


def test_status_pembayaran_cn_terpakai_penuh():
    assert (
        status_pembayaran_cn(Decimal("1000.00"), Decimal("1000.00"), Decimal("1.00"))
        == "TERPAKAI_PENUH"
    )


def test_status_pembayaran_cn_lebih_pakai():
    assert (
        status_pembayaran_cn(Decimal("1200.00"), Decimal("1000.00"), Decimal("1.00"))
        == "LEBIH_PAKAI"
    )


def test_status_pembayaran_cn_sebagian():
    assert (
        status_pembayaran_cn(Decimal("400.00"), Decimal("1000.00"), Decimal("1.00"))
        == "SEBAGIAN"
    )
