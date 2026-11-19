"""TEFAS dosya ayrıştırıcısı (tefas_dosya.py): uydurma dosya, biçim varyantları, redler ve Hypothesis özellikleri.

Bütün fon kodları ve sayılar uydurmadır. Gerçek TEFAS dosyası repoya girmez; tests/veri/tefas_uydurma.csv
gerçek dosyanın yapısını (BOM, CRLF, 3 üst bilgi satırı, sütun bazında farklı ondalık biçimi) taklit eder.

Özellikler:
h1: Rastgele pozitif fiyat_e8, TEFAS biçiminde (virgül ondalık, sondaki sıfırlar atılmış, en az 2 ondalık,
    binlik ayırıcı yok) yazılıp tefas_fiyati ile okununca aynı değer döner; Decimal ile hesaplanan değerle de aynıdır.
h2: Geçerli bir fiyat metnine nokta, binlik ayırıcı, boşluk, işaret, ASCII dışı rakam ya da 9. ondalık eklenince
    tefas_fiyati her zaman reddeder; hiçbir zaman başka bir sayı döndürmez.
h3: Rastgele fon kodu, hafta içi tarih ve sayılarla üretilen dosya (BOM'lu ya da BOM'suz, CRLF ya da LF) okununca
    aynı satırları verir; rastgele seçilen tek bir alan bozulunca bütün dosya reddedilir.
"""

import csv
import hashlib
import io
import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

import tefas_dosya as td
from conftest import KOK

BUGUN = date(2026, 11, 19)
UYDURMA = os.path.join(KOK, "tests", "veri", "tefas_uydurma.csv")
DISA = "19.11.2026 10:00:00"
ORNEK = [
    ["FFF", "UYDURMA PORTFÖY DENEME FONU", "02.11.2026", "1,234567", "1000000.00", "120", "1234567,00"],
    ["GGG", "ÖRNEK PORTFÖY FONU", "02.11.2026", "25,5", "250000.00", "45", "6375000,00"],
    ["FFF", "UYDURMA PORTFÖY DENEME FONU", "03.11.2026", "1,24", "1000000.00", "121", "1240000,00"],
]


def dosya_baytlari(satirlar, *, bom=True, crlf=True, kayit_sayisi=None, baslik=td.BASLIK, disa=DISA,
                   ust1_etiket=td.UST_DISA_AKTARIM, ust2_etiket=td.UST_KAYIT_SAYISI, ayirici=",", kodlama="utf-8"):
    """TEFAS biçiminde CSV baytları üretir (sayı içeren alanlar csv modülünce tırnaklanır)."""
    tampon = io.StringIO()
    yazici = csv.writer(tampon, delimiter=ayirici, lineterminator="\r\n" if crlf else "\n")
    yazici.writerow([ust1_etiket, disa])
    yazici.writerow([ust2_etiket, str(len(satirlar) if kayit_sayisi is None else kayit_sayisi)])
    yazici.writerow([])
    yazici.writerow(baslik)
    yazici.writerows(satirlar)
    metin = tampon.getvalue()
    if crlf:
        metin = metin.removesuffix("\r\n")
    return (b"\xef\xbb\xbf" if bom else b"") + metin.encode(kodlama)


def coz(veri):
    return td.tefas_coz(veri, bugun=BUGUN)


# ---------------------------------------------------------------------------
# Uydurma dosya ve biçim varyantları
# ---------------------------------------------------------------------------


def test_uydurma_dosya_okunur():
    with open(UYDURMA, "rb") as f:
        baytlar = f.read()
    assert baytlar.startswith(b"\xef\xbb\xbf") and b"\r\n" in baytlar, ".gitattributes -text baytları korumalı"
    d = td.tefas_oku(UYDURMA, bugun=BUGUN)
    assert d.sha256 == hashlib.sha256(baytlar).hexdigest()
    assert d.disa_aktarim == "2026-10-05T18:30:00"
    assert d.kayit_sayisi == 9 and len(d.satirlar) == 9
    ilk = d.satirlar[0]
    assert (ilk.satir_no, ilk.fon_kodu, ilk.tarih) == (5, "FFF", "2026-10-01")
    assert (ilk.fiyat_e8, ilk.pay_e8, ilk.toplam_kurus) == (123_456_700, 1_000_000 * 10**8, 123_456_700)
    assert {s.tarih for s in d.satirlar} == {"2026-10-01", "2026-10-02", "2026-10-05"}
    assert [s.fiyat_e8 for s in d.satirlar if s.fon_kodu == "HHH"] == [0, 0, 0]
    assert [s.fiyat_e8 for s in d.satirlar if s.fon_kodu == "GGG"] == [2_550_000_000, 2_551_250_000, 2_552_500_000]


@pytest.mark.parametrize("bom", [True, False])
@pytest.mark.parametrize("crlf", [True, False])
def test_bom_ve_satir_sonu_sonucu_degistirmez(bom, crlf):
    beklenen = coz(dosya_baytlari(ORNEK)).satirlar
    veri = dosya_baytlari(ORNEK, bom=bom, crlf=crlf)
    d = coz(veri)
    assert d.satirlar == beklenen
    assert d.sha256 == hashlib.sha256(veri).hexdigest()


def test_sondaki_bos_satirlar_yok_sayilir():
    assert len(coz(dosya_baytlari(ORNEK) + b"\r\n\r\n").satirlar) == 3


def _degistir(satir_no, sutun, deger):
    satirlar = [list(s) for s in ORNEK]
    satirlar[satir_no][sutun] = deger
    return dosya_baytlari(satirlar)


# Birinci ve ikinci veri satırı arasına boş satır (satır 4 başlık, satır 5 ilk veri)
_PARCALAR = dosya_baytlari(ORNEK).split(b"\r\n")
ARADA_BOS = b"\r\n".join(_PARCALAR[:5] + [b""] + _PARCALAR[5:])

REDLER = [
    ("cp1254", dosya_baytlari(ORNEK, bom=False, kodlama="cp1254"), "UTF-8 değil"),
    ("noktalı virgül ayırıcı", dosya_baytlari(ORNEK, ayirici=";"), "1. satır"),
    ("başlıkta farklı ad", dosya_baytlari(ORNEK, baslik=td.BASLIK[:3] + ("Birim Fiyat",) + td.BASLIK[4:]),
     "Sütunlar beklenenden farklı"),
    ("başlıkta eksik sütun", dosya_baytlari([s[:6] for s in ORNEK], baslik=td.BASLIK[:6]), "Sütunlar"),
    ("üst bilgi etiketi", dosya_baytlari(ORNEK, ust1_etiket="Tarih:"), "1. satır"),
    ("kayıt sayısı etiketi", dosya_baytlari(ORNEK, ust2_etiket="Kayıt:"), "2. satır"),
    ("dışa aktarım biçimi", dosya_baytlari(ORNEK, disa="2026-11-19 10:00"), "Dışa Aktarım"),
    ("6 alan", dosya_baytlari([ORNEK[0][:6]] + ORNEK[1:]), "6 alan"),
    ("8 alan", dosya_baytlari([ORNEK[0] + ["x"]] + ORNEK[1:]), "8 alan"),
    ("kısmen boş satır", _degistir(1, 6, ""), "Fon Toplam Değer"),
    ("arada boş satır", ARADA_BOS, "boş satır"),
    ("kayıt sayısı uyuşmaz", dosya_baytlari(ORNEK, kayit_sayisi=4), "eksik indirilmiş"),
    ("fiyatta nokta ondalık", _degistir(0, 3, "1.234567"), "Fiyat"),
    ("fiyatta binlik ayırıcı", _degistir(0, 3, "1.234,56"), "Fiyat"),
    ("fiyatta eksi", _degistir(0, 3, "-1,5"), "Fiyat"),
    ("fiyatta baştaki boşluk", _degistir(0, 3, " 1,5"), "Fiyat"),
    ("fiyatta 9 ondalık", _degistir(0, 3, "1,123456789"), "Fiyat"),
    ("fiyatta ASCII dışı rakam", _degistir(0, 3, "٣,٥"), "Fiyat"),
    ("payda virgül", _degistir(0, 4, "1000000,00"), "Tedavüldeki Pay Sayısı"),
    ("kişi sayısında ondalık", _degistir(0, 5, "12.0"), "Kişi Sayısı"),
    ("toplamda nokta", _degistir(0, 6, "1234567.00"), "Fon Toplam Değer"),
    ("tarih ISO biçiminde", _degistir(0, 2, "2026-11-02"), "Tarih"),
    ("olmayan tarih", _degistir(0, 2, "31.02.2026"), "böyle bir tarih yok"),
    ("küçük harfli fon kodu", _degistir(0, 0, "fff"), "Fon Kodu"),
    ("aynı fon ve tarih iki kez", dosya_baytlari(ORNEK + [ORNEK[0]]), "iki kez"),
    ("gelecek tarih", dosya_baytlari(ORNEK + [["FFF", "X", "20.11.2026", "1,3", "1.00", "1", "1,30"]],
                                     disa="20.11.2026 10:00:00"), "gelecek tarihli"),
    ("dışa aktarımdan sonraki tarih", dosya_baytlari(ORNEK, disa="02.11.2026 23:00:00"), "dışa aktarım tarihinden"),
    ("veri yok", dosya_baytlari([]), "veri satırı yok"),
]


@pytest.mark.parametrize("ad, veri, icerik", REDLER, ids=[r[0] for r in REDLER])
def test_bicim_hatasi_reddedilir(ad, veri, icerik):
    with pytest.raises(td.TefasDosyaHatasi) as hata:
        coz(veri)
    assert icerik in str(hata.value)


def test_satir_hatasinda_satir_numarasi_ve_sutun_adi_yazar():
    with pytest.raises(td.TefasDosyaHatasi, match=r"^Satır 6, Fiyat: '1\.5'"):
        coz(_degistir(1, 3, "1.5"))


def test_xlsx_ve_olmayan_dosya_reddedilir(tmp_path):
    with pytest.raises(td.TefasDosyaHatasi, match="Yalnızca CSV"):
        td.tefas_oku(str(tmp_path / "fon.xlsx"))
    with pytest.raises(td.TefasDosyaHatasi, match="okunamadı"):
        td.tefas_oku(str(tmp_path / "yok.csv"))


# ---------------------------------------------------------------------------
# Eşlenmiş fonlar: tutarlılık, sıfır fiyat, dosyada olmayan
# ---------------------------------------------------------------------------


def esle(*kodlar):
    return [{"varlik_id": i, "varlik_kod": f"V_{kod}", "kod": kod} for i, kod in enumerate(kodlar, start=1)]


def test_eslenen_fonlarin_butun_gunleri_doner():
    d = td.tefas_oku(UYDURMA, bugun=BUGUN)
    fiyatlar, olmayan, uyarilar = td.tefas_fiyatlari(d, esle("FFF", "ZZZ"))
    assert [(f.varlik_id, f.tarih, f.fiyat_e8) for f in fiyatlar] == [
        (1, "2026-10-01", 123_456_700), (1, "2026-10-02", 124_706_700), (1, "2026-10-05", 125_956_700)]
    assert [e["kod"] for e in olmayan] == ["ZZZ"] and uyarilar == []
    ayrinti = fiyatlar[0].kaynak_ayrinti
    assert ayrinti == "TEFAS Fon Verileri; fon FFF; dışa aktarım 2026-10-05T18:30:00"
    assert "\\" not in ayrinti and "/" not in ayrinti and ".csv" not in ayrinti


def test_tutarlilik_hatasi_yalnizca_eslenen_fonda():
    kaydirilmis = _degistir(0, 3, "1234,567")  # 1000 kat: ondalık karışıklığı benzetimi
    d = coz(kaydirilmis)
    with pytest.raises(td.TefasDosyaHatasi, match="%1'den fazla"):
        td.tefas_fiyatlari(d, esle("FFF"))
    fiyatlar, _, _ = td.tefas_fiyatlari(d, esle("GGG"))
    assert len(fiyatlar) == 1


def test_sifir_fiyat_okunur_ama_eslenen_fonda_reddedilir():
    d = td.tefas_oku(UYDURMA, bugun=BUGUN)
    with pytest.raises(td.TefasDosyaHatasi, match="fiyat sıfır"):
        td.tefas_fiyatlari(d, esle("FFF", "HHH"))
    fiyatlar, _, _ = td.tefas_fiyatlari(d, esle("FFF", "GGG"))
    assert all(f.fiyat_e8 > 0 for f in fiyatlar) and len(fiyatlar) == 6


def test_sifir_pay_uyarisi():
    d = coz(_degistir(0, 4, "0.00"))
    _, _, uyarilar = td.tefas_fiyatlari(d, esle("FFF"))
    assert len(uyarilar) == 1 and "kontrol edilemedi" in uyarilar[0]


# ---------------------------------------------------------------------------
# Hypothesis
# ---------------------------------------------------------------------------


def tefas_metni(e8):
    """fiyat_e8'i TEFAS biçiminde yazar: virgül ondalık, sondaki sıfırlar atılmış, en az 2 ondalık."""
    tam, kesir = divmod(e8, 10**8)
    return f"{tam},{str(kesir).rjust(8, '0').rstrip('0').ljust(2, '0')}"


FIYATLAR = st.integers(min_value=1, max_value=10**16)


@given(FIYATLAR)
def test_h1_fiyat_gidis_donus(e8):
    metin = tefas_metni(e8)
    assert td.tefas_fiyati(metin) == e8
    assert td.tefas_fiyati(metin) == int(Decimal(metin.replace(",", ".")) * 10**8)


def _bozmalar(metin):
    tam, kesir = metin.split(",")
    rakamlar = [i for i, ch in enumerate(metin) if ch.isdigit()]
    return {
        "nokta ondalık": metin.replace(",", "."),
        "binlik nokta": f"1.{tam.zfill(3)},{kesir}",
        "binlik virgül": f"1,{tam.zfill(3)},{kesir}",
        "baştaki boşluk": " " + metin,
        "sondaki boşluk": metin + " ",
        "eksi": "-" + metin,
        "artı": "+" + metin,
        "9 ondalık": f"{tam},{kesir.ljust(8, '0')}1",
        "Arapça rakam": metin[:rakamlar[0]] + chr(0x0660 + int(metin[rakamlar[0]])) + metin[rakamlar[0] + 1:],
        "tam genişlik rakam": metin[:rakamlar[-1]] + chr(0xFF10 + int(metin[rakamlar[-1]])) + metin[rakamlar[-1] + 1:],
    }


@given(FIYATLAR, st.data())
def test_h2_bozuk_fiyat_reddedilir(e8, data):
    bozmalar = _bozmalar(tefas_metni(e8))
    ad = data.draw(st.sampled_from(sorted(bozmalar)), label="bozma")
    with pytest.raises(ValueError):
        td.tefas_fiyati(bozmalar[ad])


ILK_PAZARTESI = date(2026, 1, 5)


@st.composite
def dosyalar(draw):
    kodlar = draw(st.lists(st.text("ABCDEFGHJKLMNPRSTUVYZ0123456789", min_size=3, max_size=3), min_size=1,
                           max_size=4, unique=True))
    gunler = draw(st.lists(st.integers(0, 200), min_size=1, max_size=5, unique=True))
    satirlar, beklenen = [], []
    for gun in sorted(gunler):
        tarih = ILK_PAZARTESI + timedelta(days=gun + 2 * (gun // 5))  # yalnızca hafta içi
        for kod in kodlar:
            fiyat = draw(st.integers(0, 10**12))
            pay = draw(st.integers(0, 10**14))
            kisi = draw(st.integers(0, 10**6))
            toplam = draw(st.integers(0, 10**15))
            satirlar.append([kod, "UYDURMA FON", tarih.strftime("%d.%m.%Y"), tefas_metni(fiyat) if fiyat else "0,00",
                             f"{pay // 100}.{pay % 100:02d}", str(kisi), f"{toplam // 100},{toplam % 100:02d}"])
            beklenen.append((kod, tarih.isoformat(), fiyat, pay * 10**6, toplam))
    return satirlar, beklenen


@given(dosyalar(), st.booleans(), st.booleans())
def test_h3_dosya_gidis_donus(dosya, bom, crlf):
    satirlar, beklenen = dosya
    d = coz(dosya_baytlari(satirlar, bom=bom, crlf=crlf))
    assert [(s.fon_kodu, s.tarih, s.fiyat_e8, s.pay_e8, s.toplam_kurus) for s in d.satirlar] == beklenen


BOZUK_ALANLAR = {2: "32.01.2026", 3: "1.5", 4: "12,00", 5: "1.0", 6: "12.00"}


@given(dosyalar(), st.data())
def test_h3_tek_bozuk_alan_dosyayi_reddeder(dosya, data):
    satirlar, _ = dosya
    i = data.draw(st.integers(0, len(satirlar) - 1), label="satır")
    sutun = data.draw(st.sampled_from(sorted(BOZUK_ALANLAR) + [7]), label="sütun")
    bozuk = [list(s) for s in satirlar]
    if sutun == 7:
        bozuk[i] = bozuk[i][:6]  # eksik alan
    else:
        bozuk[i][sutun] = BOZUK_ALANLAR[sutun]
    with pytest.raises(td.TefasDosyaHatasi):
        coz(dosya_baytlari(bozuk))
