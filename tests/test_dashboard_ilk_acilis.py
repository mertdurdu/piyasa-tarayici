"""Parça 2b ilk gerçek açılış düzeltmeleri (uydurma veriyle; gerçek veritabanına dokunulmaz, conftest denetler).

- Ana mesajda hesap kodu yerine okunur ad: kurum adı + hesap türünün Türkçe adı.
- Yedek uyarısı: gün eşiği yok; yalnızca hiç yedek yoksa ya da son yedekten sonra veritabanı değiştiyse (os.stat).
  Salt okuma bağlantısı veritabanının değişme zamanını değiştirmez. portfoy_durum.py'nin 7 gün kuralı değişmez.
- Açılış günü ya da öncesinde fiyat yoksa açılış değeri, açılıştan sonraki en fazla
  config.ACILIS_YAKLASIK_FIYAT_GUN gün içindeki ilk fiyatla ("yaklaşık" etiketiyle). Günlük değerleme geleceğe
  bakmaz.
"""

import os
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import config
import dashboard_api as api
import demo_veri
import portfoy_durum as durum
import portfoy_kayit as pk
import veritabani as vt
from conftest import DEMO_BUGUN
from portfoy_kayit import Bacak
from test_dashboard_kisa import KISA_BUGUN, istemci_yap, kisa_olustur

TEMEL = "http://127.0.0.1:8765"
TL_ADIM = vt.KURUS_BASINA_MIKTAR


# ---------------------------------------------------------------------------
# 3) Ana mesajda okunur hesap adı
# ---------------------------------------------------------------------------


def _hesap(kod, kurum, varlik, kova=None, miktar=1, varlik_tur=None):
    return {"kod": kod, "kurum": kurum, "varlik": varlik, "varlik_tur": varlik_tur or ("tl" if varlik == "TL" else "x"),
            "kova": kova or durum.DAGITILMAMIS, "miktar_e8": miktar}


KURUMLAR = {"kt": {"ad": "Örnek Banka"}, "zb": {"ad": "Uydurma Bankası"}, "borsa": {"ad": "Örnek Borsa"}}
VARLIKLAR = {"TL": {"ad": "Türk lirası"}, "gram_altin": {"ad": "Gram altın"}, "gram_gumus": {"ad": "Gram gümüş"},
             "COINA": {"ad": "Coin A"}, "COINB": {"ad": "Coin B"}}


def test_okunur_ad_kurum_ve_hesap_turu():
    hesaplar = [_hesap("kt_katilma", "kt", "TL", "ACIL"), _hesap("kt_altin", "kt", "gram_altin", "STRATEJI"),
                _hesap("zb_gumus", "zb", "gram_gumus", "PLAN_DISI"), _hesap("zb_vadesiz", "zb", "TL"),
                _hesap("borsa_a", "borsa", "COINA", "PLAN_DISI")]
    turler = {"kt_katilma": "katilma", "kt_altin": "altin_hesabi", "zb_gumus": "altin_hesabi",
              "zb_vadesiz": "vadesiz", "borsa_a": "kripto"}
    adlar = api.okunur_hesap_adlari(hesaplar, KURUMLAR, VARLIKLAR, turler)
    assert adlar == {"kt_katilma": "Örnek Banka katılma hesabı", "kt_altin": "Örnek Banka altın hesabı",
                     "zb_gumus": "Uydurma Bankası gümüş hesabı", "zb_vadesiz": "Uydurma Bankası vadesiz hesap",
                     "borsa_a": "Örnek Borsa kripto hesabı"}


def test_okunur_ad_ayni_adda_ayirt_edilir():
    hesaplar = [_hesap("kt_acil", "kt", "TL", "ACIL"), _hesap("kt_strateji", "kt", "TL", "STRATEJI"),
                _hesap("borsa_a", "borsa", "COINA", "PLAN_DISI"), _hesap("borsa_b", "borsa", "COINB", "PLAN_DISI"),
                _hesap("kt_acil_2", "kt", "TL", "ACIL"),
                # Bakiyesi sıfır hesap başka adı uzatmaz
                _hesap("zb_bos", "zb", "TL", "ACIL", miktar=0), _hesap("zb_dolu", "zb", "TL", "ACIL")]
    turler = {h["kod"]: ("kripto" if h["kurum"] == "borsa" else "katilma") for h in hesaplar}
    adlar = api.okunur_hesap_adlari(hesaplar, KURUMLAR, VARLIKLAR, turler)
    # TL hesabında kova adı; aynı kovada iki dolu hesap varsa son çare hesap kodu
    assert adlar["kt_strateji"] == "Örnek Banka katılma hesabı (Strateji portföyü)"
    assert adlar["kt_acil"] == "Örnek Banka katılma hesabı (Acil durum, kt_acil)"
    assert adlar["kt_acil_2"] == "Örnek Banka katılma hesabı (Acil durum, kt_acil_2)"
    # TL dışında varlık adı
    assert adlar["borsa_a"] == "Örnek Borsa kripto hesabı (Coin A)"
    assert adlar["borsa_b"] == "Örnek Borsa kripto hesabı (Coin B)"
    assert adlar["zb_dolu"] == "Uydurma Bankası katılma hesabı"


def test_ana_mesajda_hesap_kodu_yok(tmp_path):
    """Kısa senaryo, bütün fiyatlar var: ana mesaj vade (okunur adla); hiçbir mesajda ham hesap kodu yok."""
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=KISA_BUGUN)
    m = istemci_yap(y).get("/api/genel-bakis").json()["ana_mesaj"]
    bitis = KISA_BUGUN + timedelta(days=demo_veri.KISA_VADE_KALAN_GUN)
    # Aynı bankada iki dolu katılma hesabı (acil ve strateji): kova adı ayraçta
    vade = (f"Örnek Katılım Bankası B (demo) katılma hesabı (Acil durum): vade {demo_veri.KISA_VADE_KALAN_GUN} gün "
            f"sonra ({bitis:%d.%m.%Y}) doluyor.")
    hepsi = [m["metin"], *m["digerleri"]]
    assert vade in hepsi
    assert any(t.startswith("35 günden eski fiyat: Gram gümüş (") for t in hepsi)
    for kod, *_ in demo_veri.KISA_HESAPLAR:
        assert not any(kod in t for t in hepsi), kod
