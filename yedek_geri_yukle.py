"""Şifreli yedeği çözer, kontrol eder ve geri yükler.

Kullanım:
  python yedek_geri_yukle.py DOSYA --kontrol      Veriyi değiştirmez, dosya oluşturmaz. Yedeği canlı veritabanıyla
                                                  tablo tablo karşılaştırır (ayda bir önerilir).
  python yedek_geri_yukle.py DOSYA --hedef YOL    Yedeği yeni bir dosyaya yazar, canlı veritabanına
                                                  dokunmaz. Var olan dosyanın üzerine yazmaz.
  python yedek_geri_yukle.py DOSYA                Yedeği canlı veritabanının yerine koyar.
  Hepsinde canlı veritabanının yolu --veritabani YOL ile değiştirilebilir.

Her durumda önce yedek bellekte çözülür ve kontrol edilir: AES-GCM bütünlüğü, içerideki
SHA-256, PRAGMA integrity_check, foreign_key_check ve şema sürümü. Biri bile tutmazsa
hiçbir dosya yazılmaz.

Canlı veritabanının yerine koyarken sıra şöyledir:
1. Yedek çözülür ve kontrol edilir (yukarıdaki gibi).
2. Mevcut veritabanı aynı klasöre <ad>.<zaman>.eski adıyla yedeklenir (backup API).
3. Onay sorulur, varsayılan cevap "hayır"dır. Hayır denirse canlı veritabanı değişmez ve
   2. adımda oluşturulan .eski kopyası silinir.
4. Veritabanının başka bir programda (dashboard gibi) açık olmadığı kontrol edilir.
5. Yedek aynı klasörde geçici bir dosyaya yazılır, kontrol edilir ve os.replace ile tek
   adımda canlı dosyanın yerine konur.
Canlı veritabanı OneDrive içine yazılmaz; OneDrive'a yalnızca .ptyedek dosyaları gider.
"""

import argparse
import os
import sqlite3
import sys
from contextlib import suppress
from datetime import datetime

import veritabani as vt
import yedek_ortak as yo
from config import VERITABANI_YOLU

ONEDRIVE_MESAJI = ("{yol} OneDrive içinde. Canlı veritabanı OneDrive'a konmaz, çünkü eşitleme açık bir SQLite "
                   "dosyasını bozabilir. OneDrive'a yalnızca .ptyedek dosyaları gider.")


def parola_sor():
    """Parolayı bir kez, ekranda göstermeden sorar."""
    return yo.parola_al("Yedek parolası (ekranda görünmez): ")


def onay_sor(soru, girdi=input):
    """e/h sorar. Varsayılan cevap hayırdır; yalnızca 'e' ya da 'evet' onaydır."""
    try:
        cevap = girdi(f"{soru} (e/h) [h]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return cevap in ("e", "evet")


def hedefe_yukle(dosya, parola, hedef):
    """Yedeği yeni bir dosyaya yazar ve üst bilgiyi döndürür. Canlı veritabanına dokunmaz."""
    if os.path.exists(hedef):
        raise yo.YedekHatasi(f"{hedef} zaten var; üzerine yazılmaz. Başka bir yol verin.")
    if yo.onedrive_icinde_mi(hedef):
        raise yo.YedekHatasi(ONEDRIVE_MESAJI.format(yol=hedef))
    yo.yan_dosya_kontrol(hedef)
    bellek, ust = yo.yedek_coz(dosya, parola)
    try:
        yo.veritabani_yaz(bellek, hedef)
    finally:
        bellek.close()
    return ust


def kullanimda_degil(yol):
    """Veritabanının başka bir bağlantıda açık olmadığını kontrol eder.

    WAL kipinde son bağlantı kapanınca -wal ve -shm dosyaları silinir. Kendi
    bağlantımızı kapattıktan sonra bu dosyalar hâlâ duruyorsa başka bir bağlantı açıktır.
    """
    mesgul = False
    baglanti = sqlite3.connect(yol, autocommit=True, timeout=0)
    try:
        mesgul = baglanti.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] != 0
        baglanti.execute("BEGIN EXCLUSIVE")
        baglanti.execute("ROLLBACK")
    except sqlite3.OperationalError:
        mesgul = True
    finally:
        baglanti.close()
    if mesgul or any(os.path.exists(yol + ek) for ek in ("-wal", "-shm")):
        raise yo.YedekHatasi("Veritabanı başka bir programda açık görünüyor (örneğin dashboard). "
                             "Kapatıp yeniden deneyin.")


def _degismedi_mi(canli, canli_vardi, onceki_ozet):
    """Onaydan sonra canlı veritabanının .eski alındığı andaki haliyle aynı olduğunu kontrol eder."""
    if os.path.exists(canli) != canli_vardi:
        raise yo.YedekHatasi(f"Onay beklenirken {canli} oluşturuldu ya da silindi. Geri yükleme yapılmadı; "
                             "yeniden çalıştırın.")
    if not canli_vardi:
        return
    baglanti = yo.okuma_baglantisi(canli)
    try:
        simdiki = yo.icerik_ozeti(baglanti)
    finally:
        baglanti.close()
    if simdiki != onceki_ozet:
        raise yo.YedekHatasi("Onay beklenirken canlı veritabanına yeni kayıt girildi (başka bir program açık "
                             "olabilir). O kayıt kaybolmasın diye geri yükleme yapılmadı. Diğer programları "
                             "kapatıp yeniden çalıştırın.")


def _eski_yolu(canli, simdi):
    """Mevcut veritabanının saklanacağı, henüz var olmayan .eski yolunu döndürür."""
    temel = f"{canli}.{simdi:%Y%m%d_%H%M%S}"
    yol, sira = f"{temel}.eski", 1
    while os.path.exists(yol):
        sira += 1
        yol = f"{temel}_{sira}.eski"
    return yol


def canliya_yukle(dosya, parola, canli, onay, simdi=None):
    """Yedeği canlı veritabanının yerine koyar.

    onay(ust, mevcut_sayilar, eski_yolu) True döndürmezse canlı veritabanı değişmez.
    Onay beklenirken canlı veritabanının içeriği değiştiyse (başka bir programdan kayıt
    girildiyse) yazılmaz; o kayıt .eski kopyasında olmadığı için kaybolurdu.
    Döndürür: {"durum": "yuklendi" | "vazgecildi", "eski": .eski yolu ya da None, "ust": üst bilgi}.
    .eski kopyası yalnızca canlı veritabanı gerçekten değiştiyse kalır.
    """
    if yo.onedrive_icinde_mi(canli):
        raise yo.YedekHatasi(ONEDRIVE_MESAJI.format(yol=canli))
    canli_vardi = os.path.exists(canli)
    if not canli_vardi:
        # Veritabanı taşındıysa yanında kalmış -wal dosyası yedeğe karışmasın
        yo.yan_dosya_kontrol(canli)
    bellek, ust = yo.yedek_coz(dosya, parola)
    eski, degisti, onceki_ozet = None, False, None
    try:
        mevcut_sayilar = None
        if canli_vardi:
            eski = _eski_yolu(canli, simdi or datetime.now())
            try:
                kaynak = yo.okuma_baglantisi(canli)
                try:
                    _, tablolar = yo.tablo_ozeti(kaynak)
                    mevcut_sayilar = {ad: len(satirlar) for ad, satirlar in tablolar.items()}
                    onceki_ozet = yo.icerik_ozeti(kaynak)
                    yo.veritabani_yaz(kaynak, eski)
                finally:
                    kaynak.close()
            except (sqlite3.DatabaseError, yo.YedekHatasi) as hata:
                eski = None
                raise yo.YedekHatasi(
                    f"Mevcut veritabanı okunamadı ya da yedeklenemedi ({hata}). "
                    "Bozuksa dosyayı, varsa yanındaki -wal, -shm ve -journal dosyalarıyla birlikte başka bir "
                    "klasöre taşıyıp geri yüklemeyi yeniden çalıştırın."
                ) from None
        if not onay(ust, mevcut_sayilar, eski):
            return {"durum": "vazgecildi", "eski": None, "ust": ust}
        _degismedi_mi(canli, canli_vardi, onceki_ozet)
        if canli_vardi:
            kullanimda_degil(canli)
        try:
            yo.veritabani_yaz(bellek, canli)
        except PermissionError:
            raise yo.YedekHatasi("Canlı veritabanının yerine yazılamadı; dosya başka bir programda açık olabilir.") from None
        degisti = True
        return {"durum": "yuklendi", "eski": eski, "ust": ust}
    finally:
        bellek.close()
        if eski and not degisti:
            with suppress(OSError):
                os.remove(eski)


def kontrol_et(dosya, parola, canli):
    """Yedeği canlı veritabanıyla tablo tablo karşılaştırır.

    Yeni dosya oluşturmaz, veriyi değiştirmez. (SQLite bağlantıyı kapatırken WAL'daki kaydedilmiş
    sayfaları ana dosyaya aktarabilir; içerik aynı kalır.)
    """
    bellek, ust = yo.yedek_coz(dosya, parola)
    try:
        sema_yedek, tablo_yedek = yo.tablo_ozeti(bellek)
    finally:
        bellek.close()
    try:
        kaynak = yo.okuma_baglantisi(canli)
        try:
            sema_canli, tablo_canli = yo.tablo_ozeti(kaynak)
        finally:
            kaynak.close()
    except sqlite3.DatabaseError as hata:
        raise yo.YedekHatasi(f"Canlı veritabanı okunamadı ({hata}).") from None
    tablolar = []
    for ad in sorted(set(tablo_yedek) | set(tablo_canli)):
        yedek, canli_satirlar = tablo_yedek.get(ad, []), tablo_canli.get(ad, [])
        tablolar.append({"tablo": ad, "yedek": len(yedek), "canli": len(canli_satirlar),
                         "ayni": yedek == canli_satirlar})
    return {"ust": ust, "sema_ayni": sema_yedek == sema_canli, "tablolar": tablolar}


# ---------------------------------------------------------------------------
# Ekran
# ---------------------------------------------------------------------------


def _yedek_bilgisi(ust):
    toplam = sum(ust["satir_sayilari"].values())
    return f"Yedek: {ust['olusturma_zamani']} (UTC), şema sürümü {ust['sema_surumu']}, {toplam} satır."


def eski_surum_notu(ust, yol):
    """Geri yüklenen yedek koddan eski şema sürümündeyse kullanıcıya kur adımını hatırlatan satır; değilse None.

    Davranışı değiştirmez: eski sürümlü dosyayı baglan() zaten açmaz, 'kur' ile güncellenir.
    """
    if ust["sema_surumu"] >= vt.SEMA_SURUMU:
        return None
    ek = "" if os.path.abspath(yol) == os.path.abspath(VERITABANI_YOLU) else f' --veritabani "{yol}"'
    return (f"Bilgi: bu yedeğin şema sürümü {ust['sema_surumu']}, kodun beklediği {vt.SEMA_SURUMU}. "
            f"Kullanmadan önce yedek alıp 'python islem_ekle.py{ek} kur' çalıştırın.")


def _onay_ekrani(canli):
    """canliya_yukle'ye verilen onay fonksiyonunu üretir: özeti yazar, onay sorar."""
    def onay(ust, mevcut_sayilar, eski):
        print(_yedek_bilgisi(ust))
        print("Tablo satır sayıları (yedek / mevcut):")
        mevcut_sayilar = mevcut_sayilar or {}
        for ad in sorted(set(ust["satir_sayilari"]) | set(mevcut_sayilar)):
            print(f"  {ad}: {ust['satir_sayilari'].get(ad, '-')} / {mevcut_sayilar.get(ad, '-')}")
        if eski:
            print(f"Mevcut veritabanının kopyası alındı: {eski}")
        else:
            print(f"{canli} yok; yedek yeni dosya olarak yazılacak.")
        return onay_sor(f"{canli} bu yedekle değiştirilsin mi?")
    return onay


def main(argv=None):
    """Komut satırından geri yükleme ya da kontrol yapar. Hata olursa traceback göstermeden çıkar."""
    ayristirici = argparse.ArgumentParser(description="Şifreli yedeği çözer, kontrol eder ve geri yükler.")
    ayristirici.add_argument("dosya", help=".ptyedek dosyası")
    grup = ayristirici.add_mutually_exclusive_group()
    grup.add_argument("--hedef", help="yedeği bu yeni dosyaya yaz; canlı veritabanına dokunma")
    grup.add_argument("--kontrol", action="store_true", help="veriyi değiştirmeden canlı veritabanıyla karşılaştır")
    ayristirici.add_argument("--veritabani", default=VERITABANI_YOLU, help="canlı veritabanı dosyası")
    secenekler = ayristirici.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        # Parola sorulmadan önce yapılabilen kontroller
        if not os.path.isfile(secenekler.dosya):
            raise yo.YedekHatasi(f"Yedek dosyası bulunamadı: {secenekler.dosya}")
        if secenekler.hedef and os.path.exists(secenekler.hedef):
            raise yo.YedekHatasi(f"{secenekler.hedef} zaten var; üzerine yazılmaz. Başka bir yol verin.")
        if secenekler.kontrol and not os.path.isfile(secenekler.veritabani):
            raise yo.YedekHatasi(f"Canlı veritabanı bulunamadı: {secenekler.veritabani}")
        parola = parola_sor()
        print("Yedek çözülüyor ve kontrol ediliyor...")
        if secenekler.kontrol:
            sonuc = kontrol_et(secenekler.dosya, parola, secenekler.veritabani)
            print(_yedek_bilgisi(sonuc["ust"]))
            print(f"Şema: {'aynı' if sonuc['sema_ayni'] else 'FARKLI'}")
            for t in sonuc["tablolar"]:
                print(f"  {t['tablo']}: yedek {t['yedek']}, canlı {t['canli']} satır, "
                      f"{'aynı' if t['ayni'] else 'FARKLI'}")
            ayni = sonuc["sema_ayni"] and all(t["ayni"] for t in sonuc["tablolar"])
            print("Yedek canlı veritabanıyla aynı." if ayni else
                  "Yedek canlı veritabanından farklı (yedekten sonra kayıt girildiyse beklenen durumdur).")
            print("Veri değiştirilmedi, yeni dosya oluşturulmadı.")
        elif secenekler.hedef:
            ust = hedefe_yukle(secenekler.dosya, parola, secenekler.hedef)
            print(_yedek_bilgisi(ust))
            print(f"Yedek {secenekler.hedef} dosyasına yazıldı. Canlı veritabanına dokunulmadı.")
            notu = eski_surum_notu(ust, secenekler.hedef)
            if notu:
                print(notu)
        else:
            sonuc = canliya_yukle(secenekler.dosya, parola, secenekler.veritabani,
                                  _onay_ekrani(secenekler.veritabani))
            if sonuc["durum"] == "vazgecildi":
                print("Vazgeçildi. Canlı veritabanı değişmedi.")
            else:
                print(f"Geri yüklendi: {secenekler.veritabani}")
                if sonuc["eski"]:
                    print(f"Önceki veritabanı: {sonuc['eski']} (git dışında; gerekmiyorsa silebilirsiniz).")
                notu = eski_surum_notu(sonuc["ust"], secenekler.veritabani)
                if notu:
                    print(notu)
        del parola
    except (KeyboardInterrupt, EOFError):
        print("\nİptal edildi.")
        sys.exit(1)
    except yo.YedekHatasi as hata:
        print(f"[HATA] {hata} Hiçbir dosya değiştirilmedi.")
        sys.exit(1)
    except OSError as hata:
        print(f"[HATA] Dosya işlemi başarısız ({hata.strerror or hata}). Canlı veritabanı değişmedi.")
        sys.exit(1)
    except sqlite3.DatabaseError as hata:
        print(f"[HATA] Veritabanı hatası ({type(hata).__name__}: {hata}). Canlı veritabanı değişmedi.")
        sys.exit(1)
    except MemoryError:
        print("[HATA] Şifre çözme için yeterli bellek yok (scrypt yaklaşık 128 MB ister). Canlı veritabanı "
              "değişmedi.")
        sys.exit(1)


if __name__ == "__main__":
    main()
