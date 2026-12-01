"""Hypothesis b ve c: veritabanı sayı dönüşümleri ve agirlik_bp.

Gösterimde nokta binlik ayırıcıdır ("15.150,24"), girdide nokta kabul edilmez (README kuralı);
gidiş-dönüş bu ayırıcı çıkarılarak yapılır.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, localcontext
from fractions import Fraction

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

import veritabani as vt

BINLIK_ESIGI = 100000  # 1.000,00 TL: bu kuruştan itibaren kurus_metin binlik nokta yazar


def _noktasiz(metin):
    return metin.replace(".", "")


# --- b) tutar ve miktar ----------------------------------------------------


@given(st.integers(0, 10**15))
def test_tutar_gidis_donus(k):
    """b1."""
    assert vt.tutar_coz(_noktasiz(vt.kurus_metin(k))) == k


@given(st.integers(0, BINLIK_ESIGI - 1))
def test_binlik_ayiricisiz_tutar_dogrudan_gidis_donus(k):
    """b2."""
    assert vt.tutar_coz(vt.kurus_metin(k)) == k


@given(st.integers(BINLIK_ESIGI, 10**15))
def test_binlik_ayiricili_gosterim_girdi_olarak_reddedilir(k):
    """b3: gösterim binlik nokta kullanır, girdi kabul etmez."""
    with pytest.raises(vt.GirdiHatasi):
        vt.tutar_coz(vt.kurus_metin(k))


@given(st.integers(0, 10**20))
def test_miktar_gidis_donus(m):
    """b4."""
    assert vt.miktar_coz(_noktasiz(vt.miktar_metin(m))) == m


@given(st.integers(0, 10**15))
def test_tl_miktar_gidis_donus(k):
    """b4: TL hesabında miktar kuruş × 10^6'dır."""
    assert vt.miktar_coz(_noktasiz(vt.kurus_metin(k)), tl_mi=True) == k * vt.KURUS_BASINA_MIKTAR


@pytest.mark.parametrize("coz, ondalik", [(vt.tutar_coz, 2), (vt.miktar_coz, 8), (vt.fiyat_coz, 8), (vt.oran_coz, 2)])
@given(metin=st.text(alphabet="0123456789,.+- a", max_size=14))
def test_kabul_edilen_metin_ascii_desene_uyar_ve_decimal_ile_ayni(coz, ondalik, metin):
    """b5: kabul edilen her metin ASCII desene uyar; sonuç Decimal ile aynıdır. Diğerleri GirdiHatasi verir."""
    try:
        sonuc = coz(metin)
    except vt.GirdiHatasi:
        return
    temiz = metin.strip()
    assert re.fullmatch(rf"[0-9]+(,[0-9]{{1,{ondalik}}})?", temiz)
    assert sonuc == int(Decimal(temiz.replace(",", ".")) * 10**ondalik)


@given(st.from_regex(r"\A[0-9]{1,12}(,[0-9]{1,2})?\Z"))
def test_gecerli_tutar_metni_kabul_edilir(metin):
    assert vt.tutar_coz(metin) == int(Decimal(metin.replace(",", ".")) * 100)


@pytest.mark.parametrize(
    "metin",
    ["1.000", "2.75", "1.000,50", "+5", "-5", "5 0", "1,2,3", ",5", "5,", "", "  ", "12,345", "1e3", "٫5"],
)
def test_gecersiz_bicim_reddedilir(metin):
    """b6."""
    with pytest.raises(vt.GirdiHatasi):
        vt.tutar_coz(metin)


@given(st.integers(0, 10**12), st.integers(1, 10**6), st.sampled_from(["."]))
def test_noktali_her_metin_reddedilir(tam, kesir, nokta):
    """b6: nokta nerede olursa olsun reddedilir."""
    with pytest.raises(vt.GirdiHatasi):
        vt.tutar_coz(f"{tam}{nokta}{kesir}")


@pytest.mark.parametrize("metin", ["٣", "１２,５", "१२"])
def test_ascii_disi_rakam_reddedilir(metin):
    with pytest.raises(vt.GirdiHatasi):
        vt.tutar_coz(metin)


ascii_disi_rakam = st.characters(categories=["Nd"], exclude_characters="0123456789")


@given(st.integers(0, 10**6), st.text(ascii_disi_rakam, min_size=1, max_size=4), st.booleans())
def test_ascii_disi_rakam_iceren_her_metin_reddedilir(sayi, yabanci, basa):
    """b5'in eki: herhangi bir Unicode ondalık rakamı (Nd, ASCII dışı) içeren metin sayı ya da tarih olarak
    kabul edilmez."""
    metin = f"{yabanci}{sayi}" if basa else f"{sayi},{yabanci}"
    with pytest.raises(vt.GirdiHatasi):
        vt.tutar_coz(metin)
    with pytest.raises(vt.GirdiHatasi):
        vt.miktar_coz(metin)
    with pytest.raises(vt.GirdiHatasi):
        vt.tarih_coz(f"{yabanci[:1] * 4}-11-01")


@given(st.integers(-(10**20), 10**20), st.integers(-(10**20), 10**20))
def test_deger_kurus_yarim_yukari_yuvarlar(m, f):
    """b7: sonuç Decimal ROUND_HALF_UP (sıfırdan uzağa) ile aynıdır."""
    with localcontext() as ctx:
        ctx.prec = 100
        beklenen = int((Decimal(m) * Decimal(f) / Decimal(vt.DEGER_BOLENI)).quantize(Decimal(1), ROUND_HALF_UP))
    assert vt.deger_kurus(m, f) == beklenen


@given(st.integers(-(10**12), 10**12), st.integers(-(10**6), 0))
def test_bol_yuvarla_pozitif_olmayan_payda_reddedilir(pay, payda):
    with pytest.raises(ValueError):
        vt.bol_yuvarla(pay, payda)


# --- c) agirlik_bp ---------------------------------------------------------


@st.composite
def bolumler(draw):
    """10000'in her parçası ≥ 1 olan rastgele bölümü: {ayak: baz puan}."""
    n = draw(st.integers(1, 8))
    kesimler = sorted(draw(st.sets(st.integers(1, 9999), min_size=n - 1, max_size=n - 1)))
    return {f"ayak{i}": b - a for i, (a, b) in enumerate(zip([0, *kesimler], [*kesimler, 10000]))}


@given(bolumler())
def test_agirlik_gidis_donus(bp):
    """c1."""
    sonuc = vt.agirlik_bp({a: x / 10000 for a, x in bp.items()})
    assert sonuc == bp
    assert all(type(x) is int for x in sonuc.values())


@given(bolumler(), st.integers(1, 500), st.booleans())
def test_toplami_10000_olmayan_agirlik_reddedilir(bp, kayma, artir):
    """c2."""
    ilk = next(iter(bp))
    yeni = bp[ilk] + (kayma if artir else -kayma)
    assume(yeni > 0)
    bozuk = {**bp, ilk: yeni}
    with pytest.raises(vt.VeritabaniHatasi):
        vt.agirlik_bp({a: x / 10000 for a, x in bozuk.items()})


@given(bolumler(), st.sampled_from([Fraction(1, 2), Fraction(1, 3), Fraction(1, 4), Fraction(1, 7), Fraction(9, 10)]))
def test_tam_baz_puana_denk_gelmeyen_agirlik_reddedilir(bp, kesir):
    """c3: yuvarlama yapılmaz."""
    ilk = next(iter(bp))
    agirliklar = {a: x / 10000 for a, x in bp.items()}
    agirliklar[ilk] = float((bp[ilk] + kesir) / 10000)
    with pytest.raises(vt.VeritabaniHatasi):
        vt.agirlik_bp(agirliklar)


@pytest.mark.parametrize("agirliklar", [{"a": 0.0, "b": 1.0}, {"a": -0.25, "b": 1.25}])
def test_sifir_ya_da_eksi_agirlik_reddedilir(agirliklar):
    """c4."""
    with pytest.raises(vt.VeritabaniHatasi):
        vt.agirlik_bp(agirliklar)


# --- D1: noktalı girdinin iletisi (kabul/ret kararı değişmez) ----------------


def _eski_ondalik_coz(metin, ondalik):
    """D1'den önceki ondalik_coz'un birebir kopyası (yalnızca karşılaştırma için)."""
    metin = (metin or "").strip()
    if "." in metin:
        raise vt.GirdiHatasi("nokta")
    eslesme = re.compile(r"^([0-9]+)(?:,([0-9]+))?$").match(metin)
    if not eslesme:
        raise vt.GirdiHatasi("sayı değil")
    tam, kesir = eslesme.group(1), eslesme.group(2) or ""
    if len(kesir) > ondalik:
        raise vt.GirdiHatasi("ondalık")
    return int(tam) * 10**ondalik + int(kesir.ljust(ondalik, "0") or 0)


@pytest.mark.parametrize("metin, beklenen", [
    ("2.926", "'2.926': Nokta binlik ayırıcı gibi görünüyor. Binlikse 2926, ondalıksa 2,926 yazın."),
    (" 12.500 ", "'12.500': Nokta binlik ayırıcı gibi görünüyor. Binlikse 12500, ondalıksa 12,500 yazın."),
    ("1.234.567", "'1.234.567': Nokta binlik ayırıcı gibi görünüyor. Binlikse 1234567 yazın."),
    ("1.234,56", "'1.234,56': Nokta binlik ayırıcı gibi görünüyor. Binlikse 1234,56 yazın."),
    ("2.75", "'2.75': ondalık ayırıcı olarak virgül kullanın, nokta kullanmayın (örnek: 2,75)."),
    ("1234.567", "'1234.567': ondalık ayırıcı olarak virgül kullanın, nokta kullanmayın (örnek: 2,75)."),
    ("1.2345", "'1.2345': ondalık ayırıcı olarak virgül kullanın, nokta kullanmayın (örnek: 2,75)."),
])
@pytest.mark.parametrize("coz", [vt.tutar_coz, vt.fiyat_coz, vt.miktar_coz])
def test_d1_noktali_girdi_iletisi(coz, metin, beklenen):
    with pytest.raises(vt.GirdiHatasi) as hata:
        coz(metin)
    assert str(hata.value) == beklenen


_BINLIK_GIBI = st.from_regex(r"\A[0-9]{1,3}(\.[0-9]{3}){1,3}(,[0-9]{1,9})?\Z")


@pytest.mark.parametrize("ondalik", [0, 2, 4, 8])
@given(metin=st.one_of(st.text(alphabet="0123456789,. \t+-a٣", max_size=16), _BINLIK_GIBI, st.text(max_size=8)))
def test_d1_kabul_ret_kumesi_degismedi(ondalik, metin):
    """D1 yalnızca iletiyi değiştirir: her metin için yeni fonksiyon eskisiyle aynı değeri verir ya da ikisi de
    GirdiHatasi ile reddeder."""
    try:
        eski = _eski_ondalik_coz(metin, ondalik)
    except vt.GirdiHatasi:
        with pytest.raises(vt.GirdiHatasi):
            vt.ondalik_coz(metin, ondalik)
        return
    assert vt.ondalik_coz(metin, ondalik) == eski
