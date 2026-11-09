import os

import numpy as np
import pandas as pd

from backtest import (
    dusus_bilgisi,
    kontrol_gunleri,
    pozisyon_hesapla,
    sinyal_olustur,
    uygulama_satirlari,
    veri_hazirla,
)
from config import (
    ISLEM_MALIYETLERI,
    KUR_TICKER,
    PORTFOY_KLASORU,
    PORTFOYLER,
    TL_VARLIKLAR,
    tl_dosya_yolu,
)
from tl_donusum import ham_veri_oku

# Dengeleme adı -> pandas dönem kodu (None: hiç dengeleme yok)
DENGELEMELER = {"yok": None, "yillik": "Y", "ceyreklik": "Q"}
FILTRELER = ["yok", "trend"]

DONEMLER = [
    ("tam", None, None),
    ("2006-2015", "2006-01-01", "2015-12-31"),
    ("2016-2026", "2016-01-01", "2026-12-31"),
]

# Bundan kısa dönemlerde yıllık getiri anlamsız olduğu için ölçü üretilmez
EN_KISA_DONEM_GUN = 365

# Portföy takviminin yıllık satır sayısı (hafta içi takvim / Bitcoin'li 7 günlük takvim)
YILLIK_GOZLEM_HAFTA_ICI = 261
YILLIK_GOZLEM_BITCOINLI = 365

SONUC_DOSYASI = f"{PORTFOY_KLASORU}/sonuclar.csv"
YILLIK_DOSYASI = f"{PORTFOY_KLASORU}/yillik_getiriler.csv"


def egri_dosyasi(calisma):
    """Verilen çalışmanın büyüme eğrileri dosyasının yolunu döndürür."""
    return f"{PORTFOY_KLASORU}/egriler_{calisma}.csv"


def varlik_bul(kod):
    """Verilen koda ait varlık tanımını döndürür."""
    return next(v for v in TL_VARLIKLAR if v["kod"] == kod)


def girdileri_hazirla():
    """Varlık verilerini, dolar değer serisini ve USDTRY tarihlerini okur.

    Dolar değeri data/tl/dolar.csv kapanışıdır; son bilinen değeri, Faz 2a'daki
    kur kuralıyla (t'den sonraki ilk USDTRY satırının Open değeri) birebir aynıdır.
    """
    usdtry = ham_veri_oku(KUR_TICKER, pd.Timestamp.now(tz="UTC"))
    dolar = pd.read_csv(tl_dosya_yolu("dolar"), index_col="Date", parse_dates=True)["Close"]
    kodlar = {kod for portfoy in PORTFOYLER.values() for kod in portfoy["agirliklar"] if kod != "dolar"}
    veriler = {kod: veri_hazirla(varlik_bul(kod), usdtry) for kod in kodlar}
    return veriler, dolar, usdtry.index


def pozisyon_olustur(veri, kod, filtre):
    """Bir kovanın pozisyonunu varlığın kendi takviminde döndürür (1 varlık, 0 dolar).

    Filtresizde kova ilk işlem gününden itibaren hep varlıktadır. Filtrelide
    Faz 3'teki TREND kuralı kullanılır: USD sinyali, aylık kontrol, ertesi gün işlem.
    """
    if filtre == "yok":
        hep_varlik = pd.Series(True, index=veri.index)
        tum_gunler = np.ones(len(veri), dtype=bool)
        return pozisyon_hesapla(hep_varlik, tum_gunler, uygulama_satirlari(veri, False))

    sinyal = sinyal_olustur(veri, "TREND", "usd")
    kontrol = kontrol_gunleri(veri.index, "aylik")
    kur_kullanir = varlik_bul(kod)["donusum"] == "yok"
    return pozisyon_hesapla(sinyal, kontrol, uygulama_satirlari(veri, kur_kullanir))


def portfoy_takvimi(agirliklar, veriler, dolar, baslangic):
    """Portföyün günlük değerleme takvimini döndürür.

    Takvim tüm varlıkların birleşimidir; Bitcoin yalnızca onu içeren portföyde eklenir,
    böylece diğer portföyler hafta içi takviminde kalır.
    """
    bitis = min([dolar.index[-1]] + [veri.index[-1] for veri in veriler.values()])
    takvim = dolar.index
    for kod, veri in veriler.items():
        if kod != "bitcoin" or "bitcoin" in agirliklar:
            takvim = takvim.union(veri.index)
    return takvim[(takvim >= baslangic) & (takvim <= bitis)]


def dengeleme_gunleri(takvim, dengeleme):
    """Yılın veya çeyreğin son portföy gününde True olan dizi döndürür."""
    donem_kodu = DENGELEMELER[dengeleme]
    if donem_kodu is None:
        return np.zeros(len(takvim), dtype=bool)
    gunler = pd.Series(takvim, index=takvim)
    son_gunler = gunler.groupby(takvim.to_period(donem_kodu)).transform("max")
    return (son_gunler == gunler).to_numpy(copy=True)


def hedefleri_hesapla(agirliklar, degerler, toplam, maliyetler):
    """Dengeleme hedeflerini, işlem maliyetini de karşılayacak şekilde bulur.

    Maliyet aktarım tutarına, aktarım da maliyete bağlı olduğu için birkaç tekrarla
    çözülür. maliyetler sözlüğünde sadece varlıkta kalacak kovalar bulunur.
    """
    dagitilacak = toplam
    for _ in range(25):
        tahmini_maliyet = sum(oran * abs(agirliklar[kod] * dagitilacak - degerler[kod]) for kod, oran in maliyetler.items())
        dagitilacak = toplam - tahmini_maliyet
    return {kod: agirliklar[kod] * dagitilacak for kod in degerler}


def kova_islem(kova, yeni_pozisyon, aktarim, fiyat, kur, maliyet):
    """Bir kovada o günün işlemini yapar; kasadan çıkan USD, işlem tutarı ve maliyeti döndürür.

    Önce filtre çıkışı, sonra dengeleme aktarımı, en son filtre girişi yapılır.
    Böylece aynı gün gelen filtre ve dengeleme tek işlem gibi maliyetlenir.
    """
    eski_pozisyon = kova["varlikta"]
    kasa_degisimi, tutar, odenen = 0.0, 0.0, 0.0

    if eski_pozisyon and not yeni_pozisyon:
        brut = kova["adet"] * fiyat
        odenen += brut * maliyet
        tutar += brut
        kova["dolar"] = (brut - brut * maliyet) / kur
        kova["adet"] = 0.0

    if aktarim:
        if eski_pozisyon and yeni_pozisyon:
            islem_maliyeti = abs(aktarim) * maliyet
            kova["adet"] += aktarim / fiyat
            kasa_degisimi -= (aktarim + islem_maliyeti) / kur
            tutar += abs(aktarim)
            odenen += islem_maliyeti
        else:
            kova["dolar"] += aktarim / kur
            kasa_degisimi -= aktarim / kur

    if yeni_pozisyon and not eski_pozisyon:
        brut = kova["dolar"] * kur
        odenen += brut * maliyet
        tutar += brut
        kova["adet"] = (brut - brut * maliyet) / fiyat
        kova["dolar"] = 0.0

    kova["varlikta"] = yeni_pozisyon
    return kasa_degisimi, tutar, odenen


def portfoy_calistir(agirliklar, dengeleme, filtre, baslangic, veriler, dolar, kur_satirlari):
    """Bir portföyü çalıştırır; eğri, işlem sayısı ve işlem kayıtlarını döndürür.

    Para başlangıçta dolardadır. Her varlık kendi kovasında tutulur; kova varlıkta ya
    da dolarda durur. Dolar payı ve aktarımların nakit akışı 'kasa'dadır. Dengeleme
    kararı son portföy gününün değerleriyle alınır; her varlık bir sonraki kendi
    işlem gününde (kur oluştuktan sonra) işlem görür.
    """
    takvim = portfoy_takvimi(agirliklar, veriler, dolar, baslangic)
    kodlar = [kod for kod in agirliklar if kod != "dolar"]
    dolar_fiyat = dolar.reindex(takvim, method="ffill").to_numpy()
    dengeleme_gunu = dengeleme_gunleri(takvim, dengeleme)

    fiyat, gun_mu, gunler, pozisyon = {}, {}, {}, {}
    for kod in kodlar:
        parca = veriler[kod].loc[baslangic : takvim[-1]]
        fiyat[kod] = veriler[kod]["fiyat_tl"].reindex(takvim, method="ffill").to_numpy()
        gun_mu[kod] = takvim.isin(parca.index)
        gunler[kod] = parca.index
        pozisyon[kod] = pozisyon_olustur(parca, kod, filtre).reindex(takvim).to_numpy()

    kur0 = dolar_fiyat[0]
    kasa = agirliklar.get("dolar", 0.0) / kur0
    kovalar = {kod: {"adet": 0.0, "dolar": agirliklar[kod] / kur0, "varlikta": False} for kod in kodlar}

    egri = np.zeros(len(takvim))
    kasa_orani = np.zeros(len(takvim))
    islem_sayisi = np.zeros(len(takvim))
    bekleyen = {}
    emirler, islemler = [], []
    en_dusuk_kasa = 0.0

    for i, tarih in enumerate(takvim):
        kur = dolar_fiyat[i]

        for kod in kodlar:
            if not gun_mu[kod][i]:
                continue
            aktarim = 0.0
            if kod in bekleyen and bekleyen[kod][0] == i:
                aktarim = bekleyen.pop(kod)[1]
            kasa_degisimi, tutar, odenen = kova_islem(
                kovalar[kod], bool(pozisyon[kod][i]), aktarim, fiyat[kod][i], kur, ISLEM_MALIYETLERI[kod]
            )
            kasa += kasa_degisimi
            if tutar > 0:
                islem_sayisi[i] += 1
                islemler.append({"tarih": tarih, "kod": kod, "tutar_tl": tutar, "maliyet_tl": odenen})

        degerler = {kod: kovalar[kod]["adet"] * fiyat[kod][i] + kovalar[kod]["dolar"] * kur for kod in kodlar}
        toplam = sum(degerler.values()) + kasa * kur
        egri[i] = toplam
        kasa_orani[i] = kasa * kur / toplam
        en_dusuk_kasa = min(en_dusuk_kasa, kasa_orani[i])

        if not dengeleme_gunu[i]:
            continue
        konum = kur_satirlari.searchsorted(tarih, side="right")
        if konum >= len(kur_satirlari):
            continue
        kur_gunu = kur_satirlari[konum]

        uygulama, maliyetler = {}, {}
        for kod in kodlar:
            satir = max(gunler[kod].searchsorted(tarih, side="right"), gunler[kod].searchsorted(kur_gunu, side="left"))
            if satir >= len(gunler[kod]):
                continue
            uygulama[kod] = takvim.get_loc(gunler[kod][satir])
            if kovalar[kod]["varlikta"] and bool(pozisyon[kod][uygulama[kod]]):
                maliyetler[kod] = ISLEM_MALIYETLERI[kod]

        hedefler = hedefleri_hesapla(agirliklar, degerler, toplam, maliyetler)
        for kod, satir_no in uygulama.items():
            aktarim = hedefler[kod] - degerler[kod]
            if abs(aktarim) > 1e-12 * toplam:
                bekleyen[kod] = (satir_no, aktarim)
                emirler.append({
                    "karar": tarih, "uygulama": takvim[satir_no], "kod": kod, "toplam": toplam,
                    "deger": degerler[kod], "hedef": hedefler[kod], "aktarim": aktarim, "kur_gunu": kur_gunu,
                })

    return {
        "egri": pd.Series(egri, index=takvim),
        "islem": pd.Series(islem_sayisi, index=takvim),
        "kasa_orani": pd.Series(kasa_orani, index=takvim),
        "emirler": emirler,
        "islemler": islemler,
        "en_dusuk_kasa": en_dusuk_kasa,
    }


def donem_olc(egri, islem, yillik_gozlem, baslangic, bitis):
    """Bir eğrinin verilen dönemdeki ölçülerini sözlük olarak döndürür.

    Dönem sürekli çalışan portföyün bir dilimidir: taban değer dönem öncesindeki son
    kapanıştır. Dönem bir yıldan kısaysa None döndürür.
    """
    tarihler = egri.index
    ilk = tarihler.searchsorted(pd.Timestamp(baslangic)) if baslangic else 0
    son = tarihler.searchsorted(pd.Timestamp(bitis), side="right") - 1 if bitis else len(tarihler) - 1
    taban = max(ilk - 1, 0)
    if son <= taban or (tarihler[son] - tarihler[taban]).days < EN_KISA_DONEM_GUN:
        return None

    parca = egri.iloc[taban : son + 1]
    yil = (parca.index[-1] - parca.index[0]).days / 365.25
    cagr = (parca.iloc[-1] / parca.iloc[0]) ** (1 / yil) - 1
    volatilite = np.log(parca).diff().dropna().std() * np.sqrt(yillik_gozlem)
    max_dd, tepe, dip, toparlanma = dusus_bilgisi(parca)
    yillik = yillik_getiri_serisi(parca)

    kotu_yil = int(yillik.idxmin())
    kismi = (kotu_yil == parca.index[1].year and parca.index[1].month != 1) or (
        kotu_yil == parca.index[-1].year and parca.index[-1].month != 12
    )
    return {
        "baslangic": parca.index[0].date(),
        "bitis": parca.index[-1].date(),
        "yil": yil,
        "cagr_yuzde": cagr * 100,
        "max_dd_yuzde": max_dd,
        "dd_tepe": tepe,
        "dd_dip": dip,
        "dd_toparlanma": toparlanma,
        "yillik_vol_yuzde": volatilite * 100,
        "getiri_vol": cagr / volatilite if volatilite > 0 else np.nan,
        "yillik_islem": islem.iloc[taban + 1 : son + 1].sum() / yil,
        "en_kotu_yil": kotu_yil,
        "en_kotu_yil_getiri_yuzde": yillik.min() * 100,
        "en_kotu_yil_kismi": kismi,
    }


def yillik_getiri_serisi(egri):
    """Eğrinin takvim yılı bazında getirilerini oran olarak döndürür."""
    return (1 + egri.pct_change().dropna()).groupby(egri.index[1:].year).prod() - 1


def calisma_yurut(calisma, baslangic, portfoyler, veriler, dolar, kur_satirlari):
    """Bir başlangıç tarihi için portföyleri çalıştırıp sonuçları üretir."""
    satirlar, yillik_satirlar, egriler = [], [], {}
    en_dusuk_kasa = 0.0

    for ad in portfoyler:
        agirliklar = PORTFOYLER[ad]["agirliklar"]
        yillik_gozlem = YILLIK_GOZLEM_BITCOINLI if "bitcoin" in agirliklar else YILLIK_GOZLEM_HAFTA_ICI
        for filtre in FILTRELER:
            for dengeleme in DENGELEMELER:
                sonuc = portfoy_calistir(agirliklar, dengeleme, filtre, baslangic, veriler, dolar, kur_satirlari)
                egri, islem = sonuc["egri"], sonuc["islem"]
                egriler[f"{ad}|{filtre}|{dengeleme}"] = egri
                en_dusuk_kasa = min(en_dusuk_kasa, sonuc["en_dusuk_kasa"])
                kimlik = {"calisma": calisma, "portfoy": ad, "filtre": filtre, "dengeleme": dengeleme}

                for donem, bas, bit in DONEMLER:
                    olcum = donem_olc(egri, islem, yillik_gozlem, bas, bit)
                    if olcum is not None:
                        satirlar.append({**kimlik, "donem": donem, **olcum})

                son_tarih = egri.index[-1]
                for yil, getiri in yillik_getiri_serisi(egri).items():
                    kismi = int(yil) == son_tarih.year and son_tarih.month != 12
                    yillik_satirlar.append({**kimlik, "yil": int(yil), "getiri_yuzde": getiri * 100, "kismi": kismi})

    return satirlar, yillik_satirlar, pd.DataFrame(egriler), en_dusuk_kasa


def main():
    """Tüm portföyleri çalıştırıp sonuçları data/portfoy/ klasörüne kaydeder."""
    os.makedirs(PORTFOY_KLASORU, exist_ok=True)
    veriler, dolar, kur_satirlari = girdileri_hazirla()

    bitcoinsiz = [ad for ad, p in PORTFOYLER.items() if "bitcoin" not in p["agirliklar"]]
    calismalar = [
        ("2006", veriler["gram_altin"].index[0], bitcoinsiz),
        ("btc", veriler["bitcoin"].index[0], list(PORTFOYLER)),
    ]

    tum_satirlar, tum_yillik = [], []
    for calisma, baslangic, portfoyler in calismalar:
        satirlar, yillik, egriler, en_dusuk_kasa = calisma_yurut(calisma, baslangic, portfoyler, veriler, dolar, kur_satirlari)
        tum_satirlar.extend(satirlar)
        tum_yillik.extend(yillik)
        egriler.to_csv(egri_dosyasi(calisma))
        print(f"[TAMAM] Çalışma {calisma}: başlangıç {baslangic.date()}, {', '.join(portfoyler)}. "
              f"En düşük kasa oranı: {en_dusuk_kasa:.3%}")

    pd.DataFrame(tum_satirlar).to_csv(SONUC_DOSYASI, index=False)
    pd.DataFrame(tum_yillik).to_csv(YILLIK_DOSYASI, index=False)
    print()
    print(f"{len(tum_satirlar)} satır -> {SONUC_DOSYASI}")
    print(f"{len(tum_yillik)} satır -> {YILLIK_DOSYASI}")


if __name__ == "__main__":
    main()
