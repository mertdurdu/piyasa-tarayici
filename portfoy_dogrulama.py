import sys

import numpy as np
import pandas as pd

import backtest as bt
import portfoy_backtest as pb
import portfoy_ozet
from config import ISLEM_MALIYETLERI, MEVDUAT_KODU, PORTFOYLER, TUFE_YAYIN_GUNU, evds_dosya_yolu, tl_dosya_yolu

TOLERANS = 1e-9
# 7. bölüm: bağımsız reel doğrulamanın portföyleri ve yıllık reel getiri yılı
REEL_PORTFOYLERI = ["P10", "P4", "P7"]
REEL_YIL = 2022


def csv_kapanis(kod):
    """Bir varlığın TL kapanış serisini data/tl/ klasöründen okur."""
    return pd.read_csv(tl_dosya_yolu(kod), index_col="Date", parse_dates=True)["Close"]


def son_bilinen(seri, tarih):
    """Serinin verilen tarihteki veya öncesindeki son değerini döndürür."""
    return seri.loc[:tarih].iloc[-1]


def elle_p2_dengeleme(veriler, dolar, kur_satirlari):
    """P2'nin ilk yıllık dengelemesini ham CSV'lerden elle hesaplayıp motorla karşılaştırır."""
    print("1) Elle dengeleme: P2 (%50 altın, %50 S&P), filtresiz, ilk yıllık dengeleme")
    altin, sp = csv_kapanis("gram_altin"), csv_kapanis("sp500")
    kodlar = {"gram_altin": altin, "sp500": sp}
    baslangic = veriler["gram_altin"].index[0]
    sonuc = pb.portfoy_calistir(PORTFOYLER["P2"]["agirliklar"], "yillik", "yok", baslangic, veriler, dolar, kur_satirlari)

    takvim = sonuc["egri"].index
    karar = takvim[takvim.year == baslangic.year][-1]
    kur0 = son_bilinen(dolar, baslangic)
    print(f"   Başlangıç {baslangic.date()}, kur {kur0:.5f}. Dengeleme kararı: {karar.date()}")

    # Giriş: her kova bir sonraki kendi işlem gününde dolardan varlığa geçer
    adet = {}
    for kod, seri in kodlar.items():
        giris = seri.index[seri.index > baslangic][0]
        brut = (0.5 / kur0) * son_bilinen(dolar, giris)
        adet[kod] = brut * (1 - ISLEM_MALIYETLERI[kod]) / seri[giris]
        print(f"   Giriş {kod}: {giris.date()}, brüt {brut:.6f} TL, adet {adet[kod]:.8f}")

    degerler = {kod: adet[kod] * son_bilinen(seri, karar) for kod, seri in kodlar.items()}
    toplam = sum(degerler.values())

    # Hedef = 0,5 * (toplam - maliyet); maliyet = toplam c * |hedef - değer|
    dagitilacak = toplam
    for _ in range(50):
        maliyet = sum(ISLEM_MALIYETLERI[k] * abs(0.5 * dagitilacak - degerler[k]) for k in degerler)
        dagitilacak = toplam - maliyet
    aktarim = {k: 0.5 * dagitilacak - degerler[k] for k in degerler}

    print(f"   Karar günü: altın {degerler['gram_altin']:.6f}, S&P {degerler['sp500']:.6f}, toplam {toplam:.6f}")
    print(f"   Beklenen maliyet {maliyet:.6f}, dağıtılacak {dagitilacak:.6f}")

    kur_gunu = kur_satirlari[kur_satirlari.searchsorted(karar, side="right")]
    uygulama, emir_motor = {}, {}
    hata = 0
    for kod, seri in kodlar.items():
        uygulama[kod] = seri.index[(seri.index > karar) & (seri.index >= kur_gunu)][0]
        emir_motor[kod] = next(e for e in sonuc["emirler"] if e["kod"] == kod and e["karar"] == karar)
        fark = abs(emir_motor[kod]["aktarim"] - aktarim[kod])
        ayni_gun = emir_motor[kod]["uygulama"] == uygulama[kod]
        tamam = fark < TOLERANS and ayni_gun
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod}: elle aktarım {aktarim[kod]:+.8f} TL, "
              f"motor {emir_motor[kod]['aktarim']:+.8f}, uygulama {uygulama[kod].date()}")

    tamam = abs(emir_motor["sp500"]["toplam"] - toplam) < TOLERANS
    hata += not tamam
    print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] Karar günü toplam değer: elle {toplam:.8f}, motor {emir_motor['sp500']['toplam']:.8f}")

    # Uygulama sonrası: yeni adetler ve kasa ile son değer
    son_gun = max(uygulama.values())
    kasa = 0.0
    for kod, seri in kodlar.items():
        fiyat = seri[uygulama[kod]]
        kur = son_bilinen(dolar, uygulama[kod])
        adet[kod] += aktarim[kod] / fiyat
        kasa -= (aktarim[kod] + abs(aktarim[kod]) * ISLEM_MALIYETLERI[kod]) / kur
    beklenen = sum(adet[k] * son_bilinen(s, son_gun) for k, s in kodlar.items()) + kasa * son_bilinen(dolar, son_gun)
    motor = sonuc["egri"][son_gun]
    tamam = abs(beklenen - motor) < TOLERANS
    hata += not tamam
    print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] Uygulama günü ({son_gun.date()}) portföy değeri: elle {beklenen:.8f}, motor {motor:.8f}")
    return hata


def elle_p4_filtreli(veriler, dolar, kur_satirlari):
    """P4 filtrelinin, en az bir kovası dolarda olan ilk dengelemesini elle kontrol eder.

    İlk dengelemeye kadar kovalar bağımsızdır, bu yüzden kova değerleri Faz 3 eğri
    fonksiyonundan alınır ve hedefler elle hesaplanır.
    """
    print()
    print("2) Elle dengeleme: P4, trend filtreli, en az bir kova dolardayken")
    agirliklar = PORTFOYLER["P4"]["agirliklar"]
    baslangic = veriler["gram_altin"].index[0]
    sonuc = pb.portfoy_calistir(agirliklar, "yillik", "trend", baslangic, veriler, dolar, kur_satirlari)
    karar = sonuc["emirler"][0]["karar"]
    kodlar = [k for k in agirliklar if k != "dolar"]
    kur0 = son_bilinen(dolar, baslangic)
    kur = son_bilinen(dolar, karar)

    degerler, durum, maliyetler = {}, {}, {}
    for kod in kodlar:
        parca = veriler[kod].loc[baslangic:]
        pozisyon = pb.pozisyon_olustur(parca, kod, "trend")
        usd, _ = bt.egri_hesapla(parca, pozisyon, ISLEM_MALIYETLERI[kod])
        degerler[kod] = agirliklar[kod] / kur0 * son_bilinen(usd, karar) * kur
        durum[kod] = bool(son_bilinen(pozisyon, karar))
    kasa_degeri = agirliklar["dolar"] / kur0 * kur
    toplam = sum(degerler.values()) + kasa_degeri

    hata = 0
    if not all(karar in veriler[kod].index for kod in kodlar):
        print(f"   Not: {karar.date()} tüm varlıkların işlem günü değil.")

    kur_gunu = kur_satirlari[kur_satirlari.searchsorted(karar, side="right")]
    for kod in kodlar:
        gunler = veriler[kod].index
        uygulama = gunler[(gunler > karar) & (gunler >= kur_gunu)][0]
        pozisyon = pb.pozisyon_olustur(veriler[kod].loc[baslangic:], kod, "trend")
        if durum[kod] and bool(pozisyon[uygulama]):
            maliyetler[kod] = ISLEM_MALIYETLERI[kod]

    dagitilacak = toplam
    for _ in range(50):
        dagitilacak = toplam - sum(c * abs(agirliklar[k] * dagitilacak - degerler[k]) for k, c in maliyetler.items())

    print(f"   Karar: {karar.date()}, toplam değer {toplam:.6f}, dolardaki kovalar: "
          f"{[k for k in kodlar if not durum[k]]}")
    for kod in kodlar:
        beklenen = agirliklar[kod] * dagitilacak - degerler[kod]
        emir = next(e for e in sonuc["emirler"] if e["kod"] == kod and e["karar"] == karar)
        tamam = abs(emir["aktarim"] - beklenen) < TOLERANS
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod:11} {'varlıkta' if durum[kod] else 'dolarda ':8} "
              f"elle aktarım {beklenen:+.8f}, motor {emir['aktarim']:+.8f}")
    return hata


def kova_mutabakati(veriler, dolar, kur_satirlari):
    """Dengelemesiz portföyü, Faz 3 kova eğrilerinin ağırlıklı toplamıyla karşılaştırır."""
    print()
    print("3) Dengelemesiz portföy = Faz 3 kova eğrilerinin ağırlıklı toplamı")
    calismalar = [("2006", veriler["gram_altin"].index[0], ["P0", "P1", "P2", "P3", "P4"]),
                  ("btc", veriler["bitcoin"].index[0], ["P2", "P5"])]
    hata = 0
    for calisma, baslangic, portfoyler in calismalar:
        for ad in portfoyler:
            agirliklar = PORTFOYLER[ad]["agirliklar"]
            kodlar = [k for k in agirliklar if k != "dolar"]
            for filtre in pb.FILTRELER:
                egri = pb.portfoy_calistir(agirliklar, "yok", filtre, baslangic, veriler, dolar, kur_satirlari)["egri"]
                kur = dolar.reindex(egri.index, method="ffill")
                kur0 = kur.iloc[0]

                ortak = egri.index
                for kod in kodlar:
                    ortak = ortak.intersection(veriler[kod].index)
                beklenen = pd.Series(agirliklar.get("dolar", 0.0) / kur0 * kur[ortak].to_numpy(), index=ortak)
                for kod in kodlar:
                    parca = veriler[kod].loc[baslangic : egri.index[-1]]
                    usd, _ = bt.egri_hesapla(parca, pb.pozisyon_olustur(parca, kod, filtre), ISLEM_MALIYETLERI[kod])
                    beklenen += agirliklar[kod] / kur0 * usd[ortak].to_numpy() * kur[ortak].to_numpy()

                fark = float(((egri[ortak] - beklenen).abs() / beklenen).max())
                tamam = fark < TOLERANS
                hata += not tamam
                print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {calisma:5}{ad} filtre={filtre:6} {len(ortak)} ortak gün, en büyük göreli fark: {fark:.1e}")
    return hata


def kur_kurali_kontrol(veriler, dolar):
    """Dolar serisinin son bilinen değerinin, kur kuralıyla aynı olduğunu gösterir."""
    print()
    print("4) Dolar son bilinen değeri = kur kuralı (t'den sonraki ilk USDTRY Open)")
    hata = 0
    for kod, veri in veriler.items():
        if kod == MEVDUAT_KODU:  # mevduat zaten TL'dir, kur kullanmaz
            continue
        fark = float(((dolar.reindex(veri.index, method="ffill") - veri["kur"]).abs() / veri["kur"]).max())
        tamam = fark < TOLERANS
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod:11} en büyük göreli fark: {fark:.1e}")
    return hata


def gelecek_kontrol(veriler, dolar, kur_satirlari):
    """Veri kesilince veya gelecek bozulunca önceki günlerin değişmediğini test eder."""
    print()
    print("5) Geleceğe bakma testi")
    denemeler = [
        ("P2", "yillik", "yok"), ("P2", "ceyreklik", "trend"), ("P4", "ceyreklik", "trend"), ("P5", "yillik", "trend"),
        ("P6", "yillik", "yok"), ("P7", "yillik", "yok"), ("P8", "ceyreklik", "yok"), ("P9", "yillik", "yok"),
        ("P10", "yillik", "yok"),
    ]
    baslangic = veriler["bitcoin"].index[0]
    hata = 0
    for ad, dengeleme, filtre in denemeler:
        agirliklar = PORTFOYLER[ad]["agirliklar"]
        tam = pb.portfoy_calistir(agirliklar, dengeleme, filtre, baslangic, veriler, dolar, kur_satirlari)["egri"]
        degisen = 0
        for oran in [0.25, 0.5, 0.9]:
            kesim = tam.index[int(len(tam) * oran)]

            kisa_veri = {k: v.loc[:kesim].copy() for k, v in veriler.items()}
            kisa = pb.portfoy_calistir(agirliklar, dengeleme, filtre, baslangic, kisa_veri, dolar.loc[:kesim], kur_satirlari)["egri"]

            bozuk_veri = {}
            for kod, veri in veriler.items():
                bozuk = veri.copy()
                sonrasi = bozuk.index > kesim
                bozuk.loc[sonrasi, "fiyat_tl"] *= 3
                bozuk.loc[sonrasi, "trend_usd"] = "Altı"
                bozuk_veri[kod] = bozuk
            bozuk_dolar = dolar.copy()
            bozuk_dolar[bozuk_dolar.index > kesim] *= 2
            bozuk_egri = pb.portfoy_calistir(agirliklar, dengeleme, filtre, baslangic, bozuk_veri, bozuk_dolar, kur_satirlari)["egri"]

            sinir = kisa.index[:-1]
            degisen += int((tam[sinir].to_numpy() != kisa[sinir].to_numpy()).sum())
            degisen += int((tam[sinir].to_numpy() != bozuk_egri[sinir].to_numpy()).sum())
        hata += degisen
        print(f"   [{'GEÇTİ' if degisen == 0 else 'KALDI'}] {ad} dengeleme={dengeleme:10} filtre={filtre:6} değişen değer: {degisen}")
    return hata


def emir_zamani_kontrol(veriler, dolar, kur_satirlari):
    """Tüm dengeleme emirlerinin karar gününden sonra ve kur oluştuktan sonra işlendiğini test eder."""
    print()
    print("6) Emir zamanlaması ve takvimler")
    hata = 0
    baslangic = veriler["bitcoin"].index[0]
    for ad, portfoy in PORTFOYLER.items():
        filtre = pb.portfoy_filtreleri(ad)[-1]
        sonuc = pb.portfoy_calistir(portfoy["agirliklar"], "ceyreklik", filtre, baslangic, veriler, dolar, kur_satirlari)
        ihlal = sum(1 for e in sonuc["emirler"] if not (e["uygulama"] > e["karar"] and e["uygulama"] >= e["kur_gunu"]))
        gun_disi = sum(1 for e in sonuc["emirler"] if e["uygulama"] not in veriler[e["kod"]].index)
        hata += ihlal + gun_disi
        print(f"   [{'GEÇTİ' if ihlal + gun_disi == 0 else 'KALDI'}] {ad}: {len(sonuc['emirler'])} emir, zaman ihlali {ihlal}, işlem günü dışı {gun_disi}, "
              f"en düşük kasa {sonuc['en_dusuk_kasa']:.3%}")

    baslangic_2006 = veriler["gram_altin"].index[0]
    hafta_ici = pb.portfoy_takvimi(PORTFOYLER["P2"]["agirliklar"], veriler, dolar, baslangic_2006)
    bitcoinli = pb.portfoy_takvimi(PORTFOYLER["P5"]["agirliklar"], veriler, dolar, baslangic)
    for ad, takvim, sabit in [("Hafta içi takvim", hafta_ici, pb.YILLIK_GOZLEM_HAFTA_ICI), ("Bitcoin'li takvim", bitcoinli, pb.YILLIK_GOZLEM_BITCOINLI)]:
        yil = (takvim[-1] - takvim[0]).days / 365.25
        print(f"   {ad}: ölçülen yıllık satır {len(takvim) / yil:.1f}, kullanılan sabit {sabit}")
    return hata


def elle_dusus(seri):
    """En büyük düşüşü (yüzde) ve tepe/dip günlerini elle bulur (backtest.dusus_bilgisi kullanılmaz)."""
    degerler = seri.to_numpy()
    tepeler = np.maximum.accumulate(degerler)
    oran = degerler / tepeler - 1
    dip = int(np.argmin(oran))
    tepe = int(np.argmax(degerler[: dip + 1]))
    return oran[dip] * 100, seri.index[tepe].date(), seri.index[dip].date()


def reel_bagimsiz_kontrol():
    """Reel ölçüleri tek TÜFE kuralının bağımsız yazımıyla sonuç dosyalarıyla karşılaştırır.

    tufe.py kullanılmaz: ham TÜFE CSV'sinden "ay sonu + TUFE_YAYIN_GUNU gün ≤ H" ile yayımlanmış son ay
    bulunur. H eğrinin son günüdür ve sonuç dosyasındaki reel_hesap_tarihi ile aynı olmalı. Her değer kendi
    ayının TÜFE'siyle bölünür; reel dönem yayımlanmış son ayın son portföy gününde biter.
    """
    print()
    print("7) Reel ölçüler (bağımsız yazım): reel CAGR, ay sonu ve günlük reel düşüş, 2022 reel getiri")
    ham = pd.read_csv(evds_dosya_yolu("tufe"), index_col="Date", parse_dates=True)["Deger"]
    aylik = pd.Series(ham.to_numpy(), index=[(t.year, t.month) for t in ham.index])
    egriler = pd.read_csv(pb.egri_dosyasi("2006"), index_col="Date", parse_dates=True)
    sonuc = pd.read_csv(pb.SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    yillik = pd.read_csv(pb.YILLIK_DOSYASI)
    # portfoy_ozet'e verilecek TÜFE: aynı ham değerler, ay sonu tarihli
    ozet_tufe = pd.Series(ham.to_numpy(), index=ham.index + pd.offsets.MonthEnd(0))
    hata = 0
    for ad in REEL_PORTFOYLERI:
        egri = egriler[f"{ad}|yok|yillik"].dropna()
        hesap = egri.index[-1]
        yayimlanan = [(y, a) for y, a in aylik.index
                      if pd.Timestamp(y, a, 1) + pd.DateOffset(months=1) - pd.Timedelta(days=1)
                      + pd.Timedelta(days=TUFE_YAYIN_GUNU) <= hesap]
        son_ay = max(yayimlanan)
        reel_gunler = [(t.year, t.month) <= son_ay for t in egri.index]
        egri_r = egri[reel_gunler]
        tufe_r = pd.Series([aylik[(t.year, t.month)] for t in egri_r.index], index=egri_r.index)
        reel = egri_r / tufe_r

        yil = (egri_r.index[-1] - egri_r.index[0]).days / 365.25
        reel_cagr = ((reel.iloc[-1] / reel.iloc[0]) ** (1 / yil) - 1) * 100
        ay_sonu = reel[[i == len(reel) - 1 or reel.index[i].month != reel.index[i + 1].month for i in range(len(reel))]]
        beklenen_ay_sonu, beklenen_gunluk = elle_dusus(ay_sonu), elle_dusus(reel)

        s = sonuc[(sonuc.calisma == "2006") & (sonuc.portfoy == ad) & (sonuc.filtre == "yok")
                  & (sonuc.dengeleme == "yillik") & (sonuc.donem == "tam")].iloc[0]
        ozet = portfoy_ozet.reel_dusus_olc(ad, "2006", ozet_tufe, s["reel_hesap_tarihi"])
        y = yillik[(yillik.calisma == "2006") & (yillik.portfoy == ad) & (yillik.filtre == "yok")
                   & (yillik.dengeleme == "yillik") & (yillik.yil == REEL_YIL)].iloc[0]
        once = reel[reel.index.year == REEL_YIL - 1].iloc[-1]
        reel_yil = (reel[reel.index.year == REEL_YIL].iloc[-1] / once - 1) * 100

        kontroller = [
            ("H ve reel son gün", pd.Timestamp(s["reel_hesap_tarihi"]) == hesap
             and pd.Timestamp(s["reel_son_gun"]) == egri_r.index[-1],
             f"elle {hesap.date()} / {egri_r.index[-1].date()}, dosya {s['reel_hesap_tarihi']} / {s['reel_son_gun']}"),
            ("Reel CAGR", abs(reel_cagr - s["reel_cagr_yuzde"]) < 1e-6,
             f"elle {reel_cagr:.6f}, dosya {s['reel_cagr_yuzde']:.6f}"),
            ("Ay sonu reel düşüş", abs(beklenen_ay_sonu[0] - ozet["ay_sonu"][0]) < 1e-6
             and beklenen_ay_sonu[1:] == ozet["ay_sonu"][1:3],
             f"elle {beklenen_ay_sonu[0]:.4f} ({beklenen_ay_sonu[1]} > {beklenen_ay_sonu[2]}), "
             f"özet {ozet['ay_sonu'][0]:.4f}"),
            ("Günlük reel düşüş", abs(beklenen_gunluk[0] - ozet["gunluk"][0]) < 1e-6
             and beklenen_gunluk[1:] == ozet["gunluk"][1:3],
             f"elle {beklenen_gunluk[0]:.4f} ({beklenen_gunluk[1]} > {beklenen_gunluk[2]}), "
             f"özet {ozet['gunluk'][0]:.4f}"),
            (f"{REEL_YIL} reel getiri", abs(reel_yil - y["reel_getiri_yuzde"]) < 1e-6,
             f"elle {reel_yil:.6f}, dosya {y['reel_getiri_yuzde']:.6f}"),
        ]
        for baslik, tamam, ayrinti in kontroller:
            hata += not tamam
            print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {ad} {baslik}: {ayrinti}")
    return hata


def main():
    """Tüm portföy doğrulamalarını çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    veriler, dolar, kur_satirlari = pb.girdileri_hazirla()
    hata = elle_p2_dengeleme(veriler, dolar, kur_satirlari)
    hata += elle_p4_filtreli(veriler, dolar, kur_satirlari)
    hata += kova_mutabakati(veriler, dolar, kur_satirlari)
    hata += kur_kurali_kontrol(veriler, dolar)
    hata += gelecek_kontrol(veriler, dolar, kur_satirlari)
    hata += emir_zamani_kontrol(veriler, dolar, kur_satirlari)
    hata += reel_bagimsiz_kontrol()

    print()
    if hata == 0:
        print("Tüm doğrulamalar geçti.")
    else:
        print(f"DOĞRULAMA BAŞARISIZ: {hata} hata.")
        sys.exit(1)


if __name__ == "__main__":
    main()
