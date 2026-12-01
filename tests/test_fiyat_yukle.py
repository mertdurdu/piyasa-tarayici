"""Toplu fiyat yükleme (portfoy_kayit.fiyatlari_yukle), piyasa kodları, fiyat önceliği ve fiyat_yukle.py komutu.

Geçici veritabanında, uydurma varlık kodları ve sayılarla çalışır.

Özellikler:
h4: Rastgele bir kayıt listesi iki kez yüklenince ikinci yüklemede yazılan 0 olur ve döküm değişmez.
h5: Rastgele bir kaydın değeri değiştirilip yeniden yüklenince FiyatCakismasi verilir ve döküm hiç değişmez.
"""

import builtins
import io
import os
import re
import shutil
import tempfile
import uuid
from contextlib import redirect_stdout
from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

import conftest
import fiyat_yukle
import islem_ekle
import portfoy_durum as pdurum
import portfoy_kayit as pk
import veritabani as vt
from portfoy_kayit import Bacak, PiyasaFiyati

BUGUN = date(2026, 11, 19)
UYDURMA = os.path.join(conftest.KOK, "tests", "veri", "tefas_uydurma.csv")


def _kur(yol):
    vt.kur(yol)
    b = vt.baglan(yol)
    for kod, ad, tur, birim in [("FON_A", "Uydurma fon A", "fon", "pay"), ("FON_B", "Uydurma fon B", "fon", "pay"),
                                ("FON_C", "Uydurma fon C", "fon", "pay"), ("FON_D", "Uydurma fon D", "fon", "pay"),
                                ("COIN_A", "Uydurma coin A", "kripto", "adet")]:
        pk.varlik_ekle(b, kod, ad, tur, birim)
    return b


@pytest.fixture
def b(tmp_path):
    baglanti = _kur(str(tmp_path / "t.db"))
    yield baglanti
    baglanti.close()


def vid(baglanti, kod):
    return pk.varlik_getir(baglanti, kod)["id"]


def pf(baglanti, kod, tarih, fiyat_e8, ayrinti="uydurma"):
    return PiyasaFiyati(vid(baglanti, kod), tarih, fiyat_e8, ayrinti)


def dokum(baglanti):
    return list(baglanti.iterdump())


def yukle(baglanti, fiyatlar, **ek):
    return pk.fiyatlari_yukle(baglanti, "tefas_dosya", fiyatlar, bugun=BUGUN, **ek)


SHA = "a" * 64


# ---------------------------------------------------------------------------
# fiyatlari_yukle
# ---------------------------------------------------------------------------


def test_yazar_tekrarda_atlar(b):
    fiyatlar = [pf(b, "FON_A", "2026-11-02", 150_000_000), pf(b, "FON_A", "2026-11-03", 151_000_000)]
    ozet = yukle(b, fiyatlar, dosya_sha256=SHA)
    assert len(ozet.yazilan) == 2 and not ozet.ayni and not ozet.cakisan
    once = dokum(b)
    ozet = yukle(b, fiyatlar, dosya_sha256="b" * 64)
    assert not ozet.yazilan and len(ozet.ayni) == 2
    assert dokum(b) == once, "tekrar yükleme hiçbir şeyi değiştirmemeli (dosya_sha256 dahil)"
    satirlar = b.execute("SELECT kaynak, dosya_sha256, kaynak_ayrinti FROM fiyatlar ORDER BY id").fetchall()
    assert [tuple(r) for r in satirlar] == [("tefas_dosya", SHA, "uydurma")] * 2


def test_cakismada_hicbiri_yazilmaz(b):
    yukle(b, [pf(b, "FON_A", "2026-11-02", 150_000_000)])
    once = dokum(b)
    no = b.execute("SELECT id FROM fiyatlar").fetchone()[0]
    yeni = [pf(b, "FON_A", "2026-11-03", 151_000_000), pf(b, "FON_A", "2026-11-02", 150_000_001)]
    with pytest.raises(pk.FiyatCakismasi) as hata:
        yukle(b, yeni)
    mesaj = str(hata.value)
    assert "hiçbir şey yazılmadı" in mesaj and f"fiyat-sil {no}" in mesaj
    assert "1,50000001" in mesaj and "1,50" in mesaj and "FON_A 2026-11-02" in mesaj
    assert len(hata.value.cakisanlar) == 1
    assert dokum(b) == once


def test_tek_islem_veritabani_hatasinda_hepsi_geri_alinir(b):
    # Geçici tetikleyici ikinci kaydı veritabanı düzeyinde reddeder; birinci kayıt da yazılmamalı
    b.execute("CREATE TEMP TRIGGER deneme_red BEFORE INSERT ON fiyatlar WHEN NEW.tarih = '2026-11-03' "
              "BEGIN SELECT RAISE(ABORT, 'deneme reddi'); END")
    once = dokum(b)
    with pytest.raises(Exception, match="deneme reddi"):
        yukle(b, [pf(b, "FON_A", "2026-11-02", 1), pf(b, "FON_A", "2026-11-03", 2)])
    assert dokum(b) == once and b.execute("SELECT COUNT(*) FROM fiyatlar").fetchone()[0] == 0


def test_kuru_yazmaz(b):
    once = dokum(b)
    ozet = yukle(b, [pf(b, "FON_A", "2026-11-02", 1)], kuru=True)
    assert len(ozet.yazilan) == 1 and dokum(b) == once


@pytest.mark.parametrize("fiyatlar, icerik", [
    (lambda b: [pf(b, "FON_A", "2026-11-20", 1)], "gelecek tarihli"),
    (lambda b: [pf(b, "COIN_A", "2026-11-02", 1)], "yalnızca fon"),
    (lambda b: [pf(b, "FON_A", "2026-11-02", 1), pf(b, "FON_A", "2026-11-02", 2)], "iki kez"),
    (lambda b: [pf(b, "FON_A", "2026-11-02", 0)], "pozitif"),
    (lambda b: [pf(b, "FON_A", " 2026-11-02", 1)], "boşluksuz"),
    (lambda b: [PiyasaFiyati(9999, "2026-11-02", 1, "x")], "bulunamadı"),
])
def test_gecersiz_kayit_reddedilir(b, fiyatlar, icerik):
    once = dokum(b)
    with pytest.raises(pk.KayitHatasi, match=icerik):
        yukle(b, fiyatlar(b))
    assert dokum(b) == once


def test_kaynak_ve_sha_denetlenir(b):
    with pytest.raises(pk.KayitHatasi, match="kaynağı"):
        pk.fiyatlari_yukle(b, "elle", [], bugun=BUGUN)
    with pytest.raises(pk.KayitHatasi, match="SHA-256"):
        yukle(b, [], dosya_sha256="ABC")


def test_ayni_gun_elle_fiyat_bilgi_olur(b):
    pk.fiyat_ekle(b, "FON_A", "2026-11-02", 140_000_000, bugun=BUGUN)
    ozet = yukle(b, [pf(b, "FON_A", "2026-11-02", 150_000_000)])
    assert len(ozet.yazilan) == 1 and not ozet.cakisan
    assert [(u["kaynak"], u["kaynak_fiyat_e8"]) for u in ozet.ustun_kaynak] == [("elle", 140_000_000)]
    assert pdurum.fiyat_sec(b, vid(b, "FON_A"), "2026-11-02")["kaynak"] == "elle"


# ---------------------------------------------------------------------------
# Öncelik
# ---------------------------------------------------------------------------


def test_oncelik_sabiti_kaynak_listesiyle_ayni():
    sira = re.findall(r"WHEN '([a-z_]+)' THEN ([0-9]+)", vt.FIYAT_ONCELIGI_SQL)
    assert sira == [(k, str(i)) for i, k in enumerate(vt.FIYAT_KAYNAKLARI)]
    assert vt.FIYAT_KAYNAKLARI == ("elle", "tefas_dosya", "binance", "evds")


def test_fiyat_sec_ayni_gun_onceligi(b):
    a = vid(b, "FON_A")
    zaman = vt.utc_simdi()
    for i, kaynak in enumerate(("evds", "binance", "tefas_dosya", "elle")):
        b.execute("INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, ?, ?)",
                  (a, "2026-11-02", 100 + i, kaynak, zaman))
    sira = []
    for _ in range(4):
        secilen = pdurum.fiyat_sec(b, a, "2026-11-02")
        sira.append(secilen["kaynak"])
        b.execute("DELETE FROM fiyatlar WHERE varlik_id = ? AND kaynak = ?", (a, secilen["kaynak"]))
    assert sira == ["elle", "tefas_dosya", "binance", "evds"]


def test_daha_yeni_tarihli_binance_eski_elle_fiyatin_onune_gecer(b):
    a = vid(b, "COIN_A")
    pk.fiyat_ekle(b, "COIN_A", "2026-11-01", 5, bugun=BUGUN)
    b.execute("INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, ?, ?)",
              (a, "2026-11-02", 7, "binance", vt.utc_simdi()))
    assert tuple(pdurum.fiyat_sec(b, a, "2026-11-05")) == (7, "2026-11-02", "binance")


# ---------------------------------------------------------------------------
# Piyasa kodları ve miktar ölçütü
# ---------------------------------------------------------------------------


def test_piyasa_kodu_yaz_degistir_kaldir(b):
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    pk.piyasa_kodu_belirle(b, "COIN_A", "AAA")
    assert [tuple(r) for r in pk.piyasa_kodlari(b, "tefas_dosya")] == [(vid(b, "FON_A"), "FON_A", "FFF")]
    assert [r["kod"] for r in pk.piyasa_kodlari(b, "binance")] == ["AAA"]
    pk.piyasa_kodu_belirle(b, "FON_A", "GGG")
    assert [r["kod"] for r in pk.piyasa_kodlari(b, "tefas_dosya")] == ["GGG"]
    pk.piyasa_kodu_belirle(b, "FON_A", None)
    assert pk.piyasa_kodlari(b, "tefas_dosya") == []


@pytest.mark.parametrize("varlik, kod, icerik", [
    ("FON_A", "ff", "3 karakter"),
    ("FON_A", "FFFF", "3 karakter"),
    ("FON_A", "FİF", "büyük harf"),
    ("FON_A", "F٣F", "büyük harf"),
    ("COIN_A", "a", "2-20"),
    ("COIN_A", "aaa", "2-20"),
    ("gram_altin", "XAU", "yalnızca fon ve kripto"),
    ("TL", "TRY", "yalnızca fon ve kripto"),
])
def test_piyasa_kodu_reddedilir(b, varlik, kod, icerik):
    with pytest.raises(pk.KayitHatasi, match=icerik):
        pk.piyasa_kodu_belirle(b, varlik, kod)


def test_ayni_kod_iki_varliga_baglanamaz(b):
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    with pytest.raises(pk.KayitHatasi, match="zaten FON_A"):
        pk.piyasa_kodu_belirle(b, "FON_B", "FFF")
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")  # aynı varlığa yeniden yazmak serbest


def islemli_senaryo(b):
    """FON_A elde (10 pay), FON_B alınıp tamamı satıldı (0 pay), FON_C'nin hesabı var ama işlemi yok, FON_D hesapsız."""
    pk.kurum_ekle(b, "banka_x", "Banka X")
    pk.hesap_ekle(b, "x_tl", "banka_x", "TL", None, "vadesiz", "2026-10-01", bugun=BUGUN)
    for hesap, varlik in [("x_fon_a", "FON_A"), ("x_fon_b", "FON_B"), ("x_fon_c", "FON_C")]:
        pk.hesap_ekle(b, hesap, "banka_x", varlik, "PLAN_DISI", "fon", "2026-10-01", bugun=BUGUN)
    pay = 10**8
    pk.islem_kaydet(b, "2026-10-01", "ACILIS", [Bacak("x_fon_a", 10 * pay), Bacak("x_fon_b", 5 * pay)], bugun=BUGUN)
    pk.islem_kaydet(b, "2026-10-15", "SATIS", [Bacak("x_fon_b", -5 * pay, 100_000),
                                               Bacak("x_tl", 100_000 * vt.KURUS_BASINA_MIKTAR)],
                    "kendi_kararim", bugun=BUGUN)


def test_eslenmemis_uyarisi_miktari_sifirdan_buyuk_olana_cikar(b):
    islemli_senaryo(b)
    assert pk.eslenmemis_varliklar(b, "tefas_dosya", "2026-11-19") == ["FON_A"]
    assert pk.eslenmemis_varliklar(b, "tefas_dosya", "2026-10-10") == ["FON_A", "FON_B"]
    assert pk.eslenmemis_varliklar(b, "binance", "2026-11-19") == []
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    assert pk.eslenmemis_varliklar(b, "tefas_dosya", "2026-11-19") == []


def test_eslenmis_ama_miktari_sifir_varligin_fiyati_yine_yazilir(b):
    islemli_senaryo(b)
    pk.piyasa_kodu_belirle(b, "FON_B", "GGG")
    assert pk.varlik_miktari(b, vid(b, "FON_B"), "2026-11-19") == 0
    cikti = calistir(b, ["tefas", UYDURMA], ["e"])
    assert "Kaydedildi: 3 fiyat yazıldı" in cikti
    assert "Uyarı: FON_A (fon) varlığının TEFAS kodu tanımlı değil" in cikti
    assert "Eşlenen fonlar: GGG -> FON_B" in cikti
    assert "Uyarı: FON_B" not in cikti and "Uyarı: FON_C" not in cikti and "Uyarı: FON_D" not in cikti
    assert b.execute("SELECT COUNT(*) FROM fiyatlar WHERE varlik_id = ?", (vid(b, "FON_B"),)).fetchone()[0] == 3


# ---------------------------------------------------------------------------
# fiyat_yukle.py komutu
# ---------------------------------------------------------------------------


def calistir(b, argv, cevaplar, beklenen_kod=None):
    """fiyat_yukle.main'i aynı veritabanı dosyasıyla çalıştırır; ekran çıktısını döndürür."""
    yol = b.execute("PRAGMA database_list").fetchone()["file"]
    girdiler = iter(cevaplar)
    eski_input = builtins.input
    builtins.input = lambda _soru="": next(girdiler)
    cikti = io.StringIO()
    kod = 0
    try:
        with redirect_stdout(cikti):
            fiyat_yukle.main(["--veritabani", yol] + argv, bugun=BUGUN)
    except SystemExit as cikis:
        kod = cikis.code
    finally:
        builtins.input = eski_input
    if beklenen_kod is not None:
        assert kod == beklenen_kod, cikti.getvalue()
    return cikti.getvalue()


def test_komut_kuru_onay_hayir_ve_evet(b):
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    once = dokum(b)
    cikti = calistir(b, ["tefas", UYDURMA, "--kuru"], [], beklenen_kod=0)
    assert "Yazılacak: 3" in cikti and "Kuru çalıştırma: hiçbir şey yazılmadı." in cikti
    assert "Eşlenen fonlar: FFF -> FON_A" in cikti and "fiyatı sıfır olan satır 3" in cikti
    assert dokum(b) == once
    cikti = calistir(b, ["tefas", UYDURMA], ["h"], beklenen_kod=0)
    assert "Kaydedilmedi." in cikti and dokum(b) == once
    cikti = calistir(b, ["tefas", UYDURMA], ["e"], beklenen_kod=0)
    assert "Kaydedildi: 3 fiyat yazıldı, 0 atlandı." in cikti
    cikti = calistir(b, ["tefas", UYDURMA], [], beklenen_kod=4)
    assert "Aynı değerle zaten var (atlanacak): 3" in cikti and "Yazılacak yeni fiyat yok." in cikti


def test_komut_hata_cikis_kodu_1_traceback_yok(b, tmp_path):
    bozuk = tmp_path / "bozuk.csv"
    with open(UYDURMA, "rb") as f:
        bozuk.write_bytes(f.read().replace(b'"1,234567"', b'"1.234567"'))
    cikti = calistir(b, ["tefas", str(bozuk)], [], beklenen_kod=1)
    assert "[HATA] Satır 5, Fiyat" in cikti and "Hiçbir şey yazılmadı." in cikti and "Traceback" not in cikti
    pk.piyasa_kodu_belirle(b, "FON_A", "HHH")
    cikti = calistir(b, ["tefas", UYDURMA], [], beklenen_kod=1)
    assert "fiyat sıfır" in cikti


def test_komut_cakisma(b):
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    pk.fiyatlari_yukle(b, "tefas_dosya", [pf(b, "FON_A", "2026-10-02", 1)], bugun=BUGUN)
    once = dokum(b)
    cikti = calistir(b, ["tefas", UYDURMA], ["e"], beklenen_kod=1)
    assert "1 fiyat veritabanındakinden farklı; hiçbir şey yazılmadı." in cikti and "fiyat-sil" in cikti
    assert dokum(b) == once


def test_piyasa_kodu_komutu(b):
    yol = b.execute("PRAGMA database_list").fetchone()["file"]
    secenekler = [r["kod"] for r in b.execute(
        "SELECT kod FROM varliklar WHERE tur IN ('fon', 'kripto') ORDER BY kod")]
    no = str(secenekler.index("FON_C") + 1)

    def komut(cevaplar):
        girdiler = iter(cevaplar)
        eski_input = builtins.input
        builtins.input = lambda _soru="": next(girdiler)
        cikti = io.StringIO()
        try:
            with redirect_stdout(cikti):
                islem_ekle.main(["--veritabani", yol, "piyasa-kodu"])
        finally:
            builtins.input = eski_input
        return cikti.getvalue()

    # Varsayılan (boş cevap): varlık kodunun büyük harfli hali; FON_C 3 karakter değil -> hata, sonra FFC
    cikti = komut([no, "", "FFC", "e"])
    assert "Kaydedildi." in cikti and "3 karakter" in cikti
    assert [r["kod"] for r in pk.piyasa_kodlari(b, "tefas_dosya")] == ["FFC"]
    assert "Değişiklik yok." in komut([no, ""])
    assert "Kaydedilmedi." in komut([no, "-", "h"])
    komut([no, "-", "e"])
    assert pk.piyasa_kodlari(b, "tefas_dosya") == []


# ---------------------------------------------------------------------------
# Hypothesis: tekrar yükleme ve çakışmada geri alma
# ---------------------------------------------------------------------------

_SABLON = {}


def _sablon():
    """Varlıkları eklenmiş şablon veritabanı (bir kez kurulur, her örnek kopyasıyla çalışır)."""
    if "yol" not in _SABLON:
        klasor = tempfile.mkdtemp(prefix="sablon_", dir=conftest.OTURUM_KLASORU)
        yol = os.path.join(klasor, "sablon.db")
        _kur(yol).close()
        _SABLON["yol"] = yol
    yol = os.path.join(os.path.dirname(_SABLON["yol"]), f"{uuid.uuid4().hex}.db")
    shutil.copyfile(_SABLON["yol"], yol)
    return yol


KAYITLAR = st.lists(st.tuples(st.sampled_from(["FON_A", "FON_B"]), st.integers(0, 300),
                              st.integers(1, 10**15)), min_size=1, max_size=15, unique_by=lambda k: (k[0], k[1]))


def _fiyatlar(b, kayitlar):
    return [pf(b, kod, (date(2026, 1, 1) + timedelta(days=gun)).isoformat(), fiyat) for kod, gun, fiyat in kayitlar]


@given(KAYITLAR)
def test_h4_tekrar_yukleme_idempotent(kayitlar):
    yol = _sablon()
    b = vt.baglan(yol)
    try:
        fiyatlar = _fiyatlar(b, kayitlar)
        ilk = yukle(b, fiyatlar)
        once = dokum(b)
        ikinci = yukle(b, fiyatlar)
        assert len(ilk.yazilan) == len(kayitlar) and not ikinci.yazilan and len(ikinci.ayni) == len(kayitlar)
        assert dokum(b) == once
    finally:
        b.close()


@given(KAYITLAR, st.data())
def test_h5_cakismada_dokum_degismez(kayitlar, data):
    yol = _sablon()
    b = vt.baglan(yol)
    try:
        yukle(b, _fiyatlar(b, kayitlar))
        once = dokum(b)
        i = data.draw(st.integers(0, len(kayitlar) - 1), label="değişen")
        degisen = list(kayitlar)
        kod, gun, fiyat = degisen[i]
        degisen[i] = (kod, gun, fiyat + data.draw(st.integers(1, 10**6), label="fark"))
        with pytest.raises(pk.FiyatCakismasi):
            yukle(b, _fiyatlar(b, degisen))
        assert dokum(b) == once
    finally:
        b.close()


# ---------------------------------------------------------------------------
# D3: çıkış kodları 0 / 1 / 3 / 4 (kuru ve gerçek çalıştırmada aynı)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("uyari, yazilacak, kod", [(0, 1, 0), (0, 0, 4), (1, 0, 3), (2, 5, 3)])
def test_d3_cikis_kodu_kurali(uyari, yazilacak, kod):
    assert fiyat_yukle.cikis_kodu(uyari, yazilacak) == kod


@pytest.mark.parametrize("kuru", [True, False])
def test_d3_uyarisiz_yazilacak_var_0_guncel_4(b, kuru):
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")
    ek, cevap = (["--kuru"], []) if kuru else ([], ["h"])
    cikti = calistir(b, ["tefas", UYDURMA, *ek], cevap, beklenen_kod=0)
    assert "Uyarı:" not in cikti and "Yazılacak: 3" in cikti
    pk.fiyatlari_yukle(b, "tefas_dosya", [pf(b, "FON_A", t, f) for t, f in
                                          [("2026-10-01", 123_456_700), ("2026-10-02", 124_706_700),
                                           ("2026-10-05", 125_956_700)]], bugun=BUGUN)
    cikti = calistir(b, ["tefas", UYDURMA, *ek], [], beklenen_kod=4)
    assert "Yazılacak: 0" in cikti and "Uyarı:" not in cikti


@pytest.mark.parametrize("kuru", [True, False])
def test_d3_eslenen_fon_yok_3(b, kuru):
    cikti = calistir(b, ["tefas", UYDURMA, *(["--kuru"] if kuru else [])], [], beklenen_kod=3)
    assert "Uyarı: Eşlenen fon yok." in cikti and "Yazılacak: 0" in cikti


def test_d3_eslenmemis_elde_fon_3_onayla_yazilir_kod_yine_3(b):
    islemli_senaryo(b)                      # FON_A elde, eşlenmemiş
    pk.piyasa_kodu_belirle(b, "FON_B", "GGG")
    cikti = calistir(b, ["tefas", UYDURMA, "--kuru"], [], beklenen_kod=3)
    assert "Uyarı: FON_A (fon) varlığının TEFAS kodu tanımlı değil" in cikti
    once = dokum(b)
    cikti = calistir(b, ["tefas", UYDURMA], ["h"], beklenen_kod=3)   # ret kodu değiştirmez
    assert "Kaydedilmedi." in cikti and dokum(b) == once
    cikti = calistir(b, ["tefas", UYDURMA], ["e"], beklenen_kod=3)
    assert "Kaydedildi: 3 fiyat yazıldı" in cikti


def test_d3_eslenen_fon_dosyada_yok_3(b):
    islemli_senaryo(b)
    pk.piyasa_kodu_belirle(b, "FON_A", "ZZZ")  # elde, dosyada yok
    cikti = calistir(b, ["tefas", UYDURMA, "--kuru"], [], beklenen_kod=3)
    assert "Uyarı: ZZZ kodlu fon (FON_A) dosyada yok" in cikti


def test_d3_pay_sifir_tutarlilik_uyarisi_3(b, tmp_path):
    dosya = tmp_path / "pay_sifir.csv"
    with open(UYDURMA, "rb") as f:
        dosya.write_bytes(f.read().replace(b'"25,5",250000.00,45,"6375000,00"', b'"25,5",0.00,45,"6375000,00"'))
    pk.piyasa_kodu_belirle(b, "FON_A", "GGG")
    cikti = calistir(b, ["tefas", str(dosya), "--kuru"], [], beklenen_kod=3)
    assert "Uyarı: GGG 2026-10-01: pay sayısı ya da toplam değer sıfır" in cikti


def test_d3_hata_1_vazgecme_0(b):
    pk.piyasa_kodu_belirle(b, "FON_A", "HHH")  # sıfır fiyatlı fon: hata
    calistir(b, ["tefas", UYDURMA, "--kuru"], [], beklenen_kod=1)
    pk.piyasa_kodu_belirle(b, "FON_A", "FFF")

    def vazgec(_soru=""):
        raise KeyboardInterrupt

    yol = b.execute("PRAGMA database_list").fetchone()["file"]
    eski = builtins.input
    builtins.input = vazgec
    cikti = io.StringIO()
    try:
        with redirect_stdout(cikti):
            fiyat_yukle.main(["--veritabani", yol, "tefas", UYDURMA], bugun=BUGUN)  # SystemExit yok: 0
    finally:
        builtins.input = eski
    assert "Vazgeçildi, kayıt yapılmadı." in cikti.getvalue()
