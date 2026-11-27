"""requirements-kilit.txt: doğrudan bağımlılıklar kilitte aynı sürümle durur, kilitteki her satır sabittir."""

import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
SATIR = re.compile(r"^([A-Za-z0-9._-]+)==([^\s;]+)(\s*;\s*.+)?$")


def ad(metin):
    return re.sub(r"[-_.]+", "-", metin).lower()


def sabitler(dosya):
    sonuc = {}
    for satir in (KOK / dosya).read_text(encoding="utf-8").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or satir.startswith("-r "):
            continue
        eslesme = SATIR.match(satir)
        assert eslesme, f"{dosya}: sabit olmayan satır: {satir}"
        sonuc[ad(eslesme.group(1))] = eslesme.group(2)
    return sonuc


def test_dogrudan_bagimliliklar_kilitte():
    kilit = sabitler("requirements-kilit.txt")
    for dosya in ("requirements.txt", "requirements-dev.txt"):
        for paket, surum in sabitler(dosya).items():
            assert kilit.get(paket) == surum, f"{dosya}: {paket}=={surum} kilitte yok ya da farklı"
