import os
import sys

import yfinance as yf

from config import SEMBOLLER, VERI_KLASORU, dosya_yolu

# CSV'ye yazılacak sütunlar
SUTUNLAR = ["Open", "High", "Low", "Close", "Volume"]


def veri_indir(ticker):
    """Bir sembolün mümkün olan en uzun günlük OHLCV geçmişini indirir.

    auto_adjust=True sayesinde fiyatlar temettü ve bölünmeye göre düzeltilmiş gelir.
    Veri gelmezse hata fırlatır, böylece ana döngü bunu raporlayabilir.
    """
    tablo = yf.Ticker(ticker).history(period="max", interval="1d", auto_adjust=True)

    if tablo.empty:
        raise ValueError("Boş veri döndü")

    tablo = tablo[SUTUNLAR]

    # Saat ve saat dilimi bilgisini at, sadece tarih kalsın
    tablo.index = tablo.index.tz_localize(None).normalize()
    tablo.index.name = "Date"
    return tablo


def main():
    """Tüm sembolleri sırayla indirir, CSV'ye yazar ve sonucu raporlar.

    Bir sembol hata verirse diğerlerine devam eder, sonunda hata koduyla çıkar.
    """
    os.makedirs(VERI_KLASORU, exist_ok=True)
    hatalar = []

    for sembol in SEMBOLLER:
        ticker = sembol["ticker"]
        try:
            tablo = veri_indir(ticker)
            yol = dosya_yolu(ticker)
            tablo.to_csv(yol)
            print(f"[TAMAM] {ticker}: {len(tablo)} satır -> {yol}")
        except Exception as hata:
            print(f"[HATA]  {ticker}: {hata}")
            hatalar.append(ticker)

    print()
    print(f"Başarılı: {len(SEMBOLLER) - len(hatalar)}, Hatalı: {len(hatalar)}")
    if hatalar:
        print("Hatalı semboller: " + ", ".join(hatalar))
        sys.exit(1)


if __name__ == "__main__":
    main()
