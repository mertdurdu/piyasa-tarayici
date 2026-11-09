import sys

import numpy as np
import pandas as pd

import backtest as bt
import portfoy_backtest as pb
from config import ISLEM_MALIYETLERI, MEVDUAT_KODU, PORTFOYLER, tl_dosya_yolu

TOLERANS = 1e-9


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


def main():
    """Tüm portföy doğrulamalarını çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    veriler, dolar, kur_satirlari = pb.girdileri_hazirla()
    hata = elle_p2_dengeleme(veriler, dolar, kur_satirlari)
    hata += elle_p4_filtreli(veriler, dolar, kur_satirlari)
    hata += kova_mutabakati(veriler, dolar, kur_satirlari)
    hata += kur_kurali_kontrol(veriler, dolar)
    hata += gelecek_kontrol(veriler, dolar, kur_satirlari)
    hata += emir_zamani_kontrol(veriler, dolar, kur_satirlari)

    print()
    if hata == 0:
        print("Tüm doğrulamalar geçti.")
    else:
        print(f"DOĞRULAMA BAŞARISIZ: {hata} hata.")
        sys.exit(1)


if __name__ == "__main__":
    main()
