"""Dashboard API içeriği ve ana mesaj kuralları (uydurma demo veritabanı, sabit "bugün").

Ana mesaj önceliği: değeri bilinmeyen hesap > eski fiyat > vade > tampon üstü nakit > yedek (yalnızca ana mesaj
olarak; hiç yedek yok ya da son yedekten sonra değişiklik var) > Aralık > "yapacak bir şey yok". Tampon kuralı (D2): mesaj yalnızca dağıtılmamış nakit tamponu aştığında; para sırası tampon →
acil durum hedefi → strateji (en eksik ayak). Tampon tanımlı değilse kural çalışmaz.
"""

import sqlite3
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

import dashboard_api as api
import portfoy_durum as durum
import portfoy_kayit as pk
import veritabani as vt
from conftest import DEMO_BUGUN
from portfoy_kayit import Bacak

TEMEL = "http://127.0.0.1:8765"


def istemci_yap(demo_yollari, **ek):
    ayar = dict(vt_yolu=demo_yollari.vt_yolu, tufe_yolu=demo_yollari.tufe_yolu,
                tampon_kurus=demo_yollari.tampon_kurus, demo=True, arayuz_klasoru=None, bugun=lambda: DEMO_BUGUN)
    ayar.update(ek)
    return TestClient(api.uygulama_olustur(api.Ayar(**ayar)), base_url=TEMEL)


@pytest.fixture
def istemci(demo_yollari):
    return istemci_yap(demo_yollari)


def D(metin):
    return Decimal(metin)


# --- Uçlar --------------------------------------------------------------------------------------------------


def test_saglik(istemci):
    s = istemci.get("/api/saglik").json()
    assert s["veritabani"] == "hazir" and s["salt_okuma"] is True and s["demo"] is True
    assert s["sema_surumu"] == 3 and s["tufe_son_ay"] == "2026-10"


def test_veritabani_yoksa(demo_yollari, tmp_path):
    istemci = istemci_yap(demo_yollari, vt_yolu=str(tmp_path / "yok.db"))
    s = istemci.get("/api/saglik").json()
    assert s["veritabani"] == "yok" and s["salt_okuma"] is None
    yanit = istemci.get("/api/genel-bakis")
    assert yanit.status_code == 503 and "bulunamadı" in yanit.json()["detail"]
    assert not (tmp_path / "yok.db").exists()  # okuma bağlantısı dosya oluşturmaz


def test_genel_bakis(istemci):
    g = istemci.get("/api/genel-bakis").json()
    assert g["tarih"] == "2026-11-26"
    assert g["ana_mesaj"] == {"tur": "bilgi", "metin": "Bu ay yapacak bir şey yok, dengelemeye 35 gün kaldı.",
                              "vurgu": "35 gün", "aciklama": None, "digerleri": []}
    assert g["toplam"]["etiket"] == "Bugünkü fiyatla değer (vergi ve masraf öncesi)"
    kovalar = {k["kod"]: k for k in g["kovalar"]}
    # Para planı sırası (ekranlarda ve API'de aynı)
    assert list(kovalar) == ["STRATEJI", "ACIL", "DAGITILMAMIS", "PLAN_DISI"]
    assert sum(D(k["deger_tl"]) for k in g["kovalar"]) == D(g["toplam"]["deger_tl"])
    assert kovalar["ACIL"]["hedef_tl"] == "150000.00" and kovalar["ACIL"]["doluluk_yuzde"] is not None
    ayaklar = g["strateji"]["ayaklar"]
    assert g["strateji"]["kod"] == "P10" and len(ayaklar) == 4
    assert all(a["hedef_yuzde"] == "25.00" for a in ayaklar)
    assert abs(sum(D(a["agirlik_yuzde"]) for a in ayaklar) - 100) <= D("0.02")
    for a in ayaklar:
        assert D(a["fark_puan"]) == D(a["agirlik_yuzde"]) - D(a["hedef_yuzde"])
    assert g["dengeleme"] == {"tarih": "2026-12-31", "kalan_gun": 35}
    assert g["tampon"]["tanimli"] and g["tampon"]["tampon_tl"] == "30000.00"
    assert g["son_yedek"]["uyari"] is False


def test_donem_degisimi_ve_gecici_reel(istemci, demo_yollari):
    donem = istemci.get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert donem["baslangic_tarihi"] == "2026-10-31"
    assert D(donem["degisim_tl"]) == D(donem["net_dis_akis_tl"]) + D(donem["piyasa_etkisi_tl"])
    # Kasım'ın tek dış akışı ayın ilk iş günündeki YATIRMA
    import yedek_ortak as yo

    b = yo.okuma_baglantisi(demo_yollari.vt_yolu)
    try:
        yatirma = b.execute("SELECT SUM(bc.miktar_e8) FROM islemler i JOIN islem_bacaklari bc ON bc.islem_id = i.id "
                            "WHERE i.tur = 'YATIRMA' AND i.tarih > '2026-10-31'").fetchone()[0]
    finally:
        b.close()
    assert D(donem["net_dis_akis_tl"]) * 100 == yatirma // 10**6
    assert donem["baslik"] == "Bu ay (31.10.2026 sonrası)" and donem["bitis_tarihi"] == "2026-11-26"
    # Kasım TÜFE'si yayımlanmadı: reel RAKAM YOK (son TÜFE ile bölmek Kasım enflasyonunu sıfır saymak olurdu)
    assert donem["reel"] == {"yuzde": None, "gecici": True, "notu": "Kasım TÜFE'si 5 Aralık'ta"}
    assert donem["nominal_yuzde"] is not None
    assert donem["yontem_kisa"] == "Yeni para hariç, yaklaşık."
    yil = istemci.get("/api/genel-bakis?donem=yil").json()["toplam"]["donem"]
    # Yıl başında (31.12.2025) değer yoktu; ilk kayıt 02.01.2026: değişim açılıştan bu yana (Parça 2b)
    assert (yil["baslangic_tarihi"], yil["acilistan"]) == ("2026-01-02", True)
    assert yil["baslik"] == "Açılıştan bu yana (02.01.2026 sonrası)"
    assert yil["kapsam_notu"] == "Dönem başında (31 Aralık 2025) değer yoktu."
    assert yil["nominal_yuzde"] is not None and yil["nominal_notu"] is None
    assert yil["reel"] == {"yuzde": None, "gecici": True, "notu": "Kasım TÜFE'si 5 Aralık'ta"}
    assert donem["nominal_notu"] is None and donem["acilistan"] is False and donem["kapsam_notu"] is None
    assert istemci.get("/api/genel-bakis?donem=hafta").status_code == 422


def test_tazelik_ve_kaynak_etiketi(istemci):
    t = istemci.get("/api/genel-bakis").json()["tazelik"]
    satirlar = {s["varlik"]: s["fiyat"] for s in t["satirlar"]}
    assert satirlar["gram_altin"]["kaynak_etiketi"] == "elle, banka alış"
    assert satirlar["TMG"]["kaynak_etiketi"] == "TEFAS dosyası" and satirlar["TMG"]["tarih"] == "2026-11-26"
    assert t["esik_gun"] == 35 and t["eski_sayisi"] == 0


def test_35_gunden_eski_fiyat(demo_yollari):
    g = istemci_yap(demo_yollari, bugun=lambda: date(2027, 1, 15)).get("/api/genel-bakis").json()
    satirlar = {s["varlik"]: s["fiyat"] for s in g["tazelik"]["satirlar"]}
    assert satirlar["gram_altin"]["eski"] and satirlar["TMG"]["eski"]
    assert g["ana_mesaj"]["tur"] == "uyari" and g["ana_mesaj"]["metin"].startswith("35 günden eski fiyat")
    # 34 gün: henüz eski değil (altının son fiyatı 20.11.2026)
    g = istemci_yap(demo_yollari, bugun=lambda: date(2026, 12, 24)).get("/api/genel-bakis").json()
    assert not {s["varlik"]: s["fiyat"] for s in g["tazelik"]["satirlar"]}["gram_altin"]["eski"]


@pytest.mark.parametrize("kaynak, eski", [("elle", True), ("tefas_dosya", True), ("binance", False), ("evds", False)])
def test_eski_etiketi_yalnizca_elle_ve_tefas(kaynak, eski):
    fiyat = {"fiyat_e8": 10**8, "tarih": "2026-01-01", "kaynak": kaynak}
    assert api.fiyat_bilgisi(fiyat, "fon", date(2026, 3, 1)).eski is eski


def test_tampon_tanimli_degil(demo_yollari):
    g = istemci_yap(demo_yollari, tampon_kurus=None).get("/api/genel-bakis").json()
    assert g["tampon"]["tanimli"] is False and "tanımlı değil" in g["tampon"]["bilgi"]


def test_tampon_asilinca_mesaj(demo_yollari):
    # Demo vadesizi 30.000 TL; tampon 20.000 TL olursa 10.000 TL fazla, acil hedef dolu
    g = istemci_yap(demo_yollari, tampon_kurus=2_000_000).get("/api/genel-bakis").json()
    assert g["ana_mesaj"]["tur"] == "uyari"
    assert g["ana_mesaj"]["metin"].startswith("Fazla nakit ₺10.000,00 (tampon üstü): acil durum hedefi dolu;")
    assert g["ana_mesaj"]["aciklama"] == durum.TAVSIYE_DEGIL
    assert g["tampon"]["fazla_nakit_tl"] == "10000.00"


def test_aylik_seri(istemci):
    s = istemci.get("/api/aylik-seri").json()
    noktalar = s["noktalar"]
    tarihler = [n["tarih"] for n in noktalar]
    assert tarihler[0] == "2026-01-31" and tarihler[-2:] == ["2026-10-31", "2026-11-26"]
    assert len(tarihler) == 11 and [n["ay_ici"] for n in noktalar].count(True) == 1
    assert s["reel_aciklama"].startswith("Reel değerler Ekim 2026 TL'siyle")
    ekim, kasim = noktalar[-2], noktalar[-1]
    assert ekim["reel_tl"] == ekim["toplam_tl"] and ekim["reel_gecici"] is False
    assert ekim["yatirilan_reel_tl"] is not None
    # Kasım TÜFE'si yayımlanmadı: reel değer yok (çizilmez), geçici = bekleniyor
    assert kasim["reel_gecici"] is True and kasim["reel_tl"] is None and kasim["yatirilan_reel_tl"] is None
    assert s["reel_bekleyen_notu"] == "Kasım TÜFE'si 5 Aralık'ta"
    assert all(not n["reel_gecici"] for n in noktalar[:-1])
    for n in noktalar:
        assert list(n["kovalar"]) == ["STRATEJI", "ACIL", "DAGITILMAMIS", "PLAN_DISI"]
        assert sum(D(v) for v in n["kovalar"].values()) == D(n["toplam_tl"])
    for n in noktalar[:-1]:
        assert D(n["reel_tl"]) >= D(n["toplam_tl"])  # uydurma TÜFE artıyor: eski TL bugün daha değerli
        assert D(n["yatirilan_reel_tl"]) >= D(n["yatirilan_tl"])


def test_varliklar(istemci):
    v = istemci.get("/api/varliklar").json()
    assert sum(D(k["deger_tl"]) for k in v["kovalar"]) == D(v["toplam_tl"])
    strateji = v["kovalar"][0]
    assert strateji["kod"] == "STRATEJI" and len(strateji["ayaklar"]) == 4
    for kova in v["kovalar"]:
        assert sum(D(a["deger_tl"]) for a in kova["ayaklar"]) == D(kova["deger_tl"])
        for ayak in kova["ayaklar"]:
            for varlik in ayak["varliklar"]:
                assert sum(D(h["deger_tl"]) for h in varlik["hesaplar"]) == D(varlik["deger_tl"])
    altin = strateji["ayaklar"][0]["varliklar"][0]
    assert altin["varlik"] == "gram_altin" and altin["birim"] == "gram"
    assert altin["fiyat"]["kaynak_etiketi"] == "elle, banka alış" and altin["maliyet"]["bilinmeyen_miktar"] is None
    gecmis = istemci.get("/api/varliklar?tarih=2026-06-30").json()
    assert gecmis["tarih"] == "2026-06-30" and D(gecmis["toplam_tl"]) < D(v["toplam_tl"])


def _hesap_satirlari(v):
    """Varlıklar yanıtındaki her hesap: (kova, ayak, varlık, hesap)."""
    return [(kova, ayak, varlik, h) for kova in v["kovalar"] for ayak in kova["ayaklar"]
            for varlik in ayak["varliklar"] for h in varlik["hesaplar"]]


def test_sifir_bakiyeli_hesap_isaretlenir(istemci):
    v = istemci.get("/api/varliklar").json()
    satirlar = _hesap_satirlari(v)
    # Alan yalnızca bakiyeye bağlı: miktarı sıfır olan hesap işaretli, diğerleri değil
    for _kova, _ayak, _varlik, h in satirlar:
        assert h["sifir_bakiye"] is (D(h["miktar"]) == 0)
    # Demo: kripto alımından sonra borsa_tl'de para kalmadı; aynı varlığın vadesiz hesabı dolu
    kova, ayak, tl_varlik, borsa = next(s for s in satirlar if s[3]["kod"] == "borsa_tl")
    assert borsa["sifir_bakiye"] is True and D(borsa["deger_tl"]) == 0 and borsa["agirlik_yuzde"] == "0.00"
    assert kova["kod"] == "DAGITILMAMIS" and tl_varlik["varlik"] == "TL"
    assert tl_varlik["sifir_bakiye"] is False and ayak["sifir_bakiye"] is False and kova["sifir_bakiye"] is False
    # Gizleme sonrası varlığın tek hesabı kalır (arayüz tek çocuk kuralıyla tek satırda birleştirir)
    assert [h["kod"] for h in tl_varlik["hesaplar"] if not h["sifir_bakiye"]] == ["vadesiz"]
    # Sıfır bakiyeli satırların değeri sıfır: grup toplamları gizlenenler olmadan da aynı
    for kova in v["kovalar"]:
        gorunur = [D(h["deger_tl"]) for k, _a, _v, h in satirlar if k is kova and not h["sifir_bakiye"]]
        assert sum(gorunur) == D(kova["deger_tl"])


def test_sifir_bakiye_grup_duzeyinde(demo_yollari, tmp_path):
    # Bütün hesapları sıfır olan kova, ayak ve varlık da işaretli; bakiyesi olan grup işaretsiz
    yol = str(tmp_path / "sifir.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.varlik_ekle(b, "BTC", "Bitcoin (uydurma)", "kripto", "adet")
        pk.hesap_ekle(b, "vadesiz", "ornek", "TL", None, "vadesiz", "2026-11-01", bugun=DEMO_BUGUN)
        pk.hesap_ekle(b, "kripto_btc", "ornek", "BTC", "PLAN_DISI", "kripto", "2026-11-01", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-11-02", "YATIRMA", [Bacak("vadesiz", 1_000 * 100 * vt.KURUS_BASINA_MIKTAR)],
                        karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
    finally:
        b.close()
    v = istemci_yap(demo_yollari, vt_yolu=yol).get("/api/varliklar").json()
    kovalar = {k["kod"]: k for k in v["kovalar"]}
    plan_disi = kovalar["PLAN_DISI"]
    assert plan_disi["sifir_bakiye"] is True and D(plan_disi["deger_tl"]) == 0
    ayak = plan_disi["ayaklar"][0]
    btc = ayak["varliklar"][0]
    assert ayak["sifir_bakiye"] is True and btc["sifir_bakiye"] is True and btc["hesaplar"][0]["sifir_bakiye"] is True
    nakit = kovalar["DAGITILMAMIS"]
    assert nakit["sifir_bakiye"] is False and nakit["deger_tl"] == "1000.00" == v["toplam_tl"]


@pytest.mark.parametrize("tarih", ["2026-11-27", "2026-13-01", "26-11-2026", "bugün"])
def test_varliklar_gecersiz_tarih(istemci, tarih):
    assert istemci.get(f"/api/varliklar?tarih={tarih}").status_code == 422


def test_kurallar(istemci):
    k = istemci.get("/api/kurallar").json()
    assert (k["dengeleme_ay"], k["dengeleme_gun"]) == (12, 31)
    assert k["reel_dusus_esigi_yuzde"] == 35 and k["fiyat_eski_gun"] == 35 and k["tufe_yayin_gunu"] == 5
    assert any("%35" in m for m in k["metinler"]) and any("en eksik ayağa" in m for m in k["metinler"])


def test_tufe_yoksa_reel_hesaplanmaz(demo_yollari, tmp_path):
    istemci = istemci_yap(demo_yollari, tufe_yolu=str(tmp_path / "yok.csv"))
    g = istemci.get("/api/genel-bakis").json()
    assert g["toplam"]["donem"]["reel"]["yuzde"] is None and "TÜFE verisi yok" in g["toplam"]["donem"]["reel"]["notu"]
    assert all(n["reel_tl"] is None for n in istemci.get("/api/aylik-seri").json()["noktalar"])


# --- Saf yardımcılar ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("bugun, beklenen", [
    (date(2026, 11, 26), date(2026, 12, 31)), (date(2026, 12, 31), date(2026, 12, 31)),
    (date(2027, 1, 1), date(2027, 12, 31)),
])
def test_dengeleme_tarihi(bugun, beklenen):
    assert api.dengeleme_tarihi(bugun) == beklenen


@pytest.mark.parametrize("donem, beklenen", [("ay", date(2026, 10, 31)), ("ceyrek", date(2026, 9, 30)),
                                             ("yil", date(2025, 12, 31))])
def test_donem_baslangici(donem, beklenen):
    assert api.donem_baslangici(date(2026, 11, 26), donem) == beklenen


@pytest.mark.parametrize("kurus, metin", [(0, "0.00"), (5, "0.05"), (123456, "1234.56"), (-1999, "-19.99"),
                                          (None, None)])
def test_tl_metni(kurus, metin):
    assert api.tl(kurus) == metin


def test_dis_akis_turleri_sorguyla_ayni():
    import inspect

    kaynak = inspect.getsource(api.dis_akislar)
    assert "i.tur IN (" + ", ".join(f"'{t}'" for t in api.DIS_AKIS_TURLERI) + ")" in kaynak


def girdi(**ek):
    temel = dict(bugun=date(2026, 11, 26), eksik_hesaplar=[], eski_fiyatlar=[], vadeler=[], dagitilmamis_kurus=0,
                 tampon_kurus=3_000_000, acil_deger_kurus=15_000_000, acil_hedef_kurus=15_000_000,
                 en_eksik_ayak="S&P 500", yedek_uyarisi=None)
    temel.update(ek)
    return api.MesajGirdisi(**temel)


def test_mesaj_varsayilan_ve_aralik():
    assert api.ana_mesaj_uret(girdi()).metin == "Bu ay yapacak bir şey yok, dengelemeye 35 gün kaldı."
    aralik = api.ana_mesaj_uret(girdi(bugun=date(2026, 12, 10)))
    assert aralik.tur == "bilgi" and aralik.metin == "Dengeleme ayı: yıllık dengeleme 31 Aralık'ta, 21 gün kaldı."


def test_mesaj_oncelik_sirasi():
    m = api.ana_mesaj_uret(girdi(
        bugun=date(2026, 12, 10), eksik_hesaplar=["kripto"], eski_fiyatlar=[("gram_altin", "2026-10-01")],
        vadeler=[("katilma", "2026-12-20", 10)], dagitilmamis_kurus=4_000_000, yedek_uyarisi="Son yedek eski.",
    ))
    assert m.tur == "hata" and m.metin.startswith("Değeri bilinmeyen hesap var")
    sira = [m.metin, *m.digerleri]
    # Yedek uyarısı diğer mesajlar listesine girmez (Veri durumu'nda zaten yazar; tekrar olmasın)
    beklenen_baslar = ["Değeri bilinmeyen", "35 günden eski fiyat: gram_altin (1 Ekim)", "katilma: vade 10 gün",
                       "Fazla nakit", "Dengeleme ayı"]
    assert len(sira) == len(beklenen_baslar)
    for metin, bas in zip(sira, beklenen_baslar):
        assert metin.startswith(bas), (metin, bas)


def test_mesaj_yedek_yalnizca_ana_mesaj_olabilir():
    yedek = "Son yedekten sonra veritabanında değişiklik var; 'python yedek_al.py' ile yedek alın."
    # Üstündeki kurallardan hiçbiri yoksa ana mesaj; Aralık bilgisi diğer mesajlarda
    m = api.ana_mesaj_uret(girdi(bugun=date(2026, 12, 10), yedek_uyarisi=yedek))
    assert (m.tur, m.metin) == ("uyari", yedek)
    assert m.digerleri == ["Dengeleme ayı: yıllık dengeleme 31 Aralık'ta, 21 gün kaldı."]
    # Vade mesajının önüne geçmez ve onun altında da tekrar edilmez
    m = api.ana_mesaj_uret(girdi(vadeler=[("Örnek Banka katılma hesabı", "2026-12-20", 24)], yedek_uyarisi=yedek))
    assert m.metin == "Örnek Banka katılma hesabı: vade 24 gün sonra (20 Aralık) doluyor."
    assert m.digerleri == []
    # Uyarı yoksa (değişiklik yok) mesaj da yok
    assert api.ana_mesaj_uret(girdi(yedek_uyarisi=None)).metin.startswith("Bu ay yapacak bir şey yok")


@pytest.mark.parametrize("kalan, var", [(31, False), (30, True), (0, True), (-1, True)])
def test_mesaj_vade_esigi(kalan, var):
    m = api.ana_mesaj_uret(girdi(vadeler=[("katilma", "2026-12-26", kalan)]))
    assert (m.tur == "uyari") is var
    if kalan < 0:
        assert "doldu ama kapatılmamış" in m.metin


def test_tampon_tanimsizsa_nakit_mesaji_yok():
    m = api.ana_mesaj_uret(girdi(tampon_kurus=None, dagitilmamis_kurus=10**9))
    assert m.metin.startswith("Bu ay yapacak bir şey yok")


def test_tampon_esitse_mesaj_yok_bir_kurus_fazlaysa_var():
    assert api.ana_mesaj_uret(girdi(dagitilmamis_kurus=3_000_000)).tur == "bilgi"
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=3_000_001))
    assert m.metin.startswith("Fazla nakit ₺0,01 (tampon üstü)") and m.aciklama == durum.TAVSIYE_DEGIL


def test_para_sirasi_acil_once():
    # Fazla 5.000; acil hedefe 20.000 kaldı: tamamı acile
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=3_500_000, acil_deger_kurus=13_000_000))
    assert m.metin == "Fazla nakit ₺5.000,00 (tampon üstü): acil durum hedefine ₺20.000,00 kaldı."
    # Fazla 50.000; acil hedefe 20.000 kaldı: kalan 30.000 strateji, en eksik ayak
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=8_000_000, acil_deger_kurus=13_000_000))
    assert m.metin == ("Fazla nakit ₺50.000,00 (tampon üstü): acil durum hedefine ₺20.000,00 kaldı; kalan "
                       "₺30.000,00 için strateji portföyünde en eksik ayak: S&P 500.")
    # Acil dolu: doğrudan strateji
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=4_000_000))
    assert m.metin == ("Fazla nakit ₺10.000,00 (tampon üstü): acil durum hedefi dolu; strateji portföyünde en "
                       "eksik ayak: S&P 500.")
    # Acil hedef tanımlı değil
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=4_000_000, acil_hedef_kurus=None))
    assert "acil durum hedefi tanımlı değil" in m.metin


# --- Hata ve sınır durumları (denetçi bulguları) ------------------------------------------------------------


def test_eksik_hesapta_kismi_toplam_donmez(demo_yollari, tmp_path):
    """Fiyatı olmayan bir fon hesabı: toplam ve kova değeri None, eksik listesi dolu, ana mesaj hata."""
    yol = str(tmp_path / "eksik.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "fon_tmg", "ornek", "TMG", "STRATEJI", "fon", "2026-11-01", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-11-02", "ACILIS", [Bacak("fon_tmg", 5 * 10**8, None)], bugun=DEMO_BUGUN)
    finally:
        b.close()
    istemci = istemci_yap(demo_yollari, vt_yolu=yol)
    g = istemci.get("/api/genel-bakis").json()
    assert g["toplam"]["deger_tl"] is None and g["toplam"]["eksik"] == ["fon_tmg"]
    assert {k["kod"]: k for k in g["kovalar"]}["STRATEJI"]["deger_tl"] is None
    # Ana mesajda hesap kodu değil okunur ad (kurum + hesap türü)
    assert g["ana_mesaj"]["metin"] == "Değeri bilinmeyen hesap var (fiyat yok): Örnek (uydurma) fon hesabı."
    assert g["ana_mesaj"]["tur"] == "hata" and "fon_tmg" not in g["ana_mesaj"]["metin"]
    assert g["toplam"]["donem"]["reel"]["notu"].startswith("Değeri bilinmeyen hesap var")
    v = istemci.get("/api/varliklar").json()
    assert v["toplam_tl"] is None and v["kovalar"][0]["deger_tl"] is None
    son = istemci.get("/api/aylik-seri").json()["noktalar"][-1]
    assert son["toplam_tl"] is None and son["kovalar"]["STRATEJI"] is None and son["kovalar"]["ACIL"] == "0.00"


def test_bozuk_tufe_yoktan_ayrilir(demo_yollari, tmp_path):
    bozuk = tmp_path / "tufe.csv"
    bozuk.write_text("Date,Deger\n2026-01-01,10\n2026-01-01,11\n", encoding="utf-8")
    g = istemci_yap(demo_yollari, tufe_yolu=str(bozuk)).get("/api/genel-bakis").json()
    assert g["tufe"]["bilgi"] == api.TUFE_BOZUK
    assert g["toplam"]["donem"]["reel"]["notu"] == api.TUFE_BOZUK


def test_bozuk_veritabani_acik_mesaj(demo_yollari, tmp_path):
    bozuk = tmp_path / "bozuk.db"
    bozuk.write_bytes(b"bu bir veritabani degil" * 100)
    istemci = istemci_yap(demo_yollari, vt_yolu=str(bozuk))
    s = istemci.get("/api/saglik").json()
    assert s["veritabani"] == "okunamadi" and s["hata"] == api.BOZUK
    yanit = istemci.get("/api/genel-bakis")
    assert yanit.status_code == 503 and yanit.json()["detail"] == api.BOZUK
    assert str(tmp_path) not in yanit.text  # mesajda yol yok


def test_donem_basi_tufe_de_beklenirse_iki_not(demo_yollari):
    # 3 Kasım: dönem başı (31 Ekim) için Ekim TÜFE'si de henüz yayımlanmadı (5 Kasım)
    g = istemci_yap(demo_yollari, bugun=lambda: date(2026, 11, 3)).get("/api/genel-bakis").json()
    reel = g["toplam"]["donem"]["reel"]
    assert reel["notu"] == "Ekim TÜFE'si 5 Kasım'da; Kasım TÜFE'si 5 Aralık'ta" and reel["yuzde"] is None
    seri = istemci_yap(demo_yollari, bugun=lambda: date(2026, 11, 3)).get("/api/aylik-seri").json()
    assert seri["reel_bekleyen_notu"] == "Ekim TÜFE'si 5 Kasım'da; Kasım TÜFE'si 5 Aralık'ta"
    assert [n["tarih"] for n in seri["noktalar"] if n["reel_gecici"]] == ["2026-10-31", "2026-11-03"]
    # Reel dönem Eylül sonuna bağlanır (Ekim TÜFE'si henüz yok)
    assert g["toplam"]["reel_donem"]["bitis_tarihi"] == "2026-09-30"
    assert g["toplam"]["reel_donem"]["baslik"] == "Eylül 2026"


def test_gecmis_tarihte_fiyat_yasi_degerleme_gunune_gore(istemci):
    v = istemci.get("/api/varliklar?tarih=2026-06-30").json()
    altin = v["kovalar"][0]["ayaklar"][0]["varliklar"][0]
    assert altin["fiyat"]["yas_gun"] <= 7 and altin["fiyat"]["eski"] is False


def test_kural_metni_sabitten():
    assert api.DENGELEME_GUNU_METNI == "31.12"
    assert api.KURAL_METINLERI[1].startswith("Sapma bandı yok; dengeleme yılda bir, 31.12'de")
    # "kural 1" (en eksik ayak etiketi) ekrandaki numaralı listenin ilk maddesidir
    assert api.KURAL_METINLERI[0].startswith("Her ayın yeni parası strateji portföyünde en eksik ayağa gider")
    assert "kural 1" in api.EN_EKSIK_ETIKETI


def test_telemetri_kapali(demo_yollari):
    app = api.uygulama_olustur(api.Ayar(vt_yolu=demo_yollari.vt_yolu, arayuz_klasoru=None))
    for anahtar in ("auto_configure", "tracing", "metrics", "logs", "operation_spans"):
        assert app._telemetry[anahtar] is False, anahtar


def sqlite_hatasi(sinif, mesaj, kod=None):
    hata = sinif(mesaj)
    if kod is not None:
        hata.sqlite_errorcode = kod
    return hata


def test_kilitli_veritabani_503_kod_hatasi_gizlenmez(demo_yollari, monkeypatch):
    istemci = istemci_yap(demo_yollari)
    istemci_500 = TestClient(istemci.app, base_url=TEMEL, raise_server_exceptions=False)

    def kilitli(*_):
        raise sqlite_hatasi(sqlite3.OperationalError, "database is locked", sqlite3.SQLITE_BUSY)

    monkeypatch.setattr(durum, "durum_hesapla", kilitli)
    yanit = istemci.get("/api/genel-bakis")
    assert yanit.status_code == 503 and yanit.json()["detail"] == api.KILITLI

    def kod_hatasi(*_):
        raise sqlite_hatasi(sqlite3.OperationalError, "no such column: yok", sqlite3.SQLITE_ERROR)

    monkeypatch.setattr(durum, "durum_hesapla", kod_hatasi)
    assert istemci_500.get("/api/genel-bakis").status_code == 500  # "kilitli/bozuk" diye gizlenmez


def test_aylik_seri_iptal_edilen_ilk_islemi_saymaz(demo_yollari, tmp_path):
    yol = str(tmp_path / "iptal.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "vadesiz", "ornek", "TL", None, "vadesiz", "2026-01-01", bugun=DEMO_BUGUN)
        ilk = pk.islem_kaydet(b, "2026-01-05", "YATIRMA", [Bacak("vadesiz", 1000 * vt.KURUS_BASINA_MIKTAR * 100)],
                              karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
        pk.islem_iptal(b, ilk["islem_id"])
        pk.islem_kaydet(b, "2026-03-02", "YATIRMA", [Bacak("vadesiz", 500 * vt.KURUS_BASINA_MIKTAR * 100)],
                        karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
    finally:
        b.close()
    noktalar = istemci_yap(demo_yollari, vt_yolu=yol).get("/api/aylik-seri").json()["noktalar"]
    assert noktalar[0]["tarih"] == "2026-03-31" and noktalar[0]["toplam_tl"] == "500.00"


def test_eksik_degerle_nakit_kurali_calismaz():
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=None))
    assert m.metin.startswith("Bu ay yapacak bir şey yok")
    m = api.ana_mesaj_uret(girdi(dagitilmamis_kurus=4_000_000, acil_deger_kurus=None))
    assert "acil durum kovasının değeri bilinmiyor" in m.metin


def test_acilista_kilitli_veritabani_503(demo_yollari, monkeypatch):
    import yedek_ortak as yo

    def kilitli(_yol):
        raise sqlite_hatasi(sqlite3.OperationalError, "database is locked", sqlite3.SQLITE_LOCKED)

    monkeypatch.setattr(yo, "okuma_baglantisi", kilitli)
    istemci = istemci_yap(demo_yollari)
    assert istemci.get("/api/saglik").json()["veritabani"] == "okunamadi"
    yanit = istemci.get("/api/varliklar")
    assert yanit.status_code == 503 and yanit.json()["detail"] == api.KILITLI


# --- Parça 2a: ekranların kullandığı ek alanlar -------------------------------------------------------------


def test_acil_hedefe_kalan(istemci, demo_yollari):
    kovalar = {k["kod"]: k for k in istemci.get("/api/genel-bakis").json()["kovalar"]}
    # Demo acil kovası hedefi (150.000 TL) aşmış: kalan sıfır, eksi yazılmaz
    acil = kovalar["ACIL"]
    assert D(acil["deger_tl"]) > D(acil["hedef_tl"]) and acil["hedefe_kalan_tl"] == "0.00"
    # Hedefi olmayan kovada kalan yok
    assert kovalar["STRATEJI"]["hedefe_kalan_tl"] is None
    # Erken bir tarihte acil hedefin altında: kalan = hedef − değer
    erken = istemci_yap(demo_yollari, bugun=lambda: date(2026, 3, 15)).get("/api/genel-bakis").json()
    acil = {k["kod"]: k for k in erken["kovalar"]}["ACIL"]
    assert D(acil["hedefe_kalan_tl"]) == D(acil["hedef_tl"]) - D(acil["deger_tl"]) > 0


def test_tazelik_en_eski_tarih(istemci):
    t = istemci.get("/api/genel-bakis").json()["tazelik"]
    assert t["en_eski_tarih"] == min(s["fiyat"]["tarih"] for s in t["satirlar"])
    # Demo: altın ve kripto elle, haftalık; son elle fiyat 20.11.2026
    assert t["en_eski_tarih"] == "2026-11-20"


def test_bos_veritabani(demo_yollari, tmp_path):
    assert istemci_yap(demo_yollari).get("/api/genel-bakis").json()["bos"] is False
    yol = str(tmp_path / "bos.db")
    vt.kur(yol)
    istemci = istemci_yap(demo_yollari, vt_yolu=yol)
    g = istemci.get("/api/genel-bakis").json()
    assert g["bos"] is True and g["toplam"]["deger_tl"] == "0.00"
    assert g["tazelik"]["en_eski_tarih"] is None
    assert istemci.get("/api/varliklar").json()["kovalar"] == []
    assert istemci.get("/api/aylik-seri").json()["noktalar"] == []


def test_bos_bayragi_iptal_edilen_islemi_saymaz(demo_yollari, tmp_path):
    yol = str(tmp_path / "iptal.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "vadesiz", "ornek", "TL", None, "vadesiz", "2026-11-01", bugun=DEMO_BUGUN)
        islem = pk.islem_kaydet(b, "2026-11-02", "YATIRMA", [Bacak("vadesiz", 100 * vt.KURUS_BASINA_MIKTAR)],
                                karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
        pk.islem_iptal(b, islem["islem_id"])
    finally:
        b.close()
    istemci = istemci_yap(demo_yollari, vt_yolu=yol)
    assert istemci.get("/api/genel-bakis").json()["bos"] is True
    # Hesap var ama etkin işlem yok: Varlıklar da aynı tanımla boş der (ağaç sıfır değerli de olsa)
    v = istemci.get("/api/varliklar").json()
    assert v["bos"] is True and v["kovalar"] != []
    assert istemci_yap(demo_yollari).get("/api/varliklar").json()["bos"] is False


def test_varlik_kurum_adi_ve_deger_notu(istemci, demo_yollari, tmp_path):
    v = istemci.get("/api/varliklar").json()
    altin = v["kovalar"][0]["ayaklar"][0]["varliklar"][0]
    assert altin["deger_notu"] is None
    assert altin["hesaplar"][0]["kurum"] == "ornekbanka"
    assert altin["hesaplar"][0]["kurum_ad"] == "Örnek Katılım Bankası (demo)"
    # Fiyatı olmayan fon: değer None, görünür neden metni
    yol = str(tmp_path / "eksik.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "fon_tmg", "ornek", "TMG", "STRATEJI", "fon", "2026-11-01", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-11-02", "ACILIS", [Bacak("fon_tmg", 5 * 10**8, None)], bugun=DEMO_BUGUN)
    finally:
        b.close()
    fon = istemci_yap(demo_yollari, vt_yolu=yol).get("/api/varliklar").json()["kovalar"][0]["ayaklar"][0]
    fon = fon["varliklar"][0]
    assert fon["deger_tl"] is None and fon["fiyat"] is None
    assert fon["deger_notu"] == "Fiyat yok (26.11.2026 veya öncesi); değer bilinmiyor."


def test_yayimlanmis_tufe_yoksa_reel_seri_nedenini_soyler(demo_yollari, tmp_path):
    # TÜFE dosyası var ama bütün ayları bugünden sonra yayımlanıyor: reel nokta yok, açıklama nedeni yazar
    gelecek = tmp_path / "tufe.csv"
    gelecek.write_text("Date,Deger\n2026-11-01,100\n2026-12-01,101\n", encoding="utf-8")
    seri = istemci_yap(demo_yollari, tufe_yolu=str(gelecek)).get("/api/aylik-seri").json()
    assert seri["reel_aciklama"] == api.TUFE_YAYIMLANMAMIS
    assert seri["noktalar"] and all(n["reel_tl"] is None for n in seri["noktalar"])


# --- Tasarım turu 2: reel dönem, yatırılan para, sıra, ağırlık, logolar ----------------------------------------


def test_reel_donem_tufe_yayimlanmis_son_aya_baglanir(istemci):
    t = istemci.get("/api/genel-bakis?donem=ay").json()["toplam"]
    rd = t["reel_donem"]
    assert t["reel_donem_notu"] is None
    assert (rd["baslik"], rd["baslangic_tarihi"], rd["bitis_tarihi"]) == ("Ekim 2026", "2026-09-30", "2026-10-31")
    # İki uç da yayımlanmış: reel rakam var, nominal yanında
    assert rd["reel"]["gecici"] is False and rd["reel"]["yuzde"] is not None and rd["nominal_yuzde"] is not None
    assert D(rd["degisim_tl"]) == D(rd["net_dis_akis_tl"]) + D(rd["piyasa_etkisi_tl"])
    assert D(rd["son_deger_tl"]) - D(rd["onceki_deger_tl"]) == D(rd["degisim_tl"])
    # Uydurma TÜFE artıyor: reel getiri nominalden küçük
    assert D(rd["reel"]["yuzde"]) < D(rd["nominal_yuzde"])
    ceyrek = istemci.get("/api/genel-bakis?donem=ceyrek").json()["toplam"]["reel_donem"]
    assert ceyrek["baslik"] == "2026 4. çeyrek, Ekim sonuna kadar" and ceyrek["baslangic_tarihi"] == "2026-09-30"
    yil = istemci.get("/api/genel-bakis?donem=yil").json()["toplam"]["reel_donem"]
    assert (yil["baslik"], yil["baslangic_tarihi"]) == ("2026, Ekim sonuna kadar, açılıştan (02.01.2026) sonra",
                                                       "2026-01-02")
    assert yil["acilistan"] and yil["reel"]["yuzde"] is not None


@pytest.mark.parametrize("donem, bitis, beklenen", [
    ("ay", date(2026, 10, 31), "Ekim 2026"),
    ("ceyrek", date(2026, 9, 30), "2026 3. çeyrek"),
    ("ceyrek", date(2026, 11, 30), "2026 4. çeyrek, Kasım sonuna kadar"),
    ("yil", date(2026, 12, 31), "2026"),
    ("yil", date(2027, 1, 31), "2027, Ocak sonuna kadar"),
])
def test_reel_donem_basligi(donem, bitis, beklenen):
    assert api.reel_donem_basligi(donem, bitis) == beklenen


def test_reel_donem_tufe_yoksa_nedeni(demo_yollari, tmp_path):
    t = istemci_yap(demo_yollari, tufe_yolu=str(tmp_path / "yok.csv")).get("/api/genel-bakis").json()["toplam"]
    assert t["reel_donem"] is None and t["reel_donem_notu"] == api.TUFE_YOK
    gelecek = tmp_path / "tufe.csv"
    gelecek.write_text("Date,Deger\n2026-11-01,100\n", encoding="utf-8")
    t = istemci_yap(demo_yollari, tufe_yolu=str(gelecek)).get("/api/genel-bakis").json()["toplam"]
    assert t["reel_donem"] is None and t["reel_donem_notu"] == api.TUFE_YAYIMLANMAMIS


def test_yatirilan_para_birikimli_dis_akis(istemci, demo_yollari):
    import yedek_ortak as yo

    noktalar = istemci.get("/api/aylik-seri").json()["noktalar"]
    b = yo.okuma_baglantisi(demo_yollari.vt_yolu)
    try:
        for n in noktalar:
            # Demo: dış akış yalnızca YATIRMA (açılış ve çekme yok); vadesiz TL bacağı
            miktar = b.execute("SELECT COALESCE(SUM(bc.miktar_e8), 0) FROM islemler i JOIN islem_bacaklari bc "
                               "ON bc.islem_id = i.id WHERE i.tur = 'YATIRMA' AND i.tarih <= ?",
                               (n["tarih"],)).fetchone()[0]
            assert D(n["yatirilan_tl"]) * 100 == miktar // vt.KURUS_BASINA_MIKTAR
    finally:
        b.close()
    # Birikimli: azalmaz (çekme yok); toplam değer ile yatırılan arasındaki fark ayrıca hesaplanmaz
    degerler = [D(n["yatirilan_tl"]) for n in noktalar]
    assert degerler == sorted(degerler) and degerler[0] > 0


def test_yatirilan_para_acilis_fiyatsizsa_bilinmiyor(demo_yollari, tmp_path):
    yol = str(tmp_path / "eksik.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek (uydurma)")
        pk.hesap_ekle(b, "fon_tmg", "ornek", "TMG", "STRATEJI", "fon", "2026-10-01", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, "2026-10-02", "ACILIS", [Bacak("fon_tmg", 5 * 10**8, None)], bugun=DEMO_BUGUN)
    finally:
        b.close()
    noktalar = istemci_yap(demo_yollari, vt_yolu=yol).get("/api/aylik-seri").json()["noktalar"]
    assert noktalar and all(n["yatirilan_tl"] is None for n in noktalar)


def test_ekran_kova_sirasi_ayni_kovalar():
    assert sorted(api.EKRAN_KOVA_SIRASI) == sorted(durum.KOVA_SIRASI)
    # Komut satırı raporunun sırası değişmedi
    assert durum.KOVA_SIRASI == ["STRATEJI", "ACIL", "PLAN_DISI", "DAGITILMAMIS"]


def test_ayak_toplam_payi_ve_varlik_agirligi_toplam_icinde(istemci):
    g = istemci.get("/api/genel-bakis").json()
    strateji = {k["kod"]: k for k in g["kovalar"]}["STRATEJI"]
    paylar = [D(a["toplam_icindeki_yuzde"]) for a in g["strateji"]["ayaklar"]]
    assert abs(sum(paylar) - D(strateji["toplam_icindeki_yuzde"])) <= D("0.02")
    v = istemci.get("/api/varliklar").json()
    assert v["agirlik_aciklama"] == "Ağırlık: her satırda toplam varlık içindeki pay."
    toplam = D(v["toplam_tl"])
    for kova in v["kovalar"]:
        for ayak in kova["ayaklar"]:
            for varlik in ayak["varliklar"]:
                beklenen = (D(varlik["deger_tl"]) / toplam * 100).quantize(D("0.01"))
                assert D(varlik["agirlik_yuzde"]) == beklenen
                for h in varlik["hesaplar"]:
                    assert h["tur"] in vt.HESAP_TURLERI
    # Kova içinde tek varlık olsa da ağırlık toplam içindeki paydır (eskiden kova içi %100'dü)
    acil = v["kovalar"][1]["ayaklar"][0]
    assert acil["agirlik_yuzde"] == v["kovalar"][1]["agirlik_yuzde"] != "100.00"


def test_kurallar_degisim_yontemi(istemci):
    k = istemci.get("/api/kurallar").json()
    assert k["degisim_yontemi"] == api.YONTEM_NOTU


def test_logolar_demoda_bos(demo_yollari, tmp_path):
    klasor = tmp_path / "logolar"
    klasor.mkdir()
    (klasor / "ornekbanka.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    # Demo: klasör verilse de hiçbir logo kullanılmaz (her zaman rozet ve tür ikonu)
    demo = istemci_yap(demo_yollari, logo_klasoru=str(klasor))
    assert demo.get("/api/logolar").json() == {"dosyalar": {}}
    assert demo.get("/yerel-logolar/ornekbanka.svg").status_code == 404
    # Logo klasörü verilmediyse de boş
    assert istemci_yap(demo_yollari, demo=False).get("/api/logolar").json() == {"dosyalar": {}}


def test_logolar_yalnizca_kod_adli_svg_png(demo_yollari, tmp_path):
    klasor = tmp_path / "logolar"
    klasor.mkdir()
    for ad in ("ornekbanka.svg", "ornekbanka.png", "BTC.png", "gizli dosya.svg", ".gizli.svg", "x.exe",
               "uzun" + "a" * 70 + ".svg"):
        (klasor / ad).write_bytes(b"<svg/>")
    (klasor / "alt").mkdir()
    (klasor / "alt" / "ic.svg").write_bytes(b"<svg/>")
    istemci = istemci_yap(demo_yollari, demo=False, logo_klasoru=str(klasor))
    dosyalar = istemci.get("/api/logolar").json()["dosyalar"]
    # Aynı kodun .svg'si önce; geçersiz adlar ve alt klasörler yok; yanıtta dosya yolu yok
    assert dosyalar == {"BTC": "/yerel-logolar/BTC.png", "ornekbanka": "/yerel-logolar/ornekbanka.svg"}
    assert str(tmp_path) not in istemci.get("/api/logolar").text
    yanit = istemci.get("/yerel-logolar/ornekbanka.svg")
    assert yanit.status_code == 200 and yanit.headers["content-type"].startswith("image/svg+xml")
    # Doğrudan açılan SVG kum havuzunda: betik ve gezinme yok
    csp = yanit.headers["content-security-policy"]
    assert csp.startswith("default-src 'self'") and csp.endswith("; sandbox")
    assert istemci.get("/yerel-logolar/BTC.png").headers["content-type"] == "image/png"
    # Listede olmayan hiçbir şey sunulmaz: uymayan ad, alt klasör, .png'si gölgede kalan aynı kod, yol geçişi
    for yol in ("/yerel-logolar/x.exe", "/yerel-logolar/alt/ic.svg", "/yerel-logolar/.gizli.svg",
                "/yerel-logolar/gizli%20dosya.svg", "/yerel-logolar/ornekbanka.png",
                "/yerel-logolar/%2e%2e%2flogolar%2fBTC.png", "/yerel-logolar/..%2fBTC.png"):
        assert istemci.get(yol).status_code == 404, yol


def test_logo_klasoru_sonradan_olusursa_yeniden_baslatmadan_gorunur(demo_yollari, tmp_path):
    klasor = tmp_path / "sonra"
    istemci = istemci_yap(demo_yollari, demo=False, logo_klasoru=str(klasor))
    assert istemci.get("/api/logolar").json() == {"dosyalar": {}}
    klasor.mkdir()
    (klasor / "ornekbanka.svg").write_bytes(b"<svg/>")
    assert istemci.get("/api/logolar").json() == {"dosyalar": {"ornekbanka": "/yerel-logolar/ornekbanka.svg"}}
    assert istemci.get("/yerel-logolar/ornekbanka.svg").status_code == 200


def test_logo_sembolik_bag_sunulmaz(demo_yollari, tmp_path):
    klasor = tmp_path / "logolar"
    klasor.mkdir()
    hedef = tmp_path / "disarida.svg"
    hedef.write_bytes(b"<svg/>")
    try:
        (klasor / "bag.svg").symlink_to(hedef)
    except OSError:
        pytest.skip("Bu sistemde sembolik bağ oluşturulamıyor (Windows yetkisi)")
    istemci = istemci_yap(demo_yollari, demo=False, logo_klasoru=str(klasor))
    assert istemci.get("/api/logolar").json() == {"dosyalar": {}}
    assert istemci.get("/yerel-logolar/bag.svg").status_code == 404
