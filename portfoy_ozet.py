import pandas as pd

from config import PORTFOYLER
from gosterge_ozet import sayi_yaz
from portfoy_backtest import SONUC_DOSYASI, YILLIK_DOSYASI


def satir_bul(sonuc, calisma, portfoy, filtre):
    """Ana tablodaki tek satırı (tam dönem, yıllık dengeleme) bulup döndürür."""
    secim = sonuc[
        (sonuc["calisma"] == calisma) & (sonuc["portfoy"] == portfoy) & (sonuc["filtre"] == filtre)
        & (sonuc["dengeleme"] == "yillik") & (sonuc["donem"] == "tam")
    ]
    return secim.iloc[0]


def tablo_satiri(portfoy, filtre, satir):
    """Bir sonuç satırını ana tabloda gösterilecek biçime çevirir."""
    kismi = "*" if satir["en_kotu_yil_kismi"] else ""
    return {
        "Portföy": portfoy,
        "Filtre": "Trend" if filtre == "trend" else "Yok",
        "Başlangıç": satir["baslangic"],
        "CAGR %": sayi_yaz(satir["cagr_yuzde"], 1, True),
        "Maks. düşüş %": sayi_yaz(satir["max_dd_yuzde"], 1),
        "Düşüş tepe > dip": f"{satir['dd_tepe']} > {satir['dd_dip']}",
        "Yıllık vol. %": sayi_yaz(satir["yillik_vol_yuzde"], 1),
        "Get./Vol.": sayi_yaz(satir["getiri_vol"], 2),
        "İşlem/yıl": sayi_yaz(satir["yillik_islem"], 2),
        "En kötü yıl %": f"{sayi_yaz(satir['en_kotu_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_yil']}{kismi})",
    }


def blok_yaz(sonuc, calisma, portfoyler, baslik):
    """Bir çalışmanın portföylerini filtreli ve filtresiz satırlarla yazdırır."""
    satirlar = []
    for portfoy in portfoyler:
        filtreler = ["yok"] if portfoy == "P0" else ["yok", "trend"]
        for filtre in filtreler:
            satirlar.append(tablo_satiri(portfoy, filtre, satir_bul(sonuc, calisma, portfoy, filtre)))
    print(baslik)
    print(pd.DataFrame(satirlar).to_string(index=False))
    print()


def yillik_tablo_yaz(calisma, portfoyler, baslik):
    """Yıllık dengelemeli portföylerin yıl yıl getiri tablosunu yazdırır."""
    yillik = pd.read_csv(YILLIK_DOSYASI)
    secim = yillik[(yillik["calisma"] == calisma) & (yillik["dengeleme"] == "yillik") & yillik["portfoy"].isin(portfoyler)]
    secim = secim[~((secim["portfoy"] == "P0") & (secim["filtre"] == "trend"))].copy()
    secim["kolon"] = secim["portfoy"] + secim["filtre"].map({"yok": "", "trend": " F"})
    tablo = secim.pivot(index="yil", columns="kolon", values="getiri_yuzde")
    tablo = tablo[sorted(tablo.columns, key=lambda ad: (ad[:2], len(ad)))].astype(float).map(lambda x: sayi_yaz(x, 1, True))
    print(baslik)
    print(tablo.to_string())
    print()


def main():
    """Ana tabloyu ve yıl yıl getirileri yazdırır."""
    sonuc = pd.read_csv(SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    portfoyler = [ad for ad in PORTFOYLER if ad != "P5"]

    blok_yaz(sonuc, "2006", portfoyler, "Tam dönem, yıllık dengeleme (2006'dan)")
    blok_yaz(sonuc, "btc", ["P0", "P2", "P5"], "Bitcoin dönemi, yıllık dengeleme (aynı başlangıçla karşılaştırma)")

    print("Yıl yıl getiri %, yıllık dengeleme (F: trend filtreli)")
    yillik_tablo_yaz("2006", portfoyler, "2006'dan başlayan portföyler:")
    yillik_tablo_yaz("btc", ["P0", "P2", "P5"], "Bitcoin dönemi:")
    print("Son yıl (2026) kısmi yıldır. * En kötü yıl kısmi yıl.")


if __name__ == "__main__":
    main()
