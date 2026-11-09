import os
import sys

import pandas as pd

from config import (
    BASLANGIC_TARIHI,
    KUR_TICKER,
    SEMBOLLER,
    TL_KLASORU,
    TL_VARLIKLAR,
    dosya_yolu,
    tl_dosya_yolu,
)
from veri_kontrol import son_satir_uyarisi

# Bir troy onsun gram karşılığı
ONS_GRAM = 31.1035

FIYAT_SUTUNLARI = ["Open", "High", "Low", "Close"]


def ham_veri_oku(ticker, simdi):
    """Ham CSV'yi okur; son satır kapanmamış veya geçiciyse onu atar.

    Bu kontrol kur serisi için de yapılır. Geçici bir satırın Open değeri kur
    olarak kullanılırsa, veri kesinleşince önceki günün TL fiyatı da değişir.
    """
    sembol = next(s for s in SEMBOLLER if s["ticker"] == ticker)
    yol = dosya_yolu(ticker)
    tablo = pd.read_csv(yol, index_col="Date", parse_dates=True)[FIYAT_SUTUNLARI]

    indirme_ani = pd.Timestamp(os.path.getmtime(yol), unit="s", tz="UTC")
    uyari = son_satir_uyarisi(sembol, tablo.index.max(), indirme_ani, simdi)
    if uyari:
        print(f"[ATILDI] {ticker}: {uyari}")
        tablo = tablo.iloc[:-1]
    return tablo


def kur_bul(tarihler, usdtry):
    """Her t tarihi için t'den sonraki ilk USDTRY satırının Open değerini döndürür.

    Sonrasında kur satırı olmayan son günlerde sonuç NaN olur.
    """
    sol = pd.DataFrame(index=tarihler)
    birlesik = pd.merge_asof(
        sol,
        usdtry[["Open"]],
        left_index=True,
        right_index=True,
        direction="forward",
        allow_exact_matches=False,
    )
    return birlesik["Open"]


def doviz_serisi(tablo):
    """Döviz serisinin kapanışını bir sonraki satırın Open değeri yapar.

    Yeni kapanış günün High-Low aralığının dışına düşebileceği için High ve Low,
    Open ve yeni kapanışı da kapsayacak şekilde genişletilir.
    """
    kapanis = tablo["Open"].shift(-1)
    sonuc = pd.DataFrame(index=tablo.index)
    sonuc["Open"] = tablo["Open"]
    sonuc["High"] = pd.concat([tablo["High"], tablo["Open"], kapanis], axis=1).max(axis=1)
    sonuc["Low"] = pd.concat([tablo["Low"], tablo["Open"], kapanis], axis=1).min(axis=1)
    sonuc["Close"] = kapanis
    return sonuc


def usd_serisini_cevir(tablo, usdtry, bolen=1):
    """USD fiyatlarını TL'ye çevirir. Dört fiyat da aynı günün kuruyla çarpılır.

    Altın ve gümüşte bolen=ONS_GRAM verilerek gram fiyatı bulunur.
    """
    kur = kur_bul(tablo.index, usdtry)
    return tablo.multiply(kur, axis=0) / bolen


def tl_serisi_uret(varlik, tablo, usdtry):
    """Bir varlığın ham tablosundan TL bazında OHLC serisini üretir."""
    if varlik["donusum"] == "doviz":
        sonuc = doviz_serisi(tablo)
    elif varlik["donusum"] == "ons":
        sonuc = usd_serisini_cevir(tablo, usdtry, bolen=ONS_GRAM)
    elif varlik["donusum"] == "usd":
        sonuc = usd_serisini_cevir(tablo, usdtry)
    else:
        sonuc = tablo

    # Karşılığı olmayan son günler NaN kalır, onlar burada atılır
    return sonuc.dropna().loc[BASLANGIC_TARIHI:]


def main():
    """Tüm varlıkların TL serisini üretip data/tl/ klasörüne kaydeder."""
    os.makedirs(TL_KLASORU, exist_ok=True)
    simdi = pd.Timestamp.now(tz="UTC")
    usdtry = ham_veri_oku(KUR_TICKER, simdi)
    hatalar = []

    for varlik in TL_VARLIKLAR:
        ticker = varlik["ticker"]
        try:
            tablo = usdtry if ticker == KUR_TICKER else ham_veri_oku(ticker, simdi)
            sonuc = tl_serisi_uret(varlik, tablo, usdtry)
            yol = tl_dosya_yolu(varlik["kod"])
            sonuc.to_csv(yol)
            print(f"[TAMAM] {varlik['ad']}: {len(sonuc)} satır -> {yol}")
        except Exception as hata:
            print(f"[HATA]  {varlik['ad']}: {hata}")
            hatalar.append(varlik["ad"])

    print()
    print(f"Başarılı: {len(TL_VARLIKLAR) - len(hatalar)}, Hatalı: {len(hatalar)}")
    if hatalar:
        print("Hatalı varlıklar: " + ", ".join(hatalar))
        sys.exit(1)


if __name__ == "__main__":
    main()
