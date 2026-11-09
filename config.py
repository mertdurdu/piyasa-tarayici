# Takip edilen sembollerin listesi.
# ticker: yfinance'te kullanılan kod
# ad: okunabilir ad
# sinif: varlık sınıfı (doviz, metal, endeks, kripto)
# saat_dilimi: Yahoo'nun bu sembolün günlük verisinde kullandığı saat dilimi
# kapanis: günlük verinin kesinleştiği yerel saat ("24:00:00" = gece yarısı)
#
# Not: Fiyatlar ham haliyle, kendi para birimlerinde tutulur.
# TL bazına çevirme ileriki fazda yapılacak.
# Örnek: gram altın = altın USD/ons × USDTRY / 31.1035

SEMBOLLER = [
    {"ticker": "USDTRY=X", "ad": "Dolar/TL", "sinif": "doviz", "saat_dilimi": "Europe/London", "kapanis": "24:00:00"},
    {"ticker": "EURTRY=X", "ad": "Euro/TL", "sinif": "doviz", "saat_dilimi": "Europe/London", "kapanis": "24:00:00"},
    {"ticker": "GC=F", "ad": "Altın (USD/ons)", "sinif": "metal", "saat_dilimi": "America/New_York", "kapanis": "24:00:00"},
    {"ticker": "SI=F", "ad": "Gümüş (USD/ons)", "sinif": "metal", "saat_dilimi": "America/New_York", "kapanis": "24:00:00"},
    {"ticker": "XU100.IS", "ad": "BIST 100", "sinif": "endeks", "saat_dilimi": "Europe/Istanbul", "kapanis": "18:10:00"},
    {"ticker": "^GSPC", "ad": "S&P 500", "sinif": "endeks", "saat_dilimi": "America/New_York", "kapanis": "16:00:00"},
    {"ticker": "BTC-USD", "ad": "Bitcoin (USD)", "sinif": "kripto", "saat_dilimi": "UTC", "kapanis": "24:00:00"},
    {"ticker": "ETH-USD", "ad": "Ethereum (USD)", "sinif": "kripto", "saat_dilimi": "UTC", "kapanis": "24:00:00"},
]

# TL bazında üretilecek varlıklar.
# kod: dosya adlarında kullanılır
# ad: grafik başlığı ve tablolarda görünen ad
# ticker: kaynak ham seri
# donusum: "doviz" (zaten TL, kapanış kuralı uygulanır), "ons" (USD/ons -> TL/gram),
#          "usd" (USD -> TL), "yok" (zaten TL, dokunulmaz)
# usd_ad: USD tabanındaki adı (None ise bu varlığın USD tabanı yoktur)
# yillik_gozlem: bir yıldaki ortalama satır sayısı, volatiliteyi yıllıklaştırmak için.
#                Bilerek sabit tutulur: veriden hesaplansaydı seri uzadıkça değişir
#                ve geçmiş günlerin volatilitesi gelecekteki veriye bağlı olurdu.
TL_VARLIKLAR = [
    {"kod": "dolar", "ad": "Dolar (TL)", "ticker": "USDTRY=X", "donusum": "doviz", "usd_ad": None, "yillik_gozlem": 260},
    {"kod": "euro", "ad": "Euro (TL)", "ticker": "EURTRY=X", "donusum": "doviz", "usd_ad": None, "yillik_gozlem": 260},
    {"kod": "gram_altin", "ad": "Gram Altın (TL)", "ticker": "GC=F", "donusum": "ons", "usd_ad": "Altın (USD/ons)", "yillik_gozlem": 252},
    {"kod": "gram_gumus", "ad": "Gram Gümüş (TL)", "ticker": "SI=F", "donusum": "ons", "usd_ad": "Gümüş (USD/ons)", "yillik_gozlem": 252},
    {"kod": "bist100", "ad": "BIST 100 (TL)", "ticker": "XU100.IS", "donusum": "yok", "usd_ad": "BIST 100 (USD)", "yillik_gozlem": 250},
    {"kod": "sp500", "ad": "S&P 500 (TL)", "ticker": "^GSPC", "donusum": "usd", "usd_ad": "S&P 500 (USD)", "yillik_gozlem": 252},
    {"kod": "bitcoin", "ad": "Bitcoin (TL)", "ticker": "BTC-USD", "donusum": "usd", "usd_ad": "Bitcoin (USD)", "yillik_gozlem": 365},
    {"kod": "ethereum", "ad": "Ethereum (TL)", "ticker": "ETH-USD", "donusum": "usd", "usd_ad": "Ethereum (USD)", "yillik_gozlem": 365},
]

# USD fiyatlarını TL'ye çevirirken kullanılan kur serisi
KUR_TICKER = "USDTRY=X"

# TL serilerinin başladığı tarih (USDTRY verisi bu tarihte başlıyor)
BASLANGIC_TARIHI = "2005-01-03"

# Backtest'te işlem görecek varlıklar ve tek yön işlem maliyetleri (0.01 = %1,0).
# Maliyet, her yön değişiminde (varlık->dolar veya dolar->varlık) bir kez uygulanır.
ISLEM_MALIYETLERI = {
    "gram_altin": 0.010,
    "gram_gumus": 0.010,
    "bist100": 0.005,
    "sp500": 0.003,
    "bitcoin": 0.005,
    "ethereum": 0.005,
}

# Maliyet duyarlılık testi: 1 = normal maliyet, 2 = tüm maliyetlerin iki katı
MALIYET_CARPANLARI = [1, 2]

# Portföy backtest'indeki sabit ağırlıklar (toplamları 1 olmalı).
PORTFOYLER = {
    "P0": {"ad": "%100 dolar", "agirliklar": {"dolar": 1.0}},
    "P1": {"ad": "%100 gram altın", "agirliklar": {"gram_altin": 1.0}},
    "P2": {"ad": "%50 gram altın, %50 S&P 500", "agirliklar": {"gram_altin": 0.5, "sp500": 0.5}},
    "P3": {"ad": "%40 gram altın, %40 S&P 500, %20 dolar", "agirliklar": {"gram_altin": 0.4, "sp500": 0.4, "dolar": 0.2}},
    "P4": {
        "ad": "Eşit ağırlık: altın, gümüş, BIST 100, S&P 500, dolar",
        "agirliklar": {"gram_altin": 0.2, "gram_gumus": 0.2, "bist100": 0.2, "sp500": 0.2, "dolar": 0.2},
    },
    "P5": {"ad": "P2'nin %90'ı + %10 Bitcoin", "agirliklar": {"gram_altin": 0.45, "sp500": 0.45, "bitcoin": 0.10}},
}

# CSV dosyalarının kaydedileceği klasörler
VERI_KLASORU = "data"
TL_KLASORU = "data/tl"
GOSTERGE_KLASORU = "data/gostergeler"
BACKTEST_KLASORU = "data/backtest"
PORTFOY_KLASORU = "data/portfoy"

# PNG grafiklerin kaydedileceği klasörler
GRAFIK_KLASORU = "grafikler"
GOSTERGE_GRAFIK_KLASORU = "grafikler/gostergeler"
BACKTEST_GRAFIK_KLASORU = "grafikler/backtest"
PORTFOY_GRAFIK_KLASORU = "grafikler/portfoy"


def dosya_yolu(ticker):
    """Verilen ticker'ın CSV dosyasının yolunu döndürür.

    Dosya adlarında sorun çıkarabilecek karakterleri (=, ^) temizler.
    Örnek: "^GSPC" -> "data/GSPC.csv", "USDTRY=X" -> "data/USDTRY_X.csv"
    """
    temiz_ad = ticker.replace("^", "").replace("=", "_")
    return f"{VERI_KLASORU}/{temiz_ad}.csv"


def tl_dosya_yolu(kod):
    """Verilen varlık kodunun TL serisi CSV dosyasının yolunu döndürür."""
    return f"{TL_KLASORU}/{kod}.csv"


def gosterge_dosya_yolu(kod, taban):
    """Verilen varlık ve tabanın gösterge CSV dosyasının yolunu döndürür."""
    return f"{GOSTERGE_KLASORU}/{kod}_{taban}.csv"


def gosterge_serileri():
    """Gösterge hesaplanacak tüm varlık-taban ikililerini liste olarak döndürür.

    Her varlığın TL tabanı vardır; USD tabanı sadece usd_ad tanımlıysa eklenir.
    """
    seriler = []
    for varlik in TL_VARLIKLAR:
        seriler.append({"varlik": varlik, "taban": "tl", "ad": varlik["ad"]})
        if varlik["usd_ad"]:
            seriler.append({"varlik": varlik, "taban": "usd", "ad": varlik["usd_ad"]})
    return seriler
