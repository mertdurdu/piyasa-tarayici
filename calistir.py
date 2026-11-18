import argparse
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd

from config import EVDS_SERILERI, SEMBOLLER, evds_dosya_yolu
from tl_donusum import ham_veri_oku
from veri_kontrol import YEREL_SAAT_DILIMI

# README'deki çalıştırma sırası
ADIMLAR = [
    "veri_cek.py",
    "veri_kontrol.py",
    "tl_donusum.py",
    "tl_grafik.py",
    "tl_kontrol.py",
    "gostergeler.py",
    "gosterge_ozet.py",
    "gosterge_grafik.py",
    "gosterge_dogrulama.py",
    "backtest.py",
    "backtest_ozet.py",
    "backtest_grafik.py",
    "backtest_dogrulama.py",
    "evds_cek.py",
    "tl_mevduat.py",
    "portfoy_backtest.py",
    "portfoy_ozet.py",
    "portfoy_grafik.py",
    "portfoy_dogrulama.py",
    "mevduat_dogrulama.py",
    "arac_maliyet.py",
    "arac_dogrulama.py",
    # Geçici veritabanında çalışır; gerçek veritabanını ve data/ klasörünü okumaz, yazmaz
    "veritabani_dogrulama.py",
]

# --indirmeden seçeneğinde atlanan adımlar
INDIRME_ADIMLARI = {"veri_cek.py", "evds_cek.py"}

# Tazelik kontrolü bu adımın sırasında yapılır; indirme adımlarının sonuncusudur
SON_INDIRME_ADIMI = "evds_cek.py"

# Yalnızca ekrana tablo yazan adımlar
EKRAN_RAPORLARI = ["veri_kontrol.py", "tl_kontrol.py", "gosterge_ozet.py", "backtest_ozet.py", "portfoy_ozet.py", "arac_maliyet.py"]

# Üretilen dosyaların arandığı klasörler
CIKTI_KLASORLERI = ["data", "grafikler"]

# Son kapanmış günü bundan çok iş günü gerideki seriler için uyarı verilir
TAZELIK_ESIGI_IS_GUNU = 5


def is_gunu_farki(tarih, bugun):
    """tarih'ten sonra bugüne kadar (bugün dahil) geçen hafta içi gün sayısını döndürür.

    Resmi tatiller bilinmediği için iş günü sayılır.
    """
    bir_gun = pd.Timedelta(days=1)
    return max(int(np.busday_count((tarih + bir_gun).date(), (bugun + bir_gun).date())), 0)


def yahoo_son_gun(ticker, simdi):
    """Yahoo serisinin son kapanmış gününü, TL dönüşümündeki kuralla bulur."""
    return ham_veri_oku(ticker, simdi).index.max()


def evds_son_gun(tanim):
    """EVDS serisinin son kapanmış gününü bulur.

    Aylık seriler ayın 1'i ile etiketlidir ama tüm ayı kapsar, bu yüzden ay sonu alınır.
    """
    son = pd.read_csv(evds_dosya_yolu(tanim["ad"]), index_col="Date", parse_dates=True).index.max()
    return son + pd.offsets.MonthEnd(0) if tanim["siklik"] == "aylık" else son


def tazelik_satiri(ad, siklik, son_gun_bul, bugun):
    """Bir serinin tazelik tablosu satırını ve varsa uyarı metnini döndürür."""
    try:
        son_gun = son_gun_bul()
    except Exception as hata:
        uyari = f"{ad}: okunamadı ({type(hata).__name__}: {hata})"
        return [ad, siklik, "-", "-", "OKUNAMADI"], uyari

    fark = is_gunu_farki(son_gun, bugun)
    if fark > TAZELIK_ESIGI_IS_GUNU:
        uyari = f"{ad} ({siklik}): son kapanmış gün {son_gun.date()}, {fark} iş günü geride"
        return [ad, siklik, son_gun.date(), fark, "ESKİ"], uyari
    return [ad, siklik, son_gun.date(), fark, "TAMAM"], None


def tazelik_kontrolu():
    """Kaynak serilerin tazelik tablosunu yazdırır ve uyarı listesini döndürür."""
    simdi = pd.Timestamp.now(tz="UTC")
    bugun = simdi.tz_convert(YEREL_SAAT_DILIMI).tz_localize(None).normalize()

    # Lambdalar tazelik_satiri içinde hemen çağrılır; döngü değişkeni yine de varsayılan argümanla bağlanır
    sonuclar = [
        tazelik_satiri(s["ad"], "günlük", lambda s=s: yahoo_son_gun(s["ticker"], simdi), bugun) for s in SEMBOLLER
    ]
    sonuclar += [
        tazelik_satiri(t["aciklama"].split(",")[0], t["siklik"], lambda t=t: evds_son_gun(t), bugun)
        for t in EVDS_SERILERI
    ]

    print()
    print(f"TAZELİK KONTROLÜ (bugün {bugun.date()}, eşik {TAZELIK_ESIGI_IS_GUNU} iş günü)")
    tablo = pd.DataFrame(
        [satir for satir, _ in sonuclar],
        columns=["Seri", "Sıklık", "Son kapanmış gün", "İş günü geride", "Durum"],
    )
    print(tablo.to_string(index=False))

    uyarilar = [uyari for _, uyari in sonuclar if uyari]
    if uyarilar:
        print()
        uyarilari_yaz(uyarilar)
    print()
    return uyarilar


def uyarilari_yaz(uyarilar):
    """Tazelik uyarılarını göze çarpacak biçimde yazdırır."""
    print(f"!!! UYARI: {len(uyarilar)} seri güncel değil veya okunamadı !!!")
    for uyari in uyarilar:
        print(f"  UYARI {uyari}")


def uretilen_dosyalar(baslangic):
    """Çalışma başladıktan sonra yazılan dosyaları {klasör: [dosya adları]} olarak döndürür."""
    sonuc = {}
    for kok in CIKTI_KLASORLERI:
        for klasor, _, dosyalar in os.walk(kok):
            yeni = sorted(d for d in dosyalar if os.path.getmtime(os.path.join(klasor, d)) >= baslangic)
            if yeni:
                sonuc[klasor.replace(os.sep, "/")] = yeni
    return sonuc


def sure_yaz(saniye):
    """Süreyi okunabilir metne çevirir."""
    dakika, kalan = divmod(saniye, 60)
    return f"{int(dakika)} dk {kalan:.1f} sn" if dakika else f"{kalan:.1f} sn"


def adim_calistir(betik, sira):
    """Bir adımı aynı Python ile çalıştırır, sonucunu yazar; başarılıysa True döndürür."""
    etiket = f"[{sira}/{len(ADIMLAR)}] {betik}"
    print(f"\n=== {etiket} başlıyor ===")
    baslangic = time.time()
    # Tablolardaki Türkçe karakterler ve ≈ işareti, çıktı yönlendirildiğinde de yazılabilsin
    sonuc = subprocess.run([sys.executable, betik], env={**os.environ, "PYTHONUTF8": "1"})
    sure = sure_yaz(time.time() - baslangic)
    if sonuc.returncode != 0:
        print(f"=== {etiket}: BAŞARISIZ (çıkış kodu {sonuc.returncode}, {sure}) ===")
        return False
    print(f"=== {etiket}: BAŞARILI ({sure}) ===")
    return True


def ozet_yaz(baslangic, durulan, atlanan, basarili, uyarilar):
    """Toplam süreyi, adım sonuçlarını, üretilen raporları ve uyarıları yazdırır."""
    print("\n" + "=" * 60)
    print("ÖZET")
    print("=" * 60)
    if durulan:
        print(f"DURDU: {durulan} adımında hata oluştu; sonraki adımlar çalıştırılmadı.")
    print(f"Adımlar: {len(basarili)} başarılı, {len(atlanan)} atlandı, toplam {len(ADIMLAR)}")
    print(f"Toplam süre: {sure_yaz(time.time() - baslangic)}")

    print("\nÜretilen dosyalar:")
    dosyalar = uretilen_dosyalar(baslangic)
    if not dosyalar:
        print("  (yok)")
    for klasor, adlar in dosyalar.items():
        print(f"  {klasor} ({len(adlar)}): {', '.join(adlar)}")

    ekran = [betik for betik in EKRAN_RAPORLARI if betik in basarili]
    print("\nEkrana yazılan raporlar: " + (", ".join(ekran) if ekran else "(yok)"))

    if uyarilar:
        print()
        uyarilari_yaz(uyarilar)


def main():
    """Tüm adımları sırayla çalıştırır; bir adım hata verirse durur."""
    ayristirici = argparse.ArgumentParser(description="Tüm veri ve analiz adımlarını sırayla çalıştırır.")
    ayristirici.add_argument(
        "--indirmeden", action="store_true", help="veri_cek.py ve evds_cek.py adımlarını atlayıp mevcut verilerle devam eder"
    )
    secenekler = ayristirici.parse_args()

    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    baslangic = time.time()
    atlanan, basarili, uyarilar = [], [], []
    durulan = None

    for sira, betik in enumerate(ADIMLAR, start=1):
        if secenekler.indirmeden and betik in INDIRME_ADIMLARI:
            print(f"\n=== [{sira}/{len(ADIMLAR)}] {betik}: ATLANDI (--indirmeden) ===")
            atlanan.append(betik)
        elif adim_calistir(betik, sira):
            basarili.append(betik)
        else:
            durulan = betik
            break

        if betik == SON_INDIRME_ADIMI:
            uyarilar = tazelik_kontrolu()

    ozet_yaz(baslangic, durulan, atlanan, basarili, uyarilar)
    if durulan:
        sys.exit(1)


if __name__ == "__main__":
    main()
