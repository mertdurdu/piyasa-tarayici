"""İşlem veritabanının bağlantısı, şeması, göçleri ve sayı dönüşümleri.

Sayı saklama kuralları (ayrıntı: README "İşlem veritabanı"):
- TL tutarlar kuruş cinsinden tam sayıdır (15.150,24 TL -> 1515024).
- Miktar ve birim fiyat 10^-8 ölçekli tam sayıdır (2,75 g -> 275000000).
- Oranlar baz puandır (%42,50 -> 4250).
Veritabanında kayan nokta tutulmaz. Çarpma ve bölme Python tam sayılarıyla yapılır.

Bütün sorgular parametrelidir. Şema metinleri sabittir, içine değer eklenmez.
"""

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

# Miktar ve fiyat ölçeği: 1 birim = 10^8
OLCEK = 10**8
# TL hesaplarında 1 kuruş = 10^6 miktar birimi
KURUS_BASINA_MIKTAR = 10**6
# miktar_e8 × fiyat_e8 çarpımını kuruşa çeviren bölen: 10^8 × 10^8 / 100
DEGER_BOLENI = 10**14

# Ondalık basamak sınırları
MIKTAR_ONDALIK = 8
TL_ONDALIK = 2
FIYAT_ONDALIK = 8
ORAN_ONDALIK = 2

# STRICT tablolar SQLite 3.37'den itibaren vardır
EN_DUSUK_SQLITE = (3, 37, 0)

KARAR_KAYNAKLARI = ("yillik_dengeleme", "duzenli_birikim", "kendi_kararim")
ISLEM_TURLERI = ("ACILIS", "YATIRMA", "CEKME", "ALIS", "SATIS", "AKTARIM", "KAR_PAYI", "MASRAF", "IPTAL")
KARARSIZ_TURLER = ("ACILIS", "KAR_PAYI", "MASRAF", "IPTAL")
KOVA_KODLARI = ("P10", "ACIL", "PLAN_DISI")
VARLIK_TURLERI = ("metal", "fon", "tl", "kripto")
BIRIMLER = ("gram", "pay", "TL", "adet")
P10_AYAKLARI = ("gram_altin", "sp500", "bist100", "tl_mevduat")
HESAP_TURLERI = ("vadesiz", "katilma", "altin_hesabi", "fon", "kripto", "diger")
VADE_DURUMLARI = ("acik", "doldu", "bozuldu")
FIYAT_KAYNAKLARI = ("elle", "tefas_dosya", "evds")


class VeritabaniHatasi(Exception):
    """Bağlantı, şema sürümü ya da kurulumla ilgili hata."""


class GirdiHatasi(ValueError):
    """Kullanıcının girdiği sayı ya da tarih geçersiz."""


# ---------------------------------------------------------------------------
# Şema (sürüm 1)
# ---------------------------------------------------------------------------
# Her eleman tek bir SQL ifadesidir; tetikleyicilerin içindeki ';' yüzünden
# metin bölünmez, liste olarak tutulur.

_TARIH = "CHECK ({s} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND date({s}) IS {s})"
_ZAMAN = "CHECK ({s} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]Z')"


def _t(sutun):
    """Tarih sütunu için CHECK metni (sabit sütun adından üretilir, değer içermez)."""
    return _TARIH.format(s=sutun)


def _z(sutun):
    """UTC zaman damgası sütunu için CHECK metni."""
    return _ZAMAN.format(s=sutun)


SEMA_1 = [
    """CREATE TABLE sema_surumu (
        surum INTEGER PRIMARY KEY CHECK (surum > 0),
        uygulama_zamani TEXT NOT NULL """ + _z("uygulama_zamani") + """,
        aciklama TEXT NOT NULL
    ) STRICT""",
    """CREATE TABLE kurumlar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod GLOB '[a-z]*' AND kod NOT GLOB '*[^a-z0-9_]*'),
        ad TEXT NOT NULL CHECK (length(trim(ad)) > 0)
    ) STRICT""",
    """CREATE TABLE kovalar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE CHECK (kod IN ('P10', 'ACIL', 'PLAN_DISI')),
        ad TEXT NOT NULL,
        hedef_tutar_kurus INTEGER CHECK (hedef_tutar_kurus IS NULL OR hedef_tutar_kurus > 0)
    ) STRICT""",
    """CREATE TABLE varliklar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod NOT GLOB '*[^A-Za-z0-9_]*'),
        ad TEXT NOT NULL CHECK (length(trim(ad)) > 0),
        tur TEXT NOT NULL CHECK (tur IN ('metal', 'fon', 'tl', 'kripto')),
        birim TEXT NOT NULL CHECK (birim IN ('gram', 'pay', 'TL', 'adet')),
        p10_ayagi TEXT CHECK (p10_ayagi IS NULL OR p10_ayagi IN ('gram_altin', 'sp500', 'bist100', 'tl_mevduat')),
        CHECK ((tur = 'tl') = (birim = 'TL'))
    ) STRICT""",
    """CREATE TABLE hesaplar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod GLOB '[a-z]*' AND kod NOT GLOB '*[^a-z0-9_]*'),
        kurum_id INTEGER NOT NULL REFERENCES kurumlar(id),
        varlik_id INTEGER NOT NULL REFERENCES varliklar(id),
        kova_id INTEGER REFERENCES kovalar(id),
        tur TEXT NOT NULL CHECK (tur IN ('vadesiz', 'katilma', 'altin_hesabi', 'fon', 'kripto', 'diger')),
        acilis_tarihi TEXT NOT NULL """ + _t("acilis_tarihi") + """,
        kapanis_tarihi TEXT CHECK (kapanis_tarihi IS NULL OR (date(kapanis_tarihi) IS kapanis_tarihi
                                   AND kapanis_tarihi >= acilis_tarihi)),
        aciklama TEXT
    ) STRICT""",
    """CREATE TABLE islemler (
        id INTEGER PRIMARY KEY,
        tarih TEXT NOT NULL """ + _t("tarih") + """,
        tur TEXT NOT NULL
            CHECK (tur IN ('ACILIS', 'YATIRMA', 'CEKME', 'ALIS', 'SATIS', 'AKTARIM', 'KAR_PAYI', 'MASRAF', 'IPTAL')),
        karar_kaynagi TEXT
            CHECK (karar_kaynagi IS NULL OR karar_kaynagi IN ('yillik_dengeleme', 'duzenli_birikim', 'kendi_kararim')),
        iptal_edilen_islem_id INTEGER UNIQUE REFERENCES islemler(id),
        aciklama TEXT,
        kayit_zamani TEXT NOT NULL """ + _z("kayit_zamani") + """,
        CHECK (karar_kaynagi IS NOT NULL OR tur IN ('ACILIS', 'KAR_PAYI', 'MASRAF', 'IPTAL')),
        CHECK ((tur = 'IPTAL') = (iptal_edilen_islem_id IS NOT NULL))
    ) STRICT""",
    """CREATE TABLE islem_bacaklari (
        id INTEGER PRIMARY KEY,
        islem_id INTEGER NOT NULL REFERENCES islemler(id),
        hesap_id INTEGER NOT NULL REFERENCES hesaplar(id),
        miktar_e8 INTEGER NOT NULL CHECK (miktar_e8 <> 0),
        tutar_kurus INTEGER CHECK (tutar_kurus IS NULL OR tutar_kurus >= 0),
        masraf_kurus INTEGER NOT NULL DEFAULT 0 CHECK (masraf_kurus >= 0),
        vergi_kurus INTEGER NOT NULL DEFAULT 0 CHECK (vergi_kurus >= 0),
        UNIQUE (islem_id, hesap_id)
    ) STRICT""",
    """CREATE TABLE vadeler (
        id INTEGER PRIMARY KEY,
        hesap_id INTEGER NOT NULL REFERENCES hesaplar(id),
        baslangic_tarihi TEXT NOT NULL """ + _t("baslangic_tarihi") + """,
        bitis_tarihi TEXT NOT NULL """ + _t("bitis_tarihi") + """,
        anapara_kurus INTEGER NOT NULL CHECK (anapara_kurus > 0),
        beklenen_oran_bp INTEGER CHECK (beklenen_oran_bp IS NULL OR beklenen_oran_bp BETWEEN 0 AND 100000),
        kar_payi_islem_id INTEGER UNIQUE REFERENCES islemler(id),
        durum TEXT NOT NULL DEFAULT 'acik' CHECK (durum IN ('acik', 'doldu', 'bozuldu')),
        CHECK (bitis_tarihi > baslangic_tarihi)
    ) STRICT""",
    """CREATE TABLE fiyatlar (
        id INTEGER PRIMARY KEY,
        varlik_id INTEGER NOT NULL REFERENCES varliklar(id),
        tarih TEXT NOT NULL """ + _t("tarih") + """,
        fiyat_e8 INTEGER NOT NULL CHECK (fiyat_e8 > 0),
        kaynak TEXT NOT NULL CHECK (kaynak IN ('elle', 'tefas_dosya', 'evds')),
        kaynak_ayrinti TEXT,
        dosya_sha256 TEXT CHECK (dosya_sha256 IS NULL OR length(dosya_sha256) = 64),
        eklenme_zamani TEXT NOT NULL """ + _z("eklenme_zamani") + """,
        UNIQUE (varlik_id, tarih, kaynak)
    ) STRICT""",
    "CREATE INDEX ix_bacak_hesap ON islem_bacaklari(hesap_id)",
    "CREATE INDEX ix_bacak_islem ON islem_bacaklari(islem_id)",
    "CREATE INDEX ix_islem_tarih ON islemler(tarih)",
    "CREATE INDEX ix_fiyat_varlik_tarih ON fiyatlar(varlik_id, tarih)",
    """CREATE TRIGGER islemler_guncellenemez BEFORE UPDATE ON islemler
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER islemler_silinemez BEFORE DELETE ON islemler
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER bacaklar_guncellenemez BEFORE UPDATE ON islem_bacaklari
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER bacaklar_silinemez BEFORE DELETE ON islem_bacaklari
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
]

# Kurulumda eklenen genel kayıtlar. Kurumlar, hesaplar, kripto varlıkları ve
# kova hedef tutarları kişisel olduğu için burada yoktur; kullanıcı girer.
BASLANGIC_KOVALARI = [
    ("P10", "P10 portföyü"),
    ("ACIL", "Acil durum"),
    ("PLAN_DISI", "Plan dışı"),
]
BASLANGIC_VARLIKLARI = [
    ("gram_altin", "Gram altın", "metal", "gram", "gram_altin"),
    ("gram_gumus", "Gram gümüş", "metal", "gram", None),
    ("TMG", "İş Portföy Yabancı Hisse Senedi Fonu", "fon", "pay", "sp500"),
    ("DZE", "Deniz Portföy BIST 100 Endeksi Hisse Senedi Fonu", "fon", "pay", "bist100"),
    ("TL", "Türk lirası", "tl", "TL", "tl_mevduat"),
]

# (sürüm, açıklama, ifadeler)
GOCLER = [
    (1, "İlk şema", SEMA_1),
]
SEMA_SURUMU = GOCLER[-1][0]


# ---------------------------------------------------------------------------
# Bağlantı ve kurulum
# ---------------------------------------------------------------------------


def utc_simdi():
    """Şu anki UTC zamanını '2026-11-11T09:30:00Z' biçiminde döndürür."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ham_baglanti(yol):
    """Ayarları yapılmış bir bağlantı açar. Dosyanın var olup olmadığını kontrol etmez."""
    if sqlite3.sqlite_version_info < EN_DUSUK_SQLITE:
        raise VeritabaniHatasi(f"SQLite {sqlite3.sqlite_version} çok eski; en az 3.37 gerekir.")
    # autocommit=True: modül kendiliğinden işlem açmaz, BEGIN/COMMIT elle yazılır
    baglanti = sqlite3.connect(yol, autocommit=True)
    baglanti.row_factory = sqlite3.Row
    baglanti.execute("PRAGMA foreign_keys = ON")
    baglanti.execute("PRAGMA busy_timeout = 5000")
    baglanti.execute("PRAGMA journal_mode = WAL")
    if baglanti.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        baglanti.close()
        raise VeritabaniHatasi("Yabancı anahtar denetimi açılamadı.")
    return baglanti


def surum_oku(baglanti):
    """Veritabanının şema sürümünü döndürür; sürüm tablosu yoksa 0."""
    tablo = baglanti.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", ("sema_surumu",)
    ).fetchone()
    if tablo is None:
        return 0
    return baglanti.execute("SELECT COALESCE(MAX(surum), 0) FROM sema_surumu").fetchone()[0]


def baglan(yol):
    """Var olan veritabanına bağlanır ve şema sürümünü kontrol eder.

    Dosya yoksa oluşturmaz; kurulum için kur() kullanılır.
    """
    if not os.path.isfile(yol):
        raise VeritabaniHatasi(f"Veritabanı bulunamadı: {yol}. Önce 'islem_ekle.py kur' çalıştırın.")
    baglanti = _ham_baglanti(yol)
    surum = surum_oku(baglanti)
    if surum > SEMA_SURUMU:
        baglanti.close()
        raise VeritabaniHatasi(
            f"Veritabanının şema sürümü ({surum}) koddan ({SEMA_SURUMU}) yeni. Kod güncellenmeden yazılmaz."
        )
    if surum < SEMA_SURUMU:
        baglanti.close()
        raise VeritabaniHatasi(
            f"Veritabanı şema sürümü {surum}, beklenen {SEMA_SURUMU}. Önce yedek alın, sonra 'islem_ekle.py kur'."
        )
    return baglanti


@contextmanager
def yazma_islemi(baglanti, kuru=False):
    """Bir yazma işlemini tek veritabanı işlemi içinde yapar.

    Hata olursa her şey geri alınır. kuru=True ise işlem sonunda da geri alınır;
    böylece kayıt kaydedilmeden denetlenip özetlenebilir.
    """
    baglanti.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        baglanti.execute("ROLLBACK")
        raise
    baglanti.execute("ROLLBACK" if kuru else "COMMIT")


def _goc_uygula(baglanti, surum, aciklama, ifadeler):
    """Tek bir göçü ve sürüm kaydını aynı işlem içinde uygular."""
    with yazma_islemi(baglanti):
        for ifade in ifadeler:
            baglanti.execute(ifade)
        if surum == 1:
            baglanti.executemany("INSERT INTO kovalar (kod, ad) VALUES (?, ?)", BASLANGIC_KOVALARI)
            baglanti.executemany(
                "INSERT INTO varliklar (kod, ad, tur, birim, p10_ayagi) VALUES (?, ?, ?, ?, ?)",
                BASLANGIC_VARLIKLARI,
            )
        baglanti.execute(
            "INSERT INTO sema_surumu (surum, uygulama_zamani, aciklama) VALUES (?, ?, ?)",
            (surum, utc_simdi(), aciklama),
        )


def kur(yol):
    """Veritabanını oluşturur ya da bekleyen göçleri uygular.

    Var olan bir veritabanının üzerine yazmaz. Döndürdüğü metin yapılanı anlatır.
    """
    klasor = os.path.dirname(yol)
    if klasor:
        os.makedirs(klasor, exist_ok=True)
    yeni = not os.path.exists(yol)
    baglanti = _ham_baglanti(yol)
    try:
        surum = surum_oku(baglanti)
        if surum == 0 and not yeni:
            tablolar = baglanti.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
            if tablolar:
                raise VeritabaniHatasi(f"{yol} bu projenin veritabanı değil gibi görünüyor; dokunulmadı.")
        if surum > SEMA_SURUMU:
            raise VeritabaniHatasi(f"Veritabanının şema sürümü ({surum}) koddan ({SEMA_SURUMU}) yeni.")
        uygulanan = []
        for goc_surum, aciklama, ifadeler in GOCLER:
            if goc_surum > surum:
                _goc_uygula(baglanti, goc_surum, aciklama, ifadeler)
                uygulanan.append(goc_surum)
    finally:
        baglanti.close()
    if not uygulanan:
        return f"Veritabanı zaten güncel (şema sürümü {SEMA_SURUMU})."
    if yeni:
        return f"Veritabanı oluşturuldu: {yol} (şema sürümü {SEMA_SURUMU})."
    return f"Göç uygulandı: sürüm {uygulanan[0]} -> {uygulanan[-1]}."


# ---------------------------------------------------------------------------
# Sayı ve tarih dönüşümleri
# ---------------------------------------------------------------------------

_SAYI_DESENI = re.compile(r"^(\d+)(?:,(\d+))?$")
_TARIH_DESENI = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def ondalik_coz(metin, ondalik):
    """Virgüllü pozitif ondalık metni 10^ondalik ölçekli tam sayıya çevirir.

    Kurallar: ondalık ayırıcı virgüldür; nokta, binlik ayırıcı, işaret ve boşluk
    kabul edilmez; fazla ondalık yuvarlanmaz, reddedilir.
    """
    metin = (metin or "").strip()
    if "." in metin:
        raise GirdiHatasi(f"'{metin}': ondalık ayırıcı olarak virgül kullanın, nokta kullanmayın (örnek: 2,75).")
    eslesme = _SAYI_DESENI.match(metin)
    if not eslesme:
        raise GirdiHatasi(f"'{metin}': sayı değil (yalnızca rakam ve en çok bir virgül; işaret ve binlik ayırıcı yok).")
    tam, kesir = eslesme.group(1), eslesme.group(2) or ""
    if len(kesir) > ondalik:
        raise GirdiHatasi(f"'{metin}': en çok {ondalik} ondalık basamak girilebilir.")
    return int(tam) * 10**ondalik + int(kesir.ljust(ondalik, "0") or 0)


def miktar_coz(metin, tl_mi=False):
    """Miktarı miktar_e8'e çevirir. TL hesaplarında en çok 2 ondalık kabul edilir."""
    if tl_mi:
        return ondalik_coz(metin, TL_ONDALIK) * KURUS_BASINA_MIKTAR
    return ondalik_coz(metin, MIKTAR_ONDALIK)


def tutar_coz(metin):
    """TL tutarını kuruşa çevirir."""
    return ondalik_coz(metin, TL_ONDALIK)


def fiyat_coz(metin):
    """Birim fiyatı fiyat_e8'e çevirir."""
    return ondalik_coz(metin, FIYAT_ONDALIK)


def oran_coz(metin):
    """Yüzde oranı baz puana çevirir (42,5 -> 4250)."""
    return ondalik_coz(metin, ORAN_ONDALIK)


def tarih_coz(metin):
    """'YYYY-AA-GG' metnini doğrulayıp aynı metni döndürür."""
    metin = (metin or "").strip()
    if not _TARIH_DESENI.match(metin):
        raise GirdiHatasi(f"'{metin}': tarih YYYY-AA-GG biçiminde olmalı (örnek: 2026-11-11).")
    try:
        date.fromisoformat(metin)
    except ValueError:
        raise GirdiHatasi(f"'{metin}': böyle bir tarih yok.") from None
    return metin


def bol_yuvarla(pay, payda):
    """Tam sayı bölmesini yarım yukarı (sıfırdan uzağa) yuvarlar; Decimal ROUND_HALF_UP ile aynıdır."""
    if payda <= 0:
        raise ValueError("payda pozitif olmalı")
    isaret = -1 if pay < 0 else 1
    return isaret * ((2 * abs(pay) + payda) // (2 * payda))


def deger_kurus(miktar_e8, fiyat_e8):
    """Miktar × birim fiyatı kuruşa yuvarlanmış değer olarak döndürür."""
    return bol_yuvarla(miktar_e8 * fiyat_e8, DEGER_BOLENI)


def tl_miktar_kurus(miktar_e8):
    """TL hesabındaki miktarı kuruşa çevirir; tam kuruşa denk gelmiyorsa hata verir."""
    if miktar_e8 % KURUS_BASINA_MIKTAR:
        raise GirdiHatasi("TL miktarı tam kuruşa denk gelmiyor.")
    return miktar_e8 // KURUS_BASINA_MIKTAR


def _binlik(tam):
    """Tam sayıyı Türkçe binlik ayırıcıyla yazar."""
    return f"{tam:,}".replace(",", ".")


def olcekli_metin(deger, ondalik, en_az=0):
    """Ölçekli tam sayıyı Türkçe metne çevirir; sondaki sıfırlar en_az basamağa kadar atılır."""
    isaret = "−" if deger < 0 else ""
    tam, kesir = divmod(abs(deger), 10**ondalik)
    kesir_metni = str(kesir).rjust(ondalik, "0").rstrip("0") if ondalik else ""
    kesir_metni = kesir_metni.ljust(en_az, "0")
    return f"{isaret}{_binlik(tam)}" + (f",{kesir_metni}" if kesir_metni else "")


def kurus_metin(kurus):
    """Kuruşu '15.150,24' biçiminde yazar."""
    return olcekli_metin(kurus, TL_ONDALIK, en_az=2)


def miktar_metin(miktar_e8):
    """miktar_e8'i '2,75' biçiminde yazar."""
    return olcekli_metin(miktar_e8, MIKTAR_ONDALIK)


def fiyat_metin(fiyat_e8):
    """fiyat_e8'i en az 2 ondalıkla yazar."""
    return olcekli_metin(fiyat_e8, FIYAT_ONDALIK, en_az=2)


def oran_metin(bp):
    """Baz puanı '%42,50' biçiminde yazar."""
    return "%" + olcekli_metin(bp, ORAN_ONDALIK, en_az=2)


def yuzde_metin(oran, ondalik=2):
    """Decimal oranı (0,4044) '%40,44' biçiminde yazar."""
    deger = (Decimal(oran) * 100).quantize(Decimal(1).scaleb(-ondalik), rounding="ROUND_HALF_UP")
    return "%" + f"{deger:.{ondalik}f}".replace("-", "−").replace(".", ",")
