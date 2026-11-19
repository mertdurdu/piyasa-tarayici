"""Ağ engelinin (ag_engeli.py, conftest.py'de oturum boyunca açık) çalıştığını ve çıkışta geri alındığını denetler.

Hiçbir test gerçek bağlantı kurmaz: engelli adresler engel tarafından, bağlantı kurulmadan reddedilir.
Kullanılan adresler belgeleme için ayrılmış adreslerdir (192.0.2.0/24, example.com).
"""

import os
import socket
import subprocess
import sys
import threading

import pytest
import requests

import conftest
from ag_engeli import AgEngellendi, ag_engelle


def _fonksiyonlar():
    return (socket.getaddrinfo, socket.create_connection, socket.socket.connect, socket.socket.connect_ex)


def test_requests_engellenir(ag_engeli):
    once = ag_engeli["engellenen"]
    with pytest.raises((AgEngellendi, requests.exceptions.ConnectionError)):
        requests.get("https://example.com/", timeout=1)
    assert ag_engeli["engellenen"] > once


def test_socket_baglantisi_engellenir(ag_engeli):
    once = ag_engeli["engellenen"]
    with pytest.raises(AgEngellendi):
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    with pytest.raises(AgEngellendi):
        socket.getaddrinfo("example.com", 443)
    soket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(AgEngellendi):
            soket.connect(("192.0.2.1", 443))
        with pytest.raises(AgEngellendi):
            soket.connect_ex(("192.0.2.1", 443))
    finally:
        soket.close()
    assert ag_engeli["engellenen"] >= once + 4


def test_yerel_dongu_serbest():
    a, b = socket.socketpair()
    try:
        a.sendall(b"x")
        assert b.recv(1) == b"x"
    finally:
        a.close()
        b.close()
    sunucu = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sunucu.bind(("127.0.0.1", 0))
    sunucu.listen(1)
    kabul = threading.Thread(target=lambda: sunucu.accept()[0].close(), daemon=True)
    kabul.start()
    try:
        istemci = socket.create_connection(sunucu.getsockname(), timeout=5)
        istemci.close()
        kabul.join(5)
    finally:
        sunucu.close()


def test_cikista_geri_yuklenir_istisna_olsa_bile():
    once = _fonksiyonlar()
    with pytest.raises(ZeroDivisionError):
        with ag_engelle():
            assert socket.getaddrinfo is not once[0]
            assert socket.socket.connect is not once[2]
            1 / 0  # noqa: B018
    assert _fonksiyonlar() == once
    with ag_engelle():
        pass
    assert _fonksiyonlar() == once


# Alt süreçte conftest'in engeli yoktur: özgün socket fonksiyonları kaydedilir, engel istisnayla kapanır,
# sonra fonksiyonların özgün nesneler olduğu ve getaddrinfo'nun yerel adla çalıştığı denetlenir.
ALT_SUREC = """
import os
import socket
from ag_engeli import AgEngellendi, ag_engelle
once = (socket.getaddrinfo, socket.create_connection, socket.socket.connect, socket.socket.connect_ex)
try:
    with ag_engelle():
        try:
            socket.getaddrinfo("example.com", 443)
        except AgEngellendi:
            pass
        raise KeyError("deneme")
except KeyError:
    pass
sonra = (socket.getaddrinfo, socket.create_connection, socket.socket.connect, socket.socket.connect_ex)
assert sonra == once, "geri yüklenmedi"
assert socket.getaddrinfo.__module__ == "socket"
assert socket.getaddrinfo("127.0.0.1", 80)
print("GERI_YUKLENDI")
"""


YUTAN_TEST = """
import os
import socket
from ag_engeli import AgEngellendi


def test_yutar():
    try:
        socket.getaddrinfo("example.com", 443)
    except AgEngellendi:
        pass
"""


def test_yakalanip_yutulan_deneme_testi_dusurur(tmp_path):
    # Ayrı bir pytest sürecinde, bu projenin conftest'iyle: hata yutulsa da sayaç arttığı için test düşmeli
    dosya = tmp_path / "test_yutar.py"
    dosya.write_text(YUTAN_TEST, encoding="utf-8")
    ortam = {**os.environ, "PYTHONIOENCODING": "utf-8",
             "PYTHONPATH": os.pathsep.join([os.path.join(conftest.KOK, "tests"), str(conftest.KOK)])}
    sonuc = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "conftest", "--rootdir",
         str(tmp_path), str(dosya)],
        cwd=tmp_path, env=ortam, capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    cikti = sonuc.stdout + sonuc.stderr
    assert sonuc.returncode == 1, cikti
    assert "ağ bağlantısı denedi" in cikti and "1 failed" in cikti


def test_alt_surecte_engel_kapaninca_ozgun_fonksiyonlar_doner():
    sonuc = subprocess.run([sys.executable, "-c", ALT_SUREC], cwd=conftest.KOK, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=60)
    assert sonuc.returncode == 0, sonuc.stdout + sonuc.stderr
    assert "GERI_YUKLENDI" in sonuc.stdout
