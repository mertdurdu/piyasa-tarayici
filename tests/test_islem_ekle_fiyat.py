"""D2: 'islem_ekle.py fiyat' özetinde önceki fiyat, tarihi ve oran; oran 5 kattan büyük ya da 1/5 kattan küçükse
UYARI. Yalnızca uyarıdır: onay sorusu ve varsayılan "h" aynı kalır.

Geçici veritabanında, uydurma varlık kodları (AAA, BBB) ve uydurma fiyatlarla çalışır.
"""

import builtins
import io
from contextlib import redirect_stdout

import pytest

import islem_ekle
import portfoy_kayit as pk
import veritabani as vt

E8 = 10**8


@pytest.fixture
def yol(tmp_path):
    yol = str(tmp_path / "t.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.varlik_ekle(b, "AAA", "Uydurma coin A", "kripto", "adet")
        pk.varlik_ekle(b, "BBB", "Uydurma coin B", "kripto", "adet")
    finally:
        b.close()
    return yol


def fiyat_yaz(yol, kod, tarih, fiyat_e8):
    b = vt.baglan(yol)
    try:
        pk.fiyat_ekle(b, kod, tarih, fiyat_e8)
    finally:
        b.close()


def fiyatlar(yol):
    b = vt.baglan(yol)
    try:
        return [tuple(r) for r in b.execute(
            "SELECT v.kod, f.tarih, f.fiyat_e8 FROM fiyatlar f JOIN varliklar v ON v.id = f.varlik_id ORDER BY f.id")]
    finally:
        b.close()


def fiyat_komutu(yol, cevaplar):
    """islem_ekle fiyat komutunu verilen cevaplarla çalıştırır; ekran çıktısını döndürür."""
    girdiler = iter(cevaplar)
    eski = builtins.input
    builtins.input = lambda _soru="": next(girdiler)
    cikti = io.StringIO()
    try:
        with redirect_stdout(cikti):
            islem_ekle.main(["--veritabani", yol, "fiyat"])
    finally:
        builtins.input = eski
    return cikti.getvalue()


def test_onceki_fiyat_yoksa_satir_yazilir(yol):
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "2926", "e"])
    assert "Önceki fiyat yok." in cikti and "UYARI" not in cikti
    assert fiyatlar(yol) == [("AAA", "2026-01-10", 2926 * E8)]


def test_bin_kat_virgul_hatasi_uyarir_ama_yine_onaya_kalir(yol):
    fiyat_yaz(yol, "AAA", "2026-01-05", 2926 * E8)
    once = fiyatlar(yol)
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "2,926", ""])  # boş cevap = varsayılan "h"
    assert "Önceki fiyat: 2.926,00 TL / adet (2026-01-05, kaynak: elle); yeni / önceki = 0,001" in cikti
    assert ("UYARI: Yeni fiyat önceki fiyatın 0,001 katı (5 kattan fazla ya da 1/5 kattan az). Virgül ya da "
            "basamak hatası olabilir: ekrandaki 2.926 (nokta binlik) 2926 yazılır. Emin değilseniz 'h' deyin.") in cikti
    assert "Kaydedilmedi." in cikti and fiyatlar(yol) == once
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "2,926", "e"])
    assert "UYARI" in cikti and "Kaydedildi." in cikti
    assert fiyatlar(yol)[-1] == ("AAA", "2026-01-10", 2926 * E8 // 1000)


def test_on_kat_eksik_hane_uyarir(yol):
    fiyat_yaz(yol, "AAA", "2026-01-05", 2926 * E8)
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "29260", "h"])
    assert "yeni / önceki = 10,00" in cikti and "UYARI: Yeni fiyat önceki fiyatın 10,00 katı" in cikti


@pytest.mark.parametrize("onceki, yeni, uyari", [
    ("100", "500", False),            # tam 5 kat: sınır, uyarı yok
    ("100", "20", False),             # tam 0,2 kat: sınır, uyarı yok
    ("100", "500,00000001", True),    # 5'ten biraz büyük
    ("100", "19,99999999", True),     # 0,2'den biraz küçük
    ("100", "101", False),
])
def test_oran_sinirlari(yol, onceki, yeni, uyari):
    fiyat_yaz(yol, "AAA", "2026-01-05", vt.fiyat_coz(onceki))
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", yeni, "h"])
    assert "Önceki fiyat: 100,00 TL / adet" in cikti
    assert ("UYARI" in cikti) is uyari


def test_karsilastirma_tarihteki_ya_da_onceki_en_yeni_fiyatla_ve_ayni_varlikla(yol):
    fiyat_yaz(yol, "AAA", "2026-01-05", 100 * E8)
    fiyat_yaz(yol, "AAA", "2026-01-20", 100_000 * E8)   # girilen tarihten sonra: kullanılmaz
    fiyat_yaz(yol, "BBB", "2026-01-08", 1 * E8)          # başka varlık: kullanılmaz
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "110", "h"])
    assert "Önceki fiyat: 100,00 TL / adet (2026-01-05, kaynak: elle); yeni / önceki = 1,10" in cikti
    assert "UYARI" not in cikti


def test_girilen_tarihten_once_fiyat_yoksa_onceki_yok(yol):
    fiyat_yaz(yol, "AAA", "2026-01-20", 100 * E8)
    cikti = fiyat_komutu(yol, ["1", "2026-01-10", "1", "h"])
    assert "Önceki fiyat yok." in cikti and "UYARI" not in cikti


@pytest.mark.parametrize("pay, payda, metin", [(1000, 1, "1.000,00"), (1, 1000, "0,001"), (11, 10, "1,10"),
                                                (1, 3, "0,3333"), (2, 3, "0,6667")])
def test_oran_metni(pay, payda, metin):
    from fractions import Fraction
    assert islem_ekle.oran_metni(Fraction(pay, payda)) == metin
