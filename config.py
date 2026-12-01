import os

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

# TL mevduat varlığının kodu ve faiz gelirinden kesilen stopaj oranı (0.15 = %15).
# Gerçekte stopaj tarih içinde değişmiştir; tek oran kullanmak bir basitleştirmedir.
MEVDUAT_KODU = "tl_mevduat"
MEVDUAT_STOPAJ_ORANI = 0.15

# Portföy backtest'indeki tek yön maliyetler. Mevduat yalnızca portföyde kullanıldığı
# için Faz 3 backtest'ine (ISLEM_MALIYETLERI) girmez.
PORTFOY_MALIYETLERI = {**ISLEM_MALIYETLERI, MEVDUAT_KODU: 0.0}

# Bir ayın TÜFE'sinin izleyen ayın kaçıncı günü yayımlanmış sayılacağı (bütün reel hesaplar, tufe.py).
# EVDS yayın tarihini vermez; TÜİK genelde ayın ilk günlerinde yayımladığı için temkinli bir gün seçildi.
TUFE_YAYIN_GUNU = 5

# TCMB EVDS API ayarları. Anahtar kodda tutulmaz, .env dosyasından okunur.
EVDS_ADRESI = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"
EVDS_BASLANGIC = "2002-01-01"
EVDS_PENCERE_YIL = 5  # API tek istekte en fazla 1000 satır döndürdüğü için veri parça parça çekilir
EVDS_SATIR_SINIRI = 1000

# ad: dosya adı, kod: EVDS seri kodu, aciklama: tablolarda görünen ad,
# pencere_yil (isteğe bağlı): tek istekteki yıl sayısı; günlük serilerde satır sınırı için kısa tutulur.
# EVDS'de BIST 30 getiri endeksi yok (2026-11-10'da seri listesinden kontrol edildi).
EVDS_SERILERI = [
    {"ad": "tufe", "kod": "TP.TUKFIY2025.GENEL", "aciklama": "TÜFE genel endeks (2025=100), aylık", "siklik": "aylık"},
    {"ad": "mevduat_faizi", "kod": "TP.TRY.MT02", "aciklama": "TL mevduat, 3 aya kadar vadeli, akım, ağırlıklı ortalama %, haftalık", "siklik": "haftalık"},
    {"ad": "bist100_getiri", "kod": "TP.MK.G.BILESIK", "aciklama": "BIST 100 getiri endeksi (XU100-CFNNTLTL), günlük",
     "siklik": "günlük", "pencere_yil": 3},
]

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
    "P6": {"ad": "%100 TL mevduat (kıyaslama)", "agirliklar": {"tl_mevduat": 1.0}},
    "P7": {"ad": "%40 gram altın, %40 S&P 500, %20 TL mevduat", "agirliklar": {"gram_altin": 0.4, "sp500": 0.4, "tl_mevduat": 0.2}},
    "P8": {"ad": "1/3 gram altın, 1/3 S&P 500, 1/3 TL mevduat", "agirliklar": {"gram_altin": 1 / 3, "sp500": 1 / 3, "tl_mevduat": 1 / 3}},
    "P9": {
        "ad": "%25 gram altın, %25 S&P 500, %25 dolar, %25 TL mevduat",
        "agirliklar": {"gram_altin": 0.25, "sp500": 0.25, "dolar": 0.25, "tl_mevduat": 0.25},
    },
    "P10": {
        "ad": "%25 gram altın, %25 S&P 500, %25 BIST 100, %25 TL mevduat",
        "agirliklar": {"gram_altin": 0.25, "sp500": 0.25, "bist100": 0.25, "tl_mevduat": 0.25},
    },
}

# Faz 4: P10'un gerçek araç maliyet testi (arac_maliyet.py). Bu değerler yalnızca
# yeni testte kullanılır, mevcut portföy sonuçlarını değiştirmez. Oranlar: 0.01 = %1.
ARAC_MEVDUAT_STOPAJ = 0.175  # 6 aya kadar vade, Karar 10041
ARAC_FON_STOPAJ = 0.175  # hisse yoğun olmayan fonlar, Karar 10041 ve 11107
ARAC_BIST_FON_UCRETLERI = [0.005, 0.015, 0.025]  # hisse yoğun endeks fonu, stopaj %0
ARAC_ALTIN_MAKAS = 0.015  # banka altın hesabı alış-satış farkı toplamı; VARSAYIM, her yöne yarısı
try:
    # Kişisel oran varsa git'e girmeyen config_yerel.py dosyasından okunur
    from config_yerel import ARAC_ALTIN_MAKAS  # noqa: F401
except ImportError:
    pass
ARAC_ALTIN_BSMV = 0.002  # altın hesabı alımında binde 2 BSMV
ARAC_ALTIN_FON_UCRETLERI = [0.01, 0.02]
ARAC_YABANCI_FON_UCRETLERI = [0.015, 0.025, 0.029]  # %2,9: AFA'nın yönetim ücreti
# Seçilen enstrümanlar (README "Enstrüman kararları"): S&P 500 = TMG, BIST 100 = DZE.
ARAC_SECILEN_SP_UCRETI = 0.025  # TMG yönetim ücreti; arama sonuçlarından, resmî sayfadan doğrulanmadı
ARAC_SECILEN_BIST_UCRETI = 0.019  # DZE yönetim ücreti; Deniz Portföy fon sayfası, 2026-11-10
ARAC_ETF_YILLIK_UCRET = 0.001
ARAC_ETF_SAKLAMA = 0.0006  # yıllık; Garanti BBVA Yatırım tarifesi (onbinde 6)
ARAC_ETF_KOMISYON = 0.003  # tek yön; Garanti BBVA Yatırım tarifesi (binde 3)
ARAC_ETF_DOVIZ_CEVIRME = 0.005  # tek yön; Garanti BBVA Yatırım tarifesi (binde 5)
ARAC_ETF_KAZANC_VERGISI = 0.15  # beyan edilen değer artışı; en düşük tarife dilimi, gerçek oran kişiye bağlı
ARAC_ETF_ENDEKSLEME = True  # %10 ve üzeri endeks artışında maliyet endekslenir (Yİ-ÜFE yerine TÜFE kullanılır)
ARAC_ENDEKSLEME_ESIGI = 0.10
ARAC_ABD_TEMETTU_STOPAJI = 0.20  # IRS Tablo 1, Türkiye portföy temettüsü
ARAC_SP500_TEMETTU_VERIMI = 0.015  # yıllık; VARSAYIM, izin verilen kaynaktan temettü serisi alınamadı

# CSV dosyalarının kaydedileceği klasörler
VERI_KLASORU = "data"
TL_KLASORU = "data/tl"
GOSTERGE_KLASORU = "data/gostergeler"
BACKTEST_KLASORU = "data/backtest"
PORTFOY_KLASORU = "data/portfoy"
EVDS_KLASORU = "data/evds"
ARAC_KLASORU = "data/araclar"

# İşlem veritabanı (git dışında). Kişisel bir yol gerekirse config_yerel.py'de tanımlanır.
VERITABANI_YOLU = "veritabani/portfoy.db"
try:
    from config_yerel import VERITABANI_YOLU  # noqa: F401
except ImportError:
    pass

# Şifreli yedeklerin (.ptyedek) yazılacağı klasörler. yedek_al.py her yedeği hepsine yazar.
# Varsayılan: OneDrive klasörünün içinde PiyasaTarayiciYedek/. OneDrive'ın yeri Windows'un
# OneDrive ortam değişkeninden okunur, kodda kişisel yol yoktur. OneDrive yoksa proje
# içindeki yedekler/ kullanılır (aynı disk olduğu için yedek_al.py uyarır).
# USB gibi ek ya da farklı yollar config_yerel.py'de tanımlanır, örnek:
#     YEDEK_KLASORLERI = [r"C:\Kullanici\OneDrive\PiyasaTarayiciYedek", r"E:\PiyasaTarayiciYedek"]
# Canlı veritabanı OneDrive'a konmaz; oraya yalnızca şifreli yedekler gider.
_ONEDRIVE = os.environ.get("OneDrive")
YEDEK_KLASORLERI = [os.path.join(_ONEDRIVE, "PiyasaTarayiciYedek")] if _ONEDRIVE else ["yedekler"]
try:
    from config_yerel import YEDEK_KLASORLERI  # noqa: F401
except ImportError:
    pass
# portfoy_durum.py son yedek bu kadar günden eskiyse ya da hiç yedek yoksa uyarır
YEDEK_UYARI_GUN = 7

# Yerel dashboard (baslat.py, dashboard_api.py). Veritabanına yalnızca okumak için bağlanır.
# Sunucu yalnızca bu adreste çalışır; başka bir adres (0.0.0.0 gibi) kodda reddedilir.
DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 8765
# Dashboard'da fiyatın tarihi ve kaynağı her zaman görünür. "Eski" etiketi yalnızca elle ve tefas_dosya
# kaynaklı fiyat bu kadar takvim gününden eskiyse çıkar. Fiyatlar ayda bir girildiği için portfoy_durum.py'nin
# 5 iş günü eşiği dashboard'da sürekli uyarı üretirdi; 35 gün, aylık rutinin bir hafta gecikmesine izin verir.
# portfoy_durum.py'nin kendi uyarısı (5 iş günü) değişmez.
DASHBOARD_FIYAT_ESKI_GUN = 35
# Açılış (ACILIS) değeri için yaklaşık fiyat: açılış günü ya da öncesine ait fiyat yoksa, açılıştan sonraki en
# fazla bu kadar takvim günü içindeki ilk fiyat kullanılır ve ekranda "yaklaşık" diye etiketlenir. Gerekçe: banka
# geçmiş tarihli fiyat vermediği için açılış günü fiyatı sonradan girilemeyebilir; bir hafta, haftalık fiyat
# girişinde açılış haftasının fiyatını kapsar. Yalnızca açılış değeri (dış akış ve "açılıştan bu yana"nın
# başlangıcı) içindir; günlük değerlemede geleceğe bakılmaz. Daha geç ilk fiyatta değer "hesaplanamadı" kalır.
ACILIS_YAKLASIK_FIYAT_GUN = 7
# Yıllık dengeleme günü (ay, gün). Ara dönemde dengeleme yapılmaz, sapma bandı yoktur.
DENGELEME_AY_GUN = (12, 31)
# Strateji portföyünün ay sonu reel düşüşü bu yüzdeyi geçerse: satış yok, sonraki dengeleme gününde
# zorunlu gözden geçirme. Dashboard bunu kural metni olarak gösterir; alarm değildir.
GOZDEN_GECIRME_REEL_DUSUS_YUZDE = 35
# Vadesiz hesapta kalan bir aylık gider tamponu (tam sayı TL). Kişisel olduğu için burada değer yoktur;
# isteğe bağlı olarak config_yerel.py'de tanımlanır, örnek: NAKIT_TAMPONU_TL = 30000
# Tanımlı değilse dashboard "fazla nakit" mesajını üretmez ve "tampon tanımlı değil" yazar.
NAKIT_TAMPONU_TL = None
try:
    from config_yerel import NAKIT_TAMPONU_TL  # noqa: F401
except ImportError:
    pass
# aylik.py'nin elle indirilen TEFAS dosyasını arayacağı klasör. İsteğe bağlı, config_yerel.py'de tanımlanır,
# örnek: INDIRILENLER_KLASORU = r"D:\Indirilenler". Tanımlı değilse Windows'un bilinen İndirilenler klasörü,
# sonra ev klasöründeki Downloads denenir; hiçbiri yoksa aylik.py klasörü sorar.
INDIRILENLER_KLASORU = None
try:
    from config_yerel import INDIRILENLER_KLASORU  # noqa: F401
except ImportError:
    pass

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


def evds_dosya_yolu(ad):
    """Verilen EVDS serisinin CSV dosyasının yolunu döndürür."""
    return f"{EVDS_KLASORU}/{ad}.csv"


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
