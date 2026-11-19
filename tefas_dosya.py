"""TEFAS "Fon Verileri" sayfasından elle indirilen CSV dosyasını okur.

Kod tefas.gov.tr'ye hiçbir istek atmaz; yalnızca kullanıcının indirdiği yerel dosyayı okur.
Veritabanına dokunmaz. Kurallar katıdır: dosya biçimi beklenenden farklıysa tahminle devam
edilmez, satır numarası ve sütun adıyla hata verilir (README "Fiyat yükleme").

Gözlenen biçim (2026-11):
- UTF-8 (BOM'lu), CRLF, virgülle ayrılmış; sayı içeren alanlar çift tırnaklı.
- 1. satır "Dışa Aktarım Tarihi:", "GG.AA.YYYY SS:DD:ss"; 2. satır "Toplam Kayıt Sayısı:", sayı;
  ardından boş satır ve 7 sütunlu başlık (BASLIK).
- Fiyat ve Fon Toplam Değer virgül ondalıklı, Tedavüldeki Pay Sayısı nokta ondalıklı; binlik ayırıcı yok.
- İşlem görmeyen fonlar her gün fiyat, pay ve toplam değer sıfır ("0,00") olarak yer alabiliyor.
"""

import csv
import hashlib
import io
import os
import re
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction

import veritabani as vt
from portfoy_kayit import PiyasaFiyati

BASLIK = ("Fon Kodu", "Fon Adı", "Tarih", "Fiyat", "Tedavüldeki Pay Sayısı", "Kişi Sayısı", "Fon Toplam Değer")
UST_DISA_AKTARIM = "Dışa Aktarım Tarihi:"
UST_KAYIT_SAYISI = "Toplam Kayıt Sayısı:"
# Fiyat × pay sayısı ile fon toplam değeri arasındaki en büyük göreli fark (%1). Gözlenen en büyük fark ~3,4e-4;
# ondalık ayırıcısı karışırsa fark 10'un katlarıdır.
TUTARLILIK_ESIGI = Fraction(1, 100)
KAYNAK_ADI = "TEFAS Fon Verileri"

# Hepsi fullmatch ile kullanılır; \d yerine [0-9] (ASCII dışı rakamlar reddedilir)
_FON_KODU = re.compile(r"[A-Z0-9]{1,10}")
_TARIH = re.compile(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4})")
_ZAMAN = re.compile(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4}) ([0-9]{2}):([0-9]{2}):([0-9]{2})")
_PAY = re.compile(r"([0-9]+)\.([0-9]{1,8})")
_TAM_SAYI = re.compile(r"[0-9]+")
_TOPLAM = re.compile(r"([0-9]+),([0-9]{1,2})")


class TefasDosyaHatasi(ValueError):
    """TEFAS dosyası beklenen biçimde değil."""


@dataclass(frozen=True)
class TefasSatiri:
    """Ayrıştırılmış tek veri satırı. fiyat_e8 sıfır olabilir (işlem görmeyen fon); pay_e8: pay sayısı × 10^8;
    toplam_kurus: fon toplam değeri (kuruş)."""

    satir_no: int
    fon_kodu: str
    tarih: str
    fiyat_e8: int
    pay_e8: int
    toplam_kurus: int


@dataclass(frozen=True)
class TefasDosyasi:
    """Bütün dosya: baytların SHA-256'sı, dışa aktarım zamanı (YYYY-AA-GGTSS:DD:ss), üst bilgideki kayıt sayısı."""

    sha256: str
    disa_aktarim: str
    kayit_sayisi: int
    satirlar: tuple


def _hata(satir_no, sutun, metin, neden):
    return TefasDosyaHatasi(f"Satır {satir_no}, {sutun}: {metin!r} {neden}")


def tefas_tarihi(metin):
    """'GG.AA.YYYY' metnini 'YYYY-AA-GG'ye çevirir; ASCII rakam ve geçerli tarih ister."""
    eslesme = _TARIH.fullmatch(metin)
    if not eslesme:
        raise ValueError("tarih GG.AA.YYYY biçiminde değil")
    gun, ay, yil = eslesme.groups()
    try:
        return date(int(yil), int(ay), int(gun)).isoformat()
    except ValueError:
        raise ValueError("böyle bir tarih yok") from None


def tefas_fiyati(metin):
    """Fiyat sütununu fiyat_e8'e çevirir: virgül ondalık, en çok 8 ondalık, nokta ve binlik ayırıcı yok.

    Sıfır ('0,00') biçim hatası sayılmaz: TEFAS işlem görmeyen fonları sıfır fiyat, pay ve toplamla yazıyor
    (gözlem). Sıfır fiyat hiçbir zaman veritabanına yazılmaz; eşlenmiş fonda çıkarsa tefas_fiyatlari reddeder.
    """
    if metin != metin.strip():
        raise ValueError("başında ya da sonunda boşluk var")
    try:
        return vt.fiyat_coz(metin)
    except vt.GirdiHatasi as hata:
        raise ValueError(str(hata)) from None


def nokta_ondalik_e8(metin):
    """Nokta ondalıklı sayıyı (Tedavüldeki Pay Sayısı) 10^8 ölçekli tam sayıya çevirir."""
    eslesme = _PAY.fullmatch(metin)
    if not eslesme:
        raise ValueError("nokta ondalıklı sayı değil (örnek biçim: 1234.00)")
    tam, kesir = eslesme.groups()
    return int(tam) * vt.OLCEK + int(kesir.ljust(8, "0"))


def _toplam_kurus(metin):
    eslesme = _TOPLAM.fullmatch(metin)
    if not eslesme:
        raise ValueError("virgül ondalıklı tutar değil (örnek biçim: 1234,56)")
    tam, kesir = eslesme.groups()
    return int(tam) * 100 + int(kesir.ljust(2, "0"))


def _disa_aktarim(metin):
    eslesme = _ZAMAN.fullmatch(metin)
    if not eslesme:
        raise ValueError
    gun, ay, yil, saat, dakika, saniye = map(int, eslesme.groups())
    return datetime(yil, ay, gun, saat, dakika, saniye).isoformat()


def _bos(satir):
    return all(alan == "" for alan in satir)


def tefas_coz(veri, bugun=None):
    """Baytlardan TEFAS dosyasını katı kurallarla ayrıştırır; hata olursa TefasDosyaHatasi verir."""
    bugun = bugun or date.today()
    sha = hashlib.sha256(veri).hexdigest()
    try:
        metin = veri.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise TefasDosyaHatasi("Dosya UTF-8 değil. TEFAS'tan yeniden indirin; dosyayı Excel'de açıp kaydetmeyin.") \
            from None
    okuyucu = csv.reader(io.StringIO(metin, newline=""), strict=True)
    satirlar = []
    try:
        for alanlar in okuyucu:
            satirlar.append((okuyucu.line_num, alanlar))
    except csv.Error as hata:
        raise TefasDosyaHatasi(f"Satır {okuyucu.line_num}: CSV okunamadı ({hata}).") from None

    if len(satirlar) < 3:
        raise TefasDosyaHatasi("Dosya çok kısa; TEFAS Fon Verileri dosyası değil gibi görünüyor.")
    (_, ust1), (_, ust2) = satirlar[0], satirlar[1]
    if len(ust1) != 2 or ust1[0] != UST_DISA_AKTARIM:
        raise TefasDosyaHatasi(f"1. satır '{UST_DISA_AKTARIM}' ile başlamıyor. TEFAS dosya biçimi değişmiş olabilir "
                               "ya da dosya Excel'de kaydedilmiş olabilir.")
    try:
        disa_aktarim = _disa_aktarim(ust1[1])
    except ValueError:
        raise _hata(1, UST_DISA_AKTARIM, ust1[1], "GG.AA.YYYY SS:DD:ss biçiminde değil.") from None
    if len(ust2) != 2 or ust2[0] != UST_KAYIT_SAYISI or not _TAM_SAYI.fullmatch(ust2[1]):
        raise TefasDosyaHatasi(f"2. satır '{UST_KAYIT_SAYISI}' ve bir sayı olmalı. TEFAS dosya biçimi değişmiş "
                               "olabilir.")
    kayit_sayisi = int(ust2[1])

    i = 2
    while i < len(satirlar) and _bos(satirlar[i][1]):
        i += 1
    if i >= len(satirlar) or tuple(satirlar[i][1]) != BASLIK:
        bulunan = ", ".join(satirlar[i][1]) if i < len(satirlar) else "(yok)"
        raise TefasDosyaHatasi(f"Sütunlar beklenenden farklı. Beklenen: {', '.join(BASLIK)}; bulunan: {bulunan}. "
                               "TEFAS dosya biçimi değişmiş olabilir; kodun güncellenmesi gerekir.")

    sonuc, gorulen, bos_goruldu = [], set(), None
    for satir_no, alanlar in satirlar[i + 1:]:
        if _bos(alanlar):
            bos_goruldu = bos_goruldu or satir_no
            continue
        if bos_goruldu:
            raise TefasDosyaHatasi(f"Satır {bos_goruldu}: veri satırları arasında boş satır var.")
        if len(alanlar) != len(BASLIK):
            raise TefasDosyaHatasi(f"Satır {satir_no}: {len(alanlar)} alan var, {len(BASLIK)} olmalı.")
        kod, _ad, tarih, fiyat, pay, kisi, toplam = alanlar
        if not _FON_KODU.fullmatch(kod):
            raise _hata(satir_no, "Fon Kodu", kod, "büyük harf ve rakamdan oluşmuyor.")
        try:
            tarih_iso = tefas_tarihi(tarih)
        except ValueError as hata:
            raise _hata(satir_no, "Tarih", tarih, f"geçersiz: {hata}.") from None
        if tarih_iso > bugun.isoformat():
            raise _hata(satir_no, "Tarih", tarih, "gelecek tarihli.")
        if tarih_iso > disa_aktarim[:10]:
            raise _hata(satir_no, "Tarih", tarih, "dışa aktarım tarihinden sonra.")
        try:
            fiyat_e8 = tefas_fiyati(fiyat)
        except ValueError as hata:
            raise _hata(satir_no, "Fiyat", fiyat, f"geçersiz: {hata}") from None
        try:
            pay_e8 = nokta_ondalik_e8(pay)
        except ValueError as hata:
            raise _hata(satir_no, "Tedavüldeki Pay Sayısı", pay, f"geçersiz: {hata}.") from None
        if not _TAM_SAYI.fullmatch(kisi):
            raise _hata(satir_no, "Kişi Sayısı", kisi, "tam sayı değil.")
        try:
            toplam_kurus = _toplam_kurus(toplam)
        except ValueError as hata:
            raise _hata(satir_no, "Fon Toplam Değer", toplam, f"geçersiz: {hata}.") from None
        if (kod, tarih_iso) in gorulen:
            raise TefasDosyaHatasi(f"Satır {satir_no}: {kod} {tarih_iso} dosyada iki kez var.")
        gorulen.add((kod, tarih_iso))
        sonuc.append(TefasSatiri(satir_no, kod, tarih_iso, fiyat_e8, pay_e8, toplam_kurus))

    if not sonuc:
        raise TefasDosyaHatasi("Dosyada veri satırı yok.")
    if len(sonuc) != kayit_sayisi:
        raise TefasDosyaHatasi(f"Üst bilgide {kayit_sayisi} kayıt yazıyor, {len(sonuc)} satır okundu. "
                               "Dosya eksik indirilmiş olabilir; yeniden indirin.")
    return TefasDosyasi(sha, disa_aktarim, kayit_sayisi, tuple(sonuc))


def tefas_oku(yol, bugun=None):
    """Dosyayı bayt olarak okur ve ayrıştırır. Yalnızca CSV kabul edilir."""
    if os.path.splitext(yol)[1].lower() in (".xlsx", ".xls"):
        raise TefasDosyaHatasi("Yalnızca CSV okunur; TEFAS'ta CSV olarak indirin.")
    try:
        with open(yol, "rb") as dosya:
            veri = dosya.read()
    except OSError as hata:
        raise TefasDosyaHatasi(f"Dosya okunamadı: {yol} ({hata.strerror}).") from None
    return tefas_coz(veri, bugun)


def tutarlilik_sapmasi(satir):
    """|Fiyat × Pay − Toplam| / Toplam (Fraction); pay ya da toplam sıfırsa None (kontrol edilemez)."""
    if satir.pay_e8 == 0 or satir.toplam_kurus == 0:
        return None
    carpim = satir.fiyat_e8 * satir.pay_e8        # 10^16 ölçek (TL)
    toplam = satir.toplam_kurus * 10**14          # 10^16 ölçek (TL)
    return Fraction(abs(carpim - toplam), toplam)


def tefas_fiyatlari(dosya, eslesme):
    """Eşlenmiş fonların satırlarını PiyasaFiyati'ya çevirir.

    eslesme: piyasa_kodlari satırları (varlik_id, varlik_kod, kod). Döndürür: (fiyatlar, dosyada olmayan
    eşleme satırları, uyarılar). Eşlenen bir fonda fiyat × pay sayısı fon toplam değerinden %1'den fazla
    farklıysa bütün dosya reddedilir (ondalık biçimi değişmiş olabilir).
    """
    kodlar = {e["kod"]: e for e in eslesme}
    fiyatlar, uyarilar, bulunan = [], [], set()
    for s in dosya.satirlar:
        e = kodlar.get(s.fon_kodu)
        if e is None:
            continue
        bulunan.add(s.fon_kodu)
        if s.fiyat_e8 == 0:
            raise TefasDosyaHatasi(f"Satır {s.satir_no} ({s.fon_kodu} {s.tarih}): fiyat sıfır. Fon işlem görmüyor ya da "
                                   "dosya hatalı olabilir; sıfır fiyat yazılmaz. Eşlemeyi ve dosyayı kontrol edin.")
        sapma = tutarlilik_sapmasi(s)
        if sapma is None:
            uyarilar.append(f"{s.fon_kodu} {s.tarih}: pay sayısı ya da toplam değer sıfır; tutarlılık kontrol edilemedi.")
        elif sapma > TUTARLILIK_ESIGI:
            raise TefasDosyaHatasi(f"Satır {s.satir_no} ({s.fon_kodu}): fiyat × pay sayısı, fon toplam değerinden "
                                   "%1'den fazla farklı. Ondalık biçimi değişmiş olabilir; kodun güncellenmesi gerekir.")
        ayrinti = f"{KAYNAK_ADI}; fon {s.fon_kodu}; dışa aktarım {dosya.disa_aktarim}"
        fiyatlar.append(PiyasaFiyati(e["varlik_id"], s.tarih, s.fiyat_e8, ayrinti))
    dosyada_olmayan = [e for e in eslesme if e["kod"] not in bulunan]
    return fiyatlar, dosyada_olmayan, uyarilar
