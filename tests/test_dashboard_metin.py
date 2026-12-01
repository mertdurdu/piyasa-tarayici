"""Güvenlik ağı: dashboard API'sinin görünen metinlerinde ham kod, ayar adı ve kod içeren komut yok (TASARIM.md "Hesap
ve metin kuralı").

Dört uydurma demo durumu (hepsi geçici klasörde): varsayılan, kısa, kısa + tamponsuz ve "hedefsiz" (varsayılan demo,
acil durum kovasının hedefi kaldırılmış). Her durumda bütün /api/* uçları (Genel Bakış her dönem seçeneğiyle) alınır
ve JSON'daki her metin değeri gezilir. Yeni bir metin alanı eklenirse kendiliğinden taranır.

Kimlik alanları (değeri bir kod olan alanlar; arayüz onları ekrana yazmaz, ada çevirir) atlanır. Liste aşağıda açıkça
yazılıdır: yeni bir kimlik alanı eklenirse test kırmızı olur ve alan buraya bilerek eklenir.

Bakiyesi sıfır satırlar (`sifir_bakiye: true`) atlanır: arayüz onları hiçbir düzeyde göstermez (Varliklar.tsx
`gorunurler`). Kısa senaryoda böyle bir hesabın okunur adı son çare olarak hesap kodunu taşır
(`okunur_hesap_adlari`); ekranda görünmediği için bu testin konusu değil.

Yasak desenler:
- Veritabanından okunan kova, ayak, kurum, hesap ve varlık kodları (sözcük sınırı, büyük/küçük harf duyarlı) ve
  DAGITILMAMIS.
- Ayar adı deseni (NAKIT_TAMPONU_TL, DASHBOARD_FIYAT_ESKI_GUN ...).
- Betik adı (islem_ekle.py ...). İstisna: KOMUT_IPUCLARI'ndaki komut ipuçları (TASARIM.md: betik adından oluşan komut
  ipucu ham kod sayılmaz). Yalnızca betik adı deseninden muaftır; kod ve alt komut desenleri bütün metinde aranır.
- islem_ekle.py alt komut adları. Yalnızca tireli adlar (kova-hedef, vade-ac ...) denetlenir: tek sözcüklü adlar
  ("fiyat", "liste", "aktar" ...) Türkçe sözcüklerle aynıdır; komut olarak yazılırlarsa betik adı deseni yakalar.

İzin verilen istisnalar (açık liste, başka istisna yok):
- "TL": varlık kodu aynı zamanda para birimi ("TL mevduat", "Ekim TL'siyle").
- "vadesiz": demo hesap kodu Türkçe sözcükle aynı ("vadesiz hesap" hesap türü adı).
"""

import re

import pytest
from fastapi.testclient import TestClient

import dashboard_api as api
import demo_veri
import islem_ekle
import portfoy_kayit as pk
import veritabani as vt
import yedek_ortak as yo
from conftest import DEMO_BUGUN
from test_dashboard_kisa import KISA_BUGUN

TEMEL = "http://127.0.0.1:8765"

KIMLIK_ALANLARI = frozenset({
    "kod", "ayak", "en_eksik_ayak", "en_eksik_ayaklar", "donem", "varsayilan_donem", "isaret", "durum", "kaynak",
    "kurum", "varlik", "tur", "turler", "yon", "birim", "veritabani", "son_ay", "tufe_son_ay",
})
ISTISNALAR = frozenset({"TL", "vadesiz"})
DONEMLER = (None, "ay", "ceyrek", "yil", "acilis")

AYAR_ADI = re.compile(r"\b[A-Z][A-Z0-9]*(_[A-Z0-9]+)+\b")
BETIK_ADI = re.compile(r"\b\w+\.py\b")
# Ekrana yazılabilen komut ipuçları (açık liste): yedek ve TÜFE uyarıları. İçlerinde kod yok (test aşağıda).
KOMUT_IPUCLARI = (api.YEDEK_AL_KOMUTU, api.TUFE_GUNCELLE_KOMUTU)
DURUMLAR = ("varsayilan", "kisa", "kisa_tamponsuz", "hedefsiz")


def _durum_kur(klasor, ad):
    """Uydurma demo durumu; (DemoYollari, bugün)."""
    if ad == "varsayilan":
        return demo_veri.demo_olustur(str(klasor), bugun=DEMO_BUGUN), DEMO_BUGUN
    if ad == "kisa":
        return demo_veri.demo_olustur(str(klasor), bugun=KISA_BUGUN, senaryo="kisa"), KISA_BUGUN
    if ad == "kisa_tamponsuz":
        return demo_veri.demo_olustur(str(klasor), bugun=KISA_BUGUN, senaryo="kisa", tampon=False), KISA_BUGUN
    yollar = demo_veri.demo_olustur(str(klasor), bugun=DEMO_BUGUN)
    b = vt.baglan(yollar.vt_yolu)
    try:
        pk.kova_hedef_belirle(b, "ACIL", None)
    finally:
        b.close()
    return yollar, DEMO_BUGUN


def _kodlar(vt_yolu):
    """Veritabanındaki kova, ayak, kurum, hesap ve varlık kodları (istisnalar hariç) + DAGITILMAMIS."""
    b = yo.okuma_baglantisi(vt_yolu)
    try:
        kodlar = {"DAGITILMAMIS"}
        for sorgu in ("SELECT kod FROM kovalar", "SELECT kod FROM ayaklar", "SELECT kod FROM kurumlar",
                      "SELECT kod FROM hesaplar", "SELECT kod FROM varliklar"):
            kodlar.update(r[0] for r in b.execute(sorgu).fetchall())
    finally:
        b.close()
    return kodlar - ISTISNALAR


def _yasak_desenler(kodlar):
    desenler = [(f"kod {k}", re.compile(rf"(?<!\w){re.escape(k)}(?!\w)")) for k in sorted(kodlar)]
    desenler += [(f"komut {k}", re.compile(rf"(?<![\w-]){re.escape(k)}(?![\w-])"))
                 for k in sorted(islem_ekle.KOMUTLAR) if "-" in k]
    return desenler + [("ayar adı", AYAR_ADI), ("betik adı", BETIK_ADI)]


def _ipucusuz(metin):
    """Metinden izin verilen komut ipuçlarını çıkarır (yalnızca betik adı deseni için)."""
    for komut in KOMUT_IPUCLARI:
        metin = metin.replace(komut, "")
    return metin


def _ihlaller(metin, desenler):
    """Metindeki yasak desenler: betik adı izinli ipuçları çıkarılınca, diğerleri bütün metinde aranır."""
    return [ne for ne, desen in desenler
            if desen.search(_ipucusuz(metin) if desen is BETIK_ADI else metin)]


def _metinler(deger, yol=""):
    """JSON'daki (yol, metin) çiftleri; kimlik alanları ve bakiyesi sıfır (ekranda gösterilmeyen) satırlar atlanır."""
    if isinstance(deger, dict):
        if deger.get("sifir_bakiye") is True:
            return
        for anahtar, alt in deger.items():
            if anahtar in KIMLIK_ALANLARI:
                continue
            yield from _metinler(alt, f"{yol}.{anahtar}")
    elif isinstance(deger, list):
        for i, alt in enumerate(deger):
            yield from _metinler(alt, f"{yol}[{i}]")
    elif isinstance(deger, str):
        yield yol, deger


def _yanitlar(istemci):
    adresler = [f"/api/genel-bakis?donem={d}" if d else "/api/genel-bakis" for d in DONEMLER]
    adresler += ["/api/saglik", "/api/aylik-seri", "/api/varliklar", "/api/kurallar", "/api/logolar"]
    for adres in adresler:
        yanit = istemci.get(adres)
        assert yanit.status_code == 200, adres
        yield adres, yanit.json()


@pytest.fixture(scope="module", params=DURUMLAR)
def durum(request, tmp_path_factory):
    yollar, bugun = _durum_kur(tmp_path_factory.mktemp(f"metin_{request.param}"), request.param)
    ayar = api.Ayar(vt_yolu=yollar.vt_yolu, tufe_yolu=yollar.tufe_yolu, tampon_kurus=yollar.tampon_kurus,
                    demo=True, arayuz_klasoru=None, bugun=lambda: bugun)
    return request.param, yollar, TestClient(api.uygulama_olustur(ayar), base_url=TEMEL)


def test_gorunen_metinde_ham_kod_ayar_adi_ve_komut_yok(durum):
    _ad, yollar, istemci = durum
    desenler = _yasak_desenler(_kodlar(yollar.vt_yolu))
    bulunan = []
    taranan = 0
    for adres, govde in _yanitlar(istemci):
        for yol, metin in _metinler(govde):
            taranan += 1
            bulunan += [f"{adres} {yol}: {ne} -> {metin!r}" for ne in _ihlaller(metin, desenler)]
    assert taranan > 100  # tarama gerçekten metin buldu
    assert bulunan == []


def test_komut_ipucu_kurali():
    """Betik adından oluşan komut ipucu geçer; kod ya da alt komut içeren komut ve başka betik adı geçmez."""
    desenler = _yasak_desenler({"ACIL", "STRATEJI"})
    assert _ihlaller(f"Son yedek 40 gün önce; '{api.YEDEK_AL_KOMUTU}' ile yedek alın.", desenler) == []
    assert _ihlaller(f"TÜFE güncel değil ('{api.TUFE_GUNCELLE_KOMUTU}').", desenler) == []
    assert _ihlaller("('python islem_ekle.py kova-hedef ACIL <tutar>')", desenler) == [
        "kod ACIL", "komut kova-hedef", "betik adı"]
    assert _ihlaller(f"'{api.YEDEK_AL_KOMUTU} STRATEJI'", desenler) == ["kod STRATEJI"]
    for komut in KOMUT_IPUCLARI:
        assert not AYAR_ADI.search(komut) and not any(c.isupper() for c in komut)


def test_hedefsiz_acil_uyarisi_komutsuz_ve_readme_basligina_yonlendirir(tmp_path):
    yollar, bugun = _durum_kur(tmp_path, "hedefsiz")
    ayar = api.Ayar(vt_yolu=yollar.vt_yolu, tufe_yolu=yollar.tufe_yolu, tampon_kurus=yollar.tampon_kurus,
                    demo=True, arayuz_klasoru=None, bugun=lambda: bugun)
    g = TestClient(api.uygulama_olustur(ayar), base_url=TEMEL).get("/api/genel-bakis").json()
    assert api.ACIL_HEDEFSIZ_UYARISI in g["uyarilar"]
    assert "README" in api.ACIL_HEDEFSIZ_UYARISI and "İşlem veritabanı → Kurulum ve kullanım" in api.ACIL_HEDEFSIZ_UYARISI


def test_readme_yonlendirilen_baslik_var():
    """Uyarının yönlendirdiği README başlıkları gerçekten var ve komut o bölümde."""
    from conftest import KOK

    satirlar = (KOK / "README.md").read_text(encoding="utf-8").splitlines()
    ust = satirlar.index("## İşlem veritabanı")
    alt = satirlar.index("### Kurulum ve kullanım", ust)
    sonraki = next(i for i in range(alt + 1, len(satirlar)) if satirlar[i].startswith("## ")
                   or satirlar[i].startswith("### "))
    assert any("kova-hedef ACIL" in s for s in satirlar[alt:sonraki])
