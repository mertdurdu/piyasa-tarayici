import pandas as pd

from backtest import SONUC_DOSYASI
from config import ISLEM_MALIYETLERI, TL_VARLIKLAR
from gosterge_ozet import sayi_yaz

# Ana tablodaki satır sırası: (kural, sinyal tabanı)
SATIR_SIRASI = [
    ("AL_TUT", "-"),
    ("SADECE_DOLAR", "-"),
    ("TREND", "tl"),
    ("TREND", "usd"),
    ("MOMENTUM", "tl"),
    ("MOMENTUM", "usd"),
    ("TREND_MOMENTUM", "tl"),
    ("TREND_MOMENTUM", "usd"),
]


def tablo_satiri(ad, satir):
    """Bir sonuç satırını ana tabloda gösterilecek biçime çevirir."""
    kismi = "*" if satir["en_kotu_yil_kismi"] else ""
    if satir["max_dd_yuzde"] == 0:
        dusus_tarihi = "-"
    else:
        dusus_tarihi = f"{satir['dd_tepe']} > {satir['dd_dip']}"
    return {
        "Varlık": ad,
        "Kural": satir["kural"],
        "Sinyal": satir["sinyal_tabani"].upper(),
        "CAGR %": sayi_yaz(satir["cagr_yuzde"], 1, True),
        "Maks. düşüş %": sayi_yaz(satir["max_dd_yuzde"], 1),
        "Düşüş tepe > dip": dusus_tarihi,
        "Yıllık vol. %": sayi_yaz(satir["yillik_vol_yuzde"], 1),
        "Get./Vol.": sayi_yaz(satir["getiri_vol"], 2),
        "İşlem/yıl": sayi_yaz(satir["yillik_islem"], 2),
        "Varlıkta %": sayi_yaz(satir["varlikta_yuzde"], 1),
        "En kötü yıl %": f"{sayi_yaz(satir['en_kotu_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_yil']}{kismi})",
    }


def main():
    """Ana tabloyu yazdırır: TL cinsinden, tam dönem, aylık kontrol, normal maliyet."""
    sonuc = pd.read_csv(SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    secim = sonuc[
        (sonuc["para_birimi"] == "TL") & (sonuc["donem"] == "tam") & (sonuc["maliyet_carpani"] == 1)
        & (sonuc["siklik"].isin(["aylik", "-"]))
    ]

    satirlar = []
    donem_notlari = []
    for kod in ISLEM_MALIYETLERI:
        ad = next(v["ad"] for v in TL_VARLIKLAR if v["kod"] == kod)
        varlik_secimi = secim[secim["varlik"] == kod]
        for kural, taban in SATIR_SIRASI:
            satir = varlik_secimi[(varlik_secimi["kural"] == kural) & (varlik_secimi["sinyal_tabani"] == taban)].iloc[0]
            satirlar.append(tablo_satiri(ad, satir))
        donem_notlari.append(f"  {ad}: {satir['baslangic']} -> {satir['bitis']}")

    print("TL cinsinden, tam dönem, aylık kontrol, normal maliyet")
    print(pd.DataFrame(satirlar).to_string(index=False))
    print()
    print("Dönemler:")
    print("\n".join(donem_notlari))
    print("* Kısmi takvim yılı.")


if __name__ == "__main__":
    main()
