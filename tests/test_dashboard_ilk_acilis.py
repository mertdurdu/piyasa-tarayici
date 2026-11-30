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
    """Kısa senaryo, bütün fiyatlar var: ana mesaj vade (okunur adla); hiçbir mesajda ham hesap kodu yok. Aynı
    bankada ikinci bir dolu katılma hesabı varsa (strateji TL'sine bakiye girilmiş) kova adı ayraçta."""
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=KISA_BUGUN)
    b = vt.baglan(y.vt_yolu)
    try:
        pk.islem_kaydet(b, (KISA_BUGUN - timedelta(days=2)).isoformat(), "YATIRMA",
                        [Bacak("strateji_tl", 5_000 * 100 * vt.KURUS_BASINA_MIKTAR)], karar_kaynagi=demo_veri.KARAR,
                        bugun=KISA_BUGUN)
    finally:
        b.close()
    m = istemci_yap(y).get("/api/genel-bakis").json()["ana_mesaj"]
    bitis = KISA_BUGUN + timedelta(days=demo_veri.KISA_VADE_KALAN_GUN)
    # Aynı bankada iki dolu katılma hesabı (acil ve strateji): kova adı ayraçta
    vade = (f"Örnek Katılım Bankası B (demo) katılma hesabı (Acil durum): vade {demo_veri.KISA_VADE_KALAN_GUN} gün "
            f"sonra ({api.duz_tarih(bitis, KISA_BUGUN)}) doluyor.")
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


# ---------------------------------------------------------------------------
# 5) Açılış günü fiyatı yoksa yaklaşık açılış değeri
# ---------------------------------------------------------------------------

ACILIS = date(2026, 11, 10)


def acilis_vt(tmp_path, fiyatlar, onceki_yatirma=False, ad="acilis.db", acilis=ACILIS):
    """Uydurma veritabanı: ACILIS günü vadesiz 1.000 TL, 10 gram altın, 100 gram gümüş (maliyet bilinmiyor).

    fiyatlar: [(varlık kodu, gün, TL fiyatı)]. onceki_yatirma: açılıştan önce bir YATIRMA (dönem başında değer var).
    """
    yol = str(tmp_path / ad)
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "ornek", "Örnek Banka (uydurma)")
        pk.hesap_ekle(b, "vadesiz", "ornek", "TL", None, "vadesiz", "2026-10-01", bugun=DEMO_BUGUN)
        pk.hesap_ekle(b, "altin", "ornek", "gram_altin", "STRATEJI", "altin_hesabi", acilis.isoformat(),
                      bugun=DEMO_BUGUN)
        pk.hesap_ekle(b, "gumus", "ornek", "gram_gumus", "PLAN_DISI", "altin_hesabi", acilis.isoformat(),
                      bugun=DEMO_BUGUN)
        for varlik, gun, fiyat in fiyatlar:
            pk.fiyat_ekle(b, varlik, gun.isoformat(), fiyat * 10**8, bugun=DEMO_BUGUN)
        if onceki_yatirma:
            pk.islem_kaydet(b, "2026-10-01", "YATIRMA", [Bacak("vadesiz", 5_000 * 100 * TL_ADIM)],
                            karar_kaynagi="duzenli_birikim", bugun=DEMO_BUGUN)
        pk.islem_kaydet(b, acilis.isoformat(), "ACILIS",
                        [Bacak("vadesiz", 1_000 * 100 * TL_ADIM), Bacak("altin", 10 * 10**8, None),
                         Bacak("gumus", 100 * 10**8, None)], bugun=DEMO_BUGUN)
    finally:
        b.close()
    return yol


def istemci(demo_yollari, yol):
    return TestClient(api.uygulama_olustur(api.Ayar(vt_yolu=yol, tufe_yolu=demo_yollari.tufe_yolu, demo=True,
                                                    arayuz_klasoru=None, bugun=lambda: DEMO_BUGUN)),
                      base_url=TEMEL)


def gun(n):
    return ACILIS + timedelta(days=n)


# Bugünkü fiyatlar (değerleme için); açılış fiyatları testten teste değişir
BUGUN_FIYATLARI = [("gram_altin", DEMO_BUGUN, 4_100), ("gram_gumus", DEMO_BUGUN, 52)]


def test_sabit_yorumlu_ve_yedi_gun():
    assert config.ACILIS_YAKLASIK_FIYAT_GUN == 7


def test_yedinci_gun_fiyati_yaklasik_acilis_degeri(demo_yollari, tmp_path):
    yol = acilis_vt(tmp_path, [("gram_altin", gun(7), 4_000), ("gram_altin", gun(8), 3_000),
                               ("gram_gumus", ACILIS, 50), *BUGUN_FIYATLARI])
    d = istemci(demo_yollari, yol).get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["acilistan"] is True
    # Başlangıç: 1.000 + 10 × 4.000 (7. günün fiyatı, 8. gününki değil) + 100 × 50
    assert d["onceki_deger_tl"] == "46000.00"
    assert d["yaklasik_notu"] == f"yaklaşık: Gram altın açılış değeri {api.uzun_tarih(gun(7))} fiyatıyla"
    # Bugün: 1.000 + 41.000 + 5.200; dış akış yok
    assert (d["son_deger_tl"], d["degisim_tl"], d["piyasa_etkisi_tl"]) == ("47200.00", "1200.00", "1200.00")
    assert d["nominal_yuzde"] == "2.61" and d["nominal_notu"] is None


def test_sekizinci_gun_fiyati_hesaplanamadi(demo_yollari, tmp_path):
    yol = acilis_vt(tmp_path, [("gram_altin", gun(8), 4_000), ("gram_gumus", ACILIS, 50), *BUGUN_FIYATLARI])
    c = istemci(demo_yollari, yol)
    d = c.get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["nominal_yuzde"] is None and d["degisim_tl"] is None and d["yaklasik_notu"] is None
    assert d["nominal_notu"] == (f"{api.tarih_ekli(ACILIS, 'de', DEMO_BUGUN)} değeri bilinmeyen hesap var (Örnek Banka (uydurma) altın "
                                 "hesabı; açılış günü ya da öncesinde fiyat yok, sonraki 7 gün içinde de yok); "
                                 "değişim hesaplanamadı.")
    s = c.get("/api/aylik-seri").json()
    assert s["yatirilan_notu"].startswith("Yatırılan para hesaplanamadı: açılış değeri bilinmiyor")
    assert s["yaklasik_notu"] is None


def test_birden_cok_varlik_yaklasik(demo_yollari, tmp_path):
    yol = acilis_vt(tmp_path, [("gram_altin", gun(3), 4_000), ("gram_gumus", gun(5), 50), *BUGUN_FIYATLARI])
    c = istemci(demo_yollari, yol)
    d = c.get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["onceki_deger_tl"] == "46000.00"
    assert d["yaklasik_notu"] == (f"yaklaşık: Gram altın açılış değeri {api.uzun_tarih(gun(3))} fiyatıyla; "
                                  f"Gram gümüş açılış değeri {api.uzun_tarih(gun(5))} fiyatıyla")
    # Yatırılan para çizgisi de aynı açılış değeriyle başlar (XIRR da bunu kullanacak)
    s = c.get("/api/aylik-seri").json()
    assert s["yatirilan_notu"] is None and s["noktalar"][-1]["yatirilan_tl"] == "46000.00"
    assert s["yaklasik_notu"] == d["yaklasik_notu"]


@pytest.mark.parametrize("acilis_fiyat_gunu", [0, -3])
def test_acilis_gunu_ya_da_oncesinde_fiyat_varsa_kural_devreye_girmez(demo_yollari, tmp_path, acilis_fiyat_gunu):
    yol = acilis_vt(tmp_path, [("gram_altin", gun(acilis_fiyat_gunu), 3_900), ("gram_altin", gun(2), 4_000),
                               ("gram_gumus", ACILIS, 50), *BUGUN_FIYATLARI])
    c = istemci(demo_yollari, yol)
    d = c.get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["onceki_deger_tl"] == "45000.00"  # 1.000 + 10 × 3.900 + 100 × 50
    assert d["yaklasik_notu"] is None
    assert c.get("/api/aylik-seri").json()["yaklasik_notu"] is None


def test_donem_icindeki_acilis_dis_akisi_yaklasik(demo_yollari, tmp_path):
    """Dönem başında değer var (önceki YATIRMA): açılış dış akış olarak yaklaşık değeriyle düşülür."""
    yol = acilis_vt(tmp_path, [("gram_altin", gun(4), 4_000), ("gram_gumus", ACILIS, 50), *BUGUN_FIYATLARI],
                    onceki_yatirma=True)
    d = istemci(demo_yollari, yol).get("/api/genel-bakis?donem=ay").json()["toplam"]["donem"]
    assert d["acilistan"] is False
    assert (d["onceki_deger_tl"], d["acilis_tl"], d["yeni_para_tl"]) == ("5000.00", "46000.00", "0.00")
    assert d["yaklasik_notu"] == f"yaklaşık: Gram altın açılış değeri {api.uzun_tarih(gun(4))} fiyatıyla"
    assert d["piyasa_etkisi_tl"] == "1200.00"


def test_gunluk_degerleme_gelecege_bakmaz(demo_yollari, tmp_path):
    """Açılış günündeki Varlıklar değerlemesi: altının o gün ya da öncesine ait fiyatı yok, değer bilinmiyor
    (yaklaşık kural yalnızca açılış değeri içindir)."""
    yol = acilis_vt(tmp_path, [("gram_altin", gun(3), 4_000), ("gram_gumus", ACILIS, 50), *BUGUN_FIYATLARI])
    v = istemci(demo_yollari, yol).get(f"/api/varliklar?tarih={ACILIS.isoformat()}").json()
    assert v["toplam_tl"] is None
    altin = v["kovalar"][0]["ayaklar"][0]["varliklar"][0]
    assert altin["varlik"] == "gram_altin" and altin["deger_tl"] is None and altin["fiyat"] is None


def test_kisa_senaryo_altin_ilk_fiyati_alti_gun_sonra(tmp_path):
    """Kısa senaryo (COINC'e açılış günü fiyatı verilmiş): altının ilk fiyatı açılıştan 6 gün sonra; Değişim
    "Açılıştan bu yana" nominal rakamıyla, yaklaşık etiketiyle ve reel notuyla görünür."""
    ilk = KISA_BUGUN - timedelta(days=demo_veri.KISA_ACILIS_GUN_ONCE)
    y = kisa_olustur(tmp_path / "k", coinc_fiyat_gunu=ilk)
    t = istemci_yap(y).get("/api/genel-bakis").json()["toplam"]
    d = t["donem"]
    assert d["baslik"] == f"Açılıştan bu yana ({ilk:%d.%m.%Y} sonrası)"
    assert d["nominal_yuzde"] is not None and d["degisim_tl"] is not None
    ilk_fiyat = ilk + timedelta(days=demo_veri.KISA_ALTIN_ILK_FIYAT_GUN)
    assert d["yaklasik_notu"] == f"yaklaşık: Gram altın açılış değeri {api.uzun_tarih(ilk_fiyat)} fiyatıyla"
    assert d["reel"] == {"yuzde": None, "gecici": True, "notu": "Kasım TÜFE'si 5 Aralık'ta"}
    assert t["reel_donem"] is None and t["reel_donem_notu"].startswith("Reel değişim henüz yok")


def test_kisa_senaryo_kucuk_fiyatli_coin(tmp_path):
    y = kisa_olustur(tmp_path / "k")
    v = istemci_yap(y).get("/api/varliklar").json()
    coin = next(va for k in v["kovalar"] for a in k["ayaklar"] for va in a["varliklar"]
                if va["varlik"] == demo_veri.KISA_KUCUK_FIYATLI)
    assert 0 < float(coin["fiyat"]["fiyat"]) < 1


def test_neden_metni_pencere_acikken_fiyat_girilirse_hesaplanir_der(demo_yollari, tmp_path):
    """Açılış 3 gün önce, altının hiç fiyatı yok: "7 gün içinde de yok" denmez; ne zamana kadar girilebileceği
    yazar. (Bugünkü fiyat girilmiş olsaydı pencerenin içinde kalır ve açılış değeri olarak kullanılırdı.)"""
    acilis = DEMO_BUGUN - timedelta(days=3)
    yol = acilis_vt(tmp_path, [("gram_gumus", acilis, 50)], acilis=acilis)
    s = istemci(demo_yollari, yol).get("/api/aylik-seri").json()
    son = acilis + timedelta(days=7)
    assert s["yatirilan_notu"] == ("Yatırılan para hesaplanamadı: açılış değeri bilinmiyor (açılış günü ya da öncesinde "
                                   f"fiyat yok; açılıştan sonraki 7 gün içinde (en geç {api.duz_tarih(son, DEMO_BUGUN)}) fiyat girilirse "
                                   f"yaklaşık hesaplanır): Gram altın ({api.duz_tarih(acilis, DEMO_BUGUN)}).")


def test_neden_metni_uc_durum():
    bugun = date(2026, 11, 26)
    acik = api.acilis_fiyatsiz_nedeni(["2026-11-23"], bugun, bugun)
    assert acik.endswith("(en geç 30 Kasım) fiyat girilirse yaklaşık hesaplanır")
    assert api.acilis_fiyatsiz_nedeni(["2026-11-10"], bugun, bugun) == (
        "açılış günü ya da öncesinde fiyat yok, sonraki 7 gün içinde de yok")
    assert api.acilis_fiyatsiz_nedeni(["2026-10-28"], date(2026, 10, 31), bugun) == (
        "açılış günü ya da öncesinde fiyat yok, dönem sonuna (31 Ekim) kadar da yok")


def test_yaklasik_fiyat_donem_sonunu_asmaz(tmp_path):
    """Bir dönemin başlangıç (açılış) değeri, dönem sonundan sonraki fiyatla bulunmaz."""
    yol = acilis_vt(tmp_path, [("gram_altin", gun(4), 4_000), ("gram_gumus", ACILIS, 50)])
    b = vt.baglan(yol)
    try:
        kisa = api.acilis_gunu_degeri(b, ACILIS, gun(3))
        uzun = api.acilis_gunu_degeri(b, ACILIS, gun(4))
        akis_kisa = api.dis_akis_ayrintisi(b, gun(-1).isoformat(), gun(3).isoformat())
        akis_uzun = api.dis_akis_ayrintisi(b, gun(-1).isoformat(), gun(4).isoformat())
    finally:
        b.close()
    assert (kisa.deger, kisa.eksik) == (None, ["altin"])
    assert uzun.deger == 4_600_000 and uzun.yaklasik == [("Gram altın", gun(4).isoformat())]
    # Dış akıştaki açılış değeri de aynı sınırla
    assert akis_kisa.acilis is None and akis_uzun.acilis == 4_600_000
