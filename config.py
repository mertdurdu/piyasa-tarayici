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

# CSV dosyalarının kaydedileceği klasör
VERI_KLASORU = "data"


def dosya_yolu(ticker):
    """Verilen ticker'ın CSV dosyasının yolunu döndürür.

    Dosya adlarında sorun çıkarabilecek karakterleri (=, ^) temizler.
    Örnek: "^GSPC" -> "data/GSPC.csv", "USDTRY=X" -> "data/USDTRY_X.csv"
    """
    temiz_ad = ticker.replace("^", "").replace("=", "_")
    return f"{VERI_KLASORU}/{temiz_ad}.csv"
