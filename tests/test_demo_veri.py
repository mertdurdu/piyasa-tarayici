"""demo_veri.py: uydurma demo verisi yalnızca verilen boş klasöre yazılır, sabit tohumla aynı sonucu verir."""

import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

import config
import dashboard_api as api
import demo_veri

BUGUN = date(2026, 11, 26)


def dosyalar(kok):
    return sorted(os.path.relpath(os.path.join(d, f), kok) for d, _, fs in os.walk(kok) for f in fs)


def test_yalnizca_verilen_klasore_yazar(tmp_path):
    hedef = tmp_path / "demo"
    hedef.mkdir()
    (tmp_path / "komsu.txt").write_text("x", encoding="utf-8")
    yollar = demo_veri.demo_olustur(str(hedef), bugun=BUGUN)
    assert dosyalar(tmp_path) == sorted(["komsu.txt", os.path.join("demo", "demo.db"),
                                         os.path.join("demo", "tufe_demo.csv")])
    assert os.path.dirname(yollar.vt_yolu) == str(hedef)
    # conftest gerçek yolu geçici bir "yok" klasörüne yönlendirdi; demo oraya da yazmaz
    assert not os.path.exists(config.VERITABANI_YOLU)


def test_bos_olmayan_klasore_yazmaz(tmp_path):
    (tmp_path / "var.db").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        demo_veri.demo_olustur(str(tmp_path), bugun=BUGUN)
    assert dosyalar(tmp_path) == ["var.db"]


def test_ayni_tohum_ayni_sonuc(tmp_path):
    ciktilar = []
    for ad in ("a", "b"):
        klasor = tmp_path / ad
        klasor.mkdir()
        y = demo_veri.demo_olustur(str(klasor), bugun=BUGUN)
        istemci = TestClient(api.uygulama_olustur(api.Ayar(
            vt_yolu=y.vt_yolu, tufe_yolu=y.tufe_yolu, tampon_kurus=y.tampon_kurus, demo=True, arayuz_klasoru=None,
            bugun=lambda: BUGUN)), base_url="http://127.0.0.1:8765")
        ciktilar.append([istemci.get(u).json() for u in ("/api/genel-bakis", "/api/aylik-seri", "/api/varliklar")])
    assert ciktilar[0] == ciktilar[1]


def test_demo_kurallara_uyar(demo_yollari):
    """Demo kayıtları komut satırının doğrulamalı fonksiyonlarıyla yazıldı; durum raporu hatasız hesaplanır."""
    import portfoy_durum as durum
    import veritabani as vt

    b = vt.baglan(demo_yollari.vt_yolu)
    try:
        d = durum.durum_hesapla(b, BUGUN.isoformat())
    finally:
        b.close()
    assert not d["genel_eksik"] and d["strateji"]["hesaplandi"]
    assert d["kovalar"]["DAGITILMAMIS"]["deger_kurus"] == demo_veri.DEMO_TAMPON_KURUS
