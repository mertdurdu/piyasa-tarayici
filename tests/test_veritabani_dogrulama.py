"""veritabani_dogrulama.py'yi (geçici klasörde, uydurma sayılarla çalışır) alt süreçte çalıştırır.

Kontroller pytest'e yeniden yazılmaz; betik kullanıcının elle çalıştırdığı biçimde çalışır.
Alt süreç, conftest.py'nin yönlendirdiği OneDrive ortam değişkenlerini devralır.
"""

import os
import re
import subprocess
import sys

import conftest

# Kontrollerin sessizce azalmasını yakalar; yeni kontrol eklenince güncellenir
BEKLENEN_EN_AZ_KONTROL = 374


def test_veritabani_dogrulama_gecer():
    ortam = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    sonuc = subprocess.run(
        [sys.executable, "-X", "utf8", "veritabani_dogrulama.py"],
        cwd=conftest.KOK, env=ortam, capture_output=True, encoding="utf-8", errors="replace", timeout=600,
    )
    son = "\n".join((sonuc.stdout + sonuc.stderr).splitlines()[-80:])
    assert sonuc.returncode == 0, son
    assert "Tüm doğrulamalar geçti." in sonuc.stdout, son
    eslesme = re.search(r"Toplam (\d+) kontrol: (\d+) TAMAM, (\d+) HATA", sonuc.stdout)
    assert eslesme, son
    toplam, tamam, hata = map(int, eslesme.groups())
    assert hata == 0 and tamam == toplam, son
    assert toplam >= BEKLENEN_EN_AZ_KONTROL, f"{toplam} kontrol; en az {BEKLENEN_EN_AZ_KONTROL} bekleniyordu"
