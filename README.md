# Piyasa Tarayıcı

Kişisel orta-uzun vadeli yatırım kararları için farklı varlıkların (döviz, metal, endeks, kripto) günlük verisini toplayan proje. İleride tüm varlıklar TL bazında trend, momentum ve volatilite açısından analiz edilecek ve kurala dayalı al/sat sinyalleri test edilecek.

**Şu anki aşama (Faz 1):** Sadece veri çekme ve veri kalitesi kontrolü. TL dönüşümü henüz yapılmıyor, fiyatlar ham haliyle kendi para birimlerinde saklanıyor.

## Dosyalar

| Dosya | Görevi |
|---|---|
| `config.py` | Sembol listesi ve CSV dosya yolları |
| `veri_cek.py` | Yahoo Finance'ten günlük veriyi indirip `data/` klasörüne kaydeder |
| `veri_kontrol.py` | CSV'leri okuyup veri kalitesi tablosunu yazdırır |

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

Bu kuralın sonucu olarak, kurun `t+1` satırı henüz oluşmadığı için en son gün TL'ye çevrilemez.

### Diğer notlar

- **Son satır yarım gün olabilir:** Script piyasa kapanmadan çalışırsa son satır kesinleşmemiş olur (döviz serilerindeki Pazar tarihli satır da böyledir). `veri_kontrol.py` bu durumda uyarı verir; analizde bu satır kullanılmamalıdır.
- **Hacim verisine güvenilmemeli:** Döviz serilerinde hacim her gün 0. XU100 hacmi 2020-07-27'de yaklaşık 116 kat düşüyor, yani birimi değişmiş. SI=F'te yakın tarihlerde bile 4 ve 56 gibi anlamsız değerler var.
- **Altın ve gümüş vadeli seridir:** `GC=F` ve `SI=F` spot fiyat değil, vadeli işlem kontratlarından oluşan serilerdir.
- **TL analizi 2005'ten başlar:** USDTRY verisi 2005-01-03'te başladığı için USD fiyatlı varlıkların TL karşılığı bu tarihten önce hesaplanamaz.
