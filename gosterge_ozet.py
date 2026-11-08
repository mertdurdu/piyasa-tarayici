import pandas as pd

from config import gosterge_dosya_yolu, gosterge_serileri


def sayi_yaz(deger, ondalik=1, isaretli=False):
    """Sayıyı Türkçe biçimde yazar (1.234,5). Değer yoksa '-' döndürür."""
    if pd.isna(deger):
        return "-"
    bicim = f"{{:{'+' if isaretli else ''},.{ondalik}f}}"
    return bicim.format(deger).replace(",", "X").replace(".", ",").replace("X", ".")


def ozet_satiri(seri):
    """Bir varlık-taban ikilisinin son kapanmış gününe ait özet satırı döndürür."""
    varlik = seri["varlik"]
    tablo = pd.read_csv(gosterge_dosya_yolu(varlik["kod"], seri["taban"]), index_col="Date", parse_dates=True)
    son = tablo.iloc[-1]
    return {
        "Varlık": seri["ad"],
        "Taban": seri["taban"].upper(),
        "Tarih": tablo.index[-1].date(),
        "Kapanış": sayi_yaz(son["Kapanis"], 2),
        "Ort. uzaklık %": sayi_yaz(son["Ortalamaya_Uzaklik_Yuzde"], 1, True),
        "Trend": son["Trend"],
        "3A mom. %": sayi_yaz(son["Momentum_91g_Yuzde"], 1, True),
        "12A mom. %": sayi_yaz(son["Momentum_365g_Yuzde"], 1, True),
        "Yıllık vol. %": sayi_yaz(son["Volatilite_Yillik_Yuzde"], 1),
        "Vol. rejimi": son["Volatilite_Rejimi"],
    }


def main():
    """Her varlık ve taban için son kapanmış günün özet tablosunu yazdırır."""
    satirlar = [ozet_satiri(seri) for seri in gosterge_serileri()]
    print(pd.DataFrame(satirlar).to_string(index=False))


if __name__ == "__main__":
    main()
