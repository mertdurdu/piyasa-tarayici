"""Yerel dashboard'u başlatır: salt-okuma API + derlenmiş arayüz, yalnızca http://127.0.0.1:8765.

Kullanım:
    python baslat.py               gerçek veritabanı (config.VERITABANI_YOLU), salt okuma
    python baslat.py --demo        uydurma demo verisi (geçici klasörde üretilir, çıkışta silinir)
    python baslat.py --demo --senaryo kisa   ilk gerçek açılışın durumunu taklit eden kısa geçmişli demo
    python baslat.py --demo --tamponsuz      demoda gider tamponu tanımlı değil
    python baslat.py --tarayicisiz tarayıcıyı açmadan
    python baslat.py --gelistirme  Vite geliştirme sunucusuna (127.0.0.1:5173) CORS izni verir
    python baslat.py --logo-listesi          yerel logo klasörü için beklenen dosya adları (sunucu açmaz)

PIYASA_DEMO_BUGUN=YYYY-AA-GG ortam değişkeni yalnızca --demo ile okunur: demo verisi ve API o günü "bugün" sayar
(uçtan uca testler takvimden bağımsız olsun diye). Gerçek veriyle ayarlıysa yok sayılır ve uyarı yazılır.

Sunucu yalnızca 127.0.0.1'e bağlanır; başka bir adres kodda reddedilir. Port doluysa açık bir mesajla durur,
başka porta geçmez. Kapatmak için Ctrl+C.
"""

import argparse
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import date
from pathlib import Path

import uvicorn

import config
import dashboard_api as api
import demo_veri
import yedek_ortak as yo
from config import DASHBOARD_HOST, DASHBOARD_PORT

YEREL_ADRES = "127.0.0.1"
DEMO_ONEKI = "piyasa_demo_"
# Demo klasöründe bulunabilecek dosyalar; başka dosya varsa klasör temizlenmez
DEMO_DOSYALARI = {"demo.db", "demo.db-wal", "demo.db-shm", "demo.db-journal", "tufe_demo.csv"}
DEMO_BUGUN_DEGISKENI = "PIYASA_DEMO_BUGUN"
# Yalnızca ASCII rakam (\d başka yazı sistemlerinin rakamlarını da kabul eder); fullmatch ile kullanılır
_ISO_GUN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def demo_bugun_oku(demo, ortam=None):
    """PIYASA_DEMO_BUGUN'dan sabit "bugün" (date) ya da None.

    Yalnızca demo modunda okunur. Gerçek veriyle ayarlıysa yok sayılır, stderr'e uyarı yazılır ve None döner
    (gerçek veride tarih hep date.today). Biçim YYYY-AA-GG değilse ya da geçerli bir gün değilse ValueError.
    """
    deger = (os.environ if ortam is None else ortam).get(DEMO_BUGUN_DEGISKENI, "").strip()
    if not deger:
        return None
    if not demo:
        print(f"Uyarı: {DEMO_BUGUN_DEGISKENI} yalnızca --demo ile kullanılır; gerçek veriyle yok sayıldı, "
              "bugünün tarihi kullanılıyor.", file=sys.stderr)
        return None
    try:
        if not _ISO_GUN.fullmatch(deger):
            raise ValueError
        return date.fromisoformat(deger)
    except ValueError:
        raise ValueError(f"{DEMO_BUGUN_DEGISKENI} YYYY-AA-GG biçiminde geçerli bir gün olmalı, "
                         "örnek: 2026-11-26") from None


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
        else:
            # Unix: kapanmış eski bağlantılar (TIME_WAIT) portu dolu göstermesin; uvicorn da SO_REUSEADDR ile
            # bağlanır. Portu dinleyen başka bir süreç varsa bağlama yine reddedilir (dolu sayılır).
            soket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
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


def logo_listesi(vt_yolu, klasor=None):
    """Yerel logo klasörü için beklenen dosya adlarını ve hangilerinin zaten bulunduğunu satır satır döndürür.

    Veritabanını salt okuma açar (yedek_ortak.okuma_baglantisi); hesabı olan kurum ve varlık kodlarını okur.
    Dosya yazmaz, ağa çıkmaz. Kodlar ve adlar kullanıcının kendi ekranına yazılır (log ya da dosya yok).
    """
    try:
        baglanti = yo.okuma_baglantisi(vt_yolu)
    except yo.YedekHatasi:
        raise ValueError("Veritabanı bulunamadı. Önce 'python islem_ekle.py kur' ile oluşturun.") from None
    try:
        kurumlar = baglanti.execute(
            "SELECT DISTINCT k.kod, k.ad FROM kurumlar k JOIN hesaplar h ON h.kurum_id = k.id ORDER BY k.kod"
        ).fetchall()
        varliklar = baglanti.execute(
            "SELECT DISTINCT v.kod, v.ad FROM varliklar v JOIN hesaplar h ON h.varlik_id = v.id "
            "WHERE v.tur <> 'tl' ORDER BY v.kod"
        ).fetchall()
    finally:
        baglanti.close()
    # Varsayılan klasör çağrı anında okunur (testler api.LOGO_KLASORU'nu geçici klasöre yönlendirir)
    mevcut = api.logo_yollari(Path(klasor if klasor is not None else api.LOGO_KLASORU))
    satirlar = [
        "Yerel logolar (isteğe bağlı; commit edilmez): arayuz/public/yerel-logolar/<kod>.svg ya da <kod>.png",
        "Aynı kodun ikisi de varsa .svg kullanılır. Logo yoksa baş harfli rozet ve tür ikonu görünür.",
    ]
    for baslik, kayitlar in (("Kurumlar", kurumlar), ("Varlıklar", varliklar)):
        satirlar.append("")
        satirlar.append(f"{baslik}:")
        if not kayitlar:
            satirlar.append("  (yok)")
        genislik = max((len(k[0]) for k in kayitlar), default=0)
        for kod, ad in kayitlar:
            if not api.LOGO_ADI.match(f"{kod}.svg"):
                durum = "bu kod dosya adına uygun değil; logo kullanılamaz"
            elif kod in mevcut:
                durum = f"var: {mevcut[kod].name}"
            else:
                durum = f"yok: {kod}.svg ya da {kod}.png"
            satirlar.append(f"  {kod.ljust(genislik)}  {durum}  ({ad})")
    return satirlar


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
    parser.add_argument("--senaryo", choices=demo_veri.SENARYOLAR, default=None,
                        help="demo senaryosu (yalnızca --demo ile; varsayılan: varsayilan)")
    parser.add_argument("--tamponsuz", action="store_true", help="demoda gider tamponu tanımlı olmasın")
    parser.add_argument("--logo-listesi", action="store_true",
                        help="yerel logo klasörü için beklenen dosya adlarını yaz, sunucu açma")
    args = parser.parse_args(argv)

    if (args.senaryo or args.tamponsuz) and not args.demo:
        parser.error("--senaryo ve --tamponsuz yalnızca --demo ile kullanılır.")
    if args.logo_listesi:
        # Sunucu açılmaz, port denetlenmez; demo verisi değil, gerçek veritabanı salt okuma okunur
        if args.demo:
            parser.error("--logo-listesi gerçek veritabanını okur; --demo ile kullanılmaz.")
        try:
            for satir in logo_listesi(config.VERITABANI_YOLU):
                print(satir)
        except ValueError as hata:
            print(hata, file=sys.stderr)
            return 1
        return 0

    try:
        sabit_bugun = demo_bugun_oku(args.demo)
    except ValueError as hata:
        print(hata, file=sys.stderr)
        return 1

    if not port_bos_mu(DASHBOARD_HOST, DASHBOARD_PORT):
        print(f"Port {DASHBOARD_PORT} dolu: {DASHBOARD_HOST}:{DASHBOARD_PORT} başka bir program tarafından "
              "kullanılıyor (açık kalmış bir dashboard olabilir). Onu kapatıp yeniden deneyin.", file=sys.stderr)
        return 2

    demo_klasoru = None
    try:
        if args.demo:
            eski_demolari_temizle()
            demo_klasoru = tempfile.mkdtemp(prefix=DEMO_ONEKI)
            # Sabit gün yoksa demo_olustur ve Ayar kendi varsayılanını (date.today) kullanır
            ek = {} if sabit_bugun is None else {"bugun": sabit_bugun}
            yollar = demo_veri.demo_olustur(demo_klasoru, senaryo=args.senaryo or "varsayilan",
                                            tampon=False if args.tamponsuz else None, **ek)
            if sabit_bugun is not None:
                ek = {"bugun": lambda: sabit_bugun}
            ayar = api.Ayar(vt_yolu=yollar.vt_yolu, tufe_yolu=yollar.tufe_yolu, tampon_kurus=yollar.tampon_kurus,
                            demo=True, gelistirme=args.gelistirme, **ek)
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
        kip = "salt okuma"
        if args.demo:
            kip = "DEMO, uydurma veri" + (f", senaryo {args.senaryo}" if args.senaryo else "")
            if sabit_bugun is not None:
                kip += f", bugün sabit {sabit_bugun.isoformat()}"
        print(f"Dashboard: {adres} ({kip}). Kapatmak için Ctrl+C.")
        if not args.tarayicisiz:
            threading.Thread(target=_tarayiciyi_ac, args=(sunucu, adres), daemon=True).start()
        sunucu.run()
    finally:
        if demo_klasoru:
            shutil.rmtree(demo_klasoru, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
