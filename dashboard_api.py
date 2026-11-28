"""Yerel dashboard'un salt-okuma API'si (FastAPI).

Kurallar (raporlar/dashboard_plan.md §2):
- Veritabanına yalnızca okumak için bağlanılır: yedek_ortak.okuma_baglantisi (mode=rw + PRAGMA query_only=ON).
  Bağlantı her istekte açılır ve kapanır; kalıcı bağlantı tutulmaz. Şema göçü yapılmaz.
- Yalnızca GET (ve HEAD) kabul edilir; başka her yöntem 405 alır. Kayıt komut satırında kalır.
- Host başlığı yalnızca 127.0.0.1 ya da localhost olabilir (DNS rebinding'e karşı).
- /docs, /redoc ve /openapi.json yoktur (Swagger/ReDoc dış sunucudan yüklenir). Şema app.openapi() ile
  dosyaya yazılır (openapi_yaz.py).
- Finansal hesap burada (Python'da) yapılır. Tutarlar ve yüzdeler ondalık noktalı metin olarak döner
  ("1234.56"); arayüz yalnızca biçimlendirir.
- Değerler vergi ve masraf öncesidir (miktar × son fiyat). Vergi/stopaj ekrana konmaz.
"""

import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Callable, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

import config
import portfoy_durum as durum
import tufe
import veritabani as vt
import yedek_ortak as yo
from portfoy_kayit import ETKIN_ISLEM_KOSULU

SURUM = "0.1.0"
KOK = Path(__file__).resolve().parent
ARAYUZ_KLASORU = KOK / "arayuz" / "dist"
IZINLI_HOSTLAR = ["127.0.0.1", "localhost"]
IZINLI_YONTEMLER = ("GET", "HEAD")
# FastAPI'nin yerleşik OpenTelemetry katmanı kapalı (SDK/dışa aktarıcı kurulu değil; çevre değişkeniyle de açılmaz)
TELEMETRI_KAPALI = {"auto_configure": False, "tracing": False, "metrics": False, "logs": False,
                    "operation_spans": False}
# Vite geliştirme sunucusunun yerel adresi (yalnızca --gelistirme'de CORS izni alır)
VITE_ADRESLERI = ["http://127.0.0.1:5173", "http://localhost:5173"]
CSP_DOSYASI = KOK / "arayuz" / "csp.json"
STIL_OZETI_DESENI = re.compile(r"^sha256-[A-Za-z0-9+/]{43}=$")


def stil_ozetleri(yol=CSP_DOSYASI):
    """Satır içi stile izin verilen SHA-256 özetleri (arayuz/csp.json; arayuz/src/csp.test.tsx doğrular).

    Tek istisna NumberFlow'un gölge DOM stilidir; 'unsafe-inline' kullanılmaz. Biçimi bozuk özet hata verir.
    """
    ozetler = json.loads(Path(yol).read_text(encoding="utf-8"))["stil_ozetleri"]
    if not isinstance(ozetler, list) or not all(isinstance(o, str) and STIL_OZETI_DESENI.match(o) for o in ozetler):
        raise ValueError("arayuz/csp.json: stil_ozetleri yalnızca 'sha256-...' özetlerinden oluşmalı.")
    return ozetler


def csp_metni(ozetler):
    stil = " ".join(["'self'", *(f"'{o}'" for o in ozetler)])
    return ("default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'none'; "
            f"style-src {stil}")


CSP = csp_metni(stil_ozetleri())
GUVENLIK_BASLIKLARI = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
DEGER_ETIKETI = "Bugünkü fiyatla değer (vergi ve masraf öncesi)"
DEGER_BILINMIYOR = "Fiyat yok ({tarih} veya öncesi); değer bilinmiyor."
KAYNAK_ETIKETLERI = {"elle": "elle", "tefas_dosya": "TEFAS dosyası", "binance": "Binance", "evds": "EVDS"}
ESKI_ETIKETLI_KAYNAKLAR = ("elle", "tefas_dosya")
# Dış nakit akışı sayılan işlem türleri (dis_akis_kurus sorgusundaki sabit liste; test denetler)
DIS_AKIS_TURLERI = ("YATIRMA", "CEKME", "ACILIS")
DONEM_ADLARI = {"ay": "bu ay", "ceyrek": "bu çeyrek", "yil": "bu yıl"}
DONEM_BASLIKLARI = {"ay": "Bu ay", "ceyrek": "Bu çeyrek", "yil": "Bu yıl"}
# Ekranlardaki kova sırası (para planı sırası). portfoy_durum.KOVA_SIRASI komut satırı raporu için değişmez.
EKRAN_KOVA_SIRASI = ("STRATEJI", "ACIL", "DAGITILMAMIS", "PLAN_DISI")
YONTEM_KISA = "Yeni para hariç, yaklaşık."
# Kişisel kurum/varlık simgeleri (git dışı). Dosya adı kod + .svg/.png; başka ad yok sayılır.
LOGO_KLASORU = KOK / "arayuz" / "public" / "yerel-logolar"
LOGO_ADI = re.compile(r"^([A-Za-z0-9_-]{1,64})\.(svg|png)$")
YONTEM_NOTU = ("Yeni para hariç, yaklaşık: dönemdeki dış nakit akışları (yatırma, çekme, açılış) dönem sonunda "
               "sayılır. Kesin getiri (XIRR) Performans bölümünde olacak.")
DENGELEME_GUNU_METNI = f"{config.DENGELEME_AY_GUN[1]:02d}.{config.DENGELEME_AY_GUN[0]:02d}"
KURAL_METINLERI = [
    f"Sapma bandı yok; dengeleme yılda bir, {DENGELEME_GUNU_METNI}'de yapılır.",
    "Para sırası: vadesiz hesapta bir aylık gider tamponu kalır; fazlası acil durum kovasına (hedef dolana "
    "kadar); acil durum dolunca strateji portföyüne.",
    "Her ayın yeni parası strateji portföyünde en eksik ayağa gider (hesap, tavsiye değil).",
    f"Strateji portföyünün ay sonu reel düşüşü %{config.GOZDEN_GECIRME_REEL_DUSUS_YUZDE}'i geçerse: satış yok; "
    f"sonraki {DENGELEME_GUNU_METNI}'de zorunlu gözden geçirme.",
]


KILITLI = "Veritabanı şu an kilitli (bir yazma işlemi sürüyor olabilir); bitince sayfayı yenileyin."
BOZUK = "Veritabanı dosyası okunamadı (bozuk ya da bu projenin veritabanı değil)."
# SQLite meşgul/kilitli birincil hata kodları; başka OperationalError (ör. "no such column") kod hatasıdır, gizlenmez
KILIT_KODLARI = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)


def _sqlite_hatasi(hata):
    """Kilitli ya da bozuk veritabanı hatasını VeriHatasi'ye çevirir; programlama hatalarında None (yeniden yükselt)."""
    kod = (getattr(hata, "sqlite_errorcode", None) or 0) & 0xFF
    if isinstance(hata, sqlite3.OperationalError):
        return VeriHatasi(KILITLI, kod="okunamadi") if kod in KILIT_KODLARI else None
    if type(hata) is sqlite3.DatabaseError:
        return VeriHatasi(BOZUK, kod="okunamadi")
    return None


class VeriHatasi(Exception):
    """Veritabanı ya da veri dosyası kullanılamıyor; mesaj kişisel yol içermez. kod: "yok", "uyumsuz", "okunamadi"."""

    def __init__(self, mesaj, kod="uyumsuz"):
        super().__init__(mesaj)
        self.kod = kod


# ---------------------------------------------------------------------------
# Ayar ve bağlantı
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Ayar:
    """Uygulamanın çalışma ayarı. Testler ve demo kendi yollarını verir."""

    vt_yolu: str
    tufe_yolu: str | None = None
    # None: yedek denetimi yapılmaz (demo)
    yedek_klasorleri: tuple | None = None
    tampon_kurus: int | None = None
    demo: bool = False
    gelistirme: bool = False
    arayuz_klasoru: str | None = str(ARAYUZ_KLASORU)
    # None: logo yok, her zaman rozet ve tür ikonu (demo ve testler)
    logo_klasoru: str | None = None
    bugun: Callable[[], date] = field(default=date.today)
    simdi: Callable[[], datetime] = field(default=datetime.now)


def tampon_kurus_coz(deger):
    """config.NAKIT_TAMPONU_TL değerini kuruşa çevirir. None ise None; geçersizse ValueError."""
    if deger is None:
        return None
    if isinstance(deger, bool) or not isinstance(deger, int) or deger <= 0:
        raise ValueError("NAKIT_TAMPONU_TL pozitif bir tam sayı (TL) olmalı, örnek: NAKIT_TAMPONU_TL = 30000")
    return deger * 100


@contextmanager
def okuma_baglantisi(ayar):
    """Salt-okuma bağlantı açar, şema sürümünü denetler ve iş bitince kapatır."""
    try:
        baglanti = yo.okuma_baglantisi(ayar.vt_yolu)
    except yo.YedekHatasi:
        raise VeriHatasi("Veritabanı bulunamadı. Önce 'python islem_ekle.py kur' ile oluşturun.", kod="yok") from None
    except sqlite3.Error as hata:
        donusmus = _sqlite_hatasi(hata)
        if donusmus is None:
            raise
        raise donusmus from None
    try:
        baglanti.row_factory = sqlite3.Row
        surum = vt.surum_oku(baglanti)
        if surum != vt.SEMA_SURUMU:
            raise VeriHatasi(f"Veritabanı şema sürümü {surum}, beklenen {vt.SEMA_SURUMU}. Dashboard göç yapmaz; "
                             "README 'Şema güncellemesi' adımlarını uygulayın.")
        if vt.sema_sorunu(baglanti, surum):
            raise VeriHatasi("Veritabanı şeması eksik ya da elle değiştirilmiş görünüyor.")
        yield baglanti
    except sqlite3.Error as hata:
        # Kilitli ya da bozuk dosya: "API'ye ulaşılamadı" yerine açık mesaj; yol yazılmaz. Kod hataları 500 kalır.
        donusmus = _sqlite_hatasi(hata)
        if donusmus is None:
            raise
        raise donusmus from None
    finally:
        baglanti.close()


TUFE_YOK = "TÜFE verisi yok; reel değer hesaplanamadı."
TUFE_BOZUK = ("TÜFE dosyası okunamadı ya da bozuk (tekrar eden ay, boş ya da pozitif olmayan değer); "
              "reel değer hesaplanamadı.")


def _tufe(ayar):
    """TÜFE serisini ve sorun metnini döndürür: (seri, None) ya da (None, "yok"/"bozuk" açıklaması)."""
    try:
        return tufe.tufe_oku(ayar.tufe_yolu), None
    except FileNotFoundError:
        return None, TUFE_YOK
    except (OSError, KeyError, ValueError):
        return None, TUFE_BOZUK


# ---------------------------------------------------------------------------
# Biçim yardımcıları (makine okunur metin; Türkçe biçim arayüzde)
# ---------------------------------------------------------------------------


def tl(kurus):
    """Kuruşu ondalık noktalı TL metnine çevirir: 123456 -> "1234.56". None -> None."""
    if kurus is None:
        return None
    isaret = "-" if kurus < 0 else ""
    tam, kesir = divmod(abs(kurus), 100)
    return f"{isaret}{tam}.{kesir:02d}"


def olcekli(deger, ondalik, en_az=0):
    """Ölçekli tam sayıyı ondalık noktalı metne çevirir; sondaki sıfırlar en_az basamağa kadar atılır."""
    if deger is None:
        return None
    isaret = "-" if deger < 0 else ""
    tam, kesir = divmod(abs(deger), 10**ondalik)
    metin = str(kesir).rjust(ondalik, "0").rstrip("0").ljust(en_az, "0")
    return f"{isaret}{tam}" + (f".{metin}" if metin else "")


def yuzde(oran, ondalik=2):
    """Oranı (Decimal ya da float; 0.2512) yüzde metnine çevirir: "25.12". None -> None."""
    if oran is None:
        return None
    deger = (Decimal(str(oran)) * 100).quantize(Decimal(1).scaleb(-ondalik), rounding=ROUND_HALF_UP)
    return f"{deger:.{ondalik}f}"


def tl_metin(kurus):
    """Mesaj metinleri için Türkçe tutar: "₺12.345,00"."""
    return ("−₺" if kurus < 0 else "₺") + vt.kurus_metin(abs(kurus))


# ---------------------------------------------------------------------------
# Yanıt modelleri
# ---------------------------------------------------------------------------


class Saglik(BaseModel):
    uygulama: str
    surum: str
    demo: bool
    veritabani: Literal["hazir", "yok", "uyumsuz", "okunamadi"]
    salt_okuma: bool | None
    sema_surumu: int | None
    tufe_son_ay: str | None
    hata: str | None


class FiyatBilgisi(BaseModel):
    fiyat: str
    tarih: str
    kaynak: str
    kaynak_etiketi: str
    yas_gun: int
    eski: bool


class AnaMesaj(BaseModel):
    tur: Literal["hata", "uyari", "bilgi"]
    metin: str
    aciklama: str | None
    digerleri: list[str]


class ReelDegisim(BaseModel):
    yuzde: str | None
    # True: dönemin bir ucunun TÜFE'si henüz yayımlanmadı; reel rakam YOK (notu ne zaman geleceğini söyler)
    gecici: bool
    notu: str | None


class DonemDegisimi(BaseModel):
    donem: Literal["ay", "ceyrek", "yil"]
    donem_adi: str
    # Ekrandaki dönem satırı, ör. "Bu ay (31.10.2026 sonrası)" ya da "Ekim 2026"
    baslik: str
    baslangic_tarihi: str
    bitis_tarihi: str
    onceki_deger_tl: str | None
    son_deger_tl: str | None
    degisim_tl: str | None
    net_dis_akis_tl: str | None
    piyasa_etkisi_tl: str | None
    nominal_yuzde: str | None
    # nominal_yuzde yoksa nedeni (ör. dönem başında değer yok); reel notundan ayrı
    nominal_notu: str | None
    reel: ReelDegisim
    yontem: str
    yontem_kisa: str


class Toplam(BaseModel):
    # Değeri bilinmeyen hesap varsa None (kısmi toplam tam toplam gibi gösterilmez); eksik listesi doludur
    deger_tl: str | None
    eksik: list[str]
    etiket: str
    # Bugüne kadar (nominal); reel rakamı yok çünkü içinde bulunulan ayın TÜFE'si yayımlanmadı
    donem: DonemDegisimi
    # TÜFE'si yayımlanmış son ay sonuna kadar (nominal ve reel birlikte); TÜFE yoksa None, nedeni notta
    reel_donem: DonemDegisimi | None
    reel_donem_notu: str | None


class Kova(BaseModel):
    kod: str
    ad: str
    deger_tl: str | None
    eksik: list[str]
    hedef_tl: str | None
    doluluk_yuzde: str | None
    # Hedefe kalan tutar (hedef doluysa "0.00"); hedef yoksa ya da değer bilinmiyorsa None
    hedefe_kalan_tl: str | None
    toplam_icindeki_yuzde: str | None


class AyakAgirligi(BaseModel):
    ayak: str
    ad: str
    deger_tl: str
    agirlik_yuzde: str
    # Toplam varlık içindeki pay (Dağılım çubuğu); toplam bilinmiyorsa None
    toplam_icindeki_yuzde: str | None
    hedef_yuzde: str
    fark_puan: str
    fark_tl: str
    hedefte: bool


class StratejiDurumu(BaseModel):
    tanimli: bool
    kod: str | None
    ad: str | None
    baslangic: str | None
    hesaplandi: bool
    ayaklar: list[AyakAgirligi]


class Dengeleme(BaseModel):
    tarih: str
    kalan_gun: int


class TazelikSatiri(BaseModel):
    varlik: str
    ad: str
    fiyat: FiyatBilgisi


class Tazelik(BaseModel):
    esik_gun: int
    eski_sayisi: int
    # Fiyat tarihlerinin en eskisi (fiyatlı varlık yoksa None)
    en_eski_tarih: str | None
    fiyatsiz: list[str]
    satirlar: list[TazelikSatiri]


class Tampon(BaseModel):
    tanimli: bool
    tampon_tl: str | None
    fazla_nakit_tl: str | None
    bilgi: str | None


class SonYedek(BaseModel):
    metin: str
    uyari: bool


class TufeDurumu(BaseModel):
    son_ay: str | None
    kural: str
    bilgi: str | None


class GenelBakis(BaseModel):
    tarih: str
    # Etkin (iptal edilmemiş) işlem yoksa True: veritabanı kurulmuş ama açılış bakiyeleri girilmemiş
    bos: bool
    ana_mesaj: AnaMesaj
    toplam: Toplam
    kovalar: list[Kova]
    strateji: StratejiDurumu
    dengeleme: Dengeleme
    tazelik: Tazelik
    tampon: Tampon
    uyarilar: list[str]
    son_yedek: SonYedek
    tufe: TufeDurumu


class AylikNokta(BaseModel):
    tarih: str
    ay_ici: bool
    toplam_tl: str | None
    kovalar: dict[str, str | None]
    # Birikimli net dış akış (yatırma − çekme + açılış değeri) bu güne kadar; bilinmiyorsa None
    yatirilan_tl: str | None
    reel_tl: str | None
    yatirilan_reel_tl: str | None
    # True: bu tarihin TÜFE'si yayımlanmadı, reel değer yok
    reel_gecici: bool


class AylikSeri(BaseModel):
    tarih: str
    reel_aciklama: str
    # Reel değeri olmayan (TÜFE'si beklenen) noktaların notu, ör. "Ekim TÜFE'si 05.11'de; Kasım TÜFE'si 05.12'de"
    reel_bekleyen_notu: str | None
    noktalar: list[AylikNokta]


class Maliyet(BaseModel):
    bilinen_tl: str
    bilinmeyen_miktar: str | None


class HesapSatiri(BaseModel):
    kod: str
    tur: str
    kurum: str
    kurum_ad: str
    miktar: str
    deger_tl: str | None
    maliyet: Maliyet | None
    agirlik_yuzde: str | None
    # Bakiye (miktar) sıfır: Varlıklar ekranında satır gösterilmez; değer ve toplamlar değişmez (sıfır)
    sifir_bakiye: bool


class VarlikSatiri(BaseModel):
    varlik: str
    ad: str
    tur: str
    birim: str
    miktar: str
    deger_tl: str | None
    # Değer bilinmiyorsa kısa neden (ekranda görünür metin); değer biliniyorsa None
    deger_notu: str | None
    fiyat: FiyatBilgisi | None
    maliyet: Maliyet | None
    agirlik_yuzde: str | None
    # Bütün hesaplarının bakiyesi sıfır (satır gösterilmez)
    sifir_bakiye: bool
    hesaplar: list[HesapSatiri]


class AyakGrubu(BaseModel):
    ayak: str | None
    ad: str
    deger_tl: str | None
    agirlik_yuzde: str | None
    # Bütün hesaplarının bakiyesi sıfır (satır gösterilmez)
    sifir_bakiye: bool
    varliklar: list[VarlikSatiri]


class KovaGrubu(BaseModel):
    kod: str
    ad: str
    deger_tl: str | None
    agirlik_yuzde: str | None
    # Bütün hesaplarının bakiyesi sıfır (satır gösterilmez)
    sifir_bakiye: bool
    ayaklar: list[AyakGrubu]


class Varliklar(BaseModel):
    tarih: str
    # Genel Bakış'taki bos ile aynı tanım: etkin (iptal edilmemiş) işlem yok
    bos: bool
    etiket: str
    agirlik_aciklama: str
    toplam_tl: str | None
    kovalar: list[KovaGrubu]


class Logolar(BaseModel):
    # kod -> yerel adres (/yerel-logolar/<dosya>); demoda ve klasör yoksa boş
    dosyalar: dict[str, str]


class Kurallar(BaseModel):
    dengeleme_ay: int
    dengeleme_gun: int
    reel_dusus_esigi_yuzde: int
    fiyat_eski_gun: int
    tufe_yayin_gunu: int
    tufe_kurali: str
    deger_etiketi: str
    degisim_yontemi: str
    metinler: list[str]
    tavsiye_degil: str


# ---------------------------------------------------------------------------
# Hesaplar
# ---------------------------------------------------------------------------


def dengeleme_tarihi(bugun):
    """Bugün ya da sonraki ilk dengeleme günü."""
    ay, gun = config.DENGELEME_AY_GUN
    hedef = date(bugun.year, ay, gun)
    return hedef if hedef >= bugun else date(bugun.year + 1, ay, gun)


def donem_baslangici(bugun, donem):
    """Dönemin karşılaştırma tarihi: önceki ayın, çeyreğin ya da yılın son günü."""
    if donem == "ay":
        return bugun.replace(day=1) - timedelta(days=1)
    if donem == "ceyrek":
        ilk_ay = 3 * ((bugun.month - 1) // 3) + 1
        return bugun.replace(month=ilk_ay, day=1) - timedelta(days=1)
    return date(bugun.year - 1, 12, 31)


def fiyat_bilgisi(fiyat, varlik_tur, bugun):
    """durum_hesapla'daki fiyat sözlüğünden arayüz satırı; "eski" yalnızca elle ve tefas_dosya için."""
    kaynak = fiyat["kaynak"]
    yas = (bugun - date.fromisoformat(fiyat["tarih"])).days
    etiket = KAYNAK_ETIKETLERI.get(kaynak, kaynak)
    if kaynak == "elle" and varlik_tur == "metal":
        # 11.11 kararı: metal değerlemesi bankanın alış fiyatıyla yapılır
        etiket = "elle, banka alış"
    return FiyatBilgisi(
        fiyat=olcekli(fiyat["fiyat_e8"], vt.FIYAT_ONDALIK, en_az=2), tarih=fiyat["tarih"], kaynak=kaynak,
        kaynak_etiketi=etiket, yas_gun=yas,
        eski=kaynak in ESKI_ETIKETLI_KAYNAKLAR and yas > config.DASHBOARD_FIYAT_ESKI_GUN,
    )


def dis_akis_kurus(baglanti, baslangic, bitis):
    """(baslangic, bitis] aralığındaki dış nakit akışlarının toplamı (kuruş); bilinmiyorsa None.

    Dış akış: YATIRMA (+), CEKME (−), ACILIS (açılış günündeki piyasa değeriyle +). Hesaplar arası AKTARIM,
    ALIS, SATIS, KAR_PAYI ve MASRAF dış akış değildir. İptal edilen işlemler dışarıda kalır.
    """
    akislar = dis_akislar(baglanti, baslangic, bitis)
    if any(k is None for _, k in akislar):
        return None
    return sum(k for _, k in akislar)


def dis_akislar(baglanti, baslangic, bitis):
    """(baslangic, bitis] aralığındaki dış akış bacakları: [(tarih, kuruş ya da None)], tarih sırasıyla.

    None: açılış kaydının o güne ait fiyatı yok (değer bilinmiyor). Türler DIS_AKIS_TURLERI.
    """
    satirlar = baglanti.execute(
        "SELECT i.tarih, b.miktar_e8, v.id AS varlik_id, v.tur AS varlik_tur "
        "FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id JOIN hesaplar h ON h.id = b.hesap_id "
        "JOIN varliklar v ON v.id = h.varlik_id "
        "WHERE i.tur IN ('YATIRMA', 'CEKME', 'ACILIS') AND i.tarih > ? AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU
        + " ORDER BY i.tarih, i.id, b.id",
        (baslangic, bitis),
    ).fetchall()
    akislar = []
    for s in satirlar:
        if s["varlik_tur"] == "tl":
            akislar.append((s["tarih"], vt.tl_miktar_kurus(s["miktar_e8"])))
            continue
        fiyat = durum.fiyat_sec(baglanti, s["varlik_id"], s["tarih"])
        akislar.append((s["tarih"], None if fiyat is None else vt.deger_kurus(s["miktar_e8"], fiyat["fiyat_e8"])))
    return akislar


@dataclass
class MesajGirdisi:
    """Ana mesajın dayandığı durum. ana_mesaj_uret saf fonksiyondur; test edilir."""

    bugun: date
    eksik_hesaplar: list
    eski_fiyatlar: list  # [(varlık kodu, fiyat tarihi)]
    vadeler: list  # [(hesap, bitiş, kalan gün)]
    dagitilmamis_kurus: int | None  # değeri bilinmiyorsa None: nakit kuralı çalışmaz
    tampon_kurus: int | None
    acil_deger_kurus: int | None  # değeri bilinmiyorsa None: acil adımı hesaplanmaz
    acil_hedef_kurus: int | None
    en_eksik_ayak: str | None
    yedek_uyarisi: str | None


def ana_mesaj_uret(g):
    """Öncelik sırasıyla ana mesajı ve diğer mesajları üretir.

    Sıra: (1) değeri bilinmeyen hesap, (2) eski fiyat, (3) dolmuş ya da yaklaşan vade, (4) tamponu aşan
    dağıtılmamış nakit (para sırası: tampon → acil durum hedefi → strateji, en eksik ayak), (5) eski ya da
    olmayan yedek, (6) Aralık ise dengeleme ayı. Hiçbiri yoksa "Bu ay yapacak bir şey yok".
    """
    dengeleme = dengeleme_tarihi(g.bugun)
    kalan = (dengeleme - g.bugun).days
    mesajlar = []  # (tür, metin, açıklama)
    if g.eksik_hesaplar:
        mesajlar.append(("hata", "Değeri bilinmeyen hesap var (fiyat yok): " + ", ".join(g.eksik_hesaplar) + ".",
                         None))
    if g.eski_fiyatlar:
        ayrinti = ", ".join(f"{v} ({date.fromisoformat(t):%d.%m.%Y})" for v, t in g.eski_fiyatlar)
        mesajlar.append(("uyari", f"{config.DASHBOARD_FIYAT_ESKI_GUN} günden eski fiyat: {ayrinti}.", None))
    for hesap, bitis, kalan_gun in g.vadeler:
        bitis_metni = f"{date.fromisoformat(bitis):%d.%m.%Y}"
        if kalan_gun < 0:
            mesajlar.append(("uyari", f"{hesap}: vade {bitis_metni} tarihinde doldu ama kapatılmamış.", None))
        elif kalan_gun <= durum.YAKLASAN_VADE_GUN:
            mesajlar.append(("uyari", f"{hesap}: vade {kalan_gun} gün sonra ({bitis_metni}) doluyor.", None))
    if g.tampon_kurus is not None and g.dagitilmamis_kurus is not None and g.dagitilmamis_kurus > g.tampon_kurus:
        fazla = g.dagitilmamis_kurus - g.tampon_kurus
        bas = f"Fazla nakit {tl_metin(fazla)} (tampon üstü)"
        ayak = g.en_eksik_ayak or "hesaplanamadı"
        if g.acil_hedef_kurus is None:
            metin = f"{bas}: acil durum hedefi tanımlı değil; sıradaki adım hesaplanamadı."
        elif g.acil_deger_kurus is None:
            metin = f"{bas}: acil durum kovasının değeri bilinmiyor; sıradaki adım hesaplanamadı."
        elif g.acil_deger_kurus < g.acil_hedef_kurus:
            acil_kalan = g.acil_hedef_kurus - g.acil_deger_kurus
            metin = f"{bas}: acil durum hedefine {tl_metin(acil_kalan)} kaldı."
            if fazla > acil_kalan:
                metin = (f"{bas}: acil durum hedefine {tl_metin(acil_kalan)} kaldı; kalan "
                         f"{tl_metin(fazla - acil_kalan)} için strateji portföyünde en eksik ayak: {ayak}.")
        else:
            metin = f"{bas}: acil durum hedefi dolu; strateji portföyünde en eksik ayak: {ayak}."
        mesajlar.append(("uyari", metin, durum.TAVSIYE_DEGIL))
    if g.yedek_uyarisi:
        mesajlar.append(("uyari", g.yedek_uyarisi, None))
    if g.bugun.month == config.DENGELEME_AY_GUN[0]:
        mesajlar.append(("bilgi", f"Dengeleme ayı: yıllık dengeleme {dengeleme:%d.%m.%Y}'de, {kalan} gün kaldı.",
                         None))
    if not mesajlar:
        mesajlar.append(("bilgi", f"Bu ay yapacak bir şey yok, dengelemeye {kalan} gün kaldı.", None))
    tur, metin, aciklama = mesajlar[0]
    return AnaMesaj(tur=tur, metin=metin, aciklama=aciklama, digerleri=[m[1] for m in mesajlar[1:]])


def _adlar(baglanti, tablo):
    """kod -> ad sözlüğü (tablo adı sabittir, kullanıcı girdisi değildir)."""
    sorgular = {
        "varliklar": "SELECT kod, ad, tur, birim FROM varliklar",
        "ayaklar": "SELECT kod, ad FROM ayaklar",
        "kurumlar": "SELECT kod, ad FROM kurumlar",
        "hesaplar": "SELECT kod, tur FROM hesaplar",
    }
    return {r["kod"]: r for r in baglanti.execute(sorgular[tablo])}


def _eski_ve_tazelik(d, varlik_adlari, bugun):
    """Varlık başına (tekrarsız) fiyat tazeliği satırları ve fiyatı olmayan varlıklar."""
    satirlar, fiyatsiz, gorulen = [], [], set()
    for h in d["hesaplar"]:
        if h["varlik_tur"] == "tl" or h["varlik"] in gorulen:
            continue
        gorulen.add(h["varlik"])
        if h["fiyat"] is None:
            if h["miktar_e8"] != 0:
                fiyatsiz.append(h["varlik"])
            continue
        satirlar.append(TazelikSatiri(varlik=h["varlik"], ad=varlik_adlari[h["varlik"]]["ad"],
                                      fiyat=fiyat_bilgisi(h["fiyat"], h["varlik_tur"], bugun)))
    return satirlar, fiyatsiz


def _strateji(d):
    s = d["strateji"]
    genel = None if d["genel_eksik"] else d["genel_toplam_kurus"]
    ayaklar = [
        AyakAgirligi(
            ayak=a["ayak"], ad=a["ayak_ad"], deger_tl=tl(a["deger_kurus"]), agirlik_yuzde=yuzde(a["agirlik"]),
            toplam_icindeki_yuzde=_pay(a["deger_kurus"], genel),
            hedef_yuzde=yuzde(a["hedef"]), fark_puan=yuzde(a["fark_puan"] / 100), fark_tl=tl(a["fark_kurus"]),
            hedefte=a["hedefte"],
        )
        for a in s["ayaklar"]
    ]
    return StratejiDurumu(tanimli=s["tanimli"], kod=s["kod"], ad=s["ad"], baslangic=s["baslangic"],
                          hesaplandi=s["hesaplandi"], ayaklar=ayaklar)


def _kovalar(d):
    genel = d["genel_toplam_kurus"]
    sonuc = []
    for kod in EKRAN_KOVA_SIRASI:
        k = d["kovalar"][kod]
        doluluk = kalan = None
        if k["hedef_kurus"] and not k["eksik"]:
            doluluk = yuzde(Decimal(k["deger_kurus"]) / Decimal(k["hedef_kurus"]))
            kalan = max(k["hedef_kurus"] - k["deger_kurus"], 0)
        pay = yuzde(Decimal(k["deger_kurus"]) / Decimal(genel)) if genel > 0 and not d["genel_eksik"] else None
        deger = None if k["eksik"] else k["deger_kurus"]
        sonuc.append(Kova(kod=kod, ad=durum.KOVA_ADLARI[kod], deger_tl=tl(deger), eksik=k["eksik"],
                          hedef_tl=tl(k["hedef_kurus"]), doluluk_yuzde=doluluk, hedefe_kalan_tl=tl(kalan),
                          toplam_icindeki_yuzde=pay))
    return sonuc


def reel_donem_basligi(donem, bitis):
    """TÜFE'si yayımlanmış son ay sonuna kadar olan dönemin adı: "Ekim 2026", "2026 4. çeyrek, Ekim sonuna kadar"."""
    ay = tufe.AY_ADLARI[bitis.month - 1]
    if donem == "ay":
        return f"{ay} {bitis.year}"
    if donem == "ceyrek":
        ceyrek = (bitis.month - 1) // 3 + 1
        ad = f"{bitis.year} {ceyrek}. çeyrek"
        return ad if bitis.month % 3 == 0 else f"{ad}, {ay} sonuna kadar"
    return str(bitis.year) if bitis.month == 12 else f"{bitis.year}, {ay} sonuna kadar"


def _degisim(baglanti, donem, bas, bit, d_bit, baslik, tufe_serisi, tufe_sorunu, hesap_tarihi):
    """bas sonundan bit'e değişim: nominal (dış akış hariç) ve reel. Reel yalnızca iki ucun TÜFE'si de hesap
    tarihinde yayımlanmışsa; değilse reel rakam yok, gecici=True ve not ne zaman geleceğini söyler."""
    onceki = durum.durum_hesapla(baglanti, bas.isoformat())
    son_deger = None if d_bit["genel_eksik"] else d_bit["genel_toplam_kurus"]
    onceki_deger = None if onceki["genel_eksik"] else onceki["genel_toplam_kurus"]
    akis = dis_akis_kurus(baglanti, bas.isoformat(), bit.isoformat())
    degisim = piyasa = nominal = reel_yuzde = nominal_notu = None
    reel_gecici, reel_notu = False, None
    if son_deger is not None and onceki_deger is not None:
        degisim = son_deger - onceki_deger
        if akis is not None:
            piyasa = degisim - akis
            if onceki_deger > 0:
                nominal = yuzde(Decimal(piyasa) / Decimal(onceki_deger))
    if son_deger is None or onceki_deger is None:
        nominal_notu = "Değeri bilinmeyen hesap var; değişim hesaplanamadı."
    elif akis is None:
        nominal_notu = "Dönemdeki bir açılış kaydının o güne ait fiyatı yok; değişim hesaplanamadı."
    elif not onceki_deger:
        nominal_notu = "Dönem başında değer yok; yüzde hesaplanmaz."
    if son_deger is None or onceki_deger is None:
        reel_notu = "Değeri bilinmeyen hesap var; değişim hesaplanamadı."
    elif akis is None:
        reel_notu = "Dönemdeki bir açılış kaydının o güne ait fiyatı yok; değişim hesaplanamadı."
    elif tufe_serisi is None:
        reel_notu = tufe_sorunu
    else:
        carpan = tufe.reel_carpan([bas, bit], tufe_serisi, hesap_tarihi)
        if carpan["gecici"].any():
            # TÜFE'si beklenen uç: reel rakam gösterilmez (son yayımlanan TÜFE ile bölmek ayın enflasyonunu
            # sıfır saymak olurdu). Dönem başının TÜFE'si de beklenebilir; ikisi de yazılır.
            reel_gecici = True
            notlar = [tufe.gecici_notu(t, hesap_tarihi) for t, g in zip((bas, bit), carpan["gecici"]) if g]
            reel_notu = "; ".join(dict.fromkeys(notlar))
        elif pd.isna(carpan["tufe"].iloc[0]) or pd.isna(carpan["tufe"].iloc[1]):
            reel_notu = "Bu dönem için TÜFE yok; reel değer hesaplanamadı."
        elif not onceki_deger:
            reel_notu = "Dönem başında değer yok; yüzde hesaplanmaz."
        else:
            c_bas, c_son = carpan["tufe"].iloc[0], carpan["tufe"].iloc[1]
            # (V_son − akış) / TÜFE_son ÷ (V_bas / TÜFE_bas) − 1; TÜFE Decimal'e metinle çevrilir
            oran = (Decimal(son_deger - akis) / Decimal(str(c_son))) / (Decimal(onceki_deger) / Decimal(str(c_bas)))
            reel_yuzde = yuzde(oran - 1)
    return DonemDegisimi(
        donem=donem, donem_adi=DONEM_ADLARI[donem], baslik=baslik, baslangic_tarihi=bas.isoformat(),
        bitis_tarihi=bit.isoformat(), onceki_deger_tl=tl(onceki_deger), son_deger_tl=tl(son_deger),
        degisim_tl=tl(degisim), net_dis_akis_tl=tl(akis), piyasa_etkisi_tl=tl(piyasa), nominal_yuzde=nominal,
        nominal_notu=nominal_notu, reel=ReelDegisim(yuzde=reel_yuzde, gecici=reel_gecici, notu=reel_notu), yontem=YONTEM_NOTU,
        yontem_kisa=YONTEM_KISA,
    )


def _donem_degisimi(baglanti, d, bugun, donem, tufe_serisi, tufe_sorunu):
    """Bugüne kadarki değişim (içinde bulunulan ayın TÜFE'si yayımlanmadığından reel rakamı yok)."""
    bas = donem_baslangici(bugun, donem)
    baslik = f"{DONEM_BASLIKLARI[donem]} ({bas:%d.%m.%Y} sonrası)"
    return _degisim(baglanti, donem, bas, bugun, d, baslik, tufe_serisi, tufe_sorunu, bugun)


def _reel_donem(baglanti, bugun, donem, tufe_serisi, tufe_sorunu):
    """TÜFE'si yayımlanmış son ay sonuna kadarki değişim (nominal ve reel birlikte) ve yoksa nedeni.

    Dönem başı, o ay sonuna göre bulunur: ay için önceki ay sonu, çeyrek ve yıl için o çeyreğin ya da yılın
    başı. Örnek (27.11.2026, Ekim TÜFE'si yayımlanmış): ay = 30.09–31.10, yıl = 31.12.2025–31.10.2026.
    """
    if tufe_serisi is None:
        return None, tufe_sorunu
    bit = tufe.son_yayimlanan_ay_sonu(tufe_serisi, bugun)
    if bit is None:
        return None, TUFE_YAYIMLANMAMIS
    bas = donem_baslangici(bit, donem)
    d_bit = durum.durum_hesapla(baglanti, bit.isoformat())
    return _degisim(baglanti, donem, bas, bit, d_bit, reel_donem_basligi(donem, bit), tufe_serisi, tufe_sorunu,
                    bugun), None


def genel_bakis_hesapla(baglanti, ayar, donem):
    """Genel Bakış ekranının bütün verisi."""
    bugun = ayar.bugun()
    tarih = bugun.isoformat()
    d = durum.durum_hesapla(baglanti, tarih)
    varlik_adlari = _adlar(baglanti, "varliklar")
    tufe_serisi, tufe_sorunu = _tufe(ayar)
    tazelik_satirlari, fiyatsiz = _eski_ve_tazelik(d, varlik_adlari, bugun)
    eski = [(s.varlik, s.fiyat.tarih) for s in tazelik_satirlari if s.fiyat.eski]

    uyarilar = []
    for v in fiyatsiz:
        uyarilar.append(f"{v}: {tarih} veya öncesine ait fiyat yok; değeri bilinmiyor.")
    for v, t in eski:
        uyarilar.append(f"{v}: fiyat {date.fromisoformat(t):%d.%m.%Y} tarihli, "
                        f"{config.DASHBOARD_FIYAT_ESKI_GUN} günden eski.")
    if d["acil"]["hedef_kurus"] is None:
        uyarilar.append("Acil durum kovasının hedef tutarı girilmemiş ('islem_ekle.py kova-hedef ACIL <tutar>').")

    strateji = _strateji(d)
    en_eksik = None
    if strateji.hesaplandi and strateji.ayaklar:
        en_eksik_satir = min(d["strateji"]["ayaklar"], key=lambda a: a["fark_kurus"])
        en_eksik = en_eksik_satir["ayak_ad"]

    dagitilmamis_kova = d["kovalar"][durum.DAGITILMAMIS]
    dagitilmamis = None if dagitilmamis_kova["eksik"] else dagitilmamis_kova["deger_kurus"]
    acil_degeri = None if d["acil"]["eksik"] else d["acil"]["deger_kurus"]
    tampon = ayar.tampon_kurus
    if tampon is None:
        tampon_bilgi = Tampon(tanimli=False, tampon_tl=None, fazla_nakit_tl=None,
                              bilgi="Tampon tanımlı değil (config_yerel.py'de NAKIT_TAMPONU_TL); fazla nakit "
                                    "hesaplanmıyor.")
    elif dagitilmamis is None:
        tampon_bilgi = Tampon(tanimli=True, tampon_tl=tl(tampon), fazla_nakit_tl=None,
                              bilgi="Dağıtılmamış nakdin değeri bilinmiyor; fazla nakit hesaplanmıyor.")
    else:
        tampon_bilgi = Tampon(tanimli=True, tampon_tl=tl(tampon), fazla_nakit_tl=tl(max(dagitilmamis - tampon, 0)),
                              bilgi=None)

    if ayar.yedek_klasorleri is None:
        yedek = SonYedek(metin="Demo: yedek denetimi yapılmıyor.", uyari=False)
    else:
        metin, uyari = durum.yedek_durumu(list(ayar.yedek_klasorleri), ayar.simdi())
        yedek = SonYedek(metin=metin, uyari=uyari)

    girdi = MesajGirdisi(
        bugun=bugun, eksik_hesaplar=d["genel_eksik"], eski_fiyatlar=eski,
        vadeler=[(v["hesap"], v["bitis"], v["kalan_gun"]) for v in d["vadeler"]],
        dagitilmamis_kurus=dagitilmamis, tampon_kurus=tampon, acil_deger_kurus=acil_degeri,
        acil_hedef_kurus=d["acil"]["hedef_kurus"], en_eksik_ayak=en_eksik,
        yedek_uyarisi=yedek.metin if yedek.uyari else None,
    )
    dengeleme = dengeleme_tarihi(bugun)
    son_ay = None
    if tufe_serisi is not None:
        yayinda = tufe.yayimlanmis(tufe_serisi, bugun)
        son_ay = str(yayinda.index[-1]) if len(yayinda) else None
    bos = islem_yok_mu(baglanti)
    reel_donem, reel_donem_notu = _reel_donem(baglanti, bugun, donem, tufe_serisi, tufe_sorunu)
    return GenelBakis(
        tarih=tarih,
        bos=bos,
        ana_mesaj=ana_mesaj_uret(girdi),
        toplam=Toplam(deger_tl=None if d["genel_eksik"] else tl(d["genel_toplam_kurus"]), eksik=d["genel_eksik"],
                      etiket=DEGER_ETIKETI,
                      donem=_donem_degisimi(baglanti, d, bugun, donem, tufe_serisi, tufe_sorunu),
                      reel_donem=reel_donem, reel_donem_notu=reel_donem_notu),
        kovalar=_kovalar(d),
        strateji=strateji,
        dengeleme=Dengeleme(tarih=dengeleme.isoformat(), kalan_gun=(dengeleme - bugun).days),
        tazelik=Tazelik(esik_gun=config.DASHBOARD_FIYAT_ESKI_GUN, eski_sayisi=len(eski),
                        en_eski_tarih=min((s.fiyat.tarih for s in tazelik_satirlari), default=None),
                        fiyatsiz=fiyatsiz,
                        satirlar=tazelik_satirlari),
        tampon=tampon_bilgi,
        uyarilar=uyarilar,
        son_yedek=yedek,
        tufe=TufeDurumu(son_ay=son_ay, kural=tufe.KURAL_ETIKETI,
                        bilgi=tufe_sorunu),
    )


def islem_yok_mu(baglanti):
    """Etkin (iptal edilmemiş) işlem yoksa True. Genel Bakış ve Varlıklar aynı tanımı kullanır."""
    return baglanti.execute("SELECT COUNT(*) FROM islemler i WHERE " + ETKIN_ISLEM_KOSULU).fetchone()[0] == 0


TUFE_YAYIMLANMAMIS = "TÜFE verisinde bugüne kadar yayımlanmış ay yok; reel değer hesaplanamadı."


def ay_sonlari(ilk, bugun):
    """ilk tarihin ayından bugünden önceki son ay sonuna kadar her ayın son günü."""
    sonuc = []
    ay = date(ilk.year, ilk.month, 1)
    while True:
        sonraki = date(ay.year + (ay.month == 12), ay.month % 12 + 1, 1)
        son_gun = sonraki - timedelta(days=1)
        if son_gun >= bugun:
            return sonuc
        sonuc.append(son_gun)
        ay = sonraki


def aylik_seri_hesapla(baglanti, ayar):
    """İlk işlemin ayından itibaren ay sonu değerleri ve bugünkü (ay içi) nokta.

    Reel değerler, yayımlanmış son TÜFE ayının TL'siyle verilir. Böylece yalnızca TÜFE'si henüz yayımlanmamış
    noktalar (geçici bayrağı) TÜFE yayımlanınca değişir.
    """
    bugun = ayar.bugun()
    ilk = baglanti.execute("SELECT MIN(i.tarih) FROM islemler i WHERE " + ETKIN_ISLEM_KOSULU).fetchone()[0]
    tarihler = [] if ilk is None else [*ay_sonlari(date.fromisoformat(ilk), bugun), bugun]
    tufe_serisi, tufe_sorunu = _tufe(ayar)
    # İşlem yoksa (boş veritabanı) nokta da yoktur; açıklama yine dolu döner
    carpan, c_ref, aciklama = None, None, tufe_sorunu or tufe.KURAL_ETIKETI
    if tufe_serisi is not None:
        yayinda = tufe.yayimlanmis(tufe_serisi, bugun)
        if not len(yayinda):
            aciklama = TUFE_YAYIMLANMAMIS
        elif tarihler:
            carpan = tufe.reel_carpan(tarihler, tufe_serisi, bugun)
            c_ref = Decimal(str(yayinda.iloc[-1]))
            ay = yayinda.index[-1]
            # Kural metni /api/kurallar'da (tufe_kurali); burada yalnızca referans ay
            aciklama = f"Reel değerler {tufe.ay_adi(ay)} {ay.year} TL'siyle (yayımlanmış son TÜFE ayı)."
    # Birikimli yatırılan para: bütün dış akışlar (ilk işlemden bugüne); reel için her akış kendi ayının TÜFE'siyle
    akislar = dis_akislar(baglanti, "0000-01-01", bugun.isoformat()) if tarihler else []
    akis_carpan = None
    if carpan is not None and akislar:
        akis_carpan = tufe.reel_carpan([date.fromisoformat(t) for t, _ in akislar], tufe_serisi, bugun)
    noktalar = []
    for i, gun in enumerate(tarihler):
        d = durum.durum_hesapla(baglanti, gun.isoformat())
        toplam = None if d["genel_eksik"] else d["genel_toplam_kurus"]
        oncekiler = [(j, k) for j, (t, k) in enumerate(akislar) if t <= gun.isoformat()]
        yatirilan = None if any(k is None for _, k in oncekiler) else sum(k for _, k in oncekiler)
        reel = yatirilan_reel = None
        gecici = bool(carpan["gecici"].iloc[i]) if carpan is not None else False
        if carpan is not None and not pd.isna(carpan["tufe"].iloc[i]):
            if toplam is not None:
                # değer × TÜFE_ref / TÜFE_gün, kuruşa yuvarlanır
                oran = c_ref / Decimal(str(carpan["tufe"].iloc[i]))
                reel = int((Decimal(toplam) * oran).quantize(Decimal(1), rounding=ROUND_HALF_UP))
            if yatirilan is not None and akis_carpan is not None:
                tufeler = [akis_carpan["tufe"].iloc[j] for j, _ in oncekiler]
                if not any(pd.isna(x) for x in tufeler):
                    toplam_reel = sum((Decimal(k) * c_ref / Decimal(str(x)) for (_, k), x in zip(oncekiler, tufeler)),
                                      Decimal(0))
                    yatirilan_reel = int(toplam_reel.quantize(Decimal(1), rounding=ROUND_HALF_UP))
        noktalar.append(AylikNokta(
            tarih=gun.isoformat(), ay_ici=gun == bugun, toplam_tl=tl(toplam),
            kovalar={kod: None if d["kovalar"][kod]["eksik"] else tl(d["kovalar"][kod]["deger_kurus"])
                     for kod in EKRAN_KOVA_SIRASI},
            yatirilan_tl=tl(yatirilan), reel_tl=tl(reel), yatirilan_reel_tl=tl(yatirilan_reel),
            reel_gecici=gecici,
        ))
    bekleyen = None
    if carpan is not None and carpan["gecici"].any():
        notlar = [tufe.gecici_notu(g, bugun) for g, b in zip(tarihler, carpan["gecici"]) if b]
        bekleyen = "; ".join(dict.fromkeys(notlar))
    return AylikSeri(tarih=bugun.isoformat(), reel_aciklama=aciklama, reel_bekleyen_notu=bekleyen, noktalar=noktalar)


def _maliyet(m):
    if m is None:
        return None
    bilinmeyen = m["bilinmeyen_miktar_e8"]
    return Maliyet(bilinen_tl=tl(m["bilinen_kurus"]),
                   bilinmeyen_miktar=olcekli(bilinmeyen, vt.MIKTAR_ONDALIK) if bilinmeyen else None)


def _pay(deger, toplam):
    if deger is None or toplam is None or toplam <= 0:
        return None
    return yuzde(Decimal(deger) / Decimal(toplam))


def _toplam(degerler):
    degerler = list(degerler)
    return None if any(x is None for x in degerler) else sum(degerler)


def _sifir_bakiye(hesaplar):
    """Bütün hesapların bakiyesi (miktar) sıfır mı? Varlıklar ekranı bu satırları göstermez (kullanıcı kararı,
    tasarım turu 3). Karar burada verilir; arayüz yalnızca bu alana bakar. Sıfır bakiyenin değeri sıfırdır,
    bu yüzden gizlemek hiçbir toplamı değiştirmez."""
    return all(h["miktar_e8"] == 0 for h in hesaplar)


def varliklar_hesapla(baglanti, ayar, tarih=None):
    """Kova → ayak → varlık → hesap kırılımı. Ağırlık her düzeyde toplam varlık içindeki paydır."""
    gun = date.fromisoformat(tarih) if tarih else ayar.bugun()
    d = durum.durum_hesapla(baglanti, gun.isoformat())
    varlik_adlari, ayak_adlari = _adlar(baglanti, "varliklar"), _adlar(baglanti, "ayaklar")
    kurum_adlari = _adlar(baglanti, "kurumlar")
    hesap_turleri = {kod: satir["tur"] for kod, satir in _adlar(baglanti, "hesaplar").items()}
    genel = None if d["genel_eksik"] else d["genel_toplam_kurus"]
    kovalar = []
    for kod in EKRAN_KOVA_SIRASI:
        hesaplar = [h for h in d["hesaplar"] if h["kova"] == kod]
        if not hesaplar:
            continue
        kova_degeri = _toplam(h["deger_kurus"] for h in hesaplar)
        ayak_sirasi = list(dict.fromkeys(h["ayak"] for h in hesaplar))
        ayaklar = []
        for ayak in ayak_sirasi:
            ayak_hesaplari = [h for h in hesaplar if h["ayak"] == ayak]
            varliklar = []
            for varlik in dict.fromkeys(h["varlik"] for h in ayak_hesaplari):
                vh = [h for h in ayak_hesaplari if h["varlik"] == varlik]
                v_degeri = _toplam(h["deger_kurus"] for h in vh)
                fiyatli = next((h for h in vh if h["fiyat"] is not None), None)
                maliyetler = [h["maliyet"] for h in vh]
                v_maliyet = None
                if all(m is not None for m in maliyetler):
                    v_maliyet = _maliyet({k: sum(m[k] for m in maliyetler)
                                          for k in ("bilinen_kurus", "bilinen_miktar_e8", "bilinmeyen_miktar_e8")})
                bilgi = varlik_adlari[varlik]
                varliklar.append(VarlikSatiri(
                    varlik=varlik, ad=bilgi["ad"], tur=bilgi["tur"], birim=bilgi["birim"],
                    miktar=olcekli(sum(h["miktar_e8"] for h in vh), vt.MIKTAR_ONDALIK) or "0",
                    deger_tl=tl(v_degeri),
                    deger_notu=None if v_degeri is not None else DEGER_BILINMIYOR.format(tarih=f"{gun:%d.%m.%Y}"),
                    fiyat=fiyat_bilgisi(fiyatli["fiyat"], fiyatli["varlik_tur"], gun) if fiyatli else None,
                    maliyet=v_maliyet, agirlik_yuzde=_pay(v_degeri, genel), sifir_bakiye=_sifir_bakiye(vh),
                    hesaplar=[HesapSatiri(kod=h["kod"], tur=hesap_turleri[h["kod"]], kurum=h["kurum"],
                                          kurum_ad=kurum_adlari[h["kurum"]]["ad"],
                                          miktar=olcekli(h["miktar_e8"], vt.MIKTAR_ONDALIK) or "0",
                                          deger_tl=tl(h["deger_kurus"]), maliyet=_maliyet(h["maliyet"]),
                                          agirlik_yuzde=_pay(h["deger_kurus"], genel),
                                          sifir_bakiye=_sifir_bakiye([h])) for h in vh],
                ))
            a_degeri = _toplam(h["deger_kurus"] for h in ayak_hesaplari)
            ayaklar.append(AyakGrubu(ayak=ayak, ad=ayak_adlari[ayak]["ad"] if ayak else "Ayaksız",
                                     deger_tl=tl(a_degeri), agirlik_yuzde=_pay(a_degeri, genel),
                                     sifir_bakiye=_sifir_bakiye(ayak_hesaplari), varliklar=varliklar))
        kovalar.append(KovaGrubu(kod=kod, ad=durum.KOVA_ADLARI[kod], deger_tl=tl(kova_degeri),
                                 agirlik_yuzde=_pay(kova_degeri, genel), sifir_bakiye=_sifir_bakiye(hesaplar),
                                 ayaklar=ayaklar))
    return Varliklar(tarih=gun.isoformat(), bos=islem_yok_mu(baglanti), etiket=DEGER_ETIKETI,
                     agirlik_aciklama="Ağırlık: her satırda toplam varlık içindeki pay.",
                     toplam_tl=tl(genel), kovalar=kovalar)


LOGO_TURLERI = {".svg": "image/svg+xml", ".png": "image/png"}
# Doğrudan açılan SVG'de betik ve gezinme kapalı (yalnızca <img> içinde gösterim için)
LOGO_CSP = CSP + "; sandbox"


def logo_yollari(klasor):
    """Yerel logo klasöründeki kod -> dosya. Yalnızca LOGO_ADI'na uyan, klasörün doğrudan içindeki normal dosyalar
    (alt klasör ve sembolik bağ yok); aynı kodun hem .svg hem .png'si varsa .svg. Klasör yoksa ya da None ise boş."""
    if klasor is None or not klasor.is_dir():
        return {}
    dosyalar = {}
    for yol in sorted(klasor.iterdir(), key=lambda y: (y.suffix != ".svg", y.name)):
        eslesme = LOGO_ADI.match(yol.name)
        if eslesme and not yol.is_symlink() and yol.is_file() and eslesme.group(1) not in dosyalar:
            dosyalar[eslesme.group(1)] = yol
    return dosyalar


def logo_dosyalari(klasor):
    """Kod -> yerel adres (/yerel-logolar/<dosya adı>). Dosya yolu yanıta yazılmaz."""
    return {kod: f"/yerel-logolar/{yol.name}" for kod, yol in logo_yollari(klasor).items()}


def saglik_hesapla(ayar):
    tufe_serisi, _ = _tufe(ayar)
    son_ay = None
    if tufe_serisi is not None:
        yayinda = tufe.yayimlanmis(tufe_serisi, ayar.bugun())
        son_ay = str(yayinda.index[-1]) if len(yayinda) else None
    ortak = {"uygulama": "Piyasa Tarayıcı dashboard", "surum": SURUM, "demo": ayar.demo, "tufe_son_ay": son_ay}
    try:
        with okuma_baglantisi(ayar) as baglanti:
            salt = baglanti.execute("PRAGMA query_only").fetchone()[0] == 1
            return Saglik(**ortak, veritabani="hazir", salt_okuma=salt, sema_surumu=vt.surum_oku(baglanti),
                          hata=None)
    except VeriHatasi as hata:
        return Saglik(**ortak, veritabani=hata.kod, salt_okuma=None, sema_surumu=None, hata=str(hata))


# ---------------------------------------------------------------------------
# Uygulama
# ---------------------------------------------------------------------------


def uygulama_olustur(ayar):
    """FastAPI uygulamasını kurar. Yalnızca GET uçları; güvenlik katmanları burada eklenir."""
    app = FastAPI(title="Piyasa Tarayıcı dashboard", version=SURUM, docs_url=None, redoc_url=None,
                  openapi_url=None, telemetry=TELEMETRI_KAPALI)

    @app.exception_handler(VeriHatasi)
    async def _veri_hatasi(_istek, hata):
        return JSONResponse(status_code=503, content={"detail": str(hata)})

    @app.get("/api/saglik", response_model=Saglik)
    def saglik():
        return saglik_hesapla(ayar)

    @app.get("/api/genel-bakis", response_model=GenelBakis)
    def genel_bakis(donem: Literal["ay", "ceyrek", "yil"] = Query("ay")):
        with okuma_baglantisi(ayar) as baglanti:
            return genel_bakis_hesapla(baglanti, ayar, donem)

    @app.get("/api/aylik-seri", response_model=AylikSeri)
    def aylik_seri():
        with okuma_baglantisi(ayar) as baglanti:
            return aylik_seri_hesapla(baglanti, ayar)

    @app.get("/api/varliklar", response_model=Varliklar)
    def varliklar(tarih: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")):
        if tarih is not None:
            try:
                gun = date.fromisoformat(tarih)
            except ValueError:
                raise HTTPException(status_code=422, detail="Tarih geçersiz.") from None
            if gun > ayar.bugun():
                raise HTTPException(status_code=422, detail="Gelecek tarih için değerleme yapılmaz.")
        with okuma_baglantisi(ayar) as baglanti:
            return varliklar_hesapla(baglanti, ayar, tarih)

    @app.get("/api/kurallar", response_model=Kurallar)
    def kurallar():
        ay, gun = config.DENGELEME_AY_GUN
        return Kurallar(dengeleme_ay=ay, dengeleme_gun=gun,
                        reel_dusus_esigi_yuzde=config.GOZDEN_GECIRME_REEL_DUSUS_YUZDE,
                        fiyat_eski_gun=config.DASHBOARD_FIYAT_ESKI_GUN, tufe_yayin_gunu=config.TUFE_YAYIN_GUNU,
                        tufe_kurali=tufe.KURAL_ETIKETI, deger_etiketi=DEGER_ETIKETI,
                        degisim_yontemi=YONTEM_NOTU, metinler=KURAL_METINLERI,
                        tavsiye_degil=durum.TAVSIYE_DEGIL)

    logo_klasoru = Path(ayar.logo_klasoru) if ayar.logo_klasoru and not ayar.demo else None

    @app.get("/api/logolar", response_model=Logolar)
    def logolar():
        return Logolar(dosyalar=logo_dosyalari(logo_klasoru))

    @app.get("/yerel-logolar/{ad}", include_in_schema=False)
    def yerel_logo(ad: str):
        # Yalnızca /api/logolar'ın listelediği dosyalar (klasör her istekte yeniden okunur; sonradan eklenen
        # logo yeniden başlatmadan görünür). Demoda logo_klasoru None: her zaman 404.
        for yol in logo_yollari(logo_klasoru).values():
            if yol.name == ad:
                return FileResponse(yol, media_type=LOGO_TURLERI[yol.suffix])
        raise HTTPException(status_code=404, detail="Logo yok.")

    arayuz = Path(ayar.arayuz_klasoru) if ayar.arayuz_klasoru else None
    if arayuz is not None and (arayuz / "index.html").is_file():
        app.mount("/", StaticFiles(directory=arayuz, html=True), name="arayuz")
    else:
        @app.get("/", include_in_schema=False)
        def arayuz_yok():
            return PlainTextResponse("Arayüz derlenmemiş. Derlemek için: cd arayuz; npm ci; npm run build")

    @app.middleware("http")
    async def guvenlik(istek: Request, sonraki):
        # Yalnızca GET ve HEAD; kayıt komut satırında kalır
        if istek.method not in IZINLI_YONTEMLER:
            yanit = PlainTextResponse("Yalnızca GET kabul edilir.", status_code=405,
                                      headers={"Allow": ", ".join(IZINLI_YONTEMLER)})
        else:
            yanit = await sonraki(istek)
        for ad, deger in GUVENLIK_BASLIKLARI.items():
            yanit.headers[ad] = deger
        if istek.url.path.startswith("/api/"):
            yanit.headers["Cache-Control"] = "no-store"
        if istek.url.path.startswith("/yerel-logolar/"):
            yanit.headers["Content-Security-Policy"] = LOGO_CSP
        return yanit

    if ayar.gelistirme:
        app.add_middleware(CORSMiddleware, allow_origins=VITE_ADRESLERI, allow_methods=["GET"],
                           allow_credentials=False)
    # En dışta: Host başlığı yalnızca 127.0.0.1 / localhost (port farkı önemsiz)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=IZINLI_HOSTLAR)
    return app
