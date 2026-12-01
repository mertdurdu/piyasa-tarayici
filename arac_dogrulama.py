import sys

import numpy as np
import pandas as pd

import arac_maliyet as am
import portfoy_backtest as pb
from config import MEVDUAT_KODU, MEVDUAT_STOPAJ_ORANI, PORTFOY_MALIYETLERI, PORTFOYLER


def durum(tamam):
    """Sınama sonucunu metne çevirir."""
    return "GEÇTİ" if tamam else "KALDI"


def esdeger_araclar():
    """Eski motorun simetrik maliyetlerini vergisiz araçlara çevirir."""
    return {kod: am.arac(kod, alis=oran, satis=oran) for kod, oran in PORTFOY_MALIYETLERI.items() if kod in am.AGIRLIKLAR}


def eski_sonuc_uretimi(girdiler):
    """Vergi ve ücret kapalıyken yeni motor eski P10 eğrisini ve kayıtlı ölçüleri üretmeli."""
    veriler, dolar, kur_satirlari, tufe, baslangic = girdiler
    araclar = esdeger_araclar()
    uygulanmis = am.araclari_uygula(veriler, dolar, araclar, MEVDUAT_STOPAJ_ORANI)
    hesap = pb.hesap_tarihi(veriler, dolar)
    yeni, kesik = am.iki_kosu(araclar, baslangic, uygulanmis, dolar, kur_satirlari, tufe, hesap, donem_sonu_sat=False)
    eski = pb.portfoy_calistir(PORTFOYLER["P10"]["agirliklar"], "yillik", "yok", baslangic, veriler, dolar, kur_satirlari)["egri"]
    en_buyuk = float((yeni["egri"] / eski - 1).abs().max())
    tamam = yeni["egri"].index.equals(eski.index) and en_buyuk < 1e-9
    print(f"   [{durum(tamam)}] Eğri eşleşmesi: en büyük göreli fark {en_buyuk:.2e}, {len(eski)} gün")
    # Reel dönem koşusu tam koşunun ilk bölümüdür (kesim günü ve öncesi aynı)
    ortak = kesik["egri"].index
    kesik_fark = float((kesik["egri"] / yeni["egri"].loc[ortak] - 1).abs().max())
    kesik_tamam = kesik_fark < 1e-12 and ortak[-1] == am.reel_kesim_gunu(yeni["egri"], tufe, hesap)
    print(f"   [{durum(kesik_tamam)}] Reel dönem koşusu (son gün {ortak[-1].date()}) tam koşuyla aynı: en büyük "
          f"göreli fark {kesik_fark:.2e}")

    olcum, referans = am.olc(yeni, kesik, tufe, hesap), am.referans_oku(hesap)
    hata = (0 if tamam else 1) + (0 if kesik_tamam else 1)
    for ad in ["nominal_cagr", "reel_cagr", "max_dd"]:
        gecti = abs(olcum[ad] - referans[ad]) < 1e-6
        hata += not gecti
        print(f"   [{durum(gecti)}] {ad}: yeni {olcum[ad]:.6f}, kayıtlı {referans[ad]:.6f}")
    return hata


def elle_fifo():
    """FIFO, zarar ve endeksleme hesabını elle bulunan değerlerle karşılaştırır."""
    tufe = pd.Series([100.0, 105.0, 130.0], index=pd.to_datetime(["2024-01-31", "2024-06-30", "2025-02-28"]))
    fon = am.arac("fon", vergi=0.175)
    lotlar = [
        {"adet": 10.0, "maliyet": 100.0, "tarih": pd.Timestamp("2024-01-15")},
        {"adet": 10.0, "maliyet": 200.0, "tarih": pd.Timestamp("2024-06-15")},
    ]
    tarih = pd.Timestamp("2025-03-15")
    vergi = am.fifo_vergi(lotlar, 15.0, 150.0, tarih, fon, tufe)
    beklenen = (10 * 50 + 5 * -50) * 0.175
    hata = 0
    gecti = abs(vergi - beklenen) < 1e-9
    hata += not gecti
    print(f"   [{durum(gecti)}] FIFO: {vergi:.4f}, elle {beklenen:.4f}")

    zarar = am.fifo_vergi(lotlar, 10.0, 50.0, tarih, fon, tufe)
    gecti = zarar == 0
    hata += not gecti
    print(f"   [{durum(gecti)}] Zararda vergi yok: {zarar}")

    etf = am.arac("etf", vergi=0.15, endeksleme=True)
    vergi = am.fifo_vergi(lotlar, 10.0, 150.0, tarih, etf, tufe)
    beklenen = 10 * (150 - 100 * 1.30) * 0.15
    gecti = abs(vergi - beklenen) < 1e-9
    hata += not gecti
    print(f"   [{durum(gecti)}] Endeksleme (%30 artış): {vergi:.4f}, elle {beklenen:.4f}")

    az = pd.Series([100.0, 105.0], index=pd.to_datetime(["2024-01-31", "2024-02-29"]))
    birim = am.endeksli_maliyet(100.0, pd.Timestamp("2024-01-15"), pd.Timestamp("2024-03-10"), az)
    gecti = birim == 100.0
    hata += not gecti
    print(f"   [{durum(gecti)}] %10 eşiği altında endeksleme yok: {birim}")

    kopya = [dict(lot) for lot in lotlar]
    am.fifo_vergi(kopya, 15.0, 150.0, tarih, fon, tufe, tuket=True)
    gecti = len(kopya) == 1 and abs(kopya[0]["adet"] - 5.0) < 1e-12 and kopya[0]["maliyet"] == 200.0
    hata += not gecti
    print(f"   [{durum(gecti)}] Satış ilk lotu tüketir: kalan {kopya}")
    return hata


def yon_testleri(girdiler):
    """Daha yüksek ücret veya vergi sonucu iyileştirmemeli; dönem sonu vergisi kazançta düşürmeli."""
    bist = am.bist_fon(0.015)
    temel = am.calistir(am.altin_banka(), am.sp_etf(), bist, girdiler)["nominal_cagr"]
    denemeler = [
        ("Yüksek BIST ücreti", am.calistir(am.altin_banka(), am.sp_etf(), am.bist_fon(0.025), girdiler)["nominal_cagr"]),
        ("Yüksek altın makası", am.calistir(am.altin_banka(makas=0.03), am.sp_etf(), bist, girdiler)["nominal_cagr"]),
        ("Yüksek ETF vergisi", am.calistir(am.altin_banka(), am.sp_etf(vergi=0.40), bist, girdiler)["nominal_cagr"]),
    ]
    hata = 0
    for ad, deger in denemeler:
        gecti = deger < temel
        hata += not gecti
        print(f"   [{durum(gecti)}] {ad}: %{deger:.4f} < temel %{temel:.4f}")

    veriler, dolar, kur_satirlari, tufe, baslangic = girdiler
    araclar = {"gram_altin": am.altin_fon(0.01), "sp500": am.sp_fon(0.015), "bist100": bist, MEVDUAT_KODU: am.arac("Mevduat")}
    uygulanmis = am.araclari_uygula(veriler, dolar, araclar)
    satmadan = am.arac_portfoy_calistir(araclar, baslangic, uygulanmis, dolar, kur_satirlari, tufe, donem_sonu_sat=False)
    satarak = am.arac_portfoy_calistir(araclar, baslangic, uygulanmis, dolar, kur_satirlari, tufe)
    gecti = satarak["net_son"] < satmadan["net_son"] and satarak["vergi"] > satmadan["vergi"]
    hata += not gecti
    print(f"   [{durum(gecti)}] Dönem sonu vergisi net değeri düşürür: {satarak['net_son']:.4f} < {satmadan['net_son']:.4f}")
    return hata


def gelecege_bakma(girdiler):
    """Seri ortadan kesilince kesimden önceki değerler değişmemeli."""
    veriler, dolar, kur_satirlari, tufe, baslangic = girdiler
    araclar = {"gram_altin": am.altin_fon(0.01), "sp500": am.sp_etf(), "bist100": am.bist_fon(0.015), MEVDUAT_KODU: am.arac("Mevduat")}
    tam = am.arac_portfoy_calistir(araclar, baslangic, am.araclari_uygula(veriler, dolar, araclar), dolar, kur_satirlari, tufe)["egri"]
    hata = 0
    for oran in [0.3, 0.6]:
        kesim = tam.index[int(len(tam) * oran)]
        # Kesim tarihinde henüz başlamamış seriler (Bitcoin) P10'da yoktur, çıkarılır
        kisa_veri = {k: v.loc[:kesim].copy() for k, v in veriler.items() if v.index[0] <= kesim}
        kisa_uygulanmis = am.araclari_uygula(kisa_veri, dolar.loc[:kesim], araclar)
        kisa_uygulanmis[MEVDUAT_KODU] = kisa_uygulanmis[MEVDUAT_KODU].loc[:kesim]
        kisa = am.arac_portfoy_calistir(araclar, baslangic, kisa_uygulanmis, dolar.loc[:kesim], kur_satirlari, tufe)["egri"]
        ortak = kisa.index
        fark = float(np.abs(kisa.loc[ortak] / tam.loc[ortak] - 1).max())
        gecti = fark < 1e-12
        hata += not gecti
        print(f"   [{durum(gecti)}] Kesim {kesim.date()}: en büyük fark {fark:.2e}, {len(ortak)} gün")
    return hata


def main():
    """Tüm doğrulamaları çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    girdiler = am.girdileri_oku()
    print("1. Eski P10 sonucunun yeniden üretimi")
    hata = eski_sonuc_uretimi(girdiler)
    print("2. Elle FIFO, zarar ve endeksleme")
    hata += elle_fifo()
    print("3. Yön testleri")
    hata += yon_testleri(girdiler)
    print("4. Geleceğe bakma")
    hata += gelecege_bakma(girdiler)
    print()
    print("Tüm doğrulamalar geçti." if hata == 0 else f"{hata} doğrulama kaldı.")
    if hata:
        sys.exit(1)


if __name__ == "__main__":
    main()
