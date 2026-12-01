"""Tek reel hesap kuralı: dönem eşleme + yayın kapısı.

Bir tarihteki değer, o tarihin ayının TÜFE'siyle reelleştirilir; ancak yalnızca o ayın TÜFE'si hesap
tarihinde yayımlanmışsa. Bir ayın TÜFE'si izleyen ayın config.TUFE_YAYIN_GUNU. gününde yayımlanmış
sayılır (ay sonu + TUFE_YAYIN_GUNU gün). Ayın TÜFE'si henüz yayımlanmamışsa o tarih için reel değer YOKTUR
ve tarih "geçici" işaretlenir (geçici = TÜFE'si bekleniyor). Son yayımlanan TÜFE ile bölmek o ayın
enflasyonunu sıfır saymak olurdu; bu yüzden yapılmaz (tasarım turu 2, 27.11.2026).

Geleceğe bakmaz: sonuç yalnızca hesap tarihine kadar yayımlanmış TÜFE satırlarına bağlıdır.

Bütün reel hesaplar bu modülü kullanır: dashboard (reel_carpan) ve backtest'ler (reel_kesit; portfoy_backtest,
portfoy_ozet, arac_maliyet, analiz_saglamlik). Backtest'lerde hesap tarihi koşunun takvim bitişidir.
Vergi matrahı endekslemesi (arac_maliyet.tufe_ay) ayrı bir kuraldır ve bu modüle bağlı değildir.
"""

import pandas as pd

from config import TUFE_YAYIN_GUNU, evds_dosya_yolu

AY_ADLARI = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
             "Kasım", "Aralık")
KURAL_ETIKETI = (f"Reel değer, tarihin ayının TÜFE'siyle hesaplanır. TÜFE izleyen ayın {TUFE_YAYIN_GUNU}'inde "
                 "yayımlanmış sayılır; TÜFE'si yayımlanmamış ay için reel değer gösterilmez.")


# Düzyazıda uzun tarih ("31 Ekim'den"). Türkçe ekler sözcüğün okunuşuna göre: (ayrılma, yönelme, bulunma).
AY_EKLERI = {
    1: ("tan", "a", "ta"), 2: ("tan", "a", "ta"), 3: ("tan", "a", "ta"), 4: ("dan", "a", "da"),
    5: ("tan", "a", "ta"), 6: ("dan", "a", "da"), 7: ("dan", "a", "da"), 8: ("tan", "a", "ta"),
    9: ("den", "e", "de"), 10: ("den", "e", "de"), 11: ("dan", "a", "da"), 12: ("tan", "a", "ta"),
}
# Yılın son okunan sözcüğüne göre: birler basamağı, birler sıfırsa onlar basamağı (2020 "yirmi"), 2000 "bin"
BIRLER_EKLERI = {
    1: ("den", "e", "de"), 2: ("den", "ye", "de"), 3: ("ten", "e", "te"), 4: ("ten", "e", "te"),
    5: ("ten", "e", "te"), 6: ("dan", "ya", "da"), 7: ("den", "ye", "de"), 8: ("den", "e", "de"),
    9: ("dan", "a", "da"),
}
ONLAR_EKLERI = {
    0: ("den", "e", "de"), 1: ("dan", "a", "da"), 2: ("den", "ye", "de"), 3: ("dan", "a", "da"),
    4: ("tan", "a", "ta"), 5: ("den", "ye", "de"), 6: ("tan", "a", "ta"), 7: ("ten", "e", "te"),
    8: ("den", "e", "de"), 9: ("dan", "a", "da"),
}
EK_SIRASI = {"den": 0, "e": 1, "de": 2}


def uzun_tarih(gun, yil_goster=False):
    """Düzyazı tarihi: "31 Ekim", yil_goster ise "31 Aralık 2025"."""
    metin = f"{gun.day} {AY_ADLARI[gun.month - 1]}"
    return f"{metin} {gun.year}" if yil_goster else metin


def tarih_ekli(gun, ek, bugun):
    """Uzun tarih ve Türkçe eki: ek "den" (ayrılma), "e" (yönelme) ya da "de" (bulunma).

    Yıl, bugünün yılından farklıysa yazılır ve ek yıla gelir: "31 Ekim'den", "31 Aralık 2025'ten".
    """
    sira = EK_SIRASI[ek]
    if gun.year != bugun.year:
        birler, onlar = gun.year % 10, (gun.year // 10) % 10
        ekler = BIRLER_EKLERI[birler] if birler else ONLAR_EKLERI[onlar]
        return f"{uzun_tarih(gun, yil_goster=True)}'{ekler[sira]}"
    return f"{uzun_tarih(gun)}'{AY_EKLERI[gun.month][sira]}"


def duz_tarih(gun, bugun):
    """Düzyazı tarihi, yıl yalnızca bugünün yılından farklıysa: "21 Ekim", "31 Aralık 2025"."""
    return uzun_tarih(gun, yil_goster=gun.year != bugun.year)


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

    Döndürür: tarihler indeksli DataFrame; sütunlar "tufe" (float; reel değer yoksa NaN), "gecici" (bool) ve
    "tufe_ayi" (kullanılan TÜFE'nin ayı, pd.Period ya da NaT).
    - Tarihin ayının TÜFE'si hesap tarihinde yayımlanmışsa o değer, geçici değil.
    - Yayımlanmamışsa ve ay, yayımlanmış son aydan sonraysa NaN ve geçici (TÜFE'si bekleniyor; yayımlanınca
      değer gelir). Son yayımlanan TÜFE kullanılmaz: o ayın enflasyonunu sıfır saymak olurdu.
    - Ay yayımlanmış ilk aydan önceyse ya da seride boşluk varsa NaN, geçici değil (reel değer hiç yok).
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
            degerler.append(float("nan"))
            geciciler.append(True)
            aylar.append(pd.NaT)
        else:
            degerler.append(float("nan"))
            geciciler.append(False)
            aylar.append(pd.NaT)
    return pd.DataFrame({"tufe": degerler, "gecici": geciciler, "tufe_ayi": aylar}, index=tarihler)


def reel_kesit(seri, tufe, hesap_tarihi):
    """Seriyi reelleştirir; TÜFE'si hesap tarihinde yayımlanmamış (geçici) sondaki günleri düşürür.

    Kural reel_carpan'ın kendisidir; bu fonksiyon yalnızca geçerli öneki keser ve böler.
    Döndürür: (reel_seri, carpan). İkisi de yalnızca reel değeri olan günleri içerir ve seri ile aynı indeksi
    taşır; carpan reel_carpan sütunlarıdır. Bütün günler geçiciyse ikisi de boştur.
    Reel değeri olmayan ama geçici de olmayan bir gün (TÜFE serisinden önce ya da serideki ay boşluğunda)
    TufeHatasi verir: sessiz NaN yoktur. Seri tarih sırasında olmalıdır.
    """
    if not seri.index.is_monotonic_increasing:
        raise TufeHatasi("Reelleştirilecek seri tarih sırasında değil.")
    carpan = reel_carpan(seri.index, tufe, hesap_tarihi)
    carpan.index = seri.index
    eksik = carpan["tufe"].isna() & ~carpan["gecici"]
    if eksik.any():
        ilk = pd.Timestamp(carpan.index[eksik.to_numpy()][0]).date()
        raise TufeHatasi(f"{ilk} için TÜFE yok (seri TÜFE'den önce başlıyor ya da TÜFE serisinde ay boşluğu var).")
    gecerli = carpan["tufe"].notna().to_numpy()
    carpan = carpan[gecerli]
    return seri[gecerli] / carpan["tufe"].to_numpy(), carpan


def ay_adi(ay):
    """pd.Period için Türkçe ay adı ("Kasım")."""
    return AY_ADLARI[ay.month - 1]


def gecici_notu(tarih, hesap_tarihi):
    """Reel değeri henüz olmayan (geçici) tarih için kısa açıklama, ör. "Kasım TÜFE'si 5 Aralık'ta".

    Yayın günü geçtiği halde TÜFE veride yoksa veri dosyasının güncellenmesi gerektiğini söyler.
    """
    ay = pd.Timestamp(tarih).to_period("M")
    yayin = yayin_tarihi(ay)
    if yayin <= pd.Timestamp(hesap_tarihi).normalize():
        return f"{ay_adi(ay)} TÜFE'si veride yok (EVDS verisini güncelleyin)"
    return f"{ay_adi(ay)} TÜFE'si {tarih_ekli(yayin.date(), 'de', pd.Timestamp(hesap_tarihi).date())}"


def son_yayimlanan_ay_sonu(tufe, hesap_tarihi):
    """Hesap tarihinde TÜFE'si yayımlanmış son ayın son günü (datetime.date); yayımlanmış ay yoksa None."""
    yayinda = yayimlanmis(tufe, hesap_tarihi)
    if not len(yayinda):
        return None
    return yayinda.index[-1].to_timestamp(how="end").date()
