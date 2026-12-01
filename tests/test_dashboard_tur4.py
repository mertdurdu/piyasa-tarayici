"""Dashboard tasarım turu 4: yeni API alanları.

Açılıştan beri dönemi ve varsayılan dönem, seçilemeyen dönemlerin nedeni, bağlam satırı (uzun tarih, Türkçe ek),
ölçekli şelale (nominal ve reel), yeni fiyat yok, en eksik ayak (su doldurma), reel ölçü notu, olay notları,
zaman şeridi, okunur adlar (görünen hiçbir metinde ham kod yok). Bütün veritabanları geçici klasörde, uydurma.
"""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

import dashboard_api as api
import demo_veri
import portfoy_durum as durum
import veritabani as vt
from test_dashboard_api import istemci_yap as demo_istemci
from test_dashboard_kisa import KISA_BUGUN, KISA_BUGUN_2, istemci_yap, kisa_olustur


def D(metin):
    return Decimal(metin)


@pytest.fixture(scope="module")
def kisa(tmp_path_factory):
    """Senaryonun kendisi: yalnız gram altın dolu, açılıştan beri yeni fiyat yok, tampon tanımsız."""
    return kisa_olustur(tmp_path_factory.mktemp("kisa4"), tampon=None)


# ---------------------------------------------------------------------------
# Uzun tarih ve Türkçe ekler
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("gun, ek, beklenen", [
    (date(2026, 10, 31), "den", "31 Ekim'den"), (date(2026, 10, 31), "e", "31 Ekim'e"),
    (date(2026, 10, 31), "de", "31 Ekim'de"), (date(2026, 9, 30), "den", "30 Eylül'den"),
    (date(2026, 11, 30), "e", "30 Kasım'a"), (date(2026, 6, 30), "de", "30 Haziran'da"),
    (date(2026, 3, 31), "de", "31 Mart'ta"), (date(2026, 8, 31), "den", "31 Ağustos'tan"),
    (date(2026, 1, 31), "e", "31 Ocak'a"), (date(2026, 2, 28), "den", "28 Şubat'tan"),
    (date(2026, 4, 30), "den", "30 Nisan'dan"), (date(2026, 5, 31), "de", "31 Mayıs'ta"),
    (date(2026, 7, 31), "e", "31 Temmuz'a"), (date(2026, 12, 31), "de", "31 Aralık'ta"),
    # Yıl farklıysa yazılır, ek yılın okunuşuna göre
    (date(2025, 12, 31), "den", "31 Aralık 2025'ten"), (date(2025, 12, 31), "de", "31 Aralık 2025'te"),
    (date(2027, 1, 31), "e", "31 Ocak 2027'ye"), (date(2020, 12, 31), "den", "31 Aralık 2020'den"),
    (date(2029, 12, 31), "e", "31 Aralık 2029'a"), (date(2030, 12, 31), "den", "31 Aralık 2030'dan"),
])
def test_tarih_ekli(gun, ek, beklenen):
    assert api.tarih_ekli(gun, ek, date(2026, 11, 30)) == beklenen


def test_uzun_tarih():
    assert api.uzun_tarih(date(2026, 11, 29)) == "29 Kasım"
    assert api.uzun_tarih(date(2026, 1, 5), yil_goster=True) == "5 Ocak 2026"


# ---------------------------------------------------------------------------
# Dönemler
# ---------------------------------------------------------------------------


def test_kisa_gecmiste_varsayilan_donem_acilistan(kisa):
    g = istemci_yap(kisa).get("/api/genel-bakis").json()
    assert g["varsayilan_donem"] == "acilis"
    assert g["toplam"]["donem"]["donem"] == "acilis" and g["toplam"]["donem"]["acilistan"]
    secenekler = {s["donem"]: s for s in g["donemler"]}
    assert [s["donem"] for s in g["donemler"]] == ["ay", "ceyrek", "yil", "acilis"]
    assert [s["ad"] for s in g["donemler"]] == ["Ay", "Çeyrek", "Yıl", "Açılıştan beri"]
    # Açılış 14.11: Ekim sonu, Eylül sonu ve 2025 sonu değer yoktu
    assert secenekler["ay"] == {"donem": "ay", "ad": "Ay", "etkin": False, "neden": "31 Ekim'de değer yoktu"}
    assert secenekler["ceyrek"]["neden"] == "30 Eylül'de değer yoktu"
    assert secenekler["yil"]["neden"] == "31 Aralık 2025'te değer yoktu"
    assert secenekler["acilis"]["etkin"] and secenekler["acilis"]["neden"] is None
    # Açılıştan beri: bağlam satırı; dönem başı notu yok (seçilen dönem zaten açılış)
    d = g["toplam"]["donem"]
    assert d["baglam"] == "14 Kasım açılışından bugüne" and d["kapsam_notu"] is None


@pytest.mark.parametrize("bugun, beklenen", [
    # Açılış bugünden 15 gün önce. Ayın 1–15'inde önceki ay sonuna ya da öncesine düşer: "Ay" seçilebilir
    (date(2026, 12, 1), "ay"),       # açılış 16.11, dönem başı 30.11
    (date(2026, 12, 15), "ay"),      # açılış 30.11 = dönem başı (o gün değer var)
    (date(2026, 12, 16), "acilis"),  # açılış 01.12, dönem başından sonra
    (date(2026, 12, 31), "acilis"),  # açılış 16.12
])
def test_kisa_gecmiste_varsayilan_donem_takvime_gore(tmp_path, bugun, beklenen):
    """varsayilan_donem kuralının iki dalı, kısa senaryo ve sabit günlerle. Uçtan uca kısa test sabit günle
    yalnızca "acilis" dalını görür (playwright.kisa.config.ts); "ay" dalı burada kapsanır."""
    g = istemci_yap(kisa_olustur(tmp_path / "k", bugun=bugun, tampon=None), bugun=bugun).get("/api/genel-bakis").json()
    assert g["varsayilan_donem"] == beklenen and g["toplam"]["donem"]["donem"] == beklenen
    secenekler = {s["donem"]: s for s in g["donemler"]}
    assert secenekler["acilis"]["etkin"]
    if beklenen == "ay":
        assert secenekler["ay"]["etkin"] and secenekler["ay"]["neden"] is None
    else:
        assert secenekler["ay"] == {"donem": "ay", "ad": "Ay", "etkin": False, "neden": "30 Kasım'da değer yoktu"}
        assert g["toplam"]["donem"]["acilistan"]


def test_uzun_gecmiste_varsayilan_ay(demo_yollari):
    c = demo_istemci(demo_yollari)
    g = c.get("/api/genel-bakis").json()
    assert g["varsayilan_donem"] == "ay" and g["toplam"]["donem"]["donem"] == "ay"
    secenekler = {s["donem"]: s for s in g["donemler"]}
    assert secenekler["ay"]["etkin"] and secenekler["ceyrek"]["etkin"] and secenekler["acilis"]["etkin"]
    # Demo yılbaşından sonra başlar: geçen yılın sonunda değer yoktu
    assert secenekler["yil"] == {"donem": "yil", "ad": "Yıl", "etkin": False, "neden": "31 Aralık 2025'te değer yoktu"}
    # Dönem verilmeyen istek ile donem=ay aynı
    assert c.get("/api/genel-bakis?donem=ay").json() == g
    assert g["toplam"]["donem"]["baglam"] == "31 Ekim'den bugüne"
    # Reel dönem TÜFE'si yayımlanmış son aya bağlı
    assert g["toplam"]["reel_donem"]["baglam"] == "30 Eylül'den 31 Ekim'e"
    assert g["reel_olcu_notu"] == "Ekim 2026 TL'siyle"


def test_acilistan_beri_donemi_uzun_gecmiste(demo_yollari):
    c = demo_istemci(demo_yollari)
    g = c.get("/api/genel-bakis?donem=acilis").json()
    d, r = g["toplam"]["donem"], g["toplam"]["reel_donem"]
    b = vt.baglan(demo_yollari.vt_yolu)
    try:
        ilk = api.ilk_islem_tarihi(b)
    finally:
        b.close()
    assert d["donem"] == "acilis" and d["acilistan"] and d["baslangic_tarihi"] == ilk.isoformat()
    assert d["baglam"] == f"{api.uzun_tarih(ilk)} açılışından bugüne"
    assert d["nominal_yuzde"] is not None and d["reel"]["gecici"]
    # Reel: açılıştan TÜFE'si yayımlanmış son ay sonuna kadar, nominal ve reel birlikte
    assert r["donem"] == "acilis" and r["bitis_tarihi"] == "2026-10-31" and r["acilistan"]
    assert r["baslik"] == "Açılıştan Ekim 2026 sonuna kadar"
    assert r["nominal_yuzde"] is not None and r["reel"]["yuzde"] is not None
    # Aynı _degisim mantığı: açılış değeri başlangıç, açılış bakiyesi yeni para değil
    assert D(r["son_deger_tl"]) - D(r["onceki_deger_tl"]) == D(r["degisim_tl"])


def test_bilinmeyen_donem_reddedilir(demo_yollari):
    assert demo_istemci(demo_yollari).get("/api/genel-bakis?donem=hafta").status_code == 422


# ---------------------------------------------------------------------------
# Şelale
# ---------------------------------------------------------------------------


def _selale_tutarli(adimlar, d):
    """Başlangıç + adımlar = bitiş; her adım bir öncekinin bittiği yerden başlar; değerler dönemle aynı."""
    tutarlar = {a["tur"]: D(a["deger_tl"]) for a in adimlar}
    assert adimlar[0]["tur"] == "baslangic" and adimlar[-1]["tur"] == "bitis"
    assert sum(D(a["deger_tl"]) for a in adimlar[1:-1]) + tutarlar["baslangic"] == tutarlar["bitis"]
    assert tutarlar["baslangic"] == D(d["onceki_deger_tl"]) and tutarlar["bitis"] == D(d["son_deger_tl"])
    for a in adimlar:
        assert D("0") <= D(a["bas_yuzde"]) and D(a["bas_yuzde"]) + D(a["genislik_yuzde"]) <= D("100.01")
    # Ölçek sıfırdan: en büyük ara toplam %100
    assert max(D(a["bas_yuzde"]) + D(a["genislik_yuzde"]) for a in adimlar) >= D("99.99")


def test_selale_nominal(demo_yollari):
    d = demo_istemci(demo_yollari).get("/api/genel-bakis").json()["toplam"]["donem"]
    s = d["selale"]
    assert [a["tur"] for a in s] == ["baslangic", "yeni_para", "fiyat", "bitis"]
    assert [a["etiket"] for a in s] == ["31 Ekim değeri", "Yeni eklenen para", "Fiyat değişiminden (yaklaşık)",
                                        "Bugün"]
    assert D(s[1]["deger_tl"]) == D(d["yeni_para_tl"]) and D(s[2]["deger_tl"]) == D(d["piyasa_etkisi_tl"])
    _selale_tutarli(s, d)
    # Adımlar zincir: yeni para başlangıcın bittiği yerden başlar
    assert D(s[1]["bas_yuzde"]) == D(s[0]["genislik_yuzde"])
    assert d["reel_selale"] is None  # bugüne kadarki dönemin reeli yok (Kasım TÜFE'si bekleniyor)


def test_selale_reel(demo_yollari):
    r = demo_istemci(demo_yollari).get("/api/genel-bakis").json()["toplam"]["reel_donem"]
    s = r["reel_selale"]
    assert s[0]["etiket"] == "30 Eylül değeri, Ekim TL'siyle" and s[-1]["etiket"] == "31 Ekim değeri"
    fiyat = next(a for a in s if a["tur"] == "fiyat")
    assert fiyat["etiket"] == "Fiyat değişiminden, reel (yaklaşık)"
    # Bitiş nominal değerdir (Ekim TL'si = Ekim sonu değeri); toplam tutarlı
    assert D(s[-1]["deger_tl"]) == D(r["son_deger_tl"])
    assert sum(D(a["deger_tl"]) for a in s[1:-1]) + D(s[0]["deger_tl"]) == D(s[-1]["deger_tl"])
    # Reel yüzde = reel fiyat etkisi / reel başlangıç (kuruş yuvarlaması kadar fark)
    oran = D(fiyat["deger_tl"]) / D(s[0]["deger_tl"]) * 100
    assert abs(oran - D(r["reel"]["yuzde"])) < D("0.01")
    # Nominal şelale de var (aynı dönem, nominal TL)
    _selale_tutarli(r["selale"], r)


def test_selale_eksi_adim_tarali_geri():
    s = api.selale_adimlari("31 Ekim değeri", "Bugün", 100_000, 20_000, 0, -30_000, 90_000,
                            "Fiyat değişiminden (yaklaşık)")
    assert [(a.tur, a.isaret, a.deger_tl) for a in s] == [
        ("baslangic", "yok", "1000.00"), ("yeni_para", "arti", "200.00"), ("fiyat", "eksi", "-300.00"),
        ("bitis", "yok", "900.00")]
    # Ölçek 0..120.000: fiyat adımı 90.000'den 120.000'e (geri adım)
    assert (s[2].bas_yuzde, s[2].genislik_yuzde) == ("75.00", "25.00")
    assert (s[3].bas_yuzde, s[3].genislik_yuzde) == ("0.00", "75.00")


def test_selale_bilinmiyorsa_yok():
    assert api.selale_adimlari("a", "b", None, 0, 0, 0, 1, "f") is None
    assert api.selale_adimlari("a", "b", 0, 0, 0, 0, 0, "f") is None


# ---------------------------------------------------------------------------
# Yeni fiyat yok
# ---------------------------------------------------------------------------


def test_yeni_fiyat_yok_kisa_senaryoda(kisa):
    d = istemci_yap(kisa).get("/api/genel-bakis").json()["toplam"]["donem"]
    assert d["yeni_fiyat_yok"] is True and d["piyasa_etkisi_tl"] == "0.00"
    assert d["yeni_fiyat_notu"] == ("Açılıştan beri yeni fiyat girilmedi; fiyat değişimi ilk fiyat güncellemesinden "
                                    "sonra görünür.")
    # Şelalede fiyat adımı yok; yeni para var
    assert [a["tur"] for a in d["selale"]] == ["baslangic", "yeni_para", "bitis"]
    # Altının açılış değeri sonraki günün fiyatıyla (yaklaşık): o fiyat "yeni" sayılmaz
    assert d["yaklasik_notu"] is not None


def test_yeni_fiyat_girilince_bayrak_kalkar(tmp_path):
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    y = kisa_olustur(tmp_path / "k", ek_fiyatlar=[("gram_altin", KISA_BUGUN - timedelta(days=1), 4_700)])
    d = istemci_yap(y).get("/api/genel-bakis").json()["toplam"]["donem"]
    assert d["yeni_fiyat_yok"] is False and d["yeni_fiyat_notu"] is None
    assert D(d["piyasa_etkisi_tl"]) != 0 and d["nominal_yuzde"] not in (None, "0.00")
    assert "fiyat" in [a["tur"] for a in d["selale"]]
    assert ilk < KISA_BUGUN


def test_uzun_gecmiste_yeni_fiyat_var(demo_yollari):
    for donem in ("ay", "acilis"):
        d = demo_istemci(demo_yollari).get(f"/api/genel-bakis?donem={donem}").json()["toplam"]["donem"]
        assert d["yeni_fiyat_yok"] is False and d["yeni_fiyat_notu"] is None


def test_yeni_fiyat_yok_donem_basindan_metni(tmp_path):
    """Açılış dönem başından önce, dönemde yeni fiyat yok: not dönem başını uzun tarihle söyler."""
    bugun = KISA_BUGUN_2  # 07.12; açılış 22.11, ay dönemi 30.11'den
    y = kisa_olustur(tmp_path / "k", bugun=bugun, tampon=None)
    g = istemci_yap(y, bugun=bugun).get("/api/genel-bakis?donem=ay").json()
    d = g["toplam"]["donem"]
    assert d["acilistan"] is False and d["yeni_fiyat_yok"] is True
    assert d["yeni_fiyat_notu"] == ("30 Kasım'dan beri yeni fiyat girilmedi; fiyat değişimi ilk fiyat "
                                    "güncellemesinden sonra görünür.")
    assert d["baglam"] == "30 Kasım'dan bugüne"


def test_fiyati_olmayan_varlik_varken_yeni_fiyat_yok_degil(tmp_path):
    y = kisa_olustur(tmp_path / "k", coinc_fiyatsiz=True)
    d = istemci_yap(y).get("/api/genel-bakis").json()["toplam"]["donem"]
    assert d["yeni_fiyat_yok"] is False and d["selale"] is None


# ---------------------------------------------------------------------------
# En eksik ayak
# ---------------------------------------------------------------------------


def _durum(yollar, bugun):
    b = vt.baglan(yollar.vt_yolu)
    try:
        return durum.durum_hesapla(b, bugun.isoformat())
    finally:
        b.close()


def test_en_eksik_ayak_su_doldurma(kisa, demo_yollari):
    from conftest import DEMO_BUGUN

    for yollar, bugun in ((kisa, KISA_BUGUN), (demo_yollari, DEMO_BUGUN)):
        d = _durum(yollar, bugun)
        dagitim = durum.yeni_para_hesapla(d, 100_000)
        # Yeni paranın ilk gittiği ayak: büyük tutarda da en çok ya da ilk payı o alır
        en_eksik = api.en_eksik_ayak(d)
        hedefler = d["strateji"]["hedefler_bp"]
        degerler = {a["ayak"]: a["deger_kurus"] for a in d["strateji"]["ayaklar"]}
        beklenen = min(hedefler, key=lambda a: (Decimal(degerler.get(a, 0)) / hedefler[a], a))
        assert en_eksik == beklenen
        assert any(s["ayak"] == en_eksik and s["ekle_kurus"] > 0 for s in dagitim["satirlar"])
        s = (istemci_yap(yollar) if yollar is kisa else demo_istemci(yollar)).get("/api/genel-bakis").json()
        assert s["strateji"]["en_eksik_ayak"] == en_eksik
        assert en_eksik in s["strateji"]["en_eksik_ayaklar"]
        if len(s["strateji"]["en_eksik_ayaklar"]) == 1:
            assert s["strateji"]["en_eksik_etiketi"] == "en eksik ayak · kural 1: yeni para buraya"
    # Kısa senaryoda üç boş ayak eşit (oran 0): yeni para üçüne bölünür, üçü de işaretlenir; etiket bunu söyler
    dk = _durum(kisa, KISA_BUGUN)
    assert api.en_eksik_ayak(dk) == "bist100"
    assert api.en_eksik_ayaklar(dk) == ["bist100", "sp500", "tl_mevduat"]
    bolunen = {s["ayak"] for s in durum.yeni_para_hesapla(dk, 30_000)["satirlar"] if s["ekle_kurus"] > 0}
    assert bolunen == {"bist100", "sp500", "tl_mevduat"}
    k = istemci_yap(kisa).get("/api/genel-bakis").json()
    assert k["strateji"]["en_eksik_ayaklar"] == ["bist100", "sp500", "tl_mevduat"]
    # Etiket grupta bir kez, ayak adları strateji sırasıyla (Genel Bakış'taki satır sırası)
    assert k["strateji"]["en_eksik_etiketi"] == ("S&P 500, BIST 100, TL mevduat eşit en eksik · kural 1: yeni para "
                                              "bunlara bölünür")


def test_en_eksik_ayak_orana_gore_kurus_yuvarlamasindan_bagimsiz():
    """Hedef %5 / %95, değerler 0 ve 3 kuruş: 1 kuruşluk su doldurma yuvarlamayla b'ye gidebilir; en eksik ayak
    yine oranı en düşük olan a'dır ve en_eksik_ayaklar ile çelişmez (denetçi bulgusu)."""
    d = {"strateji": {"hesaplandi": True, "hedefler_bp": {"a": 500, "b": 9500},
                      "ayaklar": [{"ayak": "a", "deger_kurus": 0}, {"ayak": "b", "deger_kurus": 3}]}}
    assert api.en_eksik_ayaklar(d) == ["a"] and api.en_eksik_ayak(d) == "a"
    d["strateji"]["hesaplandi"] = False
    assert api.en_eksik_ayak(d) is None


def test_strateji_yoksa_en_eksik_yok(tmp_path):
    yol = str(tmp_path / "bos.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        d = durum.durum_hesapla(b, KISA_BUGUN.isoformat())
    finally:
        b.close()
    # Kurulumdaki strateji var ama portföy boş: hesaplanmadı
    assert d["strateji"]["hesaplandi"] is False and api.en_eksik_ayak(d) is None


# ---------------------------------------------------------------------------
# Manşet vurgusu
# ---------------------------------------------------------------------------


def test_manset_vurgusu_metnin_icinde(demo_yollari, kisa):
    m = demo_istemci(demo_yollari).get("/api/genel-bakis").json()["ana_mesaj"]
    assert m["vurgu"] == "35 gün" and m["vurgu"] in m["metin"]
    # Uyarı mesajında vurgu yok
    assert istemci_yap(kisa).get("/api/genel-bakis").json()["ana_mesaj"]["vurgu"] is None


# ---------------------------------------------------------------------------
# Aylık seri: olaylar ve zaman şeridi
# ---------------------------------------------------------------------------


def test_olay_notu_acilis_noktasinda(demo_yollari, kisa):
    s = demo_istemci(demo_yollari).get("/api/aylik-seri").json()
    olayli = [n for n in s["noktalar"] if n["olaylar"]]
    assert len(olayli) == 1 and olayli[0]["olaylar"][0].endswith(" açılış")
    assert olayli[0] is s["noktalar"][0] or olayli[0] == s["noktalar"][0]
    k = istemci_yap(kisa).get("/api/aylik-seri").json()
    assert k["noktalar"][-1]["olaylar"] == ["14 Kasım açılış"]


def test_zaman_seridi_kisa_gecmiste(kisa):
    s = istemci_yap(kisa).get("/api/aylik-seri").json()
    z = s["zaman_seridi"]
    assert [(i["turler"], i["tarih"], i["etiket"]) for i in z] == [
        (["acilis"], "2026-11-14", "14 Kasım açılış"),
        (["bugun"], "2026-11-29", "bugün"),
        (["ilk_ay_sonu"], "2026-11-30", "30 Kasım: aylık grafik bu gün başlar"),
        # Yakın tarih: katılma hesabının vadesi (API'deki vade; uydurma metrik değil)
        (["vade"], "2026-12-21", "21 Aralık vade"),
        (["dengeleme"], "2026-12-31", "31 Aralık dengeleme"),
    ]
    # Konum: açılış 0, dengeleme 100; 47 gün içinde bugün 15. gün, vade 37. gün
    assert [i["konum_yuzde"] for i in z] == ["0.00", "31.91", "34.04", "78.72", "100.00"]


def test_zaman_seridi_ayni_gun_birlesir(tmp_path):
    bugun = date(2026, 11, 30)
    y = kisa_olustur(tmp_path / "k", bugun=bugun)
    z = istemci_yap(y, bugun=bugun).get("/api/aylik-seri").json()["zaman_seridi"]
    assert [i["turler"] for i in z] == [["acilis"], ["bugun", "ilk_ay_sonu"], ["vade"], ["dengeleme"]]
    assert z[1]["etiket"] == "bugün · 30 Kasım: aylık grafik bu gün başlar"


def test_zaman_seridi_ay_sonu_varsa_yok(tmp_path, demo_yollari):
    y = kisa_olustur(tmp_path / "k", bugun=KISA_BUGUN_2)
    assert istemci_yap(y, bugun=KISA_BUGUN_2).get("/api/aylik-seri").json()["zaman_seridi"] is None
    assert demo_istemci(demo_yollari).get("/api/aylik-seri").json()["zaman_seridi"] is None


# ---------------------------------------------------------------------------
# Görünen metinlerde ham kod yok
# ---------------------------------------------------------------------------

# Değeri makine kodu olan alanlar (ekranda metin olarak gösterilmez)
KOD_ALANLARI = {"kod", "ayak", "varlik", "kurum", "tur", "turler", "donem", "kaynak", "en_eksik_ayak", "eksik",
                "en_eksik_ayaklar",
                "fiyatsiz", "varsayilan_donem", "isaret", "durum", "tarih", "baslangic_tarihi", "bitis_tarihi",
                "zaman", "veritabani", "uygulama", "surum", "son_ay", "baslangic", "bitis", "dosyalar"}


def _metinler(deger, anahtar=None):
    """Yanıttaki görünen metinler (kod alanları ve sözlük anahtarları hariç)."""
    if anahtar in KOD_ALANLARI:
        return
    if isinstance(deger, dict):
        for k, v in deger.items():
            yield from _metinler(v, k)
    elif isinstance(deger, list):
        for v in deger:
            yield from _metinler(v, anahtar)
    elif isinstance(deger, str):
        yield deger


def _ham_kodlar(varliklar_yaniti, b):
    """Ekranda görünmemesi gereken kodlar: hesap, kurum, kova, ayak ve fon/kripto dışı varlık kodları.
    Fon ve kripto kodu (TMG, BTC) piyasa sembolüdür, görünebilir. Türkçe sözcükle aynı hesap kodu (ör. "vadesiz",
    okunur ad "… vadesiz hesap" içinde geçer) denetlenemez, dışarıda kalır."""
    kodlar = {r[0] for r in b.execute("SELECT kod FROM hesaplar")}
    kodlar |= {r[0] for r in b.execute("SELECT kod FROM kurumlar")}
    kodlar |= {r[0] for r in b.execute("SELECT kod FROM ayaklar")}
    kodlar |= {r[0] for r in b.execute("SELECT kod FROM varliklar WHERE tur NOT IN ('fon', 'kripto')")}
    kodlar |= set(api.EKRAN_KOVA_SIRASI)
    sozcukler = {s for ad in api.HESAP_TURU_ADLARI.values() for s in ad.split()}
    return {k for k in kodlar if k not in sozcukler and k != "TL"}


@pytest.mark.parametrize("senaryo", ["varsayilan", "kisa", "kisa_fiyatsiz"])
def test_gorunen_metinlerde_ham_kod_yok(senaryo, demo_yollari, kisa, tmp_path):
    if senaryo == "varsayilan":
        yollar, istemci = demo_yollari, demo_istemci(demo_yollari)
    else:
        yollar = kisa if senaryo == "kisa" else kisa_olustur(tmp_path / "f", coinc_fiyatsiz=True,
                                                            coinc_fiyat_gunu=None)
        istemci = istemci_yap(yollar)
    yanitlar = [istemci.get(f"/api/genel-bakis?donem={d}").json() for d in api.DONEMLER]
    varliklar = istemci.get("/api/varliklar").json()
    # Bakiyesi sıfır hesap ekranda gösterilmez (okunur adı aynı bankada aynı kovadaki eşinden yalnız kodla ayrılabilir)
    for k in varliklar["kovalar"]:
        for a in k["ayaklar"]:
            for va in a["varliklar"]:
                va["hesaplar"] = [h for h in va["hesaplar"] if not h["sifir_bakiye"]]
    yanitlar += [istemci.get("/api/aylik-seri").json(), varliklar]
    b = vt.baglan(yollar.vt_yolu)
    try:
        kodlar = _ham_kodlar(yanitlar[-1], b)
    finally:
        b.close()
    assert "coin_c" in kodlar or senaryo == "varsayilan"
    desen = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, kodlar), key=len, reverse=True)) + r")(?!\w)")
    bulunan = sorted({m.group(1) for y in yanitlar for metin in _metinler(y) for m in desen.finditer(metin)})
    assert bulunan == [], bulunan


def test_varliklar_hesap_okunur_adi(kisa):
    v = istemci_yap(kisa).get("/api/varliklar").json()
    hesaplar = {h["kod"]: h for k in v["kovalar"] for a in k["ayaklar"] for va in a["varliklar"]
                for h in va["hesaplar"]}
    assert hesaplar["coin_c"]["okunur_ad"] == "Uydurma Kripto Borsası (demo) kripto hesabı (Örnek coin C (demo))"
    assert hesaplar["altin"]["okunur_ad"] == "Örnek Katılım Bankası B (demo) altın hesabı"


def test_eksik_adlari_okunur(tmp_path):
    y = kisa_olustur(tmp_path / "k", coinc_fiyatsiz=True)
    g = istemci_yap(y).get("/api/genel-bakis").json()
    assert g["toplam"]["eksik"] == ["coin_c"]
    assert g["toplam"]["eksik_adlari"] == ["Uydurma Kripto Borsası (demo) kripto hesabı (Örnek coin C (demo))"]
    plan = next(k for k in g["kovalar"] if k["kod"] == "PLAN_DISI")
    assert plan["eksik_adlari"] == g["toplam"]["eksik_adlari"]
    assert g["tazelik"]["fiyatsiz"] == ["COINC"] and g["tazelik"]["fiyatsiz_adlari"] == ["Örnek coin C (demo)"]
    assert any(u.startswith("Örnek coin C (demo): ") for u in g["uyarilar"])


# ---------------------------------------------------------------------------
# Çizim konumları (arayüz bölme yapmaz)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("agirlik, hedef, olcek, beklenen", [
    # Hedefi aşan: dolu 0..hedef, fazla hedef..ağırlık
    ("25.64", "25.00", 50, ("50.00", "50.00", "1.28", None, None, "50.00", "40.00", "20.00")),
    # Eksik: dolu 0..ağırlık, çerçeveli boş alan ağırlık..hedef
    ("20.56", "25.00", 50, ("41.12", None, None, "41.12", "8.88", "50.00", "40.00", "20.00")),
    # Henüz alınmamış ayak: bütün hedef alanı boş
    ("0.00", "25.00", 100, ("0.00", None, None, "0.00", "25.00", "25.00", "20.00", "10.00")),
    # Hedefte: ne fazla ne eksik
    ("25.00", "25.00", 50, ("50.00", None, None, None, None, "50.00", "40.00", "20.00")),
])
def test_ayak_cubugu(agirlik, hedef, olcek, beklenen):
    c = api.ayak_cubugu(agirlik, hedef, Decimal(olcek))
    assert (c.dolu_genislik, c.fazla_bas, c.fazla_genislik, c.eksik_bas, c.eksik_genislik, c.hedef_konum,
            c.bant_bas, c.bant_genislik) == beklenen


def test_ayak_olcegi_ve_isaretler(demo_yollari, kisa):
    s = demo_istemci(demo_yollari).get("/api/genel-bakis").json()["strateji"]
    assert [(i["konum_yuzde"], i["deger_yuzde"]) for i in s["olcek_isaretleri"]] == [
        ("0.00", "0.00"), ("50.00", "25.00"), ("100.00", "50.00")]
    for a in s["ayaklar"]:
        # Hedef işareti ölçeğin ortasında (%25 / %50), ağırlıkla tutarlı
        assert a["cubuk"]["hedef_konum"] == "50.00" and a["alinmadi"] is False
        assert D(a["cubuk"]["dolu_genislik"]) == min(D(a["agirlik_yuzde"]), D(a["hedef_yuzde"])) * 2
    k = istemci_yap(kisa).get("/api/genel-bakis").json()["strateji"]
    # Altın %100: ölçek %100'e çıkar; boş ayaklar "henüz alınmadı"
    assert [i["deger_yuzde"] for i in k["olcek_isaretleri"]] == ["0.00", "50.00", "100.00"]
    assert [a["alinmadi"] for a in k["ayaklar"]] == [False, True, True, True]


def test_acil_cubugu_ve_dagilim_gruplari(demo_yollari, kisa):
    g = demo_istemci(demo_yollari).get("/api/genel-bakis").json()
    acil = next(k for k in g["kovalar"] if k["kod"] == "ACIL")
    # Hedef doluysa çubuk %100'de durur; doluluk metinde
    assert D(acil["doluluk_cubuk_yuzde"]) == min(D(acil["doluluk_yuzde"]), D(100))
    gruplar = {gr["kod"]: gr for gr in g["dagilim_gruplari"]}
    strateji = next(k for k in g["kovalar"] if k["kod"] == "STRATEJI")
    assert gruplar["strateji"]["yuzde"] == strateji["toplam_icindeki_yuzde"]
    assert abs(D(gruplar["strateji"]["yuzde"]) + D(gruplar["diger"]["yuzde"]) - 100) <= D("0.01")
    assert [gr["ad"] for gr in g["dagilim_gruplari"]] == ["Strateji portföyü", "Strateji dışı"]
    assert next(k for k in g["kovalar"] if k["kod"] == "PLAN_DISI")["doluluk_cubuk_yuzde"] is None


def test_dagilim_gruplari_toplam_bilinmiyorsa_bos(tmp_path):
    y = kisa_olustur(tmp_path / "k", coinc_fiyatsiz=True)
    assert istemci_yap(y).get("/api/genel-bakis").json()["dagilim_gruplari"] == []


def test_saglik_reel_olcu_notu(demo_yollari):
    assert demo_istemci(demo_yollari).get("/api/saglik").json()["reel_olcu_notu"] == "Ekim 2026 TL'siyle"


# ---------------------------------------------------------------------------
# Durak B: şelale bağlantısı ve payı, Varlıklar "maliyet → bugün" (V-C), okunur metinler
# ---------------------------------------------------------------------------


def test_selale_baglanti_ve_pay():
    s = api.selale_adimlari("31 Ekim değeri", "Bugün", 100_000, 20_000, 0, 30_000, 150_000, "Fiyat")
    # Ölçek 0..150.000: yeni para başlangıcın ucundan (66,67), fiyat yeni paranın ucundan (80), bitiş son toplamdan
    assert [a.onceki_uc_yuzde for a in s] == [None, "66.67", "80.00", "100.00"]
    assert D(s[1].bas_yuzde) == D(s[1].onceki_uc_yuzde)
    # Toplam değişim 50.000: yeni para %40, fiyat %60; uçlarda pay yok
    assert [a.degisim_payi_yuzde for a in s] == [None, "40.00", "60.00", None]


def test_selale_pay_yon_farkliysa_yok():
    # Yeni para +20.000, fiyat −30.000: toplam −10.000; pay %-200 / %300 olurdu, yanıltır: yazılmaz
    s = api.selale_adimlari("a", "b", 100_000, 20_000, 0, -30_000, 90_000, "f")
    assert all(a.degisim_payi_yuzde is None for a in s)
    # Eksi adımın bağlantısı önceki toplamda (120.000 = %100): geri adım oradan başlar
    assert s[2].onceki_uc_yuzde == "100.00" and D(s[2].bas_yuzde) + D(s[2].genislik_yuzde) == D("100.00")


def test_selale_tek_ara_adimda_pay_yok():
    s = api.selale_adimlari("a", "b", 100_000, 20_000, 0, 0, 120_000, "f")
    assert [a.tur for a in s] == ["baslangic", "yeni_para", "bitis"]
    assert all(a.degisim_payi_yuzde is None for a in s)


def test_selale_demo_pay_toplami(demo_yollari):
    s = demo_istemci(demo_yollari).get("/api/genel-bakis").json()["toplam"]["donem"]["selale"]
    paylar = [D(a["degisim_payi_yuzde"]) for a in s[1:-1]]
    assert abs(sum(paylar) - 100) <= D("0.02")


def _varliklar(istemci):
    v = istemci.get("/api/varliklar").json()
    satirlar = {va["varlik"]: va for k in v["kovalar"] for a in k["ayaklar"] for va in a["varliklar"]}
    return v, satirlar


def test_maliyet_farki_demo(demo_yollari):
    v, s = _varliklar(demo_istemci(demo_yollari))
    # Fark = değer − FIFO maliyet; yüzde maliyete göre (API'nin kendi alanlarıyla bağımsız yeniden hesap)
    for kod in ("gram_altin", "DZE", "TMG", "BTC"):
        m = s[kod]["maliyete_gore"]
        assert m is not None and s[kod]["maliyet_farki_notu"] is None
        assert D(m["maliyet_tl"]) == D(s[kod]["maliyet"]["bilinen_tl"])
        assert D(m["fark_tl"]) == D(s[kod]["deger_tl"]) - D(m["maliyet_tl"])
        assert D(m["fark_yuzde"]) == (D(m["fark_tl"]) / D(m["maliyet_tl"]) * 100).quantize(D("0.01"))
    # Ortak ölçek: en büyük maliyet ya da değer %100; diğerleri orantılı
    ciftler = [(D(s[k]["maliyete_gore"]["maliyet_tl"]), D(s[k]["deger_tl"])) for k in ("gram_altin", "DZE", "TMG", "BTC")]
    olcek = max(max(c) for c in ciftler)
    for kod, (m, d) in zip(("gram_altin", "DZE", "TMG", "BTC"), ciftler, strict=True):
        g = s[kod]["maliyete_gore"]
        assert abs(D(g["maliyet_konum_yuzde"]) - m / olcek * 100) <= D("0.005")
        assert abs(D(g["deger_konum_yuzde"]) - d / olcek * 100) <= D("0.005")
    assert max(D(s[k]["maliyete_gore"]["deger_konum_yuzde"]) for k in ("gram_altin", "DZE", "TMG", "BTC")) == 100
    # Çizim parçaları: dolu kısım küçük uca kadar, ara kısım iki uç arası; zarar BTC'de (değer maliyetin altında)
    for kod in ("gram_altin", "DZE", "TMG", "BTC"):
        g = s[kod]["maliyete_gore"]
        m, d = D(g["maliyet_konum_yuzde"]), D(g["deger_konum_yuzde"])
        assert D(g["dolu_genislik_yuzde"]) == min(m, d) == D(g["ara_bas_yuzde"])
        assert abs(D(g["ara_genislik_yuzde"]) - abs(d - m)) <= D("0.01")
        assert g["yon"] == ("kar" if D(g["fark_tl"]) > 0 else "zarar")
    assert D(s["BTC"]["maliyete_gore"]["fark_tl"]) < 0 and s["BTC"]["maliyete_gore"]["yon"] == "zarar"
    # Hesap satırında tür adı (kurum · tür yazımı için)
    assert s["DZE"]["hesaplar"][0]["tur_adi"] == "fon hesabı"
    # TL satırlarında çubuk yok, nedeni yazılı
    assert s["TL"]["maliyete_gore"] is None and s["TL"]["maliyet_farki_notu"] == "maliyet farkı yok (TL)"


def test_maliyet_ozeti_demo(demo_yollari):
    v, s = _varliklar(demo_istemci(demo_yollari))
    o = v["maliyet_ozeti"]
    kalemler = [va for va in s.values() if va["maliyete_gore"] is not None]
    assert o["kalem_sayisi"] == len(kalemler) == 4
    assert D(o["maliyet_tl"]) == sum(D(k["maliyete_gore"]["maliyet_tl"]) for k in kalemler)
    assert D(o["bugun_tl"]) == sum(D(k["deger_tl"]) for k in kalemler)
    assert D(o["fark_tl"]) == D(o["bugun_tl"]) - D(o["maliyet_tl"])
    assert D(o["kapsam_yuzde"]) == (D(o["bugun_tl"]) / D(v["toplam_tl"]) * 100).quantize(D("0.01"))
    assert o["kapsam_notu"] == (f"Kapsam: maliyeti bilinen 4 kalem, toplam varlık içinde "
                                f"%{o['kapsam_yuzde'].replace('.', ',')}; TL hesapları maliyet farkı taşımaz.")


def test_maliyet_farki_notlari():
    tam = {"bilinen_kurus": 100, "bilinen_miktar_e8": 5, "bilinmeyen_miktar_e8": 0}
    assert api.maliyet_farki_notu("tl", 100, None) == api.MALIYET_FARKI_TL
    assert api.maliyet_farki_notu("metal", None, tam) == api.MALIYET_FARKI_DEGERSIZ
    assert api.maliyet_farki_notu("metal", 100, None) == api.MALIYET_FARKI_BILINMIYOR
    assert api.maliyet_farki_notu("metal", 100, {**tam, "bilinen_miktar_e8": 0, "bilinmeyen_miktar_e8": 3}) \
        == api.MALIYET_FARKI_BILINMIYOR
    assert api.maliyet_farki_notu("metal", 100, {**tam, "bilinmeyen_miktar_e8": 3}) == api.MALIYET_FARKI_KISMEN
    assert api.maliyet_farki_notu("metal", 100, tam) is None


def test_maliyet_farki_sinir_durumlari():
    assert api.maliyet_farklari([]) == []
    # Maliyet sıfır (bağış gibi): yüzde yok, konum ölçeğe göre
    (f,) = api.maliyet_farklari([(0, 5_000)])
    assert (f.fark_tl, f.fark_yuzde, f.maliyet_konum_yuzde, f.deger_konum_yuzde) == ("50.00", None, "0.00", "100.00")
    # Hepsi sıfır: ölçek yok, konumlar sıfır
    (z,) = api.maliyet_farklari([(0, 0)])
    assert (z.maliyet_konum_yuzde, z.deger_konum_yuzde) == ("0.00", "0.00")
    assert api.maliyet_ozeti([], 1_000, True, 0) is None
    o = api.maliyet_ozeti([(1_000, 1_500)], None, False, 2)
    assert o.kapsam_yuzde is None
    assert o.kapsam_notu == "Kapsam: maliyeti bilinen 1 kalem; maliyeti ya da değeri tam bilinmeyen 2 kalem dahil değil."


def test_kisa_maliyet_bilinmeyen_kalem_ozetin_disinda(kisa):
    v, s = _varliklar(istemci_yap(kisa))
    gorunur = [va for va in s.values() if not va["sifir_bakiye"]]
    # Görünen her satırda ya çubuk ya neden var; sıfır bakiyede ikisi de yok
    for va in s.values():
        if va["sifir_bakiye"]:
            assert va["maliyete_gore"] is None and va["maliyet_farki_notu"] is None
        else:
            assert (va["maliyete_gore"] is None) != (va["maliyet_farki_notu"] is None)
    # İlk açılışın durumu: açılış bakiyelerinin maliyeti bilinmiyor; özet yok, nedeni tek cümle
    haric = [va for va in gorunur if va["tur"] != "tl"]
    assert haric and all(va["maliyet_farki_notu"] == api.MALIYET_FARKI_BILINMIYOR for va in haric)
    assert v["maliyet_ozeti"] is None and v["maliyet_ozeti_notu"] == api.MALIYET_OZETI_YOK


def test_demo_maliyet_ozeti_notu_yok(demo_yollari):
    assert demo_istemci(demo_yollari).get("/api/varliklar").json()["maliyet_ozeti_notu"] is None


def test_varliklar_strateji_ayaklari_strateji_sirasinda(demo_yollari):
    g = demo_istemci(demo_yollari).get("/api/genel-bakis").json()
    v = demo_istemci(demo_yollari).get("/api/varliklar").json()
    strateji = next(k for k in v["kovalar"] if k["kod"] == "STRATEJI")
    assert [a["ayak"] for a in strateji["ayaklar"]] == [a["ayak"] for a in g["strateji"]["ayaklar"]]


def test_tampon_metninde_ayar_adi_yok(kisa):
    t = istemci_yap(kisa).get("/api/genel-bakis").json()["tampon"]
    assert t["tanimli"] is False and t["bilgi"] == api.TAMPON_TANIMSIZ
    assert "NAKIT_TAMPONU_TL" not in t["bilgi"] and "config" not in t["bilgi"]
