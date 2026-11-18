"""Hypothesis d: FIFO maliyet (portfoy_durum.fifo_hesapla), geçici veritabanında.

İşlemler normal yazma yoluyla (portfoy_kayit.islem_kaydet) yazılır. Sonuç, test içinde yazılmış,
SQL kullanmayan bağımsız bir FIFO uygulamasıyla karşılaştırılır. Sayılar uydurmadır.
"""

import os
import shutil
import tempfile
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import portfoy_durum as pdurum
import portfoy_kayit as pk
import veritabani as vt
from portfoy_kayit import Bacak

BUGUN = date(2026, 11, 10)
ILK_GUN = date(2026, 1, 2)
TL_ACILIS_KURUS = 10**11  # 1 milyar TL (uydurma); alışlar hiç bitirmesin
KARAR = "kendi_kararim"


@pytest.fixture(scope="session")
def sablon(tmp_path_factory):
    """Kurulmuş veritabanı: bir kurum, TL hesabı (büyük açılış), altın hesabı. Bağlantı kapalı."""
    yol = str(tmp_path_factory.mktemp("fifo") / "sablon.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "banka_a", "Banka A")
        pk.hesap_ekle(b, "a_tl", "banka_a", "TL", None, "vadesiz", "2026-01-01", bugun=BUGUN)
        pk.hesap_ekle(b, "a_altin", "banka_a", "gram_altin", "STRATEJI", "altin_hesabi", "2026-01-01", bugun=BUGUN)
        pk.islem_kaydet(b, "2026-01-01", "ACILIS", [Bacak("a_tl", TL_ACILIS_KURUS * vt.KURUS_BASINA_MIKTAR)],
                        bugun=BUGUN)
    finally:
        b.close()
    return yol


islem_tanimi = st.tuples(
    st.sampled_from(["ACILIS", "ALIS", "ALIS", "SATIS", "SATIS"]),
    st.integers(1, 10**10),          # giriş miktarı (miktar_e8)
    st.integers(1, 10**9),           # tutar (kuruş)
    st.booleans(),                   # ACILIS'te maliyet bilinmiyor mu
    st.integers(1, 1000),            # satışta eldekinin binde kaçı
    st.integers(0, 3),               # önceki işlemden kaç gün sonra
)


def _yorumla(tanimlar):
    """Rastgele tanımları geçerli bir işlem dizisine çevirir: (tarih, tür, miktar, tutar).

    Tarihler artmaz azalmaz; aynı günde girişler satışlardan önce gelir (fifo_hesapla'daki gün içi sıra).
    Satış miktarı eldekinden fazla olmaz.
    """
    gun, elde, onceki_satis_gunu = ILK_GUN, 0, None
    dizi = []
    for tur, miktar, tutar, bilinmiyor, binde, artis in tanimlar:
        gun += timedelta(days=artis)
        if tur == "SATIS":
            if elde == 0:
                continue
            miktar = max(1, elde * binde // 1000)
            elde -= miktar
            onceki_satis_gunu = gun
        else:
            if gun == onceki_satis_gunu:
                gun += timedelta(days=1)
            elde += miktar
            if tur == "ACILIS" and bilinmiyor:
                tutar = None
        dizi.append((gun.isoformat(), tur, miktar, tutar))
    return dizi


def _yaz(b, tarih, tur, miktar, tutar):
    if tur == "ACILIS":
        pk.islem_kaydet(b, tarih, "ACILIS", [Bacak("a_altin", miktar, tutar)], bugun=BUGUN)
    elif tur == "ALIS":
        pk.islem_kaydet(b, tarih, "ALIS", [Bacak("a_altin", miktar, tutar),
                                           Bacak("a_tl", -tutar * vt.KURUS_BASINA_MIKTAR)], KARAR, bugun=BUGUN)
    else:
        pk.islem_kaydet(b, tarih, "SATIS", [Bacak("a_altin", -miktar, tutar),
                                            Bacak("a_tl", tutar * vt.KURUS_BASINA_MIKTAR)], KARAR, bugun=BUGUN)


def _yuvarla(pay, payda):
    """Bağımsız yarım yukarı yuvarlama (Decimal)."""
    return int((Decimal(pay) / Decimal(payda)).quantize(Decimal(1), ROUND_HALF_UP))


def referans_fifo(dizi):
    """Listeyle çalışan basit FIFO: (kalan partiler, satışlar). Kısmi tüketimde maliyet orantılı bölünür,
    yuvarlama artığı partide kalır."""
    partiler, satislar = [], []
    for tarih, tur, miktar, tutar in dizi:
        if tur != "SATIS":
            partiler.append([miktar, tutar, tarih])
            continue
        kalan, maliyetler = miktar, []
        while kalan:
            parti = partiler[0]
            al = min(kalan, parti[0])
            if al == parti[0]:
                maliyetler.append(parti[1])
                partiler.pop(0)
            else:
                pay = None if parti[1] is None else _yuvarla(parti[1] * al, parti[0])
                maliyetler.append(pay)
                parti[0] -= al
                if parti[1] is not None:
                    parti[1] -= pay
            kalan -= al
        maliyet = None if any(x is None for x in maliyetler) else sum(maliyetler)
        satislar.append((tarih, miktar, tutar, maliyet))
    return partiler, satislar


def _kopya(sablon_yolu):
    klasor = tempfile.mkdtemp(prefix="fifo_", dir=os.path.dirname(sablon_yolu))
    yol = os.path.join(klasor, "test.db")
    shutil.copyfile(sablon_yolu, yol)
    return klasor, yol


def _dokum(b):
    return list(b.iterdump())


# Her çalıştırmada kesin denenen durum: kısmi tüketim, partiler arası satış, bilinmeyen maliyet,
# aynı günde satıştan sonra gelen alış (bir sonraki güne kayar) ve elde kalanın tamamını satma
SABIT_ORNEK = [
    ("ALIS", 300, 1000, False, 1, 0),
    ("ACILIS", 200, 7, True, 1, 1),
    ("ALIS", 500, 999, False, 1, 0),
    ("SATIS", 1, 11, False, 333, 1),
    ("SATIS", 1, 13, False, 500, 0),
    ("ALIS", 7, 3, False, 1, 0),
    ("SATIS", 1, 17, False, 1000, 2),
]


@settings(max_examples=50)
@given(st.lists(islem_tanimi, min_size=5, max_size=40))
@example(SABIT_ORNEK)
def test_fifo_referansla_ayni(sablon, tanimlar):
    dizi = _yorumla(tanimlar)
    klasor, yol = _kopya(sablon)
    b = vt.baglan(yol)
    try:
        for islem in dizi:
            _yaz(b, *islem)
        altin_id = pk.hesap_getir(b, "a_altin")["id"]
        partiler, satislar = pdurum.fifo_hesapla(b, BUGUN.isoformat())
        db_partiler = [list(p) for p in partiler.get(altin_id, [])]
        db_satislar = [(s["tarih"], s["miktar_e8"], s["net_kurus"], s["maliyet_kurus"]) for s in satislar]
        ref_partiler, ref_satislar = referans_fifo(dizi)

        # d2: referans uygulamayla birebir aynı
        assert db_partiler == ref_partiler
        assert db_satislar == ref_satislar

        # d1: kalan = girişler − satışlar = hesap bakiyesi; hiçbir parti ≤ 0 değil
        girisler = sum(m for _, t, m, _ in dizi if t != "SATIS")
        cikislar = sum(m for _, t, m, _ in dizi if t == "SATIS")
        assert sum(p[0] for p in db_partiler) == girisler - cikislar == pk.hesap_bakiyesi(b, altin_id)
        assert all(p[0] > 0 for p in db_partiler)

        # d3: bütün maliyetler biliniyorsa maliyet korunur (kuruşu kuruşuna)
        if all(tutar is not None for _, t, _, tutar in dizi if t != "SATIS"):
            giris_maliyeti = sum(tutar for _, t, _, tutar in dizi if t != "SATIS")
            assert sum(s[3] for s in db_satislar) + sum(p[1] for p in db_partiler) == giris_maliyeti

        # d4: eldekinden fazla satış reddedilir, hiçbir satır yazılmaz
        once = _dokum(b)
        son_gun = dizi[-1][0] if dizi else ILK_GUN.isoformat()
        with pytest.raises(pk.KayitHatasi, match="eksiye"):
            _yaz(b, son_gun, "SATIS", girisler - cikislar + 1, 1)
        assert _dokum(b) == once
    finally:
        b.close()
        shutil.rmtree(klasor, ignore_errors=True)
