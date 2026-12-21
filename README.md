# Piyasa Tarayıcı

🇬🇧 English summary: [README.en.md](README.en.md)

Kişisel orta-uzun vadeli yatırım kararları için farklı varlıkların (döviz, metal, endeks, kripto) günlük verisini toplayan proje. İleride tüm varlıklar TL bazında trend, momentum ve volatilite açısından analiz edilecek ve kurala dayalı al/sat sinyalleri test edilecek.

**Şu anki aşama (Faz 3c):** Veri çekme, veri kalitesi kontrolü, TL dönüşümü, göstergeler, sabit kurallı backtest, sabit ağırlıklı portföy backtest'i, TL mevduat varlığı ve enflasyondan arındırılmış (reel) sonuçlar hazır. Ham fiyatlar `data/`, TCMB serileri `data/evds/`, TL serileri `data/tl/`, göstergeler `data/gostergeler/`, backtest sonuçları `data/backtest/`, portföy sonuçları `data/portfoy/` klasöründe.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `calistir.py` | Tüm adımları sırayla çalıştırır, veri tazeliğini kontrol eder, üretilen dosyaları özetler |
| `config.py` | Sembol ve TL varlık listeleri, kapanış saatleri, dosya yolları, veritabanı yolu, yedek klasörleri |
| `veri_cek.py` | Yahoo Finance'ten günlük veriyi indirip `data/` klasörüne kaydeder |
| `veri_kontrol.py` | CSV'leri okuyup veri kalitesi tablosunu yazdırır |
| `tl_donusum.py` | Ham serilerden TL bazında OHLC serilerini üretip `data/tl/` klasörüne kaydeder |
| `tl_grafik.py` | Her varlığın TL kapanış grafiğini logaritmik ölçekte `grafikler/` klasörüne kaydeder |
| `tl_kontrol.py` | TL serilerinin özet tablosunu ve %20'yi aşan günlerin ham seriyle karşılaştırmasını yazdırır |
| `gostergeler.py` | Her varlık ve taban için göstergeleri hesaplayıp `data/gostergeler/` klasörüne kaydeder |
| `gosterge_ozet.py` | Son kapanmış günün özet tablosunu yazdırır |
| `gosterge_grafik.py` | İki panelli gösterge grafiklerini `grafikler/gostergeler/` klasörüne kaydeder |
| `gosterge_dogrulama.py` | Göstergeleri bağımsız yöntemle yeniden hesaplar ve geleceğe bakma olmadığını test eder |
| `backtest.py` | Kuralları çalıştırır; sonuçları ve büyüme eğrilerini `data/backtest/` klasörüne kaydeder |
| `backtest_ozet.py` | Ana sonuç tablosunu yazdırır (TL, tam dönem, aylık kontrol) |
| `backtest_grafik.py` | Büyüme ve düşüş grafiklerini `grafikler/backtest/` klasörüne kaydeder |
| `backtest_dogrulama.py` | Backtest'i bağımsız işlem-işlem simülatörüyle yeniden kurar ve geleceğe bakma olmadığını test eder |
| `evds_cek.py` | TCMB EVDS'den TÜFE, mevduat faizi ve BIST 100 getiri endeksini indirip `data/evds/` klasörüne kaydeder; seri adı verilirse yalnızca o seriyi indirir |
| `tl_mevduat.py` | Aylık yenilenen TL mevduatın günlük endeksini üretip `data/tl/tl_mevduat.csv` dosyasına kaydeder |
| `portfoy_backtest.py` | Sabit ağırlıklı portföyleri çalıştırır; nominal ve reel sonuçları `data/portfoy/` klasörüne kaydeder |
| `portfoy_ozet.py` | Nominal/reel ana tabloları, yıl yıl getirileri, Aralık 2021 testini, reel düşüş, son dönem ve P4-P7-P10 karşılaştırma tablolarını yazdırır |
| `portfoy_grafik.py` | Portföy büyüme ve düşüş grafiklerini `grafikler/portfoy/` klasörüne kaydeder |
| `portfoy_dogrulama.py` | Dengeleme işlemlerini elle hesaplayıp motorla karşılaştırır, geleceğe bakma testi yapar |
| `mevduat_dogrulama.py` | Bir ayın mevduat getirisini ve reel CAGR'yi elle hesaplar, mevduat için geleceğe bakma testi yapar |
| `arac_maliyet.py` | P10'u gerçek araç maliyet ve vergi varsayımlarıyla çalıştırır, seçilen enstrümanlarla ayrı bir satır hesaplar; sonuçları `data/araclar/` klasörüne kaydeder |
| `arac_dogrulama.py` | Yeni motorun eski P10'u birebir ürettiğini, FIFO ve endeksleme hesabını, geleceğe bakmayı test eder |
| `veritabani.py` | İşlem veritabanının bağlantısı, şeması, göçleri ve sayı dönüşümleri |
| `portfoy_kayit.py` | Veritabanına doğrulamalı yazma fonksiyonları (komut satırı kullanır; dashboard yazmaz) |
| `islem_ekle.py` | Komut satırından kurum, hesap, ayak, strateji, işlem, vade, fiyat ve piyasa kodu girer; kaydetmeden önce özet gösterip onay ister |
| `fiyat_yukle.py` | Elle indirilen TEFAS "Fon Verileri" CSV dosyasındaki fiyatları, piyasa kodu eşlenmiş fonlar için veritabanına yükler (bkz. "Fiyat yükleme") |
| `tefas_dosya.py` | TEFAS CSV dosyasını katı kurallarla ayrıştırır; veritabanına dokunmaz, ağ kullanmaz |
| `ag_engeli.py` | Testlerde ve `veritabani_dogrulama.py`'de yerel olmayan ağ bağlantılarını engeller |
| `portfoy_durum.py` | Hesap ve kova değerlerini, geçerli stratejinin ağırlıklarını, yeni para dağılımı hesabını, FIFO maliyeti, uyarıları ve son yedeğin yaşını ekrana yazar; dosya yazmaz |
| `yedek_ortak.py` | Şifreli yedeğin ortak parçaları: anlık görüntü, AES-256-GCM şifreleme ve çözme, güvenli dosya yazma |
| `yedek_al.py` | Veritabanının şifreli yedeğini alır, tanımlı her klasöre yazar ve her dosyayı geri okuyarak doğrular |
| `yedek_geri_yukle.py` | Yedeği çözüp kontrol eder; yeni bir dosyaya ya da onayla canlı veritabanının yerine yükler, `--kontrol` ile yalnızca karşılaştırır |
| `aylik.py` | Aylık rutin sihirbazı: adımları sırayla, onaylı yürütür; yazmayı komutlar yapar |
| `aylik.cmd` | Windows kısayolu: `.venv` Python'uyla `aylik.py` çalıştırır, sonda bekler |
| `veritabani_dogrulama.py` | Geçici veritabanında örnek senaryoyu elle hesaplanmış değerlerle karşılaştırır; kısıtları, geleceğe bakmayı, yedekleme ve geri yüklemeyi test eder |
| `tests/` | pytest testleri: `veritabani_dogrulama.py`'yi çalıştıran test, Hypothesis özellik testleri, `denetci_kontrol.py` testleri (bkz. "Geliştirme ve CI") |
| `denetci_kontrol.py` | Denetçinin sızıntı kontrolleri: `.env` anahtarı ve `config_yerel.py` değerleri git'e girecek dosyalarda geçiyor mu; değer yazdırmaz |
| `pyproject.toml` | Yalnızca ruff ve pytest ayarları (proje paket olarak kurulmaz) |
| `.github/workflows/ci.yml` | GitHub Actions iş akışı: gitleaks, ruff, pytest (Linux ve Windows), pip-audit, arayüz (npm audit, tip, vitest, derleme), uçtan uca (Playwright, demo) |
| `.github/dependabot.yml` | Haftalık bağımlılık güncelleme önerileri (pip, npm, GitHub Actions; 14 gün bekleme) |
| `requirements-kilit.txt` | Bütün Python paketleri (dolaylılar dahil) tam sürümle; CI ve yerel kurulum bu dosyadan yapılır |
| `baslat.py` | Yerel dashboard'u başlatır: salt-okuma API ve derlenmiş arayüz, yalnızca `127.0.0.1:8765` (bkz. "Dashboard") |
| `dashboard.cmd` | İsteğe bağlı Windows kısayolu: sanal ortamı etkinleştirip `python baslat.py` çalıştırır (yollar göreli) |
| `dashboard_api.py` | Dashboard'un salt-okuma API'si (FastAPI, yalnızca GET); hesapları mevcut fonksiyonlarla yapar |
| `tufe.py` | Tek reel hesap kuralı (dönem eşleme + yayın kapısı); dashboard ve backtest'lerin bütün reel hesapları bunu kullanır |
| `demo_veri.py` | Dashboard için uydurma demo verisi (sabit tohum; yalnızca verilen boş klasöre yazar) |
| `openapi_yaz.py` | API'nin OpenAPI şemasını sunucu açmadan `arayuz/openapi.json`'a yazar |
| `arayuz/` | Dashboard arayüzü: React, Vite, TypeScript (strict), Tailwind; `npm run build` ile `arayuz/dist/` |

## Kurulum

Python 3.12 veya üstü gerekir; işlem veritabanı `sqlite3`'ün `autocommit` ayarını kullanır. Sanal ortam oluşturup etkinleştirin ve paketleri kurun (Windows PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-kilit.txt   # bütün paketler, dolaylı bağımlılıklar dahil, tam sürümle
```

`requirements.txt` (çalışma zamanı) ve `requirements-dev.txt` (geliştirme) doğrudan bağımlılıkların listesidir; kurulum ve CI kilit dosyasından yapılır (bkz. "Bağımlılıklar"). Dashboard arayüzü için ayrıca Node.js 24 gerekir (bkz. "Dashboard").

TCMB verileri için proje klasöründe bir `.env` dosyası oluşturup EVDS anahtarınızı `EVDS_API_KEY` adıyla yazın. Bu dosya `.gitignore` içindedir; anahtarı hiçbir yere kopyalamayın. Kod anahtarı yalnızca çalışma anında okur ve ekrana yazmaz.

## Çalıştırma

Sanal ortam etkinken tüm adımlar tek komutla çalışır:

```powershell
python calistir.py
```

Veriyi yeniden indirmeden mevcut verilerle çalıştırmak için:

```powershell
python calistir.py --indirmeden
```

`calistir.py` her adımın adını ve sonucunu yazar; bir adım hata verirse durur ve hangi adımda durduğunu söyler. Sonunda toplam süreyi, bu çalışmada yazılan dosyaları ve ekrana yazılan raporları listeler.

**Tazelik kontrolü:** İndirme adımlarının sonuncusu olan `evds_cek.py`'nin sırasında (`--indirmeden` ile de) her kaynak serinin son kapanmış gününün bugünden kaç iş günü geride olduğu tablo halinde yazılır. 5 iş gününden eski seriler için uyarı verilir ve uyarı sonda tekrarlanır; çalışma durmaz. Son kapanmış gün, TL dönüşümündeki kuralla bulunur. Aylık TÜFE için ay sonu esas alınır. İş günü hafta içi günlerdir, resmi tatiller dikkate alınmaz. Aylık ve haftalık serilerde yayın takvimi nedeniyle bu uyarı veri güncel olsa da çıkabilir.

### Adım adım çalıştırma

Sırasıyla `calistir.py`'nin çalıştırdığı adımlar:

```powershell
python veri_cek.py
python veri_kontrol.py
python tl_donusum.py
python tl_grafik.py
python tl_kontrol.py
python gostergeler.py
python gosterge_ozet.py
python gosterge_grafik.py
python gosterge_dogrulama.py
python backtest.py
python backtest_ozet.py
python backtest_grafik.py
python backtest_dogrulama.py
python evds_cek.py
python tl_mevduat.py
python portfoy_backtest.py
python portfoy_ozet.py
python portfoy_grafik.py
python portfoy_dogrulama.py
python mevduat_dogrulama.py
python arac_maliyet.py
python arac_dogrulama.py
python veritabani_dogrulama.py
```

`veri_cek.py` her çalıştığında sembollerin tüm geçmişini yeniden indirir ve eski CSV'lerin üzerine yazar.

## Kontrol tablosu nasıl okunur

- **NaN:** Tüm sütunlardaki toplam eksik değer sayısı.
- **Sıfır/negatif:** Open, High, Low veya Close değerlerinden en az biri sıfır ya da negatif olan satır sayısı.
- **|getiri|>%20:** Kapanış fiyatına göre günlük getirisi mutlak değerce %20'yi aşan gün sayısı. Bunlar veri hatası da olabilir, gerçek fiyat sıçraması da; tarihleri tablonun altında listelenir.
- **Close≈Open:** Tüm geçmişte Close ile Open farkının %0,05'in altında olduğu günlerin oranı. Yüksek oran, Close'un gerçek bir gün sonu fiyatı olmadığına işaret edebilir. Erken dönemde yalnızca kapanış fiyatı bulunan serilerde (örneğin ^GSPC) oran bu yüzden de yükselir.
- **Son satır uyarıları:** Son satır bugüne aitse veya CSV indirildiği anda o gün henüz kapanmamışsa uyarı verilir. Kapanış saatleri `config.py` içindedir.

## Veri notları

### TL dönüşümünde kur eşleştirmesi (karar)

Faz 2'de USD fiyatlı varlıklar TL'ye çevrilirken **`t` günü fiyatı, USDTRY'nin `t+1` günü `Open` değeriyle** eşleştirilecek.

Gerekçe: Yahoo'nun döviz serilerinde `Close`, gerçek gün sonu fiyatı gibi davranmıyor. 2024-2026 arasında USDTRY günlerinin %98'inde `Close` ile `Open` farkı %0,05'in altında; GC=F için bu oran %4. Örneğin 2018-08-10'da gün içi en yüksek 6,78 iken `Close` 5,55 ve kriz hareketinin çoğu 13 Ağustos'a yazılmış. Bu yüzden `t` günü kapanışını aynı günün döviz `Close` değeriyle çarpmak, gün sonu fiyatını günün başındaki kurla eşleştirmek olur. `t` gününün sonuna en yakın kur, `t+1` günü `Open` değeridir.

**Hafta sonu ve tatiller:** Buradaki `t+1`, her zaman `t` tarihinden sonraki ilk USDTRY satırı demektir. Örneğin altın ve S&P 500'ün Cuma kapanışı ile kripto paraların Cuma, Cumartesi ve Pazar fiyatları, Pazartesi günkü USDTRY `Open` değeriyle çevrilir. Open, High, Low ve Close aynı günün kuruyla çevrilir.

**Son günler:** Kurun sonraki satırı henüz oluşmadığı için en son gün TL'ye çevrilemez ve serilerden atılır. Kapanmamış veya geçici son satırlar da atılır; bu kural kur serisi için de geçerlidir, yani geçici bir satırın `Open` değeri kur olarak kullanılmaz. BIST 100 zaten TL olduğu için kura ihtiyaç duymaz, bu yüzden diğerlerinden bir satır daha uzun olabilir.

### Dolar ve Euro serilerinde High ve Low

Dolar (TL) ve Euro (TL) için kapanış, kendi serisinin sonraki satırının `Open` değeridir. Bu yeni kapanış, Yahoo'nun o günkü High-Low aralığının dışına düşebilir (USDTRY'de satırların %21'i). Bu durumda:

- `Open` ham değer olarak kalır, `Close` kurala göre belirlenir.
- `High = max(ham High, Open, yeni Close)` ve `Low = min(ham Low, Open, yeni Close)` olur.

Kapanışı aralığın içine kırpmak yerine aralık genişletildi, çünkü Dolar (TL) kapanışı diğer varlıkları çevirirken kullanılan kurla aynı kalmalıdır. Genişleme genelde küçüktür (medyan %0,11), ancak kurun çok dar aralıkta hareket ettiği 2024-2026 döneminde USDTRY'nin medyan günlük aralığını %0,18'den %0,24'e çıkarır. High-Low kullanan volatilite ölçümlerinde bu dikkate alınmalıdır.

### Diğer notlar

- **Son satır yarım gün olabilir:** Script piyasa kapanmadan çalışırsa son satır kesinleşmemiş olur (döviz serilerindeki Pazar tarihli satır da böyledir). `veri_kontrol.py` bu durumda uyarı verir; analizde bu satır kullanılmamalıdır.
- **Hacim verisine güvenilmemeli:** Döviz serilerinde hacim her gün 0. XU100 hacmi 2020-07-27'de yaklaşık 116 kat düşüyor, yani birimi değişmiş. SI=F'te yakın tarihlerde bile 4 ve 56 gibi anlamsız değerler var.
- **Altın ve gümüş vadeli seridir:** `GC=F` ve `SI=F` spot fiyat değil, vadeli işlem kontratlarından oluşan serilerdir.
- **Altın ve gümüşte eski tarihli OHLC tutarsızlığı:** Yahoo verisindeki bazı satırlarda Open veya Close, High-Low aralığının dışında. TL serisinde gram altında 298 (2005-2011), gram gümüşte 243 (2006-2011) satır böyledir. Bu seriler yalnızca çarpılarak çevrildiği için bu satırlar düzeltilmedi.
- **TL analizi 2005'ten başlar:** USDTRY verisi 2005-01-03'te başladığı için tüm TL serileri bu tarihten başlatılır (Bitcoin ve Ethereum kendi ilk tarihlerinden). Her varlık kendi işlem günü takviminde kalır.

## Göstergeler

### İki taban

- **TL tabanı (8 varlık):** `data/tl/` serileri. Soru: "Bu yatırım TL olarak bana ne kazandırdı?"
- **USD tabanı (6 varlık):** Altın, gümüş, S&P 500, Bitcoin ve Ethereum için ham USD serisi; BIST 100 için TL serisinin, `t`'den sonraki ilk USDTRY satırının `Open` değerine bölünmüş hali. Dolar ve Euro için USD tabanı yoktur. Soru: "Bu varlık, dolar tutmaktan daha iyi mi?"

Altın ve gümüşün USD tabanı ons fiyatıdır, gram değildir; yüzdesel göstergeler bundan etkilenmez. USD tabanındaki seriler ham verinin tüm geçmişini kullanır, BIST 100 (USD) ise 2005-01-03'te başlar.

Son tarihler tabana göre değişebilir. TL serileri ve BIST 100 (USD), kurun sonraki satırına ihtiyaç duyduğu için ham USD serilerinden bir veya iki gün geride kalabilir.

### Hesaplamalar

Pencereler satır sayısıyla değil **takvim günüyle** tanımlıdır, böylece 7 gün işlem gören kripto ile 5 gün işlem gören varlıklar aynı zaman dilimini kapsar. `t` günündeki pencere `(t - pencere, t]` aralığıdır. Pencere dolmadan değer üretilmez.

| Gösterge | Tanım |
|---|---|
| Trend | Kapanışın 280 takvim günlük basit ortalaması ve fiyatın bu ortalamaya yüzde uzaklığı |
| Momentum | 91 ve 365 takvim günü önceki fiyata göre getiri. O tarih işlem günü değilse önceki son işlem günü kullanılır |
| Volatilite | Günlük log getirilerinin 91 takvim günlük standart sapması, yıllıklaştırılmış, yüzde olarak |
| Volatilite rejimi | Güncel volatilitenin son 1095 takvim günündeki yüzdelik sırası: 20'nin altı Düşük, 80'in üstü Yüksek, arası Normal |

Volatilite, High-Low yerine kapanış getirilerinden hesaplanır. Böylece altın ve gümüşteki eski OHLC tutarsızlıkları ile Dolar ve Euro'daki High/Low genişletmesi sonucu etkilemez.

**Yıllık gözlem sayısı** `config.py`'de varlık başına sabittir: Dolar ve Euro 260, altın, gümüş ve S&P 500 252, BIST 100 250, kripto 365. Bu değerler verideki gerçek yıllık satır sayısına karşılık gelir. Çalışma anında veriden hesaplanmaz, çünkü o zaman seri uzadıkça geçmiş günlerin volatilitesi de değişirdi.

`gosterge_dogrulama.py`, ortalama, volatilite ve yüzdelik sırayı pandas `rolling` kullanmadan yeniden hesaplar. Ayrıca tüm serilerde son 30 gün silindiğinde, seri ortadan kesildiğinde ve gelecek fiyatlar bozulduğunda önceki değerlerin hiç değişmediğini test eder.

## Backtest

Parametreler sabittir, optimizasyon yapılmaz. Varlıklar: gram altın, gram gümüş, BIST 100, S&P 500, Bitcoin, Ethereum. Piyasa dışı varlık dolardır.

| Kural | Varlıkta kalma koşulu |
|---|---|
| AL_TUT | Her zaman (kıyaslama) |
| TREND | Kapanış 280 günlük ortalamanın üstünde |
| MOMENTUM | 12 aylık momentum pozitif |
| TREND_MOMENTUM | İkisi birden |
| SADECE_DOLAR | Hiçbir zaman (kıyaslama) |

Her kural TL ve USD sinyal tabanıyla, günlük, haftalık ve aylık kontrolle çalıştırılır; işlem her durumda varlık ile dolar arasındadır. Tüm kombinasyonlar `data/backtest/sonuclar.csv` dosyasındadır (`maliyet_carpani` 1 normal, 2 iki kat maliyet). AL_TUT ve SADECE_DOLAR sinyal kullanmadığı için tek satırdır (`sinyal_tabani` ve `siklik` "-"). Maliyetler `config.py` içindeki `ISLEM_MALIYETLERI` ile değiştirilebilir.

### Varsayımlar

- **Dolarda beklerken getiri sıfırdır.** Dolar faizi yok sayılır. Bu, dolarda geçirilen süreyi gerçekte olabileceğinden kötü gösterir.
- **İşlem zamanı:** Kontrol gününün kapanışındaki sinyal, varlığın bir sonraki işlem günü kapanışında uygulanır. Kontrol günü, varlığın kendi takvimindeki haftanın veya ayın son işlem günüdür.
- **Kur gecikmesi istisnası:** Sinyal fiyatı kurdan geçiyorsa (TL sinyalleri ve BIST 100'ün USD sinyali), işlem o kurun oluştuğu ilk kapanıştan önce yapılamaz. Kriptonun Cuma ve Cumartesi TL fiyatları Pazartesi kurunu içerdiği için bu günlerin sinyali Pazartesi kapanışında uygulanır; aynı güne birden çok karar düşerse sonuncusu geçerlidir. Bu kural olmasaydı işlem, henüz oluşmamış kuru görmüş olurdu.
- **Maliyet:** Her yön değişiminde pozisyon değerinin üzerinden tek yön maliyet düşülür. Dönem sonunda varlık satılmış sayılmaz.
- **Başlangıç:** Para dolarda başlar, ilk pozisyon ilk geçerli günün sinyaliyle bir sonraki kapanışta alınır. Bu yüzden AL_TUT da bir giriş maliyeti öder.
- **Ortak başlangıç tarihi:** Tüm kurallar, TL ve USD sinyallerinin hepsinin geçerli olduğu ilk günde başlar. Gerekli 12 aylık geçmiş nedeniyle bu tarih altın, gümüş, BIST ve S&P için 2006-01-03, Bitcoin için 2015-09-17, Ethereum için 2018-11-09'dur.
- **Takvim ve kur:** Her varlık kendi işlem günlerinde çalışır. TL değeri, USD değeri çarpı `t`'den sonraki ilk USDTRY satırının `Open` değeridir.

### Ölçüler

- **Dönemler:** Tam dönem, 2005-2015 ve 2016-2026. Alt dönemler aynı kesintisiz çalışmanın dilimleridir, her dönem yeniden başlatılmaz; taban değer dönem öncesindeki son kapanıştır. Bir yıldan kısa dönemler için ölçü üretilmez, bu yüzden Bitcoin ve Ethereum'un 2005-2015 satırı yoktur.
- **Yıllık volatilite:** Eğrinin günlük log getirilerinin standart sapması, varlığın yıllık gözlem sayısıyla yıllıklaştırılır. Getiri/volatilite oranı CAGR bölü bu değerdir.
- **En kötü takvim yılı:** Yıl tam değilse `en_kotu_yil_kismi` True olur.

## Portföy backtest'i

Ağırlıklar sabittir, optimizasyon yapılmaz; tüm hesaplar TL cinsindendir. Portföyler `config.py` içindeki `PORTFOYLER` ile tanımlıdır.

| Portföy | İçerik |
|---|---|
| P0 | %100 dolar (kıyaslama) |
| P1 | %100 gram altın |
| P2 | %50 gram altın, %50 S&P 500 |
| P3 | %40 gram altın, %40 S&P 500, %20 dolar |
| P4 | %20'şer: gram altın, gram gümüş, BIST 100, S&P 500, dolar |
| P5 | P2'nin %90'ı + %10 Bitcoin |
| P6 | %100 TL mevduat (kıyaslama) |
| P7 | %40 gram altın, %40 S&P 500, %20 TL mevduat |
| P8 | 1/3 gram altın, 1/3 S&P 500, 1/3 TL mevduat |
| P9 | %25 gram altın, %25 S&P 500, %25 dolar, %25 TL mevduat |
| P10 | %25 gram altın, %25 S&P 500, %25 BIST 100, %25 TL mevduat |

Her portföy üç dengelemeyle (yok, yıllık, çeyreklik) çalıştırılır. P0-P5 filtreli ve filtresiz, TL mevduatlı P6-P10 yalnızca filtresizdir. Tüm kombinasyonlar `data/portfoy/sonuclar.csv`, yıl yıl getiriler `data/portfoy/yillik_getiriler.csv` dosyasındadır.

### Kurallar

- **Kovalar:** Dolar dışındaki her varlık kendi kovasında tutulur. Kova ya varlıkta ya dolardadır. Dolar payı ve aktarımların nakit akışı kasada durur.
- **Trend filtresi:** Her varlığın kovası, Faz 3'teki TREND kuralına göre (USD sinyali, aylık kontrol, ertesi gün işlem, kur gecikmesi istisnası) trend altındayken dolara geçer, trende dönünce geri alınır. Filtre tüm varlıklara aynı uygulanır. Filtre dışı hâlde kova hep varlıktadır.
- **Değerleme:** Portföy her gün her varlığın son bilinen TL değeriyle hesaplanır. Takvim tüm varlıkların birleşimidir; Bitcoin takvimi yalnızca P5'te kullanılır, bu yüzden P5 7 gün, diğerleri hafta içi takvimindedir (yıllık gözlem 365 ve 261).
- **Dengeleme:** Karar, yılın veya çeyreğin son portföy gününün değerleriyle alınır. Hedef tutar `ağırlık × (toplam değer − tahmini maliyet)` olur, böylece işlem maliyeti de karşılanır. Her varlığın emri, kararın ardından kendi bir sonraki işlem gününde (ve karar gününün kuru oluştuktan sonra) kapanıştan uygulanır. Kovası dolardaki varlıkta aktarım dolar olarak yapılır, maliyet oluşmaz.
- **Aynı gün filtre ve dengeleme:** Önce filtre çıkışı, sonra aktarım, en son filtre girişi yapılır; aynı varlık o gün bir işlem sayılır.
- **Başlangıç ve maliyet:** Para dolarda başlar, her kova ilk işlem gününde varlığa geçer ve giriş maliyeti öder. Maliyetler Faz 3 oranlarıdır, dolar kovasında maliyet yoktur. Dönem sonunda satış yapılmış sayılmaz.
- **Dönemler:** Tam dönem 2006-01-03'te başlar. P5 için Bitcoin dönemi 2015-09-17'de başlar; karşılaştırma için tüm portföyler bu tarihten ayrıca çalıştırılır (`calisma` sütunu "btc"). Alt dönemler kesintisiz çalışmanın dilimleridir.

`portfoy_dogrulama.py`, ilk dengelemeleri ham verilerden elle hesaplar, dengelemesiz portföyleri Faz 3 kova eğrilerinin ağırlıklı toplamıyla karşılaştırır ve geleceğe bakma testleri yapar.

## TL mevduat ve reel getiri

### EVDS serileri

| Veri | EVDS kodu | Veri grubu | Sıklık |
|---|---|---|---|
| TÜFE genel endeksi (2025=100) | `TP.TUKFIY2025.GENEL` | `bie_tukfiy2025` | Aylık, 2005-01'den |
| TL mevduat, 3 aya kadar vadeli, ağırlıklı ortalama, akım | `TP.TRY.MT02` | `bie_mt100h` | Haftalık (Cuma), 2002-01'den |
| BIST 100 getiri endeksi (XU100-CFNNTLTL), kapanış | `TP.MK.G.BILESIK` | `bie_mkbrgn` | İş günü, 2002-01'den indirilir |

Seri kodları EVDS'nin kendi veri grubu ve seri listesinden alınmıştır. Getiri endeksi temettüleri yeniden yatırılmış (brüt) sayar ve BIST fonlarının takip başarısını ölçmek için kullanılır; mevcut backtest'ler fiyat serisiyle çalışmaya devam eder. EVDS'de BIST 30 getiri endeksi yoktur.

- **Neden akım?** Stok seri (`TP.MT210AGS.TRY.MT02`) o an bankalarda duran tüm mevduatın ortalamasıdır, faiz değişimini geç yansıtır ve aylıktır. Akım seri ilgili haftada açılan veya yenilenen mevduatı ölçer; her ay yenilenen mevduat varsayımına uyan budur.
- **Neden toplam TL, tasarruf değil?** Tasarruf mevduatı ayrımı (`TP.TRYTAS.MT02`) 2012-07'de başlar, portföyler 2006'da. Toplam seri tasarruf ve ticari mevduatı birlikte içerir; iki serinin yıllık ortalamaları 2012 sonrasında yakındır (en büyük fark 2023'te yaklaşık 1 puan).
- **TÜFE tabanı:** Güncel resmi taban 2025=100'dür. Eski 2003=100 serisiyle (`TP.GENENDEKS.T1`) aylık değişimler arasında en fazla 0,007 puan fark vardır.
- **API:** Adres `evds3.tcmb.gov.tr/igmevdsms-dis/`, anahtar HTTP başlığında gönderilir. API tek istekte en fazla 1000 satır döndürdüğü için veri beşer yıllık, günlük serilerde üçer yıllık parçalar halinde çekilir (`pencere_yil`); satır sınırına ulaşılırsa kod hata verir. `python evds_cek.py bist100_getiri` yalnızca adı verilen seriyi indirir, diğer dosyalara dokunmaz.

### Mevduat endeksi

- **Faiz yorumu:** TCMB'nin metaverisine göre bu oran **yıllık bileşik** (efektif) faizdir. Bu yüzden `d` günlük brüt getiri `(1 + faiz) ^ (d / 365) - 1` olarak hesaplanır, `faiz × d / 365` olarak değil. Oranı basit faiz gibi kullanmak 2006'dan bu yana yıllık getiriyi yaklaşık %16,0'dan %18,2'ye şişirirdi.
- **Açılış faizi:** Her ayın ilk günü açılan mevduat, ay başından kesin olarak önceki son haftalık faizi alır, böylece ayın sonraki haftalarının faizi kullanılmaz. Ayın kendi ortalamasını kullanmanın farkı küçüktür (%16,07'ye karşı %16,02) ama geleceğe bakma içerirdi.
- **Vade ve tahakkuk:** Bir aylık mevduat, 3 aya kadar vadeli serinin faiziyle hesaplanır. Faiz ay içinde gün sayısıyla doğrusal tahakkuk eder; her ayın ilk günü anapara ve net faiz yenilenir.
- **Stopaj:** Faiz gelirinden `config.py` içindeki `MEVDUAT_STOPAJ_ORANI` (varsayılan %15) düşülür. **Gerçekte stopaj oranı tarih içinde değişmiştir ve vadeye göre farklılaşmıştır; tek oran kullanmak bir basitleştirmedir.** Stopajsız durumda mevduatın yıllık getirisi yaklaşık %19,1, %15 stopajla %16,0'dır.
- **Takvim ve maliyet:** Endeks Dolar (TL) takvimindedir, bu yüzden P0-P5'in takvimi ve sonuçları değişmez. İşlem maliyeti sıfırdır.
- **Portföyde:** Para diğer varlıklarda olduğu gibi dolarda başlar, mevduat ilk işlem gününde alınır. P6'nın −%0,7'lik en büyük düşüşü, ilk gün dolarda geçen bu güne aittir, mevduatın kendisinden gelmez.

### Reel getiri

- **Yöntem:** Reel CAGR = `(1 + reel dönem nominal CAGR) / (1 + yıllık ortalama enflasyon) - 1`. Yıllık ortalama enflasyon, reel dönemin toplam TÜFE değişiminin yıllıklaştırılmış halidir.
- **Tek kural (`tufe.py`):** Her tarih kendi ayının TÜFE'siyle eşleştirilir, ancak o ayın TÜFE'si hesap tarihinde yayımlanmışsa (ay sonu + `TUFE_YAYIN_GUNU` gün). Hesap tarihi koşunun takvim bitişidir (bütün serilerin ortak son günü); bugünün tarihine bağlı değildir, aynı veri her gün aynı sonucu verir. TÜFE'si yayımlanmamış sondaki günler reel hesaba girmez: bugünkü veride eğri 05.11.2026'da, reel dönem 30.10.2026'da biter (Bitcoin'li takvimde 31.10.2026). 2006-01-03 başlangıcı Ocak 2006 endeksini kullanır. Tam yıllarda yıllık değişim Aralık/Aralık enflasyonudur (önceki kuralla aynı sonuç); son kısmi yılda reel dönemin sonuna kadardır. TÜFE serisinden önce başlayan eğri ya da TÜFE serisinde ay boşluğu hata verir.
- **Nominal tam dönem, reel kısaltılmış dönem:** Nominal ölçüler (CAGR, düşüş, volatilite, en kötü yıl, işlem/yıl) tam dönemdedir; reel ölçüler reel dönemdedir. Aynı satırda `(1 + reel_donem_nominal_cagr_yuzde) / (1 + yillik_enflasyon_yuzde) = 1 + reel_cagr_yuzde` sağlanır; tam dönem nominal CAGR'ı enflasyona bölmek reel CAGR'ı vermez. Reel dönem bir yıldan kısaysa reel sütunlar boş kalır, satır düşmez.
- **Sonuç dosyaları:** `sonuclar.csv`: `reel_hesap_tarihi`, `reel_son_gun`, `reel_donem_nominal_cagr_yuzde`, `yillik_enflasyon_yuzde`, `reel_cagr_yuzde` ve en kötü reel yıl sütunları. `yillik_getiriler.csv`: `tufe_yuzde`, `reel_getiri_yuzde` ve `reel_son_gun` (kısmi yılda dolu; nominal `getiri_yuzde` son veri gününe kadardır).
- **Resmi TÜFE kullanılmıştır.** Farklı kurumların enflasyon ölçümleri farklı sonuç verebilir; daha yüksek bir enflasyon ölçüsü tüm reel getirileri düşürür.

### Reel düşüş ve son dönem tabloları

- **Reel düşüş:** Reel CAGR ile aynı tek kural. Ana rakam ay sonu eğrisidir (her ayın son portföy günü, reel dönem içinde); günlük reel düşüş yanında yan not olarak durur. Tablo P0-P10 için yıllık dengeleme ve filtresiz tam dönemdir; P5 Bitcoin döneminden başlar. Reel bitiş satır başına yazılır.
- **Yayın günü varsayımı:** EVDS yayın tarihini vermediği için bir ayın endeksi izleyen ayın 5. günü yayımlanmış sayılır (`config.py` içinde `TUFE_YAYIN_GUNU`). Yeni kuralda yayın günü değerin hangi ayın TÜFE'siyle bölündüğünü değiştirmez, yalnızca reel dönemin nerede bittiğini belirler. Bugünkü veride (hesap tarihi 05.11.2026) 5'ten büyük bir yayın günü Ekim TÜFE'sini yayımlanmamış sayar ve reel dönem 30.09.2026'da biter (P10 reel CAGR %5,68 yerine %5,96).
- **Önceki kural:** Reel CAGR ve yıllık reel getiriler eskiden tarihi en yakın ay sonunun TÜFE'siyle, reel düşüş günlük eğriyi yayımlanmış son TÜFE ile eşliyordu. Parça 0'dan beri ikisi de `tufe.py`'deki tek kuralı kullanır (P10 reel CAGR %5,73 → %5,68, günlük reel düşüş −%38,84 → −%32,14; ay sonu düşüş −%27,67 aynı).
- **Yorum:** Günlük reel düşüşler çoğunlukla Aralık 2021'deki kısa süreli kur zirvesinden (17.12.2021) başlar; bu ay içi bir kur sıçramasıdır ve ay sonu eğrisinde görünmez, bu yüzden ana rakam ay sonudur. TÜFE aylık basamaklarla değiştiği için günlük reel eğri ay başlarında sıçrar.
- **Son dönem:** 2023-2026 (kısmi) için P0, P1, P2, P6, P7 ve P8'in nominal ve reel getirisi, TÜFE değişimi ve mevduat faizinin yıllık ortalaması gösterilir. Faiz ortalaması haftalık serinin brüt, yıllık bileşik, stopaj öncesi değeridir; portföyün gerçekleşen getirisi stopaj ve açılış faizi gecikmesi nedeniyle bundan farklıdır.

### P4, P7 ve P10 karşılaştırması

P10'un mantığı yarısı döviz bazlı (altın, S&P 500), yarısı TL bazlı (BIST 100, mevduat) bir dağılımdır. `portfoy_ozet.py`, yıllık dengeleme ve filtresiz tam dönem için P4, P7 ve P10'un nominal/reel CAGR, en büyük düşüş (tarih ve toparlanmayla), volatilite ve en kötü yıl ölçülerini ve 2018, 2021-2025 yıllarının reel getirilerini yan yana yazdırır. S&P 500 ve BIST 100 fiyat endeksi olduğundan temettüler bu portföylerin getirisine dahil değildir.

`mevduat_dogrulama.py`, Mart 2024 mevduat getirisini ham faizden, P7'nin reel CAGR'sini ham TÜFE'den tek kuralın bağımsız yazımıyla (`tufe.py` kullanmadan, hesap tarihi eğrinin son günü) elle hesaplar ve mevduat endeksi için geleceğe bakma testi yapar. Portföy düzeyindeki geleceğe bakma testi P6-P10 için `portfoy_dogrulama.py` içindedir; aynı dosyanın 7. bölümü P10, P4 ve P7'nin reel CAGR'ını, ay sonu ve günlük reel düşüşünü ve 2022 reel getirisini aynı bağımsız yazımla denetler.

## Karar

Hedef portföy **P10**: %25 gram altın, %25 S&P 500, %25 BIST 100, %25 TL mevduat; yıllık dengeleme, filtresiz.

Gerekçe:

- P4, P7 ve P10 karşılaştırmasında nominal en büyük düşüşü en düşük (−%22,9) ve dalgalanması en az (yıllık %11,5) olan portföydür.
- Yarısı döviz bazlı (altın, S&P 500), yarısı TL bazlı (BIST 100, mevduat) ilkesiyle testten önce tanımlandı.
- P7, 2022'de reel −%24,6 ile en kırılgan çıktı.

Notlar:

- P10, bu üç portföy içinde reel getirisi en düşük olandır (yıllık +%5,7; P4 +%7,3; P7 +%7,9; reel dönem 30.10.2026'da biter).
- P10 tanımlanırken P0-P9'un sonuçları biliniyordu. Bu yüzden P10'un sonucu tamamen bağımsız bir sınama sayılmaz.

## Gerçek araçlar

P10 endekslerle test edildi; bu bölüm aynı portföyü gerçek araç maliyetleri ve vergilerle yeniden çalıştırır. **Gerçek fon fiyatı kullanılmaz:** fon geçmişini kurallara uygun otomatik çekecek bir kaynak bulunamadı. Bu bir öneri değil, karşılaştırmadır. Ayrıntılı rapor `raporlar/faz4_araclar.md` dosyasındadır (yerel).

### Doğrulanan vergi kuralları

| Konu | Kural | Kaynak |
|---|---|---|
| Altın, yabancı hisse, para piyasası fonları | %17,5 (9.7.2025 ve sonrası alımlar) | [Karar 10041](https://www.resmigazete.gov.tr/eskiler/2025/07/20250709-6.pdf), [Karar 11107](https://www.resmigazete.gov.tr/eskiler/2026/03/20260327-5.pdf) |
| Hisse senedi yoğun fonlar (TEFAS dışı serbest fonlar hariç) | %0 | Karar 11107 |
| TL mevduat, vadesiz ve 6 aya kadar | %17,5 | Karar 10041 m.2-3 |
| ABD temettüsü, Türkiye'de oturan portföy yatırımcısı | %20 | [IRS Tablo 1](https://www.irs.gov/pub/irs-lbi/tax-treaty-table-1.pdf) (Mayıs 2023 sürümü) |
| Yurt dışı borsa alım-satım kazancı | Değer artışı kazancı, yıllık beyanname. Maliyet Yİ-ÜFE ile endekslenir (artış %10 ve üzeriyse, satış ayı hariç) | [GİB Diğer Kazanç Rehberi 2026](https://intvrg.gib.gov.tr/hazirbeyan/assets/pdf/DUYURU_UNIVERSAL_2026_Diger_Kazanc_ve_Iratlar_2026.pdf) s.7-8, 16 |
| BES devlet katkısı | %20 (1.1.2026'dan) | [Karar 10811](https://www.resmigazete.gov.tr/eskiler/2026/01/20260107-1.pdf) |
| BES hak kazanma | 3 yıl %15, 6 yıl %35, 10 yıl %60; emeklilik, vefat ve malullükte tamamı | [4632 sayılı Kanun ek m.1](https://www.mevzuat.gov.tr/mevzuatmetin/1.5.4632.pdf) |

Doğrulanamayanlar: banka altın hesabında vergi yokluğu ve binde 2 BSMV ikincil kaynaklıdır, katılım hesabının vade ayrımı ve BES'ten çıkış stopajının güncel oranı resmî metinden teyit edilmedi. Fon stopajı alım tarihine bağlıdır; test bugünkü oranları tüm geçmişe uygular.

### Yöntem

- **Motor:** `arac_maliyet.py` zamanlama kurallarında `portfoy_backtest.py` ile aynıdır, yıllık dengeleme ve filtresizdir. Mevcut sonuçlar değişmez. Maliyet ve vergi kapalıyken 5.434 günlük eski P10 eğrisini sıfır farkla üretir.
- **Ücretler:** Yıllık ücret fiyat serisine gün sayısıyla bileşik işlenir.
- **Vergi:** Gerçekleşen kazanç üzerinden, ilk giren ilk çıkar sırasıyla, dengeleme satışlarında ve dönem sonunda alınır. Dönem sonunda her varlık satılmış sayılır; CAGR bu net değerden, en büyük düşüş vergisiz günlük eğriden hesaplanır.
- **Reel CAGR:** Tek TÜFE kuralıyla. Aynı girdiler reel dönemin son gününde (TÜFE'si yayımlanmış son ay) kesilip ikinci kez çalıştırılır; o gün satış vergisi ve maliyeti düşülmüş net değerden hesaplanır. Vergi motoru iki koşuda da aynıdır; hesap tarihi `data/portfoy/sonuclar.csv`'deki `reel_hesap_tarihi` ile aynı olmalıdır.
- **Parametreler:** `config.py` içindeki `ARAC_` sabitleridir.
- **Komisyonlar:** ETF komisyon, kur çevirme ve saklama oranları [Garanti BBVA Yatırım tarifesindendir](https://www.garantibbvayatirim.com.tr/urunlerimiz/ucret-ve-komisyonlar).

### Sonuç

Mevcut endeksli P10: nominal %25,66, reel %5,68, en büyük düşüş −%22,90. 36 senaryo kombinasyonu nominal %22,38 ile %25,28, reel %2,92 ile %5,35 arasındadır; en büyük düşüş −%22,84 ile −%22,98 arasında kalır. S&P 500 fon senaryolarından biri, AFA'nın gerçek yönetim ücreti olan yıllık %2,9'dur. Bu rakamlar `config.py` varsayımlarıyla (altın makası %1,5) hesaplanmıştır; `config_yerel.py` varsa sonuçlar kişisel oranlarla üretilir. ETF senaryoları `sonuclar.csv` içinde "kullanılmayacak" diye işaretlidir. `arac_maliyet.py` ayrıca seçilen enstrümanlarla tek bir satır hesaplayıp `data/araclar/secilen.csv` dosyasına yazar.

En çok etkileyen varsayımlar (referans kombinasyon banka altın hesabı, ETF ve %1,5 BIST fonu; nominal CAGR aralığı): altın aracı 1,22 puan, ETF kazanç vergisi oranı (%0-%40) 1,20 puan, S&P 500 aracı 1,02 puan, BIST 100 fon ücreti 0,62 puan.

### Değerleme kararı

S&P 500 için otomatik bir kaynak aranmayacak. Yerel geçmiş seri backtest için olduğu gibi kalır. Dashboard'da değerleme endeksle değil, tutulan enstrümanın fiyatıyla yapılacak: fon seçilirse TEFAS'tan elle indirilen dosya, ETF seçilirse elle girilen fiyat kullanılır.

### Enstrüman kararları

| Varlık | Enstrüman | Yedek |
|---|---|---|
| Gram altın | Banka altın cari hesabı | |
| TL | 6 aylık katılma hesabı; yılda iki vade, ikinci vade aralık sonundan önce dolacak şekilde | |
| S&P 500 | **TMG** (İş Portföy Yabancı Hisse Senedi Fonu), İşCep | AFA |
| BIST 100 | **DZE** (Deniz Portföy BIST 100 Endeksi Hisse Senedi Fonu), İşCep | AKU (DZE kapanır veya takibi bozulursa) |

- **Yurt dışı ETF kullanılmayacak.** Bu karar, yukarıdaki değerleme kararındaki ETF seçeneğinin yerine geçer. Maliyet testindeki ETF senaryoları karşılaştırma için kalır ve "kullanılmayacak" diye işaretlidir.
- **Fon seçiminin gerekçesi:** 5 yılda, temettü düzeltmeli yıllık getiri farkı DZE için −0,3, TMG için −1,8, AFA için −4,7 puan. BIST fonları EVDS'deki BIST 100 getiri endeksiyle, S&P 500 fonları yerel S&P 500 serisinin TL karşılığıyla (yıllık %1,5 temettü verimi eklenerek) karşılaştırıldı. Veri, TEFAS'ın 10.11.2026 tarihli dönem getirileridir.
- **Karşılaştırma yaklaşıktır:** TMG'nin ölçütü S&P 500 değil, %95 S&P Global 100 NTR + %5 repodur; S&P 500'e yakınlığının bir kısmı bu endeks farkından gelebilir. AKU ise BIST 30'u izler ve EVDS'de BIST 30 getiri endeksi bulunmadığı için takibi ölçülemedi.
- **Ücretler:** DZE'nin yıllık yönetim ücreti %1,9'dur (Deniz Portföy fon sayfası). TMG'nin %2,5'lik ücreti resmî sayfadan doğrulanamadı. Değerler `config.py` içindeki `ARAC_SECILEN_` sabitlerindedir.
- **Kişisel maliyet oranları:** Kod bu oranları, varsa git'e girmeyen `config_yerel.py` dosyasından okur; dosya yoksa `config.py`'deki varsayımlar kullanılır.

### Bu testin sınırları

- **Temettü varsayımı:** İzin verilen bir kaynaktan temettü serisi alınamadığı için S&P 500 temettü verimi yıllık %1,5 varsayılır (`ARAC_SP500_TEMETTU_VERIMI`) ve %20 ABD stopajıyla hem ETF hem fon senaryolarına eklenir. Mevcut P10'da temettü yoktur, bu yüzden "fark" sütunu temettüyü de içerir: temettü bu farkı yaklaşık 0,34 puan iyileştirir.
- **BIST 100 temettüsü yoktur:** Seri fiyat endeksidir, BIST senaryoları bu yönden temkinlidir.
- **ETF kazanç vergisi kişiye bağlıdır:** Varsayılan %15 en düşük tarife dilimidir ve ETF'yi kolaylaştırır. Endekslemede Yİ-ÜFE yerine TÜFE kullanılır; yurt dışı temettünün Türkiye'deki beyanı modellenmemiştir.
- **S&P 500 fonu tam karşılık değildir:** İzin verilen kaynaklarda karşılaştırma ölçütü S&P 500 olan bir TEFAS yatırım fonu doğrulanamadı. Fon senaryosu endeksi ücret kadar geriden izlediğini varsayar.
- **Takip farkı ve valör modellenmemiştir,** altın makası varsayımdır.

## İşlem veritabanı

Gerçek işlemler (alış, satış, para yatırma ve çekme, kâr payı, hesaplar arası aktarım) yerel bir SQLite dosyasında tutulur. Dosya varsayılan olarak `veritabani/portfoy.db` yolundadır; başka bir yol `config_yerel.py` içinde `VERITABANI_YOLU` ile verilebilir. Veritabanı ve yan dosyaları git dışındadır. Veritabanı için Python'un `sqlite3` modülü kullanılır; yalnızca şifreli yedek için `cryptography` paketi gerekir. Canlı veritabanı OneDrive gibi eşitlenen bir klasöre konmamalıdır, çünkü eşitleme açık bir SQLite dosyasını bozabilir.

### Kurulum ve kullanım

```powershell
python islem_ekle.py kur            # veritabanını oluşturur; var olanın üzerine yazmaz
python islem_ekle.py kurum-ekle
python islem_ekle.py varlik-ekle    # örnek: kripto coinleri
python islem_ekle.py hesap-ekle     # kurum + varlık + kova
python islem_ekle.py kova-hedef ACIL <tutar>
python islem_ekle.py acilis         # açılış bakiyeleri; maliyet bilinmiyorsa boş bırakılır
python islem_ekle.py fiyat          # elle fiyat
python islem_ekle.py piyasa-kodu    # fonun TEFAS kodu (bkz. "Fiyat yükleme")
python fiyat_yukle.py tefas data\fonlar\tefas_2026_11.csv --kuru   # TEFAS dosyası, yazmadan
python islem_ekle.py strateji-liste # stratejiler ve hedefleri; bugün geçerli olan işaretli
python islem_ekle.py strateji-ekle  # yeni strateji (ör. P10'dan P7'ye geçiş)
python portfoy_durum.py             # güncel durum; --tarih YYYY-AA-GG ile geçmiş bir gün
python portfoy_durum.py --yeni-para 20000   # yeni paranın ayaklara dağılımı (hesap, tavsiye değil)
python yedek_al.py                  # şifreli yedek (bkz. "Şifreli yedek")
```

Diğer komutlar: `alis`, `satis`, `yatir`, `cek`, `masraf`, `aktar`, `kar-payi`, `vade-ac`, `vade-kapat`, `fiyat-sil <no>`, `iptal <no>`, `liste`, `ayak-ekle`, `strateji-sil <başlangıç tarihi>`. Hepsi için: `python islem_ekle.py -h`.

Komutlar eksik bilgileri sırayla sorar ve her girdiyi hemen doğrular. Kayıt önce kaydedilmeden denetlenir; bu denetimde bütün kurallar ve veritabanı kısıtları çalışır. Ardından özet ve işlem sonrası bakiyeler gösterilir. Onay sorusunun varsayılan cevabı "hayır"dır. Ondalık ayırıcı virgüldür (`2,75`); nokta, binlik ayırıcı ve işaret kabul edilmez.

### Aylık rutin: aylik.cmd

`aylik.cmd` (ya da `python aylik.py`) aylık işleri sırayla yürüten sihirbazdır. Veritabanına
kendisi yazmaz: her kaydı mevcut komutlar (`islem_ekle.py`, `fiyat_yukle.py`, `yedek_al.py`)
kendi özetleri ve onaylarıyla yazar. Yazan her adımdan önce `(e/h/atla) [h]` sorulur: `e` komutu
çalıştırır, `atla` adımı geçip sonra çalıştırılacak komutu not eder, `h` ya da boş cevap
sihirbazı durdurur. Ağ isteği yoktur. Kapanış özeti yalnızca ekrana yazılır.

```powershell
aylik.cmd               # ay sonu
aylik.cmd on-bes        # ayın 15'i: gelir, girişler, isteğe bağlı durum raporu, yedek
aylik.cmd fiyat         # yalnızca elle fiyatlar (metal, coin), durum raporu, yedek
aylik.cmd --prova       # hiçbir şey çalıştırmadan adımları ve komutları yazar (her modla)
```

`aylik.cmd` sanal ortamın Python'unu (`.venv\Scripts\python.exe`) doğrudan çağırır;
etkinleştirme gerekmez, argümanlar aynen geçer. Sanal ortam yoksa anlaşılır bir mesajla durur.
Pencere sonda her zaman bekler. Sihirbaz gerçek bir terminal ister; yoksa başlamaz.

Ay sonu adımları: ön kontrol (sanal ortam, veritabanı ve şema, son yedek, dolan vadeler), gelir
(`yatir`), dolan vade için kâr payı (`kar-payi`), bu dönemin girişleri (salt okuma), vadesiz
hesap mutabakatı, TEFAS dosyası, kuru denetim ve yükleme, metal ve coin fiyatları, durum
raporu, isteğe bağlı yeni para hesabı, yedek. Tam liste ve komutlar: `aylik.cmd --prova`.

- **Durma:** `h`, Ctrl+C ya da hata veren bir komuttan sonra `devam` yazılmaması sihirbazı
  durdurur. Girilen kayıtlar geri alınmaz; kalan adımların komutları ve uygun mod (ör.
  `aylik.cmd fiyat`) ekrana yazılır. Sihirbaz yeniden çalışınca girilen yatırma ve vadesiz
  hesap hareketleri "Bu dönemin girişleri" adımında, fiyatlar fiyat adımlarında "son fiyat"
  olarak görünür; aynı kaydı ikinci kez girmeyin.
- **Sayı biçimi:** Virgül ondalıktır; nokta ve binlik ayırıcı yazılmaz: `12500`, `2,926`.
  Binance gibi ekranlarda `2.926` 2926 demektir: `2926` yazın; `2,926` yazarsanız fiyat 1000
  kat küçük olur. Noktalı girdi reddedilir; binlik ayırıcı gibi duran girdide ileti iki okumayı
  da gösterir. Elle fiyat özeti önceki fiyatı, tarihini ve oranı gösterir; oran 5 kattan büyük
  ya da 1/5 kattan küçükse UYARI yazar (yalnızca uyarı; onay yine sorulur, varsayılan "hayır").
- **Elle fiyatın tarihi:** Fiyatı gördüğünüz günün tarihi. Ay sonu değerlemesi için altın
  fiyatını ayın son günü gündüz girin; kaçırdıysanız bugünün tarihiyle girin, geçmiş tarihe
  yazmayın (değerleme geleceğe bakmaz). Bankalar gece makası açabilir; fiyata gündüz bakın.
- **Mutabakat:** Her vadesiz hesap için sistem bakiyesi gösterilir, bankadaki bakiye girilir ve
  fark (sistem − banka) yalnızca bilgi olarak yazılır. Fark sıfırdan büyükse önce kaydedilmemiş
  aktarım, alış ya da masraf olup olmadığına bakın; çekme (`cek`) yalnızca onayla girilir.
  Bankada fazla para varsa çekme önerilmez (kaydedilmemiş gelir ya da kâr payı olabilir);
  hesap "çözülmedi" olarak özete yazılır ve sihirbaz `devam` yazılmadıkça durur.
- **TEFAS dosyası:** TEFAS'tan CSV'yi tarayıcıyla indirin; dosyayı Excel'de açıp kaydetmeyin.
  Sihirbaz İndirilenler ve `data\fonlar` klasörlerindeki `.csv` dosyalarının yalnızca başını
  okur, başlığı TEFAS biçimine uyanları dışa aktarım zamanına göre sıralar ve en yenisini önerir.
  Onaylanırsa dosya `data\fonlar\tefas_YYYY_AA.csv` adıyla (dosyadaki son tarihin ayı)
  kopyalanır; var olan dosyanın üzerine yazılmaz. Kuru denetimin çıkış koduna göre (bkz.
  "Fiyat yükleme") gerçek yükleme ayrı onayla önerilir (0), uyarıyla sorulur (3) ya da
  önerilmez (4: zaten güncel, 1: hata).
- **İndirilenler klasörü:** Sırasıyla `config_yerel.py`'deki isteğe bağlı `INDIRILENLER_KLASORU`
  (örnek: `INDIRILENLER_KLASORU = r"D:\Indirilenler"`), Windows'un bilinen İndirilenler klasörü,
  ev klasöründeki `Downloads`; hiçbiri yoksa sorulur. Hangisinin kullanıldığı ekrana yazılır.
- **Yedek:** Klasörler `config.py`'deki `YEDEK_KLASORLERI`'nden gelir (varsayılan OneDrive
  içinde `PiyasaTarayiciYedek`; `config_yerel.py` ile değiştirilebilir). Yedekten sonra yeni
  `.ptyedek` dosyasının tam yolu yazılır. Dosyayı Google Drive'daki `PiyasaTarayiciYedek`
  klasörüne kopyalayın, kesmeyin (bkz. "Yedeğin makine dışı kopyası"). Windows'ta onayla klasör
  Explorer'da açılır. Şubat, mayıs, ağustos ve kasımda geri yükleme provası hatırlatılır.
- **Yeni para:** İsteğe bağlı; `portfoy_durum.py --yeni-para` hesabını gösterir (hesaptır,
  tavsiye değildir). Alış ve aktarımı sihirbaz çalıştırmaz: `python islem_ekle.py alis` ya da
  `python islem_ekle.py aktar`.

`tests/test_aylik.py` sihirbazı gerçek alt süreç açmadan, komutları taklit ederek dener: adım
sırası, onay ve durma, çıkış kodlarına tepki, dosya seçimi ve kopya, salt okuma ve açılan dosyalar.

### Yapı

- **Kovalar:** Strateji portföyü (`STRATEJI`), Acil durum, Plan dışı. Kova hesaba bağlıdır; kovası olmayan TL hesapları "dağıtılmamış nakit" olarak ayrı gösterilir ve strateji ağırlıklarına girmez. Strateji kovasına yalnızca bir ayağa bağlı varlık konur; ayağın o an geçerli stratejide olup olmaması fark etmez. Kova hedef tutarları kişisel olduğu için kodda değil, veritabanında tutulur.
- **Ayaklar:** Stratejinin varlık sınıflarıdır (gram_altin, sp500, bist100, tl_mevduat …). Her varlık en çok bir ayağa bağlanır (TMG → sp500, DZE → bist100, TL → tl_mevduat). Yeni ayak `ayak-ekle` ile tek kayıt olarak eklenir; şema değişmez. Ayak kodu değiştirilemez; hesabı olan varlığın ayağı da değiştirilemez.
- **Stratejiler:** Kod, ad, başlangıç tarihi ve ayak başına hedef ağırlık (baz puan, toplam tam %100, her ağırlık %0'dan büyük). Bir tarihte geçerli strateji, başlangıcı o tarihe eşit ya da ondan önce olan en son stratejidir; bitiş tarihi saklanmaz, bir sonrakinin başlangıcı bitiştir. Stratejinin kimliği başlangıç tarihidir; kod tekrar edebilir (P10 → P7 → P10). Strateji ve hedefleri değiştirilemez; başlamış strateji (başlangıcı bugün ya da önce) silinemez, yalnızca başlangıcı gelecekte olan strateji `strateji-sil` ile silinebilir. Başlangıcı geçmişte olan strateji geçmiş raporları değiştirdiği için ayrıca uyarı ve onayla eklenir. Toplamın %100 olması veritabanında da denetlenir: hedefler ve strateji satırı aynı işlemde yazılır, strateji kaydedildikten sonra ona hedef eklenemez.
- **Kurulumda eklenenler:** Üç kova, P10'un dört ayağı, beş genel varlık (gram altın, gram gümüş, TMG, DZE, TL) ve tek strateji: P10, başlangıç 2026-01-01. P10'un ağırlıkları kurulum anında `config.py`'deki P10 tanımından baz puana çevrilerek alınır; tam baz puana denk gelmeyen ağırlık kurulumu durdurur. Kurumlar, hesaplar, kripto varlıkları ve hedef tutarlar kullanıcı tarafından girilir.
- **İşlemler:** Her işlem bir başlık ve hesap başına bir bacaktan oluşur; örneğin alışta TL hesabından çıkış ve varlık hesabına giriş. Türler: ACILIS, YATIRMA, CEKME, ALIS, SATIS, AKTARIM, KAR_PAYI, MASRAF, IPTAL. Alış ve satış aynı kurumdaki TL hesabıyla yapılır. Aktarımda miktarlar eşit olmalıdır; ücret varsa ayrı bir MASRAF kaydıyla girilir.
- **Karar kaynağı:** Yıllık dengeleme, düzenli birikim ya da kendi kararım. ACILIS, KAR_PAYI, MASRAF ve IPTAL kayıtlarında boş kalabilir.
- **Değişmezlik:** İşlemler silinmez ve değiştirilmez; veritabanı tetikleyicileri bunu engeller. Yanlış kayıt `iptal` ile, bacaklarının tersini içeren ve asıl işlemin tarihini taşıyan bir kayıtla düzeltilir. İptal edilen işlem ve onun iptal kaydı hesaplarda birlikte dışarıda kalır. İşlem bacağı olan bir hesabın varlığı ve kurumu da değiştirilemez; aksi halde geçmiş miktarlar başka bir varlığa ait görünürdü (değer aynı kalıyorsa UPDATE serbesttir, kova ve açıklama değişebilir).
- **INSERT OR REPLACE kapalı:** `INSERT OR REPLACE` (ve `REPLACE INTO`) çakışan satırı silip yeniden yazar. Bu sırada silme ve değiştirme tetikleyicileri çalışmaz, aynı id yeniden yazıldığı için yabancı anahtar denetimi de durdurmaz. DB Browser for SQLite ve `sqlite3` komut satırında yabancı anahtar denetimi varsayılan olarak kapalı olduğu için bu yolla bir işlem ya da hesap fark edilmeden değiştirilebilirdi. Şema sürümü 2'den itibaren silme ya da değiştirme yasağı olan tablolarda (işlemler, işlem bacakları, varlıklar, ayaklar, hesaplar, stratejiler, strateji hedefleri) var olan satırla çakışan ekleme tetikleyiciyle reddedilir. Uygulama REPLACE kullanmaz; normal eklemeler aynen çalışır, aynı kodla ikinci kayıt yine "bu kod zaten kayıtlı" hatası verir.
- **`piyasa_kodlari` için REPLACE kapatma tetikleyicisi yok (karar, sürüm 3):** Eşleme geçmiş veri değildir, uygulama REPLACE ve UPSERT kullanmaz, değişiklik DELETE + INSERT ile tek işlemde yapılır; tabloda silme ya da değiştirme yasağı da yoktur. `fiyatlar` da aynı nedenle açıktır: satır `fiyat-sil` ile silinebilir, yükleyiciler üzerine yazmaz.
- **Bakiye:** Hiçbir hesabın gün sonu bakiyesi hiçbir tarihte eksiye düşemez. Geçmiş tarihli bir kayıt girildiğinde sonraki günler de kontrol edilir. Gelecek tarihli işlem ve fiyat girilemez.
- **Vadeler:** Katılma hesabı için başlangıç, bitiş, anapara ve ilan edilen yıllık brüt oran tutulur. Vade sonunda yatan kâr payı, KAR_PAYI işlemine bağlanır ve vade "doldu" olur. Başlangıç bugünden en fazla 7 gün ileri olabilir (vade akşam açılıp ertesi gün başlıyorsa); işlem, fiyat ve hesap açılış tarihleri gelecek tarihli girilemez. İleri tarihli vade başlayana kadar durum raporunda görünmez ve `kar-payi` listesinde çıkmaz.
- **Fiyatlar:** Kaynağı ve tarihiyle ayrı bir tabloda tutulur. Değerlemede, değerleme tarihindeki ya da ondan önceki en yeni fiyat kullanılır. Aynı günde birden fazla kaynak varsa öncelik elle > TEFAS dosyası > Binance > EVDS sırasıyladır; daha yeni tarihli fiyat her zaman daha eski tarihli fiyatın önüne geçer. Kaynaklar: elle giriş, TEFAS dosyası (`fiyat_yukle.py`, bkz. "Fiyat yükleme"); Binance yükleyicisi sonraki parçada gelecek, EVDS yalnızca kontrol amaçlıdır ve henüz kullanılmıyor. Altın ve gümüş, bankanın kullanıcıdan alış fiyatıyla (kullanıcının satış fiyatı) elle değerlenir. Kripto fiyatı TL olarak girilir.
- **Piyasa kodları:** Fon ve kripto varlıklarının dış piyasadaki kodu (TEFAS fon kodu, Binance taban varlığı) `piyasa_kodlari` tablosunda, varlık başına en çok bir kod olarak tutulur. Kod yükleyicinin hangi satırları alacağını belirler; varlık kodundan bağımsızdır.

### Sayıların saklanması

Veritabanında kayan nokta tutulmaz:

- TL tutarlar kuruş cinsinden tam sayıdır.
- Miktar ve birim fiyat 10⁻⁸ ölçekli tam sayıdır; bu, kriptonun 8 ondalığına yeter.
- Oranlar baz puandır (%42,50 = 4250). Strateji hedef ağırlıkları da baz puandır (%25 = 2500).

Değer, `miktar × fiyat` çarpımı Python tam sayılarıyla hesaplanıp kuruşa yarım yukarı yuvarlanarak bulunur. Fazla ondalık içeren girdi yuvarlanmaz, reddedilir. Tablolar STRICT tanımlıdır, yani yanlış tipte değer yazılamaz. Yabancı anahtar denetimi her bağlantıda açılır ve açık olduğu doğrulanır.

### Hesaplar (`portfoy_durum.py`)

- **Değer:** Hesap ve kova bazında değer ile genel toplam. Fiyatı olmayan varlığın değeri "bilinmiyor" olur ve kovası "eksik" diye işaretlenir; sıfır sayılmaz.
- **Strateji ağırlıkları:** Değerleme tarihinde geçerli stratejiyle, strateji kovasındaki her ayağın değeri, ağırlığı, hedefi ve hedeften farkı (puan ve TL). Rapor başlığında stratejinin kodu, adı ve başlangıcı yazar. Elde olup hedefte olmayan ayak (ör. P7'ye geçince BIST) "hedef %0, hedefte yok" satırıyla, hedefte olup elde olmayan ayak değer 0 ile görünür. Strateji kovasında fiyatı eksik bir hesap varsa ağırlıklar hesaplanmaz. O tarihte geçerli strateji yoksa "strateji tanımlı değil" yazar.
- **Yeni para dağılımı (`--yeni-para TUTAR`):** Yeni paranın ayaklara nasıl bölünürse hedefe en çok yaklaşılacağını "su doldurma" yöntemiyle hesaplar. Ayağın doluluk oranı değer / hedef ağırlıktır. Oranı en düşük ayaklardan başlayarak oranlar eşitlenecek şekilde para eklenir; bütün açıklar kapanırsa kalan para hedef ağırlıklarla bölünür. Satış yoktur, hedefi %0 olan ayağa para gitmez, toplam tam yeni paraya eşittir. Tam kuruşa çevirmede kalan kuruşlar kesir payı en büyük ayaklara birer birer verilir, eşitlikte ayak kodunun alfabetik sırası belirler. Fiyatı eksik hesap varsa ya da strateji tanımlı değilse hesap yapılmaz, nedeni yazılır. Bu bir hesaptır, al-sat tavsiyesi değildir.
- **Acil durum:** Güncel tutar, hedef, fark ve doluluk.
- **Maliyet (FIFO):** Satış ve aktarım en eski partiden başlar. Aktarımda partiler maliyetleri ve tarihleriyle birlikte taşınır. Alış fiyatı bilinmeyen partiler "bilinmiyor" olarak ayrı gösterilir. Satışta tüketilen partilerden biri bile bilinmiyorsa o satışın kâr ve zararı "bilinmiyor" olur. Aynı gündeki işlemlerde önce girişler, sonra aktarımlar, en son satışlar işlenir.
- **Beklenen kâr payı:** Açık vadeler için `anapara × oran × gün / 365` ile brüt hesaplanır. Yalnızca bilgi içindir, değere eklenmez.
- **Uyarılar:** Değerleme tarihine göre 5 iş gününden eski fiyat, fiyatı hiç olmayan varlık, 30 gün içinde dolacak vade, süresi geçtiği halde kapatılmamış vade, hedefi girilmemiş acil durum kovası.

İşlem, fiyat ve kâr payına bağlı vade sonuçları yalnızca değerleme tarihine bağlıdır: bu tarihten sonraki işlem ve fiyatlar sonucu değiştirmez (`veritabani_dogrulama.py` bunu test eder). Rapor yalnızca ekrana yazılır, kişisel tutar içerdiği için dosyaya kaydedilmez. `calistir.py` bu raporu çalıştırmaz.

### Fiyat yükleme

Fon fiyatları TEFAS'tan elle indirilen dosyadan, altın ve gümüş elle (`islem_ekle.py fiyat`) girilir. Fiyat yükleyici TEFAS'a, Kuveyt Türk'e ve başka hiçbir siteye istek atmaz. Kripto için Binance yükleyicisi sonraki parçada eklenecek.

**1) Piyasa kodunu bir kez girin.** Yükleyici yalnızca piyasa kodu eşlenmiş varlıkları alır. Miktarı sıfırdan büyük olan her fon için (Parça 2'den sonra kripto için de) bir kez:

```powershell
python islem_ekle.py piyasa-kodu
```

Varsayılan cevap varlık kodunun büyük harfli halidir; kod zaten TEFAS koduyla aynıysa Enter'a basmak yeter. TEFAS kodu 3 karakterdir (A-Z, 0-9; kural gözleme dayanır). `-` kodu kaldırır. Aynı kod iki varlığa bağlanamaz.

**2) TEFAS dosyasını indirin.** tefas.gov.tr "Fon Verileri" sayfasında tarih aralığını seçin (sayfa en çok 1 aya izin veriyor), fonlarınızı içeren fon türünün seçili olduğundan emin olun ve **CSV** olarak indirin. Dosyayı Excel'de açıp **kaydetmeyin**; Excel kodlamayı ve ayırıcıyı değiştirebilir. Dosyayı `data\fonlar\` altına kaydedin (ör. `data\fonlar\tefas_2026_11.csv`). `data/` ve bütün `*.csv` dosyaları git dışındadır. (Sayfa adımları kullanıcı gözlemidir; kod siteye bağlanmadığı için doğrulanmadı.)

**3) Önce yazmadan, sonra onayla yükleyin:**

```powershell
python fiyat_yukle.py tefas data\fonlar\tefas_2026_11.csv --kuru
python fiyat_yukle.py tefas data\fonlar\tefas_2026_11.csv
```

İkinci komut aynı özeti gösterip onay ister; varsayılan cevap "hayır"dır. Örnek özet (uydurma):

```
Dosyadaki tarih aralığı: 2026-11-03 - 2026-12-01 (21 gün, 190 fon; fiyatı sıfır olan satır 42)
Eşlenen fonlar: FFF -> FFF
Okunan satır: 3990; eşlenen fonlara ait: 21
  Yazılacak: 20
  Aynı değerle zaten var (atlanacak): 1
  Farklı değerle var (çakışma): 0
```

**Kurallar:**

- **Beklenen dosya:** UTF-8 (BOM'lu ya da BOM'suz), virgülle ayrılmış. 1. satır `Dışa Aktarım Tarihi:` ve `GG.AA.YYYY SS:DD:ss`, 2. satır `Toplam Kayıt Sayısı:` ve sayı, ardından boş satır ve başlık: `Fon Kodu, Fon Adı, Tarih, Fiyat, Tedavüldeki Pay Sayısı, Kişi Sayısı, Fon Toplam Değer`. `Fiyat` ve `Fon Toplam Değer` virgül ondalıklı, `Tedavüldeki Pay Sayısı` nokta ondalıklıdır; binlik ayırıcı yoktur. Tarih `GG.AA.YYYY`'dir.
- **Katı okuma:** Başlık birebir aynı olmalı, okunan satır sayısı üst bilgideki sayıya eşit olmalı, her sütun kendi biçiminde olmalı (ASCII rakam, `Fiyat`'ta en çok 8 ondalık), aynı fon ve tarih iki kez geçmemeli, tarih bugünden ve dışa aktarım gününden sonra olmamalı. Tek bir satır bile uymazsa dosyanın tamamı reddedilir; tahminle devam edilmez. `.xlsx` okunmaz.
- **Sıfır fiyat:** TEFAS işlem görmeyen fonları her gün fiyat, pay ve toplam değer sıfır (`0,00`) olarak yazıyor. Bu satırlar okunur ama hiçbir zaman yazılmaz; eşlenmiş bir fonda sıfır fiyat çıkarsa yükleme reddedilir.
- **Tutarlılık:** Eşlenen fonlarda `Fiyat × Pay Sayısı`, `Fon Toplam Değer`'den %1'den fazla farklıysa yükleme reddedilir. Ondalık ayırıcısının değişmesi (ör. `1,234`'ün binlik ayırıcı olması) fiyatı 10'un katları kadar kaydıracağı için bu kontrolle yakalanır.
- **Hangi satırlar:** Eşlenen fonların dosyadaki bütün günleri yazılır. Ay ortası tarihli raporlar da güncel fiyatla değerlenir; ay sonu raporu yine ayın son fiyatını kullanır.
- **Tekrar yükleme:** Aynı fon, tarih ve kaynakta aynı değer varsa satır atlanır. Farklı değer varsa hiçbir satır yazılmaz (üzerine yazma yok); mesaj eski satırın numarasını verir. Dosyadaki değer doğruysa `python islem_ekle.py fiyat-sil` ile o numaralı satırı silip yüklemeyi tekrarlayın; değilse dosyayı yeniden indirin.
- **Tek işlem:** Bütün dosya tek veritabanı işleminde yazılır; bir kayıt reddedilirse hiçbiri yazılmaz.
- **Kaynak bilgisi:** Her satıra `kaynak_ayrinti` olarak `TEFAS Fon Verileri; fon FFF; dışa aktarım 2026-12-01T10:15:00` ve dosyanın SHA-256'sı (`dosya_sha256`) yazılır. Dosya adı ve yol yazılmaz.
- **Uyarılar:** Eşlenmemiş ya da dosyada bulunmayan fon için uyarı yalnızca dosyanın son gününde miktarı sıfırdan büyükse çıkar. Satılmış (miktarı 0) varlığın hesabı kalsa da her ay uyarı çıkmaz. Eşlenmiş ama miktarı 0 olan fonun fiyatı yine yazılır.
- **Aynı gün elle fiyat:** Çakışma sayılmaz, bilgi olarak gösterilir; değerlemede elle fiyat kullanılır.

**Hata mesajları ve yapılacaklar:**

| Mesaj (özet) | Yapılacak |
|---|---|
| "Dosya UTF-8 değil" | TEFAS'tan yeniden indirin, Excel'de açıp kaydetmeyin |
| "Sütunlar beklenenden farklı" | TEFAS biçimi değişmiş olabilir; dosyayı saklayın, kodun güncellenmesi gerekir |
| "Satır N, Fiyat: … geçersiz" | Dosya bozuk ya da biçim değişti; yeniden indirin, sürerse kod güncellenmeli |
| "Üst bilgide N kayıt yazıyor, M satır okundu" | Dosya eksik indirilmiş; yeniden indirin |
| "fiyat × pay sayısı … %1'den fazla farklı" | Ondalık biçimi değişmiş olabilir; kod güncellenene kadar elle girin |
| "fiyat sıfır" | Fon işlem görmüyor ya da eşleme yanlış; `piyasa-kodu` ile kontrol edin |
| "N fiyat veritabanındakinden farklı" | Mesajdaki `fiyat-sil` önerisine bakın |
| "Uyarı: … TEFAS kodu tanımlı değil" | `python islem_ekle.py piyasa-kodu` ile girin |
| "Uyarı: … dosyada yok" | TEFAS'ta fon türü filtresini kontrol edip yeniden indirin |

**Çıkış kodları** (`--kuru` ile ve onaylı çalıştırmada aynı; `aylik.py` bunlara göre
karar verir):

| Kod | Anlamı |
|---|---|
| 0 | Hata yok, uyarı yok, yazılacak fiyat var |
| 1 | Hata (yukarıdaki tablo); hiçbir şey yazılmadı |
| 3 | Hata yok ama "Uyarı:" satırı var (eşlenmemiş ya da dosyada olmayan fon, eşlenen fon yok) |
| 4 | Hata yok, uyarı yok, yazılacak yeni fiyat yok (zaten güncel) |

Onay sorusuna "h" denmesi kodu değiştirmez; kod, kaydetmeden yapılan denetimin sonucudur.
Fiyatın yazılıp yazılmadığı ekrandaki "Kaydedildi" satırından anlaşılır.

### Doğrulama

`veritabani_dogrulama.py` her testi geçici bir klasörde, uydurma sayılarla kurulmuş yeni bir veritabanında çalıştırır. Gerçek veritabanına ve `data/` klasörüne dokunmaz, `calistir.py`'nin son adımıdır. Kapsadığı testler:

- sayı ve tarih dönüşümleri
- kurulum ve şema sürümü; kurulumdaki P10 hedeflerinin `config.py` ile aynı olması; 3c öncesi şemalı veritabanının açılmaması
- 8 işlemlik örnek senaryonun elle hesaplanmış miktar, değer, kova, strateji ağırlığı ve FIFO maliyetleriyle karşılaştırılması
- geçmiş tarihli durum
- Python kurallarıyla ve doğrudan SQL ile reddedilmesi gereken kayıtlar (CHECK, FOREIGN KEY, STRICT, tetikleyiciler); strateji kuralları: toplamı %100 olmayan strateji, başlamış stratejinin hedefini değiştirme ve silme, kaydedilmiş stratejiye hedef ekleme
- strateji geçişi: 2026-01-01 P10 ve 2027-06-01 uydurma bir P7 ile 2027-05-31 raporunun P10, 2027-06-01 raporunun P7 hedefiyle hesaplanması; hedefte olmayan ayağın %0 satırı; aynı kodla farklı tarihte ikinci strateji; strateji yokken raporun çökmemesi; yalnızca gelecekteki stratejinin silinebilmesi
- yeni para dağılımı: elle hesaplanmış örnekler ve sabit tohumlu 3000 rastgele durumda toplamın yeni paraya eşitliği, kuruş kuruş dağıtan bağımsız yöntemle en çok 1 kuruş fark
- komut satırı: `--yeni-para`, geçmiş tarihli `strateji-ekle`'nin ayrı onayı, `strateji-liste`, `strateji-sil`
- iptal, kâr payı ile vade bağlantısı, aktarımla maliyet taşıma
- şema göçü 2: sürüm 1 veritabanının `kur` ile sürüm 2'ye geçmesi, göçten sonra bütün veri tablolarının ve durum raporunun birebir aynı kalması, şemaya yalnızca yeni tetikleyicilerin eklenmesi; son ifadesi hatalı bir göçün tamamen geri alınması; `kur`'un ikinci kez çalışınca hiçbir şeyi değiştirmemesi; sürüm 1 yedeğinin yeni kodla geri yüklenip `kur` ile güncellenmesi ve `--kontrol`'de yalnızca şema ile `sema_surumu` farkı göstermesi; 3c öncesi ya da tetikleyicisi eksik dosyada `kur`'un veriye dokunmadan durması
- INSERT OR REPLACE ile üzerine yazmanın yabancı anahtar denetimi açıkken ve kapalıyken reddedilmesi (işlemler, bacaklar, varlıklar, ayaklar, hesaplar, strateji hedefleri); işlemi olan hesabın varlık ve kurumunun değiştirilememesi, işlemsiz hesapta ise değiştirilebilmesi; silme ya da değiştirme yasağı olan her tablonun REPLACE'e kapalı olması (kalıcı kural); ASCII dışı rakamların (`٣`, `１２`) reddedilmesi
- şema göçü 3: sürüm 2 veritabanının `kur` ile 3'e geçmesi; `fiyatlar` dahil bütün veri tablolarının (id'ler, kaynak ayrıntısı, SHA, id boşluğu) ve durum raporunun birebir aynı kalması; şemada yalnızca `fiyatlar` tanımının ve yeni `piyasa_kodlari` tablosunun değişmesi; `fiyatlar`'a başvuran tetikleyici ve yabancı anahtar olmaması; son ifadesi hatalı göçün tamamen geri alınması; yabancı anahtar ihlali olan dosyada göç yapılmaması; 1 -> 3 göçü ve yeni kurulumla aynı şema; sürüm 2 yedeğinin geri yüklenip `kur` ile güncellenmesi ve `--kontrol`'de yalnızca şema ile `sema_surumu` farkı göstermesi; `binance` kaynağı ve `piyasa_kodlari` kısıtları; `piyasa_kodlari` tablosu eksik dosyanın açılmaması
- fiyat yükleme: aynı gün dört kaynakta öncelik; eşleme uyarısının miktar ölçütü; uydurma TEFAS dosyasının komut satırından kuru, onaysız ve onaylı yüklenmesi; ikinci yüklemenin hiçbir şeyi değiştirmemesi; çakışmada, sıfır fiyatta ve biçim hatasında hiçbir şey yazılmaması; tek işlem; `piyasa-kodu` komutu
- geleceğe bakma
- şifreli yedek: yedek alıp geri yükleyince verinin birebir aynı çıkması; yanlış parolanın, başlıkta ya da şifreli içerikte tek baytı değişmiş dosyanın ve kesik dosyanın reddedilmesi (hiçbir durumda hedefte dosya oluşmaması); aynı veriyle alınan iki yedeğin tuz, nonce ve şifreli içeriğinin farklı olması; dosyada düz metin tablo adı ve SQLite başlığı bulunmaması; onay verilmezse canlı veritabanının değişmemesi; başka bir bağlantı açıkken, onay beklenirken canlı veritabanı değiştiğinde, hedefin yanında eski `-wal` dosyası varken ve OneDrive içine geri yüklemenin reddedilmesi; gerçek terminal yokken parolanın sorulmaması; WAL kipinde, açık bir işlem varken alınan yedeğin tutarlı olması; komut satırında traceback ve parola görünmemesi

`tests/test_ozellik_replace.py` aynı REPLACE kuralını Hypothesis ile rastgele satırlar ve değerlerle dener. Yedek testlerinin parolası her çalıştırmada `secrets` ile rastgele üretilir ve yalnızca bellekte durur. Testler gerçek yedek klasörlerine yazmaz; sonda gerçek veritabanının ve yedek klasörlerinin değişmediği de kontrol edilir.

### Sınırlar

- **Vade durumu tarih taşımaz.** "Bozuldu" ya da kâr payısız "doldu" yapılan vadeler geçmiş tarihli raporda da kapalı görünür. Kâr payına bağlanan vadeler, kâr payının tarihine göre doğru gösterilir.
- **Kova hedef tutarı tarih taşımaz.** Hedef sonradan değiştirilirse geçmiş tarihli raporda da yeni hedefle fark ve doluluk hesaplanır.
- **Varlığın ayağı tarih taşımaz.** Bu yüzden hesabı olan varlığın ayağı değiştirilemez.
- **Strateji silme kuralı bilgisayarın saatine bağlıdır.** "Başlamış" kararı yerel tarihe göre verilir; saat yanlışsa sonuç da yanlış olur.
- **Hedefte olmayan ayak satılmadıkça hedef yüzdelerine tam ulaşılamaz.** Yeni para dağılımı satış önermez; böyle bir ayak elde durdukça hedefli ayaklar ancak kendi aralarında dengelenir.
- **3c öncesi veritabanı ve yedek açılmaz.** Strateji tabloları olmayan sürüm-1 veritabanına bağlanılmaz, böyle bir yedek geri yüklenmez.
- **Tablo adları da denetlenir.** Sürümün gerektirdiği tablolardan biri (ör. `piyasa_kodlari`) yoksa veritabanı açılmaz. `fiyatlar` tablosundaki kaynak listesinin (CHECK) içeriği denetlenmez.
- **Göç yabancı anahtar ihlalinde durur.** Her göçün sonunda `foreign_key_check` çalışır; uygulama dışındaki bir araçla yetim kayıt bırakılmışsa göç geri alınır ve veriye dokunulmaz.
- **TEFAS biçimi gözleme dayanır.** Fon kodunun 3 karakter olması ve dosya yapısı Kasım 2026'da indirilen dosyadan gözlenmiştir; TEFAS biçimi değiştirirse yükleyici dosyayı reddeder ve kodun güncellenmesi gerekir.
- **Şemanın tamlığı tetikleyici adlarıyla denetlenir.** Sürümün gerektirdiği tetikleyicilerden biri yoksa (veritabanı elle değiştirilmişse) veritabanı açılmaz, yedeği geri yüklenmez, `kur` göç uygulamaz; mesajda eksik tetikleyicinin adı yazar. Tetikleyicinin içeriği karşılaştırılmaz.
- **Elle `id = -1` yazılmamalı.** SQLite, id verilmeden yapılan eklemede tetikleyicideki `NEW.id` değerini -1 yapar. Bir tabloya elle id'si -1 olan satır eklenirse o tabloya normal ekleme "üzerine yazılamaz" diye reddedilir. Uygulama hiçbir zaman eksi id yazmaz.
- **Yabancı anahtar denetimi kapalı bir araçla silme hâlâ mümkündür.** Varlık, ayak ve hesap satırları için silme tetikleyicisi yoktur. Uygulama dışındaki bir araçta yabancı anahtar denetimi kapalıyken başvurulan bir satır silinirse yetim kayıt kalır; bu durumda `yedek_al.py` `foreign_key_check`'te durur. Aynı araçta işlemli bir hesap silinip aynı id ile başka bir varlıkla yeniden eklenirse (ya da hesabın id'si UPDATE ile değiştirilirse) yetim kayıt kalmaz ve bu denetim de yakalamaz; işlemli hesabın varlık kuralı yalnızca tek adımlı UPDATE ve REPLACE'e karşı korur. Veritabanını uygulama dışındaki araçlarla değiştirmeyin.
- **Canlı veritabanı şifresizdir.** Bilgisayardaki dosyayı disk şifrelemesi (Windows "Cihaz şifrelemesi" ya da BitLocker) korur. Yedekler ayrıca şifrelenir.
- **Parola unutulursa yedek açılamaz.** Kurtarma yolu yoktur. Parola bir parola yöneticisinde saklanmalıdır.
- **Eski yedekler otomatik silinmez.** Yedekler küçük dosyalardır, gerekirse elle silinir.
- **Parola bellekten silinemez.** Python metinleri bellekte üzerine yazılamadığı için parola, program kapanana kadar süreç belleğinde kalabilir. Diske, ekrana ya da loga yazılmaz.

### Şifreli yedek

```powershell
python yedek_al.py                                            # parolayı iki kez sorar
python yedek_geri_yukle.py <dosya>.ptyedek --kontrol          # veriyi değiştirmeden canlı veritabanıyla karşılaştırır
python yedek_geri_yukle.py <dosya>.ptyedek --hedef deneme.db  # yeni dosyaya yükler, canlıya dokunmaz
python yedek_geri_yukle.py <dosya>.ptyedek                    # canlı veritabanının yerine yükler (onaylı)
```

**Nereye yazılır:** `config.py`'deki `YEDEK_KLASORLERI` listesindeki her klasöre. Varsayılan klasör OneDrive içindeki `PiyasaTarayiciYedek/`'tir. OneDrive'ın yeri Windows'un `OneDrive` ortam değişkeninden okunur, bu yüzden kodda kişisel bir yol yoktur. OneDrive yoksa proje içindeki `yedekler/` kullanılır ve "aynı disk" uyarısı verilir. USB bellek gibi ek klasörler `config_yerel.py` içinde tanımlanır (bu dosya git dışındadır):

```python
# config_yerel.py (örnek yollar)
YEDEK_KLASORLERI = [r"C:\Kullanici\OneDrive\PiyasaTarayiciYedek", r"E:\PiyasaTarayiciYedek"]
```

Takılı olmayan bir USB klasörü atlanır ve sonunda hata olarak bildirilir. OneDrive'a yalnızca şifreli `.ptyedek` dosyaları gider. Dosya yüklenmeden önce şifrelendiği için bulut sağlayıcısı içeriği göremez.

**Yöntem:**

1. **Anlık görüntü:** Canlı dosya kopyalanmaz. `sqlite3` backup API ile bellekte tutarlı bir görüntü alınır. Böylece WAL dosyasındaki kaydedilmiş değişiklikler dahil olur, başka bir programın yarım kalmış işlemi dahil olmaz. Görüntü `PRAGMA integrity_check` ve `foreign_key_check`'ten geçirilir. Şifresiz hali hiçbir zaman diske yazılmaz.
2. **Şifreleme:** AES-256-GCM kullanılır. Anahtar paroladan scrypt ile türetilir (n = 2¹⁷, r = 8, p = 1). Bu yaklaşık 128 MB bellek ister ve yarım saniye sürer. Her yedekte 16 baytlık tuz ve 12 baytlık nonce rastgele üretilir. GCM şifrelerken bütünlüğü de korur: dosyada tek bir bayt değişse yedek açılmaz.
3. **Dosya biçimi:** Başlıkta sihirli metin `PTYEDEK`, biçim sürümü, scrypt ayarları, tuz, nonce ve şifreli içeriğin uzunluğu bulunur. Başlık şifrelenmez ama GCM'nin ek doğrulanan verisi olarak korunur. Şifreli kısımda küçük bir üst bilgi (oluşturma zamanı, şema sürümü, SHA-256, tablo satır sayıları) ve veritabanı durur. Tablo adları dahil hiçbir veri dosyada düz metin olarak geçmez. Bayt düzeninin ayrıntısı `yedek_ortak.py`'nin başındadır.
4. **Yazma ve doğrulama:** Yedek önce aynı klasörde geçici bir dosyaya yazılır, sonra tek adımda `portfoy_YYYYMMDD_HHMMSS.ptyedek` adına taşınır. Böylece yarım yedek kalmaz. Ardından dosya diskten geri okunup çözülür ve anlık görüntüyle karşılaştırılır. Tutmazsa dosya silinir ve hata bildirilir.

**Parola:** `getpass` ile sorulur ve ekranda görünmez. Gerçek bir terminal yoksa (bazı IDE konsolları gibi) parola ekranda görünebileceği için hiç sorulmaz; komut PowerShell ya da Komut İstemi penceresinde çalıştırılır. Yedek alırken iki kez sorulur, en az 12 karakter olmalıdır. Parola dosyaya, loga, ekrana, ortam değişkenine ya da komut satırı argümanına yazılmaz. Argüman ve ortam değişkeni kabuk geçmişine ve süreç listesine düşebildiği için bilerek desteklenmez.

**Geri yükleme:** Yedek önce bellekte çözülür ve kontrol edilir: GCM bütünlüğü, içerideki SHA-256, `integrity_check`, `foreign_key_check` ve şema sürümü. Yanlış parolada, bozuk ya da kesik dosyada anlaşılır bir hata mesajı yazılır. Traceback gösterilmez, hiçbir dosya yazılmaz.

- `--hedef YOL`: Yedek yeni bir dosyaya yazılır, canlı veritabanına dokunulmaz. Var olan bir dosyanın üzerine yazılmaz.
- Hedefin yanında eski bir `-wal`, `-shm` ya da `-journal` dosyası varsa geri yükleme reddedilir. Böyle bir dosya, yeni yazılan veritabanına ilk açılışta uygulanır ve yedeği eski veriyle karıştırır. Bozuk bir veritabanı elle taşınacaksa yan dosyalarıyla birlikte taşınmalıdır.
- Seçeneksiz: Mevcut veritabanı önce aynı klasöre `portfoy.db.<zaman>.eski` adıyla yedeklenir. Ardından yedeğin ve mevcut veritabanının tablo satır sayıları gösterilir ve onay sorulur. Varsayılan cevap "hayır"dır. Hayır denirse canlı veritabanı değişmez, `.eski` kopyası silinir. Evet denirse önce, onay beklenirken canlı veritabanına yeni kayıt girilip girilmediğine bakılır. Girildiyse o kayıt `.eski` kopyasında olmadığı için geri yükleme yapılmaz. Ardından veritabanının başka bir programda açık olmadığı kontrol edilir. Yedek önce geçici bir dosyaya yazılıp kontrol edilir, sonra tek adımda canlı dosyanın yerine konur.
- `--kontrol`: Veriyi değiştirmeden ve dosya oluşturmadan yedeği canlı veritabanıyla tablo tablo karşılaştırır. Ayda bir çalıştırılması önerilir. (SQLite bağlantıyı kapatırken WAL'daki kayıtları ana dosyaya aktarabilir. İçerik aynı kalır, dosyanın değişme zamanı değişebilir.)
- Hedef ya da canlı veritabanı OneDrive içindeyse geri yükleme reddedilir.
- Koddan eski şema sürümündeki bir yedek de geri yüklenir; geri yüklenen dosya kullanılmadan önce `python islem_ekle.py kur` ile güncellenmelidir. Geri yükleme bunu bir bilgi satırıyla hatırlatır. Göçten önce alınmış bir yedekle `--kontrol` çalıştırılırsa şema ve `sema_surumu` tablosunun "FARKLI", diğer tabloların "aynı" çıkması beklenir.

#### Yedeğin makine dışı kopyası ve geri yükleme provası

OneDrive'daki yedek; hesabın kilitlenmesi, eşitlemeyle yayılan bir silme ya da fidye yazılımı gibi bir sorunda canlı veritabanıyla birlikte etkilenebilir. Bu yüzden en yeni yedeğin bir kopyası ayda bir ikinci bir bulut hizmetine (OneDrive dışında) elle yüklenir; o kopyayla karşılaştırma provası üç ayda bir yapılır. OneDrive'ın yedek klasörünü gerçekten eşitlediğini ara sıra web arayüzünden kontrol edin (en yeni dosyanın tarihi aynı olmalı).

1. `python yedek_al.py` ile yeni bir yedek alın.
2. Yedek klasöründeki en yeni `portfoy_*.ptyedek` dosyasını ikinci hizmete elle yükleyin. Dosya şifreli olduğu için hizmet içeriği göremez. Parolayı aynı hizmete ya da dosyanın yanına koymayın. Parolaya bilgisayar olmadan da ulaşılabildiğinden emin olun (bulut eşitlemeli parola yöneticisi ya da güvenli yerde kâğıt kopya); bilgisayar kaybolursa parola olmadan hiçbir yedek açılmaz.
3. Prova (üç ayda bir): Yüklediğiniz dosyayı o hizmetten "İndirilenler" klasörüne geri indirin ve indirilen kopyayı canlı veritabanıyla karşılaştırın:

```powershell
$y = (Get-ChildItem "$env:USERPROFILE\Downloads\portfoy_*.ptyedek" | Sort-Object Name)[-1].FullName
python yedek_geri_yukle.py $y --kontrol
Remove-Item $y
```

Beklenen: "Yedek canlı veritabanıyla aynı." Yedek alındıktan sonra yeni kayıt girildiyse ilgili tablolar "FARKLI" görünür; o zaman prova yeni bir yedekle tekrarlanır. Yanlış parola, bozuk ya da eksik inmiş dosya anlaşılır bir hata verir ve hiçbir dosya yazılmaz.

4. İkinci hizmette son birkaç kopyayı tutun, eskileri elle silin. İndirilen kopya proje klasörüne ya da OneDrive'a kaydedilmez; prova sonunda silinir (yukarıdaki son satır).

### Şema güncellemesi

Kodda şema sürümü yükseldiğinde (ör. sürüm 1'den 2'ye) var olan veritabanı açılmaz, önce `kur` ister. Göç verileri değiştirmez: göç 2 yalnızca şemaya ekleme yapar, göç 3 `fiyatlar` tablosunu aynı satırlar ve id'lerle yeniden kurar. Her göç tek bir veritabanı işleminde uygulanır; hata olursa o göç tamamen geri alınır. `kur` önce dosyanın kendi sürümüne uyup uymadığına bakar; uymuyorsa (3c öncesi şema ya da eksik tetikleyici) veriye dokunmadan durur. (Bağlantı dosyayı WAL kipine geçirir; `kur` ile kurulmuş bir veritabanı zaten bu kiptedir.)

```powershell
# 1) Veritabanını açık tutan bir program olmadığından emin olun, sonra yedek alın (dosya adını not edin)
python yedek_al.py
# 2) İsteğe bağlı: raporu karşılaştırma için kaydedin. Yeni kod eski sürümü açmadığı için bu adım
#    yalnızca kod güncellenmeden önce, eski kodla yapılabilir; yapılmadıysa atlanır.
python portfoy_durum.py > $env:TEMP\durum_once.txt
# 3) Kodu güncelleyin (yeni şema sürümünü getiren commit; örneğin git pull), sonra göç.
#    Beklenen: "Göç uygulandı: sürüm 1 -> 2."
python islem_ekle.py kur
# 4) Rapor normal açılmalı; 2. adım yapıldıysa fark olmamalı ("FC: fark bulunamadı" ya da İngilizce Windows'ta "FC: no differences encountered"). PowerShell 5.1'de `>`
#    UTF-16 yazdığı için /U kullanılır. İki dosya kişisel tutar içerir, sonra silin.
python portfoy_durum.py > $env:TEMP\durum_sonra.txt
fc.exe /U $env:TEMP\durum_once.txt $env:TEMP\durum_sonra.txt
Remove-Item $env:TEMP\durum_once.txt, $env:TEMP\durum_sonra.txt
# 5) Göç öncesi yedekle karşılaştırma. Beklenen: "Şema: FARKLI", sema_surumu "yedek 1, canlı 2 satır, FARKLI",
#    diğer bütün tablolar "aynı"
python yedek_geri_yukle.py <1. adımdaki dosya>.ptyedek --kontrol
# 6) Yeni sürümle yedek alın ve kontrol edin. Beklenen: "Yedek canlı veritabanıyla aynı."
python yedek_al.py
python yedek_geri_yukle.py <yeni dosya>.ptyedek --kontrol
```

#### Sürüm 3 (fiyat yükleyici) için adımlar

Sürüm 3, `fiyatlar` tablosuna `binance` kaynağını ekler (tablo aynı verilerle yeniden kurulur) ve `piyasa_kodlari` tablosunu getirir. Komutlar aynı PowerShell penceresinde sırayla çalıştırılır; `$k`, `$y1` ve `$y2` o pencerede kalır. OneDrive yoksa ilk satırdaki klasör yerine `$k = "yedekler"` yazılır.

```powershell
.venv\Scripts\Activate.ps1
python yedek_al.py
$k = "$env:OneDrive\PiyasaTarayiciYedek"
$y1 = (Get-ChildItem "$k\portfoy_*.ptyedek" | Sort-Object Name)[-1].FullName
python portfoy_durum.py > $env:TEMP\durum_once.txt
git switch main
git pull
python islem_ekle.py kur
python portfoy_durum.py > $env:TEMP\durum_sonra.txt
fc.exe /U $env:TEMP\durum_once.txt $env:TEMP\durum_sonra.txt
Remove-Item $env:TEMP\durum_once.txt, $env:TEMP\durum_sonra.txt
python yedek_geri_yukle.py $y1 --kontrol
python yedek_al.py
$y2 = (Get-ChildItem "$k\portfoy_*.ptyedek" | Sort-Object Name)[-1].FullName
python yedek_geri_yukle.py $y2 --kontrol
python islem_ekle.py piyasa-kodu
```

Beklenenler:

- `kur`: "Göç uygulandı: sürüm 2 -> 3." Göç 2 henüz uygulanmadıysa "Göç uygulandı: sürüm 1 -> 3."
- `fc.exe`: "FC: fark bulunamadı" (İngilizce Windows'ta "FC: no differences encountered").
- `$y1 --kontrol`: "Şema: FARKLI"; `sema_surumu` yedek 2, canlı 3 satır, FARKLI; `piyasa_kodlari` yedek 0, canlı 0 satır, aynı; diğer bütün tablolar aynı.
- `$y2 --kontrol`: "Yedek canlı veritabanıyla aynı."
- `piyasa-kodu`: miktarı sıfırdan büyük olan her fon için (Parça 2'den sonra kripto için de) bir kez çalıştırılır (bkz. "Fiyat yükleme").

Geri dönmek gerekirse `python yedek_geri_yukle.py $y1` (onaylı) çalıştırılır. Geri yüklenen sürüm 2 dosyası yeni kodla yine `kur` ister; sürüm 3 yedeği eski kodla açılmaz.

`kur` "3c öncesi" ya da "şema eksik" hatası verirse veriye dokunulmamıştır; dosyayı olduğu gibi bırakıp nedenine bakın. Geri dönmek gerekirse 1. adımdaki yedek `python yedek_geri_yukle.py <dosya>.ptyedek` ile (onaylı) geri yüklenir; geri yüklenen sürüm 1 dosyası yeni kodla yine `kur` ister. Yeni sürümle alınan yedek eski kodla açılmaz ("koddan yeni").

**Son yedek uyarısı:** `portfoy_durum.py` raporun sonunda son yedeğin tarihini yazar. Hiç yedek yoksa ya da son yedek `YEDEK_UYARI_GUN` (7) günden eskiyse uyarır. Bu satır değerleme tarihine değil bugüne bakar. Yalnızca dosya adlarını okur, parola istemez. Canlı veritabanı OneDrive içindeyse ayrıca uyarı verir.

## Dashboard

Yerel, salt-okuma bir dashboard (4. adım; plan `raporlar/dashboard_plan.md`, git dışı). İki ekran var: **Genel Bakış** (ana mesaj, toplam varlık ve dönem değişimi, aylık değer grafiği, dağılım, strateji ayakları, veri durumu, kurallar) ve **Varlıklar** (kova bölümleri; her varlık tam genişlikte bir satır: değer, pay, fiyat ve "maliyet → bugün" çubuğu). Tasarım kuralları `arayuz/TASARIM.md`'de. Performans, Dengeleme, Analiz ve İşlemler sonraki adımlarda gelecek.

### Kurulum ve başlatma

```powershell
pip install -r requirements-kilit.txt         # FastAPI ve uvicorn dahil
cd arayuz; npm ci; npm run build; cd ..       # Node.js 24; arayüzü arayuz/dist/ klasörüne derler
python baslat.py --demo                       # uydurma veriyle dener (geçici klasör, çıkışta silinir)
python baslat.py --demo --senaryo kisa        # ilk gerçek açılışın durumunu taklit eden kısa geçmişli demo
python baslat.py                              # gerçek veritabanı, salt okuma
python baslat.py --logo-listesi               # yerel logo dosyalarının beklenen adları (sunucu açmaz)
```

Masaüstüne kısayol için `dashboard.cmd` (Windows; proje klasörüne geçer, `.venv` varsa etkinleştirir ve `python baslat.py` çalıştırır; ek argümanlar aynen geçer).

Tarayıcı `http://127.0.0.1:8765/` adresinde kendiliğinden açılır; `--tarayicisiz` ile açılmaz. Port 8765 doluysa açık bir mesajla durur, başka porta geçmez. Kapatmak için Ctrl+C. Süreç sert kapatılırsa (görev yöneticisi gibi) demo klasörü geçici klasörde kalır; sonraki `--demo` açılışında silinir.

Arayüz üzerinde çalışırken: `python baslat.py --demo --gelistirme` ve ayrı bir pencerede `cd arayuz; npm run dev` (Vite, `127.0.0.1:5173`; `/api` isteklerini 8765'e aktarır). API değişince `python openapi_yaz.py` ve `cd arayuz; npm run tip` çalıştırılır.

**Demo senaryoları:** `--demo` yılbaşından bugüne aylık birikimi gösterir. `--demo --senaryo kisa` ilk gerçek açılışın durumunu (rakamlarını değil) taklit eder: açılış bugünden 15 gün önce tek ACILIS işlemiyle (maliyeti bilinmeyen bakiyeler), ardından bir yatırma ve hesaplar arası bir aktarım; strateji portföyünde yalnızca gram altın doludur (diğer ayaklar "henüz alınmadı"), açılıştan beri eldeki varlıklara yeni fiyat girilmemiştir (Değişim'de "yeni fiyat girilmedi" cümlesi) ve gider tamponu tanımlı değildir. İki bankada vadesiz hesap, iki boş acil hesabı, acil kovasında vadeli katılma hesabı, plan dışında gümüş ve üç uydurma coin vardır; gümüşün fiyatı 35 günden eskidir, gram altının tek fiyatı açılıştan 6 gün sonradır (açılış değeri yaklaşık) ve bir coin'in fiyatı ₺1'in altındadır. `--tamponsuz` varsayılan demoda gider tamponunu tanımsız bırakır. Açılış bakiyelerinin maliyeti bilinmediği için bu senaryoda Varlıklar'da maliyet çubuğu yoktur; sayfa başında nedeni tek cümleyle yazar. Testlerin kenar durumları (fiyatı hiç olmayan coin, tanımlı tampon) pytest yardımcısıyla (`kisa_olustur(coinc_fiyatsiz=True)`, `tampon=True`) ayrıca kurulur; ekranda görünen senaryo değişmez. Bütün rakamlar sabit tohumlu uydurma sayılardır.

**Gider tamponu (isteğe bağlı):** Vadesiz hesapta kalan bir aylık gider tamponu kişisel olduğu için kodda yoktur. `config_yerel.py`'ye tam sayı TL olarak eklenir: `NAKIT_TAMPONU_TL = 30000` (örnek değer). Tanımlıysa dağıtılmamış nakit tamponu aştığında ana mesaj para sırasını hesaplar: önce acil durum hedefine kalan tutar, acil durum doluysa strateji portföyünün en eksik ayağı (hesap, tavsiye değil). Tanımlı değilse bu mesaj üretilmez ve ekranda "tampon tanımlı değil" yazar.

### İlk gerçek açılış

1. Arayüzü derleyin: `cd arayuz; npm ci; npm run build; cd ..`
2. İsterseniz gider tamponunu `config_yerel.py`'ye ekleyin: `NAKIT_TAMPONU_TL = 30000` (örnek değer; yoksa ekranda "tampon tanımlı değil" yazar).
3. TÜFE'yi güncelleyin: `python evds_cek.py tufe` (yalnızca TÜFE serisini indirir). TÜFE dosyasının son ayı bugünden iki aydan eskiyse Veri durumu bölümü bu komutu hatırlatır.
4. Dashboard'u açın: `python baslat.py`
5. Toplam varlığı komut satırı raporuyla karşılaştırın: `python portfoy_durum.py`. İkisi aynı hesabı kullanır (testte kuruşu kuruşuna denetlenir).
6. Logo isterseniz beklenen dosya adlarını görün: `python baslat.py --logo-listesi` (veritabanını salt okuma açar, sunucu açmaz).

**Yaklaşık açılış değeri.** Açılış kaydındaki TL dışı bakiyelerin (altın, fon, coin) değeri açılış günü ya da öncesine ait fiyatla bulunur. Banka geçmiş tarihli fiyat vermediği için bu fiyat sonradan girilemeyebilir; o durumda açılıştan sonraki en fazla `ACILIS_YAKLASIK_FIYAT_GUN` (7) takvim günü içindeki ilk fiyat açılış değeri olarak kullanılır ve ekranda görünür biçimde etiketlenir ("yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla"). Bu kural yalnızca açılış değeri içindir (dış akış ve "Açılıştan bu yana"nın başlangıcı; Performans bölümündeki XIRR da aynı değeri kullanacak); günlük değerleme geleceğe bakmaz, bir tarihteki değer o tarihte bilinen fiyatla bulunur. Bir dönemin hesabı dönem sonundan sonraki fiyatı kullanmaz. Pencere henüz dolmadıysa ekran fiyatın en geç hangi güne kadar girilebileceğini yazar. İlk fiyat 7 günden de sonraysa toplam yine hesaplanır, ama değişim ve yatırılan para çizgisi "hesaplanamadı" der ve nedenini, fiyatı eksik varlığı adıyla söyler.

### Güvenlik

- Veritabanına yalnızca okumak için bağlanır (`yedek_ortak.okuma_baglantisi`: `mode=rw` + `PRAGMA query_only=ON`). `mode=ro` kullanılmaz: WAL kipinde `-wal`/`-shm` yan dosyalarını geride bırakır ve `yedek_geri_yukle.py` veritabanını "açık" sanar. Bağlantı her istekte açılıp kapanır. Şema göçü yapılmaz; şema sürümü uymazsa durur.
- API yalnızca GET kabul eder; başka her yöntem 405 alır. İşlem ve fiyat girişi komut satırında kalır (`islem_ekle.py`, `fiyat_yukle.py`).
- Sunucu yalnızca `127.0.0.1`'e bağlanır (`config.DASHBOARD_HOST`; başka adres kodda reddedilir). Host başlığı yalnızca `127.0.0.1` ya da `localhost` olabilir (DNS rebinding'e karşı). CORS yalnızca `--gelistirme`'de Vite'in yerel adresine açılır.
- Çalışma anında dış istek yoktur: CDN, Google Fonts, analitik yok; yazı tipleri (Inter ve başlık yazı tipi) ve ikonlar (lucide-react) npm paketlerinden derlemeye gömülür. FastAPI'nin `/docs`, `/redoc` ve `/openapi.json` sayfaları kapalıdır (Swagger dış sunucudan yüklenir).
- CSP `default-src 'self'`; satır içi stile tek istisna, rakam geçişi kütüphanesi NumberFlow'un gölge DOM'a eklediği sabit stilin SHA-256 özetidir (`style-src 'self' 'sha256-…'`, `unsafe-inline` yok). Özet `arayuz/csp.json`'dadır. **Bakım:** NumberFlow güncellenip stili değişirse `arayuz/src/csp.test.tsx` düşer ve yeni özeti yazdırır; o özet `csp.json`'a yazılır (başka bir şey eklenmez).
- Kurum ve varlık simgeleri (banka, borsa, fon kurucusu, coin logoları) repoya girmez: isterseniz git dışı `arayuz/public/yerel-logolar/` klasörüne `<kurum_kodu>.svg|png` ya da `<varlik_kodu>.svg|png` koyun; kod logo indirmez, demoda kullanılmaz, yoksa baş harfli rozet ve tür ikonu görünür.
- Testler ve uçtan uca test yalnızca uydurma demo verisiyle çalışır. Gerçek veriyle alınan ekran görüntüsü yalnızca git dışı `raporlar/ekran/` klasörüne konur.

### Hesap kuralları

- Değerler vergi ve masraf öncesidir: miktar × son fiyat ("Bugünkü fiyatla değer (vergi ve masraf öncesi)"). Vergi ve stopaj ekrana konmaz.
- Reel değerler `tufe.py`'deki tek kuralla hesaplanır: tarihin ayının TÜFE'si, ancak hesap tarihinde yayımlanmışsa (ay sonu + `TUFE_YAYIN_GUNU` gün). TÜFE'si yayımlanmamış ay için reel değer **yoktur** ("geçici" = TÜFE'si bekleniyor); son yayımlanan TÜFE ile bölmek o ayın enflasyonunu sıfır saymak olurdu. Bu yüzden içinde bulunulan ayın değişiminde reel rakam yerine "reel: Kasım TÜFE'si 5 Aralık'ta" yazar; Reel seçilince değişim, TÜFE'si yayımlanmış son ay sonuna kadar hesaplanır ve etiketlenir ("Ekim 2026"). Aylık grafikte yayımlanmamış nokta reel modda çizilmez. Backtest betikleri de aynı kuralı kullanır; orada hesap tarihi koşunun takvim bitişidir ("Reel getiri" bölümü).
- Aylık grafikte toplam varlığın yanında "Yatırılan para (açılış bakiyesi + net yeni para)" çizgisi vardır; iki çizgi arasındaki fark birikimin ne kadarının fiyat değişiminden geldiğini gösterir (ayrıca hesaplanıp yazılmaz). Reel modda her akış kendi ayının TÜFE'siyle çevrilir. Değer ekseni ₺0'dan başlamaz.
- Kısa geçmiş: değeri olan iki nokta yoksa (ilk ay sonu gelmedi, fiyatı olmayan hesap var, reel değeri olan nokta az) grafik çizilmez; yerine API'nin tek cümlesi ("Aylık grafik ilk ay sonundan sonra oluşur (30 Kasım)."); kısa geçmişte yerine zaman şeridi (açılış, bugün, ilk ay sonu, dengelemeye kadar dolan vadeler, dengeleme) ve bugünkü değer gösterilir.
- Kovalar ekranda para planı sırasıyla gelir: Strateji portföyü, Acil durum, Dağıtılmamış nakit, Plan dışı. Varlıklar ekranında pay her satırda toplam varlık içindeki paydır; strateji kovasında satır başlığı ayağın adıdır (fonun tam adı altında) ve ayaklar Genel Bakış'taki sırayla gelir. Bakiyesi sıfır hesap gösterilmez (bütün hesapları sıfır olan varlık, ayak ve kova da); kararı API verir (`sifir_bakiye` alanı), sıfır değer olduğu için hiçbir toplam değişmez.
- Her fiyatın yanında tarihi ve kaynağı yazar (elle, TEFAS dosyası, Binance, EVDS). Metallerde (altın, gümüş) etiket "elle, banka alış"tır: 11.11 kararıyla metal değerlemesi bankanın alış fiyatıyla yapılır. "Eski" etiketi yalnızca elle ve TEFAS dosyası kaynaklı fiyat `DASHBOARD_FIYAT_ESKI_GUN` (35) takvim gününden eskiyse çıkar. `portfoy_durum.py`'nin 5 iş günü uyarısı değişmedi.
- Dengeleme günü (`DENGELEME_AY_GUN`, 31.12) ve reel düşüş gözden geçirme eşiği (`GOZDEN_GECIRME_REEL_DUSUS_YUZDE`, %35) `config.py`'dedir; ekranda kural metni olarak görünür, alarm değildir.
- Dönem değişimi yaklaşıktır: dönemdeki dış nakit akışları dönem sonunda sayılır. Kesin getiri (XIRR) sonraki bir adımdadır.
- **Açılış bakiyesi yeni para değildir.** ACILIS, açılış değeriyle (açılış günündeki piyasa değeri; o gün fiyat yoksa "Yaklaşık açılış değeri" kuralı) dış akış sayılır (getiri değildir; plan §4b'deki XIRR tanımıyla aynı), ama ekranda "Yeni eklenen para" yalnızca yatırma − çekmedir; dönemde açılış varsa "Açılış bakiyesi (yeni para değil)" ayrı satırda yazar. Yatırılan para çizgisi açılış bakiyesiyle başlar.
- Dönem başında değer yoksa (ilk kayıt dönem içindeyse) değişim "Açılıştan bu yana" hesaplanır: açılış gününün sonundaki değerden bugüne, sonraki dış akışlar düşülerek. Ekranda "Dönem başında (31 Ekim) değer yoktu." notu durur. İlk kayıt bugünse yüzde yazılmaz. TÜFE'si yayımlanmış son ay açılıştan önceyse reel dönem yoktur ve hangi ayın TÜFE'sinin beklendiği yazar.
- Vadeli katılma hesabında vade tarihi hesabın alt satırında ("vade 21.12"), beklenen kâr payı "bilgi" olarak yazar; değere ve toplamlara katılmaz.
- **Maliyet → bugün (Varlıklar):** fark = bugünkü değer − FIFO maliyet, yüzde maliyete göre. Çubuk yalnızca maliyeti tamamen bilinen ve değeri bilinen TL dışı varlıkta çizilir; ölçek bütün satırlarda ortaktır (en büyük maliyet ya da değer = tam çubuk). TL hesaplarında "maliyet farkı yok (TL)", maliyeti kısmen ya da hiç bilinmeyende nedeni yazar. Sayfa başındaki "Toplam maliyet → bugün" satırı yalnızca çubuklu kalemleri toplar ve kapsamını (kalem sayısı, toplam içindeki payı, dışarıda kalanlar) söyler. Bütün sayılar ve çubuk konumları API'den gelir.
- **Tarih biçimi:** düzyazıda uzun tarih ve Türkçe ek ("21 Ekim", "5 Aralık'ta"; yıl yalnızca bugünün yılından farklıysa), tablo, liste, Veri durumu ve fiyat tarihlerinde sayısal ("27.11.2026"). Yardımcı tektir: `tufe.py` (`uzun_tarih`, `duz_tarih`, `tarih_ekli`).
- Ana mesajda hesap kodu yerine okunur ad yazar: kurum adı ve hesap türünün Türkçe adı ("Örnek Banka katılma hesabı: vade 22 gün sonra (21.12.2026) doluyor."). Aynı adda başka bir bakiyeli hesap varsa ayraçta varlık adı (TL dışı) ya da kova adı (TL) eklenir; yine ayırt edilemiyorsa son çare olarak hesap kodu.
- Maliyet (FIFO): hiçbir kısmının maliyeti bilinmiyorsa (açılış bakiyesi gibi) yalnızca "bilinmiyor" yazar, "₺0,00" yazılmaz; kısmen biliniyorsa bilinen tutar ve altında "Y birim için bilinmiyor".
- Kripto fiyatı büyüklüğe göre yazılır: ₺1.000 ve üstü 0 ondalık, ₺1–₺1.000 arası 2 ondalık, ₺1'in altı 4 anlamlı basamak (₺0,5827). Tam değer fiyatın üzerine gelince görünür.
- **Son yedek (dashboard):** Gün eşiği yoktur (ayda bir yedek alan rutinde 7 gün kuralı hep uyarırdı). Veri durumu'nda "Son yedek 29.11.2026 14:05, sonrasında değişiklik yok." gibi sakin bir satır durur; uyarı yalnızca hiç yedek yoksa ya da son yedekten sonra veritabanı değiştiyse çıkar. Değişiklik yalnızca dosya bilgisinden (`os.stat`: ana dosyanın ve boş olmayan `-wal` dosyasının değişme zamanı) anlaşılır, içerik okunmaz; dashboard'un salt okuma bağlantısı bu zamanı değiştirmez (testli). Yedek uyarısı ana mesaj olabilir, ama yalnızca daha öncelikli bir mesaj (değeri bilinmeyen hesap, eski fiyat, vade, fazla nakit) yoksa; ana mesajın altında tekrar edilmez. `portfoy_durum.py`'nin 7 günlük uyarısı değişmedi.

### API uçları (yalnızca GET)

| Uç | İçerik |
|---|---|
| `/api/saglik` | Veritabanı durumu, salt okuma doğrulaması (`PRAGMA query_only`), şema sürümü, yayımlanmış son TÜFE ayı, demo mu |
| `/api/genel-bakis?donem=ay` (`ceyrek`, `yil`, `acilis`; verilmezse varsayılan: "Ay" seçilemiyorsa "Açılıştan beri") | Ana mesaj (manşet vurgusu), dönem seçenekleri (seçilemeyenin nedeni), toplam değer, bağlam satırı, ölçekli şelale (nominal; reel dönemde reel TL), yeni fiyat yok bayrağı, bugüne kadarki dönem değişimi ve TÜFE'si yayımlanmış son ay sonuna kadarki reel dönem (nominal ve reel; yeni para ve açılış bakiyesi ayrı, açılıştan bu yana bayrağı ve kapsam notu), TÜFE dosyası güncel değilse notu, kovalar (hedefe kalan dahil), strateji ayaklarının hedef ve gerçek ağırlığı (çubuk konumları ve en eksik ayak dahil), dağılım grupları, dengelemeye kalan gün, fiyat tazeliği (en eski fiyat tarihi), tampon, uyarılar, son yedek, boş veritabanı bayrağı |
| `/api/aylik-seri` | Ay sonu değerleri (toplam ve kovalar), olay notları, ay sonu noktası yokken zaman şeridi, birikimli yatırılan para, reel değerler ve geçici (TÜFE'si bekleniyor) bayrağı, bugünkü nokta, ay sonu sayısı, grafik çizilemiyorsa yerine gösterilecek cümle (nominal ve reel), yatırılan para hesaplanamıyorsa nedeni |
| `/api/varliklar?tarih=` | Kova, ayak, varlık ve hesap kırılımı: miktar, fiyat (tarih ve kaynakla), değer (yoksa kısa neden), FIFO maliyet, toplam içindeki pay, hesap türü ve kurum adı, sıfır bakiye işareti (`sifir_bakiye`), açık vadeler (bitiş, kalan gün, beklenen kâr payı; yalnızca bilgi), maliyete göre fark ve çubuk konumları (`maliyete_gore`; çizilemiyorsa `maliyet_farki_notu`), sayfa başı maliyet özeti (`maliyet_ozeti`, kapsam notuyla; yoksa `maliyet_ozeti_notu`) |
| `/api/kurallar` | Kural metinleri, sabitler ve değişimin hesaplanma yöntemi |
| `/api/logolar` | Yerel simge klasöründeki kod → adres eşlemesi (demoda ve klasör yoksa boş) |

Tutarlar ve yüzdeler ondalık noktalı metin olarak döner (`"1234.56"`); arayüz yalnızca Türkçe biçime çevirir, hesap ve bölme yapmaz (çubuk konumları da API'den). Görünen metinlerde ham kod yoktur (hesap okunur adla: kurum + hesap türü).

### Görünüm

- Yazı: gövde, etiket, tablo ve bütün liste rakamları Inter (tabular rakam, 400 ve 600). Başlık yazı tipi Fraunces yalnızca ana mesajda, toplam varlık rakamında ve bölüm başlıklarındadır; tek kalınlıktır (400) ve `arayuz/src/index.css`'teki tek token'dan (`--font-display`) gelir. `arayuz/src/yazitipi.test.ts` font dosyalarının cmap tablosundan ₺ ve Türkçe harflerin (ğ Ğ ş Ş ı İ ç Ç ö Ö ü Ü) varlığını denetler.
- Varlık renkleri sabittir (`arayuz/src/index.css`); gümüşün kendi rengi vardır (`--color-gumus`, soğuk nötr gümüş; altının sıcak tonundan ayrı) ve ikonu külçedir.
- Kabuk (tasarım turu 4): 56 px üst çubuk (sayfa sekmeleri ve Nominal | Reel); sekme ve ölçü adres çubuğunda (`#/varliklar?olcu=reel`). Nominal/Reel yalnızca Değişim'i, şelaleyi ve aylık grafiği değiştirir.
- Şelale: uçlar ve adımlar aynı ölçekte (eksen kesilmez); her adım bir öncekinin bittiği yerden başlar ve ince kesik çizgiyle ona bağlanır, en az 4 px görünür; birden çok adım aynı yöndeyse yanında toplam değişimdeki payı yazar (API).
- Ana mesaj: olağan bilgi mesajı tam boy, uyarı ve hata bir kademe küçük (tür API'den). Eşit en eksik ayaklarda etiket grubun altında bir kez, ayak adlarıyla.
- Dağılım şeridi: strateji ayakları sabit varlık renkleriyle, kovalar acil durum lila, dağıtılmamış nakit koyu mavi, plan dışı taralı açık nötr; genişlikler API'nin toplam içindeki paylarıdır, yüzde dilimin içinde. Dilime gelince ilgili ayak ya da kova satırı vurgulanır (tersi de). Klavye: şerit tek Tab durağı; ok tuşları, Home, End. Kova renklerinin kontrast ve renk körlüğü ölçümü `arayuz/src/renk.test.ts`.
- Geniş ekran: içerik en fazla 1440 px, ortalı; zemin `html` ve `body`'de koyu.

## Bağımlılıklar

Yeni paket sabit sürümle eklenir; sürüm en az 14 gün önce yayımlanmış, geri çekilmemiş en yeni kararlı sürümdür.

- **Python:** Doğrudan bağımlılıklar `requirements.txt` ve `requirements-dev.txt`'te. Dolaylılar dahil bütün paketler `requirements-kilit.txt`'te; CI ve yerel kurulum bu dosyadan yapılır. Kilit, boş bir sanal ortamda pip'in tarih sınırıyla üretilir: `python -m pip install --uploaded-prior-to=<bugünden 14 gün önce>T00:00:00Z -r requirements-dev.txt`, sonra `pip freeze` (colorama satırına `; sys_platform == "win32"` eklenir). `tests/test_bagimlilik_kilidi.py` doğrudan bağımlılıkların kilitte aynı sürümle durduğunu denetler.
- **npm (`arayuz/`):** `npm install --before=<bugünden 14 gün önce> <paket>`; `arayuz/.npmrc` tam sürüm yazar (`save-exact`) ve paket kurulum betiklerini çalıştırmaz (`ignore-scripts`). `package-lock.json` commit edilir; CI `npm ci` ile kurar.

Dashboard için eklenen paketler:

| Paket | Sürüm | Lisans | Gerekçe |
|---|---|---|---|
| fastapi | 0.162.5 | MIT | GET uçları, pydantic yanıt modelleri, OpenAPI şeması |
| uvicorn | 0.54.0 | BSD-3-Clause | ASGI sunucusu (ekstrasız; yalnızca 127.0.0.1) |
| httpx2 (geliştirme) | 2.16.0 | BSD-3-Clause | FastAPI/Starlette TestClient (Starlette `httpx` kullanımını kaldırıyor) |
| react, react-dom | 19.3.1 | MIT | Arayüz |
| @tanstack/react-query | 5.107.1 | MIT | API önbelleği ve yeniden yükleme |
| @radix-ui/react-tabs | 1.2.1 | MIT | Erişilebilir sayfa sekmeleri (üst çubuk; hazır görünüm yok) |
| recharts | 3.10.1 | MIT | Aylık değer grafiği (animasyonları kapatılabilir) |
| @number-flow/react | 0.6.2 | MIT | Yalnızca kullanıcı dönem ya da nominal/reel seçimini değiştirince rakam geçişi |
| lucide-react | 1.72.0 | ISC | Tek ikon seti (ince çizgi, pakette gömülü; varlık türü, uyarı, açılır ok) |
| @fontsource-variable/inter | 5.3.0 | OFL-1.1 | Yerel, tabular rakamlı yazı tipi (CDN yok) |
| @fontsource-variable/fraunces | 5.3.0 (19.07.2026) | OFL-1.1 | Başlık yazı tipi (yalnızca ana mesaj, toplam varlık, bölüm başlıkları). Değişken; kalınlık 400'e sabit, optik boyut ekseni, SOFT 50, WONK 0. ₺ ve Türkçe harfler fontta (adaylardan Instrument Serif'te ₺ yoktu) |
| vite, @vitejs/plugin-react (geliştirme) | 8.3.8, 6.3.0 | MIT | Derleme ve geliştirme sunucusu |
| typescript (geliştirme) | 5.9.3 | Apache-2.0 | Strict tip denetimi; openapi-typescript `^5` istediği için 5.x |
| tailwindcss, @tailwindcss/vite (geliştirme) | 4.3.5 | MIT | Token tabanlı stil |
| openapi-typescript (geliştirme) | 7.13.0 | MIT | OpenAPI şemasından TypeScript tipleri |
| vitest (geliştirme) | 5.1.0 | MIT | Birim ve bileşen testleri |
| @testing-library/react, @testing-library/dom, @testing-library/user-event (geliştirme) | 16.3.3, 10.4.2, 14.6.10 | MIT | Bileşen testleri (klavye dahil) |
| jsdom (geliştirme) | 31.0.0 | MIT | Bileşen testleri için tarayıcı ortamı |
| @playwright/test (geliştirme) | 1.65.0 | Apache-2.0 | Uçtan uca test (yalnızca demo) |
| @types/react, @types/react-dom, @types/node (geliştirme) | 19.3.0, 19.3.0, 26.6.6 | MIT | Tip tanımları |

FastAPI'nin zorunlu dolaylı bağımlılığı `opentelemetry-api` (Apache-2.0) yalnızca API katmanıdır; SDK ya da dışa aktarıcı kurulu olmadığı için veri göndermez (testlerde ağ engeli açıktır).

## Geliştirme ve CI

GitHub Actions her `main` push'unda, her pull request'te ve elle başlatıldığında (`workflow_dispatch`) altı işi paralel çalıştırır. Aynı kontroller yerelde de çalışır (sanal ortam etkin, `requirements-kilit.txt` kurulu):

```powershell
ruff check .                                # lint: sözdizimi (E9), pyflakes (F), bugbear (B)
pytest                                      # tests/ klasörü (Hypothesis "yerel" profili: rastgele örnekler)
$env:HYPOTHESIS_PROFILE="ci"; pytest        # CI'daki örneklerin aynısı (sabit örnekler)
$env:HYPOTHESIS_PROFILE="derin"; pytest     # daha çok örnek (yavaş)
pip-audit -r requirements-kilit.txt         # bütün paketler (dolaylılar dahil)
cd arayuz; npm audit --audit-level=high; npx tsc --noEmit; npx vitest run; npx vite build; cd ..
gitleaks git --redact -v --log-opts="--all" .   # tüm git geçmişinde gizli bilgi taraması
```

gitleaks 8.30.1 kullanılır. Resmî sürüm sayfasından indirilir, SHA-256'sı resmî `checksums.txt` ile karşılaştırılır ve repo dışında tutulur. `gitleaks dir` kullanılmaz, çünkü çalışma klasöründeki `.env` ve `config_yerel.py` dosyalarını da okur.

**CI ne yapar:**

- **gitleaks** (Linux): Tüm git geçmişini tarar. İkili dosya sabit sürümle indirilir ve SHA-256'sı doğrulanır. Logda yalnızca bulgu sayısı görünür, ayrıntısı görünmez.
- **ruff** (Linux): `pyproject.toml`'daki kural setiyle lint yapar.
- **pytest** (Linux ve Windows): `tests/` klasörünü çalıştırır. `veritabani_dogrulama.py` da bu testlerden biridir.
- **pip-audit** (Linux): `requirements-kilit.txt`'i, yani dolaylı bağımlılıklar dahil bütün Python paketlerini tarar.
- **arayuz** (Linux): `npm ci` (kurulum betikleri `arayuz/.npmrc` ile kapalı), `npm audit --audit-level=high`, OpenAPI tiplerinin güncelliği (`npm run tip` sonrası `git diff`), `tsc --noEmit`, Vitest, derleme.
- **uctan-uca** (Linux): Arayüzü derler, Playwright Chromium'u kurar, `baslat.py --demo` ile uydurma veriyle sayfayı açar; konsol hatası ve `127.0.0.1` dışına istek olmadığını denetler. Ardından aynı denetimleri kısa geçmişli demoyla (`baslat.py --demo --senaryo kisa`, `playwright.kisa.config.ts`) yapar; port sabit olduğu için iki çalışma art arda gelir. Demo günü sabittir: Playwright yapılandırmaları `PIYASA_DEMO_BUGUN` ortam değişkenini verir (ana demo 2026-11-26, kısa demo 2026-11-29), böylece sonuç takvime bağlı değildir. `baslat.py` bu değişkeni yalnızca `--demo` ile okur; gerçek veriyle ayarlıysa yok sayar ve uyarı yazar. Windows'ta çalışmaz (dakika maliyeti).

İş akışı yalnızca okuma yetkisiyle çalışır ve hiç secret kullanmaz. Action'lar tam commit SHA'sıyla sabitlenmiştir. CI yalnızca Python 3.14'te test eder.

**CI ne yapmaz:**

- CI'da `data/`, `veritabani/`, `yedekler/`, `.env` ve `config_yerel.py` yoktur ve oluşturulmaz. İş akışı bunu pytest'ten önce ve sonra denetler.
- data/ isteyen doğrulama betikleri (`gosterge_`, `backtest_`, `portfoy_`, `mevduat_`, `arac_dogrulama.py`) yalnızca yerelde, `calistir.py --indirmeden` ile çalışır. Adları pytest'in `test_*.py` desenine uymadığı için pytest onları toplamaz.
- Çıktı dosyası (artifact) yüklenmez.

**Testler:** Testler yalnızca geçici klasör kullanır. `tests/conftest.py` testler başlamadan önce `config.py`'deki veritabanı ve yedek yollarını ve OneDrive ortam değişkenlerini geçici bir klasöre yönlendirir. Testler bitince gerçek veritabanının ve gerçek yedek klasörlerinin değişmediğini kontrol eder; bu kontrol dosya açmaz, yalnızca boyut, değişme zamanı ve dosya listesine bakar.

Hypothesis ile özellik tabanlı testler şunları kapsar:

- yeni para dağılımı (`yeni_para_dagit`)
- sayı dönüşümlerinin gidiş-dönüşü ve geçersiz biçimlerin reddi
- `agirlik_bp`
- FIFO maliyetin bağımsız bir uygulamayla karşılaştırılması
- şifreleme gidiş-dönüşü ve tek bayt değişiminin reddi
- ASCII dışı rakam (Unicode `Nd`, örneğin `٣`, `１２`) içeren tutar ve tarihin reddi
- INSERT OR REPLACE ile üzerine yazmanın, REPLACE'e kapalı her tabloda rastgele satır ve değerlerle, yabancı anahtar denetimi açık ve kapalıyken reddedilmesi; silme ya da değiştirme yasağı olan tablo listesinin sabit listeyle aynı olması
- TEFAS fiyat metninin gidiş-dönüşü ve bozuk biçimlerin (nokta, binlik ayırıcı, boşluk, işaret, ASCII dışı rakam, 9. ondalık) reddi; rastgele TEFAS dosyasının (BOM'lu/BOM'suz, CRLF/LF) gidiş-dönüşü ve tek bozuk alanın bütün dosyayı reddetmesi
- fiyat yüklemenin tekrar edilince hiçbir şeyi değiştirmemesi; çakışmada dökümün hiç değişmemesi
- `tufe.reel_carpan`'ın geleceğe bakmaması: hesap tarihinden sonra yayımlanan TÜFE satırlarını silmek ya da değiştirmek sonucu değiştirmez; yayımlanmış ayda o ayın TÜFE'si, yayımlanmamış ayda reel değer yok (geçici = TÜFE'si bekleniyor)
- backtest reel ölçülerinin (`tests/test_backtest_reel.py`) tek kuralla aynı olması ve geleceğe bakmaması: uydurma eğri ve TÜFE ile `donem_olc`, yıllık reel getiri ve reel düşüş `tufe.reel_kesit` ile elle hesaplanan değere eşit; hesap tarihinden sonra yayımlanan TÜFE satırları sonucu değiştirmez

Dashboard testleri (`tests/test_dashboard_*.py`, `tests/test_demo_veri.py`, `tests/test_tufe.py`) uydurma demo veritabanıyla çalışır: salt okuma (yazma denemesi hata verir, istekten sonra veritabanı baytları değişmez ve `-wal`/`-shm` kalmaz), GET dışı yöntemlerin 405 alması, Host denetimi, `127.0.0.1` dışı adresin reddi, kapalı belge sayfaları, CSP (stil özeti ve bozuk `csp.json`), yerel logo listesi, ana mesajın öncelik sırası, tampon kuralı, reel dönem ve yatırılan para. `tests/test_tufe.py::test_plan_b_sutunu` ve backtest fonksiyonlarıyla aynı sayıları (P10 5,68 / −27,67 / −32,14, P4 7,34, P7 7,89) ve 2007-2025 yıllık reel getirinin önceki kuralla eşitliğini denetleyen testler yalnızca yerelde (`data/` varken) çalışır; CI'da atlanır. `tests/test_backtest_reel.py` ayrıca eski TÜFE fonksiyonlarının kök betiklerde geçmediğini ve vergi endekslemesinin (`arac_maliyet.tufe_ay`) değerlerinin değişmediğini (ayın 1-4'ünde satış, seri sonu, boşluklu ay, endeksli küçük bir araç koşusu) sabitler. Arayüz testleri (`arayuz/src/**/*.test.ts(x)`, Vitest) biçimlendiricileri, rakam geçişinin yalnızca kullanıcı seçiminde açıldığını, reel kuralını, tablo birleştirmesini, klavyeyi ve CSP özetini; uçtan uca test (`arayuz/e2e/`, yalnızca demo) üç genişlikte konsol hatası, dış istek ve animasyon olmadığını denetler.

**Ağ engeli:** `tests/conftest.py` oturum boyunca `ag_engeli.ag_engelle()`'yi açar. Yerel döngü dışındaki her bağlantı denemesi engellenir ve sayılır; bir testte sayaç artarsa, hata kodda yakalanıp yutulmuş olsa bile test düşer (engelin kendi testleri hariç). `veritabani_dogrulama.py` de aynı engelle çalışır ve sonda sayacın 0 olduğunu denetler. Engel çıkışta, istisna olsa bile, özgün `socket` fonksiyonlarını geri koyar (`tests/test_ag_engeli.py`); `calistir.py` her adımı ayrı süreçte çalıştırdığı için indirme adımları etkilenmez.

**Hypothesis profilleri:**

- `ci`: Örnekler sabittir. Kırmızı bir sonuç yerelde aynı profille birebir tekrar eder.
- `yerel`: Örnekler rastgeledir. Bulunan hatalı örnekler `.hypothesis/` klasöründe saklanır ve sonraki çalıştırmalarda yeniden denenir.
- `derin`: 2000 örnek.

**CI düşerse:** GitHub'da Actions sekmesinden kırmızı çalıştırmayı, oradan kırmızı işi ve adımı açın.

- **gitleaks:** Logda yalnızca bulgu sayısı yazar. Yerelde yukarıdaki `gitleaks` komutuyla hangi dosya ve commit olduğuna bakın. Gerçek bir anahtarsa anahtarı iptal edip yenileyin; geçmişi yeniden yazmak tek başına yetmez.
- **ruff:** Logda dosya, satır ve kural kodu yazar. Yerelde `ruff check .` ile görüp düzeltin.
- **pytest:** Hypothesis hatasında logda "Falsifying example" ve `@reproduce_failure` satırı bulunur. Aynı örneği yerelde `HYPOTHESIS_PROFILE=ci` ile tekrarlayabilirsiniz. `veritabani_dogrulama.py` hatasında logda `[HATA]` satırları görünür.
- **pip-audit:** Logda paket, sürüm, açık kimliği ve düzeltilmiş sürüm yazar. Kod değişmese de yeni bir açık yayımlanınca kırmızı dönebilir. Çözüm: sürümü yükseltmek, ardından önce/sonra karşılaştırması.
- **Kurulum ya da ağ hatası:** "Re-run failed jobs" ile yeniden çalıştırın.

## Bilinen sınırlamalar

- **S&P 500 ve BIST 100 serileri fiyat endeksidir, temettüler dahil değildir.** Bu nedenle AL_TUT getirisi olduğundan düşük, piyasa dışında geçen süre ise olduğundan avantajlı görünür.
- **Portföy kasası kısa süreli negatife düşebilir.** Bir varlığın alımı başka bir varlığın satışından önceki güne denk gelirse kasa geçici olarak negatif olur. Örneğin 1 Ocak'ta mevduat alınırken altın ve S&P 500 ancak 2 Ocak'ta satılabilir. Ölçülen en düşük değerler tek gün için P5'te %8, P8'de %7,7, P7'de %5,3'tür; P2-P4'te en fazla %1,8'dir. P10'da en düşük değer %8,0'dır ve BIST tatilleri yüzünden birkaç gün sürebilir (yıllık dengelemede 20 yılda toplam 8 gün %1'in altında). Dengeleme bacakları farklı günlerin kuruyla çevrildiğinde de küçük bir artık kalır (P5'te en fazla %0,4), bir sonraki dengelemede sıfırlanır.
- **Mevduat vadesi bozulmaz varsayılır.** Dengeleme, ay başındaki vadeye birkaç gün kala veya vade içinde yapılabilir ve tahakkuk etmiş faiz korunmuş sayılır. Gerçekte vade bozulursa faiz kaybedilir.
- **KKM ve benzeri ürünler modellenmemiştir.** Aralık 2021 sonrasında yaygınlaşan kur korumalı mevduat yerine standart TL mevduat faizi kullanılır.
