import sys

import numpy as np
import pandas as pd

import backtest as bt
from config import ISLEM_MALIYETLERI, KUR_TICKER, TL_VARLIKLAR
from tl_donusum import ham_veri_oku

TOLERANS = 1e-9


def csv_oku(yol):
    """Tarih sütunu indeks olacak şekilde bir CSV dosyasını okur."""
    return pd.read_csv(yol, index_col="Date", parse_dates=True)


def varlik_bul(kod):
    """Verilen koda ait varlık tanımını döndürür."""
    return next(v for v in TL_VARLIKLAR if v["kod"] == kod)


def gun_sayisi(tarihler):
    """Tarihleri, karşılaştırması kolay tam sayı günlere çevirir."""
    return np.asarray(tarihler, dtype="datetime64[D]").astype("int64")


def bagimsiz_veri(kod, fx_gun, fx_open):
    """Fiyat, kur ve sinyalleri backtest.py'yi kullanmadan gösterge dosyalarından kurar."""
    tl = csv_oku(f"data/gostergeler/{kod}_tl.csv")
    usd = csv_oku(f"data/gostergeler/{kod}_usd.csv")
    konum = np.searchsorted(fx_gun, gun_sayisi(tl.index), side="right")
    kur = np.array([fx_open[k] if k < len(fx_open) else np.nan for k in konum])

    tablo = pd.DataFrame({
        "fiyat": tl["Kapanis"].to_numpy(),
        "kur": kur,
        "trend_tl": tl["Trend"].to_numpy(),
        "mom_tl": tl["Momentum_365g_Yuzde"].to_numpy(),
        "trend_usd": usd["Trend"].reindex(tl.index).to_numpy(),
        "mom_usd": usd["Momentum_365g_Yuzde"].reindex(tl.index).to_numpy(),
    }, index=tl.index)
    return tablo.dropna()


def simule(kod, kural, taban, siklik, maliyet, fx_gun, fx_open):
    """Stratejiyi nakit ve adet tutarak, işlem işlem baştan simüle eder.

    USD ve TL eğrilerini ve işlem sayısını döndürür. backtest.py'nin hesap
    fonksiyonlarını kullanmaz; karşılaştırmanın anlamı buradan gelir.
    """
    veri = bagimsiz_veri(kod, fx_gun, fx_open)
    gunler = veri.index
    gun = gun_sayisi(gunler)
    takvim = [t.date() for t in gunler]
    adet_satir = len(veri)
    kur_gecikmesi = taban == "tl" or kod == "bist100"

    def kontrol_mu(i):
        if i == 0 or i == adet_satir - 1 or siklik == "gunluk":
            return True
        if siklik == "haftalik":
            return takvim[i].isocalendar()[:2] != takvim[i + 1].isocalendar()[:2]
        return (takvim[i].year, takvim[i].month) != (takvim[i + 1].year, takvim[i + 1].month)

    def sinyal(i):
        satir = veri.iloc[i]
        trend_olumlu = satir[f"trend_{taban}"] == "Üstü"
        momentum_olumlu = satir[f"mom_{taban}"] > 0
        if kural == "TREND":
            return trend_olumlu
        if kural == "MOMENTUM":
            return momentum_olumlu
        return trend_olumlu and momentum_olumlu

    nakit, adet = 1.0, 0.0
    varlikta = False
    islem = 0
    usd = np.ones(adet_satir)
    bekleyen = []
    fiyatlar = (veri["fiyat"] / veri["kur"]).to_numpy()

    for i in range(adet_satir):
        fiyat = fiyatlar[i]
        hedef = None
        while bekleyen and bekleyen[0][0] <= i:
            hedef = bekleyen.pop(0)[1]
        if hedef is not None and hedef != varlikta:
            if hedef:
                adet = nakit * (1 - maliyet) / fiyat
                nakit = 0.0
            else:
                nakit = adet * fiyat * (1 - maliyet)
                adet = 0.0
            varlikta = hedef
            islem += 1
        usd[i] = nakit + adet * fiyat

        if kontrol_mu(i) and i + 1 < adet_satir:
            uygulama = i + 1
            if kur_gecikmesi:
                kur_gunu = fx_gun[np.searchsorted(fx_gun, gun[i], side="right")]
                while gun[uygulama] < kur_gunu and uygulama + 1 < adet_satir:
                    uygulama += 1
            bekleyen.append((uygulama, bool(sinyal(i))))

    kur = veri["kur"].to_numpy()
    tl = usd * kur / kur[1]
    tl[0] = 1.0
    return pd.Series(usd, index=gunler), pd.Series(tl, index=gunler), islem


def egri_kontrol(fx_gun, fx_open):
    """Tüm stratejilerin eğrilerini bağımsız simülatörle karşılaştırır, hata sayısını döndürür."""
    print("1) Bağımsız işlem-işlem simülatörü ile eğri karşılaştırması")
    hata = 0
    for kod, maliyet in ISLEM_MALIYETLERI.items():
        egriler = csv_oku(f"{bt.EGRI_KLASORU}/{kod}.csv")
        en_buyuk = 0.0
        for kural in bt.KURALLAR:
            for taban in bt.SINYAL_TABANLARI:
                for siklik in bt.SIKLIKLAR:
                    usd, tl, _ = simule(kod, kural, taban, siklik, maliyet, fx_gun, fx_open)
                    if not egriler.index.equals(usd.index):
                        hata += 1
                        continue
                    a = egriler[f"{kural}|{taban}|{siklik}|USD"]
                    b = egriler[f"{kural}|{taban}|{siklik}|TL"]
                    en_buyuk = max(en_buyuk, float(((a - usd).abs() / usd).max()), float(((b - tl).abs() / tl).max()))
        tamam = en_buyuk < TOLERANS
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod:11} 18 strateji, en büyük göreli fark: {en_buyuk:.1e}")
    return hata


def olcu_kontrol(fx_gun, fx_open):
    """CAGR, düşüş, volatilite ve en kötü yılı elle yeniden hesaplayıp CSV ile karşılaştırır."""
    print()
    print("2) Ölçülerin bağımsız hesabı (CSV ile fark)")
    sonuc = pd.read_csv(bt.SONUC_DOSYASI, keep_default_na=False, na_values=[""])
    ornekler = [
        ("gram_altin", "TREND", "tl", "aylik", "TL", "tam"),
        ("gram_altin", "TREND", "tl", "aylik", "TL", "2016-2026"),
        ("bitcoin", "MOMENTUM", "usd", "haftalik", "USD", "tam"),
    ]
    hata = 0
    for kod, kural, taban, siklik, para, donem in ornekler:
        usd, tl, _ = simule(kod, kural, taban, siklik, ISLEM_MALIYETLERI[kod], fx_gun, fx_open)
        egri = tl if para == "TL" else usd
        if donem == "2016-2026":
            egri = egri.iloc[egri.index.searchsorted(pd.Timestamp("2016-01-01")) - 1 :]
        degerler = egri.to_numpy()

        yil = (egri.index[-1] - egri.index[0]).days / 365.25
        cagr = ((degerler[-1] / degerler[0]) ** (1 / yil) - 1) * 100
        tepe, en_kotu_dusus = degerler[0], 0.0
        for deger in degerler:
            tepe = max(tepe, deger)
            en_kotu_dusus = min(en_kotu_dusus, deger / tepe - 1)
        log_getiri = np.diff(np.log(degerler))
        yillik_gozlem = varlik_bul(kod)["yillik_gozlem"]
        vol = np.sqrt(((log_getiri - log_getiri.mean()) ** 2).sum() / (len(log_getiri) - 1)) * np.sqrt(yillik_gozlem) * 100

        yillik = {}
        for tarih, once, sonra in zip(egri.index[1:], degerler[:-1], degerler[1:]):
            yillik[tarih.year] = yillik.get(tarih.year, 1.0) * (sonra / once)
        kotu_yil_getiri = (min(yillik.values()) - 1) * 100

        satir = sonuc[
            (sonuc.varlik == kod) & (sonuc.kural == kural) & (sonuc.sinyal_tabani == taban) & (sonuc.siklik == siklik)
            & (sonuc.para_birimi == para) & (sonuc.donem == donem) & (sonuc.maliyet_carpani == 1)
        ].iloc[0]
        farklar = [
            abs(cagr - satir.cagr_yuzde),
            abs(en_kotu_dusus * 100 - satir.max_dd_yuzde),
            abs(vol - satir.yillik_vol_yuzde),
            abs(kotu_yil_getiri - satir.en_kotu_yil_getiri_yuzde),
        ]
        tamam = max(farklar) < 1e-6
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod} {kural} {donem} {para}: en büyük fark {max(farklar):.1e}")
    return hata


def gelecek_kontrol(usdtry):
    """Veri kesilince veya gelecek bozulunca önceki günlerin eğrisinin değişmediğini test eder."""
    print()
    print("3) Geleceğe bakma testi (kesme ve gelecekteki veriyi bozma)")
    hata = 0
    for kod in ISLEM_MALIYETLERI:
        veri = bt.veri_hazirla(varlik_bul(kod), usdtry)

        def calistir(tablo, kural, taban, siklik):
            sinyal = bt.sinyal_olustur(tablo, kural, taban)
            kontrol = bt.kontrol_gunleri(tablo.index, siklik)
            pozisyon = bt.pozisyon_hesapla(sinyal, kontrol, bt.uygulama_satirlari(tablo, taban == "tl"))
            return bt.egri_hesapla(tablo, pozisyon, 0.01)

        degisen = 0
        say = 0
        for kesim in [len(veri) - 30, len(veri) // 2, len(veri) // 4]:
            kisa = veri.iloc[:kesim].copy()
            bozuk = veri.copy()
            bozuk.iloc[kesim:, bozuk.columns.get_loc("fiyat_usd")] *= 3
            bozuk.iloc[kesim:, bozuk.columns.get_loc("kur")] *= 2
            bozuk.iloc[kesim:, bozuk.columns.get_loc("trend_tl")] = "Altı"
            bozuk.iloc[kesim:, bozuk.columns.get_loc("trend_usd")] = "Üstü"
            for siklik in bt.SIKLIKLAR:
                for kural in bt.KURALLAR:
                    for taban in bt.SINYAL_TABANLARI:
                        say += 1
                        sinir = kesim - 1
                        tam = calistir(veri, kural, taban, siklik)
                        for digeri in (calistir(kisa, kural, taban, siklik), calistir(bozuk, kural, taban, siklik)):
                            for a, b in zip(tam, digeri):
                                degisen += int((a.iloc[:sinir].to_numpy() != b.iloc[:sinir].to_numpy()).sum())
        hata += degisen
        print(f"   [{'GEÇTİ' if degisen == 0 else 'KALDI'}] {kod:11} {say} kombinasyon, değişen değer: {degisen}")
    return hata


def zamanlama_kontrol(usdtry):
    """t günündeki sinyalin sadece t+1 kapanışından itibaren etkili olduğunu gösterir."""
    print()
    print("4) Sinyal zamanlaması")
    veri = bt.veri_hazirla(varlik_bul("sp500"), usdtry)
    sinyal = bt.sinyal_olustur(veri, "TREND", "tl")
    kontrol = bt.kontrol_gunleri(veri.index, "gunluk")
    uygulama = bt.uygulama_satirlari(veri, True)
    maliyet = ISLEM_MALIYETLERI["sp500"]

    t = 2000
    degisik = sinyal.copy()
    degisik.iloc[t] = not sinyal.iloc[t]
    p0 = bt.pozisyon_hesapla(sinyal, kontrol, uygulama)
    p1 = bt.pozisyon_hesapla(degisik, kontrol, uygulama)
    u0, _ = bt.egri_hesapla(veri, p0, maliyet)
    u1, _ = bt.egri_hesapla(veri, p1, maliyet)

    ayni = bool((u0.iloc[: t + 1].to_numpy() == u1.iloc[: t + 1].to_numpy()).all())
    fark_var = bool(u0.iloc[t + 2] != u1.iloc[t + 2])
    tamam = ayni and fark_var
    print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] t'ye kadar eğri aynı: {ayni}, t+2'de eğri farklı: {fark_var}")
    return int(not tamam)


def ozdeslik_kontrol(usdtry, fx_gun, fx_open):
    """AL_TUT, dolar ve maliyet için kapalı formül sonuçlarını eğrilerle karşılaştırır."""
    print()
    print("5) AL_TUT, dolar ve maliyet özdeşlikleri")
    hata = 0
    for kod, maliyet in ISLEM_MALIYETLERI.items():
        egriler = csv_oku(f"{bt.EGRI_KLASORU}/{kod}.csv")
        veri = bt.veri_hazirla(varlik_bul(kod), usdtry)
        al_tut_beklenen = (1 - maliyet) * veri["fiyat_tl"].iloc[-1] / veri["fiyat_tl"].iloc[1]
        dolar_beklenen = veri["kur"].iloc[-1] / veri["kur"].iloc[1]

        usd1, _, islem = simule(kod, "TREND", "tl", "aylik", maliyet, fx_gun, fx_open)
        usd2, _, _ = simule(kod, "TREND", "tl", "aylik", 2 * maliyet, fx_gun, fx_open)
        oran_beklenen = ((1 - 2 * maliyet) / (1 - maliyet)) ** islem

        farklar = [
            abs(egriler["AL_TUT|-|-|TL"].iloc[-1] / al_tut_beklenen - 1),
            abs(egriler["SADECE_DOLAR|-|-|TL"].iloc[-1] / dolar_beklenen - 1),
            abs((usd2.iloc[-1] / usd1.iloc[-1]) / oran_beklenen - 1),
        ]
        tamam = max(farklar) < TOLERANS
        hata += not tamam
        print(f"   [{'GEÇTİ' if tamam else 'KALDI'}] {kod:11} en büyük göreli fark: {max(farklar):.1e}")
    return hata


def kur_gecikmesi_kontrol(usdtry):
    """Hiçbir kurlu sinyalin, kuru oluşmadan işlem görmediğini test eder."""
    print()
    print("6) Kur gecikmesi istisnası")
    hata = 0
    for kod in ISLEM_MALIYETLERI:
        veri = bt.veri_hazirla(varlik_bul(kod), usdtry)
        uygulama = bt.uygulama_satirlari(veri, True)
        ertelenen = int((uygulama != bt.uygulama_satirlari(veri, False)).sum())
        gecerli = uygulama < len(veri)
        ihlal = int((veri.index[uygulama[gecerli]] < pd.DatetimeIndex(veri["kur_tarihi"])[gecerli]).sum())
        hata += ihlal
        print(f"   [{'GEÇTİ' if ihlal == 0 else 'KALDI'}] {kod:11} ertelenen satır: {ertelenen} / {len(veri)}, ihlal: {ihlal}")
    return hata


def main():
    """Tüm doğrulamaları çalıştırır; biri bile kalırsa hata koduyla çıkar."""
    simdi = pd.Timestamp.now(tz="UTC")
    usdtry = ham_veri_oku(KUR_TICKER, simdi)
    fx_gun = gun_sayisi(usdtry.index)
    fx_open = usdtry["Open"].to_numpy()

    hata = egri_kontrol(fx_gun, fx_open)
    hata += olcu_kontrol(fx_gun, fx_open)
    hata += gelecek_kontrol(usdtry)
    hata += zamanlama_kontrol(usdtry)
    hata += ozdeslik_kontrol(usdtry, fx_gun, fx_open)
    hata += kur_gecikmesi_kontrol(usdtry)

    print()
    if hata == 0:
        print("Tüm doğrulamalar geçti.")
    else:
        print(f"DOĞRULAMA BAŞARISIZ: {hata} hata.")
        sys.exit(1)


if __name__ == "__main__":
    main()
