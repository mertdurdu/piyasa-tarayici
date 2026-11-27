"""Dashboard API içeriği ve ana mesaj kuralları (uydurma demo veritabanı, sabit "bugün").

Ana mesaj önceliği: değeri bilinmeyen hesap > eski fiyat > vade > tampon üstü nakit > yedek > Aralık > "yapacak
bir şey yok". Tampon kuralı (D2): mesaj yalnızca dağıtılmamış nakit tamponu aştığında; para sırası tampon →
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
                              "aciklama": None, "digerleri": []}
    assert g["toplam"]["etiket"] == "Bugünkü fiyatla değer (vergi ve masraf öncesi)"
    kovalar = {k["kod"]: k for k in g["kovalar"]}
    assert list(kovalar) == ["STRATEJI", "ACIL", "PLAN_DISI", "DAGITILMAMIS"]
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
    # Kasım TÜFE'si yayımlanmadı: reel geçici, Ekim TÜFE'siyle (iki uç da Ekim) reel = nominal
    assert donem["reel"]["gecici"] is True
    assert donem["reel"]["notu"] == "geçici: Kasım TÜFE'si 05.12'de"
    assert donem["reel"]["yuzde"] == donem["nominal_yuzde"]
    yil = istemci.get("/api/genel-bakis?donem=yil").json()["toplam"]["donem"]
    assert yil["baslangic_tarihi"] == "2025-12-31" and yil["nominal_yuzde"] is None  # yıl başında değer yok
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
    assert kasim["reel_gecici"] is True
    assert all(not n["reel_gecici"] for n in noktalar[:-1])
    for n in noktalar:
        assert sum(D(v) for v in n["kovalar"].values()) == D(n["toplam_tl"])
        assert D(n["reel_tl"]) >= D(n["toplam_tl"])  # uydurma TÜFE artıyor: eski TL bugün daha değerli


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

    kaynak = inspect.getsource(api.dis_akis_kurus)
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
    assert aralik.tur == "bilgi" and aralik.metin == "Dengeleme ayı: yıllık dengeleme 31.12.2026'de, 21 gün kaldı."


def test_mesaj_oncelik_sirasi():
    m = api.ana_mesaj_uret(girdi(
        bugun=date(2026, 12, 10), eksik_hesaplar=["kripto"], eski_fiyatlar=[("gram_altin", "2026-10-01")],
        vadeler=[("katilma", "2026-12-20", 10)], dagitilmamis_kurus=4_000_000, yedek_uyarisi="Son yedek eski.",
    ))
    assert m.tur == "hata" and m.metin.startswith("Değeri bilinmeyen hesap var")
    sira = [m.metin, *m.digerleri]
    beklenen_baslar = ["Değeri bilinmeyen", "35 günden eski fiyat: gram_altin (01.10.2026)", "katilma: vade 10 gün",
                       "Fazla nakit", "Son yedek eski.", "Dengeleme ayı"]
    assert len(sira) == len(beklenen_baslar)
    for metin, bas in zip(sira, beklenen_baslar):
        assert metin.startswith(bas), (metin, bas)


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
    assert g["ana_mesaj"]["tur"] == "hata" and "fon_tmg" in g["ana_mesaj"]["metin"]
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
    notu = g["toplam"]["donem"]["reel"]["notu"]
    assert notu == "geçici: Ekim TÜFE'si 05.11'de; geçici: Kasım TÜFE'si 05.12'de"


def test_gecmis_tarihte_fiyat_yasi_degerleme_gunune_gore(istemci):
    v = istemci.get("/api/varliklar?tarih=2026-06-30").json()
    altin = v["kovalar"][0]["ayaklar"][0]["varliklar"][0]
    assert altin["fiyat"]["yas_gun"] <= 7 and altin["fiyat"]["eski"] is False


def test_kural_metni_sabitten():
    assert api.DENGELEME_GUNU_METNI == "31.12"
    assert api.KURAL_METINLERI[0].startswith("Sapma bandı yok; dengeleme yılda bir, 31.12'de")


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
