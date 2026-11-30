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
