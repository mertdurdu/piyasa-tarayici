# Piyasa Tarayıcı

Kişisel orta-uzun vadeli yatırım kararları için farklı varlıkların (döviz, metal, endeks, kripto) günlük verisini toplayan proje. İleride tüm varlıklar TL bazında trend, momentum ve volatilite açısından analiz edilecek ve kurala dayalı al/sat sinyalleri test edilecek.

**Şu anki aşama (Faz 2a):** Veri çekme, veri kalitesi kontrolü ve TL dönüşümü hazır. Ham fiyatlar `data/`, TL serileri `data/tl/` klasöründe. Trend, momentum ve volatilite göstergeleri Faz 2b'de eklenecek.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `config.py` | Sembol ve TL varlık listeleri, kapanış saatleri, dosya yolları |
| `veri_cek.py` | Yahoo Finance'ten günlük veriyi indirip `data/` klasörüne kaydeder |
| `veri_kontrol.py` | CSV'leri okuyup veri kalitesi tablosunu yazdırır |
| `tl_donusum.py` | Ham serilerden TL bazında OHLC serilerini üretip `data/tl/` klasörüne kaydeder |
| `tl_grafik.py` | Her varlığın TL kapanış grafiğini logaritmik ölçekte `grafikler/` klasörüne kaydeder |
| `tl_kontrol.py` | TL serilerinin özet tablosunu ve %20'yi aşan günlerin ham seriyle karşılaştırmasını yazdırır |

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
