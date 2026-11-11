"""İşlem veritabanı doğrulaması.

Her test geçici bir klasörde yeni bir veritabanı kurar; gerçek veritabanına ve
data/ klasörüne dokunmaz. Sayılar uydurmadır, kişisel veri içermez.

1) Sayı ve tarih dönüşümleri
2) Kurulum, şema sürümü, yabancı anahtar
3) Örnek senaryo: elle hesaplanmış miktar, değer, kova, P10 ağırlığı, FIFO maliyet (plan 6.1)
4) Geçmiş tarihli durum (--tarih)
5) Reddedilmesi gereken kayıtlar ve kısıtlar (plan 6.2)
6) İptal, kâr payı ve vade bağlantısı, aktarımla maliyet taşıma
7) Geleceğe bakma testi (plan 6.4)
"""

import os
import sqlite3
import sys
import tempfile
from datetime import date
from decimal import Decimal

import portfoy_durum as pdurum
import portfoy_kayit as pk
import veritabani as vt
from config import PORTFOYLER, VERITABANI_YOLU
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
        ("a_altin", "banka_a", "gram_altin", "P10", "altin_hesabi"),
        ("a_katilma", "banka_a", "TL", "P10", "katilma"),
        ("b_tmg", "banka_b", "TMG", "P10", "fon"),
        ("b_dze", "banka_b", "DZE", "P10", "fon"),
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
        s.esit("kovalar", [r[0] for r in b.execute("SELECT kod FROM kovalar ORDER BY id")], ["P10", "ACIL", "PLAN_DISI"])
        s.esit("kova hedefleri boş", b.execute("SELECT COUNT(*) FROM kovalar WHERE hedef_tutar_kurus IS NOT NULL")
               .fetchone()[0], 0)
        s.esit("kurum eklenmemiş", b.execute("SELECT COUNT(*) FROM kurumlar").fetchone()[0], 0)
        s.esit("başlangıç varlıkları", sorted(r[0] for r in b.execute("SELECT kod FROM varliklar")),
               ["DZE", "TL", "TMG", "gram_altin", "gram_gumus"])
        ayaklar = {r[0] for r in b.execute("SELECT p10_ayagi FROM varliklar WHERE p10_ayagi IS NOT NULL")}
        s.esit("P10 ayakları config.py ile aynı", ayaklar, set(PORTFOYLER["P10"]["agirliklar"]))
        s.esit("P10 hedef toplamı 1", sum(pdurum.p10_hedefleri().values()), Decimal("1"))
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
    s.esit("P10 toplamı 136.000,00", kovalar["P10"]["deger_kurus"], tl("136000"))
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

    p = d["p10"]
    s.kontrol("P10 ağırlıkları hesaplandı", p["hesaplandi"])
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
    s.kontrol("P10 ağırlıkları hesaplanmadı (eksik fiyat)", not d["p10"]["hesaplandi"])
    s.esit("eksik fiyatlı P10 hesapları", sorted(d["p10"]["eksik"]), ["a_altin", "b_dze", "b_tmg"])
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
    s.reddedilmeli("gümüş P10 kovasına konamaz", lambda: pk.hesap_ekle(
        b, "x_gumus", "banka_a", "gram_gumus", "P10", "altin_hesabi", "2026-11-01", bugun=BUGUN), icerir="P10")
    s.reddedilmeli("kovasız altın hesabı", lambda: pk.hesap_ekle(
        b, "x_altin", "banka_a", "gram_altin", None, "altin_hesabi", "2026-11-01", bugun=BUGUN))
    s.reddedilmeli("fon hesabında altın", lambda: pk.hesap_ekle(
        b, "x_fon", "banka_b", "gram_altin", "P10", "fon", "2026-11-01", bugun=BUGUN))
    s.reddedilmeli("vade bitişi başlangıçtan önce", lambda: pk.vade_ac(
        b, "a_katilma", "2026-11-05", "2026-11-04", tl("1"), bugun=BUGUN))
    s.reddedilmeli("vade vadesiz hesaba", lambda: pk.vade_ac(
        b, "a_vadesiz", "2026-11-05", "2027-01-01", tl("1"), bugun=BUGUN))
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

    kuru = pk.islem_kaydet(b, "2026-11-08", "YATIRMA", [Bacak("a_vadesiz", tlm("1"))], "kendi_kararim", kuru=True,
                           bugun=BUGUN)
    s.esit("kuru çalıştırma özet verir", kuru["bacaklar"][0]["sonraki_bakiye_e8"], tlm("14750,76"))
    s.esit("hiçbir red ve kuru çalıştırma kayıt bırakmadı", b.execute("SELECT COUNT(*) FROM islemler")
           .fetchone()[0], islem_sayisi)
    s.kontrol("durum değişmedi", pdurum.durum_hesapla(b, DEGERLEME) == onceki_durum)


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

        pk.hesap_ekle(b, "b_altin", "banka_b", "gram_altin", "P10", "altin_hesabi", "2026-11-01", bugun=BUGUN)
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
        s.esit("aktarım: P10 toplamı değişmez", d["kovalar"]["P10"]["deger_kurus"], tl("136000"))
    finally:
        b.close()


def gelecege_bakma(s, klasor, beklenen):
    print("\n7) Geleceğe bakma: 2026-11-10'dan sonraki kayıtlar o günün durumunu değiştirmemeli")
    b = yeni_veritabani(klasor, "gelecek.db")
    try:
        senaryo(b)
        once = pdurum.durum_hesapla(b, DEGERLEME)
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
    finally:
        b.close()


def main():
    """Bütün doğrulamaları çalıştırır; biri bile hatalıysa hata koduyla çıkar."""
    sys.stdout.reconfigure(encoding="utf-8")
    gercek_vt_vardi = os.path.exists(VERITABANI_YOLU)
    s = Sayac()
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
    s.esit("gerçek veritabanı dosyasının varlığı değişmedi", os.path.exists(VERITABANI_YOLU), gercek_vt_vardi)

    print()
    print(f"Toplam {s.tamam + s.hata} kontrol: {s.tamam} TAMAM, {s.hata} HATA")
    if s.hata:
        print(f"DOĞRULAMA BAŞARISIZ: {s.hata} hata.")
        sys.exit(1)
    print("Tüm doğrulamalar geçti.")


if __name__ == "__main__":
    main()
