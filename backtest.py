import os

import numpy as np
import pandas as pd

from config import (
    BACKTEST_KLASORU,
    ISLEM_MALIYETLERI,
    KUR_TICKER,
    MALIYET_CARPANLARI,
    TL_VARLIKLAR,
    gosterge_dosya_yolu,
)
from tl_donusum import ham_veri_oku, kur_bul

KURALLAR = ["TREND", "MOMENTUM", "TREND_MOMENTUM"]
SINYAL_TABANLARI = ["tl", "usd"]

# Sıklık adı -> pandas dönem kodu (None: her işlem günü kontrol edilir)
SIKLIKLAR = {"gunluk": None, "haftalik": "W", "aylik": "M"}

# Dönem adı, başlangıç ve bitiş (None: serinin başı veya sonu)
DONEMLER = [
    ("tam", None, None),
    ("2005-2015", "2005-01-01", "2015-12-31"),
    ("2016-2026", "2016-01-01", "2026-12-31"),
]

# Bundan kısa dönemlerde yıllık getiri anlamsız olduğu için ölçü üretilmez
EN_KISA_DONEM_GUN = 365

SONUC_DOSYASI = f"{BACKTEST_KLASORU}/sonuclar.csv"
EGRI_KLASORU = f"{BACKTEST_KLASORU}/egriler"


def kur_tarihi_bul(tarihler, usdtry):
    """Her t için kur olarak kullanılan USDTRY satırının tarihini döndürür."""
    kaynak = pd.DataFrame({"kur_tarihi": usdtry.index}, index=usdtry.index)
    birlesik = pd.merge_asof(
        pd.DataFrame(index=tarihler),
        kaynak,
        left_index=True,
        right_index=True,
        direction="forward",
        allow_exact_matches=False,
    )
    return birlesik["kur_tarihi"]


def veri_hazirla(varlik, usdtry):
    """Bir varlığın fiyat, kur ve sinyal verisini kendi takviminde tek tabloda toplar.

    Tablo, dört sinyalin (TL/USD trend ve momentum) hepsinin geçerli olduğu ilk
    günden başlar; böylece tüm kurallar aynı dönemde karşılaştırılır.
    """
    tl = pd.read_csv(gosterge_dosya_yolu(varlik["kod"], "tl"), index_col="Date", parse_dates=True)
    usd = pd.read_csv(gosterge_dosya_yolu(varlik["kod"], "usd"), index_col="Date", parse_dates=True)

    veri = pd.DataFrame(index=tl.index)
    veri["fiyat_tl"] = tl["Kapanis"]
    veri["kur"] = kur_bul(tl.index, usdtry)
    veri["kur_tarihi"] = kur_tarihi_bul(tl.index, usdtry)
    veri["fiyat_usd"] = veri["fiyat_tl"] / veri["kur"]
    veri["trend_tl"] = tl["Trend"]
    veri["momentum_tl"] = tl["Momentum_365g_Yuzde"]
    veri["trend_usd"] = usd["Trend"].reindex(tl.index)
    veri["momentum_usd"] = usd["Momentum_365g_Yuzde"].reindex(tl.index)
    return veri.dropna()


def sinyal_olustur(veri, kural, taban):
    """Kurala ve sinyal tabanına göre her gün için 'varlıkta ol' sinyalini döndürür."""
    trend = veri[f"trend_{taban}"] == "Üstü"
    momentum = veri[f"momentum_{taban}"] > 0
    if kural == "TREND":
        return trend
    if kural == "MOMENTUM":
        return momentum
    return trend & momentum


def kontrol_gunleri(tarihler, siklik):
    """Sinyalin değerlendirileceği günleri True yapan dizi döndürür.

    Haftanın veya ayın son işlem günü, varlığın kendi takviminden bulunur.
    İlk gün her zaman kontrol günüdür, çünkü başlangıç pozisyonu o gün belirlenir.
    """
    donem_kodu = SIKLIKLAR[siklik]
    if donem_kodu is None:
        return np.ones(len(tarihler), dtype=bool)

    gunler = pd.Series(tarihler, index=tarihler)
    son_gunler = gunler.groupby(tarihler.to_period(donem_kodu)).transform("max")
    kontrol = (son_gunler == gunler).to_numpy(copy=True)
    kontrol[0] = True
    return kontrol


def uygulama_satirlari(veri, kur_kullanir):
    """Her t satırındaki sinyalin hangi satırın kapanışında uygulanacağını döndürür.

    Normalde bu bir sonraki işlem günüdür. Sinyal fiyatı kurdan geliyorsa, o kur
    oluşmadan işlem yapılamaz: kripto Cuma ve Cumartesi fiyatı Pazartesi kurunu
    içerdiği için bu günlerin sinyali Pazartesi kapanışında uygulanır.
    """
    sonraki = np.arange(1, len(veri) + 1)
    if not kur_kullanir:
        return sonraki
    kur_satiri = veri.index.searchsorted(pd.DatetimeIndex(veri["kur_tarihi"]))
    return np.maximum(sonraki, kur_satiri)


def pozisyon_hesapla(sinyal, kontrol, uygulama):
    """Her günün kapanışından sonra elde tutulan pozisyonu döndürür (1 varlık, 0 dolar).

    Kontrol günündeki sinyal, uygulama satırının kapanışında işleme dönüşür.
    Aynı satıra birden çok karar düşerse en sonuncusu geçerlidir. İlk gün para
    dolardadır.
    """
    kararlar = pd.Series(sinyal.astype(float).to_numpy()[kontrol], index=uygulama[kontrol])
    kararlar = kararlar[~kararlar.index.duplicated(keep="last")]
    satirlar = kararlar.reindex(range(len(sinyal))).ffill().fillna(0.0)
    return pd.Series(satirlar.to_numpy(), index=sinyal.index)


def egri_hesapla(veri, pozisyon, maliyet):
    """Pozisyondan USD ve TL büyüme eğrilerini hesaplar (ikisi de 1'den başlar).

    Kapanışta alınan pozisyon, ertesi günün getirisini kazanır. Maliyet, pozisyonun
    değiştiği günün kapanışında düşülür. TL değeri, USD değeri çarpı kurdur; para
    ilk işlem kapanışına kadar beklediği için TL eğrisi o günün kuruna göre başlar.
    """
    gunluk_getiri = veri["fiyat_usd"].pct_change().fillna(0.0)
    degisim = pozisyon.diff().abs().fillna(0.0)
    usd = ((1 + pozisyon.shift(1).fillna(0.0) * gunluk_getiri) * (1 - degisim * maliyet)).cumprod()

    tl = usd * veri["kur"] / veri["kur"].iloc[1]
    tl.iloc[0] = 1.0
    return usd, tl


def dusus_bilgisi(egri):
    """En büyük düşüşü (yüzde) ve tepe, dip, toparlanma tarihlerini döndürür."""
    dusus = egri / egri.cummax() - 1
    if dusus.min() == 0:
        return 0.0, None, None, None

    dip = dusus.idxmin()
    tepe = egri.loc[:dip].idxmax()
    sonrasi = egri.loc[dip:]
    toparlanma = sonrasi[sonrasi >= egri[tepe]]
    toparlanma_tarihi = toparlanma.index[0].date() if len(toparlanma) else None
    return dusus.min() * 100, tepe.date(), dip.date(), toparlanma_tarihi


def donem_olc(egri, pozisyon, yillik_gozlem, baslangic, bitis):
    """Bir eğrinin verilen dönemdeki ölçülerini sözlük olarak döndürür.

    Dönem sürekli çalışan stratejinin bir dilimidir: taban değer, dönem öncesindeki
    son kapanıştır. Dönem bir yıldan kısaysa None döndürür.
    """
    tarihler = egri.index
    ilk = tarihler.searchsorted(pd.Timestamp(baslangic)) if baslangic else 0
    son = tarihler.searchsorted(pd.Timestamp(bitis), side="right") - 1 if bitis else len(tarihler) - 1
    taban = max(ilk - 1, 0)
    if son <= taban or (tarihler[son] - tarihler[taban]).days < EN_KISA_DONEM_GUN:
        return None

    parca = egri.iloc[taban : son + 1]
    yil = (parca.index[-1] - parca.index[0]).days / 365.25
    cagr = (parca.iloc[-1] / parca.iloc[0]) ** (1 / yil) - 1

    log_getiri = np.log(parca).diff().dropna()
    volatilite = log_getiri.std() * np.sqrt(yillik_gozlem)
    oran = cagr / volatilite if volatilite > 0 else np.nan

    degisim = pozisyon.diff().abs().fillna(0.0).iloc[taban + 1 : son + 1]
    tutulan = pozisyon.shift(1).fillna(0.0).iloc[taban + 1 : son + 1]

    max_dd, tepe, dip, toparlanma = dusus_bilgisi(parca)

    yillik_getiri = (1 + parca.pct_change().dropna()).groupby(parca.index[1:].year).prod() - 1
    kotu_yil = int(yillik_getiri.idxmin())
    kismi = (kotu_yil == parca.index[1].year and parca.index[1].month != 1) or (
        kotu_yil == parca.index[-1].year and parca.index[-1].month != 12
    )

    return {
        "baslangic": parca.index[0].date(),
        "bitis": parca.index[-1].date(),
        "yil": yil,
        "cagr_yuzde": cagr * 100,
        "max_dd_yuzde": max_dd,
        "dd_tepe": tepe,
        "dd_dip": dip,
        "dd_toparlanma": toparlanma,
        "yillik_vol_yuzde": volatilite * 100,
        "getiri_vol": oran,
        "yillik_islem": degisim.sum() / yil,
        "varlikta_yuzde": tutulan.mean() * 100,
        "en_kotu_yil": kotu_yil,
        "en_kotu_yil_getiri_yuzde": yillik_getiri.min() * 100,
        "en_kotu_yil_kismi": kismi,
    }


def strateji_listesi(veri, varlik):
    """Bir varlık için çalıştırılacak tüm stratejileri (ad bilgisi, pozisyon) döndürür.

    AL_TUT ve SADECE_DOLAR sinyal kullanmadığı için tek satırdır (taban ve sıklık '-').
    TL sinyalleri ve BIST 100'ün USD sinyali kurdan geçtiği için kur zamanlamasına tabidir.
    """
    tum_gunler = np.ones(len(veri), dtype=bool)
    hep_varlik = pd.Series(True, index=veri.index)
    sonraki_gun = uygulama_satirlari(veri, kur_kullanir=False)

    stratejiler = [
        ("AL_TUT", "-", "-", pozisyon_hesapla(hep_varlik, tum_gunler, sonraki_gun)),
        ("SADECE_DOLAR", "-", "-", pozisyon_hesapla(~hep_varlik, tum_gunler, sonraki_gun)),
    ]
    for kural in KURALLAR:
        for taban in SINYAL_TABANLARI:
            sinyal = sinyal_olustur(veri, kural, taban)
            kur_kullanir = taban == "tl" or varlik["donusum"] == "yok"
            uygulama = uygulama_satirlari(veri, kur_kullanir)
            for siklik in SIKLIKLAR:
                kontrol = kontrol_gunleri(veri.index, siklik)
                stratejiler.append((kural, taban, siklik, pozisyon_hesapla(sinyal, kontrol, uygulama)))
    return stratejiler


def varlik_calistir(varlik, usdtry):
    """Bir varlığın tüm stratejilerini çalıştırır; sonuç satırlarını ve eğrileri döndürür."""
    kod = varlik["kod"]
    veri = veri_hazirla(varlik, usdtry)
    satirlar = []
    egriler = {}

    for kural, taban, siklik, pozisyon in strateji_listesi(veri, varlik):
        for carpan in MALIYET_CARPANLARI:
            usd, tl = egri_hesapla(veri, pozisyon, ISLEM_MALIYETLERI[kod] * carpan)
            if carpan == 1:
                egriler[f"{kural}|{taban}|{siklik}|TL"] = tl
                egriler[f"{kural}|{taban}|{siklik}|USD"] = usd

            for para, egri in [("TL", tl), ("USD", usd)]:
                for donem, baslangic, bitis in DONEMLER:
                    olcum = donem_olc(egri, pozisyon, varlik["yillik_gozlem"], baslangic, bitis)
                    if olcum is None:
                        continue
                    satirlar.append({
                        "varlik": kod,
                        "kural": kural,
                        "sinyal_tabani": taban,
                        "siklik": siklik,
                        "maliyet_carpani": carpan,
                        "para_birimi": para,
                        "donem": donem,
                        **olcum,
                    })

    return satirlar, pd.DataFrame(egriler), veri


def main():
    """Tüm varlıkların backtest'ini çalıştırıp sonuçları data/backtest/ klasörüne kaydeder."""
    os.makedirs(EGRI_KLASORU, exist_ok=True)
    simdi = pd.Timestamp.now(tz="UTC")
    usdtry = ham_veri_oku(KUR_TICKER, simdi)
    tum_satirlar = []

    for kod in ISLEM_MALIYETLERI:
        varlik = next(v for v in TL_VARLIKLAR if v["kod"] == kod)
        satirlar, egriler, veri = varlik_calistir(varlik, usdtry)
        tum_satirlar.extend(satirlar)
        egriler.to_csv(f"{EGRI_KLASORU}/{kod}.csv")

        donemler = sorted({s["donem"] for s in satirlar})
        print(f"[TAMAM] {varlik['ad']}: {veri.index[0].date()} -> {veri.index[-1].date()}, "
              f"dönemler: {', '.join(donemler)}")

    sonuc = pd.DataFrame(tum_satirlar)
    sonuc.to_csv(SONUC_DOSYASI, index=False)
    print()
    print(f"{len(sonuc)} satır -> {SONUC_DOSYASI}")


if __name__ == "__main__":
    main()
