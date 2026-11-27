"""Tek reel hesap kuralı: dönem eşleme + yayın kapısı.

Bir tarihteki değer, o tarihin ayının TÜFE'siyle reelleştirilir; ancak yalnızca o ayın TÜFE'si hesap
tarihinde yayımlanmışsa. Bir ayın TÜFE'si izleyen ayın config.TUFE_YAYIN_GUNU. gününde yayımlanmış
sayılır (ay sonu + TUFE_YAYIN_GUNU gün). Ayın TÜFE'si henüz yayımlanmamışsa hesap tarihinde yayımlanmış
son TÜFE kullanılır ve değer "geçici" işaretlenir; TÜFE yayımlanınca değer düzelir.

Geleceğe bakmaz: sonuç yalnızca hesap tarihine kadar yayımlanmış TÜFE satırlarına bağlıdır.

Şimdilik yalnızca dashboard kullanır. Backtest betikleri (portfoy_backtest.tufe_degeri,
portfoy_ozet.yayimlanmis_tufe) Parça 0'da bu modüle bağlanacak; o zamana kadar değişmez.
"""

import pandas as pd

from config import TUFE_YAYIN_GUNU, evds_dosya_yolu

AY_ADLARI = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık")
KURAL_ETIKETI = (f"Reel değer, tarihin ayının TÜFE'siyle hesaplanır. TÜFE izleyen ayın {TUFE_YAYIN_GUNU}'inde "
                 "yayımlanmış sayılır; yayımlanmamış ayda son yayımlanan TÜFE kullanılır ve değer geçicidir.")


class TufeHatasi(ValueError):
    """TÜFE serisi kullanılamıyor (bozuk, sırasız ya da eksik değer)."""


def tufe_oku(yol=None):
    """TÜFE CSV'sini (Date, Deger; EVDS biçimi) ay sonu tarihli seri olarak okur.

    yol verilmezse data/evds/tufe.csv kullanılır. Değerler pozitif, aylar tekrarsız olmalı.
    """
    seri = pd.read_csv(yol or evds_dosya_yolu("tufe"), index_col="Date", parse_dates=True)["Deger"]
    seri.index = pd.DatetimeIndex(seri.index).normalize() + pd.offsets.MonthEnd(0)
    seri = seri.sort_index().astype(float)
    if seri.index.has_duplicates:
        raise TufeHatasi("TÜFE serisinde aynı ay iki kez var.")
    if seri.isna().any() or (seri <= 0).any():
        raise TufeHatasi("TÜFE serisinde boş ya da pozitif olmayan değer var.")
    return seri


def yayin_tarihi(ay):
    """Bir ayın (pd.Period ya da o aydaki herhangi bir tarih) TÜFE'sinin yayımlanmış sayıldığı gün."""
    donem = ay if isinstance(ay, pd.Period) else pd.Timestamp(ay).to_period("M")
    return donem.to_timestamp(how="end").normalize() + pd.Timedelta(days=TUFE_YAYIN_GUNU)


def yayimlanmis(tufe, hesap_tarihi):
    """Hesap tarihinde yayımlanmış TÜFE satırları (ay dönemi indeksli)."""
    sinir = pd.Timestamp(hesap_tarihi).normalize()
    donemler = tufe.index.to_period("M")
    yayinda = [yayin_tarihi(d) <= sinir for d in donemler]
    return pd.Series(tufe.to_numpy()[yayinda], index=donemler[yayinda], dtype=float)


def reel_carpan(tarihler, tufe, hesap_tarihi):
    """Her tarih için reelleştirmede bölünecek TÜFE değerini ve geçici bayrağını döndürür.

    Döndürür: tarihler indeksli DataFrame; sütunlar "tufe" (float; TÜFE yoksa NaN), "gecici" (bool) ve
    "tufe_ayi" (kullanılan TÜFE'nin ayı, pd.Period ya da NaT).
    - Tarihin ayının TÜFE'si hesap tarihinde yayımlanmışsa o değer, geçici değil.
    - Yayımlanmamışsa ve ay, yayımlanmış son aydan sonraysa yayımlanmış son değer, geçici.
    - Ay yayımlanmış ilk aydan önceyse ya da seride boşluk varsa NaN (reel değer yok).
    """
    tarihler = pd.DatetimeIndex(pd.to_datetime(list(tarihler))).normalize()
    yayinda = yayimlanmis(tufe, hesap_tarihi)
    degerler, geciciler, aylar = [], [], []
    son_ay = yayinda.index[-1] if len(yayinda) else None
    for tarih in tarihler:
        ay = tarih.to_period("M")
        if ay in yayinda.index:
            degerler.append(float(yayinda[ay]))
            geciciler.append(False)
            aylar.append(ay)
        elif son_ay is not None and ay > son_ay:
            degerler.append(float(yayinda.iloc[-1]))
            geciciler.append(True)
            aylar.append(son_ay)
        else:
            degerler.append(float("nan"))
            geciciler.append(False)
            aylar.append(pd.NaT)
    return pd.DataFrame({"tufe": degerler, "gecici": geciciler, "tufe_ayi": aylar}, index=tarihler)


def ay_adi(ay):
    """pd.Period için Türkçe ay adı ("Kasım")."""
    return AY_ADLARI[ay.month - 1]


def gecici_notu(tarih, hesap_tarihi):
    """Geçici reel değer için kısa açıklama, ör. "geçici: Kasım TÜFE'si 05.12'de".

    Yayın günü geçtiği halde TÜFE veride yoksa veri dosyasının güncellenmesi gerektiğini söyler.
    """
    ay = pd.Timestamp(tarih).to_period("M")
    yayin = yayin_tarihi(ay)
    if yayin <= pd.Timestamp(hesap_tarihi).normalize():
        return f"geçici: {ay_adi(ay)} TÜFE'si veride yok (EVDS verisini güncelleyin)"
    return f"geçici: {ay_adi(ay)} TÜFE'si {yayin:%d.%m}'de"
