"""Hypothesis e: yedek_ortak.sifrele / coz.

Üretim scrypt ayarları (n = 2^17, r = 8, p = 1) değiştirilmez: test gerçekte kullanılan yolu denemelidir.
Her örnek yaklaşık 1-1,5 sn sürdüğü için scrypt'li testlerde örnek sayısı sınırlıdır. Parolalar
Hypothesis'in ürettiği uydurma metinlerdir; diske ya da ekrana yazılmaz.
"""

import secrets
import unicodedata

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import yedek_ortak as yo

SCRYPT_ORNEK = 8
# Kaynakta sabit parola durmaz; her çalıştırmada rastgele üretilir
PAROLA = secrets.token_urlsafe(18)
parolalar = st.text(min_size=yo.PAROLA_EN_AZ, max_size=64)
icerikler = st.binary(max_size=4096)


@pytest.fixture(scope="module")
def ornek_yedek():
    """Uzunluk testleri için tek bir şifreli örnek (scrypt bir kez çalışır)."""
    return yo.sifrele(b"uydurma icerik " * 20, PAROLA)


@settings(max_examples=SCRYPT_ORNEK)
@given(icerik=icerikler, parola=parolalar, veri_secimi=st.data())
def test_gidis_donus_ve_her_bayt_degisimi_reddedilir(icerik, parola, veri_secimi):
    """e1: coz(sifrele(x, p), p) == x (içerik 0-4096 bayt, parola 12-64 karakter). e2: herhangi bir bayt değişirse çözme reddedilir."""
    veri = yo.sifrele(icerik, parola)
    assert yo.coz(veri, parola) == icerik
    i = veri_secimi.draw(st.integers(0, len(veri) - 1), label="bayt")
    x = veri_secimi.draw(st.integers(1, 255), label="xor")
    bozuk = bytearray(veri)
    bozuk[i] ^= x
    with pytest.raises(yo.YedekHatasi):
        yo.coz(bytes(bozuk), parola)


@settings(max_examples=SCRYPT_ORNEK)
@given(icerik=icerikler, harfler=st.lists(st.sampled_from("çğıöşüÇĞİÖŞÜaeiou"), min_size=12, max_size=20))
def test_nfd_ile_sifrelenen_nfc_ile_cozulur(icerik, harfler):
    """e3: aynı Türkçe harfin farklı kodlanması yedeği açılamaz yapmaz."""
    parola = "".join(harfler)
    nfd, nfc = unicodedata.normalize("NFD", parola), unicodedata.normalize("NFC", parola)
    assert yo.coz(yo.sifrele(icerik, nfd), nfc) == icerik


@given(icerik=icerikler, parola=st.text(max_size=yo.PAROLA_EN_AZ - 1))
def test_kisa_parola_reddedilir(icerik, parola):
    """e4: scrypt çalışmadan reddedilir."""
    with pytest.raises(yo.YedekHatasi):
        yo.sifrele(icerik, parola)


@given(veri_secimi=st.data())
def test_kesik_ya_da_uzatilmis_veri_reddedilir(ornek_yedek, veri_secimi):
    """e5: uzunluk denetimi scrypt'ten önce yapılır."""
    k = veri_secimi.draw(st.integers(0, len(ornek_yedek) - 1), label="kesim")
    with pytest.raises(yo.YedekHatasi):
        yo.coz(ornek_yedek[:k], PAROLA)
    ek = veri_secimi.draw(st.binary(min_size=1, max_size=64), label="ek")
    with pytest.raises(yo.YedekHatasi):
        yo.coz(ornek_yedek + ek, PAROLA)
