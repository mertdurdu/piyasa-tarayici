"""Dashboard API'sinin OpenAPI şemasını sunucu açmadan dosyaya yazar (arayuz/openapi.json).

Arayüzün TypeScript tipleri bu dosyadan üretilir (cd arayuz; npm run tip). API değişince ikisi birlikte
güncellenir; tests/test_dashboard_openapi.py ve CI'daki tip kontrolü eskimiş dosyayı yakalar.

Kullanım: python openapi_yaz.py
"""

import json
from pathlib import Path

import dashboard_api as api

HEDEF = Path(__file__).resolve().parent / "arayuz" / "openapi.json"


def sema():
    """Uygulamanın OpenAPI şeması (veritabanına bağlanmaz)."""
    return api.uygulama_olustur(api.Ayar(vt_yolu="", arayuz_klasoru=None)).openapi()


def metin():
    return json.dumps(sema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main():
    HEDEF.write_text(metin(), encoding="utf-8", newline="\n")
    print(f"Yazıldı: {HEDEF.relative_to(HEDEF.parent.parent)}")


if __name__ == "__main__":
    main()
