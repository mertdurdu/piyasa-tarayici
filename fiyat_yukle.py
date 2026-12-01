"""Fiyatları dosyadan veritabanına yükler.

TEFAS: kullanıcı "Fon Verileri" sayfasından CSV dosyasını elle indirir; bu komut yalnızca yerel dosyayı
okur, TEFAS'a istek atmaz. Yalnızca piyasa kodu eşlenmiş fonların ('islem_ekle.py piyasa-kodu') bütün
günleri yazılır. Önce kaydetmeden denetlenir ve özet gösterilir; --kuru yoksa onay istenir (varsayılan "hayır").
Aynı değer atlanır; farklı değer varsa hiçbir şey yazılmaz (README "Fiyat yükleme").

Çıkış kodları (kuru ve gerçek çalıştırmada aynı; aylik.py bunlara göre karar verir):
  0  hata yok, uyarı yok, yazılacak fiyat var
  1  hata; hiçbir şey yazılmadı
  3  hata yok ama "Uyarı:" satırı var (eşlenmemiş fon, dosyada olmayan fon, eşlenen fon yok ...)
  4  hata yok, uyarı yok, yazılacak yeni fiyat yok (zaten güncel)
Onay sorusuna "h" denmesi kodu değiştirmez: kod, kaydetmeden yapılan denetimin sonucudur.

Kullanım:
  python fiyat_yukle.py tefas data\\fonlar\\tefas_2026_11.csv --kuru
  python fiyat_yukle.py tefas data\\fonlar\\tefas_2026_11.csv
"""

import argparse
import sqlite3
import sys

import portfoy_kayit as pk
import tefas_dosya as td
import veritabani as vt
from config import VERITABANI_YOLU
from islem_ekle import Vazgecildi, onayla

CIKIS_TAMAM = 0
CIKIS_HATA = 1
CIKIS_UYARI = 3
CIKIS_GUNCEL = 4

KAYNAK_ETIKETLERI = {"elle": "elle", "tefas_dosya": "TEFAS dosyası", "binance": "Binance", "evds": "EVDS"}


def ozet_yaz(ozet, kuru):
    """Yükleme özetini (yazılacak/yazılan, atlanan, çakışan, aynı gün daha öncelikli kaynak) yazar."""
    print(f"  {'Yazılacak' if kuru else 'Yazılan'}: {len(ozet.yazilan)}")
    print(f"  Aynı değerle zaten var ({'atlanacak' if kuru else 'atlandı'}): {len(ozet.ayni)}")
    print(f"  Farklı değerle var (çakışma): {len(ozet.cakisan)}")
    for u in ozet.ustun_kaynak:
        print(f"Bilgi: {u['varlik']} için {u['tarih']} tarihinde {KAYNAK_ETIKETLERI[u['kaynak']]} fiyatı da var "
              f"({vt.fiyat_metin(u['kaynak_fiyat_e8'])}); değerlemede o kullanılır.")


def cikis_kodu(uyari_sayisi, yazilacak):
    """Hatasız biten denetimin çıkış kodu: uyarı varsa 3, yazılacak fiyat yoksa 4, yoksa 0."""
    if uyari_sayisi:
        return CIKIS_UYARI
    return CIKIS_TAMAM if yazilacak else CIKIS_GUNCEL


def k_tefas(baglanti, dosya, secenekler, bugun=None):
    """Okunmuş TEFAS dosyasını eşlenmiş fonlar için yükler; çıkış kodunu döndürür (cikis_kodu)."""
    eslesme = pk.piyasa_kodlari(baglanti, "tefas_dosya")
    fiyatlar, dosyada_olmayan, uyarilar = td.tefas_fiyatlari(dosya, eslesme)
    satirlar = dosya.satirlar
    tarihler = sorted({s.tarih for s in satirlar})
    son_tarih = tarihler[-1]
    print(f"TEFAS dosyası: SHA-256 {dosya.sha256[:12]}…")
    print(f"Dışa aktarım: {dosya.disa_aktarim.replace('T', ' ')}; kayıt sayısı {dosya.kayit_sayisi} (üst bilgiyle aynı)")
    print(f"Dosyadaki tarih aralığı: {tarihler[0]} - {son_tarih} ({len(tarihler)} gün, "
          f"{len({s.fon_kodu for s in satirlar})} fon; fiyatı sıfır olan satır {sum(s.fiyat_e8 == 0 for s in satirlar)})")
    uyari_sayisi = 0
    if eslesme:
        print("Eşlenen fonlar: " + ", ".join(f"{e['kod']} -> {e['varlik_kod']}" for e in eslesme))
    else:
        print("Uyarı: Eşlenen fon yok.")
        uyari_sayisi += 1
    print(f"Okunan satır: {len(satirlar)}; eşlenen fonlara ait: {len(fiyatlar)}")
    ozet = pk.fiyatlari_yukle(baglanti, "tefas_dosya", fiyatlar, dosya.sha256, kuru=True, bugun=bugun)
    ozet_yaz(ozet, kuru=True)
    for e in dosyada_olmayan:
        if pk.varlik_miktari(baglanti, e["varlik_id"], son_tarih) > 0:
            print(f"Uyarı: {e['kod']} kodlu fon ({e['varlik_kod']}) dosyada yok; TEFAS'ta fon türü filtresini "
                  "kontrol edin.")
            uyari_sayisi += 1
    for kod in pk.eslenmemis_varliklar(baglanti, "tefas_dosya", son_tarih):
        print(f"Uyarı: {kod} (fon) varlığının TEFAS kodu tanımlı değil; 'python islem_ekle.py piyasa-kodu' ile girin. "
              "Bu varlık için fiyat yazılmadı.")
        uyari_sayisi += 1
    for uyari in uyarilar:
        print(f"Uyarı: {uyari}")
        uyari_sayisi += 1
    kod = cikis_kodu(uyari_sayisi, len(ozet.yazilan))
    if secenekler.kuru:
        print("Kuru çalıştırma: hiçbir şey yazılmadı.")
        return kod
    if not ozet.yazilan:
        print("Yazılacak yeni fiyat yok.")
        return kod
    if not onayla():
        print("Kaydedilmedi.")
        return kod
    ozet = pk.fiyatlari_yukle(baglanti, "tefas_dosya", fiyatlar, dosya.sha256, bugun=bugun)
    print(f"Kaydedildi: {len(ozet.yazilan)} fiyat yazıldı, {len(ozet.ayni)} atlandı.")
    return kod


def ayristirici_kur():
    ayr = argparse.ArgumentParser(description="Fiyatları dosyadan veritabanına yükler.")
    ayr.add_argument("--veritabani", default=VERITABANI_YOLU, help="veritabanı dosyası")
    alt = ayr.add_subparsers(dest="komut", required=True)
    p = alt.add_parser("tefas", help="TEFAS Fon Verileri CSV dosyasını yükler")
    p.add_argument("dosya", help="elle indirilen CSV dosyası")
    p.add_argument("--kuru", action="store_true", help="yalnızca ne yazılacağını gösterir, yazmaz")
    return ayr


def main(argv=None, bugun=None):
    """Komutu çalıştırır. argv ve bugun yalnızca testte verilir."""
    secenekler = ayristirici_kur().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        # Dosya veritabanından önce okunur: biçim hatası veritabanı açılmadan bildirilir
        dosya = td.tefas_oku(secenekler.dosya, bugun=bugun)
        baglanti = vt.baglan(secenekler.veritabani)
        try:
            kod = k_tefas(baglanti, dosya, secenekler, bugun=bugun)
        finally:
            baglanti.close()
    except Vazgecildi:
        print("Vazgeçildi, kayıt yapılmadı.")
    except (td.TefasDosyaHatasi, pk.KayitHatasi, vt.GirdiHatasi, vt.VeritabaniHatasi) as hata:
        print(f"[HATA] {hata}")
        if not isinstance(hata, pk.FiyatCakismasi):
            print("Hiçbir şey yazılmadı.")
        sys.exit(1)
    except sqlite3.DatabaseError as hata:
        print(f"[HATA] Veritabanı hatası, hiçbir şey yazılmadı ({type(hata).__name__}: {hata}).")
        sys.exit(1)
    else:
        if kod != CIKIS_TAMAM:
            sys.exit(kod)


if __name__ == "__main__":
    main()
