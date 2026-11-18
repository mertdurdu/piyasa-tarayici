"""Testlerin ortak ayarları.

1) Gerçek veritabanı ve gerçek yedek klasörleri bu dosya yüklenirken kaydedilir. Sonra config'deki yollar
   ve OneDrive ortam değişkenleri geçici bir klasöre yönlendirilir. Test modülleri bu dosyadan sonra içe
   aktarıldığı için `from config import VERITABANI_YOLU` yapan modüller de geçici yolu alır.
2) Oturum sonunda gerçek dosyaların değişip değişmediğine bakılır (yalnızca os.stat ve listdir; dosya açılmaz).
3) Hypothesis profilleri (HYPOTHESIS_PROFILE ortam değişkeni; yoksa "yerel").

Yerelde config.py içe aktarılırken config_yerel.py çalışır (veritabani_dogrulama.py'de olduğu gibi);
hiçbir değer yazdırılmaz. CI'da config_yerel.py yoktur.
"""

import os
import shutil
import tempfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

KOK = Path(__file__).resolve().parent.parent
ONEDRIVE_DEGISKENLERI = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
SQLITE_EKLERI = ("", "-wal", "-shm", "-journal")

# 1) Gerçek yollar: yönlendirmeden ÖNCE okunur
_gercek_onedrive = {ad: os.environ.get(ad) for ad in ONEDRIVE_DEGISKENLERI}
import config  # noqa: E402  (sıra önemli: önce gerçek değerler okunur)


def _mutlak(yol):
    return os.path.normpath(yol if os.path.isabs(yol) else os.path.join(KOK, yol))


GERCEK_VT = _mutlak(config.VERITABANI_YOLU)
GERCEK_YEDEK_KLASORLERI = sorted(
    {_mutlak(str(k)) for k in config.YEDEK_KLASORLERI}
    | {os.path.join(d, "PiyasaTarayiciYedek") for d in _gercek_onedrive.values() if d}
    | {_mutlak("yedekler"), _mutlak("veritabani"), os.path.dirname(GERCEK_VT)}
)

# Yönlendirme
OTURUM_KLASORU = tempfile.mkdtemp(prefix="pt_test_")
SAHTE_ONEDRIVE = os.path.join(OTURUM_KLASORU, "SahteOneDrive")
os.makedirs(SAHTE_ONEDRIVE)
for _ad in ONEDRIVE_DEGISKENLERI:
    os.environ[_ad] = SAHTE_ONEDRIVE
config.VERITABANI_YOLU = os.path.join(OTURUM_KLASORU, "yok", "portfoy.db")
config.YEDEK_KLASORLERI = [os.path.join(OTURUM_KLASORU, "yedek")]


def gercek_durum():
    """Gerçek veritabanının (ve yan dosyalarının) boyut ve değişme zamanı; gerçek yedek klasörlerindeki ve
    veritabanı klasöründeki dosyaların adı, boyutu ve değişme zamanı. Dosyalar açılmaz."""
    vt = {}
    for ek in SQLITE_EKLERI:
        try:
            bilgi = os.stat(GERCEK_VT + ek)
            vt[ek] = (bilgi.st_size, bilgi.st_mtime_ns)
        except OSError:
            vt[ek] = None
    klasorler = {}
    for klasor in GERCEK_YEDEK_KLASORLERI:
        try:
            # Dosyada ad, boyut ve değişme zamanı (aynı adla üzerine yazma da görülür); alt klasörde yalnızca ad
            with os.scandir(klasor) as girdiler:
                klasorler[klasor] = sorted(
                    (g.name, g.stat().st_size, g.stat().st_mtime_ns) if g.is_file() else (g.name, None, None)
                    for g in girdiler
                )
        except OSError:
            klasorler[klasor] = None
    return vt, klasorler


_ONCE = gercek_durum()


@pytest.fixture(scope="session", autouse=True)
def gercek_dosyalar_degismedi():
    yield
    # Mesajda yol yok: yerelde kişisel yol, CI'da gereksiz bilgi olurdu
    if gercek_durum() != _ONCE:
        pytest.fail("Gerçek veritabanı ya da gerçek yedek klasörü testler sırasında değişti.", pytrace=False)


def pytest_unconfigure(config):
    shutil.rmtree(OTURUM_KLASORU, ignore_errors=True)


# 3) Hypothesis profilleri
settings.register_profile(
    "ci",
    max_examples=100,
    deadline=None,
    derandomize=True,
    database=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile("yerel", max_examples=100, deadline=None, print_blob=True)
settings.register_profile("derin", max_examples=2000, deadline=None, print_blob=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "yerel"))
