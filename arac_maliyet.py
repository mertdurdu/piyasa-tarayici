import itertools
import os

import numpy as np
import pandas as pd

import portfoy_backtest as pb
import tl_mevduat as tm
import tufe as tufe_kurali
from backtest import dusus_bilgisi
from config import (
    ARAC_ABD_TEMETTU_STOPAJI,
    ARAC_ALTIN_BSMV,
    ARAC_ALTIN_FON_UCRETLERI,
    ARAC_ALTIN_MAKAS,
    ARAC_BIST_FON_UCRETLERI,
    ARAC_ENDEKSLEME_ESIGI,
    ARAC_ETF_DOVIZ_CEVIRME,
    ARAC_ETF_ENDEKSLEME,
    ARAC_ETF_KAZANC_VERGISI,
    ARAC_ETF_KOMISYON,
    ARAC_ETF_SAKLAMA,
    ARAC_ETF_YILLIK_UCRET,
    ARAC_FON_STOPAJ,
    ARAC_KLASORU,
    ARAC_MEVDUAT_STOPAJ,
    ARAC_SECILEN_BIST_UCRETI,
    ARAC_SECILEN_SP_UCRETI,
    ARAC_SP500_TEMETTU_VERIMI,
    ARAC_YABANCI_FON_UCRETLERI,
    MEVDUAT_KODU,
    MEVDUAT_STOPAJ_ORANI,
    PORTFOYLER,
    tl_dosya_yolu,
)

SONUC_DOSYASI = f"{ARAC_KLASORU}/sonuclar.csv"
DUYARLILIK_DOSYASI = f"{ARAC_KLASORU}/duyarlilik.csv"
SECILEN_DOSYASI = f"{ARAC_KLASORU}/secilen.csv"
# Yurt dışı ETF kullanılmayacak (README "Enstrüman kararları"); senaryolar karşılaştırma için kalır
KULLANILMAYACAK = "kullanılmayacak"
AGIRLIKLAR = PORTFOYLER["P10"]["agirliklar"]


def arac(ad, yillik_ucret=0.0, net_temettu=0.0, alis=0.0, satis=0.0, vergi=0.0, endeksleme=False):
    """Bir aracın maliyet ve vergi varsayımlarını tek sözlükte toplar."""
    return {
        "ad": ad, "yillik_ucret": yillik_ucret, "net_temettu": net_temettu, "alis": alis, "satis": satis,
        "vergi": vergi, "endeksleme": endeksleme,
    }


def fon_adi(ucret):
    """Fon senaryosunun adını Türkçe ondalıkla yazar."""
    return "Fon %" + f"{ucret * 100:g}".replace(".", ",")


def ondalik(deger):
    """Sayıyı iki ondalık ve virgülle yazar."""
    return f"{deger:.2f}".replace(".", ",")


def altin_banka(makas=ARAC_ALTIN_MAKAS, bsmv=ARAC_ALTIN_BSMV):
    """Banka altın hesabı: stopaj yok; makasın yarısı her yöne, alımda ayrıca BSMV."""
    return arac("Banka hesabı", alis=makas / 2 + bsmv, satis=makas / 2)


def altin_fon(ucret):
    """Altın fonu: yönetim ücreti fiyattan düşer, kazanç %17,5 stopajlıdır."""
    return arac(fon_adi(ucret), yillik_ucret=ucret, vergi=ARAC_FON_STOPAJ)


def bist_fon(ucret):
    """Hisse senedi yoğun BIST 100 fonu: stopaj %0."""
    return arac(fon_adi(ucret), yillik_ucret=ucret)


def net_temettu(verim=ARAC_SP500_TEMETTU_VERIMI):
    """ABD stopajı düşülmüş yıllık temettü verimini döndürür."""
    return verim * (1 - ARAC_ABD_TEMETTU_STOPAJI)


def sp_etf(vergi=ARAC_ETF_KAZANC_VERGISI, endeksleme=ARAC_ETF_ENDEKSLEME, verim=ARAC_SP500_TEMETTU_VERIMI, doviz=ARAC_ETF_DOVIZ_CEVIRME):
    """Yurt dışı ETF: fon ve saklama ücreti, tek yön komisyon ve kur çevirme, beyan edilen kazanç vergisi."""
    tek_yon = ARAC_ETF_KOMISYON + doviz
    return arac(
        "ETF", yillik_ucret=ARAC_ETF_YILLIK_UCRET + ARAC_ETF_SAKLAMA, net_temettu=net_temettu(verim),
        alis=tek_yon, satis=tek_yon, vergi=vergi, endeksleme=endeksleme,
    )


def sp_fon(ucret, verim=ARAC_SP500_TEMETTU_VERIMI):
    """TEFAS yabancı hisse fonu: ücret fiyattan düşer, kazanç %17,5 stopajlıdır."""
    return arac(fon_adi(ucret), yillik_ucret=ucret, net_temettu=net_temettu(verim), vergi=ARAC_FON_STOPAJ)


def araclari_uygula(veriler, dolar, araclar, stopaj=ARAC_MEVDUAT_STOPAJ):
    """Ücret ve net temettüyü fiyat serilerine işler, mevduatı verilen stopajla yeniden üretir.

    Ücret ve temettü gün sayısıyla bileşik olarak işlenir. Baştaki değer değişmez.
    """
    yeni = dict(veriler)
    for kod, tanim in araclar.items():
        if kod == MEVDUAT_KODU:
            continue
        veri = veriler[kod].copy()
        gun = np.array((veri.index - veri.index[0]).days, dtype=float)
        veri["fiyat_tl"] = veri["fiyat_tl"] * ((1 - tanim["yillik_ucret"]) * (1 + tanim["net_temettu"])) ** (gun / 365)
        yeni[kod] = veri
    endeks = tm.mevduat_endeksi(tm.faiz_oku(), pd.read_csv(tl_dosya_yolu("dolar"), index_col="Date", parse_dates=True).index, stopaj)
    yeni[MEVDUAT_KODU] = pd.DataFrame({"fiyat_tl": endeks["Close"]})
    return yeni


def tufe_ay(tufe, tarih):
    """Tarihin ayı için kullanılabilir son aylık TÜFE değerini döndürür."""
    konum = min(tufe.index.searchsorted(tarih + pd.offsets.MonthEnd(0), side="right") - 1, len(tufe) - 1)
    return tufe.iloc[max(konum, 0)]


def endeksli_maliyet(birim_maliyet, alis_tarihi, satis_tarihi, tufe):
    """Birim maliyeti, elden çıkarma ayı hariç endeks artışı eşiği aşıyorsa endeksler."""
    onceki_ay = (satis_tarihi.to_period("M") - 1).to_timestamp("M")
    oran = tufe_ay(tufe, onceki_ay) / tufe_ay(tufe, alis_tarihi)
    return birim_maliyet * oran if oran - 1 >= ARAC_ENDEKSLEME_ESIGI else birim_maliyet


def fifo_vergi(lotlar, adet, net_birim, tarih, tanim, tufe, tuket=False):
    """İlk giren ilk çıkar sırasıyla satışın vergisini döndürür; zarar vergiyi sıfırın altına indirmez.

    tuket=True ise satılan adetler lotlardan düşülür.
    """
    if tanim["vergi"] == 0 and not tuket:
        return 0.0
    kazanc, kalan = 0.0, adet
    for lot in lotlar:
        if kalan <= 1e-15:
            break
        miktar = min(lot["adet"], kalan)
        maliyet = lot["maliyet"]
        if tanim["endeksleme"]:
            maliyet = endeksli_maliyet(maliyet, lot["tarih"], tarih, tufe)
        kazanc += miktar * (net_birim - maliyet)
        kalan -= miktar
        if tuket:
            lot["adet"] -= miktar
    if tuket:
        lotlar[:] = [lot for lot in lotlar if lot["adet"] > 1e-15]
    return max(kazanc, 0.0) * tanim["vergi"]


def hedefleri_bul(degerler, toplam, araclar, lotlar, fiyatlar, tarih, tufe):
    """Dengeleme hedeflerini maliyet ve satış vergisini karşılayacak şekilde bulur."""
    dagitilacak = toplam
    for _ in range(25):
        tahmini = 0.0
        for kod, tanim in araclar.items():
            if kod not in fiyatlar:
                continue
            fark = AGIRLIKLAR[kod] * dagitilacak - degerler[kod]
            if fark >= 0:
                tahmini += fark * tanim["alis"]
            else:
                adet = -fark / fiyatlar[kod]
                net_birim = fiyatlar[kod] * (1 - tanim["satis"])
                tahmini += -fark * tanim["satis"] + fifo_vergi(lotlar[kod], adet, net_birim, tarih, tanim, tufe)
        dagitilacak = toplam - tahmini
    return {kod: AGIRLIKLAR[kod] * dagitilacak for kod in degerler}


def arac_portfoy_calistir(araclar, baslangic, veriler, dolar, kur_satirlari, tufe, donem_sonu_sat=True):
    """P10'u araç maliyetleri ve gerçekleşen kazanç vergisiyle, yıllık dengelemeyle çalıştırır.

    Zamanlama portfoy_calistir ile aynıdır. Dönem sonunda donem_sonu_sat=True ise her kova
    satılır; net son değer ayrıca döndürülür, eğrinin kendisine vergi yansıtılmaz.
    """
    takvim = pb.portfoy_takvimi(AGIRLIKLAR, veriler, dolar, baslangic)
    kodlar = list(AGIRLIKLAR)
    dolar_fiyat = dolar.reindex(takvim, method="ffill").to_numpy()
    dengeleme_gunu = pb.dengeleme_gunleri(takvim, "yillik")

    fiyat, gun_mu, gunler, pozisyon = {}, {}, {}, {}
    for kod in kodlar:
        parca = veriler[kod].loc[baslangic : takvim[-1]]
        fiyat[kod] = veriler[kod]["fiyat_tl"].reindex(takvim, method="ffill").to_numpy()
        gun_mu[kod] = takvim.isin(parca.index)
        gunler[kod] = parca.index
        pozisyon[kod] = pb.pozisyon_olustur(parca, kod, "yok").reindex(takvim).to_numpy()

    kur0 = dolar_fiyat[0]
    kasa = 0.0
    kovalar = {kod: {"adet": 0.0, "dolar": AGIRLIKLAR[kod] / kur0, "varlikta": False} for kod in kodlar}
    lotlar = {kod: [] for kod in kodlar}
    egri = np.zeros(len(takvim))
    bekleyen = {}
    odenen_vergi, odenen_maliyet = 0.0, 0.0

    for i, tarih in enumerate(takvim):
        kur = dolar_fiyat[i]
        for kod in kodlar:
            if not gun_mu[kod][i]:
                continue
            kova, tanim, p = kovalar[kod], araclar[kod], fiyat[kod][i]
            aktarim = bekleyen.pop(kod)[1] if kod in bekleyen and bekleyen[kod][0] == i else 0.0
            yeni = bool(pozisyon[kod][i])

            if aktarim:
                if kova["varlikta"] and yeni:
                    if aktarim > 0:
                        maliyet = aktarim * tanim["alis"]
                        adet = aktarim / p
                        kova["adet"] += adet
                        lotlar[kod].append({"adet": adet, "maliyet": (aktarim + maliyet) / adet, "tarih": tarih})
                        kasa -= (aktarim + maliyet) / kur
                    else:
                        tutar = -aktarim
                        maliyet = tutar * tanim["satis"]
                        adet = tutar / p
                        vergi = fifo_vergi(lotlar[kod], adet, p * (1 - tanim["satis"]), tarih, tanim, tufe, tuket=True)
                        kova["adet"] -= adet
                        kasa += (tutar - maliyet - vergi) / kur
                        odenen_vergi += vergi
                    odenen_maliyet += maliyet
                else:
                    kova["dolar"] += aktarim / kur
                    kasa -= aktarim / kur

            if yeni and not kova["varlikta"]:
                brut = kova["dolar"] * kur
                maliyet = brut * tanim["alis"]
                adet = (brut - maliyet) / p
                kova["adet"] = adet
                kova["dolar"] = 0.0
                lotlar[kod].append({"adet": adet, "maliyet": brut / adet, "tarih": tarih})
                odenen_maliyet += maliyet
            kova["varlikta"] = yeni

        degerler = {kod: kovalar[kod]["adet"] * fiyat[kod][i] + kovalar[kod]["dolar"] * kur for kod in kodlar}
        toplam = sum(degerler.values()) + kasa * kur
        egri[i] = toplam
        if not dengeleme_gunu[i]:
            continue
        konum = kur_satirlari.searchsorted(tarih, side="right")
        if konum >= len(kur_satirlari):
            continue
        kur_gunu = kur_satirlari[konum]

        uygulama, hesap_fiyat = {}, {}
        for kod in kodlar:
            satir = max(gunler[kod].searchsorted(tarih, side="right"), gunler[kod].searchsorted(kur_gunu, side="left"))
            if satir >= len(gunler[kod]):
                continue
            uygulama[kod] = takvim.get_loc(gunler[kod][satir])
            if kovalar[kod]["varlikta"] and bool(pozisyon[kod][uygulama[kod]]):
                hesap_fiyat[kod] = fiyat[kod][i]

        hedefler = hedefleri_bul(degerler, toplam, araclar, lotlar, hesap_fiyat, tarih, tufe)
        for kod, satir_no in uygulama.items():
            aktarim = hedefler[kod] - degerler[kod]
            if abs(aktarim) > 1e-12 * toplam:
                bekleyen[kod] = (satir_no, aktarim)

    son = takvim[-1]
    net_son = kasa * dolar_fiyat[-1]
    son_vergi = 0.0
    for kod in kodlar:
        kova, tanim, p = kovalar[kod], araclar[kod], fiyat[kod][-1]
        if not donem_sonu_sat:
            net_son += kova["adet"] * p + kova["dolar"] * dolar_fiyat[-1]
            continue
        net_birim = p * (1 - tanim["satis"])
        vergi = fifo_vergi(lotlar[kod], kova["adet"], net_birim, son, tanim, tufe)
        net_son += kova["adet"] * net_birim - vergi + kova["dolar"] * dolar_fiyat[-1]
        son_vergi += vergi
        odenen_maliyet += kova["adet"] * p * tanim["satis"]

    return {
        "egri": pd.Series(egri, index=takvim), "net_son": net_son, "vergi": odenen_vergi + son_vergi,
        "maliyet": odenen_maliyet, "kalan_lot": sum(len(l) for l in lotlar.values()),
    }


def reel_kesim_gunu(egri, tufe, hesap_tarihi):
    """Reel dönemin son günü: TÜFE'si hesap_tarihi'nde yayımlanmış son ayın son portföy günü (tufe.reel_kesit)."""
    reel, _ = tufe_kurali.reel_kesit(egri, tufe, hesap_tarihi)
    if not len(reel):
        raise tufe_kurali.TufeHatasi("Araç koşusunda TÜFE'si yayımlanmış gün yok.")
    return reel.index[-1]


def kesik_girdiler(veriler, dolar, kesim):
    """Fiyat ve dolar serilerini kesim gününde keser (reel dönem koşusu için).

    Ücret ve temettü baştan gün sayısıyla işlendiği için kesmek önceki değerleri değiştirmez.
    """
    return {kod: veri.loc[:kesim] for kod, veri in veriler.items()}, dolar.loc[:kesim]


def iki_kosu(araclar, baslangic, veriler, dolar, kur_satirlari, tufe, hesap_tarihi, donem_sonu_sat=True):
    """Tam dönem koşusunu ve reel dönem sonunda kesilen ikinci koşuyu döndürür: (tam, kesik).

    Kesik koşu aynı girdilerin reel dönem son gününde kesilmiş hâlidir; o gün satış vergisi ve maliyeti
    hesaplanır. Vergi motoru iki koşuda da aynıdır.
    """
    tam = arac_portfoy_calistir(araclar, baslangic, veriler, dolar, kur_satirlari, tufe, donem_sonu_sat)
    kesim = reel_kesim_gunu(tam["egri"], tufe, hesap_tarihi)
    if kesim == tam["egri"].index[-1]:
        return tam, tam
    kisa_veri, kisa_dolar = kesik_girdiler(veriler, dolar, kesim)
    kesik = arac_portfoy_calistir(araclar, baslangic, kisa_veri, kisa_dolar, kur_satirlari, tufe, donem_sonu_sat)
    return tam, kesik


def olc(tam, kesik, tufe, hesap_tarihi):
    """Net son değerle nominal ve reel CAGR'yi, eğriyle en büyük düşüşü hesaplar.

    Nominal CAGR tam dönemin net son değeriyle. Reel CAGR tek TÜFE kuralıyla, reel dönem sonunda kesilen
    koşunun net son değeriyle (o gün satış vergisi ve maliyeti düşülmüş); TÜFE'si hesap_tarihi'nde
    yayımlanmamış günler girmez.
    """
    egri = tam["egri"]
    yil = (egri.index[-1] - egri.index[0]).days / 365.25
    cagr = (tam["net_son"] / egri.iloc[0]) ** (1 / yil) - 1

    kesik_egri = kesik["egri"]
    _, carpan = tufe_kurali.reel_kesit(kesik_egri.iloc[[0, -1]], tufe, hesap_tarihi)
    if len(carpan) != 2:
        raise tufe_kurali.TufeHatasi("Kesik koşunun son gününün TÜFE'si yayımlanmamış.")
    reel_yil = (kesik_egri.index[-1] - kesik_egri.index[0]).days / 365.25
    reel_donem_cagr = (kesik["net_son"] / kesik_egri.iloc[0]) ** (1 / reel_yil) - 1
    enflasyon = (carpan["tufe"].iloc[-1] / carpan["tufe"].iloc[0]) ** (1 / reel_yil) - 1
    return {
        "nominal_cagr": cagr * 100,
        "reel_cagr": ((1 + reel_donem_cagr) / (1 + enflasyon) - 1) * 100,
        "max_dd": dusus_bilgisi(egri)[0],
    }


def calistir(altin, sp, bist, girdiler, mevduat_stopaj=ARAC_MEVDUAT_STOPAJ):
    """Bir araç kombinasyonunu çalıştırıp ölçüleri döndürür."""
    veriler, dolar, kur_satirlari, tufe, baslangic = girdiler
    araclar = {"gram_altin": altin, "sp500": sp, "bist100": bist, MEVDUAT_KODU: arac("Mevduat")}
    uygulanmis = araclari_uygula(veriler, dolar, araclar, mevduat_stopaj)
    hesap = pb.hesap_tarihi(veriler, dolar)
    tam, kesik = iki_kosu(araclar, baslangic, uygulanmis, dolar, kur_satirlari, tufe, hesap)
    return olc(tam, kesik, tufe, hesap)


def girdileri_oku():
    """Mevcut veri okuyucularıyla portföy girdilerini hazırlar (TÜFE: tufe.tufe_oku)."""
    veriler, dolar, kur_satirlari = pb.girdileri_hazirla()
    return veriler, dolar, kur_satirlari, tufe_kurali.tufe_oku(), veriler["gram_altin"].index[0]


def referans_oku(hesap_tarihi=None):
    """Mevcut endeksli P10 sonucunu (yıllık dengeleme, filtresiz, tam dönem) okur.

    hesap_tarihi verilirse sonuç dosyasındaki reel_hesap_tarihi ile aynı olmalıdır; değilse reel fark farklı
    dönemleri karşılaştırırdı ve ValueError verilir (önce portfoy_backtest.py çalıştırılır).
    """
    tablo = pd.read_csv(pb.SONUC_DOSYASI)
    satir = tablo[
        (tablo["calisma"] == "2006") & (tablo["portfoy"] == "P10") & (tablo["filtre"] == "yok")
        & (tablo["dengeleme"] == "yillik") & (tablo["donem"] == "tam")
    ].iloc[0]
    if hesap_tarihi is not None and pd.Timestamp(satir["reel_hesap_tarihi"]) != pd.Timestamp(hesap_tarihi):
        raise ValueError(f"{pb.SONUC_DOSYASI} reel hesap tarihi {satir['reel_hesap_tarihi']}, araç koşusu "
                         f"{pd.Timestamp(hesap_tarihi).date()}; önce portfoy_backtest.py çalıştırılmalı.")
    return {"nominal_cagr": satir["cagr_yuzde"], "reel_cagr": satir["reel_cagr_yuzde"], "max_dd": satir["max_dd_yuzde"]}


def kombinasyonlar():
    """Altın, S&P 500 ve BIST 100 araçlarının tüm kombinasyonlarını üretir."""
    altinlar = [altin_banka()] + [altin_fon(u) for u in ARAC_ALTIN_FON_UCRETLERI]
    splar = [sp_etf()] + [sp_fon(u) for u in ARAC_YABANCI_FON_UCRETLERI]
    bistler = [bist_fon(u) for u in ARAC_BIST_FON_UCRETLERI]
    return altinlar, splar, bistler


def duyarlilik(girdiler, temel):
    """Referans kombinasyondan tek bir varsayımı değiştirerek CAGR etkilerini hesaplar."""
    altin, sp, bist = altin_banka(), sp_etf(), bist_fon(0.015)
    denemeler = [
        ("Altın aracı", "Banka hesabı", dict(altin=altin_banka())),
        ("Altın aracı", "Fon %1", dict(altin=altin_fon(0.01))),
        ("Altın aracı", "Fon %2", dict(altin=altin_fon(0.02))),
        ("Altın makası", "%1", dict(altin=altin_banka(makas=0.01))),
        ("Altın makası", "%1,5", dict(altin=altin_banka(makas=0.015))),
        ("Altın makası", "%3", dict(altin=altin_banka(makas=0.03))),
        ("S&P 500 aracı", "ETF", dict(sp=sp_etf())),
        ("S&P 500 aracı", "Fon %1,5", dict(sp=sp_fon(0.015))),
        ("S&P 500 aracı", "Fon %2,5", dict(sp=sp_fon(0.025))),
        ("S&P 500 aracı", "Fon %2,9", dict(sp=sp_fon(0.029))),
        ("ETF kazanç vergisi", "%0", dict(sp=sp_etf(vergi=0.0))),
        ("ETF kazanç vergisi", "%15", dict(sp=sp_etf(vergi=0.15))),
        ("ETF kazanç vergisi", "%27", dict(sp=sp_etf(vergi=0.27))),
        ("ETF kazanç vergisi", "%40", dict(sp=sp_etf(vergi=0.40))),
        ("ETF endeksleme", "Var", dict(sp=sp_etf(endeksleme=True))),
        ("ETF endeksleme", "Yok", dict(sp=sp_etf(endeksleme=False))),
        ("ETF kur çevirme (tek yön)", "%0,25", dict(sp=sp_etf(doviz=0.0025))),
        ("ETF kur çevirme (tek yön)", "%0,5", dict(sp=sp_etf(doviz=0.005))),
        ("ETF kur çevirme (tek yön)", "%1", dict(sp=sp_etf(doviz=0.01))),
        ("S&P 500 temettü verimi", "%0", dict(sp=sp_etf(verim=0.0))),
        ("S&P 500 temettü verimi", "%1,5", dict(sp=sp_etf(verim=0.015))),
        ("S&P 500 temettü verimi", "%2", dict(sp=sp_etf(verim=0.02))),
        ("BIST 100 fon ücreti", "%0,5", dict(bist=bist_fon(0.005))),
        ("BIST 100 fon ücreti", "%1,5", dict(bist=bist_fon(0.015))),
        ("BIST 100 fon ücreti", "%2,5", dict(bist=bist_fon(0.025))),
        ("Mevduat stopajı", "%15", dict(mevduat_stopaj=MEVDUAT_STOPAJ_ORANI)),
        ("Mevduat stopajı", "%17,5", dict(mevduat_stopaj=ARAC_MEVDUAT_STOPAJ)),
    ]
    satirlar = []
    for varsayim, deger, degisen in denemeler:
        parametre = {"altin": altin, "sp": sp, "bist": bist, **degisen}
        olcum = calistir(parametre["altin"], parametre["sp"], parametre["bist"], girdiler, parametre.get("mevduat_stopaj", ARAC_MEVDUAT_STOPAJ))
        satirlar.append({"varsayim": varsayim, "deger": deger, **olcum, "temelden_fark": olcum["nominal_cagr"] - temel["nominal_cagr"]})
    return pd.DataFrame(satirlar)


def yuzde(deger):
    """Sayıyı işaretli yüzde metnine çevirir."""
    return f"{deger:+.2f}".replace(".", ",")


def secilen_portfoy(girdiler, referans):
    """Seçilen enstrümanlarla P10'u çalıştırır ve mevcut endeksli P10 ile yan yana döndürür.

    Altın: banka hesabı (makas config'den, varsa config_yerel.py'den); S&P 500: TMG ücreti;
    BIST 100: DZE ücreti.
    """
    olcum = calistir(altin_banka(), sp_fon(ARAC_SECILEN_SP_UCRETI), bist_fon(ARAC_SECILEN_BIST_UCRETI), girdiler)
    return pd.DataFrame([
        {"portfoy": "Mevcut endeksli P10", **referans},
        {"portfoy": "Seçilen portföy", **olcum},
    ])


def main():
    """Tüm kombinasyonları çalıştırır, sonuçları data/araclar/ klasörüne yazar ve tabloları yazdırır."""
    os.makedirs(ARAC_KLASORU, exist_ok=True)
    girdiler = girdileri_oku()
    referans = referans_oku(pb.hesap_tarihi(girdiler[0], girdiler[1]))
    altinlar, splar, bistler = kombinasyonlar()

    satirlar = []
    for altin, sp, bist in itertools.product(altinlar, splar, bistler):
        olcum = calistir(altin, sp, bist, girdiler)
        satirlar.append({
            "altin": altin["ad"], "sp500": sp["ad"], "bist100": bist["ad"], **olcum,
            "nominal_fark": olcum["nominal_cagr"] - referans["nominal_cagr"],
            "reel_fark": olcum["reel_cagr"] - referans["reel_cagr"],
            "dd_fark": olcum["max_dd"] - referans["max_dd"],
            "durum": KULLANILMAYACAK if sp["ad"] == "ETF" else "",
        })
    tablo = pd.DataFrame(satirlar).sort_values("nominal_cagr", ascending=False).reset_index(drop=True)
    tablo.to_csv(SONUC_DOSYASI, index=False)

    print(f"Mevcut endeksli P10: nominal %{ondalik(referans['nominal_cagr'])}, reel %{ondalik(referans['reel_cagr'])}, en büyük düşüş %{ondalik(referans['max_dd'])}")
    print(f"Altın makası: %{ARAC_ALTIN_MAKAS * 100:g}".replace(".", ","))
    print()
    gosterim = tablo.copy()
    for sutun in ["nominal_cagr", "reel_cagr", "max_dd", "nominal_fark", "reel_fark", "dd_fark"]:
        gosterim[sutun] = gosterim[sutun].map(yuzde)
    gosterim.columns = ["Altın", "S&P 500", "BIST 100", "Nominal", "Reel", "En büyük düşüş", "Nominal fark", "Reel fark", "Düşüş farkı", "Durum"]
    print(gosterim.to_string(index=False))

    secilen = secilen_portfoy(girdiler, referans)
    secilen.to_csv(SECILEN_DOSYASI, index=False)
    print(f"\nSeçilen portföy (altın banka hesabı, S&P 500 {fon_adi(ARAC_SECILEN_SP_UCRETI)}, BIST 100 {fon_adi(ARAC_SECILEN_BIST_UCRETI)}):")
    for _, satir in secilen.iterrows():
        print(f"  {satir['portfoy']:<20} nominal %{ondalik(satir['nominal_cagr'])}, reel %{ondalik(satir['reel_cagr'])}, en büyük düşüş %{ondalik(satir['max_dd'])}")

    print(f"\nAraç başına ortalama nominal CAGR ({len(tablo)} kombinasyon):")
    for sutun, baslik in [("altin", "Altın"), ("sp500", "S&P 500"), ("bist100", "BIST 100")]:
        ortalama = tablo.groupby(sutun)["nominal_cagr"].mean().sort_values(ascending=False)
        print(f"  {baslik}: " + "; ".join(f"{ad} %{ondalik(deger)}" for ad, deger in ortalama.items()))

    temel = calistir(altin_banka(), sp_etf(), bist_fon(0.015), girdiler)
    etki = duyarlilik(girdiler, temel)
    etki.to_csv(DUYARLILIK_DOSYASI, index=False)
    print(f"\nTek varsayım duyarlılığı (referans: banka altın hesabı, ETF ({KULLANILMAYACAK}), BIST fonu %1,5):")
    print(f"Referans: nominal %{ondalik(temel['nominal_cagr'])}, reel %{ondalik(temel['reel_cagr'])}, en büyük düşüş %{ondalik(temel['max_dd'])}")
    aralik = etki.groupby("varsayim")["nominal_cagr"].agg(lambda s: s.max() - s.min()).sort_values(ascending=False)
    print("\nNominal CAGR aralığı (puan):")
    for ad, deger in aralik.items():
        ayrinti = etki[etki["varsayim"] == ad]
        print(f"  {ondalik(deger):>5}  {ad}: " + "; ".join(f"{d} %{ondalik(n)}" for d, n in zip(ayrinti["deger"], ayrinti["nominal_cagr"])))


if __name__ == "__main__":
    main()
