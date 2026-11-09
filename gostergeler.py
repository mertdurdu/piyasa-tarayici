import os
import sys

import numpy as np
import pandas as pd

from config import (
    GOSTERGE_KLASORU,
    KUR_TICKER,
    gosterge_dosya_yolu,
    gosterge_serileri,
    tl_dosya_yolu,
)
from tl_donusum import ham_veri_oku, kur_bul

# Pencereler takvim günü olarak tanımlıdır; böylece 7 gün işlem gören kripto ile
# 5 gün işlem gören varlıklar aynı zaman dilimini kapsar.
ORTALAMA_GUN = 280
MOMENTUM_KISA_GUN = 91
MOMENTUM_UZUN_GUN = 365
VOLATILITE_GUN = 91
REJIM_GUN = 1095

REJIM_ALT_SINIR = 20
REJIM_UST_SINIR = 80


def pencere_dolu(seri, gun):
    """Takvim penceresinin tamamını kapsayacak kadar geçmişi olan günlerde True verir.

    Pencere doluluğu, serinin ilk geçerli tarihine olan uzaklıkla ölçülür.
    """
    ilk_tarih = seri.first_valid_index()
    return seri.index >= ilk_tarih + pd.Timedelta(days=gun - 1)


def donemsel_getiri(kapanis, gun):
    """Kapanışın, takvimde 'gun' kadar önceki fiyata göre yüzde getirisini hesaplar.

    O tarih işlem günü değilse, o tarihten önceki son işlem günü fiyatı kullanılır.
    Yeterli geçmiş yoksa sonuç NaN olur.
    """
    gecmis_fiyat = kapanis.asof(kapanis.index - pd.Timedelta(days=gun))
    return (kapanis.to_numpy() / gecmis_fiyat.to_numpy() - 1) * 100


def trend_yonu(uzaklik):
    """Fiyatın ortalamaya göre konumunu yazı olarak döndürür."""
    if pd.isna(uzaklik):
        return None
    return "Üstü" if uzaklik >= 0 else "Altı"


def volatilite_rejimi(yuzdelik):
    """Volatilite yüzdelik sırasını Düşük, Normal veya Yüksek olarak adlandırır."""
    if pd.isna(yuzdelik):
        return None
    if yuzdelik < REJIM_ALT_SINIR:
        return "Düşük"
    if yuzdelik > REJIM_UST_SINIR:
        return "Yüksek"
    return "Normal"


def gosterge_hesapla(kapanis, yillik_gozlem):
    """Bir kapanış serisinden tüm göstergeleri hesaplayıp tablo olarak döndürür.

    Her değer sadece o gün ve önceki günlerin verisini kullanır: pandas'ın
    takvim penceresi (t - pencere, t] aralığını kapsar, yani t dahil geriye bakar.
    """
    tablo = pd.DataFrame(index=kapanis.index)
    tablo["Kapanis"] = kapanis

    # Trend: 280 takvim günlük basit ortalama ve fiyatın ona uzaklığı
    ortalama = kapanis.rolling(f"{ORTALAMA_GUN}D").mean()
    ortalama = ortalama.where(pencere_dolu(kapanis, ORTALAMA_GUN))
    tablo["Ortalama_280g"] = ortalama
    tablo["Ortalamaya_Uzaklik_Yuzde"] = (kapanis / ortalama - 1) * 100
    tablo["Trend"] = tablo["Ortalamaya_Uzaklik_Yuzde"].map(trend_yonu)

    # Momentum: 3 ve 12 aylık getiri
    tablo["Momentum_91g_Yuzde"] = donemsel_getiri(kapanis, MOMENTUM_KISA_GUN)
    tablo["Momentum_365g_Yuzde"] = donemsel_getiri(kapanis, MOMENTUM_UZUN_GUN)

    # Volatilite: günlük log getirilerinin yıllıklaştırılmış standart sapması
    log_getiri = np.log(kapanis / kapanis.shift(1))
    volatilite = log_getiri.rolling(f"{VOLATILITE_GUN}D").std() * np.sqrt(yillik_gozlem) * 100
    volatilite = volatilite.where(pencere_dolu(log_getiri, VOLATILITE_GUN))
    tablo["Volatilite_Yillik_Yuzde"] = volatilite

    # Volatilite rejimi: güncel değerin son 3 yıldaki yüzdelik sırası
    yuzdelik = volatilite.rolling(f"{REJIM_GUN}D").rank(pct=True) * 100
    yuzdelik = yuzdelik.where(pencere_dolu(volatilite, REJIM_GUN))
    tablo["Volatilite_Yuzdelik"] = yuzdelik
    tablo["Volatilite_Rejimi"] = yuzdelik.map(volatilite_rejimi)

    return tablo


def kapanis_serisi_oku(seri, usdtry, simdi):
    """Bir varlık-taban ikilisi için göstergelerde kullanılacak kapanış serisini okur.

    TL tabanı data/tl/ serisidir. USD tabanı ham USD serisidir; BIST 100 için
    TL serisi, t'den sonraki ilk USDTRY satırının Open değerine bölünür.
    """
    varlik = seri["varlik"]
    if seri["taban"] == "tl" or varlik["donusum"] == "yok":
        tablo = pd.read_csv(tl_dosya_yolu(varlik["kod"]), index_col="Date", parse_dates=True)
        kapanis = tablo["Close"]
    else:
        kapanis = ham_veri_oku(varlik["ticker"], simdi)["Close"]

    if seri["taban"] == "usd" and varlik["donusum"] == "yok":
        kapanis = (kapanis / kur_bul(kapanis.index, usdtry)).dropna()

    return kapanis


def main():
    """Tüm varlık ve tabanların göstergelerini data/gostergeler/ klasörüne kaydeder."""
    os.makedirs(GOSTERGE_KLASORU, exist_ok=True)
    simdi = pd.Timestamp.now(tz="UTC")
    usdtry = ham_veri_oku(KUR_TICKER, simdi)
    seriler = gosterge_serileri()
    hatalar = []

    for seri in seriler:
        varlik = seri["varlik"]
        try:
            kapanis = kapanis_serisi_oku(seri, usdtry, simdi)
            tablo = gosterge_hesapla(kapanis, varlik["yillik_gozlem"])
            yol = gosterge_dosya_yolu(varlik["kod"], seri["taban"])
            tablo.to_csv(yol)
            print(f"[TAMAM] {seri['ad']}: {len(tablo)} satır -> {yol}")
        except Exception as hata:
            print(f"[HATA]  {seri['ad']}: {hata}")
            hatalar.append(seri["ad"])

    print()
    print(f"Başarılı: {len(seriler) - len(hatalar)}, Hatalı: {len(hatalar)}")
    if hatalar:
        print("Hatalı seriler: " + ", ".join(hatalar))
        sys.exit(1)


if __name__ == "__main__":
    main()
