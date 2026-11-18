"""Denetçinin sızıntı kontrolleri: değerleri hiçbir koşulda yazdırmadan arar.

Alt komutlar:
  anahtar     .env'deki EVDS anahtarı git'e girecek bir dosyada ya da git geçmişinde geçiyor mu
  yerel-oran  config_yerel.py'deki değerler git'e girecek bir dosyada geçiyor mu

Çıktıda yalnızca sayı, değişken adı, tip adı ve dosya:satır bulunur. Son satır her zaman açık bir
sonuçtur ve çıkış koduyla aynıdır:
  0  SONUÇ: GEÇTİ (tarama tamamlandı)
  1  SONUÇ: EŞLEŞME (n)
  2  SONUÇ: DOĞRULANAMADI (neden)
"SONUÇ" satırı yoksa ya da çıkış kodu bunlardan biri değilse sonuç doğrulanamamış sayılır.

Kullanım:
  python -X utf8 denetci_kontrol.py anahtar [--env .env] [--depo .]
  python -X utf8 denetci_kontrol.py yerel-oran [--dosya config_yerel.py] [--depo .]
"""

import argparse
import contextlib
import io
import logging
import os
import runpy
import subprocess
import sys
import types
import warnings
from decimal import Decimal, InvalidOperation
from pathlib import PurePath

GECTI, ESLESME, DOGRULANAMADI = 0, 1, 2
ANAHTAR_ADI = "EVDS_API_KEY"
# Daha kısa değerler belgelerde tesadüfen çok sık geçer
EN_AZ_UZUNLUK = 4


class Dogrulanamadi(Exception):
    """Tarama tamamlanamadı. Mesaj bu dosyada yazılır, hiçbir değer içermez."""


def _git(depo, *argumanlar):
    """git komutunu çalıştırır, stdout baytlarını döndürür."""
    try:
        sonuc = subprocess.run(["git", "-C", depo, *argumanlar], capture_output=True)
    except OSError:
        raise Dogrulanamadi("git çalıştırılamadı") from None
    if sonuc.returncode != 0:
        raise Dogrulanamadi(f"git {argumanlar[0]} başarısız, çıkış kodu {sonuc.returncode}")
    return sonuc.stdout


def _izlenen_dosyalar(depo):
    """Git'e girecek dosyalar (izlenen + izlenmeyen ama yoksayılmayan): ({ad: baytlar}, açılamayan sayısı)."""
    cikti = _git(depo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    icerikler, acilamayan = {}, 0
    for ham in (x for x in cikti.split(b"\0") if x):
        ad = os.fsdecode(ham)
        try:
            with open(os.path.join(depo, ad), "rb") as dosya:
                icerikler[ad] = dosya.read()
        except OSError:
            acilamayan += 1
    return icerikler, acilamayan


def _sessiz():
    """İncelenen dosyanın kendi çıktısı, uyarısı ve logu ekrana düşmesin diye hepsini yutan bağlam."""
    yigin = contextlib.ExitStack()
    yigin.enter_context(contextlib.redirect_stdout(io.StringIO()))
    yigin.enter_context(contextlib.redirect_stderr(io.StringIO()))
    kayitlar = yigin.enter_context(warnings.catch_warnings(record=True))
    warnings.simplefilter("always")
    logging.disable(logging.CRITICAL)
    yigin.callback(logging.disable, logging.NOTSET)
    return yigin, kayitlar


# ---------------------------------------------------------------------------
# anahtar
# ---------------------------------------------------------------------------


def anahtar(env, depo):
    if not os.path.isfile(env):
        raise Dogrulanamadi(".env bulunamadı")
    yigin, uyarilar = _sessiz()
    with yigin:
        from dotenv import dotenv_values

        deger = dotenv_values(env).get(ANAHTAR_ADI) or ""
    if not deger:
        raise Dogrulanamadi("anahtar okunamadı")
    if len(deger) < EN_AZ_UZUNLUK:
        raise Dogrulanamadi("anahtar arama için çok kısa")
    aranan = deger.encode("utf-8")
    del deger

    goreli = os.path.relpath(os.path.abspath(env), os.path.abspath(depo))
    env_izleniyor = not goreli.startswith("..") and bool(_git(depo, "ls-files", "--", goreli).strip())

    icerikler, acilamayan = _izlenen_dosyalar(depo)
    eslesen = sorted(ad for ad, icerik in icerikler.items() if aranan in icerik)

    commit_sayisi = int(_git(depo, "rev-list", "--all", "--count").strip() or 0)
    gecmis = 0
    try:
        surec = subprocess.Popen(
            # -m: birleştirme commit'lerinin diff'i de; --text: ikili dosyalar da metin gibi taranır
            ["git", "-C", depo, "log", "-p", "-m", "--text", "--all", "--no-color", "--no-textconv",
             "--no-ext-diff"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
    except OSError:
        raise Dogrulanamadi("git çalıştırılamadı") from None
    with surec:
        for satir in surec.stdout:
            gecmis += aranan in satir
    if surec.returncode != 0:
        raise Dogrulanamadi(f"git log başarısız, çıkış kodu {surec.returncode}")

    print(f"taranan dosya sayısı: {len(icerikler)}")
    print(f"açılamayan dosya sayısı: {acilamayan}")
    print(f"taranan commit sayısı: {commit_sayisi}")
    print(f".env git'te izleniyor: {'evet' if env_izleniyor else 'hayır'}")
    print("eşleşen dosya: " + (", ".join(eslesen) if eslesen else "yok"))
    print(f"eşleşen geçmiş satırı: {gecmis}")
    if uyarilar:
        print(f"bastırılan uyarı sayısı: {len(uyarilar)}")

    bulgu = len(eslesen) + (gecmis > 0) + env_izleniyor
    if bulgu:
        return ESLESME, bulgu
    if acilamayan:
        raise Dogrulanamadi("açılamayan dosya var, tarama eksik")
    if not icerikler:
        raise Dogrulanamadi("taranan dosya yok")
    return GECTI, 0


# ---------------------------------------------------------------------------
# yerel-oran
# ---------------------------------------------------------------------------


def _bicimler(deger):
    """Bir sayının dosyalarda geçebileceği yazılışları: Python biçimi ve Türkçe biçimler.

    Ondalık sayılar için Decimal(str(v)) kullanılır; kayan nokta gürültüsü olmaz.
    0.015 -> "0.015", "0,015", "%1.5", "%1,5", "% 1,5". Tam sayı >= 1000 -> Türkçe binlik ("25.000").
    "1,5" gibi kısa biçimler aranmaz: EN_AZ_UZUNLUK süzgecine takılır ve çok yanlış alarm verirdi.
    """
    if isinstance(deger, int):
        yield str(deger)
        if abs(deger) >= 1000:
            yield f"{deger:,}".replace(",", ".")
        return
    try:
        ondalik = Decimal(str(deger))
    except InvalidOperation:
        yield str(deger)
        return
    yield str(deger)
    duz = format(ondalik.normalize(), "f")
    yield duz
    yield duz.replace(".", ",")
    yuzde = format((ondalik * 100).normalize(), "f")
    yield "%" + yuzde
    yield "%" + yuzde.replace(".", ",")
    yield "% " + yuzde.replace(".", ",")


def _degerler(ad, deger, atlanan):
    """(değişken adı, aranacak metin) çiftleri. Desteklenmeyen tipler atlanan listesine yazılır."""
    if deger is None or isinstance(deger, bool):
        return
    if isinstance(deger, PurePath):  # Windows'ta str() ters eğik çizgi verir; iki biçim de aranır
        yield ad, str(deger)
        if deger.as_posix() != str(deger):
            yield ad, deger.as_posix()
        return
    if isinstance(deger, str):
        yield ad, deger
    elif isinstance(deger, (int, float, Decimal)):
        for metin in _bicimler(deger):
            yield ad, metin
    elif isinstance(deger, dict):
        # Sözlük anahtarı kişisel olabilir (hesap adı gibi): ada yazılmaz, sıra numarası yazılır;
        # anahtarın kendisi de değer olarak aranır
        for i, (anahtar_, x) in enumerate(deger.items()):
            yield from _degerler(f"{ad}[anahtar {i}]", anahtar_, atlanan)
            yield from _degerler(f"{ad}[değer {i}]", x, atlanan)
    elif isinstance(deger, (list, tuple)):
        for i, x in enumerate(deger):
            yield from _degerler(f"{ad}[{i}]", x, atlanan)
    elif isinstance(deger, (set, frozenset)):
        for i, x in enumerate(sorted(deger, key=str)):
            yield from _degerler(f"{ad}{{{i}}}", x, atlanan)
    else:
        atlanan.append(f"{ad} ({type(deger).__name__})")


def yerel_oran(dosya, depo):
    if not os.path.isfile(dosya):
        raise Dogrulanamadi("config_yerel.py yok; uygulanamaz")
    yigin, uyarilar = _sessiz()
    with yigin:
        try:
            g = runpy.run_path(dosya, run_name="config_yerel_denetim")
        except BaseException as hata:  # SystemExit dahil; str(hata) ve traceback değer gösterebilir
            hata_tipi = type(hata).__name__
        else:
            hata_tipi = None
    if hata_tipi:
        raise Dogrulanamadi(f"config_yerel.py çalıştırılamadı: {hata_tipi}")

    degil = (types.ModuleType, types.FunctionType, types.BuiltinFunctionType, type)
    atlanan = []
    tum = {cift for k, v in g.items() if not k.startswith("_") and not isinstance(v, degil)
           for cift in _degerler(k, v, atlanan)}
    ciftler = sorted(c for c in tum if len(c[1]) >= EN_AZ_UZUNLUK)
    # Hiçbir yazılışı aranacak kadar uzun olmayan değişkenler (1000'den küçük tam sayı gibi)
    kisa = len({a for a, _ in tum} - {a for a, _ in ciftler})

    icerikler, acilamayan = _izlenen_dosyalar(depo)
    satirlar = {ad: icerik.decode("utf-8", errors="ignore").splitlines() for ad, icerik in icerikler.items()}

    print(f"taranan dosya sayısı: {len(satirlar)}")
    print(f"açılamayan dosya sayısı: {acilamayan}")
    print(f"kontrol edilen değer sayısı: {len(ciftler)}")
    print(f"kısa olduğu için aranmayan değer sayısı: {kisa}")
    if uyarilar:
        print(f"bastırılan uyarı sayısı: {len(uyarilar)}")
    for a in atlanan:
        print(f"atlandı: {a}")

    eslesme = 0
    for ad in sorted({a for a, _ in ciftler}):
        metinler = [m for a, m in ciftler if a == ad]
        yerler = sorted({f"{f}:{i}" for f, ls in satirlar.items() for i, t in enumerate(ls, 1)
                         if any(m in t for m in metinler)})
        if yerler:
            eslesme += 1
            print(f"EŞLEŞME: {ad} -> {', '.join(yerler)}")

    if eslesme:
        return ESLESME, eslesme
    if acilamayan:
        raise Dogrulanamadi("açılamayan dosya var, tarama eksik")
    if not satirlar:
        raise Dogrulanamadi("taranan dosya yok")
    if not ciftler:
        raise Dogrulanamadi("kontrol edilecek değer yok")
    return GECTI, 0


# ---------------------------------------------------------------------------


def _ayristirici():
    ayristirici = argparse.ArgumentParser(description="Değer yazdırmadan sızıntı kontrolü (denetçi için).")
    alt = ayristirici.add_subparsers(dest="komut", required=True)
    a = alt.add_parser("anahtar", help=".env anahtarı git'e girecek dosyalarda ya da geçmişte geçiyor mu")
    a.add_argument("--env", default=".env")
    a.add_argument("--depo", default=".")
    y = alt.add_parser("yerel-oran", help="config_yerel.py değerleri git'e girecek dosyalarda geçiyor mu")
    y.add_argument("--dosya", default="config_yerel.py")
    y.add_argument("--depo", default=".")
    return ayristirici


def _hook(tip, deger, iz):
    """Beklenmeyen hata yine de buraya gelirse: traceback ve mesaj yok, yalnızca tip adı."""
    print(f"SONUÇ: DOĞRULANAMADI (beklenmeyen {tip.__name__})")
    sys.stdout.flush()
    os._exit(DOGRULANAMADI)  # varsayılan çıkış kodu 1 olurdu; 1 sözleşmede EŞLEŞME demektir


def main(argv=None):
    sys.tracebacklimit = 0
    sys.excepthook = _hook
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    secenekler = _ayristirici().parse_args(argv)
    print(f"denetci_kontrol {secenekler.komut}")
    try:
        if secenekler.komut == "anahtar":
            kod, sayi = anahtar(secenekler.env, secenekler.depo)
        else:
            kod, sayi = yerel_oran(secenekler.dosya, secenekler.depo)
        print("SONUÇ: GEÇTİ (tarama tamamlandı)" if kod == GECTI else f"SONUÇ: EŞLEŞME ({sayi})")
    except Dogrulanamadi as hata:
        kod = DOGRULANAMADI
        print(f"SONUÇ: DOĞRULANAMADI ({hata})")
    except BaseException as hata:  # SystemExit ve KeyboardInterrupt dahil; mesaj değer içerebilir, yazılmaz
        kod = DOGRULANAMADI
        print(f"SONUÇ: DOĞRULANAMADI (beklenmeyen {type(hata).__name__})")
    sys.stdout.flush()
    return kod


if __name__ == "__main__":
    sys.exit(main())
