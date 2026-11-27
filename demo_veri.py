"""Dashboard için uydurma demo verisi.

Verilen boş klasörde uydurma bir işlem veritabanı (şema güncel, P10 stratejisi kurulumdaki gibi) ve uydurma
bir TÜFE serisi üretir. Bütün tutarlar, fiyatlar ve TÜFE değerleri sabit tohumlu rastgele sayılardır;
gerçek veriyle ilgisi yoktur. Kurum adları uydurmadır.

Gerçek yollara (config.VERITABANI_YOLU, yedek klasörleri, data/) dokunmaz: yalnızca verilen klasöre yazar
ve klasör boş değilse durur. Kayıtlar komut satırının kullandığı doğrulamalı fonksiyonlarla
(portfoy_kayit) yazılır; böylece demo, gerçek kayıt kurallarına uyar.

Kullanım: baslat.py --demo (geçici klasör açar, çıkışta siler). Testler de bu modülü kullanır.
"""

import csv
import math
import os
import random
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

import portfoy_durum as durum
import portfoy_kayit as pk
import tufe
import veritabani as vt
from portfoy_kayit import Bacak

TOHUM = 20261126
# Uydurma gider tamponu (30.000 TL) ve acil durum hedefi (150.000 TL)
DEMO_TAMPON_KURUS = 3_000_000
DEMO_ACIL_HEDEF_KURUS = 15_000_000
KARAR = "duzenli_birikim"
TL_ADIM = vt.KURUS_BASINA_MIKTAR
# Haftalık fiyat yürüyüşü: (başlangıç TL, haftalık ortalama log getiri, haftalık oynaklık)
FIYAT_MODELI = {
    "gram_altin": (4100.0, 0.005, 0.022),
    "TMG": (3.10, 0.004, 0.030),
    "DZE": (1.85, 0.003, 0.040),
    "BTC": (3_900_000.0, 0.004, 0.080),
}


@dataclass(frozen=True)
class DemoYollari:
    vt_yolu: str
    tufe_yolu: str
    tampon_kurus: int


def _kurus(tl):
    return int(round(tl * 100))


def _fiyat_e8(tl):
    return int(round(tl * 10**8))


def _is_gunu(gun):
    """Gün hafta sonuysa sonraki pazartesi."""
    while gun.weekday() >= 5:
        gun += timedelta(days=1)
    return gun


def _baslangic(bugun):
    """Demo geçmişinin ilk günü: bu yılın (Mart'tan önceyse geçen yılın) ilk iş günü."""
    yil = bugun.year if bugun.month >= 3 else bugun.year - 1
    return _is_gunu(date(yil, 1, 2))


def _fiyat_serileri(rastgele, ilk, bugun):
    """Her varlık için {tarih: TL fiyatı}: ilk günden önceki cumadan başlayıp her cuma ve bugün."""
    gun = ilk - timedelta(days=(ilk.weekday() - 4) % 7 or 7)
    tarihler = []
    while gun <= bugun:
        tarihler.append(gun)
        gun += timedelta(days=7)
    if tarihler[-1] != bugun:
        tarihler.append(bugun)
    seriler = {}
    for kod, (baslangic, ortalama, oynaklik) in FIYAT_MODELI.items():
        fiyat, seri = baslangic, {}
        for tarih in tarihler:
            seri[tarih] = fiyat
            fiyat *= math.exp(rastgele.gauss(ortalama, oynaklik))
        seriler[kod] = seri
    return seriler


def _tufe_yaz(yol, rastgele, bugun):
    """2024-01'den, bugün itibarıyla yayımlanmış sayılan son aya kadar uydurma TÜFE (EVDS biçimi)."""
    deger, ay = 100.0, date(2024, 1, 1)
    satirlar = []
    while tufe.yayin_tarihi(pd.Period(ay.isoformat()[:7], "M")) <= pd.Timestamp(bugun):
        satirlar.append((ay.isoformat(), f"{deger:.2f}"))
        deger *= 1 + rastgele.uniform(0.012, 0.030)
        ay = date(ay.year + (ay.month == 12), ay.month % 12 + 1, 1)
    with open(yol, "w", encoding="utf-8", newline="") as dosya:
        yazici = csv.writer(dosya, lineterminator="\n")
        yazici.writerow(["Date", "Deger"])
        yazici.writerows(satirlar)


def _alis(b, tarih, varlik_hesap, tl_hesap, varlik_kod, tutar_kurus, bugun):
    fiyat = durum.fiyat_sec(b, pk.varlik_getir(b, varlik_kod)["id"], tarih.isoformat())
    miktar = tutar_kurus * vt.DEGER_BOLENI // fiyat["fiyat_e8"]
    pk.islem_kaydet(b, tarih.isoformat(), "ALIS",
                    [Bacak(varlik_hesap, miktar, tutar_kurus), Bacak(tl_hesap, -tutar_kurus * TL_ADIM)],
                    karar_kaynagi=KARAR, bugun=bugun)


def _aktar(b, tarih, kaynak, hedef, tutar_kurus, bugun):
    pk.islem_kaydet(b, tarih.isoformat(), "AKTARIM",
                    [Bacak(kaynak, -tutar_kurus * TL_ADIM), Bacak(hedef, tutar_kurus * TL_ADIM)],
                    karar_kaynagi=KARAR, bugun=bugun)


# Strateji ayağı -> (hesap, varlık kodu); TL ayağı katılma hesabına aktarımla beslenir
AYAK_HESAPLARI = {"gram_altin": ("altin", "gram_altin"), "sp500": ("fon_tmg", "TMG"),
                  "bist100": ("fon_dze", "DZE"), "tl_mevduat": ("katilma_strateji", None)}


def _ayaga_yatir(b, tarih, ayak, tutar_kurus, bugun):
    hesap, varlik = AYAK_HESAPLARI[ayak]
    if varlik is None:
        _aktar(b, tarih, "vadesiz", hesap, tutar_kurus, bugun)
    else:
        _alis(b, tarih, hesap, "vadesiz", varlik, tutar_kurus, bugun)


def demo_olustur(klasor, bugun=None, tohum=TOHUM):
    """Boş klasörde uydurma veritabanı ve TÜFE dosyası üretir; yollarını döndürür."""
    bugun = bugun or date.today()
    if not os.path.isdir(klasor):
        raise ValueError("Demo klasörü yok.")
    if os.listdir(klasor):
        raise ValueError("Demo klasörü boş değil; demo verisi yalnızca boş bir klasöre yazılır.")
    rastgele = random.Random(tohum)
    vt_yolu = os.path.join(klasor, "demo.db")
    tufe_yolu = os.path.join(klasor, "tufe_demo.csv")
    _tufe_yaz(tufe_yolu, rastgele, bugun)
    vt.kur(vt_yolu)

    ilk = _baslangic(bugun)
    fiyatlar = _fiyat_serileri(rastgele, ilk, bugun)
    b = vt.baglan(vt_yolu)
    try:
        pk.kurum_ekle(b, "ornekbanka", "Örnek Katılım Bankası (demo)")
        pk.kurum_ekle(b, "ornekborsa", "Örnek Kripto Borsası (demo)")
        pk.varlik_ekle(b, "BTC", "Bitcoin (demo)", "kripto", "adet")
        acilis = (ilk - timedelta(days=1)).isoformat()
        for kod, kurum, varlik, kova, tur in [
            ("vadesiz", "ornekbanka", "TL", None, "vadesiz"),
            ("katilma_strateji", "ornekbanka", "TL", "STRATEJI", "katilma"),
            ("katilma_acil", "ornekbanka", "TL", "ACIL", "katilma"),
            ("altin", "ornekbanka", "gram_altin", "STRATEJI", "altin_hesabi"),
            ("fon_tmg", "ornekbanka", "TMG", "STRATEJI", "fon"),
            ("fon_dze", "ornekbanka", "DZE", "STRATEJI", "fon"),
            ("borsa_tl", "ornekborsa", "TL", None, "vadesiz"),
            ("kripto_btc", "ornekborsa", "BTC", "PLAN_DISI", "kripto"),
        ]:
            pk.hesap_ekle(b, kod, kurum, varlik, kova, tur, acilis, bugun=bugun)
        pk.kova_hedef_belirle(b, "ACIL", DEMO_ACIL_HEDEF_KURUS)

        # Fiyatlar: altın ve kripto elle (altın = banka alış), fonlar TEFAS dosyası kaynağıyla
        for kod in ("TMG", "DZE"):
            pk.piyasa_kodu_belirle(b, kod, kod)
            varlik_id = pk.varlik_getir(b, kod)["id"]
            pk.fiyatlari_yukle(b, "tefas_dosya", [
                pk.PiyasaFiyati(varlik_id, t.isoformat(), _fiyat_e8(f), "demo") for t, f in fiyatlar[kod].items()
            ], bugun=bugun)
        for kod in ("gram_altin", "BTC"):
            for t, f in fiyatlar[kod].items():
                if t != bugun:  # elle fiyatlar haftalık; son fiyat birkaç gün eski kalır
                    pk.fiyat_ekle(b, kod, t.isoformat(), _fiyat_e8(f), bugun=bugun)

        # İlk ay: açılış parası, acil durum payı, dört ayağa eşit dağılım; vadesizde tampon kalır
        ilk_para = _kurus(260_000)
        pk.islem_kaydet(b, ilk.isoformat(), "YATIRMA", [Bacak("vadesiz", ilk_para * TL_ADIM)],
                        karar_kaynagi=KARAR, bugun=bugun)
        _aktar(b, ilk, "vadesiz", "katilma_acil", _kurus(60_000), bugun)
        for ayak in AYAK_HESAPLARI:
            _ayaga_yatir(b, ilk, ayak, _kurus(42_500), bugun)

        # Sonraki aylar: ayın ilk iş günü yeni para; acil durum hedefi dolana kadar bir kısmı acile,
        # kalanı strateji portföyünde en eksik ayağa. Katılma hesaplarına aylık kâr payı (stopajlı).
        ay = date(ilk.year + (ilk.month == 12), ilk.month % 12 + 1, 1)
        while True:
            gun = _is_gunu(ay)
            if gun > bugun:
                break
            yeni = _kurus(rastgele.choice(range(30_000, 36_001, 500)))
            pk.islem_kaydet(b, gun.isoformat(), "YATIRMA", [Bacak("vadesiz", yeni * TL_ADIM)],
                            karar_kaynagi=KARAR, bugun=bugun)
            for hesap in ("katilma_strateji", "katilma_acil"):
                bakiye = vt.tl_miktar_kurus(pk.hesap_bakiyesi(b, pk.hesap_getir(b, hesap)["id"], gun.isoformat()))
                brut = bakiye * rastgele.uniform(0.022, 0.030)
                stopaj = int(brut * 0.175)
                net = int(brut) - stopaj
                pk.islem_kaydet(b, gun.isoformat(), "KAR_PAYI", [Bacak(hesap, net * TL_ADIM, vergi_kurus=stopaj)],
                                bugun=bugun)
            d = durum.durum_hesapla(b, gun.isoformat())
            if d["acil"]["deger_kurus"] < DEMO_ACIL_HEDEF_KURUS:
                acil_payi = min(_kurus(10_000), DEMO_ACIL_HEDEF_KURUS - d["acil"]["deger_kurus"])
                _aktar(b, gun, "vadesiz", "katilma_acil", acil_payi, bugun)
                yeni -= acil_payi
            if gun.month == 2 and gun.year == ilk.year:
                # Plan dışı: tek seferlik küçük kripto alımı
                _aktar(b, gun, "vadesiz", "borsa_tl", _kurus(8_000), bugun)
                _alis(b, gun, "kripto_btc", "borsa_tl", "BTC", _kurus(8_000), bugun)
                yeni -= _kurus(8_000)
            en_eksik = min(d["strateji"]["ayaklar"], key=lambda a: a["fark_kurus"])["ayak"]
            _ayaga_yatir(b, gun, en_eksik, yeni, bugun)
            ay = date(ay.year + (ay.month == 12), ay.month % 12 + 1, 1)

        # Acil durum katılma hesabında açık bir vade (bitişe 50 gün var; uyarı eşiği 30 gün)
        acil_bakiye = vt.tl_miktar_kurus(pk.hesap_bakiyesi(b, pk.hesap_getir(b, "katilma_acil")["id"]))
        pk.vade_ac(b, "katilma_acil", (bugun - timedelta(days=40)).isoformat(),
                   (bugun + timedelta(days=50)).isoformat(), acil_bakiye, beklenen_oran_bp=4200, bugun=bugun)
    finally:
        b.close()
    return DemoYollari(vt_yolu=vt_yolu, tufe_yolu=tufe_yolu, tampon_kurus=DEMO_TAMPON_KURUS)
