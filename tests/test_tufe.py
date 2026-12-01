"""tufe.py: tek reel kural (dönem eşleme + yayın kapısı).

- Geleceğe bakmaz: sonuç yalnızca hesap tarihinde yayımlanmış TÜFE satırlarına bağlıdır (Hypothesis, uydurma seri).
- Yayımlanmış ayda o ayın TÜFE'si; yayımlanmamış ayda reel değer yok (NaN) ve geçici = TÜFE'si bekleniyor.
  Son yayımlanan TÜFE kullanılmaz (o ayın enflasyonunu sıfır saymak olurdu; tasarım turu 2).
- Yerelde data/ varsa plan §4 tablosunun B sütununu üretir (CI'da data/ yoktur, test atlanır).
"""

import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

import config
import tufe


def seri(baslangic_ay, degerler):
    """Ay sonu indeksli uydurma TÜFE serisi."""
    aylar = pd.period_range(baslangic_ay, periods=len(degerler), freq="M")
    return pd.Series(degerler, index=aylar.to_timestamp(how="end").normalize(), dtype=float)


def test_yayin_tarihi():
    assert tufe.yayin_tarihi(pd.Period("2026-10", "M")) == pd.Timestamp("2026-11-05")
    assert tufe.yayin_tarihi("2026-12-15") == pd.Timestamp("2027-01-05")
    assert config.TUFE_YAYIN_GUNU == 5


def test_yayin_kapisi_ve_gecici():
    t = seri("2026-08", [10.0, 11.0, 12.0])  # Ağustos, Eylül, Ekim
    tarihler = ["2026-09-15", "2026-10-31", "2026-11-26", "2026-07-31"]
    once = tufe.reel_carpan(tarihler, t, "2026-11-04")  # Ekim henüz yayımlanmadı
    assert once["tufe"].iloc[0] == 11.0
    assert np.isnan(once["tufe"].iloc[1]) and np.isnan(once["tufe"].iloc[2])  # bekleniyor: değer yok
    assert list(once["gecici"].iloc[:3]) == [False, True, True]
    assert once["tufe_ayi"].iloc[1] is pd.NaT
    assert np.isnan(once["tufe"].iloc[3]) and not once["gecici"].iloc[3]  # seriden önceki ay: hiç yok
    sonra = tufe.reel_carpan(tarihler, t, "2026-11-05")  # Ekim yayımlandı
    assert list(sonra["tufe"].iloc[:2]) == [11.0, 12.0]
    assert np.isnan(sonra["tufe"].iloc[2])
    assert list(sonra["gecici"].iloc[:3]) == [False, False, True]


def test_son_yayimlanan_ay_sonu():
    t = seri("2026-08", [10.0, 11.0, 12.0])
    assert tufe.son_yayimlanan_ay_sonu(t, "2026-11-04") == date(2026, 9, 30)
    assert tufe.son_yayimlanan_ay_sonu(t, "2026-11-05") == date(2026, 10, 31)
    assert tufe.son_yayimlanan_ay_sonu(t, "2026-08-31") is None


def test_boslukta_reel_yok():
    t = seri("2026-01", [10.0, 11.0, 12.0]).drop(pd.Timestamp("2026-02-28"))
    sonuc = tufe.reel_carpan(["2026-02-10"], t, "2026-12-01")
    assert np.isnan(sonuc["tufe"].iloc[0]) and not sonuc["gecici"].iloc[0]


def test_gecici_notu():
    assert tufe.gecici_notu("2026-11-26", "2026-11-26") == "Kasım TÜFE'si 5 Aralık'ta"
    # Yayın günü yeni yılda: yıl yazılır ve ek yıla gelir
    assert tufe.gecici_notu("2026-12-10", "2026-12-10") == "Aralık TÜFE'si 5 Ocak 2027'de"
    assert "veride yok" in tufe.gecici_notu("2026-10-20", "2026-11-10")


def test_tufe_oku_bozuk_seri(tmp_path):
    yol = tmp_path / "t.csv"
    yol.write_text("Date,Deger\n2026-01-01,10\n2026-01-01,11\n", encoding="utf-8")
    with pytest.raises(tufe.TufeHatasi):
        tufe.tufe_oku(str(yol))
    yol.write_text("Date,Deger\n2026-01-01,10\n2026-02-01,0\n", encoding="utf-8")
    with pytest.raises(tufe.TufeHatasi):
        tufe.tufe_oku(str(yol))


GUN0 = date(2018, 1, 1)


@st.composite
def senaryo(draw):
    ilk_ay = draw(st.integers(0, 60))
    ay_sayisi = draw(st.integers(1, 48))
    degerler = draw(st.lists(st.floats(1.0, 1000.0, allow_nan=False), min_size=ay_sayisi, max_size=ay_sayisi))
    baslangic = pd.Period("2018-01", "M") + ilk_ay
    gunler = draw(st.lists(st.integers(0, 3000), min_size=1, max_size=20))
    hesap = draw(st.integers(0, 3000))
    carpanlar = draw(st.lists(st.floats(0.5, 2.0), min_size=ay_sayisi, max_size=ay_sayisi))
    return (seri(baslangic, degerler), [GUN0 + timedelta(days=g) for g in gunler], GUN0 + timedelta(days=hesap),
            carpanlar)


@given(senaryo())
def test_gelecege_bakmaz(s):
    t, tarihler, hesap, carpanlar = s
    tam = tufe.reel_carpan(tarihler, t, hesap)
    yayinda = [tufe.yayin_tarihi(a) <= pd.Timestamp(hesap) for a in t.index]
    # Hesap tarihinden sonra yayımlanan satırları silmek ya da değiştirmek sonucu değiştirmez
    kesik = tufe.reel_carpan(tarihler, t[yayinda], hesap)
    degisik = t.copy()
    for i, yayimlandi in enumerate(yayinda):
        if not yayimlandi:
            degisik.iloc[i] *= carpanlar[i]
    degismis = tufe.reel_carpan(tarihler, degisik, hesap)
    for diger in (kesik, degismis):
        pd.testing.assert_frame_equal(tam, diger)


@given(senaryo())
def test_kural_tanimi(s):
    t, tarihler, hesap, _ = s
    sonuc = tufe.reel_carpan(tarihler, t, hesap)
    aylik = pd.Series(t.to_numpy(), index=t.index.to_period("M"))
    for tarih, satir in sonuc.iterrows():
        ay = tarih.to_period("M")
        yayimlandi = ay in aylik.index and tufe.yayin_tarihi(ay) <= pd.Timestamp(hesap)
        if satir["gecici"]:
            # Bekleniyor: yayımlanmamış, reel değer yok
            assert not yayimlandi
            assert np.isnan(satir["tufe"]) and satir["tufe_ayi"] is pd.NaT
        elif not np.isnan(satir["tufe"]):
            assert yayimlandi and satir["tufe"] == aylik[ay]


def test_reel_kesit_onek_ve_hata():
    t = seri("2026-08", [10.0, 11.0, 12.0])
    gunler = pd.to_datetime(["2026-08-31", "2026-09-15", "2026-10-30", "2026-11-03"])
    s = pd.Series([1.0, 2.0, 3.0, 4.0], index=gunler)
    reel, carpan = tufe.reel_kesit(s, t, "2026-11-05")  # Ekim yayımlandı, Kasım bekliyor
    assert list(reel.index) == list(gunler[:3])
    assert list(reel) == [1.0 / 10, 2.0 / 11, 3.0 / 12]
    assert list(carpan["tufe"]) == [10.0, 11.0, 12.0] and not carpan["gecici"].any()
    bos, bos_carpan = tufe.reel_kesit(s.iloc[3:], t, "2026-11-05")
    assert bos.empty and bos_carpan.empty
    with pytest.raises(tufe.TufeHatasi):  # seri TÜFE'den önce başlıyor
        tufe.reel_kesit(pd.Series([1.0], index=pd.to_datetime(["2026-07-31"])), t, "2026-11-05")
    with pytest.raises(tufe.TufeHatasi):  # ay boşluğu
        tufe.reel_kesit(s, t.drop(pd.Timestamp("2026-09-30")), "2026-11-05")


@given(senaryo())
def test_reel_kesit_kurali_ve_gelecege_bakmaz(s):
    t, tarihler, hesap, carpanlar = s
    gunler = pd.DatetimeIndex(sorted(set(pd.to_datetime(tarihler))))
    deger = pd.Series(np.arange(1.0, len(gunler) + 1), index=gunler)
    carpan = tufe.reel_carpan(gunler, t, hesap)
    if (carpan["tufe"].isna() & ~carpan["gecici"]).any():
        with pytest.raises(tufe.TufeHatasi):
            tufe.reel_kesit(deger, t, hesap)
        return
    reel, kesit_carpan = tufe.reel_kesit(deger, t, hesap)
    gecerli = carpan["tufe"].notna().to_numpy()
    assert list(reel.index) == list(gunler[gecerli])
    np.testing.assert_allclose(reel.to_numpy(), deger[gecerli].to_numpy() / carpan["tufe"][gecerli].to_numpy())
    # Geçerli günler önektir; sonrası yalnızca geçici
    assert carpan["gecici"].to_numpy()[~gecerli].all()
    assert gecerli.sum() == 0 or gecerli[: gecerli.sum()].all()
    degisik = t.copy()
    for i, ay in enumerate(t.index):
        if tufe.yayin_tarihi(ay) > pd.Timestamp(hesap):
            degisik.iloc[i] *= carpanlar[i]
    pd.testing.assert_series_equal(reel, tufe.reel_kesit(deger, degisik, hesap)[0])


# --- Plan §4, B sütunu (yalnızca yerelde, data/ varsa) ---------------------------------------------------------

EGRI = os.path.join(config.PORTFOY_KLASORU, "egriler_2006.csv")
TUFE_DOSYASI = config.evds_dosya_yolu("tufe")
VERI_VAR = os.path.isfile(EGRI) and os.path.isfile(TUFE_DOSYASI)


@pytest.mark.skipif(not VERI_VAR, reason="data/ yok (CI); plan §4 B sütunu yalnızca yerelde denetlenir")
def test_plan_b_sutunu():
    from portfoy_backtest import dusus_bilgisi

    hesap = pd.Timestamp("2026-11-05")
    t = tufe.tufe_oku(TUFE_DOSYASI)
    egri = pd.read_csv(EGRI, index_col="Date", parse_dates=True, usecols=["Date", "P10|yok|yillik"])
    egri = egri["P10|yok|yillik"].dropna().loc[:hesap]
    carpan = tufe.reel_carpan(egri.index, t, hesap)
    # TÜFE'si bekleyen günler (Kasım'ın ilk 4 iş günü) reel hesaba girmez; seri 30.10.2026'da biter
    assert int(carpan["gecici"].sum()) == 4
    gecerli = carpan["tufe"].notna().to_numpy()
    egri, carpan = egri[gecerli], carpan[gecerli]
    assert str(egri.index[-1].date()) == "2026-10-30"
    yil = (egri.index[-1] - egri.index[0]).days / 365.25
    nominal = (egri.iloc[-1] / egri.iloc[0]) ** (1 / yil) - 1
    enflasyon = (carpan["tufe"].iloc[-1] / carpan["tufe"].iloc[0]) ** (1 / yil) - 1
    reel_cagr = ((1 + nominal) / (1 + enflasyon) - 1) * 100
    # Önceki kuralda (son yayımlanan TÜFE ile, Kasım günleri dahil) 5,77 idi
    assert round(reel_cagr, 2) == 5.68

    # Ay sonu: ayın son portföy günü, TÜFE'si yayımlanmış son aya kadar
    son_ay = tufe.yayimlanmis(t, hesap).index[-1]
    ay_sonu = egri.groupby(egri.index.to_period("M")).tail(1)
    ay_sonu = ay_sonu[ay_sonu.index.to_period("M") <= son_ay]
    dusus, tepe, dip, _ = dusus_bilgisi(ay_sonu / tufe.reel_carpan(ay_sonu.index, t, hesap)["tufe"].to_numpy())
    assert round(dusus, 2) == -27.67
    assert (str(tepe), str(dip)) == ("2021-11-30", "2022-06-30")

    gunluk, tepe, _, _ = dusus_bilgisi(egri / carpan["tufe"].to_numpy())
    assert round(gunluk, 2) == -32.14
    assert str(tepe) == "2021-12-17"


@pytest.mark.skipif(not VERI_VAR, reason="data/ yok (CI); backtest fonksiyonları yalnızca yerelde denetlenir")
def test_plan_b_sutunu_backtest_fonksiyonlariyla():
    """Aynı sayılar backtest ve özet fonksiyonlarıyla (tek kural): P10 5,68 / −27,67 / −32,14; P4 7,34; P7 7,89."""
    import portfoy_backtest as pb
    import portfoy_ozet

    t = tufe.tufe_oku(TUFE_DOSYASI)
    egriler = pd.read_csv(EGRI, index_col="Date", parse_dates=True)
    beklenen = {"P10": 5.68, "P4": 7.34, "P7": 7.89}
    for ad, reel in beklenen.items():
        egri = egriler[f"{ad}|yok|yillik"].dropna()
        hesap = egri.index[-1]
        assert str(hesap.date()) == "2026-11-05"
        olcum = pb.donem_olc(egri, egri * 0, pb.YILLIK_GOZLEM_HAFTA_ICI, None, None, t, hesap)
        assert round(olcum["reel_cagr_yuzde"], 2) == reel, ad
        assert str(olcum["reel_son_gun"]) == "2026-10-30"
    dusus = portfoy_ozet.reel_dusus_olc("P10", "2006", t, pd.Timestamp("2026-11-05"))
    assert round(dusus["ay_sonu"][0], 2) == -27.67
    assert (str(dusus["ay_sonu"][1]), str(dusus["ay_sonu"][2])) == ("2021-11-30", "2022-06-30")
    assert round(dusus["gunluk"][0], 2) == -32.14
    assert (str(dusus["gunluk"][1]), str(dusus["gunluk"][2])) == ("2021-12-17", "2022-07-05")


@pytest.mark.skipif(not VERI_VAR, reason="data/ yok (CI)")
def test_tam_yillar_eski_kuralla_esit():
    """2007–2025 yıllık reel getiri, önceki kuralla (en yakın ay sonunun TÜFE'si) aynı (tolerans 1e-9)."""
    import portfoy_backtest as pb

    t = tufe.tufe_oku(TUFE_DOSYASI)
    egriler = pd.read_csv(EGRI, index_col="Date", parse_dates=True)

    def eski(tarih):
        return t.iloc[t.index.get_indexer([tarih], method="nearest")[0]]

    for ad in ("P10", "P4", "P7"):
        egri = egriler[f"{ad}|yok|yillik"].dropna()
        yeni = pb.yillik_reel_serisi(egri, t, egri.index[-1])
        for yil in range(2007, 2026):
            son = egri[egri.index.year == yil].index[-1]
            onceki = egri[egri.index.year == yil - 1].index[-1]
            eski_reel = (egri[son] / egri[onceki]) / (eski(son) / eski(onceki)) - 1
            assert abs(yeni.at[yil, "reel"] - eski_reel) < 1e-9, (ad, yil)
