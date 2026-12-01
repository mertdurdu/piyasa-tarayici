"""Backtest'lerde tek TÜFE kuralı (Parça 0, plan §3.6).

Bütün reel ölçüler tufe.reel_kesit üzerinden: değer kendi ayının TÜFE'siyle bölünür, TÜFE'si hesap tarihinde
yayımlanmamış sondaki günler düşer. Hesap tarihi koşunun takvim bitişidir (bugüne bağlı değil).
CI'da data/ yoktur: testler uydurma eğri ve uydurma TÜFE ile çalışır (yerel data/ testi test_tufe.py'de).
Vergi matrahı endekslemesi (arac_maliyet.tufe_ay) ayrı kuraldır; değerleri aşağıda önceki sürümün sonucuyla
sabitlenir.
"""

import ast
import copy
import inspect
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

import analiz_saglamlik
import arac_maliyet as am
import mevduat_dogrulama
import portfoy_backtest as pb
import portfoy_ozet
import tufe
from backtest import dusus_bilgisi

KOK = Path(__file__).resolve().parent.parent


def tufe_serisi(baslangic_ay, degerler):
    """Ay sonu indeksli uydurma TÜFE serisi."""
    aylar = pd.period_range(baslangic_ay, periods=len(degerler), freq="M")
    return pd.Series(degerler, index=aylar.to_timestamp(how="end").normalize(), dtype=float)


def uydurma_egri(baslangic, gun_sayisi, tohum):
    """Hafta içi takvimde pozitif, rastgele yürüyüşlü uydurma eğri."""
    gunler = pd.bdate_range(baslangic, periods=gun_sayisi)
    adimlar = np.random.default_rng(tohum).normal(0.0004, 0.012, gun_sayisi)
    adimlar[0] = 0.0
    return pd.Series(np.exp(np.cumsum(adimlar)), index=gunler)


def uydurma_tufe(baslangic_ay, ay_sayisi, tohum):
    """Artan uydurma aylık TÜFE."""
    artis = np.random.default_rng(tohum).uniform(-0.005, 0.06, ay_sayisi)
    return tufe_serisi(baslangic_ay, 100 * np.cumprod(1 + artis))


@st.composite
def senaryo(draw):
    """Uydurma eğri, TÜFE ve hesap tarihi. TÜFE eğriden önce başlar; son ayı eğrinin sonundan ±birkaç ay."""
    gun_sayisi = draw(st.integers(300, 900))
    egri = uydurma_egri("2018-01-02", gun_sayisi, draw(st.integers(0, 2**32 - 1)))
    son_ay = egri.index[-1].to_period("M") + draw(st.integers(-8, 3))
    ay_sayisi = (son_ay - pd.Period("2017-06", "M")).n + 1
    t = uydurma_tufe("2017-06", ay_sayisi, draw(st.integers(0, 2**32 - 1)))
    hesap = egri.index[-1] + pd.Timedelta(days=draw(st.integers(0, 40)))
    carpanlar = draw(st.lists(st.floats(0.5, 2.0), min_size=ay_sayisi, max_size=ay_sayisi))
    return egri, t, hesap, carpanlar


def olc(egri, t, hesap):
    return pb.donem_olc(egri, egri * 0, 261, None, None, t, hesap)


# 1. Tek kural -------------------------------------------------------------------------------------------------

@given(senaryo())
def test_reel_olculer_reel_kesit_ile_ayni(s):
    egri, t, hesap, _ = s
    reel, carpan = tufe.reel_kesit(egri, t, hesap)
    sonuc = olc(egri, t, hesap)
    assert sonuc["reel_hesap_tarihi"] == hesap.date()
    if len(reel) < 2 or (reel.index[-1] - reel.index[0]).days < pb.EN_KISA_DONEM_GUN:
        # Reel dönem kısa: satır düşmez, reel sütunlar boş, nominal kalır
        assert np.isnan(sonuc["reel_cagr_yuzde"]) and np.isnan(sonuc["yillik_enflasyon_yuzde"])
        assert not np.isnan(sonuc["cagr_yuzde"])
        return
    yil = (reel.index[-1] - reel.index[0]).days / 365.25
    beklenen = ((reel.iloc[-1] / reel.iloc[0]) ** (1 / yil) - 1) * 100
    assert sonuc["reel_cagr_yuzde"] == pytest.approx(beklenen, rel=1e-9, abs=1e-9)
    assert sonuc["reel_son_gun"] == reel.index[-1].date()
    # Aynı satırda (1 + reel dönem nominal) / (1 + enflasyon) = 1 + reel
    oran = (1 + sonuc["reel_donem_nominal_cagr_yuzde"] / 100) / (1 + sonuc["yillik_enflasyon_yuzde"] / 100) - 1
    assert oran * 100 == pytest.approx(sonuc["reel_cagr_yuzde"], abs=1e-9)

    yillik = pb.yillik_reel_serisi(egri, t, hesap)
    pd.testing.assert_series_equal(yillik["reel"], pb.yillik_getiri_serisi(reel), check_names=False,
                                   check_index_type=False, rtol=1e-9)
    assert sonuc["en_kotu_reel_yil"] == int(yillik["reel"].idxmin())

    dusus = portfoy_ozet.reel_dusus_hesapla(egri, t, hesap)
    assert dusus["gunluk"] == dusus_bilgisi(reel)
    assert dusus["ay_sonu"] == dusus_bilgisi(reel.groupby(reel.index.to_period("M")).tail(1))
    assert dusus["son_gun"] == reel.index[-1].date()


# 2. Geleceğe bakmaz -------------------------------------------------------------------------------------------

def _esit(a, b):
    if isinstance(a, dict):
        assert a.keys() == b.keys()
        for k in a:
            _esit(a[k], b[k])
    elif isinstance(a, pd.DataFrame):
        pd.testing.assert_frame_equal(a, b)
    elif isinstance(a, float) and np.isnan(a):
        assert isinstance(b, float) and np.isnan(b)
    else:
        assert a == b


@given(senaryo())
def test_gelecege_bakmaz(s):
    egri, t, hesap, carpanlar = s
    yayinda = np.array([tufe.yayin_tarihi(a) <= hesap for a in t.index])
    if not yayinda.any():
        return

    def hepsi(seri):
        try:
            return {"olc": olc(egri, seri, hesap), "yillik": pb.yillik_reel_serisi(egri, seri, hesap),
                    "dusus": portfoy_ozet.reel_dusus_hesapla(egri, seri, hesap)}
        except tufe.TufeHatasi as hata:
            return {"hata": str(hata)}

    tam = hepsi(t)
    degisik = t.copy()
    degisik[~yayinda] *= np.array(carpanlar)[~yayinda]
    # H'den sonra yayımlanan satırları silmek ya da değiştirmek sonucu değiştirmez
    _esit(tam, hepsi(t[yayinda]))
    _esit(tam, hepsi(degisik))


# 3. Yayımlanmamış ayın günleri düşer --------------------------------------------------------------------------

def test_yayimlanmamis_ayin_gunleri_duser():
    egri = uydurma_egri("2019-01-01", 600, 7)  # 2021-04-19'da biter
    t = uydurma_tufe("2018-01", 39, 3)  # 2021-03'e kadar
    hesap = egri.index[-1]  # Mart TÜFE'si 5 Nisan'da yayımlandı; Nisan günleri bekliyor
    once = olc(egri, t, hesap)
    son_mart = egri.loc[:"2021-03-31"].index[-1]
    assert once["reel_son_gun"] == son_mart.date()
    assert once["bitis"] == egri.index[-1].date()

    bozuk = egri.copy()
    bozuk[bozuk.index > son_mart] *= 3
    sonra = olc(bozuk, t, hesap)
    for anahtar in ("reel_cagr_yuzde", "yillik_enflasyon_yuzde", "reel_donem_nominal_cagr_yuzde",
                    "en_kotu_reel_yil_getiri_yuzde"):
        assert sonra[anahtar] == once[anahtar]
    assert sonra["cagr_yuzde"] != once["cagr_yuzde"]
    assert (portfoy_ozet.reel_dusus_hesapla(bozuk, t, hesap)
            == portfoy_ozet.reel_dusus_hesapla(egri, t, hesap))

    # 4 Nisan'da Mart TÜFE'si henüz yayımlanmadı: reel dönem Şubat'ta biter
    erken = olc(egri.loc[:"2021-04-02"], t, pd.Timestamp("2021-04-04"))
    assert erken["reel_son_gun"] == egri.loc[:"2021-02-28"].index[-1].date()


def test_yillik_satirlari_kismi_yil_reel_son_gun():
    egri = uydurma_egri("2019-01-01", 600, 11)
    t = uydurma_tufe("2018-01", 39, 5)
    satirlar = pb.yillik_satirlari({"portfoy": "X"}, egri, t, egri.index[-1])
    son = satirlar[-1]
    assert son["yil"] == 2021 and son["kismi"]
    assert son["reel_son_gun"] == egri.loc[:"2021-03-31"].index[-1].date()
    assert all(s["reel_son_gun"] is None for s in satirlar[:-1])
    # 2021 nominal getiri son veri gününe kadar, reel getiri Mart sonuna kadar
    nominal_2021 = egri.iloc[-1] / egri.loc[:"2020-12-31"].iloc[-1] - 1
    assert son["getiri_yuzde"] == pytest.approx(nominal_2021 * 100, rel=1e-12)


# 4. Hesap tarihi belirlenimci ---------------------------------------------------------------------------------

@pytest.mark.parametrize("fonk", [pb.donem_olc, pb.yillik_reel_serisi, pb.yillik_satirlari,
                                  portfoy_ozet.reel_dusus_hesapla, portfoy_ozet.reel_dusus_olc, tufe.reel_kesit,
                                  am.olc, am.iki_kosu, am.reel_kesim_gunu])
def test_hesap_tarihi_zorunlu_ve_bugune_bagli_degil(fonk):
    parametre = inspect.signature(fonk).parameters["hesap_tarihi"]
    assert parametre.default is inspect.Parameter.empty
    kaynak = inspect.getsource(fonk)
    assert not re.search(r"\b(today|now|utcnow)\(", kaynak)


def test_hesap_tarihi_takvim_bitisi():
    gunler = pd.bdate_range("2020-01-01", periods=50)
    veriler = {"a": pd.DataFrame({"fiyat_tl": 1.0}, index=gunler),
               "b": pd.DataFrame({"fiyat_tl": 1.0}, index=gunler[:45])}
    dolar = pd.Series(1.0, index=gunler[:48])
    assert pb.hesap_tarihi(veriler, dolar) == gunler[44]
    assert pb.portfoy_takvimi({"a": 1.0}, veriler, dolar, gunler[0])[-1] == gunler[44]


# 5. Aralık/Aralık ve eski kuralla tam yıl eşitliği ------------------------------------------------------------

def _eski_kural_en_yakin_ay_sonu(t, tarih):
    """Önceki backtest kuralı (yalnızca bu regresyon testinde): tarihe en yakın ay sonunun TÜFE'si."""
    return t.iloc[t.index.get_indexer([tarih], method="nearest")[0]]


def test_aralik_aralik_ve_eski_kuralla_tam_yillar_esit():
    egri = uydurma_egri("2010-01-04", 1500, 21)  # 2015-09'a kadar
    t = uydurma_tufe("2009-06", 80, 9)
    hesap = egri.index[-1]
    yillik = pb.yillik_reel_serisi(egri, t, hesap)
    for yil in range(2011, 2015):
        son = egri[egri.index.year == yil].index[-1]
        onceki = egri[egri.index.year == yil - 1].index[-1]
        aralik = t[f"{yil}-12-31"] / t[f"{yil - 1}-12-31"]
        beklenen = (egri[son] / egri[onceki]) / aralik - 1
        assert yillik.at[yil, "reel"] == pytest.approx(beklenen, rel=1e-12)
        eski_tufe = _eski_kural_en_yakin_ay_sonu(t, son) / _eski_kural_en_yakin_ay_sonu(t, onceki) - 1
        eski = (egri[son] / egri[onceki]) / (1 + eski_tufe) - 1
        assert abs(yillik.at[yil, "reel"] - eski) < 1e-9
    # İlk yılın tabanı kendi ayının (Ocak 2010) TÜFE'siyle bölünür
    ilk = egri.index[0]
    son_2010 = egri[egri.index.year == 2010].index[-1]
    assert yillik.at[2010, "tufe"] == pytest.approx(t["2010-12-31"] / t["2010-01-31"] - 1, rel=1e-12)
    assert ilk.month == 1 and son_2010.month == 12


# 6. Hata yolları ----------------------------------------------------------------------------------------------

def test_tufe_boslugunda_hata():
    egri = uydurma_egri("2019-01-01", 500, 1)
    t = uydurma_tufe("2018-01", 40, 2).drop(pd.Timestamp("2020-02-29"))
    with pytest.raises(tufe.TufeHatasi):
        olc(egri, t, egri.index[-1])
    with pytest.raises(tufe.TufeHatasi):
        portfoy_ozet.reel_dusus_hesapla(egri, t, egri.index[-1])


def test_egri_tufeden_once_baslarsa_hata():
    egri = uydurma_egri("2019-01-01", 500, 1)
    t = uydurma_tufe("2019-03", 30, 2)
    with pytest.raises(tufe.TufeHatasi):
        olc(egri, t, egri.index[-1])
    with pytest.raises(tufe.TufeHatasi):
        pb.yillik_reel_serisi(egri, t, egri.index[-1])


def test_reel_kesit_sirasiz_seride_hata():
    egri = uydurma_egri("2019-01-01", 50, 1)
    with pytest.raises(tufe.TufeHatasi):
        tufe.reel_kesit(egri.iloc[::-1], uydurma_tufe("2018-01", 30, 2), egri.index[-1])


# 7. Eski yollar yok -------------------------------------------------------------------------------------------

def test_eski_fonksiyonlar_kaldirildi():
    assert not hasattr(pb, "tufe_degeri")
    assert not hasattr(pb, "tufe_oku")
    assert not hasattr(pb, "yillik_tufe_serisi")
    assert not hasattr(portfoy_ozet, "yayimlanmis_tufe")
    assert not hasattr(mevduat_dogrulama, "elle_tufe")


ESKI_ADLAR = re.compile(
    r"\bpb\.tufe_oku\b|\bportfoy_backtest\.tufe_oku\b|\btufe_degeri\b|\byayimlanmis_tufe\b|\belle_tufe\b"
    r"|\byillik_tufe_serisi\b"
)


def _kaynaklar():
    return {yol.name: yol.read_text(encoding="utf-8") for yol in sorted(KOK.glob("*.py"))}


def test_kok_betiklerde_eski_adlar_gecmiyor():
    for ad, metin in _kaynaklar().items():
        assert not ESKI_ADLAR.search(metin), ad
        agac = ast.parse(metin)
        for dugum in ast.walk(agac):
            if isinstance(dugum, ast.ImportFrom) and dugum.module in ("portfoy_backtest", "portfoy_ozet"):
                adlar = {a.name for a in dugum.names}
                assert not adlar & {"tufe_oku", "tufe_degeri", "yayimlanmis_tufe"}, ad


def test_yontem_karsilastirmasi_yalnizca_analizde():
    """Eski 'yayımlanmış son TÜFE' yazımı yalnızca analiz_saglamlik içinde, yerel karşılaştırma olarak kalır."""
    for ad, metin in _kaynaklar().items():
        if ad != "analiz_saglamlik.py":
            assert "_karsilastirma_yayimlanmis_son_tufe" not in metin, ad
    t = tufe_serisi("2021-01", [10.0, 11.0, 12.0])
    tarihler = pd.DatetimeIndex(["2021-02-05", "2021-03-04", "2021-03-05"])
    degerler, aylar = analiz_saglamlik._karsilastirma_yayimlanmis_son_tufe(t, tarihler)
    # Ocak TÜFE'si 5 Şubat'ta, Şubat'ınki 5 Mart'ta yayımlanır; arada son yayımlanan kullanılır
    assert list(degerler) == [10.0, 10.0, 11.0]
    assert str(aylar.iloc[1].date()) == "2021-01-31"


# 8. Vergi endekslemesi değişmedi ve reel kurala bağlı değil ---------------------------------------------------

ETF_ENDEKSLI = am.arac("ETF", alis=0.004, satis=0.004, vergi=0.15, endeksleme=True)
LOT = 10.0


def _lot(tarih):
    return [{"adet": LOT, "maliyet": 100.0, "tarih": pd.Timestamp(tarih)}]


def test_vergi_endekslemesi_ayrisan_vakalar(tmp_path):
    """tufe_ay'ın reel_carpan'dan ayrıştığı vakalar önceki sürümün değerleriyle sabit.

    TÜFE dosyası tufe.tufe_oku ile okunur (backtest'lerin okuyucusu); değerler ve indeks aynı kalmalı.
    """
    yol = tmp_path / "tufe.csv"
    yol.write_text("Date,Deger\n2024-04-01,100\n2024-05-01,104\n2024-07-01,112\n2025-02-01,130\n", encoding="utf-8")
    t = tufe.tufe_oku(str(yol))
    assert list(t.index.strftime("%Y-%m-%d")) == ["2024-04-30", "2024-05-31", "2024-07-31", "2025-02-28"]

    # (a) ayın 1-4'ünde satış: Şubat TÜFE'si 3 Mart'ta henüz "yayımlanmamış"; vergi onu kullanır
    satis = pd.Timestamp("2025-03-03")
    assert np.isnan(tufe.reel_carpan([satis - pd.offsets.MonthEnd(1)], t, satis)["tufe"].iloc[0])
    assert am.fifo_vergi(_lot("2024-04-10"), LOT, 150.0, satis, ETF_ENDEKSLI, t) == pytest.approx(30.0, abs=1e-12)
    # (b) seri sonundan sonraki ayda satış: eldeki son aya düşer
    assert am.fifo_vergi(_lot("2024-04-10"), LOT, 150.0, pd.Timestamp("2025-06-15"), ETF_ENDEKSLI, t) == \
        pytest.approx(30.0, abs=1e-12)
    # (b) boşluklu ayda alış (Haziran yok): bir önceki ay (Mayıs) kullanılır
    assert am.tufe_ay(t, pd.Timestamp("2024-06-20")) == 104.0
    assert am.fifo_vergi(_lot("2024-06-20"), LOT, 150.0, pd.Timestamp("2025-03-20"), ETF_ENDEKSLI, t) == \
        pytest.approx(37.5, abs=1e-12)


def uydurma_arac_girdileri(tufe_son_ay="2024-12"):
    """P10 kovaları için uydurma fiyatlar (Ocak başı dengelemeli, kazançlı)."""
    gunler = pd.bdate_range("2022-12-01", "2025-01-15")
    x = np.arange(len(gunler))
    veriler = {
        "gram_altin": pd.DataFrame({"fiyat_tl": 100 * 1.0012 ** x}, index=gunler),
        "sp500": pd.DataFrame({"fiyat_tl": 50 * 1.0009 ** x * (1 + 0.05 * np.sin(x / 15))}, index=gunler),
        "bist100": pd.DataFrame({"fiyat_tl": 80 * 1.0015 ** x * (1 + 0.08 * np.cos(x / 20))}, index=gunler),
        "tl_mevduat": pd.DataFrame({"fiyat_tl": 1.0 * 1.0006 ** x}, index=gunler),
    }
    dolar = pd.Series(20 * 1.0004 ** x, index=gunler)
    aylar = pd.period_range("2022-06", tufe_son_ay, freq="M")
    t = pd.Series(100 * 1.03 ** np.arange(len(aylar)), index=aylar.to_timestamp(how="end").normalize())
    return veriler, dolar, gunler, t, gunler[0]


def arac_kumesi(endeksleme=True):
    etf = am.arac("ETF", alis=0.004, satis=0.004, vergi=0.15, endeksleme=endeksleme)
    return {"gram_altin": etf, "sp500": etf, "bist100": am.arac("fon", vergi=0.175), "tl_mevduat": am.arac("Mevduat")}


def test_endeksli_arac_kosusu_onceki_degerlerle_ayni():
    """Ocak başı satışlı, kazançlı, endeksli koşu: vergi, net son değer ve nominal CAGR önceki sürümle aynı."""
    veriler, dolar, kur, t, bas = uydurma_arac_girdileri()
    sonuc = am.arac_portfoy_calistir(arac_kumesi(), bas, veriler, dolar, kur, t)
    egri = sonuc["egri"]
    yil = (egri.index[-1] - egri.index[0]).days / 365.25
    cagr = ((sonuc["net_son"] / egri.iloc[0]) ** (1 / yil) - 1) * 100
    assert sonuc["vergi"] == pytest.approx(0.04178207440641969, rel=1e-12)
    assert sonuc["net_son"] == pytest.approx(1.6690054256526676, rel=1e-12)
    assert cagr == pytest.approx(27.264442144757584, rel=1e-12)
    assert sonuc["maliyet"] == pytest.approx(0.005884098946026064, rel=1e-12)
    assert sonuc["kalan_lot"] == 11
    # olc'un nominal CAGR'ı da aynı (reel kural nominal tarafa dokunmaz)
    tam, kesik = am.iki_kosu(arac_kumesi(), bas, veriler, dolar, kur, t, egri.index[-1])
    assert tam["vergi"] == sonuc["vergi"] and tam["net_son"] == sonuc["net_son"]
    assert am.olc(tam, kesik, t, egri.index[-1])["nominal_cagr"] == pytest.approx(cagr, rel=1e-12)


# 8b. Araç kesik koşusu ----------------------------------------------------------------------------------------

def _kayitli_kosu(monkeypatch, *args, **kwargs):
    """arac_portfoy_calistir'ı çalıştırır; her fifo_vergi çağrısını (lotların önceki durumuyla) kaydeder."""
    kayit = []
    asil = am.fifo_vergi

    def kaydedici(lotlar, adet, net_birim, tarih, tanim, t, tuket=False):
        kayit.append((tarih, adet, net_birim, tanim["ad"], tuket, copy.deepcopy(lotlar)))
        return asil(lotlar, adet, net_birim, tarih, tanim, t, tuket)

    monkeypatch.setattr(am, "fifo_vergi", kaydedici)
    sonuc = am.arac_portfoy_calistir(*args, **kwargs)
    monkeypatch.setattr(am, "fifo_vergi", asil)
    return sonuc, kayit


def test_kesik_kosu_tam_kosunun_o_gunku_durumu(monkeypatch):
    veriler, dolar, kur, t, bas = uydurma_arac_girdileri(tufe_son_ay="2024-10")
    araclar = arac_kumesi()
    hesap = dolar.index[-1]  # Ekim TÜFE'si yayımlandı, Kasım bekliyor
    tam, tam_kayit = _kayitli_kosu(monkeypatch, araclar, bas, veriler, dolar, kur, t, donem_sonu_sat=False)
    kesim = am.reel_kesim_gunu(tam["egri"], t, hesap)
    assert kesim == pd.Timestamp("2024-10-31")
    kisa_veri, kisa_dolar = am.kesik_girdiler(veriler, dolar, kesim)
    kesik, kesik_kayit = _kayitli_kosu(monkeypatch, araclar, bas, kisa_veri, kisa_dolar, kur, t, donem_sonu_sat=False)

    # Eğri kesim gününe kadar aynı; kesik koşunun net değeri (satmadan) tam koşunun o günkü değeri
    pd.testing.assert_series_equal(kesik["egri"], tam["egri"].loc[:kesim])
    assert kesik["net_son"] == pytest.approx(tam["egri"][kesim], rel=1e-12)
    # Vergi motorunun bütün çağrıları ve lot durumları kesime kadar aynı
    onceki = [k for k in tam_kayit if k[0] <= kesim]
    assert len(onceki) > 0 and any(k[4] for k in onceki)
    assert kesik_kayit == onceki
    # Kesik takvimde 31.10 yılın son günü: dengeleme kararı tetiklenir ama uygulama günü veride yok, aktarım yok
    assert not any(k[0] == kesim for k in kesik_kayit)
    assert kesik["vergi"] == pytest.approx(sum(
        asil_vergi for asil_vergi in [am.fifo_vergi(copy.deepcopy(k[5]), k[1], k[2], k[0], araclar_ad(araclar, k[3]), t)
                                      for k in kesik_kayit if k[4]]), rel=1e-12)


def araclar_ad(araclar, ad):
    """Kayıttaki araç adından araç tanımını bulur."""
    return next(tanim for tanim in araclar.values() if tanim["ad"] == ad)


def test_arac_reel_cagr_kesik_kosudan():
    veriler, dolar, kur, t, bas = uydurma_arac_girdileri(tufe_son_ay="2024-10")
    araclar = arac_kumesi()
    hesap = dolar.index[-1]
    tam, kesik = am.iki_kosu(araclar, bas, veriler, dolar, kur, t, hesap)
    assert kesik["egri"].index[-1] == pd.Timestamp("2024-10-31")
    sonuc = am.olc(tam, kesik, t, hesap)
    yil = (kesik["egri"].index[-1] - kesik["egri"].index[0]).days / 365.25
    nominal = (kesik["net_son"] / kesik["egri"].iloc[0]) ** (1 / yil) - 1
    enflasyon = (t["2024-10-31"] / t["2022-12-31"]) ** (1 / yil) - 1
    assert sonuc["reel_cagr"] == pytest.approx(((1 + nominal) / (1 + enflasyon) - 1) * 100, rel=1e-12)
    # Kesik koşu o gün satar: net değer vergi ve satış maliyeti düşülmüş, eğriden küçük
    assert kesik["net_son"] < kesik["egri"].iloc[-1]


def test_arac_reel_gelecege_bakmaz():
    """H'den sonra yayımlanan TÜFE satırları araç reel CAGR'ını değiştirmez.

    Vergi endekslemesi (tufe_ay) bilinen bir istisnadır ve bu işin kapsamı dışındadır (plan §3.1b);
    bu yüzden test endekslemesiz araçlarla yapılır.
    """
    veriler, dolar, kur, t, bas = uydurma_arac_girdileri(tufe_son_ay="2024-12")
    araclar = arac_kumesi(endeksleme=False)
    hesap = pd.Timestamp("2024-11-20")  # Ekim yayımlandı; Kasım ve Aralık satırları gelecekte
    veriler, dolar = am.kesik_girdiler(veriler, dolar, hesap)
    degisik = t.copy()
    degisik[degisik.index > pd.Timestamp("2024-10-31")] *= 1.7
    sonuclar = []
    for seri in (t, degisik, t.loc[:"2024-10-31"]):
        tam, kesik = am.iki_kosu(araclar, bas, veriler, dolar, kur, seri, hesap)
        sonuclar.append(am.olc(tam, kesik, seri, hesap))
    assert sonuclar[0] == sonuclar[1] == sonuclar[2]


def test_referans_hesap_tarihi_ayni_olmali(tmp_path, monkeypatch):
    yol = tmp_path / "sonuclar.csv"
    satir = {"calisma": "2006", "portfoy": "P10", "filtre": "yok", "dengeleme": "yillik", "donem": "tam",
             "cagr_yuzde": 20.0, "reel_cagr_yuzde": 5.0, "max_dd_yuzde": -20.0, "reel_hesap_tarihi": "2026-11-05"}
    pd.DataFrame([satir, {**satir, "calisma": "btc", "reel_cagr_yuzde": 9.0}]).to_csv(yol, index=False)
    monkeypatch.setattr(pb, "SONUC_DOSYASI", str(yol))
    assert am.referans_oku(pd.Timestamp("2026-11-05"))["reel_cagr"] == 5.0
    with pytest.raises(ValueError, match="reel hesap tarihi"):
        am.referans_oku(pd.Timestamp("2026-11-06"))
