"""İşlem veritabanının şifreli yedeğini alır.

Kullanım: python yedek_al.py [--veritabani YOL]

Adımlar:
1. Veritabanının tutarlı anlık görüntüsü bellekte alınır (sqlite3 backup API, dosya
   kopyalanmaz) ve integrity_check ile foreign_key_check'ten geçirilir.
2. AES-256-GCM ile şifrelenir. Anahtar paroladan scrypt ile türetilir.
3. config.py'deki YEDEK_KLASORLERI'nin her birine yazılır. Varsayılan klasör OneDrive
   içindeki PiyasaTarayiciYedek/'tir.
4. Her dosya yazıldıktan hemen sonra diskten geri okunur, çözülür ve anlık görüntüyle
   karşılaştırılır. Tutmayan dosya silinir ve hata bildirilir.

Parola iki kez sorulur, ekranda görünmez ve hiçbir yere kaydedilmez. Parola unutulursa
yedek açılamaz; bir parola yöneticisinde saklayın. Düz (şifresiz) geçici dosya oluşmaz.
"""

import argparse
import hmac
import os
import sys
from contextlib import suppress
from datetime import datetime
from pathlib import Path

import veritabani as vt
import yedek_ortak as yo
from config import VERITABANI_YOLU, YEDEK_KLASORLERI


def parola_iki_kez(sor=yo.parola_al):
    """Parolayı iki kez sorar; uzunluğu ve iki girişin aynı olduğunu kontrol eder."""
    parola = sor(f"Yedek parolası (en az {yo.PAROLA_EN_AZ} karakter, ekranda görünmez): ")
    yo.parola_kontrol(parola)
    tekrar = sor("Parolayı tekrar girin: ")
    if not hmac.compare_digest(parola.encode("utf-8"), tekrar.encode("utf-8")):
        raise yo.YedekHatasi("İki parola aynı değil; yedek alınmadı.")
    return parola


def konum_notu(klasor, vt_yolu):
    """Yedek klasörünün veritabanına göre nerede olduğunu kısaca anlatır."""
    if yo.onedrive_icinde_mi(klasor):
        return "OneDrive, bilgisayar dışına eşitlenir"
    if Path(klasor).resolve().drive.lower() == Path(vt_yolu).resolve().drive.lower():
        return "aynı disk"
    return "başka disk"


def yedek_al(vt_yolu, klasorler, parola, simdi=None):
    """Yedeği alır, her klasöre yazar ve her birini doğrular.

    Döndürür: (üst bilgi, [{"klasor", "yol", "hata"}]). Bir klasöre yazılamazsa diğerleri
    yine denenir.
    """
    simdi = simdi or datetime.now()
    db_baytlari, ust = yo.anlik_goruntu(vt_yolu)
    veri = yo.sifrele(yo.paketle(db_baytlari, ust), parola)
    del db_baytlari
    sonuclar = []
    for klasor in klasorler:
        sonuc = {"klasor": str(klasor), "yol": None, "hata": None}
        sonuclar.append(sonuc)
        try:
            yol = yo.yedek_dosyasi_yaz(klasor, veri, simdi)
        except OSError as hata:
            sonuc["hata"] = f"yazılamadı ({hata.strerror or hata})"
            continue
        try:
            bellek, geri_ust = yo.yedek_coz(yol, parola)
            bellek.close()
            if geri_ust.get("sha256") != ust["sha256"]:
                raise yo.YedekHatasi("geri okunan yedek anlık görüntüyle aynı değil")
        except yo.YedekHatasi as hata:
            # Doğrulanamayan dosya "son yedek" sayılmasın diye silinir
            with suppress(OSError):
                os.remove(yol)
            sonuc["hata"] = f"doğrulama başarısız, dosya silindi ({hata})"
            continue
        sonuc["yol"] = str(yol)
    return ust, sonuclar


def main(argv=None):
    """Komut satırından yedek alır. Bir klasör bile başarısızsa hata koduyla çıkar."""
    ayristirici = argparse.ArgumentParser(description="İşlem veritabanının şifreli yedeğini alır.")
    ayristirici.add_argument("--veritabani", default=VERITABANI_YOLU, help="veritabanı dosyası")
    secenekler = ayristirici.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        if not os.path.isfile(secenekler.veritabani):
            raise yo.YedekHatasi(f"Veritabanı bulunamadı: {secenekler.veritabani}")
        if not YEDEK_KLASORLERI:
            raise yo.YedekHatasi("YEDEK_KLASORLERI boş; config.py ya da config_yerel.py'de en az bir klasör tanımlayın.")
        if yo.onedrive_icinde_mi(secenekler.veritabani):
            print("UYARI: Canlı veritabanı OneDrive içinde. Eşitleme açık bir SQLite dosyasını bozabilir;")
            print("       veritabanını OneDrive dışına taşıyın. OneDrive'a yalnızca .ptyedek dosyaları konmalı.")
        print("Yedek klasörleri:")
        notlar = []
        for klasor in YEDEK_KLASORLERI:
            notlar.append(konum_notu(klasor, secenekler.veritabani))
            print(f"  {klasor} ({notlar[-1]})")
        if all(n == "aynı disk" for n in notlar):
            print("UYARI: Bütün yedekler veritabanıyla aynı diskte. Disk bozulur ya da bilgisayar kaybolursa")
            print("       yedekler de gider. config_yerel.py'de OneDrive ya da USB klasörü tanımlayın.")
        parola = parola_iki_kez()
        print("Anlık görüntü alınıyor, şifreleniyor ve doğrulanıyor...")
        ust, sonuclar = yedek_al(secenekler.veritabani, YEDEK_KLASORLERI, parola)
        del parola
    except (KeyboardInterrupt, EOFError):
        print("\nİptal edildi; yedek alınmadı.")
        sys.exit(1)
    except (yo.YedekHatasi, vt.VeritabaniHatasi) as hata:
        print(f"[HATA] {hata}")
        sys.exit(1)
    except OSError as hata:
        print(f"[HATA] Dosya ya da klasör işlemi başarısız ({hata.strerror or hata}); yedek alınmadı.")
        sys.exit(1)
    except MemoryError:
        print("[HATA] Şifreleme için yeterli bellek yok (scrypt yaklaşık 128 MB ister); yedek alınmadı.")
        sys.exit(1)

    toplam = sum(ust["satir_sayilari"].values())
    print(f"Anlık görüntü: şema sürümü {ust['sema_surumu']}, {len(ust['satir_sayilari'])} tablo, {toplam} satır.")
    for sonuc in sonuclar:
        if sonuc["hata"]:
            print(f"  [HATA]  {sonuc['klasor']}: {sonuc['hata']}")
        else:
            print(f"  [TAMAM] {sonuc['yol']} (yazıldı, geri okundu, doğrulandı)")
    basarisiz = sum(1 for s in sonuclar if s["hata"])
    if basarisiz:
        print(f"{basarisiz} klasöre yedek yazılamadı.")
        sys.exit(1)
    print("Yedek tamamlandı. Parolayı unutursanız bu yedek açılamaz.")


if __name__ == "__main__":
    main()
