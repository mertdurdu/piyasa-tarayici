"""Dashboard Parça 2b: kısa geçmişli demo senaryosu ("kisa") ve ilk gerçek açılışa hazırlık.

Senaryo ilk gerçek açılışın DURUMUNU taklit eder (rakamlar uydurma): açılış 15 gün önce tek ACILIS işlemiyle,
ardından bir YATIRMA ve birkaç ALIS; ay sonu noktası en fazla bir. Bütün veritabanları geçici klasörde üretilir;
gerçek yollara dokunulmaz (conftest denetler).
"""

import os
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import baslat
import config
import dashboard_api as api
import demo_veri
import portfoy_durum as durum
import portfoy_kayit as pk
import veritabani as vt
from conftest import DEMO_BUGUN
from portfoy_kayit import Bacak

TEMEL = "http://127.0.0.1:8765"
# Ay sonu noktası yok (açılış 14.11, ilk ay sonu 30.11 henüz gelmedi)
KISA_BUGUN = date(2026, 11, 29)
# Bir ay sonu noktası var (30.11) ve Kasım TÜFE'si yayımlandı (05.12)
KISA_BUGUN_2 = date(2026, 12, 7)


def D(metin):
    return Decimal(metin)


def kisa_olustur(klasor, bugun=KISA_BUGUN, coinc_fiyat_gunu=None, tampon=True, ek_fiyatlar=(), coinc_fiyatsiz=False):
    """Kısa senaryo (tampon varsayılan olarak tanımlı; senaryonun kendisinde tanımsız).

    coinc_fiyatsiz: COINC'in (açılış günü) fiyatı silinir; varlığın hiç fiyatı yoktur (toplam bilinmiyor).
    coinc_fiyat_gunu: COINC'in fiyatı silinip o tarihli elle fiyat (₺2) girilir.
    ek_fiyatlar: [(varlık kodu, gün, TL fiyatı)] uydurma elle fiyatlar.
    """
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = demo_veri.demo_olustur(str(klasor), bugun=bugun, senaryo="kisa", tampon=tampon)
    fiyatlar = list(ek_fiyatlar)
    if coinc_fiyat_gunu is not None:
        fiyatlar.append((demo_veri.KISA_FIYATSIZ, coinc_fiyat_gunu, 2))
    if fiyatlar or coinc_fiyatsiz or coinc_fiyat_gunu is not None:
        b = vt.baglan(yollar.vt_yolu)
        try:
            if coinc_fiyatsiz or coinc_fiyat_gunu is not None:
                for (fiyat_id,) in b.execute("SELECT f.id FROM fiyatlar f JOIN varliklar v ON v.id = f.varlik_id "
                                             "WHERE v.kod = ?", (demo_veri.KISA_FIYATSIZ,)).fetchall():
                    pk.fiyat_sil(b, fiyat_id)
            for varlik, gun, fiyat in fiyatlar:
                pk.fiyat_ekle(b, varlik, gun.isoformat(), int(fiyat * 10**8), bugun=bugun)
        finally:
            b.close()
    return yollar


def istemci_yap(yollar, bugun=KISA_BUGUN, **ek):
    ayar = dict(vt_yolu=yollar.vt_yolu, tufe_yolu=yollar.tufe_yolu, tampon_kurus=yollar.tampon_kurus, demo=True,
                arayuz_klasoru=None, bugun=lambda: bugun)
    ayar.update(ek)
    return TestClient(api.uygulama_olustur(api.Ayar(**ayar)), base_url=TEMEL)


@pytest.fixture(scope="module")
def kisa(tmp_path_factory):
    """Senaryo, COINC'in fiyatı silinmiş: fiyatı olmayan varlık (toplam bilinmiyor) kenar durumu."""
    return kisa_olustur(tmp_path_factory.mktemp("kisa"), coinc_fiyatsiz=True)


@pytest.fixture(scope="module")
def kisa_fiyatli(tmp_path_factory):
    """Senaryonun kendisi (COINC'in açılış günü fiyatı var; bütün değerler biliniyor)."""
    return kisa_olustur(tmp_path_factory.mktemp("kisa_fiyatli"))


def _durum(yollar, bugun):
    b = vt.baglan(yollar.vt_yolu)
    try:
        return durum.durum_hesapla(b, bugun.isoformat())
    finally:
        b.close()


# ---------------------------------------------------------------------------
# Senaryo üretimi
# ---------------------------------------------------------------------------


def test_kisa_yalnizca_verilen_bos_klasore_yazar(tmp_path):
    hedef = tmp_path / "demo"
    hedef.mkdir()
    (tmp_path / "komsu.txt").write_text("x", encoding="utf-8")
    yollar = demo_veri.demo_olustur(str(hedef), bugun=KISA_BUGUN, senaryo="kisa")
    assert sorted(os.listdir(hedef)) == ["demo.db", "tufe_demo.csv"]
    assert sorted(os.listdir(tmp_path)) == ["demo", "komsu.txt"]
    # Senaryonun kendisinde tampon tanımlı değil (ilk gerçek açılışın durumu)
    assert yollar.senaryo == "kisa" and yollar.tampon_kurus is None
    assert not os.path.exists(config.VERITABANI_YOLU)
    with pytest.raises(ValueError):
        demo_veri.demo_olustur(str(hedef), bugun=KISA_BUGUN, senaryo="kisa")  # artık boş değil


def test_bilinmeyen_senaryo_reddedilir(tmp_path):
    with pytest.raises(ValueError, match="senaryo"):
        demo_veri.demo_olustur(str(tmp_path), bugun=KISA_BUGUN, senaryo="uzun")
    assert os.listdir(tmp_path) == []


def test_kisa_ayni_tohum_ayni_sonuc(tmp_path):
    ciktilar = []
    for ad in ("a", "b"):
        y = kisa_olustur(tmp_path / ad)
        istemci = istemci_yap(y)
        ciktilar.append([istemci.get(u).json() for u in ("/api/genel-bakis", "/api/aylik-seri", "/api/varliklar")])
    assert ciktilar[0] == ciktilar[1]


def test_tamponsuz_demo(tmp_path):
    assert kisa_olustur(tmp_path / "k", tampon=False).tampon_kurus is None
    v = tmp_path / "v"
    v.mkdir()
    assert demo_veri.demo_olustur(str(v), bugun=DEMO_BUGUN, tampon=False).tampon_kurus is None


def test_kisa_senaryo_durumu(kisa):
    """Senaryonun istenen parçaları: tek ACILIS (maliyet bilinmiyor), bir YATIRMA, bir AKTARIM; alım yok;
    strateji portföyünde yalnızca gram altın dolu; hesap yapısı."""
    b = vt.baglan(kisa.vt_yolu)
    try:
        turler = [r[0] for r in b.execute("SELECT tur FROM islemler ORDER BY tarih, id")]
    finally:
        b.close()
    assert turler.count("ACILIS") == 1 and turler[0] == "ACILIS"
    assert turler.count("YATIRMA") == 1 and turler.count("AKTARIM") == 1 and turler.count("ALIS") == 0
    d = _durum(kisa, KISA_BUGUN)
    hesaplar = {h["kod"]: h for h in d["hesaplar"]}
    # İki bankada kovasız vadesiz hesap (dağıtılmamış nakit)
    vadesizler = [h for h in d["hesaplar"] if h["kova"] == durum.DAGITILMAMIS]
    assert sorted(h["kod"] for h in vadesizler) == ["vadesiz_a", "vadesiz_b"]
    assert len({h["kurum"] for h in vadesizler}) == 2
    # İki boş acil hesabı ve vadeli bir katılma hesabı
    assert hesaplar["acil_bos_a"]["miktar_e8"] == 0 and hesaplar["acil_bos_b"]["miktar_e8"] == 0
    assert [v["hesap"] for v in d["vadeler"]] == ["acil_vadeli"]
    assert d["vadeler"][0]["kalan_gun"] == demo_veri.KISA_VADE_KALAN_GUN
    # Açılış bakiyelerinin maliyeti bilinmiyor
    assert hesaplar["coin_a"]["maliyet"]["bilinen_kurus"] == 0 and hesaplar["coin_a"]["maliyet"]["bilinmeyen_miktar_e8"]
    # Strateji portföyünde yalnızca altın dolu; diğer ayakların hesabı var, bakiyesi yok
    strateji_dolu = sorted(h["kod"] for h in d["hesaplar"] if h["kova"] == durum.STRATEJI and h["miktar_e8"])
    assert strateji_dolu == ["altin"]
    assert all(hesaplar[k]["miktar_e8"] == 0 for k in ("strateji_tl", "fon_tmg", "fon_dze"))
    # Plan dışı: gümüş ve üç coin; strateji: P10'un dört ayağı
    plan_disi = sorted(h["varlik"] for h in d["hesaplar"] if h["kova"] == "PLAN_DISI")
    assert plan_disi == ["COINA", "COINB", "COINC", "gram_gumus"]
    assert d["strateji"]["kod"] == "P10"
    assert d["strateji"]["hesaplandi"]
    assert {a["ayak"] for a in d["strateji"]["ayaklar"]} == {"gram_altin", "sp500", "bist100", "tl_mevduat"}
    # Fiyatı eksik varlık: değer bilinmiyor, kalan toplam yine kuruşu kuruşuna hesaplanıyor
    assert d["genel_eksik"] == ["coin_c"]


@pytest.mark.parametrize("bugun, beklenen", [(KISA_BUGUN, 0), (KISA_BUGUN_2, 1), (date(2026, 11, 26), 0)])
def test_ay_sonu_noktasi_en_fazla_bir(tmp_path, bugun, beklenen):
    s = istemci_yap(kisa_olustur(tmp_path / "k", bugun=bugun), bugun=bugun).get("/api/aylik-seri").json()
    assert s["ay_sonu_sayisi"] == beklenen
    assert len(s["noktalar"]) == beklenen + 1 and s["noktalar"][-1]["ay_ici"] is True


# ---------------------------------------------------------------------------
# Toplam = portfoy_durum.durum_hesapla (kuruşu kuruşuna)
# ---------------------------------------------------------------------------


def _toplam_ayni_mi(yollar, bugun):
    d = _durum(yollar, bugun)
    istemci = istemci_yap(yollar, bugun=bugun)
    g = istemci.get("/api/genel-bakis").json()
    v = istemci.get("/api/varliklar").json()
    seri_son = istemci.get("/api/aylik-seri").json()["noktalar"][-1]
    beklenen = None if d["genel_eksik"] else api.tl(d["genel_toplam_kurus"])
    assert g["toplam"]["deger_tl"] == v["toplam_tl"] == seri_son["toplam_tl"] == beklenen
    assert g["toplam"]["eksik"] == d["genel_eksik"]
    for k in g["kovalar"]:
        kova = d["kovalar"][k["kod"]]
        assert k["deger_tl"] == (None if kova["eksik"] else api.tl(kova["deger_kurus"]))
    return beklenen


def test_toplam_durum_hesapla_ile_ayni_demo(demo_yollari):
    assert _toplam_ayni_mi(demo_yollari, DEMO_BUGUN) is not None


def test_toplam_durum_hesapla_ile_ayni_kisa(kisa, kisa_fiyatli):
    # Fiyatı eksik varlık varken iki taraf da toplam vermez ve aynı eksik listesini döndürür
    assert _toplam_ayni_mi(kisa, KISA_BUGUN) is None
    assert _toplam_ayni_mi(kisa_fiyatli, KISA_BUGUN) is not None


# ---------------------------------------------------------------------------
# Kısa geçmişte Genel Bakış
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("donem", ["ay", "ceyrek", "yil"])
def test_donem_basinda_deger_yoksa_acilistan(kisa_fiyatli, donem):
    t = istemci_yap(kisa_fiyatli).get(f"/api/genel-bakis?donem={donem}").json()["toplam"]
    d = t["donem"]
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    bas = api.donem_baslangici(KISA_BUGUN, donem)
    assert d["acilistan"] is True and d["baslangic_tarihi"] == ilk.isoformat()
    assert d["baslik"] == f"Açılıştan bu yana ({ilk:%d.%m.%Y} sonrası)"
    assert d["kapsam_notu"] == f"Dönem başında ({api.duz_tarih(bas, KISA_BUGUN)}) değer yoktu."
    # Açılış bakiyesi açılış gününün değerinde kalır: ne yeni para ne getiri. Sonraki tek dış akış YATIRMA.
    assert (d["yeni_para_tl"], d["acilis_tl"], d["net_dis_akis_tl"]) == ("38500.00", "0.00", "38500.00")
    assert D(d["degisim_tl"]) == D(d["net_dis_akis_tl"]) + D(d["piyasa_etkisi_tl"])
    assert d["nominal_yuzde"] == api.yuzde(D(d["piyasa_etkisi_tl"]) / D(d["onceki_deger_tl"]))
    # Kasım TÜFE'si yayımlanmadı: reel rakam yok, nedeni yazılı
    assert d["reel"] == {"yuzde": None, "gecici": True, "notu": "Kasım TÜFE'si 5 Aralık'ta"}
    # TÜFE'si yayımlanmış son ay (Ekim) açılıştan önce: reel dönem yok, nedeni yazılı
    assert t["reel_donem"] is None
    assert t["reel_donem_notu"] == ("Reel değişim henüz yok: TÜFE'si yayımlanmış son ay Ekim 2026, ilk kayıt "
                                    f"{api.uzun_tarih(ilk)}. Kasım TÜFE'si 5 Aralık'ta.")


def test_reel_donem_acilistan_ay_sonu_sonrasi(tmp_path):
    """07.12'de Kasım TÜFE'si yayımlanmış: reel dönem Kasım, ama Kasım başında değer yoktu (açılış 22.11)."""
    ilk = KISA_BUGUN_2 - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    y = kisa_olustur(tmp_path / "k", bugun=KISA_BUGUN_2, coinc_fiyat_gunu=ilk)
    t = istemci_yap(y, bugun=KISA_BUGUN_2).get("/api/genel-bakis?donem=ay").json()["toplam"]
    assert t["donem"]["acilistan"] is False and t["donem"]["baslangic_tarihi"] == "2026-11-30"
    rd = t["reel_donem"]
    assert rd["acilistan"] is True and (rd["baslangic_tarihi"], rd["bitis_tarihi"]) == (ilk.isoformat(), "2026-11-30")
    assert rd["baslik"] == f"Kasım 2026, açılıştan ({ilk:%d.%m.%Y}) sonra"
    # Aynı ayın TÜFE'si iki uçta: reel değişim nominalle aynı (dönem eşleme kuralı); ekranda bunu söyleyen not
    assert rd["reel"]["yuzde"] == rd["nominal_yuzde"] is not None
    assert rd["kapsam_notu"] == "Dönem başında (31 Ekim) değer yoktu." + api.AYNI_AY_REEL_NOTU
    # Çeyrek: dönem başı 30.09; açılış yine Kasım içinde, dönem sonu Kasım: aynı not
    rc = istemci_yap(y, bugun=KISA_BUGUN_2).get("/api/genel-bakis?donem=ceyrek").json()["toplam"]["reel_donem"]
    assert rc["kapsam_notu"].endswith(api.AYNI_AY_REEL_NOTU)


@pytest.mark.parametrize("uretim_gunu, bugun, ilk", [
    # Yeni ayın 2'sinde açılış, ayın 3'ünde bakılıyor: Ekim yayımlanmış, Kasım değil; gereken Aralık TÜFE'si
    (date(2026, 12, 17), date(2026, 12, 3), date(2026, 12, 2)),
    # Ay sonunda açılış (30.11), Kasım TÜFE'si yayımlanmış: gereken yine Aralık TÜFE'si
    (date(2026, 12, 15), date(2026, 12, 7), date(2026, 11, 30)),
])
def test_reel_donem_notu_gereken_ayi_soyler(tmp_path, uretim_gunu, bugun, ilk):
    y = kisa_olustur(tmp_path / "k", bugun=uretim_gunu)
    assert uretim_gunu - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE) == ilk
    t = istemci_yap(y, bugun=bugun).get("/api/genel-bakis").json()["toplam"]
    assert t["reel_donem"] is None
    assert t["reel_donem_notu"].endswith(f"ilk kayıt {api.duz_tarih(ilk, bugun)}. Aralık TÜFE'si 5 Ocak 2027'de.")


def test_ilk_kayit_bugunse_yuzde_yok(tmp_path):
    y = kisa_olustur(tmp_path / "k")
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    d = istemci_yap(y, bugun=ilk).get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["acilistan"] is False and d["nominal_yuzde"] is None
    # COINC'in fiyatı yok, gram altının ilk fiyatı açılıştan sonra (açılış günü değeri bilinmiyor; günlük değerleme
    # geleceğe bakmaz); önce o yazılır. İkisine de açılış günü fiyatı verilen kopyada "ilk kayıt bugün" notu çıkar.
    y2 = kisa_olustur(tmp_path / "k2", coinc_fiyat_gunu=ilk, ek_fiyatlar=[("gram_altin", ilk, 4_300)])
    d2 = istemci_yap(y2, bugun=ilk).get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d2["nominal_yuzde"] is None and d2["nominal_notu"] == api.ILK_KAYIT_BUGUN
    assert d2["reel"]["notu"] == api.ILK_KAYIT_BUGUN


def test_acilis_yeni_para_sayilmaz(demo_yollari, tmp_path):
    """Dönem içinde açılan hesabın ACILIS'i: dış akıştır (değişimden düşülür) ama yeni para değildir."""
    yol = str(tmp_path / "acilis.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "vadesiz", "ornek", "TL", None, "vadesiz", "2026-10-01", bugun=DEMO_BUGUN)
        pk.hesap_ekle(b, "altin", "ornek", "gram_altin", "STRATEJI", "altin_hesabi", "2026-11-05", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-10-01", "YATIRMA", [Bacak("vadesiz", 10_000 * 100 * vt.KURUS_BASINA_MIKTAR)],
                        karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
        pk.fiyat_ekle(b, "gram_altin", "2026-11-05", 4000 * 10**8, bugun=DEMO_BUGUN)
        pk.fiyat_ekle(b, "gram_altin", "2026-11-20", 4100 * 10**8, bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-11-05", "ACILIS", [Bacak("altin", 10 * 10**8, None)], bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-11-10", "YATIRMA", [Bacak("vadesiz", 2_500 * 100 * vt.KURUS_BASINA_MIKTAR)],
                        karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
    finally:
        b.close()
    istemci = TestClient(api.uygulama_olustur(api.Ayar(vt_yolu=yol, tufe_yolu=demo_yollari.tufe_yolu, demo=True,
                                                       arayuz_klasoru=None, bugun=lambda: DEMO_BUGUN)),
                         base_url=TEMEL)
    d = istemci.get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["acilistan"] is False
    assert d["yeni_para_tl"] == "2500.00"  # yalnızca YATIRMA
    assert d["acilis_tl"] == "40000.00"  # 10 gram × açılış günündeki 4.000 TL
    assert d["net_dis_akis_tl"] == "42500.00"
    # Değişim: 10.000 → 12.500 + 41.000; fiyat değişiminden yalnızca altının 100 TL'lik artışı (10 × 100)
    assert (d["degisim_tl"], d["piyasa_etkisi_tl"]) == ("43500.00", "1000.00")
    # Yatırılan para çizgisi açılış bakiyesiyle başlar (başlangıç sermayesi), sonra yeni parayla artar
    son = istemci.get("/api/aylik-seri").json()["noktalar"][-1]
    assert son["yatirilan_tl"] == "52500.00"


def test_acilis_fiyati_yoksa_notlar_varligi_soyler(tmp_path):
    """COINC'in fiyatı yalnızca bugün girilmiş: bugünkü toplam biliniyor, açılış günündeki değeri bilinmiyor.
    Notlarda ham kod yok: hesap okunur adla, varlık adıyla."""
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=KISA_BUGUN)
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    istemci = istemci_yap(y)
    g = istemci.get("/api/genel-bakis").json()
    assert g["toplam"]["deger_tl"] is not None
    d = g["toplam"]["donem"]
    assert d["nominal_yuzde"] is None
    # COINC'in ilk fiyatı açılıştan 15 gün sonra (7 günden geç): yaklaşık kural da çalışmaz, nedeni yazılı
    assert d["nominal_notu"] == (f"{api.tarih_ekli(ilk, 'de', KISA_BUGUN)} değeri bilinmeyen hesap var (Uydurma Kripto Borsası "
                                 "(demo) kripto hesabı (Örnek coin C (demo)); açılış günü ya da öncesinde fiyat yok, "
                                 "sonraki 7 gün içinde de yok); değişim hesaplanamadı.")
    assert d["yaklasik_notu"] is None
    s = istemci.get("/api/aylik-seri").json()
    assert s["yatirilan_notu"] == ("Yatırılan para hesaplanamadı: açılış değeri bilinmiyor (açılış günü ya da "
                                   f"öncesinde fiyat yok, sonraki 7 gün içinde de yok): Örnek coin C (demo) "
                                   f"({api.uzun_tarih(ilk)}).")
    assert s["yaklasik_notu"] is None
    assert all(n["yatirilan_tl"] is None for n in s["noktalar"])


def test_yatirilan_notu_fiyatlar_tamsa_yok(kisa_fiyatli, demo_yollari):
    assert istemci_yap(kisa_fiyatli).get("/api/aylik-seri").json()["yatirilan_notu"] is None
    from test_dashboard_api import istemci_yap as demo_istemci

    assert demo_istemci(demo_yollari).get("/api/aylik-seri").json()["yatirilan_notu"] is None


# ---------------------------------------------------------------------------
# Aylık grafik notları
# ---------------------------------------------------------------------------


def test_grafik_notu_ay_sonu_yokken(kisa, kisa_fiyatli):
    for y in (kisa, kisa_fiyatli):
        s = istemci_yap(y).get("/api/aylik-seri").json()
        assert s["grafik_notu"] == s["reel_grafik_notu"] == "Aylık grafik ilk ay sonundan sonra oluşur (30 Kasım)."
    # Bugünkü değer noktada (grafik yerine gösterilir); fiyatlı kopyada biliniyor
    son = istemci_yap(kisa_fiyatli).get("/api/aylik-seri").json()["noktalar"][-1]
    assert son["ay_ici"] and son["toplam_tl"] is not None


def test_grafik_notu_bir_ay_sonu(tmp_path):
    ilk = KISA_BUGUN_2 - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    y = kisa_olustur(tmp_path / "f", bugun=KISA_BUGUN_2, coinc_fiyat_gunu=ilk)
    s = istemci_yap(y, bugun=KISA_BUGUN_2).get("/api/aylik-seri").json()
    # Nominal: ay sonu + bugün = iki nokta, çizilir. Reel: yalnızca 30.11'in reel değeri var, çizilmez.
    assert s["grafik_notu"] is None
    assert s["reel_grafik_notu"] == ("Reel grafik, TÜFE'si yayımlanmış en az iki nokta olunca çizilir. "
                                     "Aralık TÜFE'si 5 Ocak 2027'de.")
    # Fiyatı eksik varlık varken iki nokta da değersiz: grafik yerine neden
    y2 = kisa_olustur(tmp_path / "e", bugun=KISA_BUGUN_2, coinc_fiyatsiz=True)
    s2 = istemci_yap(y2, bugun=KISA_BUGUN_2).get("/api/aylik-seri").json()
    assert s2["grafik_notu"] == "Aylık grafik çizilemiyor: değeri bilinmeyen hesap var (fiyat yok)."


def test_grafik_notu_uzun_gecmiste_yok(demo_yollari):
    from test_dashboard_api import istemci_yap as demo_istemci

    s = demo_istemci(demo_yollari).get("/api/aylik-seri").json()
    assert s["ay_sonu_sayisi"] == 10 and s["grafik_notu"] is None and s["reel_grafik_notu"] is None


def test_grafik_notu_islem_yok(demo_yollari, tmp_path):
    yol = str(tmp_path / "bos.db")
    vt.kur(yol)
    s = istemci_yap(demo_yollari, vt_yolu=yol).get("/api/aylik-seri").json()
    assert s["noktalar"] == [] and s["ay_sonu_sayisi"] == 0
    assert s["grafik_notu"].startswith("Henüz işlem yok")


@pytest.mark.parametrize("sorun, beklenen", [("tufe_yok", api.TUFE_YOK)])
def test_reel_grafik_notu_tufe_yoksa(tmp_path, sorun, beklenen):
    ilk = KISA_BUGUN_2 - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    y = kisa_olustur(tmp_path / "f", bugun=KISA_BUGUN_2, coinc_fiyat_gunu=ilk)
    s = istemci_yap(y, bugun=KISA_BUGUN_2, tufe_yolu=str(tmp_path / "yok.csv")).get("/api/aylik-seri").json()
    assert s["grafik_notu"] is None and s["reel_grafik_notu"] == beklenen


# ---------------------------------------------------------------------------
# Varlıklar: vadeli katılma, gümüş, eksik ve eski fiyat, boş hesaplar
# ---------------------------------------------------------------------------


def _varliklar(yollar):
    v = istemci_yap(yollar).get("/api/varliklar").json()
    satirlar = {}
    for k in v["kovalar"]:
        for a in k["ayaklar"]:
            for s in a["varliklar"]:
                satirlar[(k["kod"], s["varlik"])] = s
    return v, satirlar


def test_vadeli_katilma_bilgisi_toplama_katilmaz(kisa):
    v, satirlar = _varliklar(kisa)
    tl_acil = satirlar[("ACIL", "TL")]
    hesaplar = {h["kod"]: h for h in tl_acil["hesaplar"]}
    vade = hesaplar["acil_vadeli"]["vadeler"]
    bitis = KISA_BUGUN + timedelta(days=demo_veri.KISA_VADE_KALAN_GUN)
    assert len(vade) == 1 and vade[0]["bitis"] == bitis.isoformat() and vade[0]["kalan_gun"] == 22
    assert vade[0]["anapara_tl"] == "60000.00"
    # Beklenen kâr payı: 60.000 × %43,50 × 37 / 365 (bilgi)
    gun = (bitis - (KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE))).days
    assert vade[0]["beklenen_kar_payi_tl"] == api.tl(vt.bol_yuvarla(6_000_000 * 4350 * gun, 10000 * 365))
    assert v["vade_aciklama"] == api.VADE_ACIKLAMASI
    # Toplamlara katılmaz: acil kovasının değeri yalnızca bakiye (anapara), hesap değeri bakiye
    assert hesaplar["acil_vadeli"]["deger_tl"] == "60000.00"
    acil = next(k for k in v["kovalar"] if k["kod"] == "ACIL")
    assert acil["deger_tl"] == "60000.00"
    # Vadesi olmayan hesaplarda liste boş
    assert hesaplar["acil_bos_a"]["vadeler"] == []


def test_bos_acil_hesaplari_gizlenir(kisa):
    _, satirlar = _varliklar(kisa)
    hesaplar = {h["kod"]: h for h in satirlar[("ACIL", "TL")]["hesaplar"]}
    assert hesaplar["acil_bos_a"]["sifir_bakiye"] and hesaplar["acil_bos_b"]["sifir_bakiye"]
    assert not hesaplar["acil_vadeli"]["sifir_bakiye"]
    assert satirlar[("ACIL", "TL")]["sifir_bakiye"] is False


def test_gumus_plan_disi_elle_banka_alis_ve_eski(kisa):
    _, satirlar = _varliklar(kisa)
    gumus = satirlar[("PLAN_DISI", "gram_gumus")]
    assert (gumus["tur"], gumus["birim"]) == ("metal", "gram")
    assert gumus["fiyat"]["kaynak_etiketi"] == "elle, banka alış"
    assert gumus["fiyat"]["eski"] is True and gumus["fiyat"]["yas_gun"] == demo_veri.KISA_ESKI_FIYAT_GUN
    assert gumus["hesaplar"][0]["tur"] == "altin_hesabi"


def test_eksik_ve_eski_fiyat_gorunur(kisa):
    _, satirlar = _varliklar(kisa)
    coinc = satirlar[("PLAN_DISI", "COINC")]
    assert coinc["deger_tl"] is None and coinc["fiyat"] is None
    assert coinc["deger_notu"] == f"Fiyat yok ({KISA_BUGUN:%d.%m.%Y} veya öncesi); değer bilinmiyor."
    g = istemci_yap(kisa).get("/api/genel-bakis").json()
    assert g["tazelik"]["fiyatsiz"] == ["COINC"] and g["tazelik"]["eski_sayisi"] == 1
    # Ana mesajda hesap kodu yerine okunur ad; aynı kurumda üç kripto hesabı olduğu için varlık adı ayraçta
    assert g["ana_mesaj"]["tur"] == "hata"
    assert g["ana_mesaj"]["metin"] == ("Değeri bilinmeyen hesap var (fiyat yok): Uydurma Kripto Borsası (demo) kripto "
                                       "hesabı (Örnek coin C (demo)).")
    assert "35 günden eski fiyat: Gram gümüş (" in " ".join(g["ana_mesaj"]["digerleri"])
    # Coin'lerin maliyeti tamamen bilinmiyor: tutar yok (₺0,00 yazılmaz), miktarın tamamı bilinmiyor
    assert satirlar[("PLAN_DISI", "COINA")]["maliyet"] == {"durum": "bilinmiyor", "bilinen_tl": None,
                                                           "bilinmeyen_miktar": "0.004"}


def test_tampon_tanimli_ve_tanimsiz(tmp_path, kisa):
    tanimli = istemci_yap(kisa).get("/api/genel-bakis").json()["tampon"]
    assert tanimli["tanimli"] and tanimli["tampon_tl"] == "20000.00" and tanimli["fazla_nakit_tl"] is not None
    y = kisa_olustur(tmp_path / "t", tampon=False)
    tanimsiz = istemci_yap(y).get("/api/genel-bakis").json()
    assert tanimsiz["tampon"]["tanimli"] is False and "Tampon tanımlı değil" in tanimsiz["tampon"]["bilgi"]
    assert not any("Fazla nakit" in m for m in [tanimsiz["ana_mesaj"]["metin"], *tanimsiz["ana_mesaj"]["digerleri"]])


# ---------------------------------------------------------------------------
# TÜFE tazeliği
# ---------------------------------------------------------------------------


def _seri(son_ay):
    donemler = pd.period_range("2025-01", son_ay, freq="M")
    return pd.Series(range(100, 100 + len(donemler)), dtype=float,
                     index=donemler.to_timestamp(how="end").normalize())


@pytest.mark.parametrize("bugun, son_ay, not_var", [
    (date(2026, 11, 29), "2026-10", False),
    (date(2026, 11, 29), "2026-09", False),
    (date(2026, 11, 3), "2026-09", False),  # Ekim TÜFE'si 05.11'de: normal
    (date(2026, 11, 29), "2026-08", True),
    (date(2027, 1, 10), "2026-10", True),
    (date(2027, 1, 10), "2026-11", False),
])
def test_tufe_guncel_degil_notu(bugun, son_ay, not_var):
    metin = api.tufe_guncel_degil_notu(_seri(son_ay), bugun)
    assert (metin is not None) == not_var
    if not_var:
        assert metin.endswith(": python evds_cek.py tufe") and "son ay" in metin


def test_tufe_guncel_degil_notu_api(kisa, tmp_path):
    g = istemci_yap(kisa).get("/api/genel-bakis").json()
    assert g["tufe"]["guncel_degil_notu"] is None
    # Aynı TÜFE dosyası, üç ay sonra açılırsa (son ay Ekim, bugün Şubat)
    g2 = istemci_yap(kisa, bugun=date(2027, 2, 1)).get("/api/genel-bakis").json()
    assert g2["tufe"]["guncel_degil_notu"] == "TÜFE dosyası güncel değil (son ay Ekim 2026): python evds_cek.py tufe"
    # TÜFE dosyası yoksa bu not çıkmaz; bilgi alanı nedeni söyler
    g3 = istemci_yap(kisa, tufe_yolu=str(tmp_path / "yok.csv")).get("/api/genel-bakis").json()
    assert g3["tufe"]["guncel_degil_notu"] is None and g3["tufe"]["bilgi"] == api.TUFE_YOK


def test_guncelleme_komutu_readme_ile_ayni():
    """Notta yazan komut gerçekten var: evds_cek.py seri adı 'tufe' ve README aynı biçimi anlatır."""
    assert api.TUFE_GUNCELLE_KOMUTU == "python evds_cek.py tufe"
    assert "tufe" in {s["ad"] for s in config.EVDS_SERILERI}
    with open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "README.md"), encoding="utf-8") as f:
        assert api.TUFE_GUNCELLE_KOMUTU in f.read()


# ---------------------------------------------------------------------------
# baslat.py: --senaryo, --tamponsuz, --logo-listesi
# ---------------------------------------------------------------------------


class SahteSunucu:
    son = None

    def __init__(self, ayar):
        self.ayar, self.started = ayar, False
        SahteSunucu.son = self

    def run(self):
        self.started = True


def test_logo_listesi_demo_db(kisa, tmp_path):
    klasor = tmp_path / "logolar"
    klasor.mkdir()
    (klasor / "ornekbanka_a.png").write_bytes(b"x")
    (klasor / "COINA.svg").write_text("<svg/>", encoding="utf-8")
    satirlar = baslat.logo_listesi(kisa.vt_yolu, klasor)
    metin = "\n".join(satirlar)
    assert "  ornekbanka_a  var: ornekbanka_a.png" in metin
    assert "yok: ornekbanka_b.svg ya da ornekbanka_b.png" in metin
    assert "var: COINA.svg" in metin and "yok: COINC.svg ya da COINC.png" in metin
    assert "gram_gumus" in metin and "\n  TL " not in metin  # TL için logo beklenmez
    # Hesabı olmayan varlık (ör. kurulumdaki başka varlıklar) listelenmez; yalnızca hesabı olanlar
    kodlar = [s.split()[0] for s in satirlar if s.startswith("  ")]
    assert sorted(kodlar) == sorted(["ornekbanka_a", "ornekbanka_b", "ornekborsa", "COINA", "COINB", "COINC",
                                     "DZE", "TMG", "gram_altin", "gram_gumus"])


def test_logo_listesi_salt_okuma_ve_sunucu_acmaz(kisa, monkeypatch, capsys, tmp_path):
    once = os.stat(kisa.vt_yolu).st_size
    monkeypatch.setattr(config, "VERITABANI_YOLU", kisa.vt_yolu)
    # Gerçek (kişisel) logo klasörüne bakılmaz: varsayılan klasör geçici, boş bir klasöre yönlendirilir
    monkeypatch.setattr(api, "LOGO_KLASORU", tmp_path / "logolar")

    def yasak(*_a, **_k):
        raise AssertionError("--logo-listesi sunucu açmamalı ve port denetlememeli")

    monkeypatch.setattr(baslat.uvicorn, "Server", yasak)
    monkeypatch.setattr(baslat, "port_bos_mu", yasak)
    monkeypatch.setattr(baslat.demo_veri, "demo_olustur", yasak)
    assert baslat.main(["--logo-listesi"]) == 0
    cikti = capsys.readouterr().out
    assert "Kurumlar:" in cikti and "ornekborsa" in cikti
    assert os.stat(kisa.vt_yolu).st_size == once


def test_logo_listesi_veritabani_yoksa(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(config, "VERITABANI_YOLU", str(tmp_path / "yok.db"))
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    assert baslat.main(["--logo-listesi"]) == 1
    assert "Veritabanı bulunamadı" in capsys.readouterr().err
    assert not (tmp_path / "yok.db").exists()


@pytest.mark.parametrize("argv", [["--senaryo", "kisa"], ["--tamponsuz"], ["--demo", "--logo-listesi"],
                                  ["--demo", "--senaryo", "uzun"]])
def test_gecersiz_arguman_birlesimleri(argv, monkeypatch):
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    with pytest.raises(SystemExit) as hata:
        baslat.main(argv)
    assert hata.value.code == 2


def test_demo_kisa_tamponsuz_baslatma(monkeypatch, tmp_path):
    klasor = tmp_path / "demo"
    klasor.mkdir()
    olusturulan = {}
    gercek = demo_veri.demo_olustur

    def kaydet(k, **ek):
        olusturulan.update(ek)
        return gercek(k, bugun=KISA_BUGUN, **ek)

    monkeypatch.setattr(baslat.tempfile, "mkdtemp", lambda prefix: str(klasor))
    monkeypatch.setattr(baslat, "eski_demolari_temizle", lambda: 0)
    monkeypatch.setattr(baslat.demo_veri, "demo_olustur", kaydet)
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    monkeypatch.setattr(baslat, "port_bos_mu", lambda host, port: True)
    assert baslat.main(["--demo", "--senaryo", "kisa", "--tamponsuz", "--tarayicisiz"]) == 0
    assert olusturulan == {"senaryo": "kisa", "tampon": False}
    assert SahteSunucu.son.ayar.host == "127.0.0.1"
    assert not klasor.exists()


# ---------------------------------------------------------------------------
# baslat.py: PIYASA_DEMO_BUGUN (yalnızca demo; uçtan uca testleri takvimden bağımsız yapar)
# ---------------------------------------------------------------------------


def _ayar_yakala(monkeypatch):
    """api.uygulama_olustur'a verilen Ayar'ı kaydeder; uygulama gerçek fonksiyonla kurulur."""
    yakalanan = []
    gercek = api.uygulama_olustur

    def kaydet(ayar):
        yakalanan.append(ayar)
        return gercek(ayar)

    monkeypatch.setattr(baslat.api, "uygulama_olustur", kaydet)
    return yakalanan


def test_demo_bugun_degiskeni_demoda_veri_ve_apiye_gecer(monkeypatch, tmp_path, capsys):
    klasor = tmp_path / "demo"
    klasor.mkdir()
    sabit = date(2026, 12, 10)  # ayın 1–15'i: kısa senaryoda "Ay" varsayılan
    olusturulan = {}
    gercek = demo_veri.demo_olustur

    def kaydet(k, **ek):
        olusturulan.update(ek)
        return gercek(k, **ek)

    cevaplar = []

    class IstekAtanSunucu(SahteSunucu):
        def run(self):
            # Sunucu kapanmadan (demo klasörü silinmeden) API'ye sorulur
            cevaplar.append(TestClient(self.ayar.app, base_url=TEMEL).get("/api/genel-bakis").json())

    monkeypatch.setenv(baslat.DEMO_BUGUN_DEGISKENI, sabit.isoformat())
    monkeypatch.setattr(baslat.tempfile, "mkdtemp", lambda prefix: str(klasor))
    monkeypatch.setattr(baslat, "eski_demolari_temizle", lambda: 0)
    monkeypatch.setattr(baslat.demo_veri, "demo_olustur", kaydet)
    monkeypatch.setattr(baslat.uvicorn, "Server", IstekAtanSunucu)
    monkeypatch.setattr(baslat, "port_bos_mu", lambda host, port: True)
    ayarlar = _ayar_yakala(monkeypatch)
    assert baslat.main(["--demo", "--senaryo", "kisa", "--tarayicisiz"]) == 0
    assert olusturulan == {"senaryo": "kisa", "tampon": None, "bugun": sabit}
    assert ayarlar[0].demo and ayarlar[0].bugun() == sabit
    assert cevaplar[0]["varsayilan_donem"] == "ay"
    assert "bugün sabit 2026-12-10" in capsys.readouterr().out
    assert not klasor.exists()


def test_demo_bugun_degiskeni_gercek_veride_yok_sayilir(monkeypatch, capsys):
    """Gerçek veriyle (demo değil) değişken ayarlı olsa bile tarih date.today kalır ve uyarı yazılır. Sunucu
    sahte; config.VERITABANI_YOLU conftest'te geçici, var olmayan bir yola yönlendirilmiştir (açılmaz)."""

    def yasak(*_a, **_k):
        raise AssertionError("gerçek veri modunda demo verisi üretilmemeli")

    monkeypatch.setenv(baslat.DEMO_BUGUN_DEGISKENI, "2026-12-10")
    monkeypatch.setattr(baslat.demo_veri, "demo_olustur", yasak)
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    monkeypatch.setattr(baslat, "port_bos_mu", lambda host, port: True)
    monkeypatch.setattr(config, "NAKIT_TAMPONU_TL", None)
    ayarlar = _ayar_yakala(monkeypatch)
    assert baslat.main(["--tarayicisiz"]) == 0
    assert not ayarlar[0].demo and ayarlar[0].bugun == date.today
    err = capsys.readouterr().err
    assert "PIYASA_DEMO_BUGUN yalnızca --demo ile kullanılır; gerçek veriyle yok sayıldı" in err


@pytest.mark.parametrize("deger", ["2026-13-01", "2026-02-30", "26-11-2026", "20261126", "2026-11-26T00:00",
                                   "2026-11-2", "٢٠٢٦-١١-٢٦", "dün"])
def test_demo_bugun_degiskeni_gecersizse_durur(deger, monkeypatch, capsys):
    def yasak(*_a, **_k):
        raise AssertionError("geçersiz günle demo üretilmemeli, port denetlenmemeli")

    monkeypatch.setenv(baslat.DEMO_BUGUN_DEGISKENI, deger)
    monkeypatch.setattr(baslat.demo_veri, "demo_olustur", yasak)
    monkeypatch.setattr(baslat, "port_bos_mu", yasak)
    monkeypatch.setattr(baslat.uvicorn, "Server", yasak)
    assert baslat.main(["--demo", "--tarayicisiz"]) == 1
    assert "PIYASA_DEMO_BUGUN YYYY-AA-GG biçiminde geçerli bir gün olmalı" in capsys.readouterr().err


def test_demo_bugun_oku():
    assert baslat.demo_bugun_oku(True, {}) is None
    assert baslat.demo_bugun_oku(True, {"PIYASA_DEMO_BUGUN": "  "}) is None
    assert baslat.demo_bugun_oku(True, {"PIYASA_DEMO_BUGUN": " 2027-03-01 "}) == date(2027, 3, 1)
    assert baslat.demo_bugun_oku(False, {}) is None
