import pandas as pd

import tufe as tufe_kurali
from backtest import dusus_bilgisi
from config import PORTFOYLER
from gosterge_ozet import sayi_yaz
from portfoy_backtest import SONUC_DOSYASI, YILLIK_DOSYASI, egri_dosyasi, portfoy_filtreleri
from tl_mevduat import faiz_oku

ARALIK_2021_PORTFOYLERI = ["P2", "P7", "P8", "P9", "P6"]
SON_DONEM_PORTFOYLERI = ["P0", "P1", "P2", "P6", "P7", "P8"]
SON_DONEM_YILLARI = [2023, 2024, 2025, 2026]
KARSILASTIRMA_PORTFOYLERI = ["P4", "P7", "P10"]
KARSILASTIRMA_YILLARI = [2018, 2021, 2022, 2023, 2024, 2025]
# Günlük reel düşüşün tepesi bu günse tepe ay içi kur sıçramasıdır (ay sonu eğrisinde görünmez)
KUR_SICRAMASI_GUNU = "2021-12-17"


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
    tablo = tablo[sorted(tablo.columns, key=lambda ad: (int(ad.split()[0][1:]), len(ad)))].astype(float).map(lambda x: sayi_yaz(x, 1, True))
    print(baslik)
    print(tablo.to_string())
    print()


def nokta_tarih(gun):
    """Tarihi tablo dışı metin için gg.aa.yyyy biçiminde yazar."""
    return pd.Timestamp(gun).strftime("%d.%m.%Y")


def reel_tablo_yaz(sonuc, calisma_sec, baslik):
    """Yıllık dengelemeli, filtresiz portföylerin nominal ve reel ölçülerini yazdırır.

    Nominal ölçüler tam dönemde, reel ölçüler reel dönemde (satır başına "Reel son gün"e kadar).
    """
    satirlar = []
    for portfoy in PORTFOYLER:
        satir = satir_bul(sonuc, calisma_sec(portfoy), portfoy, "yok")
        nominal_kismi = "*" if satir["en_kotu_yil_kismi"] else ""
        reel_kismi = "*" if satir["en_kotu_reel_yil_kismi"] else ""
        satirlar.append({
            "Portföy": portfoy,
            "Başlangıç": satir["baslangic"],
            "Nominal CAGR %": sayi_yaz(satir["cagr_yuzde"], 1, True),
            "Reel son gün": satir["reel_son_gun"],
            "Reel dön. nominal %": sayi_yaz(satir["reel_donem_nominal_cagr_yuzde"], 1, True),
            "Yıllık enflasyon %": sayi_yaz(satir["yillik_enflasyon_yuzde"], 1),
            "Reel CAGR %": sayi_yaz(satir["reel_cagr_yuzde"], 1, True),
            "Maks. düşüş %": sayi_yaz(satir["max_dd_yuzde"], 1),
            "Düşüş tepe > dip": dusus_tarihi(satir),
            "Yıllık vol. %": sayi_yaz(satir["yillik_vol_yuzde"], 1),
            "En kötü yıl nominal %": f"{sayi_yaz(satir['en_kotu_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_yil']}{nominal_kismi})",
            "En kötü yıl reel %": f"{sayi_yaz(satir['en_kotu_reel_yil_getiri_yuzde'], 1, True)} ({satir['en_kotu_reel_yil']}{reel_kismi})",
        })
    print(baslik)
    print(pd.DataFrame(satirlar).to_string(index=False))
    print("Reel CAGR = (1 + reel dönem nominal CAGR) / (1 + yıllık enflasyon) - 1; reel dönem TÜFE'si "
          "yayımlanmış son ayda biter.")
    print()


def yillik_reel_tablo_yaz(calisma, portfoyler, baslik):
    """Her yıl için TÜFE değişimini ve portföylerin reel getirisini yazdırır."""
    yillik = pd.read_csv(YILLIK_DOSYASI)
    secim = yillik[(yillik["calisma"] == calisma) & (yillik["dengeleme"] == "yillik") & (yillik["filtre"] == "yok") & yillik["portfoy"].isin(portfoyler)]
    tablo = secim.pivot(index="yil", columns="portfoy", values="reel_getiri_yuzde")[portfoyler].astype(float)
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


def reel_dusus_hesapla(egri, tufe, hesap_tarihi):
    """Bir eğrinin reel en büyük düşüşünü ay sonu ve günlük olarak döndürür (tek TÜFE kuralı).

    İkisi de tufe.reel_kesit ile: TÜFE'si hesap_tarihi'nde yayımlanmamış sondaki günler düşer. Ay sonu = her
    ayın son portföy günü, reel dönem içinde; özetlerde ana rakamdır. Günlük düşüş yan nottur.
    Döndürür: {"ay_sonu": dusus_bilgisi, "gunluk": dusus_bilgisi, "son_gun": reel dönemin son günü}.
    """
    reel, _ = tufe_kurali.reel_kesit(egri, tufe, hesap_tarihi)
    ay_sonu = reel.groupby(reel.index.to_period("M")).tail(1)
    return {
        "ay_sonu": dusus_bilgisi(ay_sonu),
        "gunluk": dusus_bilgisi(reel),
        "son_gun": reel.index[-1].date() if len(reel) else None,
    }


def reel_dusus_olc(portfoy, calisma, tufe, hesap_tarihi):
    """Yıllık dengelemeli, filtresiz portföyün kayıtlı eğrisinden reel düşüşlerini döndürür (reel_dusus_hesapla)."""
    kolon = f"{portfoy}|yok|yillik"
    egri = pd.read_csv(egri_dosyasi(calisma), index_col="Date", parse_dates=True, usecols=["Date", kolon])[kolon].dropna()
    return reel_dusus_hesapla(egri, tufe, hesap_tarihi)


def tepe_dip(bilgi):
    """dusus_bilgisi çıktısının tepe ve dip tarihini yazıya çevirir; düşüş yoksa '-' döndürür."""
    return f"{bilgi[1]} > {bilgi[2]}" if bilgi[1] else "-"


def sicrama_notu(dususler):
    """Günlük reel düşüşün tepesi ay içi kur sıçramasında olan portföyler için tablo altı notu döndürür."""
    adlar = [ad for ad, d in dususler.items() if str(d["gunluk"][1]) == KUR_SICRAMASI_GUNU]
    if not adlar:
        return None
    return (f"Günlük reel düşüş yan nottur. Tepesi {nokta_tarih(KUR_SICRAMASI_GUNU)} olan portföylerde "
            f"({', '.join(adlar)}) tepe ay içi kur sıçraması artefaktıdır; ay sonu eğrisinde görünmez.")


def toparlanma_yaz(tarih):
    """Toparlanma tarihini yazıya çevirir; toparlanma yoksa 'toparlanmadı' döndürür."""
    return "toparlanmadı" if pd.isna(tarih) else tarih


def reel_dusus_tablo_yaz(sonuc):
    """Yıllık dengelemeli, filtresiz portföylerin nominal ve reel en büyük düşüşlerini yazdırır.

    Reel düşüşün ana rakamı ay sonu eğrisidir; günlük reel düşüş yan not olarak yanında.
    """
    tufe = tufe_kurali.tufe_oku()
    satirlar, dususler = [], {}
    for portfoy in PORTFOYLER:
        calisma = "btc" if portfoy == "P5" else "2006"
        nominal = satir_bul(sonuc, calisma, portfoy, "yok")
        reel = reel_dusus_olc(portfoy, calisma, tufe, nominal["reel_hesap_tarihi"])
        dususler[portfoy] = reel
        satirlar.append({
            "Portföy": portfoy,
            "Başlangıç": nominal["baslangic"],
            "Nominal düşüş %": sayi_yaz(nominal["max_dd_yuzde"], 1),
            "Nominal tepe > dip": dusus_tarihi(nominal),
            "Reel son gün": reel["son_gun"],
            "Reel düşüş % (ay sonu)": sayi_yaz(reel["ay_sonu"][0], 1),
            "Reel tepe > dip (ay sonu)": tepe_dip(reel["ay_sonu"]),
            "Reel toparlanma (ay sonu)": toparlanma_yaz(reel["ay_sonu"][3]),
            "Günlük reel düşüş %": sayi_yaz(reel["gunluk"][0], 1),
            "Günlük tepe > dip": tepe_dip(reel["gunluk"]),
        })
    print("Nominal ve reel en büyük düşüş, tam dönem, yıllık dengeleme, filtresiz. Nominal tam dönemde, reel "
          "\"Reel son gün\"e kadar; ana rakam ay sonu eğrisi (ayın son portföy günü).")
    print(tufe_kurali.KURAL_ETIKETI)
    print(pd.DataFrame(satirlar).to_string(index=False))
    notu = sicrama_notu(dususler)
    if notu:
        print(notu)
    print()


def son_donem_tablo_yaz():
    """Son yılların nominal ve reel getirilerini, TÜFE'yi ve ortalama mevduat faizini yazdırır."""
    yillik = pd.read_csv(YILLIK_DOSYASI)
    secim = yillik[
        (yillik["calisma"] == "2006") & (yillik["dengeleme"] == "yillik") & (yillik["filtre"] == "yok")
        & yillik["portfoy"].isin(SON_DONEM_PORTFOYLERI) & yillik["yil"].isin(SON_DONEM_YILLARI)
    ]
    faiz = faiz_oku()
    ozet = pd.DataFrame({
        "TÜFE %": secim.groupby("yil")["tufe_yuzde"].first(),
        "Ort. mevduat faizi %": faiz.groupby(faiz.index.year).mean().reindex(SON_DONEM_YILLARI),
    })

    print("Son dönem: TÜFE değişimi ve mevduat faizinin yıllık ortalaması (brüt, yıllık bileşik, stopaj öncesi)")
    print(ozet.map(lambda x: sayi_yaz(x, 1)).to_string())
    print()
    for kolon, baslik in [("getiri_yuzde", "Nominal getiri %"), ("reel_getiri_yuzde", "Reel getiri %")]:
        tablo = secim.pivot(index="yil", columns="portfoy", values=kolon)[SON_DONEM_PORTFOYLERI].astype(float)
        print(f"Son dönem: {baslik} (yıllık dengeleme, filtresiz)")
        print(tablo.map(lambda x: sayi_yaz(x, 1, True)).to_string())
        print()
    print(kismi_yil_notu(secim))
    print()


def kismi_yil_notu(secim):
    """Son (kısmi) yılın nominal ve reel bitişini yıllık getiri satırlarından yazar."""
    son_yil = int(secim["yil"].max())
    kismi = secim[(secim["yil"] == son_yil) & secim["kismi"].astype(bool)]
    if kismi.empty:
        return f"{son_yil} tam yıldır."
    reel_son = kismi["reel_son_gun"].dropna()
    reel_metni = (f"TÜFE ve reel getiri {nokta_tarih(reel_son.iloc[0])} tarihine kadar" if len(reel_son)
                  else "TÜFE ve reel getiri yok")
    return (f"{son_yil} kısmi yıldır: nominal getiri son veri gününe, {reel_metni} (TÜFE'si yayımlanmamış "
            "günler girmez), faiz ortalaması son haftalık veriye kadardır.")


def karsilastirma_tablo_yaz(sonuc):
    """P4, P7 ve P10'un ölçülerini ve seçili yılların reel getirilerini yan yana yazdırır.

    Nominal ve reel birlikte; reel düşüşün ana rakamı ay sonu, günlük düşüş yan not.
    """
    tufe = tufe_kurali.tufe_oku()
    sutunlar, dususler = {}, {}
    for portfoy in KARSILASTIRMA_PORTFOYLERI:
        s = satir_bul(sonuc, "2006", portfoy, "yok")
        reel = reel_dusus_olc(portfoy, "2006", tufe, s["reel_hesap_tarihi"])
        dususler[portfoy] = reel
        nominal_kismi = "*" if s["en_kotu_yil_kismi"] else ""
        reel_kismi = "*" if s["en_kotu_reel_yil_kismi"] else ""
        sutunlar[portfoy] = {
            "Nominal CAGR %": sayi_yaz(s["cagr_yuzde"], 1, True),
            "Reel son gün": s["reel_son_gun"],
            "Reel dönem nominal CAGR %": sayi_yaz(s["reel_donem_nominal_cagr_yuzde"], 1, True),
            "Yıllık enflasyon %": sayi_yaz(s["yillik_enflasyon_yuzde"], 1),
            "Reel CAGR %": sayi_yaz(s["reel_cagr_yuzde"], 1, True),
            "Nominal düşüş %": sayi_yaz(s["max_dd_yuzde"], 1),
            "Nominal tepe > dip": dusus_tarihi(s),
            "Nominal toparlanma": toparlanma_yaz(s["dd_toparlanma"]),
            "Reel düşüş % (ay sonu)": sayi_yaz(reel["ay_sonu"][0], 1),
            "Reel tepe > dip (ay sonu)": tepe_dip(reel["ay_sonu"]),
            "Reel toparlanma (ay sonu)": toparlanma_yaz(reel["ay_sonu"][3]),
            "Günlük reel düşüş % (yan not)": sayi_yaz(reel["gunluk"][0], 1),
            "Günlük tepe > dip": tepe_dip(reel["gunluk"]),
            "Yıllık vol. %": sayi_yaz(s["yillik_vol_yuzde"], 1),
            "En kötü yıl nominal %": f"{sayi_yaz(s['en_kotu_yil_getiri_yuzde'], 1, True)} ({s['en_kotu_yil']}{nominal_kismi})",
            "En kötü yıl reel %": f"{sayi_yaz(s['en_kotu_reel_yil_getiri_yuzde'], 1, True)} ({s['en_kotu_reel_yil']}{reel_kismi})",
        }
    print("P4, P7, P10: tam dönem, yıllık dengeleme, filtresiz (* kısmi yıl). Nominal tam dönemde, reel "
          "\"Reel son gün\"e kadar.")
    print(pd.DataFrame(sutunlar).to_string())
    notu = sicrama_notu(dususler)
    if notu:
        print(notu)
    print()

    yillik = pd.read_csv(YILLIK_DOSYASI)
    secim = yillik[
        (yillik["calisma"] == "2006") & (yillik["dengeleme"] == "yillik") & (yillik["filtre"] == "yok")
        & yillik["portfoy"].isin(KARSILASTIRMA_PORTFOYLERI) & yillik["yil"].isin(KARSILASTIRMA_YILLARI)
    ]
    tablo = secim.pivot(index="yil", columns="portfoy", values="reel_getiri_yuzde")[KARSILASTIRMA_PORTFOYLERI].astype(float)
    print("Seçili yılların reel getirisi %")
    print(tablo.map(lambda x: sayi_yaz(x, 1, True)).to_string())
    print()


def main():
    """Ana tabloları, yıl yıl getirileri, Aralık 2021 testini ve ek analizleri yazdırır."""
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
    print("Son yıl kısmi yıldır: nominal getiri son veri gününe, TÜFE ve reel getiri TÜFE'si yayımlanmış son aya "
          "kadardır. * En kötü yıl kısmi yıl.")
    print()

    aralik_2021_yaz()
    reel_dusus_tablo_yaz(sonuc)
    son_donem_tablo_yaz()
    karsilastirma_tablo_yaz(sonuc)


if __name__ == "__main__":
    main()
