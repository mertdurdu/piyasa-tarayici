"""Tek seferlik sağlamlık analizi: BIST 100 getiri endeksi ve reel en büyük düşüş.

İki soruyu yanıtlar:
1) BIST 100 fiyat endeksi yerine getiri endeksi (EVDS TP.MK.G.BILESIK) kullanılırsa
   P4 ve P10'un nominal/reel CAGR'ı ve en büyük düşüşü ne olur?
2) P10, P4 ve P7'nin reel en büyük düşüşü günlük ve ay sonu eğrisiyle ne çıkar?

Reel ölçüler tek TÜFE kuralıyladır (tufe.reel_kesit; hesap tarihi koşunun takvim bitişi). (a) ve (b) yöntemleri
eski "yayımlanmış son TÜFE" yazımıyla yalnızca yöntem karşılaştırması olarak kalır; bu dosyadaki yerel
fonksiyondadır ve hiçbir sonuç dosyasına girmez.

Mevcut fonksiyonları yalnızca içe aktarır; BIST serisi yalnızca bellekte değiştirilir.
Tek çıktısı raporlar/analiz_saglamlik.md'dir. data/ altındaki hiçbir dosyaya yazmaz;
bunu başta ve sonda alınan SHA-256 özetleriyle denetler.
Plan: raporlar/analiz_plan.md.
Tek seferlik analiz (20.11.2026; tek TÜFE kuralına Parça 0'da geçti); sonuç raporlar/analiz_saglamlik.md, git dışı.
"""

import glob
import hashlib
import os
import sys

import pandas as pd

import tufe as tufe_kurali
from backtest import dusus_bilgisi
from config import PORTFOYLER, TUFE_YAYIN_GUNU, evds_dosya_yolu, tl_dosya_yolu
from gosterge_ozet import sayi_yaz
from portfoy_backtest import (
    YILLIK_GOZLEM_HAFTA_ICI,
    donem_olc,
    egri_dosyasi,
    girdileri_hazirla,
    hesap_tarihi,
    portfoy_calistir,
)
from portfoy_ozet import reel_dusus_hesapla, reel_dusus_olc

RAPOR_DOSYASI = "raporlar/analiz_saglamlik.md"
KORUNAN_DESENLER = ["data/portfoy/*.csv", "data/evds/*.csv", "data/tl/*.csv", "data/gostergeler/*.csv"]

CALISMA = "2006"
FILTRE = "yok"
DENGELEME = "yillik"

# Kendi kendini doğrulama hedefleri: nominal CAGR %, reel CAGR % (tek TÜFE kuralı), nominal en büyük düşüş %
HEDEFLER = {
    "P10": (25.66, 5.68, -22.90),
    "P4": (27.68, 7.34, -29.00),
    "P7": (28.23, 7.89, -27.78),
}
TOLERANS = 0.01

# raporlar/veri_kaynaklari.md §6d'deki getiri endeksli P10: nominal CAGR %, nominal en büyük düşüş %
# (üreten betik kayıp; yalnızca uyarı). Oradaki reel değer (6,361) eski TÜFE kuralına aitti, karşılaştırılmaz.
ESKI_GETIRI_P10 = (26.408, -22.835)

# Akıl kontrolü: oran farkı (1 + getiri) / (1 + fiyat) − 1 bu aralığın dışındaysa ŞÜPHELİ
ORAN_ALT, ORAN_UST = 0.0, 0.06

BIST_PORTFOYLERI = ["P4", "P10"]
DUSUS_PORTFOYLERI = ["P10", "P4", "P7"]
ARALIK_2021_GUNLERI = ["2021-11-30", "2021-12-17", "2021-12-31", "2022-01-05"]


def ozetleri_al():
    """Korunan veri dosyalarının SHA-256 özetlerini sözlük olarak döndürür."""
    ozetler = {}
    for desen in KORUNAN_DESENLER:
        for yol in sorted(glob.glob(desen)):
            with open(yol, "rb") as dosya:
                ozetler[yol] = hashlib.sha256(dosya.read()).hexdigest()
    return ozetler


def getiri_endeksi_oku():
    """EVDS BIST 100 getiri endeksini günlük seri olarak döndürür."""
    return pd.read_csv(evds_dosya_yolu("bist100_getiri"), index_col="Date", parse_dates=True)["Deger"]


def getiri_verisi(bist, getiri):
    """BIST tablosunun fiyat sütununu getiri endeksiyle değiştirir; takvim aynı kalır.

    Getiri endeksinde karşılığı olmayan BIST günleri önceki değerle doldurulur.
    Doldurulan günlerin listesi de döndürülür.
    """
    yeni = bist.copy()
    yeni["fiyat_tl"] = getiri.reindex(bist.index, method="ffill")
    if yeni["fiyat_tl"].isna().any():
        raise ValueError("Getiri endeksi BIST takviminin başını kapsamıyor")
    return yeni, list(bist.index.difference(getiri.index))


def calistir(portfoy, veriler, dolar, kur_satirlari):
    """Portföyü 2006 çalışması, filtresiz ve yıllık dengelemeyle çalıştırıp eğrisini döndürür."""
    baslangic = veriler["gram_altin"].index[0]
    agirliklar = PORTFOYLER[portfoy]["agirliklar"]
    return portfoy_calistir(agirliklar, DENGELEME, FILTRE, baslangic, veriler, dolar, kur_satirlari)


def ay_sonu_egrisi(egri, son_ay):
    """Her ayın son portföy gününün değerini, verilen aya kadar döndürür."""
    gunler = pd.Series(egri.index, index=egri.index)
    son_gunler = gunler.groupby(egri.index.to_period("M")).max()
    son_gunler = son_gunler[son_gunler.index <= son_ay]
    return egri.loc[pd.DatetimeIndex(son_gunler.to_numpy())]


def _karsilastirma_yayimlanmis_son_tufe(tufe, tarihler):
    """YALNIZCA YÖNTEM KARŞILAŞTIRMASI; hiçbir sonuç dosyasına girmez, başka modül kullanmaz.

    Eski reel düşüş yazımı: her tarihte o güne kadar yayımlanmış SON TÜFE (ayın endeksi izleyen ayın
    TUFE_YAYIN_GUNU. gününde yayımlanmış sayılır). Tek kuraldan farkı: tarihin kendi ayının TÜFE'si yerine
    önceki bir ayınkini kullanır. Döndürür: (TÜFE değerleri, kullanılan TÜFE ayları), tarihler indeksli.
    """
    yayin = pd.Series(tufe.index, index=tufe.index + pd.Timedelta(days=TUFE_YAYIN_GUNU))
    aylar = yayin.reindex(tarihler, method="ffill")
    return pd.Series(tufe.reindex(aylar.to_numpy()).to_numpy(), index=tarihler), aylar


def dusus_dort_yontem(egri, tufe, hesap):
    """Nominal ve reel en büyük düşüşü dört yöntemle döndürür.

    (a) Günlük eğri / yayımlanmış son TÜFE (eski yazım; yalnızca karşılaştırma). Tam dönem.
    (b) Ay sonu eğrisi / yayımlanmış son TÜFE (eski yazım; yalnızca karşılaştırma): örnekleme etkisi.
    (c) Ay sonu eğrisi, tek kural (tufe.reel_kesit; portfoy_ozet ana rakamı).
    (d) Günlük eğri, tek kural (portfoy_ozet yan notu).
    (b), (c) ve (d) reel dönemin son gününde biter.
    """
    reel, _ = tufe_kurali.reel_kesit(egri, tufe, hesap)
    son_gun = reel.index[-1]
    aylik = ay_sonu_egrisi(egri, son_gun.to_period("M"))
    tek = reel_dusus_hesapla(egri, tufe, hesap)
    return {
        "a": (dusus_bilgisi(egri), dusus_bilgisi(egri / _karsilastirma_yayimlanmis_son_tufe(tufe, egri.index)[0]),
              egri.index[-1]),
        "b": (dusus_bilgisi(aylik), dusus_bilgisi(aylik / _karsilastirma_yayimlanmis_son_tufe(tufe, aylik.index)[0]),
              aylik.index[-1]),
        "c": (dusus_bilgisi(aylik), tek["ay_sonu"], aylik.index[-1]),
        "d": (dusus_bilgisi(egri.loc[:son_gun]), tek["gunluk"], son_gun),
    }


def dusus_yaz(bilgi):
    """dusus_bilgisi çıktısını 'düşüş % (tepe > dip)' biçiminde yazar."""
    dusus, tepe, dip, _ = bilgi
    if tepe is None:
        return "0,0"
    return f"{sayi_yaz(dusus, 2)} ({tepe} > {dip})"


def toparlanma_yaz(bilgi):
    """Toparlanma tarihini yazar; yoksa 'toparlanmadı' döndürür."""
    return "toparlanmadı" if bilgi[3] is None else str(bilgi[3])


def tablo(basliklar, satirlar):
    """Markdown tablosu satırlarını döndürür."""
    cikti = ["| " + " | ".join(basliklar) + " |", "|" + "---|" * len(basliklar)]
    cikti += ["| " + " | ".join(str(h) for h in satir) + " |" for satir in satirlar]
    return cikti


def kendi_kendini_dogrula(olcumler, egriler, tufe, hesap):
    """B1: Fiyat endeksli sonuçları hedeflerle ve kayıtlı eğriden reel düşüşle karşılaştırır.

    Reel düşüş (ay sonu ve günlük, tek kural) bellekteki eğriyle ve kayıtlı eğriyle aynı olmalı.
    Hata satırlarını ve rapor satırlarını döndürür.
    """
    hatalar, satirlar = [], []
    kayitli_egriler = pd.read_csv(egri_dosyasi(CALISMA), index_col="Date", parse_dates=True)
    for portfoy, hedef in HEDEFLER.items():
        o = olcumler[(portfoy, "fiyat")]
        bulunan = (o["cagr_yuzde"], o["reel_cagr_yuzde"], o["max_dd_yuzde"])
        farklar = [b - h for b, h in zip(bulunan, hedef)]
        tuttu = all(abs(f) <= TOLERANS for f in farklar)

        egri = egriler[(portfoy, "fiyat")]
        kayitli = kayitli_egriler[f"{portfoy}|{FILTRE}|{DENGELEME}"].dropna()
        egri_farki = float((egri - kayitli.reindex(egri.index)).abs().max())
        bellek = reel_dusus_hesapla(egri, tufe, hesap)
        dosya = reel_dusus_olc(portfoy, CALISMA, tufe, hesap)
        reel_tuttu = all(
            abs(bellek[k][0] - dosya[k][0]) < 1e-9 and bellek[k][1:] == dosya[k][1:] for k in ("ay_sonu", "gunluk")
        )

        if not tuttu:
            hatalar.append(f"{portfoy}: bulunan {bulunan}, hedef {hedef}, fark {farklar}")
        if not reel_tuttu:
            hatalar.append(f"{portfoy}: bellekteki reel düşüş {bellek}, kayıtlı eğriden {dosya}")
        if not egri_farki < 1e-9:
            hatalar.append(f"{portfoy}: kayıtlı eğriyle en büyük fark {egri_farki}")

        satirlar.append([
            portfoy,
            " / ".join(sayi_yaz(h, 2, True) for h in hedef),
            " / ".join(sayi_yaz(b, 4, True) for b in bulunan),
            " / ".join(sayi_yaz(f, 4, True) for f in farklar),
            f"{egri_farki:.1e}",
            (f"ay sonu {sayi_yaz(bellek['ay_sonu'][0], 4)}, günlük {sayi_yaz(bellek['gunluk'][0], 4)}"
             if reel_tuttu else "TUTMADI"),
            "tuttu" if tuttu and reel_tuttu else "TUTMADI",
        ])
    basliklar = ["Portföy", "Hedef (nom. / reel / düşüş)", "Bulunan", "Fark (puan)", "Kayıtlı eğriyle fark",
                 "Reel düşüş bellek = kayıtlı", "Sonuç"]
    return hatalar, tablo(basliklar, satirlar)


def akil_kontrolu(getiri, bitis):
    """B2: Fiyat ve getiri endeksinin yıllık getirilerini ortak günlerde karşılaştırır."""
    fiyat = pd.read_csv(tl_dosya_yolu("bist100"), index_col="Date", parse_dates=True)["Close"]
    ortak = fiyat.index.intersection(getiri.index)
    ortak = ortak[ortak <= bitis]
    f, g = fiyat.loc[ortak], getiri.loc[ortak]

    yil_sonu_f = f.groupby(ortak.year).last()
    yil_sonu_g = g.groupby(ortak.year).last()
    yillik_f = yil_sonu_f.pct_change().dropna()
    yillik_g = yil_sonu_g.pct_change().dropna()
    yillik_f, yillik_g = yillik_f.loc[2006:], yillik_g.loc[2006:]
    oran = (1 + yillik_g) / (1 + yillik_f) - 1

    satirlar, supheli = [], []
    for yil in yillik_f.index:
        isaret = "ŞÜPHELİ" if oran[yil] < ORAN_ALT or oran[yil] > ORAN_UST else ""
        if isaret:
            supheli.append(int(yil))
        kismi = " (kısmi)" if yil == bitis.year and bitis.month != 12 else ""
        satirlar.append([
            f"{yil}{kismi}", sayi_yaz(yillik_f[yil] * 100, 1, True), sayi_yaz(yillik_g[yil] * 100, 1, True),
            sayi_yaz((yillik_g[yil] - yillik_f[yil]) * 100, 1, True), sayi_yaz(oran[yil] * 100, 2, True), isaret,
        ])
    bilgi = (f"Ortak gün: {len(ortak)} ({ortak[0].date()} – {ortak[-1].date()}). "
             f"Yahoo fiyatında olup EVDS'de olmayan gün: {len(fiyat.loc[:bitis].index.difference(getiri.index))}. "
             f"EVDS'de olup Yahoo fiyatında olmayan gün (aynı aralıkta): "
             f"{len(getiri.loc[fiyat.index[0]:bitis].index.difference(fiyat.index))}.")
    basliklar = ["Yıl", "Fiyat endeksi %", "Getiri endeksi %", "Puan farkı", "Oran farkı %", "İşaret"]
    return supheli, bilgi, tablo(basliklar, satirlar)


def aralik_2021_tablosu(egri, tufe, hesap):
    """P10 (fiyat) için Aralık 2021 çevresinde eğriyi ve iki TÜFE eşlemesini gösterir.

    Yayımlanmış son TÜFE eski yazımdır (yalnızca karşılaştırma); aynı ay tek kuraldır (tufe.reel_carpan).
    """
    gunler = pd.DatetimeIndex([egri.index.asof(pd.Timestamp(gun)) for gun in ARALIK_2021_GUNLERI])
    yayin, yayin_aylari = _karsilastirma_yayimlanmis_son_tufe(tufe, gunler)
    ayni = tufe_kurali.reel_carpan(gunler, tufe, hesap)
    satirlar = []
    for tarih in gunler:
        satirlar.append([
            tarih.date(), sayi_yaz(egri[tarih], 4), yayin_aylari[tarih].strftime("%Y-%m"), sayi_yaz(yayin[tarih], 2),
            sayi_yaz(egri[tarih] / yayin[tarih], 4), str(ayni.at[tarih, "tufe_ayi"]), sayi_yaz(ayni.at[tarih, "tufe"], 2),
            sayi_yaz(egri[tarih] / ayni.at[tarih, "tufe"], 4),
        ])
    basliklar = ["Tarih", "Nominal eğri", "Yayımlanmış son TÜFE ayı", "TÜFE", "Reel (yayımlanmış son TÜFE)",
                 "Aynı ay (tek kural)", "TÜFE", "Reel (tek kural)"]
    return tablo(basliklar, satirlar)


def main():
    """Analizi çalıştırır, sonucu raporlar/analiz_saglamlik.md'ye yazar."""
    once = ozetleri_al()
    if not once:
        sys.exit("[HATA] Korunan veri dosyası bulunamadı; data/ klasörü yok mu?")

    veriler, dolar, kur_satirlari = girdileri_hazirla()
    tufe = tufe_kurali.tufe_oku()
    hesap = hesap_tarihi(veriler, dolar)
    getiri = getiri_endeksi_oku()
    bist_getiri, doldurulan = getiri_verisi(veriler["bist100"], getiri)
    seriler = {"fiyat": veriler, "getiri": {**veriler, "bist100": bist_getiri}}

    egriler, olcumler = {}, {}
    for portfoy in DUSUS_PORTFOYLERI:
        for seri in (["fiyat", "getiri"] if portfoy in BIST_PORTFOYLERI else ["fiyat"]):
            sonuc = calistir(portfoy, seriler[seri], dolar, kur_satirlari)
            egriler[(portfoy, seri)] = sonuc["egri"]
            olcumler[(portfoy, seri)] = donem_olc(sonuc["egri"], sonuc["islem"], YILLIK_GOZLEM_HAFTA_ICI,
                                                  None, None, tufe, hesap)

    # B1
    hatalar, b1_satirlari = kendi_kendini_dogrula(olcumler, egriler, tufe, hesap)
    if hatalar:
        print("[DUR] Kendi kendini doğrulama tutmadı:")
        for hata in hatalar:
            print("  " + hata)
        sys.exit(1)

    eski_fark = [b - e for b, e in zip(
        (olcumler[("P10", "getiri")][k] for k in ("cagr_yuzde", "max_dd_yuzde")),
        ESKI_GETIRI_P10,
    )]
    eski_tuttu = all(abs(f) <= TOLERANS for f in eski_fark)

    # B2
    bitis = veriler["bist100"].index[-1]
    supheli, b2_bilgi, b2_satirlari = akil_kontrolu(getiri, bitis)

    # B3 ve B4
    b3, b4 = [], []
    dusus = {anahtar: dusus_dort_yontem(egri, tufe, hesap) for anahtar, egri in egriler.items()}
    for portfoy in BIST_PORTFOYLERI:
        for seri in ["fiyat", "getiri"]:
            o = olcumler[(portfoy, seri)]
            nominal = dusus[(portfoy, seri)]["a"][0]
            ay_sonu, gunluk = dusus[(portfoy, seri)]["c"][1], dusus[(portfoy, seri)]["d"][1]
            b3.append([
                portfoy, seri, sayi_yaz(o["cagr_yuzde"], 2, True), sayi_yaz(o["reel_cagr_yuzde"], 2, True),
                dusus_yaz(nominal), dusus_yaz(ay_sonu), toparlanma_yaz(ay_sonu), dusus_yaz(gunluk),
            ])
    for portfoy in DUSUS_PORTFOYLERI:
        for seri in (["fiyat", "getiri"] if portfoy in BIST_PORTFOYLERI else ["fiyat"]):
            for yontem in ["a", "b", "c", "d"]:
                nominal, reel, son = dusus[(portfoy, seri)][yontem]
                b4.append([portfoy, seri, yontem, son.date(), dusus_yaz(nominal), dusus_yaz(reel),
                           toparlanma_yaz(reel)])

    ara = ozetleri_al()
    if ara != once:
        degisen = sorted(y for y in set(once) | set(ara) if once.get(y) != ara.get(y))
        sys.exit(f"[HATA] Korunan dosyalar değişti: {degisen}")
    b0_sonuc = "değişmedi"

    p10a, p10b, p10c, p10d = (dusus[("P10", "fiyat")][y][1] for y in ["a", "b", "c", "d"])
    reel_son = dusus[("P10", "fiyat")]["d"][2].date()

    satirlar = [
        "# Sağlamlık analizi: BIST 100 getiri endeksi ve reel en büyük düşüş",
        "",
        f"Üreten: `analiz_saglamlik.py` (tek seferlik). Plan: `raporlar/analiz_plan.md`. Çalışma {CALISMA}, "
        f"filtre \"{FILTRE}\", dengeleme \"{DENGELEME}\", tam dönem: {egriler[('P10', 'fiyat')].index[0].date()} – "
        f"{bitis.date()}. Reel hesap tarihi (koşunun takvim bitişi) {hesap.date()}; reel dönem {reel_son}'de "
        "biter (TÜFE'si yayımlanmamış günler girmez).",
        "",
        "## B0. Yazma koruması",
        "",
        f"Korunan {len(once)} dosyanın ({', '.join(f'`{d}`' for d in KORUNAN_DESENLER)}) SHA-256 özeti "
        f"başta ve hesaplardan sonra karşılaştırıldı: {b0_sonuc}. Rapor yazıldıktan sonra bir kez daha "
        "karşılaştırılır; değişirse betik hata verir.",
        "",
        "## B1. Kendi kendini doğrulama (fiyat endeksi)",
        "",
        f"Tolerans ±{sayi_yaz(TOLERANS, 2)} puan. Reel CAGR tek TÜFE kuralıyla (`tufe.reel_kesit`). Reel düşüş "
        "(ay sonu ve günlük, tek kural), bellekteki eğriyle `portfoy_ozet.reel_dusus_olc` (kayıtlı "
        "`egriler_2006.csv`) karşılaştırılarak denetlendi.",
        "",
        *b1_satirlari,
        "",
        "Çapraz kontrol (`raporlar/veri_kaynaklari.md` §6d, üreten betik kayıp): getiri endeksli P10 nominal "
        f"CAGR / nominal düşüş {' / '.join(sayi_yaz(e, 3, True) for e in ESKI_GETIRI_P10)} (oradaki reel değer "
        "eski TÜFE kuralına aitti, karşılaştırılmadı); bulunan fark "
        f"{' / '.join(sayi_yaz(f, 4, True) for f in eski_fark)} puan, "
        f"{'tuttu' if eski_tuttu else 'UYARI: tutmadı'}.",
        "",
        "## B2. Akıl kontrolü: getiri ve fiyat endeksinin yıllık getirisi",
        "",
        "Fiyat: Yahoo XU100.IS kapanışı (`data/tl/bist100.csv`, backtest'in kullandığı seri). Getiri: EVDS "
        "`TP.MK.G.BILESIK`. Yalnızca iki seride de bulunan günler kullanıldı; yıllık getiri yıl sonu "
        "kapanışından yıl sonu kapanışına. Oran farkı = (1 + getiri) / (1 + fiyat) − 1; negatifse ya da "
        f"%{sayi_yaz(ORAN_UST * 100, 0)}'dan büyükse ŞÜPHELİ.",
        "",
        b2_bilgi,
        "",
        *b2_satirlari,
        "",
        f"ŞÜPHELİ yıllar: {', '.join(str(y) for y in supheli) if supheli else 'yok'}.",
        "",
        "## B3. P4 ve P10: fiyat ve getiri endeksi",
        "",
        "Tam dönem ortak dönemle aynıdır (getiri endeksi 2002'den başlıyor). Getiri endeksinde karşılığı "
        f"olmayan {len(doldurulan)} BIST günü önceki değerle dolduruldu: "
        f"{', '.join(str(d.date()) for d in doldurulan) or '-'}. Reel CAGR `donem_olc` ile, reel düşüş "
        "`portfoy_ozet.reel_dusus_hesapla` ile; ikisi de tek TÜFE kuralı (`tufe.reel_kesit`). Reel düşüşün ana "
        "rakamı ay sonu, günlük yan not.",
        "",
        *tablo(["Portföy", "BIST serisi", "Nominal CAGR %", "Reel CAGR %", "Nominal düşüş % (tepe > dip)",
                "Reel düşüş % ay sonu (tepe > dip)", "Reel toparlanma (ay sonu)",
                "Günlük reel düşüş % (tepe > dip)"], b3),
        "",
        "## B4. Reel en büyük düşüş: günlük ve ay sonu",
        "",
        "- (a) Günlük eğri / yayımlanmış son TÜFE: eski yazım, yalnızca yöntem karşılaştırması.",
        "- (b) Ay sonu eğrisi (ayın son portföy günü) / yayımlanmış son TÜFE: eski yazım, yalnızca yöntem "
        "karşılaştırması (örnekleme etkisi).",
        "- (c) Ay sonu eğrisi, tek kural (`tufe.reel_kesit`): `portfoy_ozet`'in ana rakamı.",
        "- (d) Günlük eğri, tek kural: `portfoy_ozet`'in yan notu.",
        f"- (b), (c) ve (d) reel dönemin son gününde ({reel_son}) biter. Nominal sütun aynı örneklemeyle "
        "hesaplandı.",
        "",
        *tablo(["Portföy", "BIST serisi", "Yöntem", "Son gün", "Nominal düşüş % (tepe > dip)",
                "Reel düşüş % (tepe > dip)", "Reel toparlanma"], b4),
        "",
        "P10 (fiyat endeksi), Aralık 2021 çevresi:",
        "",
        *aralik_2021_tablosu(egriler[("P10", "fiyat")], tufe, hesap),
        "",
        "## Bulgular",
        "",
        "- **Tek TÜFE kuralı:** Reel CAGR ve reel düşüş artık aynı kuralı kullanıyor (`tufe.reel_kesit`; değer "
        "kendi ayının TÜFE'siyle, TÜFE'si yayımlanmamış günler girmez). (a) ve (b) yalnızca eski yazımla yöntem "
        "karşılaştırmasıdır.",
        f"- **P10 reel düşüşünde (fiyat endeksi) yöntem etkisi:** (a) {sayi_yaz(p10a[0], 2)}, "
        f"(b) {sayi_yaz(p10b[0], 2)}, (c) {sayi_yaz(p10c[0], 2)}, (d) {sayi_yaz(p10d[0], 2)}. Günlükten ay sonuna "
        f"geçiş (a → b, aynı TÜFE yazımı, yalnızca örnekleme) {sayi_yaz(p10b[0] - p10a[0], 2, True)} puan; tek "
        f"kurala geçiş (b → c, aynı örnekleme) {sayi_yaz(p10c[0] - p10b[0], 2, True)} puan. Günlük tepe "
        f"({p10d[1]}) ay içi bir kur sıçraması; ay sonu eğrisinde tepe {p10c[1]}, dip {p10c[2]}.",
        "- **Seri kimliği:** XU100CFNNTLTL'nin adı borsaistanbul.com/endeks/xu100cfnntltl sayfasında "
        "'BIST 100 GETIRI' (denetçi, 19.11.2026). EVDS TP.MK.G.BILESIK ile aynı seri olduğu ve brüt/net "
        "temettü içeriği doğrulanmadı.",
        "- **README'deki \"brüt\" ifadesi kaynaksız:** README getiri endeksinin temettüleri brüt saydığını "
        "yazıyor, ancak bunun kaynağı belirtilmemiş. README'ye dokunulmadı.",
        "- **Yahoo kaynaklı sapma:** 30.11.2015 öncesinde Yahoo kapanışı resmî kapanıştan en çok %6,04 "
        "sapıyor (`raporlar/veri_kaynaklari.md` §6); B2'de erken yılların farkına bu da karışabilir.",
    ]

    os.makedirs("raporlar", exist_ok=True)
    with open(RAPOR_DOSYASI, "w", encoding="utf-8", newline="\n") as dosya:
        dosya.write("\n".join(satirlar) + "\n")

    sonra = ozetleri_al()
    if sonra != once:
        degisen = sorted(y for y in set(once) | set(sonra) if once.get(y) != sonra.get(y))
        sys.exit(f"[HATA] Korunan dosyalar değişti: {degisen}")

    print(f"[TAMAM] B0: {len(once)} korunan dosyanın SHA-256 özeti değişmedi.")
    print(f"[TAMAM] B1: P10, P4, P7 hedefleri ±{TOLERANS} içinde (tuttu); eski getiri çapraz kontrolü: "
          f"{'tuttu' if eski_tuttu else 'tutmadı'}.")
    print(f"B2 ŞÜPHELİ yıllar: {supheli or 'yok'}")
    print(f"Rapor -> {RAPOR_DOSYASI}")


if __name__ == "__main__":
    main()
