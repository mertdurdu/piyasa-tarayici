import sys

import numpy as np
import pandas as pd

from config import gosterge_dosya_yolu, gosterge_serileri
from gostergeler import gosterge_hesapla

# Bağımsız hesapla karşılaştırılacak seriler: (kod, taban)
BAGIMSIZ_KONTROL = [("bitcoin", "tl"), ("gram_altin", "tl"), ("bist100", "usd"), ("sp500", "usd")]

# İzin verilen en büyük göreli fark (kayan nokta yuvarlaması için)
TOLERANS = 1e-6

SAYISAL_SUTUNLAR = [
    "Ortalama_280g",
    "Ortalamaya_Uzaklik_Yuzde",
    "Momentum_91g_Yuzde",
    "Momentum_365g_Yuzde",
    "Volatilite_Yillik_Yuzde",
    "Volatilite_Yuzdelik",
]


def seri_bul(kod, taban):
    """Verilen kod ve tabana ait seri tanımını döndürür."""
    return next(s for s in gosterge_serileri() if s["varlik"]["kod"] == kod and s["taban"] == taban)


def gosterge_csv_oku(kod, taban):
    """Kaydedilmiş gösterge CSV dosyasını okur."""
    return pd.read_csv(gosterge_dosya_yolu(kod, taban), index_col="Date", parse_dates=True)


def bagimsiz_hesap(tarihler, kapanis, yillik_gozlem):
    """Ortalama, volatilite ve yüzdelik sırayı pandas'ın rolling'i olmadan hesaplar.

    Her gün için pencere numpy ile tek tek kurulur; tarihler tam sayı güne çevrilir.
    gostergeler.py'deki hiçbir kodu kullanmaz.
    """
    gun = tarihler.to_numpy().astype("datetime64[D]").astype("int64")
    fiyat = kapanis.to_numpy()
    adet = len(fiyat)

    ortalama = np.full(adet, np.nan)
    volatilite = np.full(adet, np.nan)
    yuzdelik = np.full(adet, np.nan)
    getiri = np.full(adet, np.nan)
    getiri[1:] = np.log(fiyat[1:] / fiyat[:-1])

    for i in range(adet):
        if gun[i] - gun[0] >= 279:
            bas = np.searchsorted(gun, gun[i] - 280, side="right")
            ortalama[i] = fiyat[bas : i + 1].mean()
        if gun[i] - gun[1] >= 90:
            bas = max(np.searchsorted(gun, gun[i] - 91, side="right"), 1)
            volatilite[i] = getiri[bas : i + 1].std(ddof=1) * np.sqrt(yillik_gozlem) * 100

    ilk_vol = np.flatnonzero(~np.isnan(volatilite))[0]
    for i in range(ilk_vol, adet):
        if gun[i] - gun[ilk_vol] >= 1094:
            bas = max(np.searchsorted(gun, gun[i] - 1095, side="right"), ilk_vol)
            pencere = volatilite[bas : i + 1]
            kucuk = np.sum(pencere < volatilite[i])
            esit = np.sum(pencere == volatilite[i])
            yuzdelik[i] = (kucuk + (esit + 1) / 2) / len(pencere) * 100

    return ortalama, volatilite, yuzdelik


def en_buyuk_fark(a, b):
    """İki dizinin NaN düzeni aynıysa en büyük göreli farkını, değilse sonsuz döndürür."""
    if not np.array_equal(np.isnan(a), np.isnan(b)):
        return np.inf
    gecerli = ~np.isnan(a)
    return float(np.max(np.abs(a[gecerli] - b[gecerli]) / np.abs(b[gecerli])))


def bagimsiz_kontrol():
    """Kaydedilmiş göstergeleri bağımsız hesapla karşılaştırır, başarılıysa True döndürür."""
    print("1) Bağımsız yeniden hesap (numpy döngüsü, pandas rolling yok)")
    basarili = True
    for kod, taban in BAGIMSIZ_KONTROL:
        seri = seri_bul(kod, taban)
        tablo = gosterge_csv_oku(kod, taban)
        ortalama, volatilite, yuzdelik = bagimsiz_hesap(tablo.index, tablo["Kapanis"], seri["varlik"]["yillik_gozlem"])

        farklar = {
            "ortalama": en_buyuk_fark(tablo["Ortalama_280g"].to_numpy(), ortalama),
            "volatilite": en_buyuk_fark(tablo["Volatilite_Yillik_Yuzde"].to_numpy(), volatilite),
            "yüzdelik": en_buyuk_fark(tablo["Volatilite_Yuzdelik"].to_numpy(), yuzdelik),
        }
        tamam = all(fark < TOLERANS for fark in farklar.values())
        basarili = basarili and tamam
        metin = "  ".join(f"{ad}: {fark:.1e}" for ad, fark in farklar.items())
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {seri['ad']:18} en büyük göreli fark -> {metin}")
        print(f"           son gün: ortalama {tablo['Ortalama_280g'].iloc[-1]:.4f} / {ortalama[-1]:.4f}, "
              f"volatilite {tablo['Volatilite_Yillik_Yuzde'].iloc[-1]:.4f} / {volatilite[-1]:.4f}")
    return basarili


def farkli_mi(a, b):
    """İki sayı dizisini tam eşitlikle karşılaştırır; ikisi de NaN ise eşit sayar."""
    return (a != b) & ~(np.isnan(a) & np.isnan(b))


def degisen_hucre_sayisi(tam, kisa):
    """Ortak tarihlerde iki gösterge tablosu arasında farklı olan hücre sayısını döndürür."""
    ortak = tam.loc[kisa.index]
    sayisal = farkli_mi(ortak[SAYISAL_SUTUNLAR].to_numpy(), kisa[SAYISAL_SUTUNLAR].to_numpy())
    yazi_sutunlari = ["Trend", "Volatilite_Rejimi"]
    yazi = ortak[yazi_sutunlari].fillna("").to_numpy() != kisa[yazi_sutunlari].fillna("").to_numpy()
    return int(sayisal.sum() + yazi.sum())


def gelecek_kontrol():
    """Geleceğe bakma olmadığını üç testle gösterir, başarılıysa True döndürür."""
    print()
    print("2) Geleceğe bakma testi (önceki günlerin değerleri tamamen aynı kalmalı)")
    basarili = True
    for seri in gosterge_serileri():
        varlik = seri["varlik"]
        kapanis = gosterge_csv_oku(varlik["kod"], seri["taban"])["Kapanis"]
        tam = gosterge_hesapla(kapanis, varlik["yillik_gozlem"])

        # Test A: son 30 takvim günü silinir
        kesim = kapanis.index[-1] - pd.Timedelta(days=30)
        kisa = gosterge_hesapla(kapanis[kapanis.index <= kesim], varlik["yillik_gozlem"])
        fark_a = degisen_hucre_sayisi(tam, kisa)

        # Test B: seri tam ortadan kesilir
        orta = kapanis.index[len(kapanis) // 2]
        kisa_orta = gosterge_hesapla(kapanis[kapanis.index <= orta], varlik["yillik_gozlem"])
        fark_b = degisen_hucre_sayisi(tam, kisa_orta)

        # Test C: son 30 günün fiyatları bozulur, öncesi etkilenmemeli
        bozuk = kapanis.copy()
        bozuk[bozuk.index > kesim] *= 3
        bozuk_tablo = gosterge_hesapla(bozuk, varlik["yillik_gozlem"]).loc[kisa.index]
        fark_c = degisen_hucre_sayisi(tam, bozuk_tablo)

        tamam = fark_a == 0 and fark_b == 0 and fark_c == 0
        basarili = basarili and tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {seri['ad']:18} değişen hücre -> "
              f"son 30 gün silindi: {fark_a}, ortadan kesildi: {fark_b}, gelecek bozuldu: {fark_c}")
    return basarili


def test_gucu_kontrol():
    """Testin gerçekten hata yakaladığını, bilerek geleceğe bakan bir hesapla gösterir."""
    print()
    print("3) Testin çalıştığının kanıtı: bilerek geleceğe bakan ortalama")
    kapanis = gosterge_csv_oku("bitcoin", "tl")["Kapanis"]
    kesim = kapanis.index[-1] - pd.Timedelta(days=30)

    # center=True, her günde pencerenin yarısı kadar geleceği de kullanır
    tam = kapanis.rolling(201, center=True).mean()
    kisa = kapanis[kapanis.index <= kesim].rolling(201, center=True).mean()
    ortak = tam.loc[kisa.index].to_numpy()
    degisen = int(farkli_mi(ortak, kisa.to_numpy()).sum())

    tamam = degisen > 0
    print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] değişen gün sayısı: {degisen} (sıfırdan büyük olmalı)")
    return tamam


def main():
    """Tüm doğrulamaları çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    sonuclar = [bagimsiz_kontrol(), gelecek_kontrol(), test_gucu_kontrol()]
    print()
    if all(sonuclar):
        print("Tüm doğrulamalar geçti.")
    else:
        print("DOĞRULAMA BAŞARISIZ.")
        sys.exit(1)


if __name__ == "__main__":
    main()
