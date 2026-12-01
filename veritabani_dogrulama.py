"""İşlem veritabanı doğrulaması.

Her test geçici bir klasörde yeni bir veritabanı kurar; gerçek veritabanına ve
data/ klasörüne dokunmaz. Sayılar uydurmadır, kişisel veri içermez.

1) Sayı ve tarih dönüşümleri
2) Kurulum, şema sürümü, yabancı anahtar
3) Örnek senaryo: elle hesaplanmış miktar, değer, kova, strateji ağırlığı, FIFO maliyet (plan 6.1)
4) Geçmiş tarihli durum (--tarih)
5) Reddedilmesi gereken kayıtlar ve kısıtlar (plan 6.2)
6) İptal, kâr payı ve vade bağlantısı, aktarımla maliyet taşıma
7) Geleceğe bakma testi (plan 6.4)
8) Şifreli yedek ve geri yükleme (plan 6.3). Parola her çalıştırmada secrets ile
   rastgele üretilir, koda ve diske yazılmaz. Yedekler yalnızca geçici klasöre yazılır;
   gerçek yedek klasörlerine (OneDrive) dokunulmaz.
9) Strateji geçişi (3c plan 7.2): iki stratejili senaryo, hedefte olmayan ayak, strateji yokken
   rapor, aynı kodla ikinci strateji, silme kuralları
10) Yeni para dağılımı (su doldurma): plan 5.3 örnekleri, sabit tohumlu rastgele durumlarda
    bağımsız kuruş kuruş yöntemle karşılaştırma
11) Komut satırı: --yeni-para, strateji-ekle geçmiş tarih onayı, strateji-liste, strateji-sil
12) Şema göçü 2 (ci_plan 10.6): sürüm 1'den göç ve veri aynılığı, atomiklik, INSERT OR REPLACE reddi
    (yabancı anahtar açık ve kapalı), işlemli hesabın varlık ve kurumu, kalıcı kural, sürüm 1 yedeğinin
    geri yüklenip kur ile güncellenmesi, eksik tetikleyici, ASCII dışı rakam
13) Şema göçü 3 (fiyat yükleyici planı 1.4): sürüm 2'den göç ve veri aynılığı (fiyatlar id dahil), şema farkı,
    atomiklik, yabancı anahtar ihlalinde göç yapılmaması, 1 -> 3, sürüm 2 yedeği, --kontrol, yeni kısıtlar
14) Fiyat önceliği, piyasa kodları (miktar ölçütü), TEFAS dosyası yükleme: tekrar yükleme, çakışma, tek işlem,
    sıfır fiyat, komut satırı. Bütün doğrulama ağ engeli (ag_engeli.py) altında çalışır.
Strateji kuralları (Python ve doğrudan SQL) 5. bölümde, kurulumdaki P10'un config ile
karşılaştırması 2. bölümdedir.
"""

import hashlib
import io
import os
import random
import re
import secrets
import sqlite3
import sys
import tempfile
import time
from contextlib import redirect_stdout
from datetime import date, datetime
from decimal import Decimal

import fiyat_yukle
import islem_ekle
import portfoy_durum as pdurum
import portfoy_kayit as pk
import veritabani as vt
import yedek_al
import yedek_geri_yukle as ygy
import yedek_ortak as yo
from ag_engeli import ag_engelle
from config import PORTFOYLER, VERITABANI_YOLU, YEDEK_KLASORLERI
from portfoy_kayit import Bacak

BUGUN = date(2026, 11, 10)
DEGERLEME = "2026-11-10"
ACIL_HEDEF = 8_000_000  # 80.000,00 TL (uydurma)


class Sayac:
    """Kontrol sonuçlarını yazar ve sayar."""

    def __init__(self):
        self.tamam = 0
        self.hata = 0

    def kontrol(self, ad, tamam, ayrinti=""):
        if tamam:
            self.tamam += 1
        else:
            self.hata += 1
        ek = f" ({ayrinti})" if ayrinti and not tamam else ""
        print(f"   [{'TAMAM' if tamam else 'HATA'}] {ad}{ek}")

    def esit(self, ad, bulunan, beklenen):
        self.kontrol(ad, bulunan == beklenen, f"bulunan {bulunan!r}, beklenen {beklenen!r}")

    def reddedilmeli(self, ad, fonk, turler=(pk.KayitHatasi,), icerir=None):
        """fonk'un beklenen türde hata vermesini (ve isteğe bağlı mesajı) kontrol eder."""
        try:
            fonk()
        except turler as hata:
            tamam = icerir is None or icerir in str(hata)
            self.kontrol(ad, tamam, f"hata mesajı: {hata}")
        except Exception as hata:  # beklenmeyen tür de bir test hatasıdır
            self.kontrol(ad, False, f"beklenmeyen hata türü {type(hata).__name__}: {hata}")
        else:
            self.kontrol(ad, False, "kabul edildi, reddedilmeliydi")


def m(metin):
    """Gram/pay miktarı -> miktar_e8."""
    return vt.miktar_coz(metin)


def tl(metin):
    """TL -> kuruş."""
    return vt.tutar_coz(metin)


def tlm(metin):
    """TL -> TL hesabı miktar_e8."""
    return vt.tutar_coz(metin) * vt.KURUS_BASINA_MIKTAR


def yeni_veritabani(klasor, ad="test.db"):
    """Geçici klasörde veritabanı kurar ve bağlantı döndürür."""
    yol = os.path.join(klasor, ad)
    vt.kur(yol)
    return vt.baglan(yol)


def tanimlar(b):
    """Senaryonun kurum ve hesaplarını ekler (uydurma adlar)."""
    pk.kurum_ekle(b, "banka_a", "Banka A")
    pk.kurum_ekle(b, "banka_b", "Banka B")
    hesaplar = [
        ("a_vadesiz", "banka_a", "TL", None, "vadesiz"),
        ("b_vadesiz", "banka_b", "TL", None, "vadesiz"),
        ("a_altin", "banka_a", "gram_altin", "STRATEJI", "altin_hesabi"),
        ("a_katilma", "banka_a", "TL", "STRATEJI", "katilma"),
        ("b_tmg", "banka_b", "TMG", "STRATEJI", "fon"),
        ("b_dze", "banka_b", "DZE", "STRATEJI", "fon"),
        ("a_hosgeldin", "banka_a", "TL", "ACIL", "katilma"),
        ("a_gumus", "banka_a", "gram_gumus", "PLAN_DISI", "altin_hesabi"),
    ]
    for kod, kurum, varlik, kova, tur in hesaplar:
        pk.hesap_ekle(b, kod, kurum, varlik, kova, tur, "2026-11-01", bugun=BUGUN)
    pk.kova_hedef_belirle(b, "ACIL", ACIL_HEDEF)


def senaryo(b, adim=8, fiyatlar=True):
    """Plan 6.1'deki örnek senaryoyu ilk 'adim' işleme kadar kurar."""
    tanimlar(b)
    adimlar = [
        lambda: pk.islem_kaydet(b, "2026-11-01", "ACILIS", [
            Bacak("a_altin", m("10")), Bacak("a_vadesiz", tlm("200000")), Bacak("a_gumus", m("100"))], bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-02", "AKTARIM", [
            Bacak("a_vadesiz", -tlm("100000")), Bacak("b_vadesiz", tlm("100000"))], "kendi_kararim", bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-03", "ALIS", [
            Bacak("b_vadesiz", -tlm("24000")), Bacak("b_tmg", m("10000"), tl("24000"))], "duzenli_birikim",
            bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-03", "ALIS", [
            Bacak("b_vadesiz", -tlm("25000")), Bacak("b_dze", m("20000"), tl("25000"))], "duzenli_birikim",
            bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-04", "ALIS", [
            Bacak("a_vadesiz", -tlm("15150,24")), Bacak("a_altin", m("3"), tl("15150,24"), tl("30,24"))],
            "duzenli_birikim", bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-04", "AKTARIM", [
            Bacak("a_vadesiz", -tlm("30000")), Bacak("a_katilma", tlm("30000"))], "yillik_dengeleme", bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-05", "AKTARIM", [
            Bacak("a_vadesiz", -tlm("50000")), Bacak("a_hosgeldin", tlm("50000"))], "kendi_kararim", bugun=BUGUN),
        lambda: pk.islem_kaydet(b, "2026-11-07", "SATIS", [
            Bacak("a_altin", -m("2"), tl("9900")), Bacak("a_vadesiz", tlm("9900"))], "kendi_kararim", bugun=BUGUN),
    ]
    for i, adim_fonk in enumerate(adimlar[:adim], start=1):
        adim_fonk()
        if i == 6:
            pk.vade_ac(b, "a_katilma", "2026-11-04", "2027-05-04", tl("30000"), vt.oran_coz("40"), bugun=BUGUN)
    if fiyatlar:
        for varlik, fiyat in [("gram_altin", "5000"), ("TMG", "2,5"), ("DZE", "1,3"), ("gram_gumus", "60")]:
            pk.fiyat_ekle(b, varlik, DEGERLEME, vt.fiyat_coz(fiyat), bugun=BUGUN)


def bakiyeler(b, tarih=None):
    """Bütün hesapların bakiyelerini {kod: miktar_e8} olarak döndürür."""
    return {h["kod"]: pk.hesap_bakiyesi(b, h["id"], tarih) for h in pk.hesaplar_listesi(b)}


def hesap(d, kod):
    return next(h for h in d["hesaplar"] if h["kod"] == kod)


def ekran_ciktisi(fonk, *argumanlar):
    """fonk'un ekrana yazdığını metin olarak döndürür."""
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        fonk(*argumanlar)
    return cikti.getvalue()


# ---------------------------------------------------------------------------


def donusumler(s):
    print("1) Sayı ve tarih dönüşümleri")
    s.esit("'2,75' -> 275000000", vt.miktar_coz("2,75"), 275_000_000)
    s.esit("'0,00012345' -> 12345", vt.miktar_coz("0,00012345"), 12345)
    s.esit("'15150,24' TL -> 1515024 kuruş", vt.tutar_coz("15150,24"), 1_515_024)
    s.esit("'42,5' -> 4250 baz puan", vt.oran_coz("42,5"), 4250)
    s.esit("TL miktarı '10,5' -> 1050 kuruş × 10^6", vt.miktar_coz("10,5", tl_mi=True), 1050 * 10**6)
    for metin in ["2.75", "1.234,56", "-5", "+5", "1 000", "abc", "", "4,", ",5", "4,3,3"]:
        s.reddedilmeli(f"sayı '{metin}' reddedilir", lambda x=metin: vt.miktar_coz(x), (vt.GirdiHatasi,))
    s.reddedilmeli("TL'de 3. ondalık reddedilir", lambda: vt.tutar_coz("10,123"), (vt.GirdiHatasi,))
    s.reddedilmeli("9. ondalık reddedilir", lambda: vt.miktar_coz("0,123456789"), (vt.GirdiHatasi,))
    s.esit("yuvarlama: 0,001 g × 5 TL = 0,5 kuruş -> 1", vt.deger_kurus(m("0,001"), vt.fiyat_coz("5")), 1)
    s.esit("yuvarlama: 0,00098 g × 5 TL = 0,49 kuruş -> 0", vt.deger_kurus(m("0,00098"), vt.fiyat_coz("5")), 0)
    s.esit("yuvarlama: −0,5 -> −1 (sıfırdan uzağa)", vt.bol_yuvarla(-1, 2), -1)
    s.esit("büyük çarpım: 1 BTC × 4.000.000 TL", vt.deger_kurus(m("1"), vt.fiyat_coz("4000000")), 400_000_000)
    s.esit("metin: 1515024 -> '15.150,24'", vt.kurus_metin(1_515_024), "15.150,24")
    s.esit("metin: −25000,00", vt.kurus_metin(-2_500_000), "−25.000,00")
    s.esit("metin: 275000000 -> '2,75'", vt.miktar_metin(275_000_000), "2,75")
    s.esit("tarih '2026-11-01' geçerli", vt.tarih_coz("2026-11-01"), "2026-11-01")
    for metin in ["2026-02-30", "2026-13-01", "20261101", "01.11.2026", "2026-1-1"]:
        s.reddedilmeli(f"tarih '{metin}' reddedilir", lambda x=metin: vt.tarih_coz(x), (vt.GirdiHatasi,))


def kurulum(s, klasor):
    print("\n2) Kurulum, şema sürümü, yabancı anahtar")
    yol = os.path.join(klasor, "kurulum.db")
    s.reddedilmeli("olmayan veritabanına bağlanılmaz", lambda: vt.baglan(yol), (vt.VeritabaniHatasi,))
    s.kontrol("bağlantı denemesi dosya oluşturmaz", not os.path.exists(yol))
    s.kontrol("kur: oluşturuldu", "oluşturuldu" in vt.kur(yol))
    s.kontrol("kur ikinci kez: zaten güncel", "zaten güncel" in vt.kur(yol))
    b = vt.baglan(yol)
    try:
        s.esit("şema sürümü", vt.surum_oku(b), vt.SEMA_SURUMU)
        s.esit("foreign_keys açık", b.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        s.esit("kovalar", [r[0] for r in b.execute("SELECT kod FROM kovalar ORDER BY id")],
               ["STRATEJI", "ACIL", "PLAN_DISI"])
        s.esit("kova hedefleri boş", b.execute("SELECT COUNT(*) FROM kovalar WHERE hedef_tutar_kurus IS NOT NULL")
               .fetchone()[0], 0)
        s.esit("kurum eklenmemiş", b.execute("SELECT COUNT(*) FROM kurumlar").fetchone()[0], 0)
        s.esit("başlangıç varlıkları", sorted(r[0] for r in b.execute("SELECT kod FROM varliklar")),
               ["DZE", "TL", "TMG", "gram_altin", "gram_gumus"])
        ayaklar = [r[0] for r in b.execute("SELECT kod FROM ayaklar ORDER BY id")]
        s.esit("ayak tablosu config.py'deki P10 ayaklarıyla aynı (sırasıyla)", ayaklar,
               list(PORTFOYLER["P10"]["agirliklar"]))
        stratejiler = [tuple(r) for r in b.execute("SELECT id, kod, baslangic_tarihi FROM stratejiler")]
        s.esit("kurulumda tek strateji: P10, başlangıç 2026-01-01", [x[1:] for x in stratejiler],
               [("P10", "2026-01-01")])
        hedefler = {r[0]: r[1] for r in b.execute(
            "SELECT a.kod, h.agirlik_bp FROM strateji_hedefleri h JOIN ayaklar a ON a.id = h.ayak_id")}
        # Bağımsız yol: config'deki ondalık ağırlık × 10000, Decimal ile
        beklenen = {a: int(Decimal(str(w)) * 10000) for a, w in PORTFOYLER["P10"]["agirliklar"].items()}
        s.esit("kurulumdaki P10 hedefleri config.py ile aynı (baz puan)", hedefler, beklenen)
        s.esit("P10 hedeflerinin her biri 2500 bp", sorted(set(hedefler.values())), [2500])
        s.esit("P10 hedef toplamı 10000 bp", sum(hedefler.values()), 10000)
        s.esit("varlık-ayak bağlantıları", {r[0]: r[1] for r in b.execute(
            "SELECT v.kod, a.kod FROM varliklar v LEFT JOIN ayaklar a ON a.id = v.ayak_id")},
            {"gram_altin": "gram_altin", "gram_gumus": None, "TMG": "sp500", "DZE": "bist100", "TL": "tl_mevduat"})
        b.execute("INSERT INTO sema_surumu (surum, uygulama_zamani, aciklama) VALUES (?, ?, ?)",
                  (99, vt.utc_simdi(), "test"))
    finally:
        b.close()
    s.reddedilmeli("koddan yeni şema sürümü reddedilir", lambda: vt.baglan(yol), (vt.VeritabaniHatasi,), "yeni")

    yabanci = os.path.join(klasor, "yabanci.db")
    baglanti = sqlite3.connect(yabanci)
    baglanti.execute("CREATE TABLE baska (x INTEGER)")
    baglanti.commit()
    baglanti.close()
    s.reddedilmeli("başka bir SQLite dosyasına kurulum yapılmaz", lambda: vt.kur(yabanci), (vt.VeritabaniHatasi,))

    s.reddedilmeli("agirlik_bp: tam baz puana denk gelmeyen ağırlık (1/3) reddedilir", lambda: vt.agirlik_bp(
        {"a": 1 / 3, "b": 1 / 3, "c": 1 / 3}), (vt.VeritabaniHatasi,), "baz puan")
    eski = eski_sema_veritabani(os.path.join(klasor, "eski_sema.db"))
    s.reddedilmeli("3c öncesi sürüm-1 şemalı veritabanına bağlanılmaz", lambda: vt.baglan(eski),
                   (vt.VeritabaniHatasi,), "3c öncesi")


def eski_sema_veritabani(yol):
    """3c öncesi şemayı taklit eden uydurma dosya: sürüm 1, strateji tabloları yok."""
    baglanti = sqlite3.connect(yol)
    try:
        baglanti.execute("CREATE TABLE sema_surumu (surum INTEGER PRIMARY KEY, uygulama_zamani TEXT, aciklama TEXT)")
        baglanti.execute("INSERT INTO sema_surumu VALUES (?, ?, ?)", (1, vt.utc_simdi(), "eski"))
        baglanti.execute("CREATE TABLE kurumlar (id INTEGER PRIMARY KEY, kod TEXT, ad TEXT)")
        baglanti.commit()
    finally:
        baglanti.close()
    return yol


def senaryo_sonuclari(s, b):
    print("\n3) Örnek senaryo, değerleme 2026-11-10 (beklenenler elle hesaplandı)")
    d = pdurum.durum_hesapla(b, DEGERLEME)
    beklenen_miktar = {
        "a_vadesiz": tlm("14749,76"), "b_vadesiz": tlm("51000"), "a_altin": m("11"), "a_katilma": tlm("30000"),
        "b_tmg": m("10000"), "b_dze": m("20000"), "a_hosgeldin": tlm("50000"), "a_gumus": m("100"),
    }
    beklenen_deger = {
        "a_vadesiz": tl("14749,76"), "b_vadesiz": tl("51000"), "a_altin": tl("55000"), "a_katilma": tl("30000"),
        "b_tmg": tl("25000"), "b_dze": tl("26000"), "a_hosgeldin": tl("50000"), "a_gumus": tl("6000"),
    }
    for kod in beklenen_miktar:
        h = hesap(d, kod)
        s.esit(f"{kod} miktar", h["miktar_e8"], beklenen_miktar[kod])
        s.esit(f"{kod} değer", h["deger_kurus"], beklenen_deger[kod])

    kovalar = d["kovalar"]
    s.esit("strateji kovası toplamı 136.000,00", kovalar["STRATEJI"]["deger_kurus"], tl("136000"))
    s.esit("ACIL toplamı 50.000,00", kovalar["ACIL"]["deger_kurus"], tl("50000"))
    s.esit("Plan dışı 6.000,00", kovalar["PLAN_DISI"]["deger_kurus"], tl("6000"))
    s.esit("Dağıtılmamış nakit 65.749,76", kovalar[pdurum.DAGITILMAMIS]["deger_kurus"], tl("65749,76"))
    s.esit("Genel toplam 257.749,76", d["genel_toplam_kurus"], tl("257749,76"))

    # Bağımsız yol: ham bacak ve fiyat satırlarından, Decimal ile yeniden toplam
    toplam = Decimal(0)
    for r in b.execute(
        "SELECT v.tur, v.id AS varlik_id, SUM(bc.miktar_e8) AS miktar FROM islem_bacaklari bc "
        "JOIN hesaplar h ON h.id = bc.hesap_id JOIN varliklar v ON v.id = h.varlik_id GROUP BY h.id"
    ):
        if r["tur"] == "tl":
            toplam += Decimal(r["miktar"]) / Decimal(10**8)
        else:
            fiyat = b.execute("SELECT fiyat_e8 FROM fiyatlar WHERE varlik_id = ? AND tarih = ?",
                              (r["varlik_id"], DEGERLEME)).fetchone()[0]
            toplam += Decimal(r["miktar"]) * Decimal(fiyat) / Decimal(10**16)
    s.esit("genel toplam, bağımsız Decimal hesabı", toplam, Decimal("257749.76"))

    p = d["strateji"]
    s.kontrol("strateji ağırlıkları hesaplandı", p["hesaplandi"])
    beklenen = {"gram_altin": (55, "+21000"), "sp500": (25, "-9000"), "bist100": (26, "-8000"),
                "tl_mevduat": (30, "-4000")}
    gosterim = {"gram_altin": "%40,44", "sp500": "%18,38", "bist100": "%19,12", "tl_mevduat": "%22,06"}
    for a in p["ayaklar"]:
        pay, fark = beklenen[a["ayak"]]
        s.esit(f"{a['ayak']} ağırlık = {pay}/136", a["agirlik"], Decimal(pay) / Decimal(136))
        s.esit(f"{a['ayak']} gösterim {gosterim[a['ayak']]}", vt.yuzde_metin(a["agirlik"]), gosterim[a["ayak"]])
        s.esit(f"{a['ayak']} hedef tutar 34.000,00", a["hedef_kurus"], tl("34000"))
        s.esit(f"{a['ayak']} hedeften fark {fark}", a["fark_kurus"], int(fark) * 100)
    s.esit("P10 ayak sırası config.py ile aynı", [a["ayak"] for a in p["ayaklar"]],
           list(PORTFOYLER["P10"]["agirliklar"]))
    s.esit("geçerli strateji P10, başlangıç 2026-01-01", (p["kod"], p["baslangic"]), ("P10", "2026-01-01"))
    s.kontrol("dört ayak da hedefte", all(a["hedefte"] for a in p["ayaklar"]) and len(p["ayaklar"]) == 4)
    ekran = ekran_ciktisi(pdurum.durum_yaz, d)
    s.kontrol("rapor başlığında strateji kodu ve başlangıcı yazar",
              "Geçerli strateji: P10" in ekran and "STRATEJİ AĞIRLIKLARI: P10 (başlangıç 2026-01-01" in ekran)

    a = d["acil"]
    s.esit("ACIL fark −30.000,00", a["fark_kurus"], -tl("30000"))
    s.esit("ACIL doluluk %62,50", vt.yuzde_metin(a["doluluk"]), "%62,50")

    altin = hesap(d, "a_altin")["maliyet"]
    s.esit("altın bilinen maliyet 15.150,24 (3 g)", (altin["bilinen_kurus"], altin["bilinen_miktar_e8"]),
           (tl("15150,24"), m("3")))
    s.esit("altın maliyeti bilinmeyen 8 g", altin["bilinmeyen_miktar_e8"], m("8"))
    s.esit("TMG maliyet 24.000,00", hesap(d, "b_tmg")["maliyet"]["bilinen_kurus"], tl("24000"))
    s.esit("DZE maliyet 25.000,00", hesap(d, "b_dze")["maliyet"]["bilinen_kurus"], tl("25000"))
    s.esit("gümüş maliyeti tamamen bilinmiyor", hesap(d, "a_gumus")["maliyet"],
           {"bilinen_kurus": 0, "bilinen_miktar_e8": 0, "bilinmeyen_miktar_e8": m("100")})
    satis = d["satislar"]
    s.esit("satış: açılış partisinden çıktı, kâr/zarar bilinmiyor",
           [(x["hesap"], x["miktar_e8"], x["net_kurus"], x["maliyet_kurus"], x["kar_kurus"]) for x in satis],
           [("a_altin", m("2"), tl("9900"), None, None)])
    s.esit("vade: 181 gün, beklenen kâr payı 5.950,68 (brüt)",
           [(v["hesap"], v["gun"], v["beklenen_kurus"]) for v in d["vadeler"]], [("a_katilma", 181, tl("5950,68"))])
    s.esit("uyarı yok", d["uyarilar"], [])
    return d


def gecmis_tarih(s, b):
    print("\n4) Geçmiş tarihli durum: 2026-11-03")
    d = pdurum.durum_hesapla(b, "2026-11-03")
    s.esit("a_altin 10 g (yalnızca açılış)", hesap(d, "a_altin")["miktar_e8"], m("10"))
    s.esit("a_altin değeri bilinmiyor (o tarihte fiyat yok)", hesap(d, "a_altin")["deger_kurus"], None)
    s.esit("a_vadesiz 100.000,00", hesap(d, "a_vadesiz")["deger_kurus"], tl("100000"))
    s.esit("b_vadesiz 51.000,00", hesap(d, "b_vadesiz")["deger_kurus"], tl("51000"))
    s.esit("a_katilma henüz boş", hesap(d, "a_katilma")["miktar_e8"], 0)
    s.kontrol("strateji ağırlıkları hesaplanmadı (eksik fiyat)", not d["strateji"]["hesaplandi"])
    s.esit("eksik fiyatlı strateji kovası hesapları", sorted(d["strateji"]["eksik"]), ["a_altin", "b_dze", "b_tmg"])
    s.kontrol("fiyat yok uyarısı var", any("fiyat yok" in u for u in d["uyarilar"]))
    s.esit("o tarihte açık vade yok", d["vadeler"], [])


def reddedilenler(s, b, onceki_durum):
    print("\n5) Reddedilmesi gereken kayıtlar ve kısıtlar")
    islem_sayisi = b.execute("SELECT COUNT(*) FROM islemler").fetchone()[0]

    def kaydet(tarih, tur, bacaklar, karar="kendi_kararim", **ek):
        return lambda: pk.islem_kaydet(b, tarih, tur, bacaklar, karar, bugun=BUGUN, **ek)

    s.reddedilmeli("bakiyeden fazla satış", kaydet("2026-11-08", "SATIS", [
        Bacak("a_altin", -m("20"), tl("1000")), Bacak("a_vadesiz", tlm("1000"))]), icerir="eksiye")
    s.reddedilmeli("geçmiş tarihli çekim sonraki günü eksiye düşürür", kaydet("2026-11-02", "CEKME", [
        Bacak("a_vadesiz", -tlm("60000"))]), icerir="2026-11-04")
    s.reddedilmeli("gelecek tarih", kaydet("2026-11-11", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))]),
                   icerir="gelecek")
    s.reddedilmeli("geçersiz tarih 2026-02-30", kaydet("2026-02-30", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))]))
    s.reddedilmeli("geçersiz karar kaynağı", kaydet("2026-11-08", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))],
                                                    karar="rastgele"))
    s.reddedilmeli("ALIS'ta karar kaynağı boş", kaydet("2026-11-08", "ALIS", [
        Bacak("a_vadesiz", -tlm("100")), Bacak("a_altin", m("0,02"), tl("100"))], karar=None))
    s.reddedilmeli("ALIS iki farklı kurumda", kaydet("2026-11-08", "ALIS", [
        Bacak("b_vadesiz", -tlm("100")), Bacak("a_altin", m("0,02"), tl("100"))]), icerir="aynı kurum")
    s.reddedilmeli("ALIS'ta TL ve varlık tutarı farklı", kaydet("2026-11-08", "ALIS", [
        Bacak("a_vadesiz", -tlm("100")), Bacak("a_altin", m("0,02"), tl("99"))]))
    s.reddedilmeli("ALIS'ta varlık tutarı boş", kaydet("2026-11-08", "ALIS", [
        Bacak("a_vadesiz", -tlm("100")), Bacak("a_altin", m("0,02"))]))
    s.reddedilmeli("AKTARIM farklı varlıklar", kaydet("2026-11-08", "AKTARIM", [
        Bacak("a_altin", -m("1")), Bacak("a_gumus", m("1"))]))
    s.reddedilmeli("AKTARIM miktarları eşit değil", kaydet("2026-11-08", "AKTARIM", [
        Bacak("a_vadesiz", -tlm("100")), Bacak("b_vadesiz", tlm("99"))]))
    s.reddedilmeli("TL bacağında kuruş altı miktar", kaydet("2026-11-08", "YATIRMA", [
        Bacak("a_vadesiz", tlm("1") + 1)]))
    s.reddedilmeli("aynı hesap iki bacakta", kaydet("2026-11-08", "AKTARIM", [
        Bacak("a_vadesiz", -tlm("1")), Bacak("a_vadesiz", tlm("1"))]))
    s.reddedilmeli("hesap açılışından önceki tarih", kaydet("2026-10-31", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))]))
    s.reddedilmeli("olmayan hesap", kaydet("2026-11-08", "YATIRMA", [Bacak("yok_boyle", tlm("1"))]))
    s.reddedilmeli("KAR_PAYI fon hesabına", kaydet("2026-11-08", "KAR_PAYI", [Bacak("b_tmg", m("1"))], karar=None))
    s.reddedilmeli("elle IPTAL türü", kaydet("2026-11-08", "IPTAL", [Bacak("a_vadesiz", tlm("1"))]))
    s.reddedilmeli("ayağı olmayan gümüş strateji kovasına konamaz", lambda: pk.hesap_ekle(
        b, "x_gumus", "banka_a", "gram_gumus", "STRATEJI", "altin_hesabi", "2026-11-01", bugun=BUGUN),
        icerir="ayağa")
    s.reddedilmeli("kovasız altın hesabı", lambda: pk.hesap_ekle(
        b, "x_altin", "banka_a", "gram_altin", None, "altin_hesabi", "2026-11-01", bugun=BUGUN))
    s.reddedilmeli("fon hesabında altın", lambda: pk.hesap_ekle(
        b, "x_fon", "banka_b", "gram_altin", "STRATEJI", "fon", "2026-11-01", bugun=BUGUN))
    s.reddedilmeli("vade bitişi başlangıçtan önce", lambda: pk.vade_ac(
        b, "a_katilma", "2026-11-05", "2026-11-04", tl("1"), bugun=BUGUN))
    s.reddedilmeli("vade vadesiz hesaba", lambda: pk.vade_ac(
        b, "a_vadesiz", "2026-11-05", "2027-01-01", tl("1"), bugun=BUGUN))
    vade_sayisi = b.execute("SELECT COUNT(*) FROM vadeler").fetchone()[0]
    s.reddedilmeli("vade başlangıcı 8 gün ileri", lambda: pk.vade_ac(
        b, "a_katilma", "2026-11-18", "2027-05-18", tl("1"), bugun=BUGUN), icerir="en fazla 7 gün")
    s.esit("vade başlangıcı 7 gün ileri kabul (kuru)", isinstance(pk.vade_ac(
        b, "a_katilma", "2026-11-17", "2027-05-17", tl("1"), kuru=True, bugun=BUGUN), int), True)
    s.esit("kuru vade ve reddedilen vade yazılmadı",
           b.execute("SELECT COUNT(*) FROM vadeler").fetchone()[0], vade_sayisi)
    s.reddedilmeli("TL'ye fiyat girilmez", lambda: pk.fiyat_ekle(b, "TL", DEGERLEME, vt.fiyat_coz("1"), bugun=BUGUN))
    s.reddedilmeli("aynı gün ikinci elle fiyat", lambda: pk.fiyat_ekle(
        b, "gram_altin", DEGERLEME, vt.fiyat_coz("5001"), bugun=BUGUN), icerir="fiyat-sil")

    # Doğrudan SQL: veritabanı kısıtları Python denetimi olmadan da çalışıyor mu
    zaman = vt.utc_simdi()
    db_hatasi = (sqlite3.DatabaseError,)
    s.reddedilmeli("SQL: geçersiz karar kaynağı (CHECK)", lambda: b.execute(
        "INSERT INTO islemler (tarih, tur, karar_kaynagi, kayit_zamani) VALUES (?, ?, ?, ?)",
        ("2026-11-08", "YATIRMA", "rastgele", zaman)), db_hatasi, "CHECK")
    s.reddedilmeli("SQL: ALIS'ta karar kaynağı boş (CHECK)", lambda: b.execute(
        "INSERT INTO islemler (tarih, tur, kayit_zamani) VALUES (?, ?, ?)", ("2026-11-08", "ALIS", zaman)),
        db_hatasi, "CHECK")
    s.reddedilmeli("SQL: 2026-02-30 tarihi (CHECK)", lambda: b.execute(
        "INSERT INTO islemler (tarih, tur, kayit_zamani) VALUES (?, ?, ?)", ("2026-02-30", "ACILIS", zaman)),
        db_hatasi, "CHECK")
    s.reddedilmeli("SQL: olmayan hesaba bacak (FOREIGN KEY)", lambda: b.execute(
        "INSERT INTO islem_bacaklari (islem_id, hesap_id, miktar_e8) VALUES (?, ?, ?)", (1, 9999, 1)),
        db_hatasi, "FOREIGN KEY")
    s.reddedilmeli("SQL: miktar_e8 sütununa metin (STRICT)", lambda: b.execute(
        "INSERT INTO islem_bacaklari (islem_id, hesap_id, miktar_e8) VALUES (?, ?, ?)", (1, 2, "çok")),
        db_hatasi, "INTEGER")
    s.reddedilmeli("SQL: vade bitişi başlangıçtan önce (CHECK)", lambda: b.execute(
        "INSERT INTO vadeler (hesap_id, baslangic_tarihi, bitis_tarihi, anapara_kurus) VALUES (?, ?, ?, ?)",
        (4, "2026-11-05", "2026-11-04", 1)), db_hatasi, "CHECK")
    s.reddedilmeli("SQL: islemler UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE islemler SET tarih = ? WHERE id = 1", ("2026-11-02",)), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: islemler DELETE (tetikleyici)", lambda: b.execute(
        "DELETE FROM islemler WHERE id = 1"), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: bacak UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE islem_bacaklari SET miktar_e8 = 1 WHERE id = 1"), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: bacak DELETE (tetikleyici)", lambda: b.execute(
        "DELETE FROM islem_bacaklari WHERE id = 1"), db_hatasi, "değiştirilemez")
    strateji_redleri(s, b)

    kuru = pk.islem_kaydet(b, "2026-11-08", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))], "kendi_kararim", kuru=True,
                           bugun=BUGUN)
    s.esit("kuru çalıştırma özet verir", kuru["bacaklar"][0]["sonraki_bakiye_e8"], tlm("14750,76"))
    s.esit("hiçbir red ve kuru çalıştırma kayıt bırakmadı", b.execute("SELECT COUNT(*) FROM islemler")
           .fetchone()[0], islem_sayisi)
    s.kontrol("durum değişmedi", pdurum.durum_hesapla(b, DEGERLEME) == onceki_durum)


def sql_islemde(b, *ifadeler):
    """İfadeleri tek bir işlemde çalıştıran ve her durumda geri alan fonksiyon döndürür (red testleri için)."""
    def calistir():
        b.execute("BEGIN")
        try:
            for ifade, parametreler in ifadeler:
                b.execute(ifade, parametreler)
        finally:
            b.execute("ROLLBACK")
    return calistir


def strateji_redleri(s, b):
    """Ayak ve strateji kuralları: Python denetimleri ve doğrudan SQL ile veritabanı kısıtları."""
    p10 = {"gram_altin": 2500, "sp500": 2500, "bist100": 2500, "tl_mevduat": 2500}

    def strateji(hedefler, tarih="2027-01-01", **ek):
        return lambda: pk.strateji_ekle(b, "X", "Uydurma", tarih, hedefler, bugun=BUGUN, **ek)

    s.reddedilmeli("ayak: aynı kod ikinci kez", lambda: pk.ayak_ekle(b, "gram_altin", "Altın"), icerir="zaten")
    s.reddedilmeli("ayak: büyük harfli kod", lambda: pk.ayak_ekle(b, "Dolar", "Dolar"))
    s.reddedilmeli("ayak: boş kod", lambda: pk.ayak_ekle(b, "", "Boş"))
    s.reddedilmeli("varlık: olmayan ayağa bağlanamaz", lambda: pk.varlik_ekle(
        b, "XAU2", "Uydurma", "metal", "gram", "yok_boyle"), icerir="Ayak bulunamadı")
    s.reddedilmeli("strateji: toplam 9999 bp", strateji({**p10, "tl_mevduat": 2499}), icerir="%99,99")
    s.reddedilmeli("strateji: toplam 10001 bp", strateji({**p10, "tl_mevduat": 2501}), icerir="%100,01")
    s.reddedilmeli("strateji: ağırlık 0", strateji({**p10, "tl_mevduat": 0}))
    s.reddedilmeli("strateji: eksi ağırlık", strateji({"gram_altin": 12500, "sp500": -2500}))
    s.reddedilmeli("strateji: tam sayı olmayan ağırlık (2500.0)", strateji({**p10, "sp500": 2500.0}),
                   icerir="tam sayı")
    s.reddedilmeli("strateji: olmayan ayak", strateji({"gram_altin": 5000, "yok_boyle": 5000}),
                   icerir="Ayak bulunamadı")
    s.reddedilmeli("strateji: boş hedef", strateji({}))
    s.reddedilmeli("strateji: aynı başlangıç tarihi (2026-01-01)", strateji(p10, "2026-01-01", gecmis_onayli=True),
                   icerir="zaten")
    s.reddedilmeli("strateji: geçersiz tarih 2027-02-30", strateji(p10, "2027-02-30"))
    s.reddedilmeli("strateji: geçmiş tarih, ayrıca onay yok", strateji(p10, "2026-06-01"), icerir="geçmiş")
    def sayilar():
        return b.execute("SELECT (SELECT COUNT(*) FROM stratejiler), (SELECT COUNT(*) FROM strateji_hedefleri), "
                         "(SELECT COUNT(*) FROM ayaklar)").fetchone()[:]

    once = sayilar()
    ozet = pk.strateji_ekle(b, "X", "Uydurma", "2027-01-01", p10, kuru=True, bugun=BUGUN)
    s.kontrol("strateji: kuru çalıştırma özet verir, satır bırakmaz", ozet["kod"] == "X" and sayilar() == once,
              f"{sayilar()} / {once}")

    zaman = vt.utc_simdi()
    db_hatasi = (sqlite3.DatabaseError,)
    hedef_ekle = "INSERT INTO strateji_hedefleri (strateji_id, ayak_id, agirlik_bp) VALUES (?, ?, ?)"
    strateji_satiri = ("INSERT INTO stratejiler (id, kod, ad, baslangic_tarihi, kayit_zamani) VALUES (?, ?, ?, ?, ?)",
                       (99, "X", "Uydurma", "2027-01-01", zaman))
    s.reddedilmeli("SQL: hedef toplamı 9999 olan strateji (tetikleyici)", sql_islemde(
        b, (hedef_ekle, (99, 1, 2500)), (hedef_ekle, (99, 2, 2500)), (hedef_ekle, (99, 3, 2500)),
        (hedef_ekle, (99, 4, 2499)), strateji_satiri), db_hatasi, "10000")
    s.reddedilmeli("SQL: hedefsiz strateji (tetikleyici)", sql_islemde(b, strateji_satiri), db_hatasi, "10000")
    s.reddedilmeli("SQL: stratejisiz tek başına hedef satırı (FOREIGN KEY)", lambda: b.execute(
        hedef_ekle, (99, 1, 10000)), db_hatasi, "FOREIGN KEY")
    s.reddedilmeli("SQL: kaydedilmiş P10'a hedef eklenemez (tetikleyici)", sql_islemde(
        b, (hedef_ekle, (1, 1, 100))), db_hatasi, "eklenemez")
    s.reddedilmeli("SQL: başlamış P10'un hedefi UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE strateji_hedefleri SET agirlik_bp = ? WHERE strateji_id = 1 AND ayak_id = 1", (3000,)),
        db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: başlamış P10'un hedefi DELETE (tetikleyici)", lambda: b.execute(
        "DELETE FROM strateji_hedefleri WHERE strateji_id = 1"), db_hatasi, "silinemez")
    s.reddedilmeli("SQL: başlamış P10 DELETE (tetikleyici)", lambda: b.execute(
        "DELETE FROM stratejiler WHERE id = 1"), db_hatasi, "başlamış")
    s.reddedilmeli("SQL: P10 başlangıç tarihi UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE stratejiler SET baslangic_tarihi = ? WHERE id = 1", ("2025-01-01",)), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: INSERT OR REPLACE ile P10'un başlangıcını değiştirme (aynı id)", lambda: b.execute(
        "INSERT OR REPLACE INTO stratejiler (id, kod, ad, baslangic_tarihi, kayit_zamani) VALUES (?, ?, ?, ?, ?)",
        (1, "P10", "P10", "2020-01-01", zaman)), db_hatasi, "üzerine yazılamaz")
    s.reddedilmeli("SQL: INSERT OR REPLACE ile P10'un yerine başka strateji (aynı başlangıç)", sql_islemde(
        b, (hedef_ekle, (99, 1, 10000)),
        ("INSERT OR REPLACE INTO stratejiler (id, kod, ad, baslangic_tarihi, kayit_zamani) VALUES (?, ?, ?, ?, ?)",
         (99, "X", "Uydurma", "2026-01-01", zaman))), db_hatasi, "üzerine yazılamaz")
    s.reddedilmeli("SQL: ağırlık 0 (CHECK)", sql_islemde(b, (hedef_ekle, (99, 1, 0))), db_hatasi, "CHECK")
    s.reddedilmeli("SQL: ayak kodu UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE ayaklar SET kod = ? WHERE id = 1", ("altin",)), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: hesabı olan varlığın ayağı UPDATE (tetikleyici)", lambda: b.execute(
        "UPDATE varliklar SET ayak_id = NULL WHERE kod = ?", ("gram_altin",)), db_hatasi, "değiştirilemez")
    s.reddedilmeli("SQL: strateji kovasına ayaksız varlıklı hesap (tetikleyici)", lambda: b.execute(
        "INSERT INTO hesaplar (kod, kurum_id, varlik_id, kova_id, tur, acilis_tarihi) VALUES (?, ?, "
        "(SELECT id FROM varliklar WHERE kod = ?), (SELECT id FROM kovalar WHERE kod = ?), ?, ?)",
        ("x_gumus", 1, "gram_gumus", "STRATEJI", "altin_hesabi", "2026-11-01")), db_hatasi, "ayağa bağlı")
    s.esit("strateji redlerinden sonra yalnızca P10 var", [tuple(r) for r in b.execute(
        "SELECT kod, baslangic_tarihi FROM stratejiler")], [("P10", "2026-01-01")])


def iptal_ve_bagli_kayitlar(s, klasor):
    print("\n6) İptal, kâr payı ve vade bağlantısı, aktarımla maliyet taşıma")
    b = yeni_veritabani(klasor, "iptal.db")
    try:
        senaryo(b, adim=4, fiyatlar=False)
        dorduncu = bakiyeler(b)
        ozet = pk.islem_kaydet(b, "2026-11-04", "ALIS", [
            Bacak("a_vadesiz", -tlm("15150,24")), Bacak("a_altin", m("3"), tl("15150,24"), tl("30,24"))],
            "duzenli_birikim", bugun=BUGUN)
        iptal = pk.islem_iptal(b, ozet["islem_id"])
        s.esit("5. işlem iptal edilince bakiyeler 4. işlem sonrasına döner", bakiyeler(b), dorduncu)
        partiler, _ = pdurum.fifo_hesapla(b, DEGERLEME)
        altin_id = pk.hesap_getir(b, "a_altin")["id"]
        s.esit("FIFO: iptal edilen alış parti açmaz", partiler[altin_id], [[m("10"), None, "2026-11-01"]])
        s.esit("IPTAL kaydı asıl işlemin tarihini taşır",
               b.execute("SELECT tarih FROM islemler WHERE id = ?", (iptal["islem_id"],)).fetchone()[0], "2026-11-04")
        s.reddedilmeli("aynı işlem iki kez iptal edilemez", lambda: pk.islem_iptal(b, ozet["islem_id"]),
                       icerir="zaten")
        s.reddedilmeli("IPTAL kaydı iptal edilemez", lambda: pk.islem_iptal(b, iptal["islem_id"]))
        s.reddedilmeli("açılışın iptali sonraki bakiyeleri eksiye düşürür", lambda: pk.islem_iptal(b, 1),
                       icerir="eksiye")
    finally:
        b.close()

    b = yeni_veritabani(klasor, "karpayi.db")
    try:
        senaryo(b)
        s.reddedilmeli("başka hesaba yatan kâr payı vadeye bağlanamaz", lambda: pk.islem_kaydet(
            b, "2026-11-10", "KAR_PAYI", [Bacak("a_vadesiz", tlm("1"))], vade_id=1, bugun=BUGUN),
            icerir="başka bir hesaba")
        bozuk = pk.vade_ac(b, "a_hosgeldin", "2026-11-05", "2027-02-05", tl("50000"), bugun=BUGUN)
        pk.vade_kapat(b, bozuk, "bozuldu")
        s.reddedilmeli("bozulmuş vadeye kâr payı bağlanamaz", lambda: pk.islem_kaydet(
            b, "2026-11-10", "KAR_PAYI", [Bacak("a_hosgeldin", tlm("1"))], vade_id=bozuk, bugun=BUGUN),
            icerir="açık değil")
        s.esit("bozulmuş vadenin durumu değişmedi",
               tuple(b.execute("SELECT durum, kar_payi_islem_id FROM vadeler WHERE id = ?", (bozuk,)).fetchone()),
               ("bozuldu", None))
        kp = pk.islem_kaydet(b, "2026-11-10", "KAR_PAYI", [Bacak("a_katilma", tlm("1000"), vergi_kurus=tl("175"))],
                             vade_id=1, bugun=BUGUN)
        vade = b.execute("SELECT durum, kar_payi_islem_id FROM vadeler WHERE id = 1").fetchone()
        s.esit("kâr payı vadeye bağlandı, vade 'doldu'", (vade[0], vade[1]), ("doldu", kp["islem_id"]))
        s.esit("kâr payından sonra a_katilma 31.000,00", bakiyeler(b)["a_katilma"], tlm("31000"))
        s.esit("kâr payı yattığı gün vade açık sayılmaz", pdurum.durum_hesapla(b, DEGERLEME)["vadeler"], [])
        s.reddedilmeli("aynı vadeye ikinci kâr payı", lambda: pk.islem_kaydet(
            b, "2026-11-10", "KAR_PAYI", [Bacak("a_katilma", tlm("1"))], vade_id=1, bugun=BUGUN), icerir="zaten")
        pk.islem_iptal(b, kp["islem_id"])
        vade = b.execute("SELECT durum, kar_payi_islem_id FROM vadeler WHERE id = 1").fetchone()
        s.esit("kâr payı iptal edilince vade yeniden açık", (vade[0], vade[1]), ("acik", None))

        pk.hesap_ekle(b, "b_altin", "banka_b", "gram_altin", "STRATEJI", "altin_hesabi", "2026-11-01", bugun=BUGUN)
        pk.islem_kaydet(b, "2026-11-08", "AKTARIM", [Bacak("a_altin", -m("9")), Bacak("b_altin", m("9"))],
                        "kendi_kararim", bugun=BUGUN)
        d = pdurum.durum_hesapla(b, DEGERLEME)
        kaynak, hedef = hesap(d, "a_altin")["maliyet"], hesap(d, "b_altin")["maliyet"]
        s.esit("aktarım: kaynakta 2 g, maliyet 10.100,16 (3 g'lık partinin 2/3'ü)",
               (kaynak["bilinen_miktar_e8"], kaynak["bilinen_kurus"], kaynak["bilinmeyen_miktar_e8"]),
               (m("2"), tl("10100,16"), 0))
        s.esit("aktarım: hedefte 1 g 5.050,08 + 8 g bilinmiyor",
               (hedef["bilinen_miktar_e8"], hedef["bilinen_kurus"], hedef["bilinmeyen_miktar_e8"]),
               (m("1"), tl("5050,08"), m("8")))
        s.esit("aktarım: toplam bilinen maliyet korunur", kaynak["bilinen_kurus"] + hedef["bilinen_kurus"],
               tl("15150,24"))
        s.esit("aktarım: strateji kovası toplamı değişmez", d["kovalar"]["STRATEJI"]["deger_kurus"], tl("136000"))
    finally:
        b.close()


def gelecege_bakma(s, klasor, beklenen):
    print("\n7) Geleceğe bakma: 2026-11-10'dan sonraki kayıtlar o günün durumunu değiştirmemeli")
    b = yeni_veritabani(klasor, "gelecek.db")
    try:
        senaryo(b)
        once = pdurum.durum_hesapla(b, DEGERLEME)
        # Değerleme günü açılan, iki gün sonra başlayan vade (ileri tarihli başlangıç)
        ileri_vade = pk.vade_ac(b, "a_katilma", "2026-11-12", "2027-05-12", tl("1000"), bugun=BUGUN)
        sonra_bugun = date(2026, 11, 12)
        pk.fiyat_ekle(b, "gram_altin", "2026-11-12", vt.fiyat_coz("9999"), bugun=sonra_bugun)
        pk.fiyat_ekle(b, "TMG", "2026-11-11", vt.fiyat_coz("3"), bugun=sonra_bugun)
        pk.islem_kaydet(b, "2026-11-11", "YATIRMA", [Bacak("a_vadesiz", tlm("1000"))], "duzenli_birikim",
                        bugun=sonra_bugun)
        pk.islem_kaydet(b, "2026-11-12", "SATIS", [Bacak("a_altin", -m("1"), tl("9999")),
                                                   Bacak("a_vadesiz", tlm("9999"))], "kendi_kararim",
                        bugun=sonra_bugun)
        pk.islem_kaydet(b, "2026-11-12", "KAR_PAYI", [Bacak("a_katilma", tlm("500"))], vade_id=1, bugun=sonra_bugun)
        s.kontrol("2026-11-10 durumu, gelecek kayıtlardan sonra birebir aynı",
                  pdurum.durum_hesapla(b, DEGERLEME) == once)
        s.kontrol("2026-11-10 durumu, 3. bölümdeki senaryoyla aynı", once == beklenen)
        sonra = pdurum.durum_hesapla(b, "2026-11-12")
        s.esit("kontrol: 2026-11-12'de altın 10 g", hesap(sonra, "a_altin")["miktar_e8"], m("10"))
        s.kontrol("ileri tarihli vade 2026-11-11 durumunda yok",
                  all(v["id"] != ileri_vade for v in pdurum.durum_hesapla(b, "2026-11-11")["vadeler"]))
        s.kontrol("ileri tarihli vade başladığı gün (2026-11-12) durumda var",
                  any(v["id"] == ileri_vade for v in sonra["vadeler"]))
    finally:
        b.close()


# ---------------------------------------------------------------------------
# 8) Şifreli yedek


def dosya_sha(yol):
    """Dosyanın SHA-256 değeri."""
    with open(yol, "rb") as dosya:
        return hashlib.sha256(dosya.read()).hexdigest()


def dosya_oku(yol):
    with open(yol, "rb") as dosya:
        return dosya.read()


def dosya_yaz(yol, veri):
    with open(yol, "wb") as dosya:
        dosya.write(veri)


def dokum(yol):
    """Veritabanının iterdump çıktısı (yazmayan bağlantıyla)."""
    baglanti = yo.okuma_baglantisi(yol)
    try:
        return list(baglanti.iterdump())
    finally:
        baglanti.close()


def senaryo_veritabani(klasor, ad):
    """6.1 senaryosunu yeni bir veritabanında kurar, bağlantıyı kapatır ve yolu döndürür."""
    yol = os.path.join(klasor, ad)
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        senaryo(b)
    finally:
        b.close()
    return yol


def cli_calistir(modul, argv, **degistir):
    """modul.main(argv)'yi çıktısını yakalayarak çalıştırır; (çıkış kodu, çıktı) döndürür.

    degistir: test süresince değiştirilen modül özellikleri (parola ve onay soruları gibi).
    Yakalanmamış bir hata, kullanıcının traceback göreceği anlamına gelir; sonuçta yazılır.
    """
    eski = {ad: getattr(modul, ad) for ad in degistir}
    cikti = io.StringIO()
    try:
        for ad, deger in degistir.items():
            setattr(modul, ad, deger)
        with redirect_stdout(cikti):
            try:
                modul.main(argv)
                kod = 0
            except SystemExit as cikis:
                kod = cikis.code
            except Exception as hata:
                kod = f"yakalanmamış {type(hata).__name__}"
    finally:
        for ad, deger in eski.items():
            setattr(modul, ad, deger)
    return kod, cikti.getvalue()


def yedek_ve_geri_yukleme(s, ana_klasor, beklenen):
    print("\n8) Şifreli yedek ve geri yükleme (plan 6.3; parola rastgele, yalnızca bellekte)")
    klasor = os.path.join(ana_klasor, "yedek_testi")
    os.makedirs(klasor)
    parola = secrets.token_urlsafe(18)
    yanlis = secrets.token_urlsafe(18)
    zaman = datetime(2026, 11, 10, 12, 0, 0)
    kaynak = senaryo_veritabani(klasor, "kaynak.db")
    yedek_klasoru = os.path.join(klasor, "yedekler")

    def sorucu(*cevaplar):
        sira = iter(cevaplar)
        return lambda _mesaj: next(sira)

    s.esit("parola iki kez aynı girilince kabul edilir", yedek_al.parola_iki_kez(sorucu(parola, parola)), parola)
    s.reddedilmeli("iki parola farklıysa reddedilir", lambda: yedek_al.parola_iki_kez(sorucu(parola, yanlis)),
                   (yo.YedekHatasi,), "aynı değil")
    s.reddedilmeli("12 karakterden kısa parola reddedilir", lambda: yedek_al.parola_iki_kez(
        sorucu("kisa1234567", "kisa1234567")), (yo.YedekHatasi,), "en az 12")
    s.reddedilmeli("kısa parolayla şifreleme reddedilir", lambda: yo.sifrele(b"x", "kisa"), (yo.YedekHatasi,))

    ust, sonuclar = yedek_al.yedek_al(kaynak, [yedek_klasoru], parola, simdi=zaman)
    s.kontrol("yedek yazıldı, geri okundu ve doğrulandı", len(sonuclar) == 1 and sonuclar[0]["hata"] is None,
              str(sonuclar))
    yedek = sonuclar[0]["yol"]
    if yedek is None:
        return
    s.esit("yedek dosyasının adı", os.path.basename(yedek), "portfoy_20261110_120000.ptyedek")
    s.esit("yedek klasöründe geçici dosya kalmadı", os.listdir(yedek_klasoru), ["portfoy_20261110_120000.ptyedek"])
    s.esit("üst bilgide şema sürümü", ust["sema_surumu"], vt.SEMA_SURUMU)
    veri = dosya_oku(yedek)

    # Test 1: birebir aynı
    hedef = os.path.join(klasor, "geri.db")
    ygy.hedefe_yukle(yedek, parola, hedef)
    s.kontrol("1) geri yüklenen veritabanının iterdump çıktısı kaynakla birebir aynı", dokum(hedef) == dokum(kaynak))
    g, k = yo.okuma_baglantisi(hedef), yo.okuma_baglantisi(kaynak)
    try:
        s.esit("1) tablo tablo bütün satırlar aynı", yo.tablo_ozeti(g)[1], yo.tablo_ozeti(k)[1])
        s.esit("1) integrity_check = ok", g.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        s.esit("1) şema sürümü aynı", vt.surum_oku(g), vt.surum_oku(k))
        g_tablolar, k_tablolar = yo.tablo_ozeti(g)[1], yo.tablo_ozeti(k)[1]
        s.kontrol("1) strateji ve hedef satırları geri yüklemede aynı",
                  all(g_tablolar[t] == k_tablolar[t] and k_tablolar[t] for t in ("stratejiler", "strateji_hedefleri")))
    finally:
        g.close()
        k.close()
    gb = vt.baglan(hedef)
    try:
        s.kontrol("1) 6.1 hesapları geri yüklenen veritabanında aynı sonucu verir",
                  pdurum.durum_hesapla(gb, DEGERLEME) == beklenen)
    finally:
        gb.close()
    s.reddedilmeli("var olan hedefin üzerine yazılmaz", lambda: ygy.hedefe_yukle(yedek, parola, hedef),
                   (yo.YedekHatasi,), "zaten var")

    # Test 2-4: reddedilmesi gerekenler; hiçbirinde hedef klasörde dosya oluşmamalı
    red_klasoru = os.path.join(klasor, "red")
    os.makedirs(red_klasoru)

    def reddedilen(ad, bozuk_veri, parola_=parola, icerir=None):
        bozuk = os.path.join(klasor, "bozuk.ptyedek")
        dosya_yaz(bozuk, bozuk_veri)
        s.reddedilmeli(ad, lambda: ygy.hedefe_yukle(bozuk, parola_, os.path.join(red_klasoru, "hedef.db")),
                       (yo.YedekHatasi,), icerir)
        s.esit("   hedef klasörde dosya (kısmi ya da geçici) oluşmadı", os.listdir(red_klasoru), [])

    def bayt_degistir(konum):
        degisik = bytearray(veri)
        degisik[konum] ^= 0x01
        return bytes(degisik)

    reddedilen("2) yanlış parola reddedilir", veri, yanlis, "parola yanlış")
    konumlar = {
        "sihirli metin": 0, "biçim sürümü": 7, "scrypt n": 8, "scrypt r": 9, "scrypt p": 10, "tuz": 11,
        "nonce": 27, "uzunluk alanı": 46, "şifreli içeriğin ilk baytı": yo.BASLIK.size,
        "şifreli içeriğin ortası": (yo.BASLIK.size + len(veri)) // 2, "GCM etiketi, son bayt": len(veri) - 1,
    }
    for ad, konum in konumlar.items():
        reddedilen(f"3) tek bayt değişince reddedilir: {ad} ({konum}. bayt)", bayt_degistir(konum))
    kesikler = {"yarısı": len(veri) // 2, "son bayt eksik": len(veri) - 1, "yalnızca başlık": yo.BASLIK.size,
                "10 bayt": 10, "boş dosya": 0}
    for ad, uzunluk in kesikler.items():
        reddedilen(f"4) kesik dosya reddedilir: {ad}", veri[:uzunluk], icerir="kesik")
    reddedilen("sonuna veri eklenmiş dosya reddedilir", veri + b"\x00", icerir="fazladan")
    reddedilen("yedek olmayan dosya (düz SQLite veritabanı) reddedilir", dosya_oku(kaynak), icerir="yedeği")

    # Test 5: aynı veriyle iki yedek
    ust2, sonuclar2 = yedek_al.yedek_al(kaynak, [yedek_klasoru], parola, simdi=zaman)
    yedek2 = sonuclar2[0]["yol"] or ""
    s.esit("5) aynı saniyedeki ikinci yedek ayrı adla yazılır", os.path.basename(yedek2),
           "portfoy_20261110_120000_2.ptyedek")
    s.esit("5) ilk yedeğin üzerine yazılmadı", dosya_oku(yedek), veri)
    veri2 = dosya_oku(yedek2)
    baslik1, baslik2 = yo.BASLIK.unpack_from(veri), yo.BASLIK.unpack_from(veri2)
    s.kontrol("5) iki yedeğin tuzu farklı", baslik1[5] != baslik2[5])
    s.kontrol("5) iki yedeğin nonce'u farklı", baslik1[6] != baslik2[6])
    s.kontrol("5) iki yedeğin şifreli içeriği farklı", veri[yo.BASLIK.size:] != veri2[yo.BASLIK.size:])
    s.esit("5) iki yedekteki veritabanı aynı (SHA-256)", ust2["sha256"], ust["sha256"])

    # Test 6: düz metin yok
    k = yo.okuma_baglantisi(kaynak)
    try:
        adlar = [r[0] for r in k.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")]
    finally:
        k.close()
    adlar += ["banka_a", "Banka A", "a_vadesiz", "gram_altin"]
    gecenler = [ad for ad in adlar if ad.encode("utf-8") in veri or ad.encode("utf-8") in veri2]
    s.esit(f"6) yedekte düz metin tablo, indeks, tetikleyici ya da kayıt adı yok ({len(adlar)} ad arandı)",
           gecenler, [])
    s.kontrol("6) yedekte SQLite başlığı yok", b"SQLite format" not in veri and b"SQLite format" not in veri2)
    s.kontrol("6) yedekte SQL metni ve üst bilgi alanı yok",
              all(x not in veri for x in (b"CREATE", b"INSERT", b"sha256", b"satir_sayilari")))
    s.kontrol("6) yedekte parola yok", parola.encode() not in veri and parola.encode() not in veri2)
    s.esit("6) başlık 'PTYEDEK' ve sürüm 1 ile başlar", veri[:8], b"PTYEDEK\x01")

    # Test 7: canlı veritabanı yerine geri yükleme (geçici klasörde sahte canlı veritabanı)
    canli_klasoru = os.path.join(klasor, "canli")
    os.makedirs(canli_klasoru)
    canli = os.path.join(canli_klasoru, "portfoy.db")
    vt.kur(canli)
    b = vt.baglan(canli)
    try:
        tanimlar(b)
    finally:
        b.close()
    once_dokum = dokum(canli)
    once = (dosya_sha(canli), sorted(os.listdir(canli_klasoru)))
    goruldu = {}

    def hayir(_ust, sayilar, eski):
        goruldu["eski_ayni"] = bool(eski) and os.path.isfile(eski) and dokum(eski) == once_dokum
        goruldu["sayilar"] = sayilar
        return False

    sonuc = ygy.canliya_yukle(yedek, parola, canli, hayir, simdi=zaman)
    s.esit("7) onay verilmezse sonuç 'vazgecildi'", sonuc["durum"], "vazgecildi")
    s.kontrol("7) onay sorulmadan önce mevcut veritabanı .eski olarak yedeklenmişti", goruldu.get("eski_ayni"))
    s.esit("7) onay ekranına mevcut satır sayıları verildi", (goruldu.get("sayilar") or {}).get("hesaplar"), 8)
    s.esit("7) onay verilmezse canlı veritabanının baytları ve klasör değişmez (.eski silinir)",
           (dosya_sha(canli), sorted(os.listdir(canli_klasoru))), once)
    for cevap, beklenen_cevap in [("", False), ("h", False), ("hayır", False), ("x", False), ("e", True),
                                  ("E", True), ("evet", True)]:
        s.esit(f"7) onay sorusu: '{cevap}' -> {'evet' if beklenen_cevap else 'hayır'}",
               ygy.onay_sor("?", girdi=lambda _m, c=cevap: c), beklenen_cevap)

    def kapali_girdi(_mesaj):
        raise EOFError

    with redirect_stdout(io.StringIO()):
        eof_cevabi = ygy.onay_sor("?", girdi=kapali_girdi)
    s.esit("7) onay sorusu: girdi kapanırsa (EOF) hayır", eof_cevabi, False)
    kod, cikti = cli_calistir(ygy, [yedek, "--veritabani", canli], parola_sor=lambda: parola,
                              onay_sor=lambda *a, **k: False)
    s.kontrol("7) komut satırında 'hayır': çıkış 0 ve 'değişmedi' yazar", kod == 0 and "değişmedi" in cikti,
              f"{kod}: {cikti[-300:]}")
    s.esit("7) komut satırında 'hayır': canlı veritabanı ve klasör değişmedi",
           (dosya_sha(canli), sorted(os.listdir(canli_klasoru))), once)

    acik = vt.baglan(canli)
    try:
        s.reddedilmeli("başka bağlantı açıkken canlı veritabanının yerine yazılmaz", lambda: ygy.canliya_yukle(
            yedek, parola, canli, lambda *a: True, simdi=zaman), (yo.YedekHatasi,), "açık")
    finally:
        acik.close()
    s.esit("   bu retten sonra canlı veritabanı ve klasör değişmedi",
           (dosya_sha(canli), sorted(os.listdir(canli_klasoru))), once)

    sonuc = ygy.canliya_yukle(yedek, parola, canli, lambda *a: True, simdi=zaman)
    s.esit("onay verilirse sonuç 'yuklendi'", sonuc["durum"], "yuklendi")
    s.kontrol("onaydan sonra canlı veritabanı yedekle birebir aynı", dokum(canli) == dokum(kaynak))
    eski = sonuc["eski"] or ""
    s.kontrol("önceki veritabanı .eski olarak korundu ve eskisiyle aynı",
              os.path.isfile(eski) and dokum(eski) == once_dokum)
    s.esit("canlı klasörde yalnızca veritabanı ve .eski var", sorted(os.listdir(canli_klasoru)),
           ["portfoy.db", "portfoy.db.20261110_120000.eski"])

    # OneDrive: canlı veritabanı oraya yazılmaz (ortam değişkeni geçici klasöre yönlendirilir)
    sahte_onedrive = os.path.join(klasor, "SahteOneDrive")
    os.makedirs(sahte_onedrive)
    eski_ortam = {ad: os.environ.get(ad) for ad in yo.ONEDRIVE_DEGISKENLERI}
    try:
        for ad in yo.ONEDRIVE_DEGISKENLERI:
            os.environ.pop(ad, None)
        os.environ["OneDrive"] = sahte_onedrive
        od_hedef = os.path.join(sahte_onedrive, "portfoy.db")
        s.reddedilmeli("OneDrive içine geri yükleme (--hedef) reddedilir", lambda: ygy.hedefe_yukle(
            yedek, parola, od_hedef), (yo.YedekHatasi,), "OneDrive")
        s.reddedilmeli("OneDrive içindeki canlı veritabanına geri yükleme reddedilir", lambda: ygy.canliya_yukle(
            yedek, parola, od_hedef, lambda *a: True), (yo.YedekHatasi,), "OneDrive")
        s.esit("   OneDrive klasörüne dosya yazılmadı", os.listdir(sahte_onedrive), [])
        s.kontrol("OneDrive içindeki yedek klasörü 'OneDrive' olarak tanınır",
                  yedek_al.konum_notu(os.path.join(sahte_onedrive, "PiyasaTarayiciYedek"), canli).startswith("OneDrive"))
        s.kontrol("durum raporu: canlı veritabanı OneDrive içindeyse uyarır",
                  "OneDrive" in (pdurum.onedrive_uyarisi(od_hedef) or ""))
        s.esit("durum raporu: OneDrive dışındaki veritabanı için uyarı yok", pdurum.onedrive_uyarisi(canli), None)
    finally:
        for ad, deger in eski_ortam.items():
            if deger is None:
                os.environ.pop(ad, None)
            else:
                os.environ[ad] = deger

    # WAL: kaydedilmemiş işlemi olan açık bağlantı varken alınan yedek tutarlı olmalı
    wal_yol = os.path.join(klasor, "wal.db")
    vt.kur(wal_yol)
    b = vt.baglan(wal_yol)
    try:
        senaryo(b)
        s.kontrol("WAL: kaydedilmiş değişiklikler henüz WAL dosyasında", os.path.getsize(wal_yol + "-wal") > 0)
        b.execute("BEGIN IMMEDIATE")
        b.execute("INSERT INTO kurumlar (kod, ad) VALUES (?, ?)", ("kaydedilmemis", "Kaydedilmemiş kurum"))
        _, wal_sonuc = yedek_al.yedek_al(wal_yol, [os.path.join(klasor, "wal_yedek")], parola, simdi=zaman)
        b.execute("ROLLBACK")
    finally:
        b.close()
    wal_hedef = os.path.join(klasor, "wal_geri.db")
    ygy.hedefe_yukle(wal_sonuc[0]["yol"], parola, wal_hedef)
    gb = vt.baglan(wal_hedef)
    try:
        s.kontrol("WAL: yedek, WAL'daki kaydedilmiş bütün işlemleri içerir (6.1 sonuçları aynı)",
                  pdurum.durum_hesapla(gb, DEGERLEME) == beklenen)
        s.esit("WAL: kaydedilmemiş işlem yedeğe girmedi", gb.execute(
            "SELECT COUNT(*) FROM kurumlar WHERE kod = ?", ("kaydedilmemis",)).fetchone()[0], 0)
        s.esit("WAL: integrity_check = ok", gb.execute("PRAGMA integrity_check").fetchone()[0], "ok")
    finally:
        gb.close()

    # Denetçi bulguları: eski yan dosyalar, onay sırasında değişen canlı veritabanı
    bayat_kaynak = os.path.join(klasor, "bayat_kaynak.db")
    vt.kur(bayat_kaynak)
    b = vt.baglan(bayat_kaynak)
    try:
        b.execute("INSERT INTO kurumlar (kod, ad) VALUES (?, ?)", ("yedekte_yok", "Yedekte olmayan kurum"))
        bayat_wal = dosya_oku(bayat_kaynak + "-wal")
    finally:
        b.close()
    bayat_klasoru = os.path.join(klasor, "bayat")
    os.makedirs(bayat_klasoru)
    bayat_hedef = os.path.join(bayat_klasoru, "hedef.db")
    dosya_yaz(bayat_hedef + "-wal", bayat_wal)
    s.reddedilmeli("--hedef yanında eski -wal dosyası varsa yazılmaz (yedeğe karışırdı)",
                   lambda: ygy.hedefe_yukle(yedek, parola, bayat_hedef), (yo.YedekHatasi,), "yan dosya")
    s.esit("   hedef oluşmadı, eski -wal yerinde duruyor", sorted(os.listdir(bayat_klasoru)), ["hedef.db-wal"])
    s.reddedilmeli("canlı veritabanı yokken yanında eski -wal varsa geri yüklenmez",
                   lambda: ygy.canliya_yukle(yedek, parola, bayat_hedef, lambda *a: True), (yo.YedekHatasi,),
                   "yan dosya")
    s.esit("   canlı veritabanı oluşmadı", sorted(os.listdir(bayat_klasoru)), ["hedef.db-wal"])

    def onayda_kayit_gir(*_):
        # Onay ekranı açıkken başka bir program kayıt girip kapanıyor
        diger = vt.baglan(canli)
        try:
            diger.execute("INSERT INTO kurumlar (kod, ad) VALUES (?, ?)", ("onayda_girilen", "Onayda girilen"))
        finally:
            diger.close()
        return True

    def onayda_girilen_sayisi():
        k = yo.okuma_baglantisi(canli)
        try:
            return k.execute("SELECT COUNT(*) FROM kurumlar WHERE kod = ?", ("onayda_girilen",)).fetchone()[0]
        finally:
            k.close()

    canli_once = sorted(os.listdir(canli_klasoru))
    s.reddedilmeli("onay beklenirken canlı veritabanına kayıt girildiyse geri yüklenmez", lambda: ygy.canliya_yukle(
        yedek, parola, canli, onayda_kayit_gir, simdi=datetime(2026, 11, 10, 13, 0, 0)), (yo.YedekHatasi,),
        "yeni kayıt girildi")
    s.esit("   onayda girilen kayıt canlı veritabanında duruyor", onayda_girilen_sayisi(), 1)
    s.esit("   bu retten sonra klasörde yeni .eski kalmadı", sorted(os.listdir(canli_klasoru)), canli_once)

    eski_stdin = sys.stdin
    try:
        sys.stdin = io.StringIO("parola girdisi\n")
        s.reddedilmeli("gerçek terminal yoksa parola sorulmaz (ekranda görünebilirdi)",
                       lambda: yo.parola_al("Parola: "), (yo.YedekHatasi,), "terminal")
    finally:
        sys.stdin = eski_stdin
    p_bozuk = bytearray(veri)
    p_bozuk[10] = 5
    reddedilen("scrypt p sınırın üstündeyse scrypt çalışmadan reddedilir", bytes(p_bozuk), icerir="geçersiz")
    # 3c öncesi şemalı (strateji tabloları olmayan) uydurma veritabanının geçerli şifreli yedeği
    eski_baytlar, eski_ust = yo.anlik_goruntu(eski_sema_veritabani(os.path.join(klasor, "eski_sema.db")))
    reddedilen("3c öncesi şemalı yedek geri yüklenmez", yo.sifrele(yo.paketle(eski_baytlar, eski_ust), parola),
               icerir="3c öncesi")

    # Komut satırı: anlaşılır hata, traceback yok, parola ekranda yok
    cli_hedef = os.path.join(klasor, "cli_hedef.db")
    kod, cikti = cli_calistir(ygy, [yedek, "--hedef", cli_hedef], parola_sor=lambda: yanlis)
    s.esit("komut satırı, yanlış parola: çıkış kodu 1", kod, 1)
    s.kontrol("komut satırı, yanlış parola: anlaşılır mesaj, traceback yok",
              "[HATA]" in cikti and "parola yanlış" in cikti and "Traceback" not in cikti, cikti)
    s.kontrol("komut satırı: parola çıktıda geçmez", parola not in cikti and yanlis not in cikti)
    s.kontrol("komut satırı, yanlış parola: hedef dosya oluşmadı", not os.path.exists(cli_hedef))
    kesik = os.path.join(klasor, "kesik.ptyedek")
    dosya_yaz(kesik, veri[:len(veri) // 2])
    kod, cikti = cli_calistir(ygy, [kesik, "--hedef", cli_hedef], parola_sor=lambda: parola)
    s.kontrol("komut satırı, kesik dosya: çıkış 1, 'kesik' mesajı, traceback yok",
              kod == 1 and "kesik" in cikti and "Traceback" not in cikti, f"{kod}: {cikti}")
    s.kontrol("komut satırı, kesik dosya: hedef dosya oluşmadı", not os.path.exists(cli_hedef))
    kod, cikti = cli_calistir(ygy, [yedek, "--hedef", cli_hedef], parola_sor=lambda: parola)
    s.kontrol("komut satırı, doğru parola: hedefe yazıldı", kod == 0 and dokum(cli_hedef) == dokum(kaynak),
              f"{kod}: {cikti}")
    cli_klasoru = os.path.join(klasor, "cli_yedek")
    kod, cikti = cli_calistir(yedek_al, ["--veritabani", kaynak], YEDEK_KLASORLERI=[cli_klasoru],
                              parola_iki_kez=lambda: parola)
    s.kontrol("yedek_al komut satırı: çıkış 0, yedek doğrulandı",
              kod == 0 and "[TAMAM]" in cikti and len(os.listdir(cli_klasoru)) == 1, f"{kod}: {cikti}")
    s.kontrol("yedek_al komut satırı: parola çıktıda geçmez", parola not in cikti)
    kod, cikti = cli_calistir(yedek_al, ["--veritabani", os.path.join(klasor, "yok.db")],
                              YEDEK_KLASORLERI=[cli_klasoru], parola_iki_kez=lambda: parola)
    s.kontrol("yedek_al komut satırı: olmayan veritabanı için anlaşılır hata, traceback yok",
              kod == 1 and "bulunamadı" in cikti and "Traceback" not in cikti, f"{kod}: {cikti}")

    # Durum raporundaki "son yedek" satırı
    durum_klasoru = os.path.join(klasor, "durum")
    os.makedirs(durum_klasoru)
    klasorler = [durum_klasoru, os.path.join(klasor, "olmayan_klasor")]
    metin, uyari = pdurum.yedek_durumu(klasorler, zaman, 7)
    s.kontrol("son yedek: hiç yedek yoksa uyarı", uyari and "bulunamadı" in metin, metin)
    for ad in ["portfoy_20261101_090000.ptyedek", ".gecici_ab12cd34.ptyedek", "portfoy_20261199_000000.ptyedek",
               "notlar.txt"]:
        dosya_yaz(os.path.join(durum_klasoru, ad), b"")
    metin, uyari = pdurum.yedek_durumu(klasorler, zaman, 7)
    s.kontrol("son yedek: 9 gün önceki yedek 7 günden eski, uyarı", uyari and "9 gün" in metin, metin)
    dosya_yaz(os.path.join(durum_klasoru, "portfoy_20261109_080000_2.ptyedek"), b"")
    metin, uyari = pdurum.yedek_durumu(klasorler, zaman, 7)
    s.kontrol("son yedek: 1 günlük yedek, uyarı yok, en yenisi seçilir",
              not uyari and "portfoy_20261109_080000_2" in metin, metin)

    # --kontrol: hiçbir şey yazmadan karşılaştırır
    r = ygy.kontrol_et(yedek, parola, kaynak)
    s.kontrol("--kontrol: yedek kaynakla aynı", r["sema_ayni"] and all(t["ayni"] for t in r["tablolar"]))
    b = vt.baglan(kaynak)
    try:
        pk.fiyat_ekle(b, "gram_altin", "2026-11-09", vt.fiyat_coz("4900"), bugun=BUGUN)
    finally:
        b.close()
    once_kaynak = (dosya_sha(kaynak), sorted(os.listdir(klasor)))
    r = ygy.kontrol_et(yedek, parola, kaynak)
    s.esit("--kontrol: yedekten sonra eklenen fiyat yalnızca fiyatlar tablosunda fark gösterir",
           [t["tablo"] for t in r["tablolar"] if not t["ayni"]], ["fiyatlar"])
    s.esit("--kontrol hiçbir dosya yazmaz", (dosya_sha(kaynak), sorted(os.listdir(klasor))), once_kaynak)


# ---------------------------------------------------------------------------
# 9) Strateji geçişi


P10_BP = {"gram_altin": 2500, "sp500": 2500, "bist100": 2500, "tl_mevduat": 2500}
P7T_BP = {"gram_altin": 4000, "sp500": 4000, "tl_mevduat": 2000}  # uydurma P7


def ayak_ozeti(strateji_sonucu):
    """{ayak: (hedef_bp, hedef_kurus, fark_kurus, hedefte)}"""
    return {a["ayak"]: (a["hedef_bp"], a["hedef_kurus"], a["fark_kurus"], a["hedefte"])
            for a in strateji_sonucu["ayaklar"]}


def strateji_gecisi(s, klasor):
    print("\n9) Strateji geçişi: 2026-01-01 P10, 2027-06-01 uydurma P7T (beklenenler elle hesaplandı)")
    b = yeni_veritabani(klasor, "gecis.db")
    try:
        senaryo(b)
        once = pdurum.durum_hesapla(b, DEGERLEME)
        ozet = pk.strateji_ekle(b, "P7T", "Uydurma P7", "2027-06-01", P7T_BP, bugun=BUGUN)
        s.esit("P7T özeti: önceki P10, sonraki yok, geçmiş değil", (ozet["onceki"], ozet["sonraki"], ozet["gecmis"]),
               (("P10", "2026-01-01"), None, False))
        s.kontrol("geleceğe bakma: P7T eklenince 2026-11-10 raporu birebir aynı",
                  pdurum.durum_hesapla(b, DEGERLEME) == once)

        d1 = pdurum.durum_hesapla(b, "2027-05-31")["strateji"]
        s.esit("2027-05-31: geçerli strateji P10", (d1["kod"], d1["baslangic"]), ("P10", "2026-01-01"))
        s.esit("2027-05-31: dört ayak %25, hedef tutarı 34.000,00", ayak_ozeti(d1), {
            "gram_altin": (2500, tl("34000"), tl("21000"), True), "sp500": (2500, tl("34000"), -tl("9000"), True),
            "bist100": (2500, tl("34000"), -tl("8000"), True), "tl_mevduat": (2500, tl("34000"), -tl("4000"), True)})

        d = pdurum.durum_hesapla(b, "2027-06-01")
        d2 = d["strateji"]
        s.esit("2027-06-01: geçerli strateji P7T", (d2["kod"], d2["baslangic"]), ("P7T", "2027-06-01"))
        s.esit("2027-06-01: hedef tutarları 54.400 / 54.400 / 27.200, farklar +600 / −29.400 / +2.800",
               {k: v for k, v in ayak_ozeti(d2).items() if k != "bist100"},
               {"gram_altin": (4000, tl("54400"), tl("600"), True), "sp500": (4000, tl("54400"), -tl("29400"), True),
                "tl_mevduat": (2000, tl("27200"), tl("2800"), True)})
        s.esit("2027-06-01: hedefte olmayan bist100 'hedef %0' satırıyla, fark +26.000", ayak_ozeti(d2)["bist100"],
               (0, 0, tl("26000"), False))
        s.esit("2027-06-01: ayak sırası kayıt sırasıyla", [a["ayak"] for a in d2["ayaklar"]],
               ["gram_altin", "sp500", "bist100", "tl_mevduat"])
        s.esit("2027-06-01: ağırlıkların toplamı 1", sum(a["agirlik"] for a in d2["ayaklar"]), Decimal(1))
        s.esit("2027-06-01: fark TL'lerin toplamı 0", sum(a["fark_kurus"] for a in d2["ayaklar"]), 0)
        ekran = ekran_ciktisi(pdurum.durum_yaz, d)
        bist_satiri = next((x for x in ekran.splitlines() if x.startswith("bist100")), "")
        s.kontrol("ekran: P7T başlığı, bist100 satırında %0,00 ve 'hedefte yok'",
                  "STRATEJİ AĞIRLIKLARI: P7T (başlangıç 2027-06-01" in ekran and "%0,00" in bist_satiri
                  and "hedefte yok" in bist_satiri, bist_satiri)
        yeni = pdurum.yeni_para_hesapla(d, tl("20000"))
        s.esit("P7T'de 20.000 TL yeni para: hepsi sp500'e (oranı en düşük), bist100'e hiç",
               {r["ayak"]: r["ekle_kurus"] for r in yeni["satirlar"]},
               {"gram_altin": 0, "sp500": tl("20000"), "bist100": 0, "tl_mevduat": 0})

        pk.strateji_ekle(b, "P10", "P10'a dönüş (uydurma)", "2028-01-01", P10_BP, bugun=BUGUN)
        secilen = [(x["kod"], x["baslangic"]) for x in (pk.gecerli_strateji(b, "2027-12-31"),
                                                         pk.gecerli_strateji(b, "2028-01-01"))]
        s.esit("aynı kodla (P10) farklı tarihte ikinci strateji eklenir; iki tarihte doğrusu seçilir", secilen,
               [("P7T", "2027-06-01"), ("P10", "2028-01-01")])

        d0 = pdurum.durum_hesapla(b, "2025-12-31")
        s.esit("strateji yokken (2025-12-31): tanımlı değil, hesaplanmadı",
               (d0["strateji"]["tanimli"], d0["strateji"]["hesaplandi"], d0["strateji"]["kod"]), (False, False, None))
        ekran = ekran_ciktisi(pdurum.durum_yaz, d0)
        s.kontrol("strateji yokken rapor çökmez ve 'tanımlı değil' yazar",
                  "Geçerli strateji: tanımlı değil" in ekran and "Strateji tanımlı değil" in ekran)
        yeni = pdurum.yeni_para_hesapla(d0, tl("1000"))
        s.kontrol("strateji yokken yeni para hesabı yapılmaz, nedeni yazılır",
                  not yeni["yapildi"] and "tanımlı değil" in yeni["neden"], str(yeni))

        s.reddedilmeli("P7T başladıktan sonra (bugün 2027-06-02) silinemez", lambda: pk.strateji_sil(
            b, "2027-06-01", bugun=date(2027, 6, 2)), icerir="başlamış")
        s.reddedilmeli("bugün başlayan strateji silinemez", lambda: pk.strateji_sil(
            b, "2027-06-01", bugun=date(2027, 6, 1)), icerir="başlamış")
        s.reddedilmeli("olmayan tarihli strateji silinemez", lambda: pk.strateji_sil(b, "2030-01-01", bugun=BUGUN),
                       icerir="bulunamadı")
        # Veritabanı tetikleyicisi gerçek saate baktığı için silme testi bilerek çok uzak bir tarihle yapılır
        pk.strateji_ekle(b, "UZAK", "Uydurma uzak strateji", "2099-01-01", P10_BP, bugun=BUGUN)
        pk.strateji_sil(b, "2099-01-01", bugun=BUGUN)
        kalan = [tuple(r) for r in b.execute("SELECT kod, baslangic_tarihi FROM stratejiler ORDER BY baslangic_tarihi")]
        hedef_sayisi = b.execute("SELECT COUNT(*) FROM strateji_hedefleri").fetchone()[0]
        s.esit("gelecekteki strateji hedefleriyle silindi, diğerleri yerinde", (kalan, hedef_sayisi),
               ([("P10", "2026-01-01"), ("P7T", "2027-06-01"), ("P10", "2028-01-01")], 4 + 3 + 4))

        pk.strateji_ekle(b, "G", "Uydurma geçmiş", "2026-06-01", {"gram_altin": 10000}, gecmis_onayli=True,
                         bugun=BUGUN)
        dg = pdurum.durum_hesapla(b, DEGERLEME)["strateji"]
        s.esit("geçmiş tarihli strateji (onaylı) 2026-11-10 raporunu bilerek değiştirir",
               (dg["kod"], [(a["ayak"], a["hedefte"]) for a in dg["ayaklar"]]),
               ("G", [("gram_altin", True), ("sp500", False), ("bist100", False), ("tl_mevduat", False)]))
    finally:
        b.close()

    b = yeni_veritabani(klasor, "tek_ayak.db")
    try:
        tanimlar(b)
        pk.islem_kaydet(b, "2026-11-01", "ACILIS", [Bacak("a_altin", m("10"))], bugun=BUGUN)
        pk.fiyat_ekle(b, "gram_altin", DEGERLEME, vt.fiyat_coz("5000"), bugun=BUGUN)
        d = pdurum.durum_hesapla(b, DEGERLEME)["strateji"]
        # 2026-10-31: P10 geçerli, hesaplar henüz açılmamış (kova boş)
        bos = pdurum.yeni_para_hesapla(pdurum.durum_hesapla(b, "2026-10-31"), 0)
        s.esit("boş kova ve yeni para 0: hesap çökmez, herkese 0",
               (bos["yapildi"], [r["ekle_kurus"] for r in bos["satirlar"]]), (True, [0, 0, 0, 0]))
        s.esit("hedefte olup elde olmayan ayaklar değer 0 ile görünür",
               [(a["ayak"], a["deger_kurus"]) for a in d["ayaklar"]],
               [("gram_altin", tl("50000")), ("sp500", 0), ("bist100", 0), ("tl_mevduat", 0)])
        pk.strateji_ekle(b, "G2", "Uydurma tek ayak", "2026-11-05", {"gram_altin": 10000}, gecmis_onayli=True,
                         bugun=BUGUN)
        d = pdurum.durum_hesapla(b, DEGERLEME)["strateji"]
        s.esit("hedefte olmayan ayağın sıfır bakiyeli hesabı satır üretmez", [a["ayak"] for a in d["ayaklar"]],
               ["gram_altin"])
    finally:
        b.close()


# ---------------------------------------------------------------------------
# 10) Su doldurma

RASTGELE_DURUM = 3000
RASTGELE_TOHUM = 20261112


def acgozlu_dagit(degerler, hedefler, yeni_para):
    """Bağımsız yöntem: parayı kuruş kuruş, her seferinde oranı (değer / ağırlık) en düşük ayağa verir.

    Eşitlikte alfabetik olarak önce gelen ayak alır. Karşılaştırma tam sayı çapraz çarpımıyla yapılır.
    """
    sonuc = {a: 0 for a in set(degerler) | set(hedefler)}
    ayaklar = sorted(hedefler)
    for _ in range(yeni_para):
        enk = ayaklar[0]
        for a in ayaklar[1:]:
            if (degerler.get(a, 0) + sonuc[a]) * hedefler[enk] < (degerler.get(enk, 0) + sonuc[enk]) * hedefler[a]:
                enk = a
        sonuc[enk] += 1
    return sonuc


def su_doldurma(s):
    print("\n10) Yeni para dağılımı (su doldurma): plan 5.3 örnekleri ve rastgele karşılaştırma")
    dagit = pdurum.yeni_para_dagit
    degerler = {"gram_altin": tl("40000"), "sp500": tl("30000"), "bist100": tl("20000"), "tl_mevduat": tl("10000")}
    s.esit("örnek 1 (yetmiyor): tl_mevduat +12.500, bist100 +2.500", dagit(degerler, P10_BP, tl("15000")),
           {"gram_altin": 0, "sp500": 0, "bist100": tl("2500"), "tl_mevduat": tl("12500")})
    s.esit("örnek 2 (yetiyor, artıyor): +2.500 / +12.500 / +22.500 / +32.500", dagit(degerler, P10_BP, tl("70000")),
           {"gram_altin": tl("2500"), "sp500": tl("12500"), "bist100": tl("22500"), "tl_mevduat": tl("32500")})
    s.esit("örnek 3 (hedefi %0 olan bist100 elde): +2.000 / +22.000 / +16.000, bist100 0", dagit(
        {"gram_altin": tl("50000"), "sp500": tl("30000"), "bist100": tl("30000"), "tl_mevduat": tl("10000")},
        P7T_BP, tl("40000")),
        {"gram_altin": tl("2000"), "sp500": tl("22000"), "bist100": 0, "tl_mevduat": tl("16000")})
    s.esit("örnek 4 (kalan 2 kuruş, eşitlikte alfabetik): sp500 8.666,67, bist100 7.666,67, tl 3.666,66", dagit(
        {"gram_altin": tl("55000"), "sp500": tl("25000"), "bist100": tl("26000"), "tl_mevduat": tl("30000")},
        P10_BP, tl("20000")),
        {"gram_altin": 0, "sp500": tl("8666,67"), "bist100": tl("7666,67"), "tl_mevduat": tl("3666,66")})
    s.esit("örnek 5a (3334/3333/3333, 100 kuruş): 34 / 33 / 33",
           dagit({"a": 0, "b": 0, "c": 0}, {"a": 3334, "b": 3333, "c": 3333}, 100), {"a": 34, "b": 33, "c": 33})
    s.esit("örnek 5b (P10, değerler 0, 2 kuruş): bist100 1, gram_altin 1", dagit({}, P10_BP, 2),
           {"gram_altin": 1, "sp500": 0, "bist100": 1, "tl_mevduat": 0})

    rnd = random.Random(RASTGELE_TOHUM)
    sayac = {"durum": 0, "toplam": 0, "eksi": 0, "hedefsiz": 0, "sira": 0, "oran": 0}
    en_buyuk = 0
    baslangic = time.perf_counter()
    while sayac["durum"] < RASTGELE_DURUM:
        n = rnd.randint(1, 6)
        adlar = [f"x{i}" for i in range(n + rnd.randint(0, 2))]
        kesimler = sorted(rnd.sample(range(1, 10000), n - 1))
        agirliklar = [y - x for x, y in zip([0] + kesimler, kesimler + [10000])]
        hedefler = dict(zip(adlar[:n], agirliklar))
        degerler = {a: rnd.randint(0, 5000) for a in adlar}
        yeni_para = rnd.randint(0, 800)
        sayac["durum"] += 1
        e = dagit(degerler, hedefler, yeni_para)
        g = acgozlu_dagit(degerler, hedefler, yeni_para)
        sayac["toplam"] += sum(e.values()) != yeni_para
        sayac["eksi"] += any(x < 0 for x in e.values())
        sayac["hedefsiz"] += any(e[a] for a in adlar if a not in hedefler)
        ters = dagit(dict(reversed(list(degerler.items()))), dict(reversed(list(hedefler.items()))), yeni_para)
        sayac["sira"] += ters != e
        en_buyuk = max(en_buyuk, max(abs(e[a] - g[a]) for a in e))
        # Para alan i ile her hedefli j için, 1 kuruş payıyla: (v_i + e_i − 1) / w_i ≤ (v_j + e_j + 1) / w_j
        sayac["oran"] += any(
            (degerler[i] + e[i] - 1) * hedefler[j] > (degerler[j] + e[j] + 1) * hedefler[i]
            for i in hedefler if e[i] > 0 for j in hedefler)
    sure = time.perf_counter() - baslangic
    print(f"   {RASTGELE_DURUM} rastgele durum (tohum {RASTGELE_TOHUM}): kuruş kuruş yöntemle en büyük fark "
          f"{en_buyuk} kuruş, süre {sure:.1f} sn")
    s.esit("rastgele: her durumda toplam = yeni para", sayac["toplam"], 0)
    s.esit("rastgele: eksi ekleme yok", sayac["eksi"], 0)
    s.esit("rastgele: hedefi olmayan ayağa para gitmez", sayac["hedefsiz"], 0)
    s.esit("rastgele: girdi sırası değişince sonuç aynı", sayac["sira"], 0)
    s.kontrol("rastgele: bağımsız kuruş kuruş yöntemle en büyük fark ≤ 1 kuruş", en_buyuk <= 1, f"{en_buyuk}")
    s.esit("rastgele: para alan ayağın oranı diğerlerinden yüksek değil (1 kuruş payıyla)", sayac["oran"], 0)

    s.reddedilmeli("eksi yeni para", lambda: dagit({}, P10_BP, -1), (ValueError,))
    s.reddedilmeli("hedef toplamı 9999", lambda: dagit({}, {**P10_BP, "sp500": 2499}, 100), (ValueError,))
    s.reddedilmeli("hedefte 0 bp", lambda: dagit({}, {"gram_altin": 10000, "sp500": 0}, 100), (ValueError,))
    s.esit("yeni para 0: herkese 0", dagit({"gram_altin": 5, "dolar": 7}, {"gram_altin": 10000}, 0),
           {"gram_altin": 0, "dolar": 0})


# ---------------------------------------------------------------------------
# 11) Komut satırı


def girdili_calistir(modul, argv, cevaplar, **degistir):
    """Komut satırını, input() yerine sırayla verilen cevaplarla çalıştırır."""
    sira = iter(cevaplar)
    modul.input = lambda _mesaj="": next(sira)
    try:
        return cli_calistir(modul, argv, **degistir)
    finally:
        del modul.input


def komut_satiri(s, klasor):
    print("\n11) Komut satırı: --yeni-para, strateji-ekle (geçmiş tarih onayı), strateji-liste, strateji-sil")
    yol = senaryo_veritabani(klasor, "cli_strateji.db")
    yedek_yok = [os.path.join(klasor, "cli_yedek_yok")]
    kod, cikti = cli_calistir(pdurum, ["--veritabani", yol, "--tarih", DEGERLEME, "--yeni-para", "20000"],
                              YEDEK_KLASORLERI=yedek_yok)
    s.kontrol("--yeni-para 20000: çıkış 0, 8.666,67 ve 7.666,67 yazar",
              kod == 0 and "8.666,67" in cikti and "7.666,67" in cikti, f"{kod}: {cikti[-400:]}")
    s.kontrol("--yeni-para: tablonun altında tavsiye uyarısı aynen yazar",
              "\nBu bir hesaptır, al-sat tavsiyesi değildir; karar sizindir.\n" in cikti)
    kod, cikti = cli_calistir(pdurum, ["--veritabani", yol, "--tarih", "2026-11-03", "--yeni-para", "1000"],
                              YEDEK_KLASORLERI=yedek_yok)
    s.kontrol("--yeni-para, fiyatı eksik hesap varken: 'Hesap yapılmadı' ve hesap kodları",
              kod == 0 and "Hesap yapılmadı" in cikti and "a_altin" in cikti and "tavsiyesi" not in cikti,
              f"{kod}: {cikti[-300:]}")
    kod, cikti = cli_calistir(pdurum, ["--veritabani", yol, "--yeni-para", "1.000"], YEDEK_KLASORLERI=yedek_yok)
    s.kontrol("--yeni-para 1.000: anlaşılır hata, çıkış 1", kod == 1 and "[HATA]" in cikti, f"{kod}: {cikti}")

    yol = os.path.join(klasor, "cli_kayit.db")
    vt.kur(yol)
    # Ayak sırası: gram_altin, sp500, bist100, tl_mevduat. 2026-06-01 gerçek bugüne göre geçmiştir.
    giris = ["P7T", "Uydurma P7", "", "2026-06-01", "40", "40", "", "20"]

    def strateji_sayisi():
        k = yo.okuma_baglantisi(yol)
        try:
            return k.execute("SELECT COUNT(*) FROM stratejiler").fetchone()[0]
        finally:
            k.close()

    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", yol, "strateji-ekle"], giris + ["h"])
    s.kontrol("strateji-ekle: geçmiş tarih uyarısına 'h' -> kayıt yok",
              kod == 0 and "geçmişte" in cikti and "Kaydedilmedi" in cikti and strateji_sayisi() == 1,
              f"{kod}: {cikti}")
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", yol, "strateji-ekle"], giris + ["e", ""])
    s.kontrol("strateji-ekle: geçmiş onayı 'e', özet onayı boş (varsayılan hayır) -> kayıt yok",
              kod == 0 and "ÖZET" in cikti and "Kaydedilmedi" in cikti and strateji_sayisi() == 1, f"{kod}: {cikti}")
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", yol, "strateji-ekle"], giris + ["e", "e"])
    s.kontrol("strateji-ekle: iki onay 'e' -> kaydedildi", kod == 0 and "Kaydedildi" in cikti
              and strateji_sayisi() == 2, f"{kod}: {cikti}")
    b = vt.baglan(yol)
    try:
        pk.strateji_ekle(b, "UZAK", "Uydurma uzak strateji", "2099-01-01", P10_BP)
    finally:
        b.close()
    kod, cikti = cli_calistir(islem_ekle, ["--veritabani", yol, "strateji-liste"])
    satirlar = {x[:10]: x for x in cikti.splitlines()}
    s.kontrol("strateji-liste: bugün geçerli olan (2026-06-01) işaretli, 2099 'gelecekte'",
              kod == 0 and "bugün geçerli" in satirlar.get("2026-06-01", "")
              and "gelecekte" in satirlar.get("2099-01-01", "") and "bugün" not in satirlar.get("2026-01-01", ""),
              cikti)
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", yol, "strateji-sil", "2099-01-01"], ["e"])
    s.kontrol("strateji-sil 2099-01-01: kod, ad ve hedefler gösterilir, onayla silinir",
              kod == 0 and "UZAK" in cikti and "gram_altin" in cikti and "Silindi" in cikti
              and strateji_sayisi() == 2, f"{kod}: {cikti}")
    kod, cikti = cli_calistir(islem_ekle, ["--veritabani", yol, "strateji-sil", "2026-01-01"])
    s.kontrol("strateji-sil 2026-01-01: başlamış strateji reddedilir, çıkış 1",
              kod == 1 and "başlamış" in cikti and strateji_sayisi() == 2, f"{kod}: {cikti}")


# ---------------------------------------------------------------------------
# 12) Şema göçü 2

# Göç 2'nin eklediği tetikleyiciler (beklenen_tetikleyiciler'den bağımsız, elle yazılmış liste)
GOC2_TETIKLEYICILERI = ("islem_uzerine_yazilamaz", "bacak_uzerine_yazilamaz", "varlik_uzerine_yazilamaz",
                        "ayak_uzerine_yazilamaz", "hesap_uzerine_yazilamaz", "islemli_hesabin_varligi_degismez")
# BEFORE UPDATE ya da BEFORE DELETE tetikleyicisi olan, bu yüzden INSERT OR REPLACE'e kapatılması gereken tablolar
KAPALI_TABLOLAR = ("islemler", "islem_bacaklari", "varliklar", "ayaklar", "hesaplar", "stratejiler",
                   "strateji_hedefleri")
_TETIKLEYICI_ADI = re.compile(r"^CREATE TRIGGER ([A-Za-z0-9_]+)")


def dosya_ozeti(yol):
    """(şema satırları, {tablo: satırlar}) (yazmayan bağlantıyla)."""
    baglanti = yo.okuma_baglantisi(yol)
    try:
        return yo.tablo_ozeti(baglanti)
    finally:
        baglanti.close()


def dosya_surumu(yol):
    baglanti = yo.okuma_baglantisi(yol)
    try:
        return vt.surum_oku(baglanti)
    finally:
        baglanti.close()


def dosya_tetikleyicileri(yol):
    baglanti = yo.okuma_baglantisi(yol)
    try:
        return {r[0] for r in baglanti.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    finally:
        baglanti.close()


def surum1_veritabani(klasor, ad):
    """kur(hedef_surum=1) ile sürüm 1 veritabanı kurar; 6.1 senaryosunu ve bir IPTAL kaydını yazar."""
    yol = os.path.join(klasor, ad)
    vt.kur(yol, hedef_surum=1)
    # baglan() sürüm 1'i açmaz (kur ister); ayarları aynı olan ham bağlantı kullanılır
    b = vt._ham_baglanti(yol)
    try:
        senaryo(b)
        pk.islem_iptal(b, 7)
    finally:
        b.close()
    return yol


def tek_deger(baglanti, sql, *parametreler):
    return baglanti.execute(sql, parametreler).fetchone()[0]


def goc_sirasi(surum):
    """GOCLER listesinde verilen sürümün sırası."""
    return next(i for i, (goc_surum, _, _) in enumerate(vt.GOCLER) if goc_surum == surum)


def sema_gocu_2(s, ana_klasor):
    print("\n12) Şema göçü 2: INSERT OR REPLACE kapatma, işlemli hesap kuralı, kur ve uyumluluk, ASCII rakam")
    klasor = os.path.join(ana_klasor, "goc2")
    os.makedirs(klasor)
    parola = secrets.token_urlsafe(18)
    yedek_klasoru = os.path.join(klasor, "yedekler")
    butunluk = (sqlite3.IntegrityError,)
    yeni_adlar = set(vt.beklenen_tetikleyiciler(2)) - set(vt.beklenen_tetikleyiciler(1))
    s.esit("göç 2'nin tetikleyici adları göç metninden çıkarılır", sorted(yeni_adlar), sorted(GOC2_TETIKLEYICILERI))
    tum = vt.beklenen_tetikleyiciler(vt.SEMA_SURUMU)
    s.kontrol("beklenen tetikleyici adları tekrar etmez", len(tum) == len(set(tum)), str(tum))

    # 1) Sürüm 1 veritabanı ve göç öncesi yedeği
    v1 = surum1_veritabani(klasor, "v1.db")
    s.esit("1) kur(hedef_surum=1): şema sürümü 1", dosya_surumu(v1), 1)
    s.esit("1) sürüm 1 dosyasında göç 2 tetikleyicisi yok", sorted(dosya_tetikleyicileri(v1) & yeni_adlar), [])
    s.reddedilmeli("1) sürüm 1 dosyasına baglan reddedilir, kur ister", lambda: vt.baglan(v1),
                   (vt.VeritabaniHatasi,), f"şema sürümü 1, beklenen {vt.SEMA_SURUMU}")
    _, sonuclar = yedek_al.yedek_al(v1, [yedek_klasoru], parola, simdi=datetime(2026, 11, 10, 12, 0, 0))
    yedek1 = sonuclar[0]["yol"]
    s.kontrol("1) sürüm 1 veritabanının yedeği yeni kodla alınır ve doğrulanır",
              sonuclar[0]["hata"] is None and yedek1 is not None, str(sonuclar))
    b = vt._ham_baglanti(v1)
    try:
        durum_once = pdurum.durum_hesapla(b, DEGERLEME)
    finally:
        b.close()
    sema_once, tablolar_once = dosya_ozeti(v1)

    # 2-4) Göç
    # hedef_surum=2: göç 2 tek başına sınanır (göç 3 bölüm 13'te)
    s.esit("2) kur mesajı", vt.kur(v1, hedef_surum=2), "Göç uygulandı: sürüm 1 -> 2.")
    s.esit("2) şema sürümü 2", dosya_surumu(v1), 2)
    sema_sonra, tablolar_sonra = dosya_ozeti(v1)
    veri_tablolari = sorted(set(tablolar_once) - {"sema_surumu"})
    s.kontrol("3) tablo listesi aynı", set(tablolar_once) == set(tablolar_sonra))
    s.kontrol(f"3) sema_surumu dışındaki {len(veri_tablolari)} tablonun bütün satırları birebir aynı",
              all(tablolar_once[t] == tablolar_sonra.get(t) for t in veri_tablolari))
    s.kontrol("3) sema_surumu: sürüm 1 satırı aynı, yalnızca sürüm 2 satırı eklendi",
              tablolar_sonra["sema_surumu"][:1] == tablolar_once["sema_surumu"]
              and len(tablolar_sonra["sema_surumu"]) == 2)
    s.esit("3) şemadan silinen ifade yok", [x for x in sema_once if x not in sema_sonra], [])
    eklenen = [x for x in sema_sonra if x not in sema_once]
    eklenen_adlar = [e.group(1) for e in map(_TETIKLEYICI_ADI.match, eklenen) if e]
    s.kontrol("3) şemaya eklenenler yalnızca göç 2'nin tetikleyicileri",
              len(eklenen_adlar) == len(eklenen) and sorted(eklenen_adlar) == sorted(GOC2_TETIKLEYICILERI),
              str(eklenen_adlar))
    # Sürüm 2 dosyasını baglan artık açmaz (kur ister); aynı ayarlı ham bağlantı kullanılır
    b = vt._ham_baglanti(v1)
    try:
        s.kontrol("3) göçten sonra durum raporu göçten öncekiyle aynı",
                  pdurum.durum_hesapla(b, DEGERLEME) == durum_once)
        s.kontrol("3) sema_uyumlu_mu: True", vt.sema_uyumlu_mu(b))
    finally:
        b.close()
    dokum_sonra = dokum(v1)
    s.kontrol("4) kur ikinci kez: zaten güncel", "zaten güncel (şema sürümü 2)" in vt.kur(v1, hedef_surum=2))
    s.kontrol("4) ikinci kur dökümü değiştirmez", dokum(v1) == dokum_sonra)

    # 5) Atomiklik: son ifadesi hatalı bir göç (yalnızca test süresince GOCLER'de, sonra geri alınır)
    atomik = surum1_veritabani(klasor, "atomik.db")
    atomik_once = dokum(atomik)
    asil_gocler = list(vt.GOCLER)
    # Sürüm 2 girdisi sırasıyla değil numarasıyla bulunur (GOCLER[-1] artık göç 3)
    vt.GOCLER[goc_sirasi(2)] = (2, "bozuk test göçü", vt.SEMA_2 + [
        "CREATE TRIGGER bozuk_goc BEFORE INSERT ON olmayan_tablo BEGIN SELECT 1; END"])
    try:
        s.reddedilmeli("5) son ifadesi hatalı göç hata verir", lambda: vt.kur(atomik), (sqlite3.OperationalError,),
                       "olmayan_tablo")
    finally:
        vt.GOCLER[:] = asil_gocler
    s.kontrol("5) hatalı göçten sonra döküm birebir aynı (yarım göç yok)", dokum(atomik) == atomik_once)
    s.esit("5) şema sürümü 1 kaldı", dosya_surumu(atomik), 1)
    s.esit("5) göç 2 tetikleyicilerinden hiçbiri oluşmadı", sorted(dosya_tetikleyicileri(atomik) & yeni_adlar), [])
    s.esit("5) GOCLER geri alındı, asıl göç sonra uygulanır", vt.kur(atomik, hedef_surum=2),
           "Göç uygulandı: sürüm 1 -> 2.")

    # 6) INSERT OR REPLACE reddi, yabancı anahtar açık ve kapalı (göç edilmiş senaryo verisinde)
    zaman = vt.utc_simdi()
    b_acik = vt._ham_baglanti(v1)  # sürüm 2 dosyası; ayarlar baglan ile aynı
    b_kapali = sqlite3.connect(v1, autocommit=True)
    try:
        s.esit("6) yabancı anahtarı kapalı bağlantıda denetim gerçekten kapalı",
               b_kapali.execute("PRAGMA foreign_keys").fetchone()[0], 0)
        a_altin = tek_deger(b_acik, "SELECT id FROM hesaplar WHERE kod = ?", "a_altin")
        altin = tek_deger(b_acik, "SELECT id FROM varliklar WHERE kod = ?", "gram_altin")
        gumus = tek_deger(b_acik, "SELECT id FROM varliklar WHERE kod = ?", "gram_gumus")
        plan_disi = tek_deger(b_acik, "SELECT id FROM kovalar WHERE kod = ?", "PLAN_DISI")
        iptal_edilen = tek_deger(b_acik, "SELECT iptal_edilen_islem_id FROM islemler WHERE tur = ?", "IPTAL")
        bacak = b_acik.execute("SELECT id, islem_id, hesap_id FROM islem_bacaklari ORDER BY id LIMIT 1").fetchone()
        denemeler = [
            ("islemler, aynı id (tarih ve tür değişir)",
             "INSERT OR REPLACE INTO islemler (id, tarih, tur, karar_kaynagi, kayit_zamani) VALUES (?, ?, ?, ?, ?)",
             (1, "2026-10-01", "ALIS", "kendi_kararim", zaman)),
            ("islemler, aynı iptal_edilen_islem_id (IPTAL kaydı silinirdi)",
             "INSERT OR REPLACE INTO islemler (tarih, tur, iptal_edilen_islem_id, kayit_zamani) VALUES (?, ?, ?, ?)",
             ("2026-11-09", "IPTAL", iptal_edilen, zaman)),
            ("islem_bacaklari, aynı id",
             "INSERT OR REPLACE INTO islem_bacaklari (id, islem_id, hesap_id, miktar_e8) VALUES (?, ?, ?, ?)",
             (bacak["id"], bacak["islem_id"], bacak["hesap_id"], 5)),
            ("islem_bacaklari, aynı (islem_id, hesap_id), yeni id",
             "INSERT OR REPLACE INTO islem_bacaklari (islem_id, hesap_id, miktar_e8) VALUES (?, ?, ?)",
             (bacak["islem_id"], bacak["hesap_id"], 5)),
            ("varliklar, aynı id (ayağı kaldırılır)",
             "INSERT OR REPLACE INTO varliklar (id, kod, ad, tur, birim, ayak_id) VALUES (?, ?, ?, ?, ?, NULL)",
             (altin, "gram_altin", "Gram altın", "metal", "gram")),
            ("ayaklar, aynı id (kod değişir)", "INSERT OR REPLACE INTO ayaklar (id, kod, ad) VALUES (?, ?, ?)",
             (1, "altin", "Altın")),
            ("hesaplar, aynı id (işlemli hesabın varlığı değişir)",
             "INSERT OR REPLACE INTO hesaplar (id, kod, kurum_id, varlik_id, kova_id, tur, acilis_tarihi) "
             "VALUES (?, ?, ?, ?, ?, ?, ?)",
             (a_altin, "a_altin", 1, gumus, plan_disi, "altin_hesabi", "2026-11-01")),
        ]
        for etiket, baglanti in (("FK açık", b_acik), ("FK kapalı", b_kapali)):
            for ad, sql, parametreler in denemeler:
                s.reddedilmeli(f"6) REPLACE reddedilir, {etiket}: {ad}", sql_islemde(baglanti, (sql, parametreler)),
                               butunluk, "üzerine yazılamaz")
        s.reddedilmeli("6) REPLACE reddedilir, FK kapalı: kaydedilmiş P10'un hedefi (strateji_hedefleri)",
                       sql_islemde(b_kapali, ("INSERT OR REPLACE INTO strateji_hedefleri (strateji_id, ayak_id, "
                                              "agirlik_bp) VALUES (?, ?, ?)", (1, 1, 9000))), butunluk, "eklenemez")
        # Aynı değerlerin aynen yeniden yazılması da reddedilir (sabit tablo adları)
        aynen = {
            "islemler": "INSERT OR REPLACE INTO islemler SELECT * FROM islemler WHERE rowid = ?",
            "islem_bacaklari": "INSERT OR REPLACE INTO islem_bacaklari SELECT * FROM islem_bacaklari WHERE rowid = ?",
            "varliklar": "INSERT OR REPLACE INTO varliklar SELECT * FROM varliklar WHERE rowid = ?",
            "ayaklar": "INSERT OR REPLACE INTO ayaklar SELECT * FROM ayaklar WHERE rowid = ?",
            "hesaplar": "INSERT OR REPLACE INTO hesaplar SELECT * FROM hesaplar WHERE rowid = ?",
        }
        for tablo, sql in aynen.items():
            s.reddedilmeli(f"6) REPLACE ile aynı değerleri yeniden yazma reddedilir, FK kapalı: {tablo}",
                           sql_islemde(b_kapali, (sql, (1,))), butunluk, "üzerine yazılamaz")
    finally:
        b_acik.close()
        b_kapali.close()
    s.kontrol("6) REPLACE denemelerinden sonra döküm değişmedi", dokum(v1) == dokum_sonra)

    # 6b) İşlemi olan hesabın varlığı ve kurumu (ayrı veritabanı; izinli UPDATE'ler burada yazılır)
    hk = senaryo_veritabani(klasor, "hesap_kurali.db")
    b_acik = vt.baglan(hk)
    b_kapali = sqlite3.connect(hk, autocommit=True)
    try:
        a_gumus = tek_deger(b_acik, "SELECT id FROM hesaplar WHERE kod = ?", "a_gumus")
        altin = tek_deger(b_acik, "SELECT id FROM varliklar WHERE kod = ?", "gram_altin")
        gumus = tek_deger(b_acik, "SELECT id FROM varliklar WHERE kod = ?", "gram_gumus")
        banka_b = tek_deger(b_acik, "SELECT id FROM kurumlar WHERE kod = ?", "banka_b")
        acil = tek_deger(b_acik, "SELECT id FROM kovalar WHERE kod = ?", "ACIL")
        s.kontrol("6b) a_gumus hesabının işlem bacağı var (kural için ön koşul)",
                  tek_deger(b_acik, "SELECT COUNT(*) FROM islem_bacaklari WHERE hesap_id = ?", a_gumus) > 0)
        for etiket, baglanti in (("FK açık", b_acik), ("FK kapalı", b_kapali)):
            s.reddedilmeli(f"6b) işlemli hesabın varlığı UPDATE reddedilir, {etiket}", sql_islemde(
                baglanti, ("UPDATE hesaplar SET varlik_id = ? WHERE id = ?", (altin, a_gumus))), butunluk,
                "değiştirilemez")
            s.reddedilmeli(f"6b) işlemli hesabın kurumu UPDATE reddedilir, {etiket}", sql_islemde(
                baglanti, ("UPDATE hesaplar SET kurum_id = ? WHERE id = ?", (banka_b, a_gumus))), butunluk,
                "değiştirilemez")
        once_hesap = tuple(b_acik.execute("SELECT * FROM hesaplar WHERE id = ?", (a_gumus,)).fetchone())
        try:
            b_acik.execute("UPDATE hesaplar SET varlik_id = varlik_id, kurum_id = kurum_id WHERE id = ?", (a_gumus,))
            b_kapali.execute("UPDATE hesaplar SET varlik_id = ?, kurum_id = kurum_id WHERE id = ?", (gumus, a_gumus))
            sonra_hesap = tuple(b_acik.execute("SELECT * FROM hesaplar WHERE id = ?", (a_gumus,)).fetchone())
            ayni_deger = sonra_hesap == once_hesap
        except sqlite3.DatabaseError as hata:
            ayni_deger = False
            print(f"      ({hata})")
        s.kontrol("6b) işlemli hesapta aynı değerle UPDATE (varlik_id, kurum_id) izinli, FK açık ve kapalı",
                  ayni_deger)
        try:
            b_acik.execute("UPDATE hesaplar SET kova_id = ? WHERE id = ?", (acil, a_gumus))
            kova = tek_deger(b_acik, "SELECT kova_id FROM hesaplar WHERE id = ?", a_gumus) == acil
        except sqlite3.DatabaseError:
            kova = False
        s.kontrol("6b) işlemli hesabın kovası UPDATE ile değişebilir (kural yalnızca varlık ve kurum)", kova)
        yeni = pk.hesap_ekle(b_acik, "yeni_gumus", "banka_a", "gram_gumus", "PLAN_DISI", "altin_hesabi",
                             "2026-11-01", bugun=BUGUN)
        s.kontrol("6b) normal hesap ekleme (portfoy_kayit.hesap_ekle) çalışır", isinstance(yeni, int) and yeni > 0)
        try:
            b_acik.execute("UPDATE hesaplar SET varlik_id = ? WHERE id = ?", (altin, yeni))
            b_kapali.execute("UPDATE hesaplar SET kurum_id = ? WHERE id = ?", (banka_b, yeni))
            izinli = tuple(b_acik.execute("SELECT varlik_id, kurum_id FROM hesaplar WHERE id = ?", (yeni,))
                           .fetchone()) == (altin, banka_b)
        except sqlite3.DatabaseError as hata:
            izinli = False
            print(f"      ({hata})")
        s.kontrol("6b) işlemsiz hesabın varlığı ve kurumu UPDATE ile değişebilir", izinli)
        yeni_altin = pk.hesap_ekle(b_acik, "yeni_altin", "banka_a", "gram_altin", "STRATEJI", "altin_hesabi",
                                   "2026-11-01", bugun=BUGUN)
        s.reddedilmeli("6b) strateji kovasındaki işlemsiz hesaba ayaksız varlık hâlâ reddedilir (eski kural)",
                       sql_islemde(b_acik, ("UPDATE hesaplar SET varlik_id = ? WHERE id = ?", (gumus, yeni_altin))),
                       butunluk, "ayağa bağlı")
        s.reddedilmeli("6b) aynı hesap kodu: UNIQUE hatası", lambda: pk.hesap_ekle(
            b_acik, "a_altin", "banka_a", "gram_altin", "STRATEJI", "altin_hesabi", "2026-11-01", bugun=BUGUN),
            butunluk, "UNIQUE")
        s.reddedilmeli("7) aynı varlık kodu: UNIQUE hatası", lambda: pk.varlik_ekle(
            b_acik, "gram_altin", "Altın", "metal", "gram"), butunluk, "UNIQUE")
        s.reddedilmeli("7) aynı ayak kodu (SQL): UNIQUE hatası", lambda: b_acik.execute(
            "INSERT INTO ayaklar (kod, ad) VALUES (?, ?)", ("gram_altin", "Altın")), butunluk, "UNIQUE")
    finally:
        b_acik.close()
        b_kapali.close()
    # Cevaplar: kod, ad, tür (1 = metal), birim (1 = gram), ayak (boş)
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", hk, "varlik-ekle"],
                                  ["gram_altin", "Altın", "1", "1", ""])
    s.kontrol("7) islem_ekle varlik-ekle aynı kod: 'bu kod zaten kayıtlı', çıkış 1",
              kod == 1 and "bu kod zaten kayıtlı" in cikti, f"{kod}: {cikti[-300:]}")
    # Cevaplar: kod, kurum (1 = banka_a), varlık (4 = gram_altin), kova (1 = STRATEJI), tür (1 = altin_hesabi),
    # açılış tarihi, açıklama (boş)
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", hk, "hesap-ekle"],
                                  ["a_altin", "1", "4", "1", "1", "2026-11-01", ""])
    s.kontrol("7) islem_ekle hesap-ekle aynı kod: 'bu kod zaten kayıtlı', çıkış 1",
              kod == 1 and "bu kod zaten kayıtlı" in cikti, f"{kod}: {cikti[-300:]}")

    # 8) Kalıcı kural: UPDATE/DELETE yasağı olan her tablo REPLACE'e kapalı listesindedir
    b = yo.okuma_baglantisi(v1)
    try:
        tetikler = b.execute("SELECT tbl_name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()
    finally:
        b.close()
    yasakli = {t for t, sql in tetikler if re.search(r"\bBEFORE\s+(UPDATE|DELETE)\b", sql)}
    # strateji_kovasi_ayak_ister gibi başka amaçlı BEFORE INSERT tetikleyicileri sayılmaz
    ekleme = {t for t, sql in tetikler if re.search(r"\bBEFORE\s+INSERT\b", sql)
              and re.search(r"üzerine yazılamaz|hedef eklenemez", sql)}
    s.esit("8) BEFORE UPDATE/DELETE tetikleyicisi olan tablolar = REPLACE'e kapalı tablolar listesi",
           sorted(yasakli), sorted(KAPALI_TABLOLAR))
    s.esit("8) kapalı tabloların hepsinde üzerine yazmayı reddeden BEFORE INSERT tetikleyicisi var",
           sorted(set(KAPALI_TABLOLAR) - ekleme), [])

    # 9) Sürüm 1 yedeği yeni kodla geri yüklenir, kur ile sürüm 2'ye geçer
    geri = os.path.join(klasor, "geri_v1.db")
    ust = ygy.hedefe_yukle(yedek1, parola, geri)
    s.esit("9) sürüm 1 yedeği yeni kodla açılır (üst bilgide sürüm 1)", ust["sema_surumu"], 1)
    s.reddedilmeli("9) geri yüklenen sürüm 1 dosyasına baglan reddedilir, kur ister", lambda: vt.baglan(geri),
                   (vt.VeritabaniHatasi,), "kur")
    s.esit("9) kur geri yüklenen dosyayı sürüm 2'ye geçirir", vt.kur(geri, hedef_surum=2),
           "Göç uygulandı: sürüm 1 -> 2.")
    sema_geri, tablolar_geri = dosya_ozeti(geri)
    s.kontrol("9) geri yükleme + kur sonrası şema doğrudan göç edilen dosyayla aynı", sema_geri == sema_sonra)
    s.kontrol("9) geri yükleme + kur sonrası bütün veri tabloları doğrudan göç edilen dosyayla aynı",
              all(tablolar_geri[t] == tablolar_sonra[t] for t in veri_tablolari))
    g, k = yo.okuma_baglantisi(geri), yo.okuma_baglantisi(v1)
    try:
        surumler = [[tuple(r) for r in x.execute("SELECT surum, aciklama FROM sema_surumu ORDER BY surum")]
                    for x in (g, k)]
    finally:
        g.close()
        k.close()
    s.kontrol("9) sema_surumu aynı (uygulama zamanı hariç)", surumler[0] == surumler[1] and len(surumler[0]) == 2)
    cli_hedef = os.path.join(klasor, "cli_geri_v1.db")
    kod, cikti = cli_calistir(ygy, [yedek1, "--hedef", cli_hedef], parola_sor=lambda: parola)
    s.kontrol("9) komut satırı, sürüm 1 yedeği: 'islem_ekle.py ... kur' bilgi satırı, çıkış 0",
              kod == 0 and "Bilgi:" in cikti and "islem_ekle.py" in cikti and " kur'" in cikti, f"{kod}: {cikti}")
    canli_geri = os.path.join(klasor, "canli_geri", "portfoy.db")
    os.makedirs(os.path.dirname(canli_geri))
    kod, cikti = cli_calistir(ygy, [yedek1, "--veritabani", canli_geri], parola_sor=lambda: parola,
                              onay_sor=lambda _soru: True)
    s.kontrol("9) komut satırı, sürüm 1 yedeği canlı yola: geri yüklenir, '--veritabani ... kur' bilgi satırı",
              kod == 0 and "Geri yüklendi" in cikti and "Bilgi:" in cikti and "--veritabani" in cikti
              and dosya_surumu(canli_geri) == 1, f"{kod}: {cikti}")
    _, sonuclar = yedek_al.yedek_al(v1, [yedek_klasoru], parola, simdi=datetime(2026, 11, 10, 13, 0, 0))
    yedek2 = sonuclar[0]["yol"]
    kod, cikti = cli_calistir(ygy, [yedek2, "--hedef", os.path.join(klasor, "cli_geri_v2.db")],
                              parola_sor=lambda: parola)
    # Kod sürüm 3 olduğu için sürüm 2 yedeği de artık eski sürümdür (sürüm 3 yedeği: bölüm 13)
    s.kontrol("9) komut satırı, sürüm 2 yedeği: 'kur' bilgi satırı var", kod == 0 and "Bilgi:" in cikti,
              f"{kod}: {cikti}")

    # 10) Göç öncesi yedek ile göç sonrası canlı: yalnızca şema ve sema_surumu farklı
    r = ygy.kontrol_et(yedek1, parola, v1)
    s.kontrol("10) göç öncesi yedek - göç sonrası canlı: şema FARKLI", not r["sema_ayni"])
    s.esit("10) farklı olan tek tablo sema_surumu", [t["tablo"] for t in r["tablolar"] if not t["ayni"]],
           ["sema_surumu"])
    s.esit("10) sema_surumu: yedek 1, canlı 2 satır",
           [(t["yedek"], t["canli"]) for t in r["tablolar"] if t["tablo"] == "sema_surumu"], [(1, 2)])
    r = ygy.kontrol_et(yedek2, parola, v1)
    s.kontrol("10) göçten sonra alınan yedek canlıyla tamamen aynı",
              r["sema_ayni"] and all(t["ayni"] for t in r["tablolar"]))

    # 11) 3c öncesi dosyada kur: açık hata, dosyanın içeriği değişmez
    eski = eski_sema_veritabani(os.path.join(klasor, "eski_3c.db"))
    eski_once = dokum(eski)
    s.reddedilmeli("11) 3c öncesi dosyada kur reddedilir ('zaten güncel' ya da ham hata değil)",
                   lambda: vt.kur(eski), (vt.VeritabaniHatasi,), "3c öncesi")
    s.kontrol("11) reddeden kur dosyanın içeriğini değiştirmedi", dokum(eski) == eski_once)
    bos = os.path.join(klasor, "bos.db")
    dosya_yaz(bos, b"")
    s.reddedilmeli("11) boş dosyaya baglan reddedilir, '3c öncesi' değil kur ister", lambda: vt.baglan(bos),
                   (vt.VeritabaniHatasi,), "şema sürümü 0")
    s.kontrol(f"11) boş dosyada kur: oluşturuldu (sürüm {vt.SEMA_SURUMU})",
              vt.kur(bos).startswith("Veritabanı oluşturuldu") and dosya_surumu(bos) == vt.SEMA_SURUMU)

    # 12) Tetikleyicisi eksik dosyalar
    eksik2 = os.path.join(klasor, "eksik_v2.db")
    vt.kur(eksik2)
    c = sqlite3.connect(eksik2, autocommit=True)
    try:
        c.execute("DROP TRIGGER bacak_uzerine_yazilamaz")
        s.kontrol("12) sema_uyumlu_mu eksik tetikleyiciyi görür", not vt.sema_uyumlu_mu(c))
    finally:
        c.close()
    s.reddedilmeli("12) tetikleyicisi eksik güncel sürüm dosyasına baglan reddedilir, adı mesajda",
                   lambda: vt.baglan(eksik2), (vt.VeritabaniHatasi,), "bacak_uzerine_yazilamaz")
    sha = dosya_sha(eksik2)
    s.reddedilmeli("12) tetikleyicisi eksik güncel sürüm dosyasında kur reddedilir, adı mesajda",
                   lambda: vt.kur(eksik2), (vt.VeritabaniHatasi,), "bacak_uzerine_yazilamaz")
    s.esit("12) reddeden kur dosyayı değiştirmedi (SHA-256)", dosya_sha(eksik2), sha)
    baytlar, ust = yo.anlik_goruntu(eksik2)
    eksik_yedek = os.path.join(klasor, "eksik.ptyedek")
    dosya_yaz(eksik_yedek, yo.sifrele(yo.paketle(baytlar, ust), parola))
    s.reddedilmeli("12) tetikleyicisi eksik yedek geri yüklenmez (yedek_coz), adı mesajda",
                   lambda: yo.yedek_coz(eksik_yedek, parola)[0].close(), (yo.YedekHatasi,),
                   "bacak_uzerine_yazilamaz")
    eksik1 = os.path.join(klasor, "eksik_v1.db")
    vt.kur(eksik1, hedef_surum=1)
    c = sqlite3.connect(eksik1, autocommit=True)
    try:
        c.execute("DROP TRIGGER islemler_silinemez")
    finally:
        c.close()
    eksik1_once = dokum(eksik1)
    sha = dosya_sha(eksik1)
    s.reddedilmeli("12) sürüm 1 tetikleyicisi eksikse kur göç etmeden durur, adı mesajda",
                   lambda: vt.kur(eksik1), (vt.VeritabaniHatasi,), "islemler_silinemez")
    s.esit("12) sürüm 1 kaldı", dosya_surumu(eksik1), 1)
    s.kontrol("12) dosya değişmedi (SHA-256 ve döküm)", dosya_sha(eksik1) == sha and dokum(eksik1) == eksik1_once)

    # 13) ASCII dışı rakamlar (Arapça-Hint, tam genişlik, Devanagari)
    for metin in ["٣", "１２", "१२", "１２,５"]:
        s.reddedilmeli(f"13) ASCII dışı rakam reddedilir: tutar_coz({metin!r})", lambda x=metin: vt.tutar_coz(x),
                       (vt.GirdiHatasi,))
    s.reddedilmeli("13) ASCII dışı rakamlı tarih reddedilir", lambda: vt.tarih_coz("２０２６-11-01"),
                   (vt.GirdiHatasi,))


GOC3_TABLOLARI = ("piyasa_kodlari",)
UYDURMA_TEFAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "veri", "tefas_uydurma.csv")


def surum2_veritabani(klasor, ad):
    """kur(hedef_surum=2) ile sürüm 2 dosyası: senaryo, bir IPTAL, üç eski kaynaktan fiyat (kaynak_ayrinti ve
    dosya_sha256 dolu satırlarla) ve fiyat id'lerinde bir boşluk."""
    yol = os.path.join(klasor, ad)
    vt.kur(yol, hedef_surum=2)
    b = vt._ham_baglanti(yol)
    try:
        senaryo(b)
        pk.islem_iptal(b, 7)
        tmg = tek_deger(b, "SELECT id FROM varliklar WHERE kod = ?", "TMG")
        zaman = "2026-11-09T08:00:00Z"
        b.executemany(
            "INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, kaynak_ayrinti, dosya_sha256, eklenme_zamani) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(tmg, "2026-11-05", 240_000_000, "tefas_dosya", "TEFAS Fon Verileri; uydurma", "c" * 64, zaman),
             (tmg, "2026-11-06", 241_000_000, "evds", "uydurma kontrol", None, zaman),
             (tmg, "2026-11-08", 243_000_000, "elle", None, None, zaman),
             (tmg, "2026-11-07", 242_000_000, "tefas_dosya", None, "d" * 64, zaman)],
        )
        b.execute("DELETE FROM fiyatlar WHERE varlik_id = ? AND tarih = ?", (tmg, "2026-11-08"))
    finally:
        b.close()
    return yol


def sema_gocu_3(s, ana_klasor):
    print("\n13) Şema göçü 3: fiyatlar yeniden kuruluyor ('binance' kaynağı), piyasa_kodlari tablosu")
    klasor = os.path.join(ana_klasor, "goc3")
    os.makedirs(klasor)
    parola = secrets.token_urlsafe(18)
    yedek_klasoru = os.path.join(klasor, "yedekler")
    butunluk = (sqlite3.IntegrityError,)
    s.esit("tablo listesi: sürüm 3 = sürüm 2 + piyasa_kodlari (fiyatlar_yeni yok)",
           sorted(vt.beklenen_tablolar(3)), sorted(vt.beklenen_tablolar(2) + list(GOC3_TABLOLARI)))
    s.esit("göç 3 tetikleyici eklemez", vt.beklenen_tetikleyiciler(3), vt.beklenen_tetikleyiciler(2))

    # Ön koşul: fiyatlar'a başvuran tetikleyici ve yabancı anahtar yok (göçün yeniden kurma sırası buna dayanır)
    yeni = os.path.join(klasor, "yeni.db")
    vt.kur(yeni)
    b = yo.okuma_baglantisi(yeni)
    try:
        tetik = [r[0] for r in b.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'")
                 if re.search(r"\bfiyatlar\b", r[1])]
        basvuran = [t for t in vt.beklenen_tablolar(vt.SEMA_SURUMU) if t != "fiyatlar" and tek_deger(
            b, "SELECT COUNT(*) FROM pragma_foreign_key_list(?) WHERE \"table\" = 'fiyatlar'", t)]
    finally:
        b.close()
    s.esit("ön koşul: fiyatlar'a başvuran tetikleyici yok", tetik, [])
    s.esit("ön koşul: fiyatlar'ı gösteren yabancı anahtar yok", basvuran, [])

    # 1) Sürüm 2 veritabanı, göç öncesi yedek ve durum
    v2 = surum2_veritabani(klasor, "v2.db")
    s.esit("1) kur(hedef_surum=2): şema sürümü 2", dosya_surumu(v2), 2)
    _, sonuclar = yedek_al.yedek_al(v2, [yedek_klasoru], parola, simdi=datetime(2026, 11, 10, 14, 0, 0))
    yedek_v2 = sonuclar[0]["yol"]
    s.kontrol("1) sürüm 2 yedeği alınır ve doğrulanır", sonuclar[0]["hata"] is None and yedek_v2 is not None)
    b = vt._ham_baglanti(v2)
    try:
        durum_once = pdurum.durum_hesapla(b, DEGERLEME)
        fiyatlar_once = [tuple(r) for r in b.execute("SELECT * FROM fiyatlar ORDER BY id")]
        en_buyuk_id = tek_deger(b, "SELECT MAX(id) FROM fiyatlar")
    finally:
        b.close()
    s.kontrol("1) hazırlık: fiyatlarda üç eski kaynak, ayrıntı ve SHA dolu satır, id boşluğu var",
              {r[4] for r in fiyatlar_once} == {"elle", "tefas_dosya", "evds"}
              and any(r[5] and r[6] for r in fiyatlar_once) and en_buyuk_id > len(fiyatlar_once))
    sema_once, tablolar_once = dosya_ozeti(v2)

    # 2-4) Göç
    s.esit("2) kur mesajı", vt.kur(v2), "Göç uygulandı: sürüm 2 -> 3.")
    s.esit("2) şema sürümü 3", dosya_surumu(v2), 3)
    sema_sonra, tablolar_sonra = dosya_ozeti(v2)
    veri_tablolari = sorted(set(tablolar_once) - {"sema_surumu"})
    s.esit("3) tablo listesi: yalnızca piyasa_kodlari eklendi", sorted(set(tablolar_sonra) - set(tablolar_once)),
           list(GOC3_TABLOLARI))
    s.kontrol(f"3) sema_surumu dışındaki {len(veri_tablolari)} tablonun iterdump satırları birebir aynı "
              "(fiyatlar dahil)", all(tablolar_once[t] == tablolar_sonra.get(t) for t in veri_tablolari))
    s.esit("3) piyasa_kodlari boş", tablolar_sonra["piyasa_kodlari"], [])
    s.kontrol("3) sema_surumu: önceki satırlar aynı, yalnızca sürüm 3 satırı eklendi",
              tablolar_sonra["sema_surumu"][:2] == tablolar_once["sema_surumu"]
              and len(tablolar_sonra["sema_surumu"]) == 3)
    silinen = [x for x in sema_once if x not in sema_sonra]
    eklenen = [x for x in sema_sonra if x not in sema_once]
    s.kontrol("3) şemadan çıkan tek ifade eski fiyatlar tablosu",
              len(silinen) == 1 and silinen[0].startswith("CREATE TABLE fiyatlar") and "'binance'" not in silinen[0],
              str(silinen))
    s.kontrol("3) şemaya eklenenler yeni fiyatlar tablosu ('binance' içerir) ve piyasa_kodlari",
              len(eklenen) == 2 and any(x.startswith('CREATE TABLE "fiyatlar"') and "'binance'" in x for x in eklenen)
              and any(x.startswith("CREATE TABLE piyasa_kodlari") for x in eklenen), str(eklenen))
    b = vt.baglan(v2)
    try:
        s.kontrol("3) fiyatlar satırları id dahil aynı",
                  [tuple(r) for r in b.execute("SELECT * FROM fiyatlar ORDER BY id")] == fiyatlar_once)
        s.kontrol("3) göçten sonra baglan açar, durum raporu göçten öncekiyle aynı",
                  pdurum.durum_hesapla(b, DEGERLEME) == durum_once)
        s.kontrol("3) sema_uyumlu_mu True, foreign_key_check boş",
                  vt.sema_uyumlu_mu(b) and b.execute("PRAGMA foreign_key_check").fetchall() == [])
    finally:
        b.close()
    dokum_sonra = dokum(v2)
    s.esit("4) kur ikinci kez: zaten güncel", vt.kur(v2), "Veritabanı zaten güncel (şema sürümü 3).")
    s.kontrol("4) ikinci kur dökümü değiştirmez", dokum(v2) == dokum_sonra)

    # 5) Atomiklik: sürüm 3'ün son ifadesi bozuk (yalnızca test süresince)
    atomik = surum2_veritabani(klasor, "atomik.db")
    atomik_once = dokum(atomik)
    asil_gocler = list(vt.GOCLER)
    vt.GOCLER[goc_sirasi(3)] = (3, "bozuk test göçü", vt.SEMA_3 + [
        "CREATE TRIGGER bozuk_goc BEFORE INSERT ON olmayan_tablo BEGIN SELECT 1; END"])
    try:
        s.reddedilmeli("5) son ifadesi hatalı göç 3 hata verir", lambda: vt.kur(atomik), (sqlite3.OperationalError,),
                       "olmayan_tablo")
    finally:
        vt.GOCLER[:] = asil_gocler
    s.kontrol("5) hatalı göçten sonra döküm birebir aynı (yarım göç yok)", dokum(atomik) == atomik_once)
    s.esit("5) şema sürümü 2 kaldı, fiyatlar_yeni ve piyasa_kodlari oluşmadı",
           (dosya_surumu(atomik), sorted(set(dosya_ozeti(atomik)[1]) & {"fiyatlar_yeni", "piyasa_kodlari"})), (2, []))
    s.esit("5) GOCLER geri alındı, asıl göç sonra uygulanır", vt.kur(atomik), "Göç uygulandı: sürüm 2 -> 3.")

    # 6) Yabancı anahtar ihlali olan sürüm 2 dosyasında göç yapılmaz
    denemeler = [
        ("yetim fiyat (kopyalamada yakalanır)", "fk_fiyat.db",
         "INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, ?, ?)",
         (9999, "2026-11-09", 1, "elle", "2026-11-09T08:00:00Z"), (sqlite3.IntegrityError,)),
        ("yetim işlem bacağı (göç sonu foreign_key_check yakalar)", "fk_bacak.db",
         "INSERT INTO islem_bacaklari (islem_id, hesap_id, miktar_e8) VALUES (?, ?, ?)", (1, 9999, 5),
         (vt.VeritabaniHatasi,)),
    ]
    for ad, dosya_adi, sql, parametreler, turler in denemeler:
        yol = surum2_veritabani(klasor, dosya_adi)
        c = sqlite3.connect(yol, autocommit=True)  # yabancı anahtar denetimi kapalı (varsayılan)
        try:
            c.execute(sql, parametreler)
        finally:
            c.close()
        once = dokum(yol)
        s.reddedilmeli(f"6) {ad}: kur göç etmez", lambda y=yol: vt.kur(y), turler)
        s.kontrol(f"6) {ad}: döküm aynı, sürüm 2 kaldı", dokum(yol) == once and dosya_surumu(yol) == 2)

    # 7) Sürüm 1 -> 3 ve şemaların aynılığı
    v1 = surum1_veritabani(klasor, "v1.db")
    s.esit("7) sürüm 1 dosyada kur: iki göç", vt.kur(v1), "Göç uygulandı: sürüm 1 -> 3.")
    s.kontrol("7) şema: 1->3 göç edilen = yeni kurulum = 2->3 göç edilen",
              dosya_ozeti(v1)[0] == dosya_ozeti(yeni)[0] == sema_sonra)

    # 8) Sürüm 2 yedeği yeni kodla geri yüklenir, kur ile 3'e geçer
    geri = os.path.join(klasor, "geri_v2.db")
    ust = ygy.hedefe_yukle(yedek_v2, parola, geri)
    s.esit("8) sürüm 2 yedeği yeni kodla açılır (üst bilgide sürüm 2)", ust["sema_surumu"], 2)
    s.reddedilmeli("8) geri yüklenen sürüm 2 dosyasına baglan reddedilir, kur ister", lambda: vt.baglan(geri),
                   (vt.VeritabaniHatasi,), "kur")
    s.esit("8) kur geri yüklenen dosyayı 3'e geçirir", vt.kur(geri), "Göç uygulandı: sürüm 2 -> 3.")
    sema_geri, tablolar_geri = dosya_ozeti(geri)
    s.kontrol("8) geri yükleme + kur sonrası şema ve veri tabloları doğrudan göç edilen dosyayla aynı",
              sema_geri == sema_sonra and all(tablolar_geri[t] == tablolar_sonra[t]
                                              for t in veri_tablolari + list(GOC3_TABLOLARI)))

    # 9) --kontrol: sürüm 2 yedek - sürüm 3 canlı; sonra sürüm 3 yedeği
    r = ygy.kontrol_et(yedek_v2, parola, v2)
    s.kontrol("9) göç öncesi yedek - göç sonrası canlı: şema FARKLI", not r["sema_ayni"])
    s.esit("9) farklı olan tek tablo sema_surumu", [t["tablo"] for t in r["tablolar"] if not t["ayni"]],
           ["sema_surumu"])
    s.esit("9) sema_surumu yedek 2, canlı 3; piyasa_kodlari yedek 0, canlı 0, aynı",
           [(t["tablo"], t["yedek"], t["canli"], t["ayni"]) for t in r["tablolar"]
            if t["tablo"] in ("sema_surumu", "piyasa_kodlari")],
           [("piyasa_kodlari", 0, 0, True), ("sema_surumu", 2, 3, False)])
    _, sonuclar = yedek_al.yedek_al(v2, [yedek_klasoru], parola, simdi=datetime(2026, 11, 10, 15, 0, 0))
    yedek_v3 = sonuclar[0]["yol"]
    r = ygy.kontrol_et(yedek_v3, parola, v2)
    s.kontrol("9) göçten sonra alınan yedek canlıyla tamamen aynı",
              r["sema_ayni"] and all(t["ayni"] for t in r["tablolar"]))
    kod, cikti = cli_calistir(ygy, [yedek_v3, "--hedef", os.path.join(klasor, "cli_geri_v3.db")],
                              parola_sor=lambda: parola)
    s.kontrol("9) komut satırı, sürüm 3 yedeği: bilgi satırı yok", kod == 0 and "Bilgi:" not in cikti,
              f"{kod}: {cikti}")

    # 10) Yeni kısıtlar
    b = vt.baglan(v2)
    try:
        tmg = tek_deger(b, "SELECT id FROM varliklar WHERE kod = ?", "TMG")
        dze = tek_deger(b, "SELECT id FROM varliklar WHERE kod = ?", "DZE")
        ekle = "INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, ?, ?)"
        try:
            sql_islemde(b, (ekle, (tmg, "2026-11-09", 5, "binance", "2026-11-09T08:00:00Z")))()
            binance = True
        except sqlite3.DatabaseError:
            binance = False
        s.kontrol("10) kaynak 'binance' kabul edilir", binance)
        s.reddedilmeli("10) bilinmeyen kaynak CHECK ile reddedilir",
                       sql_islemde(b, (ekle, (tmg, "2026-11-09", 5, "baska", "2026-11-09T08:00:00Z"))), butunluk,
                       "CHECK")
        s.reddedilmeli("10) aynı varlık, tarih, kaynak: UNIQUE korunur",
                       sql_islemde(b, (ekle, (tmg, "2026-11-05", 5, "tefas_dosya", "2026-11-09T08:00:00Z"))),
                       butunluk, "UNIQUE")
        pk_ekle = "INSERT INTO piyasa_kodlari (varlik_id, kaynak, kod) VALUES (?, ?, ?)"
        for ad, parametreler, icerir in [("küçük harfli kod", (tmg, "tefas_dosya", "tmg"), "CHECK"),
                                         ("bilinmeyen kaynak", (tmg, "elle", "TMG"), "CHECK"),
                                         ("olmayan varlık", (9999, "tefas_dosya", "TMG"), "FOREIGN KEY")]:
            s.reddedilmeli(f"10) piyasa_kodlari: {ad} reddedilir", sql_islemde(b, (pk_ekle, parametreler)), butunluk,
                           icerir)
        s.reddedilmeli("10) piyasa_kodlari: aynı kaynakta aynı kod iki varlığa bağlanamaz (UNIQUE)",
                       sql_islemde(b, (pk_ekle, (tmg, "tefas_dosya", "AAA")), (pk_ekle, (dze, "tefas_dosya", "AAA"))),
                       butunluk, "UNIQUE")
        yeni_id = pk.fiyat_ekle(b, "DZE", "2026-11-09", vt.fiyat_coz("1,31"), bugun=BUGUN)
        s.esit("10) göçten sonra elle fiyat eklenir, yeni id göçten önceki en büyük id + 1", yeni_id, en_buyuk_id + 1)
        pk.fiyat_sil(b, yeni_id)
        s.esit("10) fiyat-sil çalışır", tek_deger(b, "SELECT COUNT(*) FROM fiyatlar WHERE id = ?", yeni_id), 0)
    finally:
        b.close()

    # 11) piyasa_kodlari silinmiş sürüm 3 dosyası açılmaz
    eksik = os.path.join(klasor, "eksik_tablo.db")
    vt.kur(eksik)
    c = sqlite3.connect(eksik, autocommit=True)
    try:
        c.execute("DROP TABLE piyasa_kodlari")
    finally:
        c.close()
    s.reddedilmeli("11) piyasa_kodlari tablosu eksik dosyaya baglan reddedilir, adı mesajda", lambda: vt.baglan(eksik),
                   (vt.VeritabaniHatasi,), "piyasa_kodlari tablosu yok")
    s.reddedilmeli("11) piyasa_kodlari tablosu eksik dosyada kur reddedilir", lambda: vt.kur(eksik),
                   (vt.VeritabaniHatasi,), "piyasa_kodlari")


def fiyat_komutu(argv, cevaplar):
    """fiyat_yukle.py komutunu, onay sorusuna sırayla verilen cevaplarla çalıştırır (onayla islem_ekle'dedir)."""
    sira = iter(cevaplar)
    islem_ekle.input = lambda _mesaj="": next(sira)
    try:
        return cli_calistir(fiyat_yukle, argv)
    finally:
        del islem_ekle.input


def fiyat_yukleme(s, ana_klasor):
    print("\n14) Fiyat önceliği, piyasa kodları ve TEFAS dosyası yükleme (uydurma dosya)")
    klasor = os.path.join(ana_klasor, "fiyat_yukleme")
    os.makedirs(klasor)
    yol = senaryo_veritabani(klasor, "fiyat.db")
    baytlar = dosya_oku(UYDURMA_TEFAS)
    sha = hashlib.sha256(baytlar).hexdigest()

    # Öncelik
    sira = re.findall(r"WHEN '([a-z_]+)' THEN ([0-9]+)", vt.FIYAT_ONCELIGI_SQL)
    s.esit("öncelik sabiti FIYAT_KAYNAKLARI sırasıyla", sira, [(k, str(i)) for i, k in enumerate(vt.FIYAT_KAYNAKLARI)])
    s.esit("öncelik: elle > tefas_dosya > binance > evds", vt.FIYAT_KAYNAKLARI,
           ("elle", "tefas_dosya", "binance", "evds"))
    b = vt.baglan(yol)
    try:
        dze = tek_deger(b, "SELECT id FROM varliklar WHERE kod = ?", "DZE")
        for i, kaynak in enumerate(("evds", "binance", "tefas_dosya")):
            b.execute("INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, ?, ?)",
                      (dze, DEGERLEME, 100 + i, kaynak, vt.utc_simdi()))
        secilen = []
        for _ in range(4):
            f = pdurum.fiyat_sec(b, dze, DEGERLEME)
            secilen.append(f["kaynak"])
            b.execute("DELETE FROM fiyatlar WHERE varlik_id = ? AND tarih = ? AND kaynak = ?",
                      (dze, DEGERLEME, f["kaynak"]))
        s.esit("fiyat_sec aynı günde dört kaynaktan sırayla seçer", secilen, ["elle", "tefas_dosya", "binance", "evds"])
        pk.fiyat_ekle(b, "DZE", DEGERLEME, vt.fiyat_coz("1,3"), bugun=BUGUN)  # senaryonun elle fiyatı geri
        durum_once = pdurum.durum_hesapla(b, DEGERLEME)

        # Eşleme ve miktar ölçütü (TMG ve DZE 2026-11-03'te alınır)
        s.esit("eşleme yokken uyarı yalnızca miktarı > 0 olan fonlara (2026-11-10)",
               pk.eslenmemis_varliklar(b, "tefas_dosya", DEGERLEME), ["DZE", "TMG"])
        s.esit("alımdan önce (2026-11-02) miktar 0: uyarı yok",
               pk.eslenmemis_varliklar(b, "tefas_dosya", "2026-11-02"), [])
        pk.varlik_ekle(b, "FON_X", "Uydurma fon", "fon", "pay")
        pk.piyasa_kodu_belirle(b, "FON_X", "FFF")
        pk.piyasa_kodu_belirle(b, "TMG", "GGG")
        s.esit("piyasa kodları yazılır", [(r["varlik_kod"], r["kod"]) for r in pk.piyasa_kodlari(b, "tefas_dosya")],
               [("FON_X", "FFF"), ("TMG", "GGG")])
        s.reddedilmeli("piyasa kodu: metal varlığa reddedilir", lambda: pk.piyasa_kodu_belirle(b, "gram_altin", "XAU"),
                       icerir="yalnızca fon ve kripto")
        s.reddedilmeli("piyasa kodu: aynı kod iki varlığa reddedilir", lambda: pk.piyasa_kodu_belirle(b, "DZE", "GGG"),
                       icerir="zaten TMG")
    finally:
        b.close()
    dokum_once = dokum(yol)

    # Komut satırı: kuru, hayır, evet, tekrar
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", UYDURMA_TEFAS, "--kuru"], [])
    # Dosyanın son günü (2026-10-05) DZE henüz alınmamış (miktar 0): eşlenmemiş olsa da uyarı çıkmaz
    s.kontrol("tefas --kuru: 6 satır yazılacak, dosya dönemi sonunda miktarı 0 olan DZE için uyarı yok",
              kod == 0 and "Yazılacak: 6" in cikti and "Uyarı:" not in cikti
              and "Kuru çalıştırma: hiçbir şey yazılmadı." in cikti and dokum(yol) == dokum_once, f"{kod}: {cikti}")
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", UYDURMA_TEFAS], ["h"])
    s.kontrol("tefas, onay hayır: kaydedilmedi", kod == 0 and "Kaydedilmedi." in cikti and dokum(yol) == dokum_once)
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", UYDURMA_TEFAS], ["e"])
    s.kontrol("tefas, onay evet: 6 fiyat yazıldı", kod == 0 and "Kaydedildi: 6 fiyat yazıldı, 0 atlandı." in cikti,
              f"{kod}: {cikti}")
    dokum_yuklu = dokum(yol)
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", UYDURMA_TEFAS], [])
    s.kontrol("tefas ikinci kez: 6 atlandı, yazılacak yok (çıkış 4), döküm aynı",
              kod == 4 and "Aynı değerle zaten var (atlanacak): 6" in cikti and dokum(yol) == dokum_yuklu, cikti)
    b = vt.baglan(yol)
    try:
        satirlar = b.execute("SELECT kaynak_ayrinti, dosya_sha256 FROM fiyatlar WHERE kaynak = ?",
                             ("tefas_dosya",)).fetchall()
        s.kontrol("yazılan satırlar: dosya_sha256 dosyanın SHA-256'sı, ayrıntıda yol ve dosya adı yok",
                  len(satirlar) == 6 and all(r["dosya_sha256"] == sha and "/" not in r["kaynak_ayrinti"]
                                             and "\\" not in r["kaynak_ayrinti"] and ".csv" not in r["kaynak_ayrinti"]
                                             for r in satirlar))
        tmg = tek_deger(b, "SELECT id FROM varliklar WHERE kod = ?", "TMG")
        s.esit("TMG 2026-10-05: TEFAS fiyatı (GGG, 25,525)", tuple(pdurum.fiyat_sec(b, tmg, "2026-10-05")),
               (2_552_500_000, "2026-10-05", "tefas_dosya"))
        s.kontrol("eski tarihli TEFAS fiyatları 2026-11-10 durumunu değiştirmez (daha yeni elle fiyat)",
                  pdurum.durum_hesapla(b, DEGERLEME) == durum_once)
        b.execute("CREATE TEMP TRIGGER deneme_red BEFORE INSERT ON fiyatlar WHEN NEW.tarih = '2026-11-06' "
                  "BEGIN SELECT RAISE(ABORT, 'deneme reddi'); END")
        once = list(b.iterdump())
        fiyatlar = [pk.PiyasaFiyati(tmg, t, 1, "uydurma") for t in ("2026-11-05", "2026-11-06")]
        s.reddedilmeli("tek işlem: ikinci kayıt veritabanında reddedilince birincisi de yazılmaz",
                       lambda: pk.fiyatlari_yukle(b, "tefas_dosya", fiyatlar, bugun=BUGUN), (sqlite3.IntegrityError,),
                       "deneme reddi")
        s.kontrol("tek işlem: döküm aynı", list(b.iterdump()) == once)
    finally:
        b.close()

    # Çakışma, sıfır fiyat, biçim hatası
    cakisan = os.path.join(klasor, "cakisan.csv")
    dosya_yaz(cakisan, baytlar.replace(b'"25,525"', b'"25,526"'))
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", cakisan], ["e"])
    s.kontrol("farklı değer: çakışma, çıkış 1, döküm aynı, fiyat-sil önerilir",
              kod == 1 and "fiyat veritabanındakinden farklı; hiçbir şey yazılmadı" in cikti and "fiyat-sil" in cikti
              and dokum(yol) == dokum_yuklu, f"{kod}: {cikti}")
    b = vt.baglan(yol)
    try:
        pk.piyasa_kodu_belirle(b, "FON_X", "HHH")
    finally:
        b.close()
    dokum_hhh = dokum(yol)
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", UYDURMA_TEFAS], ["e"])
    s.kontrol("eşlenen fonda sıfır fiyat: çıkış 1, hiçbir şey yazılmadı",
              kod == 1 and "fiyat sıfır" in cikti and "Hiçbir şey yazılmadı." in cikti and dokum(yol) == dokum_hhh,
              f"{kod}: {cikti}")
    bozuk = os.path.join(klasor, "bozuk.csv")
    dosya_yaz(bozuk, baytlar.replace(b'"1,234567"', b'"1.234567"'))
    kod, cikti = fiyat_komutu(["--veritabani", yol, "tefas", bozuk], [])
    s.kontrol("biçim hatası: satır ve sütun adıyla hata, çıkış 1, traceback yok",
              kod == 1 and "Satır 5, Fiyat" in cikti and "Traceback" not in cikti, f"{kod}: {cikti}")

    # piyasa-kodu komutu: DZE'yi seç, varsayılan cevabı (DZE) kabul et, onayla
    b = vt.baglan(yol)
    try:
        secenekler = [r[0] for r in b.execute("SELECT kod FROM varliklar WHERE tur IN ('fon', 'kripto') ORDER BY kod")]
    finally:
        b.close()
    kod, cikti = girdili_calistir(islem_ekle, ["--veritabani", yol, "piyasa-kodu"],
                                  [str(secenekler.index("DZE") + 1), "", "e"])
    b = vt.baglan(yol)
    try:
        kodlar = {r["varlik_kod"]: r["kod"] for r in pk.piyasa_kodlari(b, "tefas_dosya")}
    finally:
        b.close()
    s.kontrol("islem_ekle piyasa-kodu: varsayılan cevap varlık kodu (DZE), onayla kaydedilir",
              kod == 0 and "Kaydedildi." in cikti and kodlar.get("DZE") == "DZE", f"{kod}: {cikti}")


def gercek_dosyalar():
    """Gerçek veritabanının boyut ve değişme zamanı ile gerçek yedek klasörlerinin dosya listesi.

    Dosyalar açılmaz, yalnızca bilgileri okunur.
    """
    vt_bilgi = None
    if os.path.exists(VERITABANI_YOLU):
        bilgi = os.stat(VERITABANI_YOLU)
        vt_bilgi = (bilgi.st_size, bilgi.st_mtime_ns)
    klasorler = {}
    for klasor in YEDEK_KLASORLERI:
        try:
            klasorler[str(klasor)] = sorted(os.listdir(klasor))
        except OSError:
            klasorler[str(klasor)] = None
    return vt_bilgi, klasorler


def main():
    """Bütün doğrulamaları çalıştırır; biri bile hatalıysa hata koduyla çıkar."""
    sys.stdout.reconfigure(encoding="utf-8")
    gercek_vt_vardi = os.path.exists(VERITABANI_YOLU)
    gercek_once = gercek_dosyalar()
    s = Sayac()
    # Doğrulama ağa çıkmaz; engel çıkışta kaldırılır (calistir.py adımları ayrı süreçlerdir)
    with ag_engelle() as ag_sayaci:
        dogrulamalar(s)
    # Engellenen deneme kodda yakalanıp yutulmuş olsa bile sayaç artar
    s.esit("ağ engeli: doğrulama boyunca hiç bağlantı denenmedi", ag_sayaci["engellenen"], 0)
    s.esit("gerçek veritabanı dosyasının varlığı değişmedi", os.path.exists(VERITABANI_YOLU), gercek_vt_vardi)
    s.kontrol("gerçek veritabanı ve gerçek yedek klasörleri (OneDrive) değişmedi", gercek_dosyalar() == gercek_once)

    print()
    print(f"Toplam {s.tamam + s.hata} kontrol: {s.tamam} TAMAM, {s.hata} HATA")
    if s.hata:
        print(f"DOĞRULAMA BAŞARISIZ: {s.hata} hata.")
        sys.exit(1)
    print("Tüm doğrulamalar geçti.")


def dogrulamalar(s):
    """Geçici klasörde bütün doğrulama bölümlerini sırayla çalıştırır."""
    donusumler(s)
    with tempfile.TemporaryDirectory(prefix="vt_dogrulama_", ignore_cleanup_errors=True) as klasor:
        kurulum(s, klasor)
        b = yeni_veritabani(klasor, "senaryo.db")
        try:
            senaryo(b)
            beklenen = senaryo_sonuclari(s, b)
            gecmis_tarih(s, b)
            reddedilenler(s, b, beklenen)
        finally:
            b.close()
        iptal_ve_bagli_kayitlar(s, klasor)
        gelecege_bakma(s, klasor, beklenen)
        yedek_ve_geri_yukleme(s, klasor, beklenen)
        strateji_gecisi(s, klasor)
        su_doldurma(s)
        komut_satiri(s, klasor)
        sema_gocu_2(s, klasor)
        sema_gocu_3(s, klasor)
        fiyat_yukleme(s, klasor)


if __name__ == "__main__":
    main()
