"""Hypothesis f: INSERT OR REPLACE ile üzerine yazma (ci_plan 10.5), geçici veritabanında.

f1: REPLACE'e kapalı her tabloda, rastgele seçilen var olan bir satırın üzerine INSERT OR REPLACE ile yazma
    reddedilir. Yeni değerler sütunun tipine ve CHECK kısıtlarına uygundur. Anahtar ya aynı birincil anahtardır
    ya da aynı UNIQUE anahtar + yeni id'dir (yalnızca DELETE yasağı olan tablolarda). Yabancı anahtar denetimi
    açık ve kapalı denenir. Değerlerin aynen yeniden yazılması da denenir. Döküm hiçbir durumda değişmez.
f2: BEFORE UPDATE ya da BEFORE DELETE tetikleyicisi olan tablolar, sabit KAPALI_TABLOLAR listesine eşittir ve
    hepsinde BEFORE INSERT tetikleyicisi vardır. Yarın böyle bir tetikleyiciyle yeni tablo eklenip REPLACE
    koruması unutulursa test kırmızıya döner.

Tablo ve sütun adları yalnızca bu dosyadaki sabit metinlerden gelir; sqlite_master'dan okunan ad sorguya
eklenmez. Sayılar ve adlar uydurmadır.
"""

import os
import re
import shutil
import sqlite3
import tempfile
from datetime import date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

import portfoy_kayit as pk
import veritabani as vt
from portfoy_kayit import Bacak

BUGUN = date(2026, 11, 10)
KARAR = "kendi_kararim"

KAPALI_TABLOLAR = ("islemler", "islem_bacaklari", "varliklar", "ayaklar", "hesaplar", "stratejiler",
                   "strateji_hedefleri")
BEKLENEN_MESAJ = {tablo: "üzerine yazılamaz" for tablo in KAPALI_TABLOLAR}
BEKLENEN_MESAJ["strateji_hedefleri"] = "eklenemez"

# Değerlerin aynen yeniden yazılması (sabit metinler)
AYNEN = {
    "islemler": "INSERT OR REPLACE INTO islemler SELECT * FROM islemler WHERE rowid = ?",
    "islem_bacaklari": "INSERT OR REPLACE INTO islem_bacaklari SELECT * FROM islem_bacaklari WHERE rowid = ?",
    "varliklar": "INSERT OR REPLACE INTO varliklar SELECT * FROM varliklar WHERE rowid = ?",
    "ayaklar": "INSERT OR REPLACE INTO ayaklar SELECT * FROM ayaklar WHERE rowid = ?",
    "hesaplar": "INSERT OR REPLACE INTO hesaplar SELECT * FROM hesaplar WHERE rowid = ?",
    "stratejiler": "INSERT OR REPLACE INTO stratejiler SELECT * FROM stratejiler WHERE rowid = ?",
    "strateji_hedefleri": "INSERT OR REPLACE INTO strateji_hedefleri SELECT * FROM strateji_hedefleri WHERE rowid = ?",
}
# Satır sayma ve rowid listesi (sabit metinler)
ROWID = {
    "islemler": "SELECT rowid FROM islemler",
    "islem_bacaklari": "SELECT rowid FROM islem_bacaklari",
    "varliklar": "SELECT rowid FROM varliklar",
    "ayaklar": "SELECT rowid FROM ayaklar",
    "hesaplar": "SELECT rowid FROM hesaplar",
    "stratejiler": "SELECT rowid FROM stratejiler",
    "strateji_hedefleri": "SELECT rowid FROM strateji_hedefleri",
}
SQL_ISLEM = ("INSERT OR REPLACE INTO islemler (id, tarih, tur, karar_kaynagi, iptal_edilen_islem_id, aciklama, "
             "kayit_zamani) VALUES (?, ?, ?, ?, ?, ?, ?)")
SQL_BACAK = ("INSERT OR REPLACE INTO islem_bacaklari (id, islem_id, hesap_id, miktar_e8, tutar_kurus, masraf_kurus, "
             "vergi_kurus) VALUES (?, ?, ?, ?, ?, ?, ?)")
SQL_VARLIK = "INSERT OR REPLACE INTO varliklar (id, kod, ad, tur, birim, ayak_id) VALUES (?, ?, ?, ?, ?, ?)"
SQL_AYAK = "INSERT OR REPLACE INTO ayaklar (id, kod, ad) VALUES (?, ?, ?)"
SQL_HESAP = ("INSERT OR REPLACE INTO hesaplar (id, kod, kurum_id, varlik_id, kova_id, tur, acilis_tarihi, "
             "kapanis_tarihi, aciklama) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")
SQL_STRATEJI = ("INSERT OR REPLACE INTO stratejiler (id, kod, ad, baslangic_tarihi, aciklama, kayit_zamani) "
                "VALUES (?, ?, ?, ?, ?, ?)")
SQL_HEDEF = "INSERT OR REPLACE INTO strateji_hedefleri (strateji_id, ayak_id, agirlik_bp) VALUES (?, ?, ?)"


def _dokum(yol):
    b = sqlite3.connect(yol)
    try:
        return list(b.iterdump())
    finally:
        b.close()


@pytest.fixture(scope="session")
def sablon(tmp_path_factory):
    """Sürüm 2 veritabanı: iki kurum, beş hesap, alış, satış, aktarım, IPTAL ve ikinci bir strateji.

    Döndürür: (yol, döküm, bilgi). bilgi, değer üretiminde kullanılan id listeleridir. Bağlantı kapalı.
    """
    yol = str(tmp_path_factory.mktemp("replace") / "sablon.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "banka_a", "Banka A")
        pk.kurum_ekle(b, "banka_b", "Banka B")
        pk.ayak_ekle(b, "dolar", "Dolar")
        pk.varlik_ekle(b, "XKR", "Uydurma kripto", "kripto", "adet")
        for kod, kurum, varlik, kova, tur in [
            ("a_tl", "banka_a", "TL", None, "vadesiz"),
            ("b_tl", "banka_b", "TL", "ACIL", "katilma"),
            ("a_altin", "banka_a", "gram_altin", "STRATEJI", "altin_hesabi"),
            ("a_gumus", "banka_a", "gram_gumus", "PLAN_DISI", "altin_hesabi"),
            ("a_tmg", "banka_a", "TMG", "STRATEJI", "fon"),
        ]:
            pk.hesap_ekle(b, kod, kurum, varlik, kova, tur, "2026-01-01", bugun=BUGUN)
        tl = vt.KURUS_BASINA_MIKTAR
        pk.islem_kaydet(b, "2026-01-01", "ACILIS", [Bacak("a_tl", 10**9 * tl), Bacak("a_gumus", 10**10)],
                        bugun=BUGUN)
        pk.islem_kaydet(b, "2026-02-01", "ALIS", [Bacak("a_tl", -500_000 * tl), Bacak("a_altin", 2 * 10**8, 500_000)],
                        KARAR, bugun=BUGUN)
        pk.islem_kaydet(b, "2026-02-02", "ALIS", [Bacak("a_tl", -300_000 * tl), Bacak("a_tmg", 10**11, 300_000)],
                        KARAR, bugun=BUGUN)
        aktarim = pk.islem_kaydet(b, "2026-03-01", "AKTARIM", [Bacak("a_tl", -100_000 * tl),
                                                                Bacak("b_tl", 100_000 * tl)], KARAR, bugun=BUGUN)
        pk.islem_kaydet(b, "2026-04-01", "SATIS", [Bacak("a_altin", -10**8, 260_000), Bacak("a_tl", 260_000 * tl)],
                        KARAR, bugun=BUGUN)
        pk.islem_iptal(b, aktarim["islem_id"])
        pk.strateji_ekle(b, "X", "Uydurma strateji", "2027-01-01",
                         {"gram_altin": 4000, "sp500": 3000, "dolar": 3000}, bugun=BUGUN)

        def liste(sql):
            return [tuple(r) if len(r) > 1 else r[0] for r in b.execute(sql)]

        bilgi = {
            "kurum": liste("SELECT id FROM kurumlar"),
            "varlik": liste("SELECT id, tur, ayak_id FROM varliklar"),
            "ayak": liste("SELECT id FROM ayaklar"),
            "kova": liste("SELECT id, kod FROM kovalar"),
            "hesap": liste("SELECT id FROM hesaplar"),
            "islem": liste("SELECT id FROM islemler"),
            "iptal_edilen": liste("SELECT iptal_edilen_islem_id FROM islemler WHERE tur = 'IPTAL'"),
            "bacak": liste("SELECT id, islem_id, hesap_id FROM islem_bacaklari"),
            "strateji": liste("SELECT id, baslangic_tarihi FROM stratejiler"),
            "hedef": liste("SELECT strateji_id, ayak_id FROM strateji_hedefleri"),
            "rowid": {tablo: liste(sql) for tablo, sql in ROWID.items()},
        }
    finally:
        b.close()
    assert bilgi["iptal_edilen"] and len(bilgi["strateji"]) == 2
    assert all(bilgi["rowid"].values())
    return yol, _dokum(yol), bilgi


tarih = st.dates(date(2020, 1, 1), date(2030, 12, 31))
zaman = st.datetimes(datetime(2020, 1, 1), datetime(2030, 12, 31)).map(lambda z: z.strftime("%Y-%m-%dT%H:%M:%SZ"))
kucuk_kod = st.from_regex(r"\A[a-z][a-z0-9_]{0,29}\Z")
varlik_kodu = st.from_regex(r"\A[A-Za-z0-9_]{1,30}\Z")
ad = st.from_regex(r"\A[A-Za-zÇĞİÖŞÜçğıöşü][A-Za-zÇĞİÖŞÜçğıöşü ]{0,20}\Z")
aciklama = st.none() | ad


def _yeni_id(data, mevcut):
    """Yeni id: verilmez (SQLite atar) ya da var olanların üstünde bir sayı."""
    return data.draw(st.none() | st.integers(max(mevcut) + 1, max(mevcut) + 1000))


def _islemler(data, bilgi):
    ayni_unique = data.draw(st.booleans())
    if ayni_unique:
        # Aynı iptal_edilen_islem_id, yeni id: IPTAL kaydının örtük silinmesi (DELETE yasağı)
        return SQL_ISLEM, (_yeni_id(data, bilgi["islem"]), data.draw(tarih).isoformat(), "IPTAL", None,
                           data.draw(st.sampled_from(bilgi["iptal_edilen"])), data.draw(aciklama), data.draw(zaman))
    tur = data.draw(st.sampled_from(vt.ISLEM_TURLERI))
    karar = data.draw((st.none() if tur in vt.KARARSIZ_TURLER else st.nothing()) | st.sampled_from(vt.KARAR_KAYNAKLARI))
    iptal = data.draw(st.sampled_from(bilgi["islem"])) if tur == "IPTAL" else None
    return SQL_ISLEM, (data.draw(st.sampled_from(bilgi["islem"])), data.draw(tarih).isoformat(), tur, karar, iptal,
                       data.draw(aciklama), data.draw(zaman))


def _bacaklar(data, bilgi):
    bacak_id, islem_id, hesap_id = data.draw(st.sampled_from(bilgi["bacak"]))
    if data.draw(st.booleans()):
        # Aynı (islem_id, hesap_id), yeni id
        anahtar = (_yeni_id(data, [b[0] for b in bilgi["bacak"]]), islem_id, hesap_id)
    else:
        anahtar = (bacak_id, data.draw(st.sampled_from(bilgi["islem"])), data.draw(st.sampled_from(bilgi["hesap"])))
    miktar = data.draw(st.integers(-(10**15), 10**15).filter(bool))
    return SQL_BACAK, anahtar + (miktar, data.draw(st.none() | st.integers(0, 10**12)),
                                 data.draw(st.integers(0, 10**9)), data.draw(st.integers(0, 10**9)))


def _varliklar(data, bilgi):
    tur = data.draw(st.sampled_from(vt.VARLIK_TURLERI))
    birim = "TL" if tur == "tl" else data.draw(st.sampled_from([b for b in vt.BIRIMLER if b != "TL"]))
    return SQL_VARLIK, (data.draw(st.sampled_from([v[0] for v in bilgi["varlik"]])), data.draw(varlik_kodu),
                        data.draw(ad), tur, birim, data.draw(st.none() | st.sampled_from(bilgi["ayak"])))


def _ayaklar(data, bilgi):
    return SQL_AYAK, (data.draw(st.sampled_from(bilgi["ayak"])), data.draw(kucuk_kod), data.draw(ad))


def _hesaplar(data, bilgi):
    varlik_id, _, ayak_id = data.draw(st.sampled_from(bilgi["varlik"]))
    # Strateji kovasına yalnızca ayağı olan varlık (strateji_kovasi_ayak_ister'e de uygun değerler)
    kovalar = [k for k, kod in bilgi["kova"] if kod != vt.STRATEJI_KOVASI or ayak_id is not None]
    acilis = data.draw(tarih)
    kapanis = data.draw(st.none() | st.integers(0, 3000).map(lambda g: (acilis + timedelta(days=g)).isoformat()))
    return SQL_HESAP, (data.draw(st.sampled_from(bilgi["hesap"])), data.draw(kucuk_kod),
                       data.draw(st.sampled_from(bilgi["kurum"])), varlik_id,
                       data.draw(st.none() | st.sampled_from(kovalar)), data.draw(st.sampled_from(vt.HESAP_TURLERI)),
                       acilis.isoformat(), kapanis, data.draw(aciklama))


def _stratejiler(data, bilgi):
    strateji_id, baslangic = data.draw(st.sampled_from(bilgi["strateji"]))
    if data.draw(st.booleans()):
        # Aynı başlangıç tarihi, yeni id
        anahtar = (_yeni_id(data, [s[0] for s in bilgi["strateji"]]), baslangic)
    else:
        anahtar = (strateji_id, data.draw(tarih).isoformat())
    return SQL_STRATEJI, (anahtar[0], data.draw(varlik_kodu), data.draw(ad), anahtar[1], data.draw(aciklama),
                          data.draw(zaman))


def _hedefler(data, bilgi):
    strateji_id, ayak_id = data.draw(st.sampled_from(bilgi["hedef"]))
    return SQL_HEDEF, (strateji_id, ayak_id, data.draw(st.integers(1, vt.AGIRLIK_TOPLAMI)))


URETICILER = {
    "islemler": _islemler, "islem_bacaklari": _bacaklar, "varliklar": _varliklar, "ayaklar": _ayaklar,
    "hesaplar": _hesaplar, "stratejiler": _stratejiler, "strateji_hedefleri": _hedefler,
}


@given(st.data())
def test_f1_replace_ile_uzerine_yazma_reddedilir(sablon, data):
    yol_sablon, dokum_once, bilgi = sablon
    tablo = data.draw(st.sampled_from(KAPALI_TABLOLAR), label="tablo")
    fk_acik = data.draw(st.booleans(), label="yabancı anahtar açık")
    if data.draw(st.booleans(), label="değerler aynen"):
        sql, parametreler = AYNEN[tablo], (data.draw(st.sampled_from(bilgi["rowid"][tablo])),)
    else:
        sql, parametreler = URETICILER[tablo](data, bilgi)
    with tempfile.TemporaryDirectory(prefix="pt_replace_", ignore_cleanup_errors=True) as klasor:
        yol = os.path.join(klasor, "deneme.db")
        shutil.copyfile(yol_sablon, yol)
        b = vt.baglan(yol) if fk_acik else sqlite3.connect(yol, autocommit=True)
        try:
            assert b.execute("PRAGMA foreign_keys").fetchone()[0] == int(fk_acik)
            with pytest.raises(sqlite3.IntegrityError, match=BEKLENEN_MESAJ[tablo]):
                b.execute(sql, parametreler)
        finally:
            b.close()
        assert _dokum(yol) == dokum_once


def test_f2_guncelleme_ya_da_silme_yasagi_olan_tablolar_replacee_kapali(sablon):
    yol, _, _ = sablon
    b = sqlite3.connect(yol)
    try:
        tetikleyiciler = b.execute("SELECT tbl_name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()
    finally:
        b.close()
    yasakli = {t for t, sql in tetikleyiciler if re.search(r"\bBEFORE\s+(UPDATE|DELETE)\b", sql)}
    # Başka amaçlı BEFORE INSERT tetikleyicileri (strateji_kovasi_ayak_ister) sayılmaz
    ekleme = {t for t, sql in tetikleyiciler if re.search(r"\bBEFORE\s+INSERT\b", sql)
              and re.search(r"üzerine yazılamaz|hedef eklenemez", sql)}
    assert yasakli == set(KAPALI_TABLOLAR)
    assert set(KAPALI_TABLOLAR) <= ekleme
