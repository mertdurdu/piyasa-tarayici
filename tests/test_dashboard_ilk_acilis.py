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


# ---------------------------------------------------------------------------
# 4) Yedek: değişiklik varsa uyarı, gün eşiği yok
# ---------------------------------------------------------------------------


def _zaman(*parca):
    return datetime(*parca).timestamp()


def _yedek(klasor, ad="portfoy_20261120_120000.ptyedek"):
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / ad).write_bytes(b"")
    return klasor


@pytest.fixture
def sahte_vt(tmp_path):
    """Yalnızca os.stat'ı denenen sahte dosya (SQLite değil; içerik okunmaz)."""
    yol = tmp_path / "x.db"
    yol.write_bytes(b"sahte")
    os.utime(yol, (_zaman(2026, 11, 20, 11, 0),) * 2)
    return yol


def test_hic_yedek_yoksa_uyari(sahte_vt, tmp_path):
    yedek, uyari = api.yedek_bilgisi(str(sahte_vt), [str(tmp_path / "bos")])
    assert yedek.uyari is True and yedek.zaman is None and yedek.degisiklik_var is None
    assert uyari == "Hiç şifreli yedek yok; 'python yedek_al.py' ile yedek alın."


def test_son_yedekten_sonra_degisiklik_yoksa_sakin_satir_gun_esigi_yok(sahte_vt, tmp_path):
    """Yedek 9 gün önce (eski 7 gün kuralı uyarırdı) ama sonrasında değişiklik yok: uyarı yok, dosya adı yazılmaz."""
    klasor = _yedek(tmp_path / "yedek")
    yedek, uyari = api.yedek_bilgisi(str(sahte_vt), [str(klasor)])
    assert uyari is None
    assert yedek.metin == "Son yedek 20.11.2026 12:00, sonrasında değişiklik yok."
    assert (yedek.uyari, yedek.degisiklik_var, yedek.zaman) == (False, False, "2026-11-20T12:00:00")
    assert "ptyedek" not in yedek.metin and "portfoy_" not in yedek.metin


@pytest.mark.parametrize("saniye, degisti", [(0, False), (api.YEDEK_SONRASI_PAY_SN, False),
                                             (api.YEDEK_SONRASI_PAY_SN + 1, True), (3600, True)])
def test_degisme_zamani_yedekten_sonraysa_uyari(sahte_vt, tmp_path, saniye, degisti):
    klasor = _yedek(tmp_path / "yedek")
    os.utime(sahte_vt, (_zaman(2026, 11, 20, 12, 0) + saniye,) * 2)
    yedek, uyari = api.yedek_bilgisi(str(sahte_vt), [str(klasor)])
    assert yedek.degisiklik_var is degisti and yedek.uyari is degisti
    if degisti:
        assert uyari == "Son yedekten sonra veritabanında değişiklik var; 'python yedek_al.py' ile yedek alın."
        assert yedek.metin.startswith("Son yedek 20.11.2026 12:00; sonrasında veritabanında değişiklik var.")
    else:
        assert uyari is None


@pytest.mark.parametrize("icerik, degisti", [(b"", False), (b"wal", True)])
def test_wal_yalnizca_bos_degilse_sayilir(sahte_vt, tmp_path, icerik, degisti):
    """Okuma bağlantısı açıkken SQLite -wal'ı boş oluşturur: boş -wal değişiklik değildir."""
    klasor = _yedek(tmp_path / "yedek")
    wal = tmp_path / "x.db-wal"
    wal.write_bytes(icerik)
    os.utime(wal, (_zaman(2026, 11, 21, 9, 0),) * 2)
    shm = tmp_path / "x.db-shm"
    shm.write_bytes(b"shm")
    os.utime(shm, (_zaman(2026, 11, 22, 9, 0),) * 2)  # -shm okumada da değişir; hiç sayılmaz
    yedek, _ = api.yedek_bilgisi(str(sahte_vt), [str(klasor)])
    assert yedek.degisiklik_var is degisti


def test_en_yeni_yedek_birden_cok_klasorden(sahte_vt, tmp_path):
    a = _yedek(tmp_path / "a", "portfoy_20261101_080000.ptyedek")
    b = _yedek(tmp_path / "b", "portfoy_20261120_120000.ptyedek")
    yedek, _ = api.yedek_bilgisi(str(sahte_vt), [str(a), str(b), str(tmp_path / "takili_degil")])
    assert yedek.zaman == "2026-11-20T12:00:00" and yedek.degisiklik_var is False


def test_api_yedek_satiri_ve_salt_okuma_degisme_zamanini_degistirmez(tmp_path):
    """Gerçek (uydurma) SQLite veritabanı: API istekleri dosyanın değişme zamanını değiştirmez, -wal boş kalır;
    bu yüzden dashboard'u açmak "değişiklik var" uyarısı üretmez."""
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=KISA_BUGUN)
    os.utime(y.vt_yolu, (_zaman(2026, 11, 20, 11, 0),) * 2)
    once = os.stat(y.vt_yolu).st_mtime_ns
    klasor = _yedek(tmp_path / "yedek")
    istemci = istemci_yap(y, demo=False, yedek_klasorleri=(str(klasor),))
    for _ in range(2):
        for uc in ("/api/saglik", "/api/genel-bakis", "/api/genel-bakis?donem=yil", "/api/aylik-seri",
                   "/api/varliklar"):
            assert istemci.get(uc).status_code == 200
        g = istemci.get("/api/genel-bakis").json()
        assert g["son_yedek"] == {"metin": "Son yedek 20.11.2026 12:00, sonrasında değişiklik yok.", "uyari": False,
                                  "zaman": "2026-11-20T12:00:00", "degisiklik_var": False}
    assert os.stat(y.vt_yolu).st_mtime_ns == once
    wal = f"{y.vt_yolu}-wal"
    assert not os.path.exists(wal) or os.path.getsize(wal) == 0
    # Yedek uyarısı yoksa ana mesaj ve diğer mesajlarda yedek geçmez
    m = g["ana_mesaj"]
    assert not any("yedek" in t for t in [m["metin"], *m["digerleri"]])


def test_api_degisiklik_varsa_uyari_yalnizca_veri_durumunda(tmp_path):
    """Kayıt yedekten sonra: Veri durumu uyarır; ana mesaj daha öncelikli (vade) olduğu için yedek orada yok ve
    diğer mesajlar listesine de girmez (tekrar yok)."""
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=KISA_BUGUN)
    klasor = _yedek(tmp_path / "yedek")
    os.utime(y.vt_yolu, (_zaman(2026, 11, 25, 9, 0),) * 2)
    g = istemci_yap(y, demo=False, yedek_klasorleri=(str(klasor),)).get("/api/genel-bakis").json()
    assert g["son_yedek"]["uyari"] is True and g["son_yedek"]["degisiklik_var"] is True
    m = g["ana_mesaj"]
    assert "vade" in m["metin"] or "eski fiyat" in m["metin"]
    assert not any("yedek" in t for t in [m["metin"], *m["digerleri"]])


def test_api_demo_yedek_denetimi_yok(tmp_path):
    y = kisa_olustur(tmp_path / "k")
    s = istemci_yap(y).get("/api/genel-bakis").json()["son_yedek"]
    assert s == {"metin": "Demo: yedek denetimi yapılmıyor.", "uyari": False, "zaman": None, "degisiklik_var": None}


def test_komut_satiri_yedek_uyarisi_degismedi(tmp_path):
    """portfoy_durum.py'nin kendi kuralı (7 gün) aynen: 9 günlük yedek uyarı verir."""
    klasor = _yedek(tmp_path / "yedek")
    metin, uyari = durum.yedek_durumu([str(klasor)], datetime(2026, 11, 29, 12, 0))
    assert uyari is True and "7 günden eski" in metin and config.YEDEK_UYARI_GUN == 7
    metin, uyari = durum.yedek_durumu([str(klasor)], datetime(2026, 11, 26, 12, 0))
    assert uyari is False
