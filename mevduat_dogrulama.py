import sys

import pandas as pd

import portfoy_backtest as pb
import tl_mevduat as tm
from config import MEVDUAT_KODU, MEVDUAT_STOPAJ_ORANI, PORTFOYLER, TUFE_YAYIN_GUNU, evds_dosya_yolu, tl_dosya_yolu

TOLERANS = 1e-9
ELLE_AY_BASI = pd.Timestamp("2024-03-01")
ELLE_AY_SONU = pd.Timestamp("2024-04-01")
ELLE_AY_ORTASI = pd.Timestamp("2024-03-15")
ELLE_PORTFOY = "P7"
ELLE_YIL = 2022


def durum(tamam):
    """Test sonucunu tabloda görünecek yazıya çevirir."""
    return "GEÇTİ" if tamam else "KALDI"


def ham_seri(ad):
    """data/evds/ klasöründeki ham seriyi okur."""
    return pd.read_csv(evds_dosya_yolu(ad), index_col="Date", parse_dates=True)["Deger"]


def elle_mevduat():
    """Mart 2024 mevduat getirisini ham faizden elle hesaplayıp seriyle karşılaştırır."""
    print(f"1) Elle mevduat hesabı: {ELLE_AY_BASI:%m.%Y}")
    faiz = ham_seri("mevduat_faizi")
    onceki = faiz[faiz.index < ELLE_AY_BASI]
    tarih, oran = onceki.index[-1], onceki.iloc[-1]
    gun = (ELLE_AY_SONU - ELLE_AY_BASI).days

    brut = (1 + oran / 100) ** (gun / 365) - 1
    net = brut * (1 - MEVDUAT_STOPAJ_ORANI)
    print(f"   Açılış faizi: %{oran:.2f} ({tarih.date()} haftası), {gun} gün")
    print(f"   Brüt = (1 + {oran / 100:.4f}) ^ ({gun}/365) - 1 = {brut:.8f}")
    print(f"   Net  = brüt × (1 - {MEVDUAT_STOPAJ_ORANI}) = {net:.8f}")

    endeks = pd.read_csv(tl_dosya_yolu(MEVDUAT_KODU), index_col="Date", parse_dates=True)["Close"]
    seri_getiri = endeks[ELLE_AY_SONU] / endeks[ELLE_AY_BASI] - 1
    tamam_ay = abs(seri_getiri - net) < TOLERANS
    print(f"   [{durum(tamam_ay)}] Ay getirisi: elle {net:.10f}, seri {seri_getiri:.10f}")

    gecen = (ELLE_AY_ORTASI - ELLE_AY_BASI).days
    beklenen = net * gecen / gun
    seri_ara = endeks[ELLE_AY_ORTASI] / endeks[ELLE_AY_BASI] - 1
    tamam_ara = abs(seri_ara - beklenen) < TOLERANS
    print(f"   [{durum(tamam_ara)}] Ay içi tahakkuk ({gecen}. gün): elle {beklenen:.10f}, seri {seri_ara:.10f}")
    return (not tamam_ay) + (not tamam_ara)


def elle_yayimlanmis_son_ay(tufe, hesap):
    """Ham aylık TÜFE'de (ay başı tarihli) hesap gününde yayımlanmış son ayın başını elle bulur.

    Bağımsız yazım (tufe.py kullanılmaz): ayın TÜFE'si, ay sonu + TUFE_YAYIN_GUNU gün ≤ hesap ise yayımlanmış.
    """
    yayimlanan = [ay for ay in tufe.index if ay + pd.DateOffset(months=1) - pd.Timedelta(days=1)
                  + pd.Timedelta(days=TUFE_YAYIN_GUNU) <= hesap]
    return max(yayimlanan)


def elle_reel():
    """Bir portföyün reel CAGR'sini ve bir yılın reel getirisini tek kuralın bağımsız yazımıyla hesaplar.

    Hesap tarihi eğrinin son günüdür; reel dönem, TÜFE'si o gün yayımlanmış son ayın son portföy gününde biter.
    Her değer kendi ayının TÜFE'siyle bölünür.
    """
    print()
    print(f"2) Elle reel getiri (bağımsız yazım): {ELLE_PORTFOY}, yıllık dengeleme, filtresiz")
    tufe = ham_seri("tufe")
    kolon = f"{ELLE_PORTFOY}|yok|yillik"
    tam_egri = pd.read_csv(pb.egri_dosyasi("2006"), index_col="Date", parse_dates=True)[kolon].dropna()
    sonuc = pd.read_csv(pb.SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    satir = sonuc[(sonuc.calisma == "2006") & (sonuc.portfoy == ELLE_PORTFOY) & (sonuc.filtre == "yok")
                  & (sonuc.dengeleme == "yillik") & (sonuc.donem == "tam")].iloc[0]

    hesap = tam_egri.index[-1]
    son_ay = elle_yayimlanmis_son_ay(tufe, hesap)
    egri = tam_egri[tam_egri.index < son_ay + pd.DateOffset(months=1)]
    ay_ilk = pd.Timestamp(egri.index[0].year, egri.index[0].month, 1)
    ay_son = pd.Timestamp(egri.index[-1].year, egri.index[-1].month, 1)
    tufe_ilk, tufe_son = tufe[ay_ilk], tufe[ay_son]
    yil = (egri.index[-1] - egri.index[0]).days / 365.25
    nominal = (egri.iloc[-1] / egri.iloc[0]) ** (1 / yil) - 1
    enflasyon = (tufe_son / tufe_ilk) ** (1 / yil) - 1
    reel = (1 + nominal) / (1 + enflasyon) - 1
    print(f"   Hesap tarihi {hesap.date()} (eğrinin son günü), yayımlanmış son TÜFE ayı {son_ay:%m.%Y}")
    print(f"   Reel dönem {egri.index[0].date()} - {egri.index[-1].date()} ({yil:.4f} yıl), değer {egri.iloc[0]:.6f} > {egri.iloc[-1]:.6f}")
    print(f"   TÜFE {ay_ilk:%m.%Y} = {tufe_ilk}, {ay_son:%m.%Y} = {tufe_son}")
    print(f"   Reel dönem nominal %{nominal * 100:.4f}, enflasyon %{enflasyon * 100:.4f}, reel %{reel * 100:.4f}")
    tamam_tarih = (pd.Timestamp(satir["reel_hesap_tarihi"]) == hesap
                   and pd.Timestamp(satir["reel_son_gun"]) == egri.index[-1])
    tamam_reel = abs(reel * 100 - satir["reel_cagr_yuzde"]) < 1e-6
    tamam_enf = abs(enflasyon * 100 - satir["yillik_enflasyon_yuzde"]) < 1e-6
    tamam_nom = abs(nominal * 100 - satir["reel_donem_nominal_cagr_yuzde"]) < 1e-6
    print(f"   [{durum(tamam_tarih)}] Hesap tarihi ve reel son gün: elle {hesap.date()}, {egri.index[-1].date()}; "
          f"sonuç dosyası {satir['reel_hesap_tarihi']}, {satir['reel_son_gun']}")
    print(f"   [{durum(tamam_reel)}] Reel CAGR: elle {reel * 100:.6f}, sonuç dosyası {satir['reel_cagr_yuzde']:.6f}")
    print(f"   [{durum(tamam_enf)}] Yıllık enflasyon: elle {enflasyon * 100:.6f}, sonuç dosyası {satir['yillik_enflasyon_yuzde']:.6f}")
    print(f"   [{durum(tamam_nom)}] Reel dönem nominal CAGR: elle {nominal * 100:.6f}, sonuç dosyası "
          f"{satir['reel_donem_nominal_cagr_yuzde']:.6f}")

    yillik = pd.read_csv(pb.YILLIK_DOSYASI)
    y = yillik[(yillik.calisma == "2006") & (yillik.portfoy == ELLE_PORTFOY) & (yillik.filtre == "yok")
               & (yillik.dengeleme == "yillik") & (yillik.yil == ELLE_YIL)].iloc[0]
    n = egri[egri.index.year == ELLE_YIL].iloc[-1] / egri[egri.index.year == ELLE_YIL - 1].iloc[-1] - 1
    t = tufe[f"{ELLE_YIL}-12-01"] / tufe[f"{ELLE_YIL - 1}-12-01"] - 1
    reel_yil = (1 + n) / (1 + t) - 1
    tamam_yil = abs(reel_yil * 100 - y["reel_getiri_yuzde"]) < 1e-6
    print(f"   [{durum(tamam_yil)}] {ELLE_YIL}: nominal %{n * 100:.2f}, TÜFE %{t * 100:.2f}, reel elle {reel_yil * 100:.6f}, sonuç dosyası {y['reel_getiri_yuzde']:.6f}")
    return (not tamam_tarih) + (not tamam_reel) + (not tamam_enf) + (not tamam_nom) + (not tamam_yil)


def gelecek_endeks():
    """Veri kesilince veya gelecek faiz bozulunca endeksin geçmişinin değişmediğini test eder."""
    print()
    print("3) Geleceğe bakma testi: mevduat endeksi")
    faiz = tm.faiz_oku()
    takvim = pd.read_csv(tl_dosya_yolu("dolar"), index_col="Date", parse_dates=True).index
    tam = tm.mevduat_endeksi(faiz, takvim, MEVDUAT_STOPAJ_ORANI)["Close"]

    kesimler = [takvim[int(len(takvim) * oran)] for oran in [0.25, 0.5, 0.9]]
    kesimler += [pd.Timestamp("2021-12-20"), pd.Timestamp("2024-03-01")]
    hata = 0
    for kesim in kesimler:
        kisa_faiz = faiz.loc[:kesim]
        kisa_takvim = takvim[takvim <= kesim]
        kisa = tm.mevduat_endeksi(kisa_faiz, kisa_takvim, MEVDUAT_STOPAJ_ORANI)["Close"]

        bozuk_faiz = faiz.copy()
        bozuk_faiz[bozuk_faiz.index > kesim] *= 3
        bozuk = tm.mevduat_endeksi(bozuk_faiz, takvim, MEVDUAT_STOPAJ_ORANI)["Close"]

        degisen = int((tam[kisa_takvim].to_numpy() != kisa.to_numpy()).sum())
        degisen += int((tam[kisa_takvim].to_numpy() != bozuk[kisa_takvim].to_numpy()).sum())
        hata += degisen
        print(f"   [{durum(degisen == 0)}] Kesim {kesim.date()}: değişen değer {degisen}")

    print("   Portföy düzeyinde test (P6-P9): portfoy_dogrulama.py, 5. bölüm")
    return hata


def motor_mutabakati():
    """P6'nın motor sonucunu endeksle karşılaştırır ve mevduatın maliyetsiz olduğunu test eder."""
    print()
    print("4) Motor mutabakatı ve sıfır maliyet")
    veriler, dolar, kur_satirlari = pb.girdileri_hazirla()
    baslangic = veriler["gram_altin"].index[0]
    hata = 0

    sonuc = pb.portfoy_calistir(PORTFOYLER["P6"]["agirliklar"], "yillik", "yok", baslangic, veriler, dolar, kur_satirlari)
    egri = sonuc["egri"]
    endeks = veriler[MEVDUAT_KODU]["fiyat_tl"]
    giris = egri.index[1]
    kur = dolar.reindex(egri.index, method="ffill")
    beklenen = kur[giris] / kur.iloc[0] * endeks[egri.index[-1]] / endeks[giris]
    tamam = abs(egri.iloc[-1] - beklenen) < TOLERANS
    hata += not tamam
    print(f"   [{durum(tamam)}] P6 son değer: endeksten {beklenen:.8f}, motor {egri.iloc[-1]:.8f}")

    for ad in ["P6", "P7", "P8", "P9", "P10"]:
        r = pb.portfoy_calistir(PORTFOYLER[ad]["agirliklar"], "yillik", "yok", baslangic, veriler, dolar, kur_satirlari)
        islemler = [i for i in r["islemler"] if i["kod"] == MEVDUAT_KODU]
        toplam = sum(i["maliyet_tl"] for i in islemler)
        tamam = toplam == 0
        hata += not tamam
        print(f"   [{durum(tamam)}] {ad}: {len(islemler)} mevduat işlemi, toplam maliyet {toplam}")
    return hata


def main():
    """Mevduat ve reel getiri doğrulamalarını çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    hata = elle_mevduat()
    hata += elle_reel()
    hata += gelecek_endeks()
    hata += motor_mutabakati()

    print()
    if hata == 0:
        print("Tüm doğrulamalar geçti.")
    else:
        print(f"DOĞRULAMA BAŞARISIZ: {hata} hata.")
        sys.exit(1)


if __name__ == "__main__":
    main()
