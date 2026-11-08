import pandas as pd

from config import TL_VARLIKLAR, dosya_yolu, tl_dosya_yolu

# Günlük getirisi bu eşiği (mutlak değerce) aşan günler işaretlenir
SICRAMA_ESIGI = 0.20


def csv_oku(yol):
    """Tarih sütunu indeks olacak şekilde bir CSV dosyasını okur."""
    return pd.read_csv(yol, index_col="Date", parse_dates=True)


def ozet_satiri(varlik, tl):
    """Bir TL serisinin özet tablo satırını döndürür."""
    return {
        "Varlık": varlik["ad"],
        "İlk tarih": tl.index.min().date(),
        "Son tarih": tl.index.max().date(),
        "Satır": len(tl),
        "Son kapanış (TL)": f"{tl['Close'].iloc[-1]:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
    }


def sicrama_satirlari(varlik, tl):
    """TL serisindeki %20'yi aşan günleri ham seriyle karşılaştırıp listeler.

    Ham seri, varlığın data/ klasöründeki orijinal serisidir (USD veya TL).
    Döviz serilerinde kapanış bir satır kaydığı için ±1 satır da kontrol edilir.
    Kur etkisi: TL getirisinin ham getiriyle açıklanamayan kısmıdır.
    """
    tl_getiri = tl["Close"].pct_change(fill_method=None)
    ham_getiri = csv_oku(dosya_yolu(varlik["ticker"]))["Close"].pct_change(fill_method=None)

    ham_sicrama = ham_getiri.abs() > SICRAMA_ESIGI
    ham_komsu = ham_sicrama | ham_sicrama.shift(1, fill_value=False) | ham_sicrama.shift(-1, fill_value=False)

    satirlar = []
    for tarih, getiri in tl_getiri[tl_getiri.abs() > SICRAMA_ESIGI].items():
        ham = ham_getiri[tarih]
        if ham_sicrama[tarih]:
            durum = "VAR (aynı gün)"
        elif ham_komsu[tarih]:
            durum = "VAR (±1 satır)"
        else:
            durum = "YOK"

        if varlik["donusum"] in ("ons", "usd"):
            kur_etkisi = f"{(1 + getiri) / (1 + ham) - 1:+.1%}"
        else:
            kur_etkisi = "-"

        satirlar.append({
            "Varlık": varlik["ad"],
            "Tarih": tarih.date(),
            "TL getiri": f"{getiri:+.1%}",
            "Ham getiri": f"{ham:+.1%}",
            "Kur etkisi": kur_etkisi,
            "Ham seride >%20": durum,
        })
    return satirlar


def main():
    """TL serilerinin özet tablosunu ve %20'yi aşan günleri yazdırır."""
    ozet = []
    sicramalar = []

    for varlik in TL_VARLIKLAR:
        tl = csv_oku(tl_dosya_yolu(varlik["kod"]))
        ozet.append(ozet_satiri(varlik, tl))
        sicramalar.extend(sicrama_satirlari(varlik, tl))

    print(pd.DataFrame(ozet).to_string(index=False))
    print()
    print("TL serisinde günlük getirisi %20'yi aşan günler:")
    print(pd.DataFrame(sicramalar).to_string(index=False))


if __name__ == "__main__":
    main()
