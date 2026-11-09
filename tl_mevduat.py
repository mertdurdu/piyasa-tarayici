import numpy as np
import pandas as pd

from config import MEVDUAT_KODU, MEVDUAT_STOPAJ_ORANI, evds_dosya_yolu, tl_dosya_yolu

BASLANGIC_DEGERI = 100.0


def faiz_oku():
    """Haftalık mevduat faizini (yıllık bileşik, yüzde) data/evds/ klasöründen okur."""
    return pd.read_csv(evds_dosya_yolu("mevduat_faizi"), index_col="Date", parse_dates=True)["Deger"]


def acilis_faizleri(faiz, aylar):
    """Her ayın ilk günü açılan mevduatın faizini döndürür.

    Kullanılan değer, ay başından kesin olarak önceki son haftalık veridir. Böylece
    mevduat açılırken henüz gerçekleşmemiş bir haftanın faizi kullanılmaz.
    """
    faiz = faiz.dropna()
    konum = faiz.index.searchsorted(aylar, side="left") - 1
    if (konum < 0).any():
        raise ValueError("Faiz verisi ilk aydan önce başlamıyor")
    return faiz.iloc[konum].to_numpy()


def mevduat_endeksi(faiz, takvim, stopaj):
    """Aylık yenilenen TL mevduatın günlük değer endeksini döndürür.

    TCMB faizi yıllık bileşik (efektif) orandır, bu yüzden d günlük brüt getiri
    (1 + faiz) ** (d / 365) - 1 olur. Stopaj faiz gelirinden düşülür. Faiz ay içinde
    gün sayısıyla doğrusal tahakkuk eder, her ayın ilk günü anapara yenilenir.
    """
    aylar = pd.date_range(takvim[0].to_period("M").start_time, takvim[-1].to_period("M").start_time, freq="MS")
    acilis_faizi = acilis_faizleri(faiz, aylar)
    ay_gunu = np.array(aylar.days_in_month, dtype=float)

    brut = (1 + acilis_faizi / 100) ** (ay_gunu / 365) - 1
    net = brut * (1 - stopaj)
    ay_basi_deger = BASLANGIC_DEGERI * np.concatenate(([1.0], np.cumprod(1 + net)[:-1]))

    ay_no = aylar.searchsorted(takvim, side="right") - 1
    gecen_gun = np.array((takvim - aylar[ay_no]).days, dtype=float)
    kapanis = ay_basi_deger[ay_no] * (1 + net[ay_no] * gecen_gun / ay_gunu[ay_no])
    return pd.DataFrame({"Close": kapanis, "Acilis_Faizi_Yuzde": acilis_faizi[ay_no]}, index=takvim)


def main():
    """Mevduat endeksini Dolar (TL) takviminde üretip data/tl/ klasörüne kaydeder."""
    takvim = pd.read_csv(tl_dosya_yolu("dolar"), index_col="Date", parse_dates=True).index
    endeks = mevduat_endeksi(faiz_oku(), takvim, MEVDUAT_STOPAJ_ORANI)
    endeks.index.name = "Date"
    yol = tl_dosya_yolu(MEVDUAT_KODU)
    endeks.to_csv(yol)
    print(f"[TAMAM] {MEVDUAT_KODU}: {len(endeks)} satır, {endeks.index[0].date()} - {endeks.index[-1].date()}, "
          f"son değer {endeks['Close'].iloc[-1]:.2f}, stopaj %{MEVDUAT_STOPAJ_ORANI * 100:g} -> {yol}")


if __name__ == "__main__":
    main()
