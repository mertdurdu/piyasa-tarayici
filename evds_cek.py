import os
import sys

import pandas as pd
import requests
from dotenv import load_dotenv

from config import (
    EVDS_ADRESI,
    EVDS_BASLANGIC,
    EVDS_KLASORU,
    EVDS_PENCERE_YIL,
    EVDS_SATIR_SINIRI,
    EVDS_SERILERI,
    evds_dosya_yolu,
)


def anahtar_oku():
    """EVDS anahtarını .env dosyasından okur; anahtar yoksa programı durdurur.

    Anahtarın değeri hiçbir zaman ekrana veya dosyaya yazılmaz.
    """
    load_dotenv()
    anahtar = os.environ.get("EVDS_API_KEY", "")
    if not anahtar:
        print("[HATA] .env dosyasında EVDS_API_KEY bulunamadı.")
        sys.exit(1)
    return anahtar


def pencereler(baslangic, bitis):
    """Tarih aralığını, API satır sınırına takılmayacak parçalara böler."""
    parcalar = []
    bas = pd.Timestamp(baslangic)
    while bas <= bitis:
        son = min(bas + pd.DateOffset(years=EVDS_PENCERE_YIL) - pd.Timedelta(days=1), bitis)
        parcalar.append((bas, son))
        bas = son + pd.Timedelta(days=1)
    return parcalar


def parca_cek(seri_kodu, bas, son, anahtar):
    """Bir serinin tek tarih parçasını çekip satır listesi olarak döndürür.

    Anahtar URL'ye değil HTTP başlığına konur. Yönlendirmeler izlenmez, böylece
    anahtar başka bir adrese gönderilemez.
    """
    yol = f"series={seri_kodu}&startDate={bas:%d-%m-%Y}&endDate={son:%d-%m-%Y}&type=json"
    yanit = requests.get(EVDS_ADRESI + yol, headers={"key": anahtar}, timeout=90, allow_redirects=False)
    if yanit.status_code != 200:
        raise RuntimeError(f"EVDS {yanit.status_code} döndürdü ({bas.date()} - {son.date()})")
    satirlar = yanit.json()["items"]
    if len(satirlar) >= EVDS_SATIR_SINIRI:
        raise RuntimeError(f"Satır sınırına ulaşıldı, veri kesilmiş olabilir ({bas.date()} - {son.date()})")
    return satirlar


def tarih_coz(metin):
    """EVDS tarihini çevirir: aylık '2005-1', haftalık '04-01-2002' biçimindedir."""
    bicim = "%d-%m-%Y" if metin.count("-") == 2 else "%Y-%m"
    return pd.to_datetime(metin, format=bicim)


def seri_cek(seri_kodu, anahtar):
    """Bir serinin tüm geçmişini çekip değeri boş olmayan satırları döndürür."""
    kolon = seri_kodu.replace(".", "_")
    tarihler, degerler = [], []
    for bas, son in pencereler(EVDS_BASLANGIC, pd.Timestamp.now().normalize()):
        for satir in parca_cek(seri_kodu, bas, son, anahtar):
            if satir.get(kolon) is not None:
                tarihler.append(tarih_coz(satir["Tarih"]))
                degerler.append(float(satir[kolon]))

    seri = pd.Series(degerler, index=pd.DatetimeIndex(tarihler, name="Date"), name="Deger").sort_index()

    # Haftalık seride API parça kenarındaki haftayı iki parçada da döndürür; değerler aynı olmalı
    if (seri.groupby(level=0).nunique() > 1).any():
        raise RuntimeError("Aynı tarih farklı değerlerle geldi")
    return seri[~seri.index.duplicated()]


def main():
    """Tüm EVDS serilerini indirip data/evds/ klasörüne kaydeder."""
    anahtar = anahtar_oku()
    os.makedirs(EVDS_KLASORU, exist_ok=True)

    hata_sayisi = 0
    for tanim in EVDS_SERILERI:
        try:
            seri = seri_cek(tanim["kod"], anahtar)
        except (requests.RequestException, RuntimeError, KeyError, ValueError) as hata:
            hata_sayisi += 1
            print(f"[HATA] {tanim['ad']} ({tanim['kod']}): {type(hata).__name__}: {str(hata).replace(anahtar, '***')}")
            continue
        yol = evds_dosya_yolu(tanim["ad"])
        seri.to_csv(yol)
        print(f"[TAMAM] {tanim['ad']} ({tanim['kod']}): {len(seri)} satır, "
              f"{seri.index[0].date()} - {seri.index[-1].date()} -> {yol}")

    if hata_sayisi:
        sys.exit(1)


if __name__ == "__main__":
    main()
