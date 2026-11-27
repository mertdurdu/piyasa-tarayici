"""Yerel dashboard'u başlatır: salt-okuma API + derlenmiş arayüz, yalnızca http://127.0.0.1:8765.

Kullanım:
    python baslat.py               gerçek veritabanı (config.VERITABANI_YOLU), salt okuma
    python baslat.py --demo        uydurma demo verisi (geçici klasörde üretilir, çıkışta silinir)
    python baslat.py --tarayicisiz tarayıcıyı açmadan
    python baslat.py --gelistirme  Vite geliştirme sunucusuna (127.0.0.1:5173) CORS izni verir

Sunucu yalnızca 127.0.0.1'e bağlanır; başka bir adres kodda reddedilir. Port doluysa açık bir mesajla durur,
başka porta geçmez. Kapatmak için Ctrl+C.
"""

import argparse
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import webbrowser

import uvicorn

import config
import dashboard_api as api
import demo_veri
from config import DASHBOARD_HOST, DASHBOARD_PORT

YEREL_ADRES = "127.0.0.1"
DEMO_ONEKI = "piyasa_demo_"
# Demo klasöründe bulunabilecek dosyalar; başka dosya varsa klasör temizlenmez
DEMO_DOSYALARI = {"demo.db", "demo.db-wal", "demo.db-shm", "demo.db-journal", "tufe_demo.csv"}


def eski_demolari_temizle(kok=None):
    """Önceki --demo çalışmalarından kalan geçici klasörleri siler (süreç sert kapatıldıysa kalır).

    Yalnızca geçici klasördeki DEMO_ONEKI ile başlayan ve yalnızca demo dosyalarını içeren klasörler silinir.
    Port denetiminden sonra çağrılır; aynı anda çalışan başka bir demo yoktur. Silinen klasör sayısını döndürür.
    """
    kok = kok or tempfile.gettempdir()
    silinen = 0
    for ad in os.listdir(kok):
        yol = os.path.join(kok, ad)
        if not ad.startswith(DEMO_ONEKI) or not os.path.isdir(yol) or os.path.islink(yol):
            continue
        icerik = set(os.listdir(yol))
        if icerik <= DEMO_DOSYALARI and all(os.path.isfile(os.path.join(yol, f)) for f in icerik):
            shutil.rmtree(yol, ignore_errors=True)
            silinen += not os.path.exists(yol)
    return silinen


def port_bos_mu(host, port):
    """Port bu adreste dinlemeye açılabiliyor mu (kısa bir bağlama denemesi). Yalnızca 127.0.0.1 denenir."""
    if host != YEREL_ADRES:
        raise ValueError(f"Port denetimi yalnızca {YEREL_ADRES} adresinde yapılır; '{host}' kabul edilmez.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as soket:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            # Windows: başka bir sürecin aynı portu paylaşmasına izin verme
            soket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            soket.bind((host, port))
        except OSError:
            return False
    return True


def sunucu_ayari(app, host=DASHBOARD_HOST, port=DASHBOARD_PORT):
    """uvicorn ayarı. Host yalnızca 127.0.0.1 olabilir (0.0.0.0 ya da dış arayüz reddedilir)."""
    if host != YEREL_ADRES:
        raise ValueError(f"Dashboard yalnızca {YEREL_ADRES} adresinde çalışır; '{host}' kabul edilmez.")
    return uvicorn.Config(
        app, host=host, port=port, log_level="warning", access_log=False, server_header=False,
        proxy_headers=False, ws="none", http="h11", loop="asyncio", lifespan="off",
    )


def _tarayiciyi_ac(sunucu, adres):
    """Sunucu hazır olunca varsayılan tarayıcıda adresi açar (en çok 15 saniye bekler)."""
    for _ in range(150):
        if sunucu.started:
            webbrowser.open(adres)
            return
        time.sleep(0.1)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Yerel dashboard (salt okuma, yalnızca 127.0.0.1).")
    parser.add_argument("--demo", action="store_true", help="uydurma demo verisiyle çalıştır")
    parser.add_argument("--tarayicisiz", action="store_true", help="tarayıcıyı açma")
    parser.add_argument("--gelistirme", action="store_true", help="Vite geliştirme sunucusuna CORS izni ver")
    args = parser.parse_args(argv)

    if not port_bos_mu(DASHBOARD_HOST, DASHBOARD_PORT):
        print(f"Port {DASHBOARD_PORT} dolu: {DASHBOARD_HOST}:{DASHBOARD_PORT} başka bir program tarafından "
              "kullanılıyor (açık kalmış bir dashboard olabilir). Onu kapatıp yeniden deneyin.", file=sys.stderr)
        return 2

    demo_klasoru = None
    try:
        if args.demo:
            eski_demolari_temizle()
            demo_klasoru = tempfile.mkdtemp(prefix=DEMO_ONEKI)
            yollar = demo_veri.demo_olustur(demo_klasoru)
            ayar = api.Ayar(vt_yolu=yollar.vt_yolu, tufe_yolu=yollar.tufe_yolu, tampon_kurus=yollar.tampon_kurus,
                            demo=True, gelistirme=args.gelistirme)
        else:
            try:
                tampon = api.tampon_kurus_coz(config.NAKIT_TAMPONU_TL)
            except ValueError as hata:
                print(f"config_yerel.py: {hata}", file=sys.stderr)
                return 1
            ayar = api.Ayar(vt_yolu=config.VERITABANI_YOLU, yedek_klasorleri=tuple(config.YEDEK_KLASORLERI),
                            tampon_kurus=tampon, gelistirme=args.gelistirme,
                            logo_klasoru=str(api.LOGO_KLASORU))
        sunucu = uvicorn.Server(sunucu_ayari(api.uygulama_olustur(ayar)))
        adres = f"http://{DASHBOARD_HOST}:{DASHBOARD_PORT}/"
        print(f"Dashboard: {adres} ({'DEMO, uydurma veri' if args.demo else 'salt okuma'}). Kapatmak için Ctrl+C.")
        if not args.tarayicisiz:
            threading.Thread(target=_tarayiciyi_ac, args=(sunucu, adres), daemon=True).start()
        sunucu.run()
    finally:
        if demo_klasoru:
            shutil.rmtree(demo_klasoru, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
