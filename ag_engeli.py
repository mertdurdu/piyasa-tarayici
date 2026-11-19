"""Testlerde ve doğrulamada ağ bağlantısını engeller.

ag_engelle() bağlam yöneticisi socket.getaddrinfo, socket.create_connection, socket.socket.connect ve
socket.socket.connect_ex'i yalnızca yerel döngü adreslerine (127.x, ::1, localhost) ve yerel soketlere
(AF_UNIX) izin verecek biçimde değiştirir. Başka bir adrese bağlantı denemesi AgEngellendi verir ve
sayaca eklenir; kod istisnayı yakalayıp yutsa bile sayaç artar (conftest ve veritabani_dogrulama denetler).
UDP sendto ve doğrudan _socket kullanımı kapsanmaz.

Çıkışta, içeride istisna olsa bile, özgün fonksiyonlar geri konur. Değişiklik yalnızca bu süreçtedir:
calistir.py her adımı ayrı bir alt süreçte çalıştırdığı için veri indiren adımları etkilemez.
"""

import ipaddress
import socket
from contextlib import contextmanager

YEREL_ADLAR = frozenset({"localhost"})


class AgEngellendi(RuntimeError):
    """Testte ya da doğrulamada ağ bağlantısı denendi."""


def _yerel_mi(adres):
    """Adres yerel döngü adresi mi. adres: (host, port, ...) demeti ya da host metni."""
    host = adres[0] if isinstance(adres, tuple) and adres else adres
    if host is None:
        return True  # getaddrinfo(None, port): yerel adres
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if not isinstance(host, str):
        return False
    host = host.strip("[]").lower()
    if host in YEREL_ADLAR:
        return True
    # Yalnızca gerçek IP adresi metni (127.0.0.1, ::1); '127.ornek.com' gibi bir ad yerel sayılmaz
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@contextmanager
def ag_engelle():
    """Bağlam boyunca yerel olmayan ağ bağlantılarını engeller; engellenen deneme sayısını tutan sözlüğü verir."""
    sayac = {"engellenen": 0}
    eski = {
        "getaddrinfo": socket.getaddrinfo,
        "create_connection": socket.create_connection,
        "connect": socket.socket.connect,
        "connect_ex": socket.socket.connect_ex,
    }
    af_unix = getattr(socket, "AF_UNIX", None)

    def engelle(adres):
        sayac["engellenen"] += 1
        raise AgEngellendi(f"Ağ bağlantısı engellendi ({adres!r}): testlerde ve doğrulamada ağ kullanılmaz.")

    def getaddrinfo(host, *argumanlar, **ozellikler):
        if not _yerel_mi(host):
            engelle(host)
        return eski["getaddrinfo"](host, *argumanlar, **ozellikler)

    def create_connection(adres, *argumanlar, **ozellikler):
        if not _yerel_mi(adres):
            engelle(adres)
        return eski["create_connection"](adres, *argumanlar, **ozellikler)

    def connect(self, adres):
        if self.family != af_unix and not _yerel_mi(adres):
            engelle(adres)
        return eski["connect"](self, adres)

    def connect_ex(self, adres):
        if self.family != af_unix and not _yerel_mi(adres):
            engelle(adres)
        return eski["connect_ex"](self, adres)

    socket.getaddrinfo = getaddrinfo
    socket.create_connection = create_connection
    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    try:
        yield sayac
    finally:
        socket.getaddrinfo = eski["getaddrinfo"]
        socket.create_connection = eski["create_connection"]
        socket.socket.connect = eski["connect"]
        socket.socket.connect_ex = eski["connect_ex"]
