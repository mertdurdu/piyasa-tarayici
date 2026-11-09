import pandas as pd

from config import PORTFOYLER
from gosterge_ozet import sayi_yaz
from portfoy_backtest import SONUC_DOSYASI, YILLIK_DOSYASI, egri_dosyasi, portfoy_filtreleri

ARALIK_2021_PORTFOYLERI = ["P2", "P7", "P8", "P9", "P6"]


def satir_bul(sonuc, calisma, portfoy, filtre):
    """Ana tablodaki tek satırı (tam dönem, yıllık dengeleme) bulup döndürür."""
    secim = sonuc[
        (sonuc["calisma"] == calisma) & (sonuc["portfoy"] == portfoy) & (sonuc["filtre"] == filtre)
        & (sonuc["dengeleme"] == "yillik") & (sonuc["donem"] == "tam")
    ]
    return secim.iloc[0]


def dusus_tarihi(satir):
    """En büyük düşüşün tepe ve dip tarihini yazıya çevirir; düşüş yoksa '-' döndürür."""
    return "-" if pd.isna(satir["dd_tepe"]) else f"{satir['dd_tepe']} > {satir['dd_dip']}"


def tablo_satiri(portfoy, filtre, satir):
    """Bir sonuç satırını ana tabloda gösterilecek biçime çevirir."""
    kismi = "*" if satir["en_kotu_yil_kismi"] else ""
    return {
        "Portföy": portfoy,
        "Filtre": "Trend" if filtre == "trend" else "Yok",
        "Başlangıç": satir["baslangic"],
        "CAGR %": sayi_yaz(satir["cagr_yuzde"], 1, True),
        "Maks. düşüş %": sayi_yaz(satir["max_dd_yuzde"], 1),
        "Düşüş tepe > dip": dusus_tarihi(satir),
        "Yıllık vol. %": sayi_yaz(satir["yillik_vol_yuzde"], 1),
        "Get./Vol.": sayi_yaz(satir["getiri_vol"], 2),
        "İşlem/yıl": sayi_yaz(satir["yillik_islem"], 2),
        "En kötü yıl %": f"{sayi_yaz(satir['en_kotu_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_yil']}{kismi})",
    }


def blok_yaz(sonuc, calisma, portfoyler, baslik):
    """Bir çalışmanın portföylerini filtreli ve filtresiz satırlarla yazdırır."""
    satirlar = []
    for portfoy in portfoyler:
        filtreler = ["yok"] if portfoy == "P0" else portfoy_filtreleri(portfoy)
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


def reel_tablo_yaz(sonuc, calisma_sec, baslik):
    """Yıllık dengelemeli, filtresiz portföylerin nominal ve reel ölçülerini yazdırır."""
    satirlar = []
    for portfoy in PORTFOYLER:
        satir = satir_bul(sonuc, calisma_sec(portfoy), portfoy, "yok")
        nominal_kismi = "*" if satir["en_kotu_yil_kismi"] else ""
        reel_kismi = "*" if satir["en_kotu_reel_yil_kismi"] else ""
        satirlar.append({
            "Portföy": portfoy,
            "Başlangıç": satir["baslangic"],
            "Nominal CAGR %": sayi_yaz(satir["cagr_yuzde"], 1, True),
            "Reel CAGR %": sayi_yaz(satir["reel_cagr_yuzde"], 1, True),
            "Yıllık enflasyon %": sayi_yaz(satir["yillik_enflasyon_yuzde"], 1),
            "Maks. düşüş %": sayi_yaz(satir["max_dd_yuzde"], 1),
            "Düşüş tepe > dip": dusus_tarihi(satir),
            "Yıllık vol. %": sayi_yaz(satir["yillik_vol_yuzde"], 1),
            "En kötü yıl nominal %": f"{sayi_yaz(satir['en_kotu_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_yil']}{nominal_kismi})",
            "En kötü yıl reel %": f"{sayi_yaz(satir['en_kotu_reel_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_reel_yil']}{reel_kismi})",
        })
    print(baslik)
    print(pd.DataFrame(satirlar).to_string(index=False))
    print()


def yillik_reel_tablo_yaz(calisma, portfoyler, baslik):
    """Her yıl için TÜFE değişimini ve portföylerin reel getirisini yazdırır."""
    yillik = pd.read_csv(YILLIK_DOSYASI)
    secim = yillik[(yillik["calisma"] == calisma) & (yillik["dengeleme"] == "yillik") & (yillik["filtre"] == "yok") & yillik["portfoy"].isin(portfoyler)]
    tablo = secim.pivot(index="yil", columns="portfoy", values="reel_getiri_yuzde").astype(float)
    tufe = secim.groupby("yil")["tufe_yuzde"].first()
    print(baslik)
    print(pd.concat([tufe.rename("TÜFE"), tablo], axis=1).map(lambda x: sayi_yaz(x, 1, True)).to_string())
    print()


def aralik_2021_yaz():
    """17-24 Aralık 2021 haftasında seçili portföylerin hareketini yazdırır."""
    egriler = pd.read_csv(egri_dosyasi("2006"), index_col="Date", parse_dates=True)
    kolonlar = [f"{portfoy}|yok|yillik" for portfoy in ARALIK_2021_PORTFOYLERI]
    hafta = egriler.loc["2021-12-17":"2021-12-24", kolonlar].dropna()
    hafta.columns = ARALIK_2021_PORTFOYLERI

    gunluk = (hafta / hafta.iloc[0] - 1) * 100
    gunluk.index = gunluk.index.date
    print("17-24 Aralık 2021: 17 Aralık kapanışına göre değişim % (yıllık dengeleme, filtresiz)")
    print(gunluk.map(lambda x: sayi_yaz(x, 1, True)).to_string())
    print()

    ozet = pd.DataFrame({
        "17 > 24 Aralık %": (hafta.iloc[-1] / hafta.iloc[0] - 1) * 100,
        "Hafta içi tepe > dip %": (hafta / hafta.cummax() - 1).min() * 100,
    })
    print(ozet.map(lambda x: sayi_yaz(x, 1, True)).to_string())
    print("P6 kıyaslama için eklendi.")
    print()


def main():
    """Ana tabloları, yıl yıl getirileri ve Aralık 2021 testini yazdırır."""
    sonuc = pd.read_csv(SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    portfoyler = [ad for ad in PORTFOYLER if ad != "P5"]

    reel_tablo_yaz(sonuc, lambda p: "btc" if p == "P5" else "2006", "Tam dönem, yıllık dengeleme, filtresiz: nominal ve reel (P5 Bitcoin döneminden başlar)")
    reel_tablo_yaz(sonuc, lambda p: "btc", "Aynı başlangıçla karşılaştırma (Bitcoin dönemi): nominal ve reel")

    blok_yaz(sonuc, "2006", portfoyler, "Tam dönem, yıllık dengeleme (2006'dan)")
    blok_yaz(sonuc, "btc", ["P0", "P2", "P5"], "Bitcoin dönemi, yıllık dengeleme (aynı başlangıçla karşılaştırma)")

    print("Yıl yıl getiri %, yıllık dengeleme (F: trend filtreli)")
    yillik_tablo_yaz("2006", portfoyler, "2006'dan başlayan portföyler:")
    yillik_tablo_yaz("btc", ["P0", "P2", "P5"], "Bitcoin dönemi:")

    print("Yıl yıl TÜFE ve reel getiri %, yıllık dengeleme, filtresiz")
    yillik_reel_tablo_yaz("2006", portfoyler, "2006'dan başlayan portföyler:")
    yillik_reel_tablo_yaz("btc", ["P0", "P2", "P5"], "Bitcoin dönemi:")
    print("Son yıl (2026) kısmi yıldır. * En kötü yıl kısmi yıl.")
    print()

    aralik_2021_yaz()


if __name__ == "__main__":
    main()
