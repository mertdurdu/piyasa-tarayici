import os

import pandas as pd

from config import SEMBOLLER, dosya_yolu

# Fiyat içeren sütunlar (Volume bu kontrole dahil değil)
FIYAT_SUTUNLARI = ["Open", "High", "Low", "Close"]

# Günlük getirisi bu eşiği (mutlak değerce) aşan günler işaretlenir
SICRAMA_ESIGI = 0.20

# Close ile Open farkı bu oranın altındaysa o gün "Close, Open'a eşit gibi" sayılır (%0,05)
CLOSE_OPEN_ESIGI = 0.0005

# "Bugün" hesabında kullanılan saat dilimi
YEREL_SAAT_DILIMI = "Europe/Istanbul"


def son_satir_uyarisi(sembol, son_tarih, indirme_ani, simdi):
    """Son satır kesinleşmemiş olabilirse uyarı metni, sorun yoksa None döndürür.

    Kapanış, CSV'nin indirildiği ana göre kontrol edilir: indirme sırasında
    kapanmamış bir gün, sonradan takvimde geçmiş olsa da dosyada yarım kalır.
    """
    # Döviz piyasası Pazar akşamı açılır ama geçmiş veride hafta sonu satırı kalmaz
    if sembol["sinif"] == "doviz" and son_tarih.day_of_week >= 5:
        return f"son satır ({son_tarih.date()}) hafta sonuna ait, geçici bir satır"

    kapanis_ani = (son_tarih + pd.Timedelta(sembol["kapanis"])).tz_localize(sembol["saat_dilimi"])
    if indirme_ani < kapanis_ani:
        return f"son satır ({son_tarih.date()}) indirildiği anda henüz kapanmamıştı, yarım gün olabilir"

    if son_tarih.date() == simdi.tz_convert(YEREL_SAAT_DILIMI).date():
        return f"son satır ({son_tarih.date()}) bugüne ait, değerler kesinleşmemiş olabilir"

    return None


def sembol_kontrol(sembol, simdi):
    """Bir sembolün CSV dosyasını okur ve kalite ölçümlerini sözlük olarak döndürür."""
    ticker = sembol["ticker"]
    yol = dosya_yolu(ticker)
    tablo = pd.read_csv(yol, index_col="Date", parse_dates=True)

    # Sıfır veya negatif fiyat içeren satırları say
    hatali_fiyat = (tablo[FIYAT_SUTUNLARI] <= 0).any(axis=1).sum()

    # Günlük getiri kapanış fiyatından hesaplanır.
    # fill_method=None: eksik günler doldurulmaz, sahte getiri oluşmaz.
    getiri = tablo["Close"].pct_change(fill_method=None)
    sicrama_gunleri = getiri[getiri.abs() > SICRAMA_ESIGI]

    # Close ile Open'ın neredeyse aynı olduğu günlerin oranı
    close_open_farki = (tablo["Close"] - tablo["Open"]).abs() / tablo["Open"]
    close_open_orani = (close_open_farki < CLOSE_OPEN_ESIGI).mean()

    # CSV'nin son yazıldığı an, verinin indirildiği andır
    indirme_ani = pd.Timestamp(os.path.getmtime(yol), unit="s", tz="UTC")

    return {
        "ticker": ticker,
        "ilk_tarih": tablo.index.min().date(),
        "son_tarih": tablo.index.max().date(),
        "satir": len(tablo),
        "nan": int(tablo.isna().sum().sum()),
        "sifir_negatif": int(hatali_fiyat),
        "sicrama_sayisi": len(sicrama_gunleri),
        "close_open_orani": f"{close_open_orani:.1%}",
        "sicramalar": sicrama_gunleri,
        "uyari": son_satir_uyarisi(sembol, tablo.index.max(), indirme_ani, simdi),
    }


def main():
    """Tüm semboller için kontrol tablosunu, sıçrama günlerini ve uyarıları yazdırır."""
    sonuclar = []
    eksik_dosyalar = []
    simdi = pd.Timestamp.now(tz="UTC")

    for sembol in SEMBOLLER:
        ticker = sembol["ticker"]
        if os.path.exists(dosya_yolu(ticker)):
            sonuclar.append(sembol_kontrol(sembol, simdi))
        else:
            eksik_dosyalar.append(ticker)

    tablo = pd.DataFrame(sonuclar).drop(columns=["sicramalar", "uyari"])
    tablo.columns = ["Sembol", "İlk tarih", "Son tarih", "Satır", "NaN", "Sıfır/negatif", "|getiri|>%20", "Close≈Open"]
    print(tablo.to_string(index=False))

    print()
    print("Getirisi mutlak değerce %20'den büyük günler:")
    for sonuc in sonuclar:
        if sonuc["sicrama_sayisi"] == 0:
            continue
        print(f"\n{sonuc['ticker']}:")
        for tarih, getiri in sonuc["sicramalar"].items():
            print(f"  {tarih.date()}  {getiri:+.1%}")

    print()
    uyarilar = [sonuc for sonuc in sonuclar if sonuc["uyari"]]
    if uyarilar:
        print("Son satır uyarıları:")
        for sonuc in uyarilar:
            print(f"  UYARI {sonuc['ticker']}: {sonuc['uyari']}")
    else:
        print("Son satır uyarısı yok.")

    if eksik_dosyalar:
        print()
        print("CSV dosyası bulunamayan semboller: " + ", ".join(eksik_dosyalar))


if __name__ == "__main__":
    main()
