"""Dashboard güvenlik kuralları: salt okuma, yalnızca GET, Host denetimi, 127.0.0.1, /docs yok, CSP, CORS.

Uydurma demo veritabanıyla (tests/conftest.py demo_yollari) ve geçici klasörlerle çalışır.
"""

import hashlib
import os
import socket
import sqlite3

import pytest
from fastapi.testclient import TestClient

import baslat
import config
import dashboard_api as api
from conftest import DEMO_BUGUN

TEMEL = "http://127.0.0.1:8765"
UCLAR = ["/api/saglik", "/api/genel-bakis", "/api/aylik-seri", "/api/varliklar", "/api/kurallar"]
YASAK_YONTEMLER = ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"]


def ayar_yap(demo_yollari, **ek):
    temel = dict(vt_yolu=demo_yollari.vt_yolu, tufe_yolu=demo_yollari.tufe_yolu,
                 tampon_kurus=demo_yollari.tampon_kurus, demo=True, arayuz_klasoru=None, bugun=lambda: DEMO_BUGUN)
    temel.update(ek)
    return api.Ayar(**temel)


@pytest.fixture
def istemci(demo_yollari):
    return TestClient(api.uygulama_olustur(ayar_yap(demo_yollari)), base_url=TEMEL)


@pytest.fixture
def arayuzlu_istemci(demo_yollari, tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>t</title>", encoding="utf-8")
    return TestClient(api.uygulama_olustur(ayar_yap(demo_yollari, arayuz_klasoru=str(tmp_path))), base_url=TEMEL)


def sha256(yol):
    with open(yol, "rb") as dosya:
        return hashlib.sha256(dosya.read()).hexdigest()


# --- Salt okuma ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("komut", [
    "INSERT INTO kurumlar (kod, ad) VALUES ('yeni', 'Yeni')",
    "UPDATE kovalar SET hedef_tutar_kurus = 1",
    "DELETE FROM fiyatlar",
    "CREATE TABLE deneme (x INTEGER)",
    "DROP TABLE fiyatlar",
])
def test_okuma_baglantisi_yazamaz(demo_yollari, komut):
    with api.okuma_baglantisi(ayar_yap(demo_yollari)) as baglanti:
        assert baglanti.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            baglanti.execute(komut)


def test_istekler_veritabanini_degistirmez_yan_dosya_birakmaz(demo_yollari, istemci):
    yol = demo_yollari.vt_yolu
    # Demo veritabanı WAL kipinde (vt.kur): dosya başlığının 18-19. baytları 2 (bağlantı açmadan okunur)
    with open(yol, "rb") as dosya:
        assert dosya.read(20)[18:20] == b"\x02\x02"
    for ek in ("-wal", "-shm"):
        assert not os.path.exists(yol + ek)
    once = sha256(yol)
    for uc in UCLAR + ["/api/genel-bakis?donem=yil", "/api/varliklar?tarih=2026-06-30"]:
        assert istemci.get(uc).status_code == 200, uc
    assert sha256(yol) == once
    for ek in ("-wal", "-shm"):
        assert not os.path.exists(yol + ek), f"{ek} yan dosyası kaldı"


def test_api_yalnizca_get_ucu_tanimlar(demo_yollari):
    app = api.uygulama_olustur(ayar_yap(demo_yollari))
    for rota in app.routes:
        yontemler = getattr(rota, "methods", None)
        if yontemler:
            assert set(yontemler) <= {"GET", "HEAD"}, rota.path


# --- Yöntem, Host, belgeler, başlıklar ------------------------------------------------------------------------


@pytest.mark.parametrize("yontem", YASAK_YONTEMLER)
@pytest.mark.parametrize("yol", UCLAR + ["/", "/index.html", "/api/yok"])
def test_get_disi_yontem_405(arayuzlu_istemci, yontem, yol):
    yanit = arayuzlu_istemci.request(yontem, yol)
    assert yanit.status_code == 405
    assert yanit.headers["allow"] == "GET, HEAD"


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.10:8765", "0.0.0.0:8765"])
def test_yabanci_host_reddedilir(istemci, host):
    assert istemci.get("/api/saglik", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "127.0.0.1"])
def test_yerel_host_kabul_edilir(istemci, host):
    assert istemci.get("/api/saglik", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("yol", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_belge_sayfalari_yok(istemci, arayuzlu_istemci, yol):
    assert istemci.get(yol).status_code == 404
    assert arayuzlu_istemci.get(yol).status_code == 404


@pytest.mark.parametrize("yol", ["/api/saglik", "/", "/api/yok"])
def test_guvenlik_basliklari(arayuzlu_istemci, yol):
    yanit = arayuzlu_istemci.get(yol)
    csp = yanit.headers["content-security-policy"]
    assert csp.startswith("default-src 'self'")
    assert "frame-ancestors 'none'" in csp
    assert yanit.headers["x-content-type-options"] == "nosniff"
    assert yanit.headers["referrer-policy"] == "no-referrer"


def test_api_onbelleklenmez(istemci):
    assert istemci.get("/api/saglik").headers["cache-control"] == "no-store"


def test_arayuz_derlenmemisse_bilgi_metni(istemci):
    yanit = istemci.get("/")
    assert yanit.status_code == 200
    assert "npm run build" in yanit.text


# --- CORS -------------------------------------------------------------------------------------------------------


def test_cors_varsayilanda_kapali(istemci):
    yanit = istemci.get("/api/saglik", headers={"Origin": "http://127.0.0.1:5173"})
    assert "access-control-allow-origin" not in yanit.headers


def test_cors_gelistirmede_yalnizca_vite(demo_yollari):
    istemci = TestClient(api.uygulama_olustur(ayar_yap(demo_yollari, gelistirme=True)), base_url=TEMEL)
    for koken in api.VITE_ADRESLERI:
        yanit = istemci.get("/api/saglik", headers={"Origin": koken})
        assert yanit.headers["access-control-allow-origin"] == koken
    yabanci = istemci.get("/api/saglik", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in yabanci.headers
    on_kontrol = istemci.options("/api/saglik", headers={"Origin": "http://evil.example",
                                                         "Access-Control-Request-Method": "GET"})
    assert on_kontrol.status_code == 400
    # Geliştirmede de yazma yöntemi yok
    assert istemci.post("/api/saglik", headers={"Origin": "http://127.0.0.1:5173"}).status_code == 405


# --- Sunucu adresi ve port -----------------------------------------------------------------------------------


def test_sunucu_yalnizca_127_0_0_1():
    assert config.DASHBOARD_HOST == "127.0.0.1"
    assert config.DASHBOARD_PORT == 8765
    ayar = baslat.sunucu_ayari(object())
    assert ayar.host == "127.0.0.1" and ayar.port == 8765
    assert ayar.proxy_headers is False and ayar.server_header is False


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost", "::", "192.168.1.10", ""])
def test_baska_adres_reddedilir(host):
    with pytest.raises(ValueError):
        baslat.sunucu_ayari(object(), host=host)


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost", "::", "192.168.1.10", ""])
def test_port_denetimi_yalnizca_127_0_0_1(host):
    # Dış arayüzde kısa süreli de olsa bağlama denemesi yapılmaz
    with pytest.raises(ValueError):
        baslat.port_bos_mu(host, 8765)


@pytest.fixture
def dolu_port():
    soket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    soket.bind(("127.0.0.1", 0))
    soket.listen(1)
    try:
        yield soket.getsockname()[1]
    finally:
        soket.close()


class KayitliSoket:
    """socket.socket yerine: bağlamadan önce verilen seçenekleri kaydeder."""

    def __init__(self, *_a):
        self.secenekler = []
        KayitliSoket.son = self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def setsockopt(self, duzey, ad, deger):
        self.secenekler.append((duzey, ad, deger))

    def bind(self, adres):
        self.adres = adres


@pytest.mark.parametrize("windows", [True, False])
def test_port_denetimi_isletim_sistemine_gore(monkeypatch, windows):
    """Windows: SO_EXCLUSIVEADDRUSE (port paylaşılmaz). Unix: SO_REUSEADDR (uvicorn gibi); TIME_WAIT'teki eski
    bağlantılar portu dolu göstermez, dinleyen başka süreç varsa bağlama yine reddedilir (önceki test)."""
    if windows:
        monkeypatch.setattr(socket, "SO_EXCLUSIVEADDRUSE", -5, raising=False)
    else:
        monkeypatch.delattr(socket, "SO_EXCLUSIVEADDRUSE", raising=False)
    monkeypatch.setattr(baslat.socket, "socket", KayitliSoket)
    assert baslat.port_bos_mu("127.0.0.1", 8765) is True
    beklenen = -5 if windows else socket.SO_REUSEADDR
    assert KayitliSoket.son.secenekler == [(socket.SOL_SOCKET, beklenen, 1)]
    assert KayitliSoket.son.adres == ("127.0.0.1", 8765)


def test_port_doluysa_acik_mesajla_durur(monkeypatch, capsys, dolu_port):
    assert not baslat.port_bos_mu("127.0.0.1", dolu_port)
    monkeypatch.setattr(baslat, "DASHBOARD_PORT", dolu_port)
    kurulan = []
    monkeypatch.setattr(baslat.uvicorn, "Server", lambda ayar: kurulan.append(ayar))
    assert baslat.main(["--demo", "--tarayicisiz"]) == 2
    assert f"Port {dolu_port} dolu" in capsys.readouterr().err
    assert kurulan == []  # başka porta geçmez, sunucu kurulmaz


class SahteSunucu:
    """uvicorn.Server yerine: çalıştırmaz, ayarı ve uygulamayı saklar."""

    son = None

    def __init__(self, ayar):
        self.ayar, self.started = ayar, False
        SahteSunucu.son = self

    def run(self):
        self.started = True


def bos_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_demo_baslatma_gecici_klasoru_siler(monkeypatch, tmp_path):
    klasor = tmp_path / "demo"
    klasor.mkdir()
    monkeypatch.setattr(baslat.tempfile, "mkdtemp", lambda prefix: str(klasor))
    monkeypatch.setattr(baslat, "eski_demolari_temizle", lambda: 0)  # gerçek geçici klasöre dokunulmasın
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    acilan = []
    monkeypatch.setattr(baslat.webbrowser, "open", acilan.append)
    monkeypatch.setattr(baslat, "DASHBOARD_PORT", bos_port())
    assert baslat.main(["--demo", "--tarayicisiz"]) == 0
    assert SahteSunucu.son.ayar.host == "127.0.0.1"
    assert not klasor.exists()
    assert acilan == []


def test_gecersiz_tampon_reddedilir(monkeypatch, capsys):
    monkeypatch.setattr(config, "NAKIT_TAMPONU_TL", "30.000")
    monkeypatch.setattr(baslat.uvicorn, "Server", SahteSunucu)
    monkeypatch.setattr(baslat, "DASHBOARD_PORT", bos_port())
    assert baslat.main(["--tarayicisiz"]) == 1
    assert "NAKIT_TAMPONU_TL" in capsys.readouterr().err


@pytest.mark.parametrize("deger, beklenen", [(None, None), (30000, 3_000_000), (1, 100)])
def test_tampon_cozumu(deger, beklenen):
    assert api.tampon_kurus_coz(deger) == beklenen


@pytest.mark.parametrize("deger", [0, -5, 1.5, "30000", True])
def test_tampon_gecersiz(deger):
    with pytest.raises(ValueError):
        api.tampon_kurus_coz(deger)


def test_eski_demo_klasorleri_temizlenir(tmp_path):
    def klasor(ad, *dosyalar):
        yol = tmp_path / ad
        yol.mkdir()
        for f in dosyalar:
            (yol / f).write_text("", encoding="utf-8")
        return yol

    kalan_demo = klasor("piyasa_demo_eski1", "demo.db", "tufe_demo.csv")
    yan_dosyali = klasor("piyasa_demo_eski2", "demo.db", "demo.db-wal", "demo.db-shm")
    yabanci_dosyali = klasor("piyasa_demo_yabanci", "demo.db", "notlar.txt")
    baska_onek = klasor("piyasa_baska", "demo.db")
    alt_klasorlu = klasor("piyasa_demo_alt")
    (alt_klasorlu / "demo.db").mkdir()
    assert baslat.eski_demolari_temizle(str(tmp_path)) == 2
    assert not kalan_demo.exists() and not yan_dosyali.exists()
    assert yabanci_dosyali.exists() and baska_onek.exists() and alt_klasorlu.exists()


# --- CSP: satır içi stil yalnızca özetle ----------------------------------------------------------------------


def test_csp_stil_yalnizca_ozetle(istemci):
    csp = istemci.get("/api/saglik").headers["content-security-policy"]
    yonergeler = dict(y.strip().split(" ", 1) for y in csp.split(";"))
    assert yonergeler["default-src"] == "'self'"
    stil = yonergeler["style-src"].split()
    assert stil[0] == "'self'" and "'unsafe-inline'" not in stil and "'unsafe-eval'" not in csp
    ozetler = api.stil_ozetleri()
    assert ozetler and stil[1:] == [f"'{o}'" for o in ozetler]
    # script-src ayrıca açılmaz: default-src 'self' geçerli
    assert "script-src" not in yonergeler


@pytest.mark.parametrize("icerik", ['{"stil_ozetleri": ["unsafe-inline"]}', '{"stil_ozetleri": "sha256-x"}',
                                    """{"stil_ozetleri": ["sha256-abc='; script-src *"]}"""])
def test_bozuk_csp_dosyasi_reddedilir(tmp_path, icerik):
    yol = tmp_path / "csp.json"
    yol.write_text(icerik, encoding="utf-8")
    with pytest.raises(ValueError):
        api.stil_ozetleri(yol)
