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
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Callable, Literal, NamedTuple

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
DONEMLER = ("ay", "ceyrek", "yil", "acilis")
DONEM_ADLARI = {"ay": "bu ay", "ceyrek": "bu çeyrek", "yil": "bu yıl", "acilis": "açılıştan beri"}
DONEM_BASLIKLARI = {"ay": "Bu ay", "ceyrek": "Bu çeyrek", "yil": "Bu yıl", "acilis": "Açılıştan bu yana"}
# Dönem seçicinin düğme adları (ekranda bu sırayla)
DONEM_SECIM_ADLARI = {"ay": "Ay", "ceyrek": "Çeyrek", "yil": "Yıl", "acilis": "Açılıştan beri"}
YENI_FIYAT_YOK_SONU = "fiyat değişimi ilk fiyat güncellemesinden sonra görünür."
EN_EKSIK_ETIKETI = "en eksik ayak · kural 1: yeni para buraya"
# Doluluk oranı eşit birden çok ayak: yeni para su doldurmada bunlara hedef ağırlıklarıyla bölünür. Etiket grupta
# bir kez yazılır, başında ayak adları: "S&P 500, BIST 100, TL mevduat eşit en eksik · kural 1: ..."
EN_EKSIK_ESIT_SONU = "eşit en eksik · kural 1: yeni para bunlara bölünür"
# Ekranlardaki kova sırası (para planı sırası). portfoy_durum.KOVA_SIRASI komut satırı raporu için değişmez.
EKRAN_KOVA_SIRASI = ("STRATEJI", "ACIL", "DAGITILMAMIS", "PLAN_DISI")
YONTEM_KISA = "Yeni para hariç, yaklaşık."
# Kişisel kurum/varlık simgeleri (git dışı). Dosya adı kod + .svg/.png; başka ad yok sayılır.
LOGO_KLASORU = KOK / "arayuz" / "public" / "yerel-logolar"
LOGO_ADI = re.compile(r"^([A-Za-z0-9_-]{1,64})\.(svg|png)$")
YONTEM_NOTU = ("Yeni para hariç, yaklaşık: dönemdeki dış nakit akışları dönem sonunda sayılır. Dış akış: yeni para "
               "(yatırma − çekme) ve açılış bakiyesi (açılış günündeki fiyatla değeri; o gün ya da öncesinde fiyat "
               f"yoksa sonraki {config.ACILIS_YAKLASIK_FIYAT_GUN} gün içindeki ilk fiyatla, \"yaklaşık\" etiketiyle). "
               "Açılış bakiyesi yeni para değildir, getiri de sayılmaz. Dönem başında değer yoksa değişim açılıştan "
               "bu yana hesaplanır. Kesin getiri (XIRR) Performans bölümünde olacak.")
# TÜFE dosyasının son ayı bugünün ayından bu kadar aydan fazla gerideyse Veri durumu'nda not çıkar. Yayın gecikmesi
# yüzünden son ay normalde 1 (ayın 5'inden önce 2) ay geridedir; 3 ay geride olmak her zaman güncellenmemek demektir.
TUFE_ESKI_AY = 2
TUFE_GUNCELLE_KOMUTU = "python evds_cek.py tufe"
# Ayar adı (NAKIT_TAMPONU_TL) yalnızca README'de; ekranda okunur cümle
TAMPON_TANIMSIZ = "Tampon tanımlı değil; yerel ayarlardan (nakit tamponu) tanımlanır. Fazla nakit hesaplanmıyor."
VADE_ACIKLAMASI = "Beklenen kâr payı yalnızca bilgidir; değere ve toplamlara katılmaz."
DENGELEME_GUNU_METNI = f"{config.DENGELEME_AY_GUN[1]:02d}.{config.DENGELEME_AY_GUN[0]:02d}"
# Sıra önemli: ekranda numaralı liste; "kural 1" (en eksik ayak etiketi) ilk maddedir
KURAL_METINLERI = [
    "Her ayın yeni parası strateji portföyünde en eksik ayağa gider (hesap, tavsiye değil).",
    f"Sapma bandı yok; dengeleme yılda bir, {DENGELEME_GUNU_METNI}'de yapılır.",
    "Para sırası: vadesiz hesapta bir aylık gider tamponu kalır; fazlası acil durum kovasına (hedef dolana "
    "kadar); acil durum dolunca strateji portföyüne.",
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


# Düzyazı tarihi tek yardımcıda (tufe.py): uzun tarih, Türkçe ek; tablo ve listelerde sayısal tarih.
uzun_tarih = tufe.uzun_tarih
duz_tarih = tufe.duz_tarih
tarih_ekli = tufe.tarih_ekli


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
    # Reel seçiliyken üst çubuktaki not, ör. "Ekim 2026 TL'siyle"; yayımlanmış TÜFE yoksa None
    reel_olcu_notu: str | None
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
    # Manşette tek vurgulanan parça (metnin içinde geçer, ör. "31 gün"); yoksa None
    vurgu: str | None
    aciklama: str | None
    digerleri: list[str]


class ReelDegisim(BaseModel):
    yuzde: str | None
    # True: dönemin bir ucunun TÜFE'si henüz yayımlanmadı; reel rakam YOK (notu ne zaman geleceğini söyler)
    gecici: bool
    notu: str | None


class SelaleAdimi(BaseModel):
    """Ölçekli şelalenin bir satırı. Konum ve genişlik ölçeğin yüzdesidir (0..100); arayüz hesap yapmaz."""

    tur: Literal["baslangic", "yeni_para", "acilis", "fiyat", "bitis"]
    etiket: str
    # Başlangıç ve bitiş: değer; adımlar: işaretli tutar ("-1250.00")
    deger_tl: str
    isaret: Literal["arti", "eksi", "yok"]
    bas_yuzde: str
    genislik_yuzde: str
    # Önceki ara toplamın ölçekteki yeri (adımı bir öncekine bağlayan ince çizgi); başlangıçta None
    onceki_uc_yuzde: str | None
    # Ara adımın toplam değişim (bitiş − başlangıç) içindeki payı; yalnızca birden çok ara adım varsa ve hepsi toplam
    # değişimle aynı yöndeyse (yoksa pay %100'ü aşar ya da eksi olur, yanıltır); uçlarda None
    degisim_payi_yuzde: str | None


class DonemDegisimi(BaseModel):
    donem: Literal["ay", "ceyrek", "yil", "acilis"]
    donem_adi: str
    # Ekrandaki dönem satırı, ör. "Bu ay (31.10.2026 sonrası)" ya da "Ekim 2026"
    baslik: str
    baslangic_tarihi: str
    bitis_tarihi: str
    onceki_deger_tl: str | None
    son_deger_tl: str | None
    degisim_tl: str | None
    # Dış akış = yeni para + açılış bakiyesi. Açılış bakiyesi yeni para sayılmaz; değeri bilinmiyorsa None.
    net_dis_akis_tl: str | None
    yeni_para_tl: str | None
    acilis_tl: str | None
    piyasa_etkisi_tl: str | None
    nominal_yuzde: str | None
    # nominal_yuzde yoksa nedeni (ör. dönem başında değer yok); reel notundan ayrı
    nominal_notu: str | None
    # True: dönem başında değer yoktu; değişim açılış gününden (ilk kayıt) bu yana. Nedeni kapsam_notu'nda.
    acilistan: bool
    kapsam_notu: str | None
    # Açılış değeri açılıştan sonraki bir günün fiyatıyla bulunduysa etiket (config.ACILIS_YAKLASIK_FIYAT_GUN),
    # ör. "yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla"; yoksa None
    yaklasik_notu: str | None
    reel: ReelDegisim
    yontem: str
    yontem_kisa: str
    # Tek satır bağlam (düzyazı, uzun tarih): "31 Ekim'den bugüne", "15 Kasım açılışından bugüne"
    baglam: str
    # True: dönemde elde tutulan TL dışı varlıkların hiçbirine yeni fiyat girilmedi ve fiyat etkisi tam sıfır;
    # ekranda "%0,00" yerine yeni_fiyat_notu yazar, şelalede fiyat adımı yoktur
    yeni_fiyat_yok: bool
    yeni_fiyat_notu: str | None
    # Nominal TL şelale: başlangıç → yeni para → (açılış bakiyesi) → fiyat değişimi → bitiş; hesaplanamıyorsa None
    selale: list[SelaleAdimi] | None
    # Reel şelale (yalnızca reel dönemde; tutarlar dönem sonu ayının TL'siyle); reel yoksa None
    reel_selale: list[SelaleAdimi] | None


class Toplam(BaseModel):
    # Değeri bilinmeyen hesap varsa None (kısmi toplam tam toplam gibi gösterilmez); eksik listesi doludur
    deger_tl: str | None
    eksik: list[str]
    # eksik listesindeki hesapların okunur adları (ekranda ham kod yazılmaz)
    eksik_adlari: list[str]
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
    eksik_adlari: list[str]
    hedef_tl: str | None
    doluluk_yuzde: str | None
    # Hedefe kalan tutar (hedef doluysa "0.00"); hedef yoksa ya da değer bilinmiyorsa None
    hedefe_kalan_tl: str | None
    # Hedef çubuğunun dolu kısmı (doluluk, %100'de durur); hedef yoksa None
    doluluk_cubuk_yuzde: str | None
    toplam_icindeki_yuzde: str | None


class AyakCubugu(BaseModel):
    """Ayak çubuğunun çizim konumları, ölçeğin yüzdesi (0..100). Arayüz bölme yapmaz.

    dolu: 0'dan min(ağırlık, hedef)'e (ayağın rengi). fazla: hedeften ağırlığa (hedefi aşan kısım, açık ton).
    eksik: ağırlıktan hedefe (çerçeveli boş alan). bant: hedefin ±BANT_PUAN puanı (soluk nötr). Olmayan parça None.
    """

    dolu_genislik: str
    fazla_bas: str | None
    fazla_genislik: str | None
    eksik_bas: str | None
    eksik_genislik: str | None
    hedef_konum: str
    bant_bas: str
    bant_genislik: str


class OlcekIsareti(BaseModel):
    konum_yuzde: str
    # Ölçekteki ağırlık ("25.00"); arayüz "%25" diye yazar
    deger_yuzde: str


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
    # Değeri sıfır: "henüz alınmadı"
    alinmadi: bool
    cubuk: AyakCubugu


class StratejiDurumu(BaseModel):
    tanimli: bool
    kod: str | None
    ad: str | None
    baslangic: str | None
    hesaplandi: bool
    ayaklar: list[AyakAgirligi]
    # Su doldurmada yeni paranın ilk gideceği ayak (portfoy_durum.yeni_para_hesapla); hesaplanamıyorsa None
    en_eksik_ayak: str | None
    # Doluluk oranı en düşük ve eşit olan bütün ayaklar (yeni para bunlara bölünür); tek ayaksa [en_eksik_ayak]
    en_eksik_ayaklar: list[str]
    # Tek ayakta o ayağın satırında; eşit en eksik ayaklarda grubun altında bir kez (ayak adlarıyla)
    en_eksik_etiketi: str | None
    # Ayak çubuklarının ortak ölçeği (0, orta, üst); ağırlık ve hedef %50'nin altındaysa üst %50, değilse %100
    olcek_isaretleri: list[OlcekIsareti]


class Dengeleme(BaseModel):
    tarih: str
    kalan_gun: int


class TazelikSatiri(BaseModel):
    varlik: str
    ad: str
    # Varlık türü (ekranda tür ikonu için)
    tur: str
    fiyat: FiyatBilgisi


class Tazelik(BaseModel):
    esik_gun: int
    eski_sayisi: int
    # Fiyat tarihlerinin en eskisi (fiyatlı varlık yoksa None)
    en_eski_tarih: str | None
    fiyatsiz: list[str]
    fiyatsiz_adlari: list[str]
    satirlar: list[TazelikSatiri]


class Tampon(BaseModel):
    tanimli: bool
    tampon_tl: str | None
    fazla_nakit_tl: str | None
    bilgi: str | None


class SonYedek(BaseModel):
    # Veri durumu satırı: "Son yedek 29.11.2026 14:05, sonrasında değişiklik yok." Dosya adı ve yol yazılmaz.
    metin: str
    # True: hiç yedek yok ya da son yedekten sonra veritabanı değişti
    uyari: bool
    # Son yedeğin zamanı (yerel, "2026-11-29T14:05:00"); yedek yoksa ya da demoda None
    zaman: str | None
    # Son yedekten sonra veritabanı dosyası değişti mi; bilinmiyorsa (yedek yok, demo) None
    degisiklik_var: bool | None


class TufeDurumu(BaseModel):
    son_ay: str | None
    kural: str
    bilgi: str | None
    # TÜFE dosyası güncel değilse sakin not ve güncelleme komutu; güncelse None
    guncel_degil_notu: str | None


class DagilimGrubu(BaseModel):
    """Dağılım şeridinin altındaki ayrım: strateji portföyü ve strateji dışı (diğer kovaların toplamı)."""

    kod: Literal["strateji", "diger"]
    ad: str
    yuzde: str


class DonemSecenegi(BaseModel):
    donem: Literal["ay", "ceyrek", "yil", "acilis"]
    ad: str
    # False: dönem başında değer yoktu (ya da işlem yok); neden ipucunda yazar
    etkin: bool
    neden: str | None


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
    # Dönem seçicinin seçenekleri (sırayla) ve istek dönem vermediyse kullanılan dönem
    donemler: list[DonemSecenegi]
    varsayilan_donem: Literal["ay", "ceyrek", "yil", "acilis"]
    # Reel seçiliyken üst çubuktaki not: "Ekim 2026 TL'siyle"; yayımlanmış TÜFE yoksa None
    reel_olcu_notu: str | None
    # Toplam bilinmiyorsa boş
    dagilim_gruplari: list[DagilimGrubu]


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
    # Önceki noktadan bu noktaya kadarki olaylar (okuma satırında): "15 Kasım açılış"
    olaylar: list[str]


class ZamanIsareti(BaseModel):
    """Kısa geçmişte grafik yerine zaman şeridinin bir işareti. Aynı güne düşen işaretler birleşir."""

    turler: list[Literal["acilis", "bugun", "ilk_ay_sonu", "vade", "dengeleme"]]
    tarih: str
    etiket: str
    # Şeritteki konum: açılış 0, dengeleme 100
    konum_yuzde: str


class AylikSeri(BaseModel):
    tarih: str
    reel_aciklama: str
    # Reel değeri olmayan (TÜFE'si beklenen) noktaların notu, ör. "Ekim TÜFE'si 05.11'de; Kasım TÜFE'si 05.12'de"
    reel_bekleyen_notu: str | None
    ay_sonu_sayisi: int
    # Yatırılan para çizgisinde değeri olmayan nokta varsa nedeni (açılış kaydının o güne ait fiyatı yok)
    yatirilan_notu: str | None
    # Yatırılan para çizgisindeki açılış değeri yaklaşıksa etiket (DonemDegisimi.yaklasik_notu ile aynı biçim)
    yaklasik_notu: str | None
    # Grafik çizilemiyorsa (değeri olan iki nokta yok) yerine gösterilecek tek cümle; çizilebiliyorsa None
    grafik_notu: str | None
    reel_grafik_notu: str | None
    # Ay sonu noktası yokken (ilk ay) zaman şeridi; grafik çizilebiliyorsa ya da işlem yoksa None
    zaman_seridi: list[ZamanIsareti] | None
    noktalar: list[AylikNokta]


class Maliyet(BaseModel):
    # "bilinen": bütün miktarın maliyeti biliniyor; "kismen": bir kısmı bilinmiyor (bilinmeyen_miktar dolu);
    # "bilinmiyor": hiçbir kısmının maliyeti bilinmiyor (bilinen_tl None; ekranda "₺0,00" yazılmaz)
    durum: Literal["bilinen", "kismen", "bilinmiyor"]
    bilinen_tl: str | None
    bilinmeyen_miktar: str | None


class VadeBilgisi(BaseModel):
    baslangic: str
    bitis: str
    kalan_gun: int
    anapara_tl: str
    # Yalnızca bilgi (oran girildiyse anapara × oran × gün / 365); değere ve toplamlara katılmaz
    beklenen_kar_payi_tl: str | None


class HesapSatiri(BaseModel):
    kod: str
    tur: str
    kurum: str
    kurum_ad: str
    # Ekranda hesap kodu yerine: kurum adı + hesap türü (okunur_hesap_adlari)
    okunur_ad: str
    # Hesap türünün Türkçe adı ("fon hesabı"); varlık satırında "kurum · tür" yazımı için
    tur_adi: str
    miktar: str
    deger_tl: str | None
    maliyet: Maliyet | None
    agirlik_yuzde: str | None
    # Bakiye (miktar) sıfır: Varlıklar ekranında satır gösterilmez; değer ve toplamlar değişmez (sıfır)
    sifir_bakiye: bool
    # Bu hesapta değerleme gününde açık vadeler (katılma hesabı); yoksa boş
    vadeler: list[VadeBilgisi]


class MaliyetFarki(BaseModel):
    """Varlıklar ekranındaki "maliyet → bugün" çubuğu (tasarım turu 4, V-C). Yalnızca maliyeti tamamen bilinen ve
    değeri bilinen TL dışı varlıkta dolu."""

    maliyet_tl: str
    # Bugünkü değer eksi FIFO maliyet; yüzde maliyete göre (maliyet sıfırsa None)
    fark_tl: str
    fark_yuzde: str | None
    # Ortak ölçekte konumlar (0–100): ölçek, ekranda görünen çubuklu satırlardaki en büyük maliyet ya da değer
    maliyet_konum_yuzde: str
    deger_konum_yuzde: str
    # Çizim parçaları (arayüz hesap yapmaz): dolu kısım 0'dan maliyet ile değerin küçüğüne; ara kısım ikisinin
    # arası (kârda açık ton, zararda taralı geri adım); yön "esit" ise ara kısım yok
    yon: Literal["kar", "zarar", "esit"]
    dolu_genislik_yuzde: str
    ara_bas_yuzde: str
    ara_genislik_yuzde: str


class MaliyetOzeti(BaseModel):
    """Sayfa başındaki "Toplam maliyet → bugün" satırı: yalnızca çubuklu (maliyeti tamamen bilinen) kalemler."""

    maliyet_tl: str
    bugun_tl: str
    fark_tl: str
    fark_yuzde: str | None
    kalem_sayisi: int
    # Bu kalemlerin toplam varlık içindeki payı; toplam bilinmiyorsa None
    kapsam_yuzde: str | None
    # Kapsamı anlatan tek cümle (ekranda görünür)
    kapsam_notu: str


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
    # "Maliyet → bugün" çubuğu; çizilemiyorsa None ve nedeni maliyet_farki_notu'nda (sıfır bakiyede ikisi de None)
    maliyete_gore: MaliyetFarki | None
    maliyet_farki_notu: str | None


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
    vade_aciklama: str
    toplam_tl: str | None
    # Maliyeti bilinen kalem yoksa None; o zaman TL dışı kalem varsa nedeni maliyet_ozeti_notu'nda
    maliyet_ozeti: MaliyetOzeti | None
    maliyet_ozeti_notu: str | None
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


@dataclass(frozen=True)
class DisAkis:
    """(baslangic, bitis] aralığındaki dış akış, kuruş. Bilinmeyen kısım varsa ilgili alan None.

    yeni_para: YATIRMA (+) ve CEKME (−). acilis: ACILIS bacaklarının açılış değeri (+; açılış_fiyati kuralı).
    Açılış bakiyesi yeni para değildir ama getiri de değildir; değişimden ikisi birlikte düşülür (plan §4b'deki
    XIRR tanımıyla aynı: ACILIS açılış tarihindeki piyasa değeriyle katkı).
    """

    yeni_para: int
    acilis: int | None
    # Değeri bilinmeyen açılış bacakları: [(varlık adı, açılış tarihi)]
    fiyatsiz: tuple = ()
    # Açılış değeri sonraki günün fiyatıyla (yaklaşık) bulunan bacaklar: [(varlık adı, fiyat tarihi)]
    yaklasik: tuple = ()

    @property
    def toplam(self):
        return None if self.acilis is None else self.yeni_para + self.acilis


class Akis(NamedTuple):
    """Bir dış akış bacağı. kurus None: açılış değeri bilinmiyor. yaklasik_tarih: açılış değeri bu tarihli
    (açılıştan sonraki) fiyatla bulundu; yoksa None."""

    tarih: str
    kurus: int | None
    tur: str
    varlik: str
    varlik_ad: str
    yaklasik_tarih: str | None


def dis_akis_ayrintisi(baglanti, baslangic, bitis):
    """(baslangic, bitis] aralığındaki dış akış, yeni para ve açılış bakiyesi ayrı (DisAkis).

    Hesaplar arası AKTARIM, ALIS, SATIS, KAR_PAYI ve MASRAF dış akış değildir. İptal edilen işlemler dışarıda kalır.
    """
    akislar = dis_akislar(baglanti, baslangic, bitis)
    acilis = [a.kurus for a in akislar if a.tur == "ACILIS"]
    return DisAkis(yeni_para=sum(a.kurus for a in akislar if a.tur != "ACILIS"),
                   acilis=None if any(k is None for k in acilis) else sum(acilis),
                   fiyatsiz=fiyatsiz_acilislar(akislar), yaklasik=yaklasik_acilislar(akislar))


def fiyatsiz_acilislar(akislar):
    """Açılış değeri bilinmeyen açılış bacakları: ((varlık adı, tarih), ...), tekrarsız (ekranda ham kod yok)."""
    return tuple(dict.fromkeys((a.varlik_ad, a.tarih) for a in akislar if a.kurus is None))


def yaklasik_acilislar(akislar):
    """Açılış değeri sonraki günün fiyatıyla bulunan bacaklar: ((varlık adı, fiyat tarihi), ...), tekrarsız."""
    return tuple(dict.fromkeys((a.varlik_ad, a.yaklasik_tarih) for a in akislar if a.yaklasik_tarih is not None))


def fiyatsiz_metni(fiyatsiz, bugun):
    """"Örnek coin C (14 Kasım), Gram gümüş (14 Kasım)" biçiminde kısa liste (varlık adlarıyla, düzyazı tarihi)."""
    return ", ".join(f"{v} ({duz_tarih(date.fromisoformat(t), bugun)})" for v, t in fiyatsiz)


def yaklasik_notu(yaklasik, bugun):
    """"yaklaşık: Gram altın açılış değeri 21 Kasım fiyatıyla" (birden çoksa "; " ile); yoksa None."""
    if not yaklasik:
        return None
    parcalar = [f"{ad} açılış değeri {duz_tarih(date.fromisoformat(t), bugun)} fiyatıyla"
                for ad, t in dict.fromkeys(yaklasik)]
    return "yaklaşık: " + "; ".join(parcalar)


def acilis_fiyatsiz_nedeni(tarihler, sinir, hesap_tarihi):
    """Açılış değeri bulunamayan açılış günleri (ISO metin ya da date) için kısa neden metni.

    Yaklaşık pencere (açılış + config.ACILIS_YAKLASIK_FIYAT_GUN) hâlâ açıksa fiyat girilince hesaplanacağını
    söyler; dönem sonu (sinir) pencereden önceyse dönem sonuna kadar fiyat olmadığını; değilse pencerede de fiyat
    olmadığını. Birden çok gün için metinler tekrarsız birleşir.
    """
    gun_sayisi = config.ACILIS_YAKLASIK_FIYAT_GUN
    metinler = []
    for t in tarihler:
        tarih = date.fromisoformat(t) if isinstance(t, str) else t
        son = tarih + timedelta(days=gun_sayisi)
        if son > hesap_tarihi and sinir >= hesap_tarihi:
            metin = (f"açılış günü ya da öncesinde fiyat yok; açılıştan sonraki {gun_sayisi} gün içinde (en geç "
                     f"{duz_tarih(son, hesap_tarihi)}) fiyat girilirse yaklaşık hesaplanır")
        elif sinir < son:
            metin = f"açılış günü ya da öncesinde fiyat yok, dönem sonuna ({duz_tarih(sinir, hesap_tarihi)}) kadar da yok"
        else:
            metin = f"açılış günü ya da öncesinde fiyat yok, sonraki {gun_sayisi} gün içinde de yok"
        metinler.append(metin)
    return "; ".join(dict.fromkeys(metinler))


def acilis_fiyati(baglanti, varlik_id, tarih, sinir=None):
    """Açılış değeri için fiyat: (fiyat satırı, yaklaşık mı) ya da None.

    Açılış günü ya da öncesindeki en yeni fiyat (günlük değerlemeyle aynı). O yoksa açılıştan sonraki en fazla
    config.ACILIS_YAKLASIK_FIYAT_GUN takvim günü içindeki ilk fiyat (yaklaşık; ekranda etiketlenir). sinir (ISO
    metin) verilirse yaklaşık fiyat o günden sonra aranmaz: bir dönemin hesabı dönem sonundan sonraki fiyatı
    kullanmaz. Aynı günde kaynak önceliği fiyat_sec'teki gibi. Bu kural yalnızca açılış değeri içindir; günlük
    değerleme geleceğe bakmaz.
    """
    fiyat = durum.fiyat_sec(baglanti, varlik_id, tarih)
    if fiyat is not None:
        return fiyat, False
    son = (date.fromisoformat(tarih) + timedelta(days=config.ACILIS_YAKLASIK_FIYAT_GUN)).isoformat()
    if sinir is not None:
        son = min(son, sinir)
    fiyat = baglanti.execute(
        "SELECT fiyat_e8, tarih, kaynak FROM fiyatlar WHERE varlik_id = ? AND tarih > ? AND tarih <= ? "
        "ORDER BY tarih, " + vt.FIYAT_ONCELIGI_SQL + " LIMIT 1",
        (varlik_id, tarih, son),
    ).fetchone()
    return (fiyat, True) if fiyat is not None else None


def dis_akis_kurus(baglanti, baslangic, bitis):
    """(baslangic, bitis] aralığındaki dış nakit akışlarının toplamı (kuruş); bilinmiyorsa None.

    Dış akış: YATIRMA (+), CEKME (−), ACILIS (açılış değeriyle +; acilis_fiyati).
    """
    return dis_akis_ayrintisi(baglanti, baslangic, bitis).toplam


def dis_akislar(baglanti, baslangic, bitis):
    """(baslangic, bitis] aralığındaki dış akış bacakları (Akis), tarih sırasıyla. Türler DIS_AKIS_TURLERI.

    ACILIS bacağının değeri acilis_fiyati kuralıyla (gerekirse yaklaşık, en geç bitis tarihli fiyatla); bulunamazsa
    kurus None.
    """
    satirlar = baglanti.execute(
        "SELECT i.tarih, i.tur, b.miktar_e8, v.id AS varlik_id, v.kod AS varlik, v.ad AS varlik_ad, "
        "v.tur AS varlik_tur "
        "FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id JOIN hesaplar h ON h.id = b.hesap_id "
        "JOIN varliklar v ON v.id = h.varlik_id "
        "WHERE i.tur IN ('YATIRMA', 'CEKME', 'ACILIS') AND i.tarih > ? AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU
        + " ORDER BY i.tarih, i.id, b.id",
        (baslangic, bitis),
    ).fetchall()
    akislar = []
    for s in satirlar:
        ortak = dict(tarih=s["tarih"], tur=s["tur"], varlik=s["varlik"], varlik_ad=s["varlik_ad"])
        if s["varlik_tur"] == "tl":
            akislar.append(Akis(kurus=vt.tl_miktar_kurus(s["miktar_e8"]), yaklasik_tarih=None, **ortak))
            continue
        if s["tur"] == "ACILIS":
            bulunan = acilis_fiyati(baglanti, s["varlik_id"], s["tarih"], sinir=bitis)
            fiyat, yaklasik = bulunan if bulunan is not None else (None, False)
        else:
            fiyat, yaklasik = durum.fiyat_sec(baglanti, s["varlik_id"], s["tarih"]), False
        deger = None if fiyat is None else vt.deger_kurus(s["miktar_e8"], fiyat["fiyat_e8"])
        akislar.append(Akis(kurus=deger, yaklasik_tarih=fiyat["tarih"] if yaklasik else None, **ortak))
    return akislar


@dataclass(frozen=True)
class AcilisGunuDegeri:
    """Açılış gününün sonundaki toplam değer ("Açılıştan bu yana"nın başlangıcı). deger None: bilinmiyor."""

    deger: int | None
    # Değeri bulunamayan hesap kodları
    eksik: list
    # [(varlık adı, fiyat tarihi)]: açılış değeri sonraki günün fiyatıyla
    yaklasik: list


def acilis_gunu_degeri(baglanti, gun, sinir):
    """Açılış gününün (ilk kaydın) sonundaki toplam değer.

    O günün fiyatıyla bilinmeyen hesap, o gün ACILIS bacağı varsa açılış değeri kuralıyla (acilis_fiyati,
    gerekirse yaklaşık) değerlenir; böylece başlangıç değeri, dış akışta kullanılan açılış değeriyle aynıdır.
    Açılış bacağı olmayan hesapta kural uygulanmaz (eksik kalır). sinir: dönem sonu (date); yaklaşık fiyat ondan
    sonra aranmaz.
    """
    d = durum.durum_hesapla(baglanti, gun.isoformat())
    if not d["genel_eksik"]:
        return AcilisGunuDegeri(deger=d["genel_toplam_kurus"], eksik=[], yaklasik=[])
    acilis_hesaplari = {
        r["kod"]: r for r in baglanti.execute(
            "SELECT DISTINCT h.kod, v.id AS varlik_id, v.ad AS varlik_ad FROM islem_bacaklari b "
            "JOIN islemler i ON i.id = b.islem_id JOIN hesaplar h ON h.id = b.hesap_id "
            "JOIN varliklar v ON v.id = h.varlik_id WHERE i.tur = 'ACILIS' AND i.tarih = ? AND " + ETKIN_ISLEM_KOSULU,
            (gun.isoformat(),),
        )
    }
    toplam, eksik, yaklasik = d["genel_toplam_kurus"], [], []
    for h in d["hesaplar"]:
        if h["deger_kurus"] is not None:
            continue
        hesap = acilis_hesaplari.get(h["kod"])
        bulunan = None if hesap is None else acilis_fiyati(baglanti, hesap["varlik_id"], gun.isoformat(),
                                                           sinir=sinir.isoformat())
        if bulunan is None:
            eksik.append(h["kod"])
            continue
        fiyat, _ = bulunan
        toplam += vt.deger_kurus(h["miktar_e8"], fiyat["fiyat_e8"])
        yaklasik.append((hesap["varlik_ad"], fiyat["tarih"]))
    return AcilisGunuDegeri(deger=None if eksik else toplam, eksik=eksik, yaklasik=list(dict.fromkeys(yaklasik)))


@dataclass
class MesajGirdisi:
    """Ana mesajın dayandığı durum. ana_mesaj_uret saf fonksiyondur; test edilir.

    Hesap ve varlık adları okunur addır (okunur_hesap_adlari, varlık adı); ham kod mesaja girmez.
    """

    bugun: date
    eksik_hesaplar: list  # okunur hesap adları
    eski_fiyatlar: list  # [(varlık adı, fiyat tarihi)]
    vadeler: list  # [(okunur hesap adı, bitiş, kalan gün)]
    dagitilmamis_kurus: int | None  # değeri bilinmiyorsa None: nakit kuralı çalışmaz
    tampon_kurus: int | None
    acil_deger_kurus: int | None  # değeri bilinmiyorsa None: acil adımı hesaplanmaz
    acil_hedef_kurus: int | None
    en_eksik_ayak: str | None
    # Yalnızca hiç yedek yoksa ya da son yedekten sonra veritabanı değiştiyse dolu (yedek_bilgisi)
    yedek_uyarisi: str | None


def ana_mesaj_uret(g):
    """Öncelik sırasıyla ana mesajı ve diğer mesajları üretir.

    Sıra: (1) değeri bilinmeyen hesap, (2) eski fiyat, (3) dolmuş ya da yaklaşan vade, (4) tamponu aşan
    dağıtılmamış nakit (para sırası: tampon → acil durum hedefi → strateji, en eksik ayak), (5) yedek: hiç yedek
    yok ya da son yedekten sonra değişiklik var, (6) Aralık ise dengeleme ayı. Hiçbiri yoksa "Bu ay yapacak bir
    şey yok". Yedek mesajı yalnızca ana mesaj olabilir (1–4 yoksa); diğer mesajlar listesine girmez, çünkü yedek
    durumu Veri durumu'nda her zaman yazar (tekrar olmasın).
    """
    dengeleme = dengeleme_tarihi(g.bugun)
    kalan = (dengeleme - g.bugun).days
    mesajlar = []  # (tür, metin, açıklama, yalnızca ana mesaj olabilir mi[, vurgu])
    if g.eksik_hesaplar:
        mesajlar.append(("hata", "Değeri bilinmeyen hesap var (fiyat yok): " + ", ".join(g.eksik_hesaplar) + ".",
                         None, False))
    if g.eski_fiyatlar:
        ayrinti = ", ".join(f"{v} ({duz_tarih(date.fromisoformat(t), g.bugun)})" for v, t in g.eski_fiyatlar)
        mesajlar.append(("uyari", f"{config.DASHBOARD_FIYAT_ESKI_GUN} günden eski fiyat: {ayrinti}.", None, False))
    for hesap, bitis, kalan_gun in g.vadeler:
        bitis_gunu = date.fromisoformat(bitis)
        if kalan_gun < 0:
            mesajlar.append(("uyari", f"{hesap}: vade {tarih_ekli(bitis_gunu, 'de', g.bugun)} doldu ama kapatılmamış.",
                             None, False))
        elif kalan_gun <= durum.YAKLASAN_VADE_GUN:
            mesajlar.append(("uyari", f"{hesap}: vade {kalan_gun} gün sonra ({duz_tarih(bitis_gunu, g.bugun)}) doluyor.",
                             None, False))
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
        mesajlar.append(("uyari", metin, durum.TAVSIYE_DEGIL, False))
    if g.yedek_uyarisi:
        mesajlar.append(("uyari", g.yedek_uyarisi, None, True))
    if g.bugun.month == config.DENGELEME_AY_GUN[0]:
        mesajlar.append(("bilgi", f"Dengeleme ayı: yıllık dengeleme {tarih_ekli(dengeleme, 'de', g.bugun)}, {kalan} gün kaldı.",
                         None, False, f"{kalan} gün"))
    if not mesajlar:
        mesajlar.append(("bilgi", f"Bu ay yapacak bir şey yok, dengelemeye {kalan} gün kaldı.", None, False,
                         f"{kalan} gün"))
    tur, metin, aciklama = mesajlar[0][:3]
    # Manşette tek vurgu (amber metin): yalnızca bilgi mesajlarında kalan gün
    vurgu = mesajlar[0][4] if len(mesajlar[0]) > 4 else None
    return AnaMesaj(tur=tur, metin=metin, vurgu=vurgu, aciklama=aciklama,
                    digerleri=[m[1] for m in mesajlar[1:] if not m[3]])


# Hesap türlerinin ana mesajdaki adı (kurum adından sonra): "Örnek Banka katılma hesabı"
HESAP_TURU_ADLARI = {"vadesiz": "vadesiz hesap", "katilma": "katılma hesabı", "altin_hesabi": "altın hesabı",
                     "fon": "fon hesabı", "kripto": "kripto hesabı", "diger": "hesap"}


def hesap_turu_adi(tur, varlik_ad):
    """Hesap türünün Türkçe adı. Metal hesabında varlığa göre: "Gram gümüş" -> "gümüş hesabı"."""
    if tur == "altin_hesabi" and varlik_ad.startswith("Gram "):
        return f"{varlik_ad.removeprefix('Gram ')} hesabı"
    return HESAP_TURU_ADLARI.get(tur, "hesap")


def okunur_hesap_adlari(hesaplar, kurum_adlari, varlik_adlari, hesap_turleri):
    """Hesap kodu -> okunur ad: kurum adı + hesap türünün Türkçe adı ("Örnek Banka katılma hesabı").

    Aynı adı taşıyan başka bir bakiyeli hesap varsa ayraç eklenir: TL dışı varlıkta varlık adı, TL hesabında kova
    adı ("... katılma hesabı (Acil durum)"); yine ayırt edilemiyorsa son çare hesap kodu. Bakiyesi sıfır hesaplar
    başka adı uzatmaz. hesaplar: durum_hesapla'nın hesap satırları.
    """
    def taban(h):
        varlik_ad = varlik_adlari[h["varlik"]]["ad"]
        return f"{kurum_adlari[h['kurum']]['ad']} {hesap_turu_adi(hesap_turleri[h['kod']], varlik_ad)}"

    def ek(h):
        return varlik_adlari[h["varlik"]]["ad"] if h["varlik_tur"] != "tl" else durum.KOVA_ADLARI[h["kova"]]

    dolu = [h for h in hesaplar if h["miktar_e8"] != 0]
    adlar = {}
    for h in hesaplar:
        rakipler = [r for r in dolu if r["kod"] != h["kod"] and taban(r) == taban(h)]
        if not rakipler:
            adlar[h["kod"]] = taban(h)
        elif all(ek(r) != ek(h) for r in rakipler):
            adlar[h["kod"]] = f"{taban(h)} ({ek(h)})"
        else:
            adlar[h["kod"]] = f"{taban(h)} ({ek(h)}, {h['kod']})"
    return adlar


@dataclass(frozen=True)
class Adlar:
    """Ekrandaki okunur adlar: hesap kodu -> "Örnek Banka katılma hesabı", varlık kodu -> "Gram altın"."""

    hesap: dict
    varlik: dict

    def hesaplar(self, kodlar):
        return [self.hesap.get(k, k) for k in kodlar]

    def varliklar(self, kodlar):
        return [self.varlik.get(k, k) for k in kodlar]


def okunur_adlar(baglanti, d):
    """d: durum_hesapla sonucu (bütün açık hesaplar). Ham kod ekrana yazılmasın diye tek yerde kurulur."""
    varlik_adlari = _adlar(baglanti, "varliklar")
    hesap = okunur_hesap_adlari(d["hesaplar"], _adlar(baglanti, "kurumlar"), varlik_adlari,
                                {kod: r["tur"] for kod, r in _adlar(baglanti, "hesaplar").items()})
    return Adlar(hesap=hesap, varlik={k: r["ad"] for k, r in varlik_adlari.items()})


# Son yedeğin dosya adındaki zaman saniyeye kesilir ve yedek alınırken okuma bağlantısı kapanınca SQLite WAL'daki
# sayfaları ana dosyaya aktarabilir (değişme zamanı birkaç milisaniye ilerler). Bu pay kadar sonraki değişme
# yedeğin kendisine sayılır; yedekten sonra bu kadar kısa sürede kayıt yapılması pratikte olmaz.
YEDEK_SONRASI_PAY_SN = 2
YEDEK_AL_KOMUTU = "python yedek_al.py"
# Bu uyarıda komut yok: kova kodu içeren komut ekrana yazılmaz (TASARIM.md "Hesap ve metin kuralı"; yalnızca betik
# adından oluşan komut ipucu, ör. YEDEK_AL_KOMUTU, yazılabilir). Kayıt komut satırında, komut README'de. Komut satırı
# raporunun komutlu uyarısı (portfoy_durum.py) ayrıdır ve değişmez.
ACIL_HEDEFSIZ_UYARISI = ("Acil durum kovasının hedef tutarı girilmemiş; nasıl girileceği README'de "
                         "(İşlem veritabanı → Kurulum ve kullanım).")


def veritabani_degisme_zamani(vt_yolu):
    """Veritabanının son değişme zamanı (yerel datetime): ana dosya ve boş olmayan -wal yan dosyasının en yenisi.

    Yalnızca os.stat; içerik okunmaz. Boş -wal (0 bayt) sayılmaz: okuma bağlantısı açıkken SQLite onu boş olarak
    oluşturur, bu bir değişiklik değildir. -shm okumada da değiştiği için sayılmaz. Dosya okunamazsa None.
    """
    try:
        zamanlar = [os.stat(vt_yolu).st_mtime]
    except OSError:
        return None
    try:
        wal = os.stat(f"{vt_yolu}-wal")
        if wal.st_size > 0:
            zamanlar.append(wal.st_mtime)
    except OSError:
        pass
    return datetime.fromtimestamp(max(zamanlar))


def yedek_bilgisi(vt_yolu, klasorler):
    """Veri durumu'ndaki yedek satırı (SonYedek) ve ana mesaja girebilecek kısa uyarı (ya da None).

    Uyarı yalnızca hiç yedek yoksa ya da son yedekten sonra veritabanı değiştiyse. Gün eşiği yoktur: ayda bir
    yedek alan aylık rutinde 7 günlük eşik her zaman uyarı üretirdi. portfoy_durum.py'nin 7 gün uyarısı
    (komut satırı) değişmez.
    """
    son = yo.son_yedek(list(klasorler))
    if son is None:
        return (SonYedek(metin=f"Hiç şifreli yedek bulunamadı; '{YEDEK_AL_KOMUTU}' ile yedek alın.", uyari=True,
                         zaman=None, degisiklik_var=None),
                f"Hiç şifreli yedek yok; '{YEDEK_AL_KOMUTU}' ile yedek alın.")
    _, zaman = son
    bas = f"Son yedek {zaman:%d.%m.%Y %H:%M}"
    degisme = veritabani_degisme_zamani(vt_yolu)
    if degisme is None:
        return SonYedek(metin=f"{bas}.", uyari=False, zaman=zaman.isoformat(), degisiklik_var=None), None
    if degisme > zaman + timedelta(seconds=YEDEK_SONRASI_PAY_SN):
        return (SonYedek(metin=f"{bas}; sonrasında veritabanında değişiklik var. '{YEDEK_AL_KOMUTU}' ile yedek alın.",
                         uyari=True, zaman=zaman.isoformat(), degisiklik_var=True),
                f"Son yedekten sonra veritabanında değişiklik var; '{YEDEK_AL_KOMUTU}' ile yedek alın.")
    return (SonYedek(metin=f"{bas}, sonrasında değişiklik yok.", uyari=False, zaman=zaman.isoformat(),
                     degisiklik_var=False), None)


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
        satirlar.append(TazelikSatiri(varlik=h["varlik"], ad=varlik_adlari[h["varlik"]]["ad"], tur=h["varlik_tur"],
                                      fiyat=fiyat_bilgisi(h["fiyat"], h["varlik_tur"], bugun)))
    return satirlar, fiyatsiz


def en_eksik_ayak(d):
    """Su doldurmada yeni paranın önce gideceği ayak: doluluk oranı (değer / hedef ağırlık) en düşük ayak; eşitlikte
    ayak kodunun alfabetik sırasıyla ilki (en_eksik_ayaklar'ın ilki; iki alan hiçbir zaman çelişmez). 1 kuruşluk
    su doldurma yuvarlama yüzünden başka ayağa gidebildiği için ölçüt doğrudan orandır. Strateji hesaplanamıyorsa
    (tanımsız, değeri bilinmiyor ya da sıfır) None."""
    ayaklar = en_eksik_ayaklar(d)
    return ayaklar[0] if ayaklar else None


# Ayak çubuğunda hedefin çevresindeki soluk bant (yalnızca görsel ölçü; kural değil: sapma bandı yoktur)
BANT_PUAN = 5


def ayak_olcegi(ayaklar):
    """Ayak çubuklarının üst sınırı (yüzde, Decimal): ağırlık ve hedeflerin hepsi %50 ya da altındaysa 50, değilse
    100 (hedef işareti okunur kalsın)."""
    en_buyuk = max((max(a["agirlik"], a["hedef"]) * 100 for a in ayaklar), default=Decimal(0))
    return Decimal(50) if en_buyuk <= 50 else Decimal(100)


def ayak_cubugu(agirlik, hedef, olcek):
    """Ağırlık ve hedef (yüzde, Decimal) ve ölçek üst sınırından çizim konumları (AyakCubugu)."""
    def k(x):
        return yuzde(min(max(Decimal(x), Decimal(0)), olcek) / olcek)

    a, h = Decimal(agirlik), Decimal(hedef)
    alt, ust = min(a, h), max(a, h)
    bant_bas, bant_son = max(h - BANT_PUAN, Decimal(0)), min(h + BANT_PUAN, olcek)
    return AyakCubugu(
        dolu_genislik=k(alt),
        fazla_bas=k(h) if a > h else None, fazla_genislik=yuzde((min(ust, olcek) - h) / olcek) if a > h else None,
        eksik_bas=k(a) if a < h else None, eksik_genislik=yuzde((min(ust, olcek) - a) / olcek) if a < h else None,
        hedef_konum=k(h), bant_bas=k(bant_bas), bant_genislik=yuzde((bant_son - bant_bas) / olcek),
    )


def en_eksik_ayaklar(d):
    """Doluluk oranı (değer / hedef ağırlık) en düşük olan bütün hedef ayakları, kod sırasıyla. Su doldurma
    (portfoy_durum.yeni_para_dagit) yeni parayı önce bu ayaklara, hedef ağırlıklarıyla böler; eşitlikte hepsi
    işaretlenir. Strateji hesaplanamıyorsa boş."""
    s = d["strateji"]
    if not s["hesaplandi"] or not s["hedefler_bp"]:
        return []
    degerler = {a["ayak"]: a["deger_kurus"] for a in s["ayaklar"]}
    oranlar = {a: Fraction(degerler.get(a, 0), w) for a, w in s["hedefler_bp"].items()}
    en_dusuk = min(oranlar.values())
    return sorted(a for a, oran in oranlar.items() if oran == en_dusuk)


def _strateji(d):
    s = d["strateji"]
    genel = None if d["genel_eksik"] else d["genel_toplam_kurus"]
    olcek = ayak_olcegi(s["ayaklar"])
    ayaklar = [
        AyakAgirligi(
            ayak=a["ayak"], ad=a["ayak_ad"], deger_tl=tl(a["deger_kurus"]), agirlik_yuzde=yuzde(a["agirlik"]),
            toplam_icindeki_yuzde=_pay(a["deger_kurus"], genel),
            hedef_yuzde=yuzde(a["hedef"]), fark_puan=yuzde(a["fark_puan"] / 100), fark_tl=tl(a["fark_kurus"]),
            hedefte=a["hedefte"], alinmadi=a["deger_kurus"] == 0,
            # Konumlar yuvarlanmış yüzdelerden (ekrandaki rakamla aynı)
            cubuk=ayak_cubugu(yuzde(a["agirlik"]), yuzde(a["hedef"]), olcek),
        )
        for a in s["ayaklar"]
    ]
    isaretler = [OlcekIsareti(konum_yuzde=yuzde(Decimal(i) / 2), deger_yuzde=yuzde(olcek * i / 2 / 100))
                 for i in range(3)] if ayaklar else []
    en_eksik = en_eksik_ayak(d)
    esitler = en_eksik_ayaklar(d) if en_eksik else []
    etiket = None if not en_eksik else EN_EKSIK_ETIKETI
    if len(esitler) > 1:
        etiket = f"{', '.join(a.ad for a in ayaklar if a.ayak in esitler)} {EN_EKSIK_ESIT_SONU}"
    return StratejiDurumu(tanimli=s["tanimli"], kod=s["kod"], ad=s["ad"], baslangic=s["baslangic"],
                          hesaplandi=s["hesaplandi"], ayaklar=ayaklar, en_eksik_ayak=en_eksik,
                          en_eksik_ayaklar=esitler or ([en_eksik] if en_eksik else []), en_eksik_etiketi=etiket,
                          olcek_isaretleri=isaretler)


def _kovalar(d, adlar):
    genel = d["genel_toplam_kurus"]
    sonuc = []
    for kod in EKRAN_KOVA_SIRASI:
        k = d["kovalar"][kod]
        doluluk = kalan = cubuk = None
        if k["hedef_kurus"] and not k["eksik"]:
            oran = Decimal(k["deger_kurus"]) / Decimal(k["hedef_kurus"])
            doluluk = yuzde(oran)
            cubuk = yuzde(min(oran, Decimal(1)))
            kalan = max(k["hedef_kurus"] - k["deger_kurus"], 0)
        pay = yuzde(Decimal(k["deger_kurus"]) / Decimal(genel)) if genel > 0 and not d["genel_eksik"] else None
        deger = None if k["eksik"] else k["deger_kurus"]
        sonuc.append(Kova(kod=kod, ad=durum.KOVA_ADLARI[kod], deger_tl=tl(deger), eksik=k["eksik"],
                          eksik_adlari=adlar.hesaplar(k["eksik"]), hedef_tl=tl(k["hedef_kurus"]),
                          doluluk_yuzde=doluluk, hedefe_kalan_tl=tl(kalan), doluluk_cubuk_yuzde=cubuk,
                          toplam_icindeki_yuzde=pay))
    return sonuc


def dagilim_gruplari(d):
    """Strateji portföyünün ve strateji dışının (diğer kovaların) toplam içindeki payı; toplam bilinmiyorsa boş."""
    genel = d["genel_toplam_kurus"]
    if d["genel_eksik"] or genel <= 0:
        return []
    strateji = d["kovalar"][durum.STRATEJI]["deger_kurus"]
    return [DagilimGrubu(kod="strateji", ad="Strateji portföyü", yuzde=yuzde(Decimal(strateji) / Decimal(genel))),
            DagilimGrubu(kod="diger", ad="Strateji dışı", yuzde=yuzde(Decimal(genel - strateji) / Decimal(genel)))]


def reel_olcu_notu(tufe_serisi, bugun):
    """"Ekim 2026 TL'siyle": reel değerlerin verildiği ay (yayımlanmış son TÜFE ayı); yoksa None."""
    if tufe_serisi is None:
        return None
    yayinda = tufe.yayimlanmis(tufe_serisi, bugun)
    if not len(yayinda):
        return None
    ay = yayinda.index[-1]
    return f"{tufe.ay_adi(ay)} {ay.year} TL'siyle"


def reel_donem_basligi(donem, bitis):
    """TÜFE'si yayımlanmış son ay sonuna kadar olan dönemin adı: "Ekim 2026", "2026 4. çeyrek, Ekim sonuna kadar"."""
    ay = tufe.AY_ADLARI[bitis.month - 1]
    if donem == "acilis":
        return f"Açılıştan {ay} {bitis.year} sonuna kadar"
    if donem == "ay":
        return f"{ay} {bitis.year}"
    if donem == "ceyrek":
        ceyrek = (bitis.month - 1) // 3 + 1
        ad = f"{bitis.year} {ceyrek}. çeyrek"
        return ad if bitis.month % 3 == 0 else f"{ad}, {ay} sonuna kadar"
    return str(bitis.year) if bitis.month == 12 else f"{bitis.year}, {ay} sonuna kadar"


def degisim_baglami(bas, bit, bugun, acilistan):
    """Değişim bloğundaki tek satır bağlam: "31 Ekim'den bugüne", "15 Kasım açılışından bugüne",
    "30 Eylül'den 31 Ekim'e"."""
    son = "bugüne" if bit == bugun else tarih_ekli(bit, "e", bugun)
    if acilistan:
        return f"{uzun_tarih(bas, bas.year != bugun.year)} açılışından {son}"
    return f"{tarih_ekli(bas, 'den', bugun)} {son}"


def yeni_fiyat_girilmedi(baglanti, bas, bit, d_bit, acilistan):
    """(bas, bit] içinde elde tutulan TL dışı varlıkların hiçbirine yeni fiyat girilmediyse True.

    Bitiş günündeki değerlemenin kullandığı fiyat dönem başında da geçerliyse (tarihi bas ya da öncesi) yeni fiyat
    yoktur. acilistan: açılış değeri sonraki bir günün fiyatıyla (yaklaşık) bulunduysa o fiyat yeni sayılmaz,
    açılışın kendi fiyatıdır. Elde TL dışı varlık yoksa ya da fiyatı olmayan varlık varsa False.
    """
    tutulan = [h for h in d_bit["hesaplar"] if h["varlik_tur"] != "tl" and h["miktar_e8"] != 0]
    if not tutulan or any(h["fiyat"] is None for h in tutulan):
        return False
    kimlikler = {r["kod"]: r["id"] for r in baglanti.execute("SELECT kod, id FROM varliklar")}
    for h in tutulan:
        sinir = bas.isoformat()
        if acilistan:
            bulunan = acilis_fiyati(baglanti, kimlikler[h["varlik"]], bas.isoformat(), sinir=bit.isoformat())
            if bulunan is not None and bulunan[1]:
                sinir = bulunan[0]["tarih"]
        if h["fiyat"]["tarih"] > sinir:
            return False
    return True


def selale_adimlari(bas_etiketi, bit_etiketi, v0, yeni_para, acilis, piyasa, v1, fiyat_etiketi):
    """Ölçekli şelale: başlangıç → yeni para → açılış bakiyesi → fiyat değişimi → bitiş (kuruş girdiler).

    Sıfır adımlar yazılmaz. Ölçek 0'dan (ya da ara toplamlardan en küçüğünden) en büyük ara toplama kadardır;
    her satırın sol kenarı ve genişliği ölçeğin yüzdesi olarak döner. Bir değer bilinmiyorsa None.
    """
    if v0 is None or v1 is None or acilis is None or piyasa is None:
        return None
    adimlar = [("baslangic", bas_etiketi, v0)]
    for tur, etiket, tutar in (("yeni_para", "Yeni eklenen para", yeni_para),
                               ("acilis", "Açılış bakiyesi (yeni para değil)", acilis),
                               ("fiyat", fiyat_etiketi, piyasa)):
        if tutar:
            adimlar.append((tur, etiket, tutar))
    araliklar, yuruyen = [(0, v0)], v0
    for _, _, tutar in adimlar[1:]:
        araliklar.append((yuruyen, yuruyen + tutar))
        yuruyen += tutar
    adimlar.append(("bitis", bit_etiketi, v1))
    araliklar.append((0, v1))
    alt = min(min(a) for a in araliklar)
    ust = max(max(a) for a in araliklar)
    if ust == alt:
        return None
    olcek = Decimal(ust - alt)
    toplam_degisim = v1 - v0
    ara = [t for _, _, t in adimlar[1:-1]]
    # Tek ara adımda pay her zaman %100'dür (bilgi taşımaz); yazılmaz
    pay_var = len(ara) > 1 and toplam_degisim != 0 and all((t > 0) == (toplam_degisim > 0) for t in ara)
    # Önceki ara toplam: ara adımda aralığın başı, bitişte son ara toplam
    onceki = [None, *[a for a, _ in araliklar[1:-1]], yuruyen]
    return [SelaleAdimi(tur=tur, etiket=etiket, deger_tl=tl(tutar),
                        isaret="yok" if tur in ("baslangic", "bitis") else ("arti" if tutar > 0 else "eksi"),
                        bas_yuzde=yuzde(Decimal(min(a, b) - alt) / olcek),
                        genislik_yuzde=yuzde(Decimal(abs(b - a)) / olcek),
                        onceki_uc_yuzde=None if o is None else yuzde(Decimal(o - alt) / olcek),
                        degisim_payi_yuzde=(yuzde(Decimal(tutar) / Decimal(toplam_degisim))
                                            if pay_var and tur not in ("baslangic", "bitis") else None))
            for (tur, etiket, tutar), (a, b), o in zip(adimlar, araliklar, onceki, strict=True)]


def _degisim(baglanti, donem, bas, bit, d_bit, baslik, tufe_serisi, tufe_sorunu, hesap_tarihi, adlar,
             acilistan=False, kapsam_notu=None, ozel_notu=None):
    """bas sonundan bit'e değişim: nominal (dış akış hariç) ve reel. Reel yalnızca iki ucun TÜFE'si de hesap
    tarihinde yayımlanmışsa; değilse reel rakam yok, gecici=True ve not ne zaman geleceğini söyler.

    acilistan: bas, dönem başı değil ilk kaydın günüdür (dönem başında değer yoktu); başlangıç değeri açılış
    değeri kuralıyla bulunur (acilis_gunu_degeri, gerekirse yaklaşık). ozel_notu verilirse (ilk kayıt bugün)
    yüzde hesaplanmaz ve iki not da bu metindir. Notlarda hesap ve varlık okunur adla yazılır (adlar).
    """
    if acilistan:
        acilis = acilis_gunu_degeri(baglanti, bas, bit)
        onceki_deger, onceki_eksik, yaklasik = acilis.deger, acilis.eksik, list(acilis.yaklasik)
        eksik_nedeni = acilis_fiyatsiz_nedeni([bas], bit, hesap_tarihi)
    else:
        onceki = durum.durum_hesapla(baglanti, bas.isoformat())
        onceki_deger = None if onceki["genel_eksik"] else onceki["genel_toplam_kurus"]
        onceki_eksik, yaklasik = onceki["genel_eksik"], []
        eksik_nedeni = "o gün ya da öncesine ait fiyat yok"
    son_deger = None if d_bit["genel_eksik"] else d_bit["genel_toplam_kurus"]
    akis_ayrinti = dis_akis_ayrintisi(baglanti, bas.isoformat(), bit.isoformat())
    akis = akis_ayrinti.toplam
    yaklasik.extend(akis_ayrinti.yaklasik)
    degisim = piyasa = nominal = reel_yuzde = nominal_notu = reel_selale = None
    reel_gecici, reel_notu = False, None
    yil = bas.year != hesap_tarihi.year or bit.year != hesap_tarihi.year
    bas_etiketi = f"{uzun_tarih(bas, yil)} {'açılış değeri' if acilistan else 'değeri'}"
    bit_etiketi = "Bugün" if bit == hesap_tarihi else f"{uzun_tarih(bit, yil)} değeri"
    if son_deger is not None and onceki_deger is not None:
        degisim = son_deger - onceki_deger
        if akis is not None:
            piyasa = degisim - akis
            if onceki_deger > 0 and ozel_notu is None:
                nominal = yuzde(Decimal(piyasa) / Decimal(onceki_deger))
    if son_deger is None:
        eksik_notu = "Değeri bilinmeyen hesap var; değişim hesaplanamadı."
    elif onceki_deger is None:
        # Bugünkü değer biliniyor; başlangıç gününe ait fiyatı olmayan hesap var (fiyat sonradan girilmiş olabilir)
        eksik_notu = (f"{tarih_ekli(bas, 'de', hesap_tarihi)} değeri bilinmeyen hesap var "
                      f"({', '.join(adlar.hesaplar(onceki_eksik))}; "
                      f"{eksik_nedeni}); değişim hesaplanamadı.")
    elif akis is None:
        nedeni = acilis_fiyatsiz_nedeni([t for _, t in akis_ayrinti.fiyatsiz], bit, hesap_tarihi)
        eksik_notu = (f"Açılış değeri bilinmiyor ({nedeni}): "
                      f"{fiyatsiz_metni(akis_ayrinti.fiyatsiz, hesap_tarihi)}; değişim hesaplanamadı.")
    else:
        eksik_notu = None
    if eksik_notu is not None:
        nominal_notu = eksik_notu
    elif ozel_notu is not None:
        nominal_notu = ozel_notu
    elif not onceki_deger:
        nominal_notu = "Dönem başında değer yok; yüzde hesaplanmaz."
    if eksik_notu is not None:
        reel_notu = eksik_notu
    elif ozel_notu is not None:
        reel_notu = ozel_notu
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
            # Reel şelale, dönem sonu ayının TL'siyle: başlangıç değeri V_bas × TÜFE_son / TÜFE_bas; dış akışlar dönem
            # sonunda sayıldığı için aynı kalır; reel fiyat etkisi kalan fark (yüzdeyle tutarlı: etki / başlangıç)
            bas_reel = int((Decimal(onceki_deger) * Decimal(str(c_son)) / Decimal(str(c_bas)))
                           .quantize(Decimal(1), rounding=ROUND_HALF_UP))
            ay_tl = f"{tufe.AY_ADLARI[bit.month - 1]} TL'siyle"
            reel_selale = selale_adimlari(f"{bas_etiketi}, {ay_tl}", bit_etiketi, bas_reel, akis_ayrinti.yeni_para,
                                          akis_ayrinti.acilis, son_deger - akis - bas_reel, son_deger,
                                          "Fiyat değişiminden, reel (yaklaşık)")
    yeni_fiyat_yok = (piyasa == 0 and ozel_notu is None
                      and yeni_fiyat_girilmedi(baglanti, bas, bit, d_bit, acilistan))
    yeni_fiyat_notu = None
    if yeni_fiyat_yok:
        kapsam = "Açılıştan beri" if acilistan else f"{tarih_ekli(bas, 'den', hesap_tarihi)} beri"
        yeni_fiyat_notu = f"{kapsam} yeni fiyat girilmedi; {YENI_FIYAT_YOK_SONU}"
    selale = None
    if degisim is not None and akis is not None:
        selale = selale_adimlari(bas_etiketi, bit_etiketi, onceki_deger, akis_ayrinti.yeni_para, akis_ayrinti.acilis,
                                 piyasa, son_deger, "Fiyat değişiminden (yaklaşık)")
    return DonemDegisimi(
        donem=donem, donem_adi=DONEM_ADLARI[donem], baslik=baslik, baslangic_tarihi=bas.isoformat(),
        bitis_tarihi=bit.isoformat(), onceki_deger_tl=tl(onceki_deger), son_deger_tl=tl(son_deger),
        degisim_tl=tl(degisim), net_dis_akis_tl=tl(akis), yeni_para_tl=tl(akis_ayrinti.yeni_para),
        acilis_tl=tl(akis_ayrinti.acilis), piyasa_etkisi_tl=tl(piyasa), nominal_yuzde=nominal,
        nominal_notu=nominal_notu, acilistan=acilistan, kapsam_notu=kapsam_notu,
        yaklasik_notu=yaklasik_notu(yaklasik, hesap_tarihi) if degisim is not None else None,
        reel=ReelDegisim(yuzde=reel_yuzde, gecici=reel_gecici, notu=reel_notu), yontem=YONTEM_NOTU,
        yontem_kisa=YONTEM_KISA, baglam=degisim_baglami(bas, bit, hesap_tarihi, acilistan),
        yeni_fiyat_yok=yeni_fiyat_yok, yeni_fiyat_notu=yeni_fiyat_notu, selale=selale, reel_selale=reel_selale,
    )


ILK_KAYIT_BUGUN = "İlk kayıt bugün; değişim yarından itibaren hesaplanır."
AYNI_AY_REEL_NOTU = (" Açılış ve dönem sonu aynı ayda: iki uç da o ayın TÜFE'siyle çevrilir, ay içindeki enflasyon "
                     "sayılmaz; reel değişim nominalle aynı çıkar.")


def ilk_islem_tarihi(baglanti):
    """Etkin (iptal edilmemiş) ilk işlemin günü (date); işlem yoksa None."""
    ilk = baglanti.execute("SELECT MIN(i.tarih) FROM islemler i WHERE " + ETKIN_ISLEM_KOSULU).fetchone()[0]
    return None if ilk is None else date.fromisoformat(ilk)


def _kapsam_notu(bas, bugun):
    return f"Dönem başında ({duz_tarih(bas, bugun)}) değer yoktu."


def _donem_degisimi(baglanti, d, bugun, donem, tufe_serisi, tufe_sorunu, adlar):
    """Bugüne kadarki değişim (içinde bulunulan ayın TÜFE'si yayımlanmadığından reel rakamı yok).

    "acilis" dönemi: açılış gününün (ilk kaydın) sonundan bu yana. Diğer dönemlerde ilk kayıt dönem başından
    sonraysa dönem başında değer yoktur: değişim yine açılıştan bu yana hesaplanır (kapsam notuyla; ekranda bu
    dönemler seçilemez, bkz. donem_secenekleri). Açılış bakiyesi o günün değerinde kaldığı için yeni para ya da
    getiri sayılmaz; sonraki dış akışlar yine düşülür. İlk kayıt bugünse yüzde yoktur.
    """
    ilk = ilk_islem_tarihi(baglanti)
    if donem == "acilis":
        if ilk is not None and ilk < bugun:
            return _degisim(baglanti, donem, ilk, bugun, d, f"Açılıştan bu yana ({ilk:%d.%m.%Y} sonrası)",
                            tufe_serisi, tufe_sorunu, bugun, adlar, acilistan=True)
        return _degisim(baglanti, donem, ilk or bugun, bugun, d, DONEM_BASLIKLARI[donem], tufe_serisi, tufe_sorunu,
                        bugun, adlar, ozel_notu=ILK_KAYIT_BUGUN if ilk is not None else None)
    bas = donem_baslangici(bugun, donem)
    if ilk is not None and ilk > bas:
        if ilk < bugun:
            return _degisim(baglanti, donem, ilk, bugun, d, f"Açılıştan bu yana ({ilk:%d.%m.%Y} sonrası)",
                            tufe_serisi, tufe_sorunu, bugun, adlar, acilistan=True, kapsam_notu=_kapsam_notu(bas, bugun))
        return _degisim(baglanti, donem, bas, bugun, d, f"{DONEM_BASLIKLARI[donem]} ({bas:%d.%m.%Y} sonrası)",
                        tufe_serisi, tufe_sorunu, bugun, adlar, ozel_notu=ILK_KAYIT_BUGUN)
    baslik = f"{DONEM_BASLIKLARI[donem]} ({bas:%d.%m.%Y} sonrası)"
    return _degisim(baglanti, donem, bas, bugun, d, baslik, tufe_serisi, tufe_sorunu, bugun, adlar)


def donem_secenekleri(ilk, bugun):
    """Dönem seçicinin seçenekleri: dönem başında (önceki ay, çeyrek ya da yıl sonu) değer yoksa seçilemez,
    nedeni ipucunda ("31 Ekim'de değer yoktu"). "Açılıştan beri" işlem varsa her zaman seçilebilir."""
    secenekler = []
    for donem in DONEMLER:
        if ilk is None:
            etkin, neden = False, "Henüz işlem yok."
        elif donem == "acilis":
            etkin, neden = True, None
        else:
            bas = donem_baslangici(bugun, donem)
            etkin = ilk <= bas
            neden = None if etkin else f"{tarih_ekli(bas, 'de', bugun)} değer yoktu"
        secenekler.append(DonemSecenegi(donem=donem, ad=DONEM_SECIM_ADLARI[donem], etkin=etkin, neden=neden))
    return secenekler


def varsayilan_donem(secenekler):
    """İstek dönem vermediyse: "Ay" seçilebiliyorsa o, değilse (kısa geçmiş) "Açılıştan beri"."""
    return "ay" if next(s for s in secenekler if s.donem == "ay").etkin else "acilis"


def _reel_donem(baglanti, bugun, donem, tufe_serisi, tufe_sorunu, adlar):
    """TÜFE'si yayımlanmış son ay sonuna kadarki değişim (nominal ve reel birlikte) ve yoksa nedeni.

    Dönem başı, o ay sonuna göre bulunur: ay için önceki ay sonu, çeyrek ve yıl için o çeyreğin ya da yılın
    başı. Örnek (27.11.2026, Ekim TÜFE'si yayımlanmış): ay = 30.09–31.10, yıl = 31.12.2025–31.10.2026.
    İlk kayıt o ay sonundan önce değilse reel dönem yoktur (TÜFE bekleniyor); dönem içindeyse değişim açılıştan.
    "acilis" dönemi her zaman açılıştan o ay sonuna kadardır.
    """
    if tufe_serisi is None:
        return None, tufe_sorunu
    bit = tufe.son_yayimlanan_ay_sonu(tufe_serisi, bugun)
    if bit is None:
        return None, TUFE_YAYIMLANMAMIS
    bas = donem_baslangici(bit, donem)
    ilk = ilk_islem_tarihi(baglanti)
    if ilk is not None and ilk >= bit:
        # Reel dönem için ilk kayıttan sonraki ilk ay sonunun TÜFE'si gerekir: ilk kaydın ayı (ilk kayıt ay sonuysa
        # bir sonraki ay)
        gereken_ay = ilk + timedelta(days=1)
        return None, (f"Reel değişim henüz yok: TÜFE'si yayımlanmış son ay {tufe.ay_adi(pd.Period(bit, 'M'))} "
                      f"{bit.year}, ilk kayıt {duz_tarih(ilk, bugun)}. {tufe.gecici_notu(gereken_ay, bugun)}.")
    d_bit = durum.durum_hesapla(baglanti, bit.isoformat())
    if ilk is not None and (donem == "acilis" or ilk > bas):
        kapsam = None if donem == "acilis" else _kapsam_notu(bas, bugun)
        if (ilk.year, ilk.month) == (bit.year, bit.month):
            # tufe.py dönem eşleme kuralı: iki uç aynı ayın TÜFE'sine bağlanır; bunu ekranda saklamayız
            kapsam = ((kapsam or "") + AYNI_AY_REEL_NOTU).strip()
        baslik = (reel_donem_basligi(donem, bit) if donem == "acilis"
                  else f"{reel_donem_basligi(donem, bit)}, açılıştan ({ilk:%d.%m.%Y}) sonra")
        return _degisim(baglanti, donem, ilk, bit, d_bit, baslik, tufe_serisi, tufe_sorunu, bugun, adlar,
                        acilistan=True, kapsam_notu=kapsam), None
    return _degisim(baglanti, donem, bas, bit, d_bit, reel_donem_basligi(donem, bit), tufe_serisi, tufe_sorunu,
                    bugun, adlar), None


def genel_bakis_hesapla(baglanti, ayar, donem=None):
    """Genel Bakış ekranının bütün verisi. donem None ise varsayılan dönem (varsayilan_donem)."""
    bugun = ayar.bugun()
    tarih = bugun.isoformat()
    d = durum.durum_hesapla(baglanti, tarih)
    varlik_adlari = _adlar(baglanti, "varliklar")
    adlar = okunur_adlar(baglanti, d)
    tufe_serisi, tufe_sorunu = _tufe(ayar)
    tazelik_satirlari, fiyatsiz = _eski_ve_tazelik(d, varlik_adlari, bugun)
    eski = [(s.varlik, s.fiyat.tarih) for s in tazelik_satirlari if s.fiyat.eski]
    secenekler = donem_secenekleri(ilk_islem_tarihi(baglanti), bugun)
    varsayilan = varsayilan_donem(secenekler)
    donem = donem or varsayilan

    # Uyarılarda ham kod yok: varlık adı
    uyarilar = []
    for v in fiyatsiz:
        uyarilar.append(f"{adlar.varlik.get(v, v)}: {bugun:%d.%m.%Y} veya öncesine ait fiyat yok; değeri bilinmiyor.")
    for v, t in eski:
        uyarilar.append(f"{adlar.varlik.get(v, v)}: fiyat {date.fromisoformat(t):%d.%m.%Y} tarihli, "
                        f"{config.DASHBOARD_FIYAT_ESKI_GUN} günden eski.")
    if d["acil"]["hedef_kurus"] is None:
        uyarilar.append(ACIL_HEDEFSIZ_UYARISI)

    strateji = _strateji(d)
    # Ana mesajdaki "en eksik ayak" ekrandaki etiketle aynı kuraldan (su doldurma)
    # Eşit en eksik ayaklar birlikte yazılır (yeni para bunlara bölünür)
    en_eksik = ", ".join(a.ad for a in strateji.ayaklar if a.ayak in strateji.en_eksik_ayaklar) or None

    dagitilmamis_kova = d["kovalar"][durum.DAGITILMAMIS]
    dagitilmamis = None if dagitilmamis_kova["eksik"] else dagitilmamis_kova["deger_kurus"]
    acil_degeri = None if d["acil"]["eksik"] else d["acil"]["deger_kurus"]
    tampon = ayar.tampon_kurus
    if tampon is None:
        tampon_bilgi = Tampon(tanimli=False, tampon_tl=None, fazla_nakit_tl=None,
                              bilgi=TAMPON_TANIMSIZ)
    elif dagitilmamis is None:
        tampon_bilgi = Tampon(tanimli=True, tampon_tl=tl(tampon), fazla_nakit_tl=None,
                              bilgi="Dağıtılmamış nakdin değeri bilinmiyor; fazla nakit hesaplanmıyor.")
    else:
        tampon_bilgi = Tampon(tanimli=True, tampon_tl=tl(tampon), fazla_nakit_tl=tl(max(dagitilmamis - tampon, 0)),
                              bilgi=None)

    if ayar.yedek_klasorleri is None:
        yedek = SonYedek(metin="Demo: yedek denetimi yapılmıyor.", uyari=False, zaman=None, degisiklik_var=None)
        yedek_uyarisi = None
    else:
        yedek, yedek_uyarisi = yedek_bilgisi(ayar.vt_yolu, ayar.yedek_klasorleri)

    # Ana mesajda ham kod yerine okunur ad (hesap: kurum + tür; varlık: adı)
    hesap_adlari = adlar.hesap
    girdi = MesajGirdisi(
        bugun=bugun, eksik_hesaplar=[hesap_adlari[k] for k in d["genel_eksik"]],
        eski_fiyatlar=[(varlik_adlari[v]["ad"], t) for v, t in eski],
        vadeler=[(hesap_adlari.get(v["hesap"], v["hesap"]), v["bitis"], v["kalan_gun"]) for v in d["vadeler"]],
        dagitilmamis_kurus=dagitilmamis, tampon_kurus=tampon, acil_deger_kurus=acil_degeri,
        acil_hedef_kurus=d["acil"]["hedef_kurus"], en_eksik_ayak=en_eksik, yedek_uyarisi=yedek_uyarisi,
    )
    dengeleme = dengeleme_tarihi(bugun)
    son_ay = None
    if tufe_serisi is not None:
        yayinda = tufe.yayimlanmis(tufe_serisi, bugun)
        son_ay = str(yayinda.index[-1]) if len(yayinda) else None
    bos = islem_yok_mu(baglanti)
    reel_donem, reel_donem_notu = _reel_donem(baglanti, bugun, donem, tufe_serisi, tufe_sorunu, adlar)
    return GenelBakis(
        tarih=tarih,
        bos=bos,
        ana_mesaj=ana_mesaj_uret(girdi),
        toplam=Toplam(deger_tl=None if d["genel_eksik"] else tl(d["genel_toplam_kurus"]), eksik=d["genel_eksik"],
                      eksik_adlari=adlar.hesaplar(d["genel_eksik"]), etiket=DEGER_ETIKETI,
                      donem=_donem_degisimi(baglanti, d, bugun, donem, tufe_serisi, tufe_sorunu, adlar),
                      reel_donem=reel_donem, reel_donem_notu=reel_donem_notu),
        kovalar=_kovalar(d, adlar),
        strateji=strateji,
        dengeleme=Dengeleme(tarih=dengeleme.isoformat(), kalan_gun=(dengeleme - bugun).days),
        tazelik=Tazelik(esik_gun=config.DASHBOARD_FIYAT_ESKI_GUN, eski_sayisi=len(eski),
                        en_eski_tarih=min((s.fiyat.tarih for s in tazelik_satirlari), default=None),
                        fiyatsiz=fiyatsiz, fiyatsiz_adlari=adlar.varliklar(fiyatsiz),
                        satirlar=tazelik_satirlari),
        tampon=tampon_bilgi,
        uyarilar=uyarilar,
        son_yedek=yedek,
        tufe=TufeDurumu(son_ay=son_ay, kural=tufe.KURAL_ETIKETI,
                        bilgi=tufe_sorunu, guncel_degil_notu=tufe_guncel_degil_notu(tufe_serisi, bugun)),
        donemler=secenekler, varsayilan_donem=varsayilan, reel_olcu_notu=reel_olcu_notu(tufe_serisi, bugun),
        dagilim_gruplari=dagilim_gruplari(d),
    )


def tufe_guncel_degil_notu(tufe_serisi, bugun):
    """TÜFE dosyasının son ayı bugünün ayından TUFE_ESKI_AY aydan fazla gerideyse sakin not; değilse None.

    Örnek: 29.11'de son ay Ekim ya da Eylül normal (Kasım ayının 5'ine kadar Ekim yayımlanmamıştır); Ağustos
    ve öncesi "güncel değil". Seri yoksa (dosya yok ya da bozuk) None: o durum TufeDurumu.bilgi'de yazar.
    """
    if tufe_serisi is None or not len(tufe_serisi):
        return None
    son = tufe_serisi.index[-1].to_period("M")
    gecikme = (bugun.year * 12 + bugun.month) - (son.year * 12 + son.month)
    if gecikme <= TUFE_ESKI_AY:
        return None
    return f"TÜFE dosyası güncel değil (son ay {tufe.ay_adi(son)} {son.year}): {TUFE_GUNCELLE_KOMUTU}"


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


def olay_notlari(ilk, tarihler, bugun):
    """Her noktaya, önceki noktadan (hariç) o noktaya (dahil) kadarki olaylar. Şimdilik yalnızca açılış."""
    olaylar = [[] for _ in tarihler]
    if ilk is None:
        return olaylar
    for i, gun in enumerate(tarihler):
        onceki = tarihler[i - 1] if i else date.min
        if onceki < ilk <= gun:
            olaylar[i].append(f"{uzun_tarih(ilk, ilk.year != bugun.year)} açılış")
    return olaylar


ZAMAN_SIRASI = ("acilis", "bugun", "ilk_ay_sonu", "vade", "dengeleme")


def zaman_seridi(ilk, bugun, vade_bitisleri=()):
    """Kısa geçmişte (ay sonu noktası yokken) grafik yerine zaman şeridi: açılış, bugün, ilk ay sonu (aylık grafiğin
    ilk noktası), bugünden sonra dengelemeye kadar dolan vadeler ve sonraki dengeleme günü. Aynı güne düşen
    işaretler tek işarette birleşir. Konum, açılıştan dengelemeye kadarki gün sayısının yüzdesi. Ay sonu noktası
    varsa ya da işlem yoksa None. vade_bitisleri: açık vadelerin bitiş günleri (date)."""
    if ilk is None:
        return None
    ilk_ay_sonu = date(ilk.year + (ilk.month == 12), ilk.month % 12 + 1, 1) - timedelta(days=1)
    if ilk_ay_sonu < bugun:
        return None
    dengeleme = dengeleme_tarihi(bugun)
    yil = dengeleme.year != bugun.year or ilk.year != bugun.year
    adaylar = [("acilis", ilk, f"{uzun_tarih(ilk, yil)} açılış"), ("bugun", bugun, "bugün"),
               ("ilk_ay_sonu", ilk_ay_sonu, f"{uzun_tarih(ilk_ay_sonu, yil)}: aylık grafik bu gün başlar"),
               ("dengeleme", dengeleme, f"{uzun_tarih(dengeleme, yil)} dengeleme")]
    adaylar += [("vade", b, f"{uzun_tarih(b, yil)} vade") for b in sorted(set(vade_bitisleri)) if bugun < b <= dengeleme]
    gunler = {}
    for tur, gun, etiket in adaylar:
        gunler.setdefault(gun, []).append((tur, etiket))
    bas, son = ilk, max(gunler)
    aralik = Decimal(max((son - bas).days, 1))
    return [ZamanIsareti(turler=[t for t, _ in sorted(ogeler, key=lambda o: ZAMAN_SIRASI.index(o[0]))],
                         tarih=gun.isoformat(),
                         etiket=" · ".join(e for _, e in sorted(ogeler, key=lambda o: ZAMAN_SIRASI.index(o[0]))),
                         konum_yuzde=yuzde(Decimal((gun - bas).days) / aralik))
            for gun, ogeler in sorted(gunler.items())]


def _zaman_seridi(baglanti, ilk, bugun):
    """Zaman şeridi; vade bitişleri yalnızca şerit çizilecekse (kısa geçmiş) okunur."""
    if zaman_seridi(ilk, bugun) is None:
        return None
    vadeler = durum.durum_hesapla(baglanti, bugun.isoformat())["vadeler"]
    return zaman_seridi(ilk, bugun, [date.fromisoformat(v["bitis"]) for v in vadeler])


def aylik_seri_hesapla(baglanti, ayar):
    """İlk işlemin ayından itibaren ay sonu değerleri ve bugünkü (ay içi) nokta.

    Reel değerler, yayımlanmış son TÜFE ayının TL'siyle verilir. Böylece yalnızca TÜFE'si henüz yayımlanmamış
    noktalar (geçici bayrağı) TÜFE yayımlanınca değişir.
    """
    bugun = ayar.bugun()
    ilk = ilk_islem_tarihi(baglanti)
    tarihler = [] if ilk is None else [*ay_sonlari(ilk, bugun), bugun]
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
        akis_carpan = tufe.reel_carpan([date.fromisoformat(a.tarih) for a in akislar], tufe_serisi, bugun)
    noktalar = []
    olaylar = olay_notlari(ilk, tarihler, bugun)
    for i, gun in enumerate(tarihler):
        d = durum.durum_hesapla(baglanti, gun.isoformat())
        toplam = None if d["genel_eksik"] else d["genel_toplam_kurus"]
        oncekiler = [(j, a.kurus) for j, a in enumerate(akislar) if a.tarih <= gun.isoformat()]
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
            reel_gecici=gecici, olaylar=olaylar[i],
        ))
    bekleyen = None
    if carpan is not None and carpan["gecici"].any():
        notlar = [tufe.gecici_notu(g, bugun) for g, b in zip(tarihler, carpan["gecici"]) if b]
        bekleyen = "; ".join(dict.fromkeys(notlar))
    ay_sonu_sayisi = max(len(tarihler) - 1, 0)
    # Reel değer hiç hesaplanamıyorsa nedeni (TÜFE yok, bozuk ya da yayımlanmış ay yok)
    reel_sorunu = tufe_sorunu or (TUFE_YAYIMLANMAMIS if carpan is None else None)
    grafik_notu, reel_grafik_notu = grafik_notlari(ilk, ay_sonu_sayisi, noktalar, bekleyen, reel_sorunu)
    fiyatsiz = fiyatsiz_acilislar(akislar)
    yatirilan_notu = None
    if fiyatsiz:
        nedeni = acilis_fiyatsiz_nedeni([t for _, t in fiyatsiz], bugun, bugun)
        yatirilan_notu = (f"Yatırılan para hesaplanamadı: açılış değeri bilinmiyor ({nedeni}): "
                          f"{fiyatsiz_metni(fiyatsiz, bugun)}.")
    return AylikSeri(tarih=bugun.isoformat(), reel_aciklama=aciklama, reel_bekleyen_notu=bekleyen,
                     ay_sonu_sayisi=ay_sonu_sayisi, yatirilan_notu=yatirilan_notu,
                     yaklasik_notu=None if fiyatsiz else yaklasik_notu(yaklasik_acilislar(akislar), bugun),
                     grafik_notu=grafik_notu,
                     reel_grafik_notu=reel_grafik_notu, zaman_seridi=_zaman_seridi(baglanti, ilk, bugun), noktalar=noktalar)


def grafik_notlari(ilk, ay_sonu_sayisi, noktalar, reel_bekleyen, reel_sorunu):
    """Aylık grafik yerine gösterilecek tek cümle (nominal, reel); çizilebiliyorsa None.

    Bir çizgi en az iki noktayla anlamlıdır: tek noktalı çizgi ya da boş eksen çizilmez. Nominalde noktalar ay
    sonları ve bugün; reelde yalnızca TÜFE'si yayımlanmış noktalar değer taşır.
    """
    if ilk is None:
        metin = "Henüz işlem yok; aylık grafik ilk ay sonundan sonra oluşur."
        return metin, metin
    if ay_sonu_sayisi == 0:
        ilk_ay_sonu = date(ilk.year + (ilk.month == 12), ilk.month % 12 + 1, 1) - timedelta(days=1)
        metin = f"Aylık grafik ilk ay sonundan sonra oluşur ({uzun_tarih(ilk_ay_sonu)})."
        return metin, metin
    nominal = None
    if sum(n.toplam_tl is not None for n in noktalar) < 2:
        nominal = "Aylık grafik çizilemiyor: değeri bilinmeyen hesap var (fiyat yok)."
    if nominal is not None:
        return nominal, nominal
    if sum(n.reel_tl is not None for n in noktalar) >= 2:
        return None, None
    if reel_sorunu:
        return None, reel_sorunu
    reel = "Reel grafik, TÜFE'si yayımlanmış en az iki nokta olunca çizilir."
    return None, f"{reel} {reel_bekleyen}." if reel_bekleyen else reel


def _maliyet(m):
    """FIFO maliyet sözlüğünden Maliyet. Bilinen miktar yoksa ve bilinmeyen varsa "bilinmiyor" (tutar yok)."""
    if m is None:
        return None
    bilinmeyen = m["bilinmeyen_miktar_e8"]
    if not bilinmeyen:
        maliyet_durumu = "bilinen"
    elif m["bilinen_miktar_e8"]:
        maliyet_durumu = "kismen"
    else:
        maliyet_durumu = "bilinmiyor"
    return Maliyet(durum=maliyet_durumu,
                   bilinen_tl=None if maliyet_durumu == "bilinmiyor" else tl(m["bilinen_kurus"]),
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


MALIYET_FARKI_TL = "maliyet farkı yok (TL)"
MALIYET_FARKI_DEGERSIZ = "değer bilinmiyor; maliyet farkı hesaplanmadı"
MALIYET_FARKI_BILINMIYOR = "maliyet bilinmiyor; maliyet farkı hesaplanmadı"
MALIYET_FARKI_KISMEN = "maliyetin bir kısmı bilinmiyor; maliyet farkı hesaplanmadı"
MALIYET_OZETI_YOK = "Maliyeti tam bilinen kalem yok; toplam maliyet farkı gösterilmiyor."


def yuzde_metin(oran):
    """Düzyazı için Türkçe yüzde: 0.5917 -> "%59,17"."""
    return "%" + yuzde(oran).replace(".", ",")


def maliyet_farki_notu(tur, deger_kurus, maliyet):
    """Çubuk çizilemiyorsa nedeni; çizilebiliyorsa None. maliyet: FIFO toplam sözlüğü ya da None."""
    if tur == "tl":
        return MALIYET_FARKI_TL
    if deger_kurus is None:
        return MALIYET_FARKI_DEGERSIZ
    if maliyet is None or (not maliyet["bilinen_miktar_e8"] and maliyet["bilinmeyen_miktar_e8"]):
        return MALIYET_FARKI_BILINMIYOR
    if maliyet["bilinmeyen_miktar_e8"]:
        return MALIYET_FARKI_KISMEN
    return None


def maliyet_farklari(ciftler):
    """[(maliyet_kurus, deger_kurus)] -> MaliyetFarki listesi, ortak ölçekte (en büyük maliyet ya da değer = 100)."""
    olcek = max((max(m, v) for m, v in ciftler), default=0)

    def konum(x):
        return yuzde(Decimal(x) / Decimal(olcek)) if olcek > 0 else "0.00"

    return [MaliyetFarki(maliyet_tl=tl(m), fark_tl=tl(v - m),
                         fark_yuzde=yuzde(Decimal(v - m) / Decimal(m)) if m > 0 else None,
                         maliyet_konum_yuzde=konum(m), deger_konum_yuzde=konum(v),
                         yon="kar" if v > m else "zarar" if v < m else "esit",
                         dolu_genislik_yuzde=konum(min(m, v)), ara_bas_yuzde=konum(min(m, v)),
                         ara_genislik_yuzde=konum(abs(v - m)))
            for m, v in ciftler]


def maliyet_ozeti(ciftler, genel, tl_satiri_var, haric_sayisi):
    """Çubuklu kalemlerin toplamı ve kapsam cümlesi; kalem yoksa None."""
    if not ciftler:
        return None
    maliyet = sum(m for m, _ in ciftler)
    bugun = sum(v for _, v in ciftler)
    kapsam = Decimal(bugun) / Decimal(genel) if genel and genel > 0 else None
    parcalar = [f"Kapsam: maliyeti bilinen {len(ciftler)} kalem"
                + (f", toplam varlık içinde {yuzde_metin(kapsam)}" if kapsam is not None else "")]
    if tl_satiri_var:
        parcalar.append("TL hesapları maliyet farkı taşımaz")
    if haric_sayisi:
        parcalar.append(f"maliyeti ya da değeri tam bilinmeyen {haric_sayisi} kalem dahil değil")
    return MaliyetOzeti(maliyet_tl=tl(maliyet), bugun_tl=tl(bugun), fark_tl=tl(bugun - maliyet),
                        fark_yuzde=yuzde(Decimal(bugun - maliyet) / Decimal(maliyet)) if maliyet > 0 else None,
                        kalem_sayisi=len(ciftler), kapsam_yuzde=yuzde(kapsam) if kapsam is not None else None,
                        kapsam_notu="; ".join(parcalar) + ".")


def varliklar_hesapla(baglanti, ayar, tarih=None):
    """Kova → ayak → varlık → hesap kırılımı. Ağırlık her düzeyde toplam varlık içindeki paydır."""
    gun = date.fromisoformat(tarih) if tarih else ayar.bugun()
    d = durum.durum_hesapla(baglanti, gun.isoformat())
    varlik_adlari, ayak_adlari = _adlar(baglanti, "varliklar"), _adlar(baglanti, "ayaklar")
    kurum_adlari = _adlar(baglanti, "kurumlar")
    hesap_turleri = {kod: satir["tur"] for kod, satir in _adlar(baglanti, "hesaplar").items()}
    hesap_adlari = okunur_hesap_adlari(d["hesaplar"], kurum_adlari, varlik_adlari, hesap_turleri)
    genel = None if d["genel_eksik"] else d["genel_toplam_kurus"]
    vadeler = {}
    for v in d["vadeler"]:
        vadeler.setdefault(v["hesap"], []).append(VadeBilgisi(
            baslangic=v["baslangic"], bitis=v["bitis"], kalan_gun=v["kalan_gun"], anapara_tl=tl(v["anapara_kurus"]),
            beklenen_kar_payi_tl=tl(v["beklenen_kurus"])))
    # Strateji ayakları Genel Bakış'taki sırayla (strateji tanımı); tanımda olmayanlar sonda, geliş sırasıyla
    strateji_sirasi = [a["ayak"] for a in d["strateji"]["ayaklar"]]
    kovalar = []
    # Maliyet çubuğu adayları: (satır, maliyet kuruşu, değer kuruşu); ölçek bütün satırlar kurulunca bulunur
    adaylar, tl_satiri_var, haric_sayisi = [], False, 0
    for kod in EKRAN_KOVA_SIRASI:
        hesaplar = [h for h in d["hesaplar"] if h["kova"] == kod]
        if not hesaplar:
            continue
        kova_degeri = _toplam(h["deger_kurus"] for h in hesaplar)
        ayak_sirasi = list(dict.fromkeys(h["ayak"] for h in hesaplar))
        if kod == durum.STRATEJI:
            ayak_sirasi.sort(key=lambda a: strateji_sirasi.index(a) if a in strateji_sirasi else len(strateji_sirasi))
        ayaklar = []
        for ayak in ayak_sirasi:
            ayak_hesaplari = [h for h in hesaplar if h["ayak"] == ayak]
            varliklar = []
            for varlik in dict.fromkeys(h["varlik"] for h in ayak_hesaplari):
                vh = [h for h in ayak_hesaplari if h["varlik"] == varlik]
                v_degeri = _toplam(h["deger_kurus"] for h in vh)
                fiyatli = next((h for h in vh if h["fiyat"] is not None), None)
                maliyetler = [h["maliyet"] for h in vh]
                ham_maliyet = None
                if all(m is not None for m in maliyetler):
                    ham_maliyet = {k: sum(m[k] for m in maliyetler)
                                   for k in ("bilinen_kurus", "bilinen_miktar_e8", "bilinmeyen_miktar_e8")}
                v_maliyet = _maliyet(ham_maliyet)
                bilgi = varlik_adlari[varlik]
                sifir = _sifir_bakiye(vh)
                fark_notu = maliyet_farki_notu(bilgi["tur"], v_degeri, ham_maliyet)
                varliklar.append(VarlikSatiri(
                    varlik=varlik, ad=bilgi["ad"], tur=bilgi["tur"], birim=bilgi["birim"],
                    miktar=olcekli(sum(h["miktar_e8"] for h in vh), vt.MIKTAR_ONDALIK) or "0",
                    deger_tl=tl(v_degeri),
                    deger_notu=None if v_degeri is not None else DEGER_BILINMIYOR.format(tarih=f"{gun:%d.%m.%Y}"),
                    fiyat=fiyat_bilgisi(fiyatli["fiyat"], fiyatli["varlik_tur"], gun) if fiyatli else None,
                    maliyet=v_maliyet, agirlik_yuzde=_pay(v_degeri, genel), sifir_bakiye=sifir,
                    maliyete_gore=None, maliyet_farki_notu=None if sifir else fark_notu,
                    hesaplar=[HesapSatiri(kod=h["kod"], tur=hesap_turleri[h["kod"]], kurum=h["kurum"],
                                          kurum_ad=kurum_adlari[h["kurum"]]["ad"],
                                          okunur_ad=hesap_adlari[h["kod"]],
                                          tur_adi=hesap_turu_adi(hesap_turleri[h["kod"]], bilgi["ad"]),
                                          miktar=olcekli(h["miktar_e8"], vt.MIKTAR_ONDALIK) or "0",
                                          deger_tl=tl(h["deger_kurus"]), maliyet=_maliyet(h["maliyet"]),
                                          agirlik_yuzde=_pay(h["deger_kurus"], genel),
                                          sifir_bakiye=_sifir_bakiye([h]), vadeler=vadeler.get(h["kod"], []))
                              for h in vh],
                ))
                if not sifir:
                    if fark_notu is None:
                        adaylar.append((varliklar[-1], ham_maliyet["bilinen_kurus"], v_degeri))
                    elif bilgi["tur"] == "tl":
                        tl_satiri_var = True
                    else:
                        haric_sayisi += 1
            a_degeri = _toplam(h["deger_kurus"] for h in ayak_hesaplari)
            ayaklar.append(AyakGrubu(ayak=ayak, ad=ayak_adlari[ayak]["ad"] if ayak else "Ayaksız",
                                     deger_tl=tl(a_degeri), agirlik_yuzde=_pay(a_degeri, genel),
                                     sifir_bakiye=_sifir_bakiye(ayak_hesaplari), varliklar=varliklar))
        kovalar.append(KovaGrubu(kod=kod, ad=durum.KOVA_ADLARI[kod], deger_tl=tl(kova_degeri),
                                 agirlik_yuzde=_pay(kova_degeri, genel), sifir_bakiye=_sifir_bakiye(hesaplar),
                                 ayaklar=ayaklar))
    ciftler = [(m, v) for _, m, v in adaylar]
    for (satir, _, _), fark in zip(adaylar, maliyet_farklari(ciftler), strict=True):
        satir.maliyete_gore = fark
    return Varliklar(tarih=gun.isoformat(), bos=islem_yok_mu(baglanti), etiket=DEGER_ETIKETI,
                     agirlik_aciklama="Ağırlık: her satırda toplam varlık içindeki pay.",
                     vade_aciklama=VADE_ACIKLAMASI, toplam_tl=tl(genel),
                     maliyet_ozeti=maliyet_ozeti(ciftler, genel, tl_satiri_var, haric_sayisi),
                     maliyet_ozeti_notu=MALIYET_OZETI_YOK if not ciftler and haric_sayisi else None, kovalar=kovalar)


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
    ortak = {"uygulama": "Piyasa Tarayıcı dashboard", "surum": SURUM, "demo": ayar.demo, "tufe_son_ay": son_ay,
             "reel_olcu_notu": reel_olcu_notu(tufe_serisi, ayar.bugun())}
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
    def genel_bakis(donem: Literal["ay", "ceyrek", "yil", "acilis"] | None = Query(None)):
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
