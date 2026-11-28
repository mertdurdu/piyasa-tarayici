"""Dashboard Parça 2b: kısa geçmişli demo senaryosu ("kisa") ve ilk gerçek açılışa hazırlık.

Senaryo ilk gerçek açılışın DURUMUNU taklit eder (rakamlar uydurma): açılış 15 gün önce tek ACILIS işlemiyle,
ardından bir YATIRMA ve birkaç ALIS; ay sonu noktası en fazla bir. Bütün veritabanları geçici klasörde üretilir;
gerçek yollara dokunulmaz (conftest denetler).
"""

import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

import config
import dashboard_api as api
import demo_veri
import portfoy_durum as durum
import portfoy_kayit as pk
import veritabani as vt
from conftest import DEMO_BUGUN

TEMEL = "http://127.0.0.1:8765"
# Ay sonu noktası yok (açılış 14.11, ilk ay sonu 30.11 henüz gelmedi)
KISA_BUGUN = date(2026, 11, 29)
# Bir ay sonu noktası var (30.11) ve Kasım TÜFE'si yayımlandı (05.12)
KISA_BUGUN_2 = date(2026, 12, 7)


def D(metin):
    return Decimal(metin)


def kisa_olustur(klasor, bugun=KISA_BUGUN, coinc_fiyat_gunu=None, tampon=True):
    """Kısa senaryo; coinc_fiyat_gunu verilirse fiyatı eksik varlığa (COINC) o tarihli elle fiyat eklenir."""
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = demo_veri.demo_olustur(str(klasor), bugun=bugun, senaryo="kisa", tampon=tampon)
    if coinc_fiyat_gunu is not None:
        b = vt.baglan(yollar.vt_yolu)
        try:
            pk.fiyat_ekle(b, demo_veri.KISA_FIYATSIZ, coinc_fiyat_gunu.isoformat(), 2 * 10**8, bugun=bugun)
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
    """Senaryonun kendisi: COINC'in fiyatı yok (toplam bilinmiyor)."""
    return kisa_olustur(tmp_path_factory.mktemp("kisa"))


@pytest.fixture(scope="module")
def kisa_fiyatli(tmp_path_factory):
    """Aynı senaryo, COINC'e açılış günü tarihli fiyat eklenmiş (bütün değerler biliniyor)."""
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    return kisa_olustur(tmp_path_factory.mktemp("kisa_fiyatli"), coinc_fiyat_gunu=ilk)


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
    assert yollar.senaryo == "kisa" and yollar.tampon_kurus == demo_veri.KISA_TAMPON_KURUS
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
    """Senaryonun istenen parçaları: tek ACILIS (maliyet bilinmiyor), bir YATIRMA, birkaç ALIS; hesap yapısı."""
    b = vt.baglan(kisa.vt_yolu)
    try:
        turler = [r[0] for r in b.execute("SELECT tur FROM islemler ORDER BY tarih, id")]
    finally:
        b.close()
    assert turler.count("ACILIS") == 1 and turler[0] == "ACILIS"
    assert turler.count("YATIRMA") == 1 and turler.count("ALIS") >= 2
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
    # Açılış bakiyelerinin maliyeti bilinmiyor; sonradan alınan kısmın maliyeti biliniyor
    assert hesaplar["coin_a"]["maliyet"]["bilinen_kurus"] == 0 and hesaplar["coin_a"]["maliyet"]["bilinmeyen_miktar_e8"]
    tmg = hesaplar["fon_tmg"]["maliyet"]
    assert tmg["bilinen_kurus"] == 1_200_000 and tmg["bilinmeyen_miktar_e8"] == 3150 * vt.OLCEK
    # Plan dışı: gümüş ve üç coin; strateji: P10'un dört ayağı
    plan_disi = sorted(h["varlik"] for h in d["hesaplar"] if h["kova"] == "PLAN_DISI")
    assert plan_disi == ["COINA", "COINB", "COINC", "gram_gumus"]
    assert d["strateji"]["kod"] == "P10"
    assert d["strateji"]["hesaplandi"]
    assert {a["ayak"] for a in d["strateji"]["ayaklar"]} == {"gram_altin", "sp500", "bist100", "tl_mevduat"}
    # Fiyatı eksik varlık: değer bilinmiyor, kalan toplam yine kuruşu kuruşuna hesaplanıyor
    assert d["genel_eksik"] == ["coin_c"]
