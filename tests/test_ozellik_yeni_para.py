"""Hypothesis a: portfoy_durum.yeni_para_dagit (su doldurma) özellikleri.

T = hedefli ayakların değeri + yeni para. Hedefsiz ayaklar T'ye girmez: fonksiyon dolulukları
yalnızca hedefli ayaklar arasında eşitler.
"""

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from portfoy_durum import yeni_para_dagit

TOPLAM_BP = 10000
EN_COK = 10**9  # 10 milyon TL (kuruş)


@st.composite
def durumlar(draw):
    n = draw(st.integers(1, 6))
    kesimler = sorted(draw(st.sets(st.integers(1, TOPLAM_BP - 1), min_size=n - 1, max_size=n - 1)))
    agirliklar = [b - a for a, b in zip([0, *kesimler], [*kesimler, TOPLAM_BP])]
    hedefler = {f"ayak{i}": w for i, w in enumerate(agirliklar)}
    hedefsiz = [f"hedefsiz{i}" for i in range(draw(st.integers(0, 2)))]
    deger = st.one_of(st.just(0), st.integers(0, 100), st.integers(0, EN_COK))
    degerler = {a: draw(deger) for a in [*hedefler, *hedefsiz]}
    yeni_para = draw(st.one_of(st.just(0), st.integers(0, 100), st.integers(0, EN_COK)))
    return degerler, hedefler, yeni_para


def _t(degerler, hedefler, yeni_para):
    return sum(degerler[a] for a in hedefler) + yeni_para


@given(durumlar())
def test_tur_isaret_toplam_kapsam(durum):
    degerler, hedefler, yeni_para = durum
    e = yeni_para_dagit(degerler, hedefler, yeni_para)
    # a1 tür ve işaret
    assert all(type(x) is int and x >= 0 for x in e.values())
    # a2 toplam
    assert sum(e.values()) == yeni_para
    # a3 kapsam
    assert set(e) == set(degerler) | set(hedefler)
    # a4 hedefsiz ayağa para gitmez
    assert all(e[a] == 0 for a in e if a not in hedefler)


@given(durumlar())
def test_belirlenimli_ve_siradan_bagimsiz(durum):
    degerler, hedefler, yeni_para = durum
    e = yeni_para_dagit(degerler, hedefler, yeni_para)
    assert yeni_para_dagit(dict(degerler), dict(hedefler), yeni_para) == e
    ters = yeni_para_dagit(dict(reversed(degerler.items())), dict(reversed(hedefler.items())), yeni_para)
    assert ters == e


@given(durumlar())
def test_para_alan_ayak_hedef_payini_bir_kurustan_fazla_asmaz(durum):
    """a6: para alan her ayak için (v + e − 1) × 10000 ≤ T × w (yeni para yetse de yetmese de)."""
    degerler, hedefler, yeni_para = durum
    e = yeni_para_dagit(degerler, hedefler, yeni_para)
    t = _t(degerler, hedefler, yeni_para)
    for a, w in hedefler.items():
        if e[a] > 0:
            assert (degerler[a] + e[a] - 1) * TOPLAM_BP <= t * w


@given(durumlar())
def test_yetiyorsa_her_ayak_hedefe_bir_kurustan_yakin(durum):
    """a7: hiçbir hedefli ayak hedef payının üstünde değilse, hepsi payına 1 kuruştan yakın biter."""
    degerler, hedefler, yeni_para = durum
    t = _t(degerler, hedefler, yeni_para)
    assume(all(degerler[a] * TOPLAM_BP <= t * w for a, w in hedefler.items()))
    e = yeni_para_dagit(degerler, hedefler, yeni_para)
    for a, w in hedefler.items():
        assert abs((degerler[a] + e[a]) * TOPLAM_BP - t * w) < TOPLAM_BP


@given(durumlar())
def test_para_alan_ayagin_orani_digerlerinden_yuksek_degil(durum):
    """a8: para alan i ve her hedefli j için (v_i + e_i − 1) × w_j ≤ (v_j + e_j + 1) × w_i."""
    degerler, hedefler, yeni_para = durum
    e = yeni_para_dagit(degerler, hedefler, yeni_para)
    for i, wi in hedefler.items():
        if e[i] == 0:
            continue
        for j, wj in hedefler.items():
            assert (degerler[i] + e[i] - 1) * wj <= (degerler[j] + e[j] + 1) * wi


@given(durumlar(), st.integers(1, 5000))
def test_toplami_10000_olmayan_agirlik_reddedilir(durum, kayma):
    degerler, hedefler, yeni_para = durum
    ilk = next(iter(hedefler))
    bozuk = {**hedefler, ilk: hedefler[ilk] + kayma}
    with pytest.raises(ValueError):
        yeni_para_dagit(degerler, bozuk, yeni_para)


@pytest.mark.parametrize(
    "degerler, hedefler, yeni_para",
    [
        ({}, {"a": 10000, "b": 0}, 100),          # sıfır ağırlık
        ({}, {"a": 12500, "b": -2500}, 100),      # eksi ağırlık
        ({"a": -1}, {"a": 10000}, 100),           # eksi değer
        ({}, {"a": 10000}, -1),                   # eksi yeni para
        ({}, {"a": 10000.0}, 100),                # float ağırlık
        ({"a": 1.5}, {"a": 10000}, 100),          # float değer
        ({}, {"a": 10000}, True),                 # bool yeni para
        ({}, {}, 100),                            # boş hedef
    ],
)
def test_gecersiz_girdi_reddedilir(degerler, hedefler, yeni_para):
    """a9."""
    with pytest.raises(ValueError):
        yeni_para_dagit(degerler, hedefler, yeni_para)
