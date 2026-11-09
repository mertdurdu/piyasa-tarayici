# Piyasa Tarayıcı

Kişisel orta-uzun vadeli yatırım kararları için farklı varlıkların (döviz, metal, endeks, kripto) günlük verisini toplayan proje. İleride tüm varlıklar TL bazında trend, momentum ve volatilite açısından analiz edilecek ve kurala dayalı al/sat sinyalleri test edilecek.

**Şu anki aşama (Faz 3b):** Veri çekme, veri kalitesi kontrolü, TL dönüşümü, göstergeler, sabit kurallı backtest ve sabit ağırlıklı portföy backtest'i hazır. Ham fiyatlar `data/`, TL serileri `data/tl/`, göstergeler `data/gostergeler/`, backtest sonuçları `data/backtest/`, portföy sonuçları `data/portfoy/` klasöründe.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `config.py` | Sembol ve TL varlık listeleri, kapanış saatleri, dosya yolları |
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
| `portfoy_backtest.py` | Sabit ağırlıklı portföyleri çalıştırır; sonuçları `data/portfoy/` klasörüne kaydeder |
| `portfoy_ozet.py` | Ana portföy tablosunu ve yıl yıl getirileri yazdırır |
| `portfoy_grafik.py` | Portföy büyüme ve düşüş grafiklerini `grafikler/portfoy/` klasörüne kaydeder |
| `portfoy_dogrulama.py` | Dengeleme işlemlerini elle hesaplayıp motorla karşılaştırır, geleceğe bakma testi yapar |

## Kurulum

Sanal ortam oluşturup etkinleştirin ve paketleri kurun (Windows PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Çalıştırma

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
python portfoy_backtest.py
python portfoy_ozet.py
python portfoy_grafik.py
python portfoy_dogrulama.py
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

Her portföy üç dengelemeyle (yok, yıllık, çeyreklik) ve filtreli/filtresiz çalıştırılır. Tüm kombinasyonlar `data/portfoy/sonuclar.csv`, yıl yıl getiriler `data/portfoy/yillik_getiriler.csv` dosyasındadır.

### Kurallar

- **Kovalar:** Dolar dışındaki her varlık kendi kovasında tutulur. Kova ya varlıkta ya dolardadır. Dolar payı ve aktarımların nakit akışı kasada durur.
- **Trend filtresi:** Her varlığın kovası, Faz 3'teki TREND kuralına göre (USD sinyali, aylık kontrol, ertesi gün işlem, kur gecikmesi istisnası) trend altındayken dolara geçer, trende dönünce geri alınır. Filtre tüm varlıklara aynı uygulanır. Filtre dışı hâlde kova hep varlıktadır.
- **Değerleme:** Portföy her gün her varlığın son bilinen TL değeriyle hesaplanır. Takvim tüm varlıkların birleşimidir; Bitcoin takvimi yalnızca P5'te kullanılır, bu yüzden P5 7 gün, diğerleri hafta içi takvimindedir (yıllık gözlem 365 ve 261).
- **Dengeleme:** Karar, yılın veya çeyreğin son portföy gününün değerleriyle alınır. Hedef tutar `ağırlık × (toplam değer − tahmini maliyet)` olur, böylece işlem maliyeti de karşılanır. Her varlığın emri, kararın ardından kendi bir sonraki işlem gününde (ve karar gününün kuru oluştuktan sonra) kapanıştan uygulanır. Kovası dolardaki varlıkta aktarım dolar olarak yapılır, maliyet oluşmaz.
- **Aynı gün filtre ve dengeleme:** Önce filtre çıkışı, sonra aktarım, en son filtre girişi yapılır; aynı varlık o gün bir işlem sayılır.
- **Başlangıç ve maliyet:** Para dolarda başlar, her kova ilk işlem gününde varlığa geçer ve giriş maliyeti öder. Maliyetler Faz 3 oranlarıdır, dolar kovasında maliyet yoktur. Dönem sonunda satış yapılmış sayılmaz.
- **Dönemler:** Tam dönem 2006-01-03'te başlar. P5 için Bitcoin dönemi 2015-09-17'de başlar; karşılaştırma için tüm portföyler bu tarihten ayrıca çalıştırılır (`calisma` sütunu "btc"). Alt dönemler kesintisiz çalışmanın dilimleridir.

`portfoy_dogrulama.py`, ilk dengelemeleri ham verilerden elle hesaplar, dengelemesiz portföyleri Faz 3 kova eğrilerinin ağırlıklı toplamıyla karşılaştırır ve geleceğe bakma testleri yapar.

## Bilinen sınırlamalar

- **S&P 500 ve BIST 100 serileri fiyat endeksidir, temettüler dahil değildir.** Bu nedenle AL_TUT getirisi olduğundan düşük, piyasa dışında geçen süre ise olduğundan avantajlı görünür.
- **Portföy kasası kısa süreli negatife düşebilir.** Bir varlığın alımı başka bir varlığın satışından önceki güne denk gelirse kasa geçici olarak negatif olur; ölçülen en düşük değer P5'te tek gün için portföyün %8'idir, P5 dışında %1,8'dir. Dengeleme bacakları farklı günlerin kuruyla çevrildiğinde de küçük bir artık kalır (P5'te en fazla %0,4), bir sonraki dengelemede sıfırlanır.
