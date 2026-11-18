"""conftest.py yönlendirmesinin çalıştığını denetler: testler gerçek veritabanına ve yedek klasörlerine yazamaz.

Sonuçlar önce bir değişkene alınır: assert ifadesinde yol bulunursa pytest düşen testte yolu
(yerelde kişisel yol olabilir) ekrana yazardı.
"""

import os

import config
import conftest
import islem_ekle
import portfoy_durum
import yedek_al
import yedek_geri_yukle
import yedek_ortak as yo


def _icinde(yol, klasor):
    """yol, klasor'ün içinde mi. realpath: Windows runner'larında TEMP kısa adla (RUNNER~1) gelir,
    Path.resolve() ise uzun adı verir; iki taraf da aynı biçime getirilir."""
    yol, klasor = (os.path.normcase(os.path.realpath(x)) for x in (yol, klasor))
    try:
        return os.path.commonpath([yol, klasor]) == klasor
    except ValueError:  # Windows'ta farklı sürücüler
        return False


def test_config_yollari_gecici_klasorde():
    vt_gecici = _icinde(config.VERITABANI_YOLU, conftest.OTURUM_KLASORU)
    yedek_gecici = bool(config.YEDEK_KLASORLERI) and all(
        _icinde(k, conftest.OTURUM_KLASORU) for k in config.YEDEK_KLASORLERI)
    assert vt_gecici, "config.VERITABANI_YOLU geçici klasörde değil"
    assert yedek_gecici, "config.YEDEK_KLASORLERI geçici klasörde değil"


def test_modul_kopyalari_gecici_klasorde():
    for modul in (islem_ekle, portfoy_durum, yedek_al, yedek_geri_yukle):
        gecici = _icinde(modul.VERITABANI_YOLU, conftest.OTURUM_KLASORU)
        assert gecici, f"{modul.__name__}.VERITABANI_YOLU geçici klasörde değil"
    for modul in (portfoy_durum, yedek_al):
        gecici = all(_icinde(k, conftest.OTURUM_KLASORU) for k in modul.YEDEK_KLASORLERI)
        assert gecici, f"{modul.__name__}.YEDEK_KLASORLERI geçici klasörde değil"


def test_onedrive_degiskenleri_sahte_klasoru_gosterir():
    for ad in conftest.ONEDRIVE_DEGISKENLERI:
        sahte = os.environ.get(ad) == conftest.SAHTE_ONEDRIVE
        assert sahte, f"{ad} sahte klasörü göstermiyor"
    klasorler = yo.onedrive_klasorleri()
    gecici = bool(klasorler) and all(_icinde(k, conftest.OTURUM_KLASORU) for k in klasorler)
    assert gecici, "onedrive_klasorleri() geçici klasör dışında bir yol verdi"


def test_gercek_yollar_gecici_klasorde_degil():
    """Koruma listesi gerçekten gerçek yolları gösteriyor (yönlendirilmiş yolları değil)."""
    vt_gecici = _icinde(conftest.GERCEK_VT, conftest.OTURUM_KLASORU)
    yedek_gecici = any(_icinde(k, conftest.OTURUM_KLASORU) for k in conftest.GERCEK_YEDEK_KLASORLERI)
    assert not vt_gecici, "koruma listesindeki veritabanı yolu geçici klasörü gösteriyor"
    assert not yedek_gecici, "koruma listesindeki bir yedek klasörü geçici klasörü gösteriyor"
