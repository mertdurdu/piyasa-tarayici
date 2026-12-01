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

from config import PORTFOYLER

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
KOVA_KODLARI = ("STRATEJI", "ACIL", "PLAN_DISI")
STRATEJI_KOVASI = "STRATEJI"
KOVA_ADLARI = {"STRATEJI": "Strateji portföyü", "ACIL": "Acil durum", "PLAN_DISI": "Plan dışı"}
VARLIK_TURLERI = ("metal", "fon", "tl", "kripto")
BIRIMLER = ("gram", "pay", "TL", "adet")
# Strateji hedef ağırlıkları baz puandır; bir stratejinin ağırlıklarının toplamı tam budur
AGIRLIK_TOPLAMI = 10000
HESAP_TURLERI = ("vadesiz", "katilma", "altin_hesabi", "fon", "kripto", "diger")
VADE_DURUMLARI = ("acik", "doldu", "bozuldu")
# Fiyat kaynakları öncelik sırasıyla: aynı gün için elle > tefas_dosya > binance > evds
FIYAT_KAYNAKLARI = ("elle", "tefas_dosya", "binance", "evds")
# fiyat_sec'te aynı gündeki kaynakları sıralayan sabit metin (FIYAT_KAYNAKLARI sırasıyla; test denetler)
FIYAT_ONCELIGI_SQL = "CASE kaynak WHEN 'elle' THEN 0 WHEN 'tefas_dosya' THEN 1 WHEN 'binance' THEN 2 WHEN 'evds' THEN 3 END"
# Dosyadan ya da piyasadan yüklenen kaynaklar ve fiyatlayabildikleri varlık türü
PIYASA_KAYNAKLARI = {"tefas_dosya": "fon", "binance": "kripto"}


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
        kod TEXT NOT NULL UNIQUE CHECK (kod IN ('STRATEJI', 'ACIL', 'PLAN_DISI')),
        ad TEXT NOT NULL,
        hedef_tutar_kurus INTEGER CHECK (hedef_tutar_kurus IS NULL OR hedef_tutar_kurus > 0)
    ) STRICT""",
    # Ayak: stratejinin varlık sınıfı (gram_altin, sp500 ...). Yeni ayak tek kayıttır, şema değişmez.
    """CREATE TABLE ayaklar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod GLOB '[a-z]*' AND kod NOT GLOB '*[^a-z0-9_]*'),
        ad TEXT NOT NULL CHECK (length(trim(ad)) > 0)
    ) STRICT""",
    """CREATE TABLE varliklar (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL UNIQUE
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod NOT GLOB '*[^A-Za-z0-9_]*'),
        ad TEXT NOT NULL CHECK (length(trim(ad)) > 0),
        tur TEXT NOT NULL CHECK (tur IN ('metal', 'fon', 'tl', 'kripto')),
        birim TEXT NOT NULL CHECK (birim IN ('gram', 'pay', 'TL', 'adet')),
        ayak_id INTEGER REFERENCES ayaklar(id),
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
    # Strateji: bir tarihte geçerli olan, başlangıcı o tarihe eşit ya da önce olan en son stratejidir.
    # Kimliği başlangıç tarihidir; kod tekrar edebilir (P10 -> P7 -> P10). Bitiş tarihi saklanmaz.
    """CREATE TABLE stratejiler (
        id INTEGER PRIMARY KEY,
        kod TEXT NOT NULL
            CHECK (length(kod) BETWEEN 1 AND 30 AND kod NOT GLOB '*[^A-Za-z0-9_]*'),
        ad TEXT NOT NULL CHECK (length(trim(ad)) > 0),
        baslangic_tarihi TEXT NOT NULL UNIQUE """ + _t("baslangic_tarihi") + """,
        aciklama TEXT,
        kayit_zamani TEXT NOT NULL """ + _z("kayit_zamani") + """
    ) STRICT""",
    # Toplam = 10000 kuralı için "mühürleme": aynı işlemde önce hedefler, sonra strateji satırı
    # eklenir. strateji_id yabancı anahtarı ertelenmiş olduğu için strateji satırı henüz yokken
    # hedefler eklenebilir (denetim COMMIT anında). Strateji satırı eklenince toplam denetlenir;
    # ondan sonra hedef eklenemez, değiştirilemez, strateji durdukça silinemez.
    """CREATE TABLE strateji_hedefleri (
        strateji_id INTEGER NOT NULL REFERENCES stratejiler(id) DEFERRABLE INITIALLY DEFERRED,
        ayak_id INTEGER NOT NULL REFERENCES ayaklar(id),
        agirlik_bp INTEGER NOT NULL CHECK (agirlik_bp BETWEEN 1 AND 10000),
        PRIMARY KEY (strateji_id, ayak_id)
    ) STRICT""",
    "CREATE INDEX ix_bacak_hesap ON islem_bacaklari(hesap_id)",
    "CREATE INDEX ix_bacak_islem ON islem_bacaklari(islem_id)",
    "CREATE INDEX ix_islem_tarih ON islemler(tarih)",
    "CREATE INDEX ix_fiyat_varlik_tarih ON fiyatlar(varlik_id, tarih)",
    "CREATE INDEX ix_varlik_ayak ON varliklar(ayak_id)",
    "CREATE INDEX ix_hedef_ayak ON strateji_hedefleri(ayak_id)",
    """CREATE TRIGGER islemler_guncellenemez BEFORE UPDATE ON islemler
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER islemler_silinemez BEFORE DELETE ON islemler
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER bacaklar_guncellenemez BEFORE UPDATE ON islem_bacaklari
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER bacaklar_silinemez BEFORE DELETE ON islem_bacaklari
       BEGIN SELECT RAISE(ABORT, 'işlemler değiştirilemez; IPTAL kullanın'); END""",
    """CREATE TRIGGER strateji_toplami AFTER INSERT ON stratejiler
       WHEN (SELECT COALESCE(SUM(agirlik_bp), 0) FROM strateji_hedefleri WHERE strateji_id = NEW.id) <> 10000
       BEGIN SELECT RAISE(ABORT, 'strateji hedeflerinin toplamı 10000 baz puan olmalı'); END""",
    # INSERT OR REPLACE, var olan satırı silip yeniden yazar ve DELETE/UPDATE tetikleyicilerini
    # çalıştırmaz; aynı id ya da başlangıç tarihiyle eklemeyi baştan reddetmek bu yolu kapatır
    """CREATE TRIGGER strateji_uzerine_yazilamaz BEFORE INSERT ON stratejiler
       WHEN EXISTS (SELECT 1 FROM stratejiler WHERE id = NEW.id OR baslangic_tarihi = NEW.baslangic_tarihi)
       BEGIN SELECT RAISE(ABORT, 'var olan strateji üzerine yazılamaz'); END""",
    """CREATE TRIGGER stratejiler_guncellenemez BEFORE UPDATE ON stratejiler
       BEGIN SELECT RAISE(ABORT, 'stratejiler değiştirilemez; yeni strateji ekleyin'); END""",
    # Yerel tarih: Python tarafındaki date.today() ile aynı günü verir
    """CREATE TRIGGER baslamis_strateji_silinemez BEFORE DELETE ON stratejiler
       WHEN OLD.baslangic_tarihi <= date('now', 'localtime')
       BEGIN SELECT RAISE(ABORT, 'başlamış strateji silinemez'); END""",
    """CREATE TRIGGER hedef_sonradan_eklenemez BEFORE INSERT ON strateji_hedefleri
       WHEN EXISTS (SELECT 1 FROM stratejiler WHERE id = NEW.strateji_id)
       BEGIN SELECT RAISE(ABORT, 'kaydedilmiş stratejiye hedef eklenemez'); END""",
    """CREATE TRIGGER hedefler_guncellenemez BEFORE UPDATE ON strateji_hedefleri
       BEGIN SELECT RAISE(ABORT, 'strateji hedefleri değiştirilemez'); END""",
    """CREATE TRIGGER hedef_strateji_varken_silinemez BEFORE DELETE ON strateji_hedefleri
       WHEN EXISTS (SELECT 1 FROM stratejiler WHERE id = OLD.strateji_id)
       BEGIN SELECT RAISE(ABORT, 'strateji hedefleri silinemez; önce strateji silinir'); END""",
    """CREATE TRIGGER ayak_kodu_degismez BEFORE UPDATE OF kod ON ayaklar
       BEGIN SELECT RAISE(ABORT, 'ayak kodu değiştirilemez'); END""",
    """CREATE TRIGGER kullanilan_varligin_ayagi_degismez BEFORE UPDATE OF ayak_id ON varliklar
       WHEN EXISTS (SELECT 1 FROM hesaplar WHERE varlik_id = OLD.id)
       BEGIN SELECT RAISE(ABORT, 'hesabı olan varlığın ayağı değiştirilemez'); END""",
    """CREATE TRIGGER strateji_kovasi_ayak_ister BEFORE INSERT ON hesaplar
       WHEN NEW.kova_id = (SELECT id FROM kovalar WHERE kod = 'STRATEJI')
        AND (SELECT ayak_id FROM varliklar WHERE id = NEW.varlik_id) IS NULL
       BEGIN SELECT RAISE(ABORT, 'strateji kovasına yalnızca bir ayağa bağlı varlık konur'); END""",
    """CREATE TRIGGER strateji_kovasi_ayak_ister_guncelleme BEFORE UPDATE OF kova_id, varlik_id ON hesaplar
       WHEN NEW.kova_id = (SELECT id FROM kovalar WHERE kod = 'STRATEJI')
        AND (SELECT ayak_id FROM varliklar WHERE id = NEW.varlik_id) IS NULL
       BEGIN SELECT RAISE(ABORT, 'strateji kovasına yalnızca bir ayağa bağlı varlık konur'); END""",
]

# 3c öncesi sürüm-1 şemasında olmayan tablolar; biri eksikse veritabanı bu kodla açılmaz
GEREKLI_TABLOLAR = ("ayaklar", "stratejiler", "strateji_hedefleri")

# Kurulumda eklenen genel kayıtlar. Kurumlar, hesaplar, kripto varlıkları ve
# kova hedef tutarları kişisel olduğu için burada yoktur; kullanıcı girer.
BASLANGIC_KOVALARI = [(kod, KOVA_ADLARI[kod]) for kod in KOVA_KODLARI]
# Kurulumda P10'un ayakları bu adlarla eklenir (config.py'deki P10 sırasıyla)
AYAK_ADLARI = {"gram_altin": "Gram altın", "sp500": "S&P 500", "bist100": "BIST 100", "tl_mevduat": "TL mevduat"}
# (kod, başlangıç tarihi). Ağırlıklar ve ad config.PORTFOYLER["P10"]'dan okunur.
BASLANGIC_STRATEJISI = ("P10", "2026-01-01")
BASLANGIC_STRATEJI_ACIKLAMASI = "Kurulumda eklendi; ağırlıklar config.py P10 tanımından"
# Son eleman ayak kodudur; eklenirken ayaklar tablosundaki id'ye çevrilir
BASLANGIC_VARLIKLARI = [
    ("gram_altin", "Gram altın", "metal", "gram", "gram_altin"),
    ("gram_gumus", "Gram gümüş", "metal", "gram", None),
    ("TMG", "İş Portföy Yabancı Hisse Senedi Fonu", "fon", "pay", "sp500"),
    ("DZE", "Deniz Portföy BIST 100 Endeksi Hisse Senedi Fonu", "fon", "pay", "bist100"),
    ("TL", "Türk lirası", "tl", "TL", "tl_mevduat"),
]

# ---------------------------------------------------------------------------
# Şema (sürüm 2)
# ---------------------------------------------------------------------------
# INSERT OR REPLACE (ve REPLACE INTO) çakışan satırı silip yeniden yazar. Bu sırada DELETE ve
# UPDATE tetikleyicileri çalışmaz; aynı id yeniden yazıldığı için yabancı anahtar denetimi de
# durdurmaz. UPDATE ya da DELETE yasağı olan tablolarda var olan satırla çakışan eklemeyi BEFORE
# INSERT tetikleyicisi baştan reddeder. Bilinen sınır: id verilmeyen eklemede SQLite NEW.id'yi -1
# yapar; elle id = -1 olan satır eklenirse o tabloya id'siz ekleme reddedilir (uygulama eksi id yazmaz).
SEMA_2 = [
    """CREATE TRIGGER islem_uzerine_yazilamaz BEFORE INSERT ON islemler
       WHEN EXISTS (SELECT 1 FROM islemler WHERE id = NEW.id
                    OR (NEW.iptal_edilen_islem_id IS NOT NULL
                        AND iptal_edilen_islem_id = NEW.iptal_edilen_islem_id))
       BEGIN SELECT RAISE(ABORT, 'var olan işlem üzerine yazılamaz; IPTAL kullanın'); END""",
    """CREATE TRIGGER bacak_uzerine_yazilamaz BEFORE INSERT ON islem_bacaklari
       WHEN EXISTS (SELECT 1 FROM islem_bacaklari WHERE id = NEW.id
                    OR (islem_id = NEW.islem_id AND hesap_id = NEW.hesap_id))
       BEGIN SELECT RAISE(ABORT, 'var olan işlem bacağı üzerine yazılamaz; IPTAL kullanın'); END""",
    # Yalnızca id: aynı kodla yeni id izinli bir silmeye denktir ve normal eklemede "UNIQUE" mesajı korunur
    """CREATE TRIGGER varlik_uzerine_yazilamaz BEFORE INSERT ON varliklar
       WHEN EXISTS (SELECT 1 FROM varliklar WHERE id = NEW.id)
       BEGIN SELECT RAISE(ABORT, 'var olan varlık üzerine yazılamaz'); END""",
    """CREATE TRIGGER ayak_uzerine_yazilamaz BEFORE INSERT ON ayaklar
       WHEN EXISTS (SELECT 1 FROM ayaklar WHERE id = NEW.id)
       BEGIN SELECT RAISE(ABORT, 'var olan ayak üzerine yazılamaz'); END""",
    # Aşağıdaki UPDATE yasağı REPLACE ile (aynı id, başka varlık) atlatılamasın
    """CREATE TRIGGER hesap_uzerine_yazilamaz BEFORE INSERT ON hesaplar
       WHEN EXISTS (SELECT 1 FROM hesaplar WHERE id = NEW.id)
       BEGIN SELECT RAISE(ABORT, 'var olan hesap üzerine yazılamaz'); END""",
    # İşlemi olan hesabın varlığı ya da kurumu değişirse geçmiş miktarlar başka varlığa ait görünür
    # (FIFO ve değerleme bozulur). Değer aynı kalıyorsa UPDATE serbesttir.
    """CREATE TRIGGER islemli_hesabin_varligi_degismez BEFORE UPDATE OF varlik_id, kurum_id ON hesaplar
       WHEN (NEW.varlik_id IS NOT OLD.varlik_id OR NEW.kurum_id IS NOT OLD.kurum_id)
        AND EXISTS (SELECT 1 FROM islem_bacaklari WHERE hesap_id = OLD.id)
       BEGIN SELECT RAISE(ABORT, 'işlemi olan hesabın varlığı ve kurumu değiştirilemez'); END""",
]

# ---------------------------------------------------------------------------
# Şema (sürüm 3)
# ---------------------------------------------------------------------------
# Fiyat kaynağına 'binance' eklenir. SQLite CHECK kısıtını değiştirmeyi desteklemediği için fiyatlar,
# belgelenen sırayla yeniden kurulur: yeni tablo -> kopyalama -> eski tabloyu silme -> yeni tablonun adını
# değiştirme. fiyatlar'a başvuran tablo ya da tetikleyici yoktur (veritabani_dogrulama denetler); id'ler
# aynen taşınır. Dış piyasa kodları (TEFAS fon kodu, Binance taban varlığı) ayrı tabloda tutulur; böylece
# varliklar tablosu değişmez. piyasa_kodlari'na REPLACE kapatma tetikleyicisi gerekmez: eşleme geçmiş veri
# değildir, uygulama REPLACE kullanmaz, değişiklik DELETE + INSERT ile tek işlemde yapılır.
SEMA_3 = [
    """CREATE TABLE fiyatlar_yeni (
        id INTEGER PRIMARY KEY,
        varlik_id INTEGER NOT NULL REFERENCES varliklar(id),
        tarih TEXT NOT NULL """ + _t("tarih") + """,
        fiyat_e8 INTEGER NOT NULL CHECK (fiyat_e8 > 0),
        kaynak TEXT NOT NULL CHECK (kaynak IN ('elle', 'tefas_dosya', 'binance', 'evds')),
        kaynak_ayrinti TEXT,
        dosya_sha256 TEXT CHECK (dosya_sha256 IS NULL OR length(dosya_sha256) = 64),
        eklenme_zamani TEXT NOT NULL """ + _z("eklenme_zamani") + """,
        UNIQUE (varlik_id, tarih, kaynak)
    ) STRICT""",
    """INSERT INTO fiyatlar_yeni (id, varlik_id, tarih, fiyat_e8, kaynak, kaynak_ayrinti, dosya_sha256,
                                  eklenme_zamani)
       SELECT id, varlik_id, tarih, fiyat_e8, kaynak, kaynak_ayrinti, dosya_sha256, eklenme_zamani
       FROM fiyatlar ORDER BY id""",
    "DROP TABLE fiyatlar",
    "ALTER TABLE fiyatlar_yeni RENAME TO fiyatlar",
    "CREATE INDEX ix_fiyat_varlik_tarih ON fiyatlar(varlik_id, tarih)",
    # Varlık başına en çok bir dış kod; aynı kaynakta aynı kod iki varlığa bağlanamaz
    """CREATE TABLE piyasa_kodlari (
        varlik_id INTEGER PRIMARY KEY REFERENCES varliklar(id),
        kaynak TEXT NOT NULL CHECK (kaynak IN ('tefas_dosya', 'binance')),
        kod TEXT NOT NULL CHECK (length(kod) BETWEEN 2 AND 20 AND kod NOT GLOB '*[^A-Z0-9]*'),
        UNIQUE (kaynak, kod)
    ) STRICT""",
]

# (sürüm, açıklama, ifadeler)
GOCLER = [
    (1, "İlk şema", SEMA_1),
    (2, "INSERT OR REPLACE ile üzerine yazma kapatıldı; işlemi olan hesabın varlığı ve kurumu sabit", SEMA_2),
    (3, "Fiyat kaynağına binance eklendi; piyasa kodları tablosu", SEMA_3),
]
SEMA_SURUMU = GOCLER[-1][0]

_TETIKLEYICI_DESENI = re.compile(r"^\s*CREATE\s+TRIGGER\s+([A-Za-z_][A-Za-z0-9_]*)\s")
_TABLO_OLUSTUR = re.compile(r"^\s*CREATE\s+TABLE\s+([A-Za-z_][A-Za-z0-9_]*)\s")
_TABLO_SIL = re.compile(r"^\s*DROP\s+TABLE\s+([A-Za-z_][A-Za-z0-9_]*)\s*$")
_TABLO_ADI_DEGISTIR = re.compile(r"^\s*ALTER\s+TABLE\s+([A-Za-z_][A-Za-z0-9_]*)\s+RENAME\s+TO\s+"
                                 r"([A-Za-z_][A-Za-z0-9_]*)\s*$")


def beklenen_tablolar(surum):
    """Verilen şema sürümünde bulunması gereken tablo adları (göç metinlerinden çıkarılır).

    CREATE TABLE ekler, DROP TABLE çıkarır, ALTER TABLE ... RENAME TO adı değiştirir.
    """
    adlar = []
    for goc_surum, _, ifadeler in GOCLER:
        if goc_surum > surum:
            continue
        for ifade in ifadeler:
            if eslesme := _TABLO_OLUSTUR.match(ifade):
                adlar.append(eslesme.group(1))
            elif eslesme := _TABLO_SIL.match(ifade):
                adlar.remove(eslesme.group(1))
            elif eslesme := _TABLO_ADI_DEGISTIR.match(ifade):
                adlar[adlar.index(eslesme.group(1))] = eslesme.group(2)
    return adlar


def beklenen_tetikleyiciler(surum):
    """Verilen şema sürümünde bulunması gereken tetikleyici adları (göç metinlerinden çıkarılır)."""
    adlar = []
    for goc_surum, _, ifadeler in GOCLER:
        if goc_surum > surum:
            continue
        for ifade in ifadeler:
            eslesme = _TETIKLEYICI_DESENI.match(ifade)
            if eslesme:
                adlar.append(eslesme.group(1))
    return adlar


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
    # Önce kendi sürümüne göre uyumluluk: 3c öncesi ya da eksik şemada "kur çalıştırın" yanıltıcı olurdu.
    # Sürüm 0 (boş dosya) kur ile kurulabilir; ona aşağıdaki "kur" mesajı verilir.
    sorun = sema_sorunu(baglanti, surum) if surum > 0 else None
    if sorun:
        baglanti.close()
        raise VeritabaniHatasi(f"{yol}: {sorun}. Bu kodla açılamaz.")
    if surum < SEMA_SURUMU:
        baglanti.close()
        raise VeritabaniHatasi(
            f"Veritabanı şema sürümü {surum}, beklenen {SEMA_SURUMU}. Önce yedek alın, sonra 'islem_ekle.py kur'."
        )
    return baglanti


def sema_sorunu(baglanti, surum=None):
    """Şema, sürümünün gerektirdiği tablo ve tetikleyicilere sahip değilse nedenini döndürür; uyumluysa None.

    Tablo eksikse 3c öncesi şemadır. Tetikleyici eksikse veritabanı elle değiştirilmiş olabilir.
    surum verilmezse veritabanından okunur. Tetikleyici adları kişisel veri değildir.
    """
    if surum is None:
        surum = surum_oku(baglanti)
    adlar = {(r[0], r[1]) for r in baglanti.execute(
        "SELECT type, name FROM sqlite_master WHERE type IN ('table', 'trigger')")}
    if any(("table", tablo) not in adlar for tablo in GEREKLI_TABLOLAR):
        return "3c öncesi şemayla kurulmuş (strateji tabloları yok)"
    eksik_tablo = [ad for ad in beklenen_tablolar(surum) if ("table", ad) not in adlar]
    if eksik_tablo:
        return (f"şema eksik: {', '.join(eksik_tablo)} tablosu yok; veritabanı elle değiştirilmiş olabilir, "
                "sağlam bir yedekten geri yükleyin")
    eksik = [ad for ad in beklenen_tetikleyiciler(surum) if ("trigger", ad) not in adlar]
    if eksik:
        return (f"şema eksik: {', '.join(eksik)} tetikleyicisi yok; veritabanı elle değiştirilmiş olabilir, "
                "sağlam bir yedekten geri yükleyin")
    return None


def sema_uyumlu_mu(baglanti, surum=None):
    """Veritabanında GEREKLI_TABLOLAR ve sürümün tetikleyicilerinin hepsi var mı (bkz. sema_sorunu)."""
    return sema_sorunu(baglanti, surum) is None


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


def agirlik_bp(agirliklar):
    """config.py'deki ondalık ağırlıkları baz puana çevirir; yuvarlama yapmaz.

    Bir ağırlık tam baz puana denk gelmiyorsa (1/3 gibi) ya da toplam 10000 değilse
    VeritabaniHatasi verir.
    """
    sonuc = {}
    for ayak, agirlik in agirliklar.items():
        bp = Decimal(str(agirlik)) * AGIRLIK_TOPLAMI
        if bp != bp.to_integral_value() or bp <= 0:
            raise VeritabaniHatasi(f"{ayak} ağırlığı ({agirlik}) tam baz puana denk gelmiyor.")
        sonuc[ayak] = int(bp)
    if sum(sonuc.values()) != AGIRLIK_TOPLAMI:
        raise VeritabaniHatasi(f"Ağırlıkların toplamı {sum(sonuc.values())} baz puan; {AGIRLIK_TOPLAMI} olmalı.")
    return sonuc


def _baslangic_kayitlari(baglanti):
    """Kurulumda kovaları, P10 ayaklarını, genel varlıkları ve P10 stratejisini ekler.

    Açık bir yazma işleminin içinde çağrılır. Strateji hedefleri strateji satırından önce
    eklenir (ertelenmiş yabancı anahtar, bkz. strateji_hedefleri tablosu).
    """
    kod, baslangic = BASLANGIC_STRATEJISI
    tanim = PORTFOYLER[kod]
    hedefler = agirlik_bp(tanim["agirliklar"])
    eksik = [ayak for ayak in hedefler if ayak not in AYAK_ADLARI]
    if eksik:
        raise VeritabaniHatasi(f"Ayak adı tanımlı değil: {', '.join(eksik)} (veritabani.AYAK_ADLARI).")
    baglanti.executemany("INSERT INTO kovalar (kod, ad) VALUES (?, ?)", BASLANGIC_KOVALARI)
    baglanti.executemany("INSERT INTO ayaklar (kod, ad) VALUES (?, ?)", [(a, AYAK_ADLARI[a]) for a in hedefler])
    baglanti.executemany(
        "INSERT INTO varliklar (kod, ad, tur, birim, ayak_id) "
        "VALUES (?, ?, ?, ?, (SELECT id FROM ayaklar WHERE kod = ?))",
        BASLANGIC_VARLIKLARI,
    )
    strateji_id = 1
    baglanti.executemany(
        "INSERT INTO strateji_hedefleri (strateji_id, ayak_id, agirlik_bp) "
        "VALUES (?, (SELECT id FROM ayaklar WHERE kod = ?), ?)",
        [(strateji_id, ayak, bp) for ayak, bp in hedefler.items()],
    )
    baglanti.execute(
        "INSERT INTO stratejiler (id, kod, ad, baslangic_tarihi, aciklama, kayit_zamani) VALUES (?, ?, ?, ?, ?, ?)",
        (strateji_id, kod, tanim["ad"], baslangic, BASLANGIC_STRATEJI_ACIKLAMASI, utc_simdi()),
    )


def _goc_uygula(baglanti, surum, aciklama, ifadeler):
    """Tek bir göçü ve sürüm kaydını aynı işlem içinde uygular.

    Göçten sonra, aynı işlemin içinde yabancı anahtar denetimi çalışır; ihlal varsa göç geri alınır.
    """
    with yazma_islemi(baglanti):
        for ifade in ifadeler:
            baglanti.execute(ifade)
        if surum == 1:
            _baslangic_kayitlari(baglanti)
        ihlal = baglanti.execute("PRAGMA foreign_key_check").fetchall()
        if ihlal:
            raise VeritabaniHatasi(
                f"Göç {surum}: yabancı anahtar denetimi {len(ihlal)} satırda başarısız; göç uygulanmadı, "
                "veriye dokunulmadı. Veritabanı uygulama dışında değiştirilmiş olabilir."
            )
        baglanti.execute(
            "INSERT INTO sema_surumu (surum, uygulama_zamani, aciklama) VALUES (?, ?, ?)",
            (surum, utc_simdi(), aciklama),
        )


def kur(yol, hedef_surum=None):
    """Veritabanını oluşturur ya da bekleyen göçleri uygular.

    Var olan bir veritabanının üzerine yazmaz. Var olan dosyanın şeması kendi sürümüne uymuyorsa
    (3c öncesi ya da eksik tetikleyici) göç uygulamadan durur. Her göç kendi işleminde uygulanır;
    biri hata verirse o göç tamamen geri alınır. Döndürdüğü metin yapılanı anlatır.
    hedef_surum yalnızca testlerde verilir (eski sürümlü veritabanı kurmak için).
    """
    hedef = SEMA_SURUMU if hedef_surum is None else hedef_surum
    if not 1 <= hedef <= SEMA_SURUMU:
        raise VeritabaniHatasi(f"Hedef şema sürümü 1 ile {SEMA_SURUMU} arasında olmalı.")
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
        if surum > 0:
            sorun = sema_sorunu(baglanti, surum)
            if sorun:
                raise VeritabaniHatasi(f"{yol}: {sorun}. Göç uygulanmadı, veriye dokunulmadı.")
        uygulanan = []
        for goc_surum, aciklama, ifadeler in GOCLER:
            if surum < goc_surum <= hedef:
                _goc_uygula(baglanti, goc_surum, aciklama, ifadeler)
                uygulanan.append(goc_surum)
        if uygulanan:
            sorun = sema_sorunu(baglanti)
            if sorun:
                raise VeritabaniHatasi(f"{yol}: göçten sonra {sorun}.")
    finally:
        baglanti.close()
    if not uygulanan:
        return f"Veritabanı zaten güncel (şema sürümü {surum})."
    if yeni or surum == 0:
        return f"Veritabanı oluşturuldu: {yol} (şema sürümü {uygulanan[-1]})."
    return f"Göç uygulandı: sürüm {surum} -> {uygulanan[-1]}."


# ---------------------------------------------------------------------------
# Sayı ve tarih dönüşümleri
# ---------------------------------------------------------------------------

# \d yerine [0-9]: \d Unicode rakamlarını da kabul eder ("٣" -> 3, "１２" -> 12)
_SAYI_DESENI = re.compile(r"^([0-9]+)(?:,([0-9]+))?$")
_TARIH_DESENI = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
# Noktası binlik ayırıcı gibi duran girdi ("2.926", "1.234.567", "1.234,56"); yalnızca iletiyi seçer
_BINLIK_DESENI = re.compile(r"^[0-9]{1,3}(\.[0-9]{3})+(,[0-9]+)?$")


def _nokta_iletisi(metin):
    """Noktalı girdinin hata iletisi. Binlik desenine uyan girdide iki okumayı da gösterir.

    Gerekçe: Binance gibi ekranlarda "2.926" 2926 demektir; yalnızca "virgül kullanın" denirse kullanıcı
    2,926 yazıp fiyatı 1000 kat küçük girebilir. Kabul ya da ret kararını değiştirmez.
    """
    if _BINLIK_DESENI.match(metin):
        binlik = metin.replace(".", "")
        if metin.count(".") == 1 and "," not in metin:
            secenek = f"Binlikse {binlik}, ondalıksa {metin.replace('.', ',')} yazın."
        else:
            secenek = f"Binlikse {binlik} yazın."
        return f"'{metin}': Nokta binlik ayırıcı gibi görünüyor. {secenek}"
    return f"'{metin}': ondalık ayırıcı olarak virgül kullanın, nokta kullanmayın (örnek: 2,75)."


def ondalik_coz(metin, ondalik):
    """Virgüllü pozitif ondalık metni 10^ondalik ölçekli tam sayıya çevirir.

    Kurallar: ondalık ayırıcı virgüldür; nokta, binlik ayırıcı, işaret ve boşluk
    kabul edilmez; fazla ondalık yuvarlanmaz, reddedilir.
    """
    metin = (metin or "").strip()
    if "." in metin:
        raise GirdiHatasi(_nokta_iletisi(metin))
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
