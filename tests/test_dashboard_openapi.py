"""arayuz/openapi.json güncel mi (python openapi_yaz.py ile üretilir; arayüz tipleri bu dosyadan üretilir)."""

import json

import openapi_yaz


def test_openapi_dosyasi_guncel():
    kayitli = json.loads(openapi_yaz.HEDEF.read_text(encoding="utf-8"))
    assert kayitli == openapi_yaz.sema(), "API değişti: 'python openapi_yaz.py' ve 'cd arayuz; npm run tip' çalıştırın"


def test_yalnizca_get_uclari():
    yollar = openapi_yaz.sema()["paths"]
    assert set(yollar) == {"/api/saglik", "/api/genel-bakis", "/api/aylik-seri", "/api/varliklar", "/api/kurallar",
                           "/api/logolar"}
    for yol, yontemler in yollar.items():
        assert set(yontemler) == {"get"}, yol
