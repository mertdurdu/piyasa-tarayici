# Tasarım dili (tasarım turu 4)

Yeni ekranlar bu belgeye uyar. Token'ların tek kaynağı `src/index.css`; tekrar eden sınıf dizileri `src/bilesenler/stil.ts`.

## Yön

**Cesur editoryal (Y2 karışımı):** gazete manşeti gibi tek cümleyle başlayan, büyük serif rakamlı, kutusuz bir sayfa.
Ayrımlar boşluk ve ince çizgiyle yapılır; renk yalnızca varlığı ve kovayı tanıtır. Sayfa önce söyler ("Bu ay yapacak
bir şey yok"), sonra gösterir (rakam, şerit, çubuk), en son ayrıntı verir (liste, not).

## Üç imza öğe

1. **Manşet + toplam:** API'nin ana mesajı Fraunces ile tam genişlikte; altında toplam varlık çok büyük Fraunces
   rakam, ₺ ve kuruş küçük ve üst hizalı. Ekran okuyucu tek sayıyı (`sr-only`) okur.
2. **Dağılım şeridi:** sayfa genişliğinde 44 px şerit; önce strateji ayakları, sonra kovalar. Altında "Strateji
   portföyü | Strateji dışı" ayrımı. Varlıklar ekranında her kovanın başında 6 px'lik aynı şerit (o kovanın dilimi
   parlak, diğerleri `opacity-15`).
3. **Şelale:** dönem başı → yeni para → (açılış bakiyesi) → fiyat değişimi → bugün; ölçekli, eksen kesilmez.

## Token'lar

| Grup | Değerler |
|---|---|
| Yazı | etiket 12 · gövde 14 · bölüm başlığı 30 (dar 26, Fraunces) · Değişim rakamı 44 (Inter 600) · manşet 60 (dar 34) · uyarı manşeti 46 · toplam 104 (dar 60). Varlık değeri 36 (dar 26, Fraunces). Rakamlar `tabular-nums`. |
| Yazı tipi | Inter (gövde, etiket, liste rakamları; 400 ve 600) · Fraunces (yalnızca manşet, büyük rakamlar, bölüm başlıkları; tek kalınlık 400, `SOFT 50`). |
| Zemin | zemin `#0b0f14` · kart `#111820` · yüzey `#151d27` · ayraç `#1f2935` |
| Metin | metin `#e6e8eb` · ikincil `#9aa4af` · soluk `#7a8591` (zemin, kart ve yüzeyde ≥ 4,5:1; ikincilden parlaklık oranı ≥ 1,4). Soluk metin ayraç renginde zeminde kullanılmaz. Ölçüm: `src/renk.test.ts`. |
| Varlık | altın `#b58a2e` · S&P 500 `#7383f0` · BIST 100 `#e06a4e` · TL `#21a090` · gümüş `#b7c4d1` |
| Kova | acil lila `#b8aad2` · dağıtılmamış nakit koyu mavi `#346d9f` · plan dışı açık nötr `#dfe2e6` + çapraz tarama (`tarali-plan`). Renk tek kodlama değildir: plan dışı her yerde taralı. Ölçüm: `src/renk.test.ts`. |
| Şelale | uçlar `#c3cad2` · yeni para `#8b95a1` · fiyat `#5c6875` · eksi adım taralı ve çerçeveli (`tarali-eksi`) |
| Vurgu | amber `#f2c46d`: odak halkası, seçili göstergenin ince çizgisi ve ana mesajda tek metin vurgusu. Yüzey ya da dolgu yok. |
| Hata | `#e5484d` yalnızca hata mesajında (kayıp/kazanç için kullanılmaz) |
| Boşluk | 4 px tabanlı: 4, 8, 12, 16, 24, 32, 48, 64. Bölümler arası 64–80 px. |
| Köşe | çubuk ve dilim 1–2 px · çerçeve (yalnızca Veri durumu) `rounded-md` · hap tam yuvarlak |
| Hareket | hızlı 120 ms · orta 200 ms · yavaş 360 ms · vurgu soluklaşması 150 ms · grafik ölçü değişimi 180 ms · eğri `cubic-bezier(0.2, 0, 0, 1)` |

## Bileşen kuralları

- **Hap segment** (üst çubuk sekmeleri, Nominal | Reel): ince çerçeveli kapsül, seçili hap yüzey tonunda. Klavye: ok
  tuşları odak taşır, Enter seçer (sekme) ya da ok seçer (radiogroup).
- **Metin segment** (dönem seçici): düz metin seçenekler, seçilinin altında amber ince çizgi. Seçilemeyen seçenek
  soluk, `aria-disabled`, nedeni ipucunda (API).
- **Şerit:** genişlikler API'nin payları (`flex-grow`); yüzde dilimin içinde, sığmazsa yazılmaz. Taralı dilimde yazı
  düz renkli küçük etiket alanında (dilimin geri kalanı taralı). Tek Tab durağı; ok, Home, End.
- **Ayak çubuğu + ±5 bandı:** dolu kısım ayak renginde, hedef beyaz dikey çizgi (çubuğun üstüne ve altına taşar),
  hedefin ±5 puanı renksiz soluk bant ("görsel ölçü, kural değil"), eksik kısım çerçeveli boş, fazlası açık ton.
- **Şelale:** her adım etiket + tutar, altında çubuk. Adım bir öncekinin bittiği yerden başlar ve ona ince kesik
  çizgiyle bağlanır; ara adım en az 4 px. Birden çok adım aynı yöndeyse "toplam değişimde %X" (API).
- **Maliyet → bugün çubuğu (Varlıklar, V-C satır kuralı):** her varlık tam genişlikte bir satırdır (tablo, kart
  ızgarası, ikon+rakam kartı yok). Solda ikon + başlık (strateji kovasında ayak adı), altında fonun tam adı ve hesaplar
  ("kurum · tür"; rozet yalnızca yerel logo varsa). Ortada çubuk: ortak ölçek; dolu kısım maliyet ile değerin küçüğüne
  kadar (varlık ya da kova renginde), kâr aynı renk açık ton, zarar taralı geri adım, maliyet ince dikey çizgi; altında
  nötr fark satırı "+₺X · +%Y · maliyet ₺Z". Çubuk çizilemiyorsa yalnızca API'nin nedeni. Sağda değer (Fraunces), pay,
  miktar × fiyat, tarih · kaynak. Dar ekranda: başlık | değer, altında tam genişlikte çubuk, en altta pay ve fiyat.
- **Okuma satırı:** grafiğin üstünde seçili noktanın tarihi ve değerleri; tooltip kutusu yok. Grafik odaklanınca ok
  tuşlarıyla noktalar arasında gezilir.
- **Grafik uç etiketleri:** çizgi adları son kategorinin sağında (y son değerli noktada), hiçbir dikey çizgiyle
  kesişmez. Grafiğin içinde açıklama yazısı yok: reelde TÜFE'si bekleyen kesik çizginin anlamı grafiğin altındaki notta.
- **Bağlantılı vurgulama:** şerit dilimi ile liste satırı birbirini vurgular: diğerleri 150 ms soluklaşır, ilgili
  satırda ince sol çizgi. Fare, dokunma ve odak aynı davranır.
- **Zaman şeridi** (kısa geçmiş, grafik yokken): açılış, bugün, ilk ay sonu, yakın vadeler, dengeleme; yalnızca API
  tarihleri, uydurma metrik yok. Dar ekranda etiketler çizginin altında liste.
- **Rozet:** kurum için baş harf rozeti yalnızca logosu olmayan kurumun tek başına gösterildiği yerde; Varlıklar
  satırlarında rozet tekrar etmez.
- **İkon eşlemesi** (lucide, 16 px, çizgi 1,75): altın `Coins`, gümüş `Cuboid`, S&P 500 `Globe`, BIST 100
  `ChartCandlestick`, TL hesabı `Landmark`, nakit `Banknote`, kripto `Hexagon`, diğer fon `ChartLine`; kovalar acil
  `LifeBuoy`, nakit `Wallet`, plan dışı `Shapes`; uyarı `TriangleAlert`. İkon varlığın ya da kovanın renginde.
- **Manşet boyu:** olağan bilgi mesajı tam boy; uyarı ve hata bir kademe küçük, ikon satır başında; uzun metin her
  türde küçük kademede, hiçbir zaman kırpılmaz. Tür API'den.

## Nominal / Reel

Değiştirir: Değişim rakamı ve bağlamı, şelale, aylık grafik. Değiştirmez: toplam varlık, dağılım, ayak ağırlıkları,
Varlıklar ekranındaki tutarlar ve maliyet farkı. Reelde TÜFE'si yayımlanmamış dönem için rakam yerine neden yazar.

## Tarih biçimi

Düzyazıda uzun tarih ve Türkçe ek: manşet, Değişim bağlamı, yaklaşık dipnotu, reel nedeni ("Kasım TÜFE'si 5 Aralık'ta"),
kova notları, grafik notu. Yıl yalnızca bugünün yılından farklıysa yazılır. Tablo, liste, Veri durumu ve fiyat
tarihleri sayısal ("27.11.2026"). Python'da tek yardımcı (`tufe.uzun_tarih`, `duz_tarih`, `tarih_ekli`), arayüzde
`bicim.uzunTarih` (ek gerektiren cümleler API'den hazır gelir).

## Hareket

Her hareket bir değişimi açıklar: çubuklar ilk açılışta 0'dan büyür (oturumda bir kez), seçim değişince rakamlar
NumberFlow ile geçer, vurgu soluklaşır, sekme geçişi View Transitions ile. Yaylanma, ölçek büyütme, gölge ve shimmer
yok. `prefers-reduced-motion` açıkken hiçbir geçiş ve animasyon yok (Vitest ve Playwright denetler).

## Hesap ve metin kuralı

Bütün sayılar, yüzdeler, konumlar ve görünen cümleler API'den gelir; arayüz toplama, çıkarma ya da bölme yapmaz,
yalnızca biçimler. Görünen metinde ham kod (hesap, kurum, kova, ayak kodu) ve ayar adı (`NAKIT_TAMPONU_TL` gibi) yoktur.
Komut ipucu (betik adı, ör. python yedek_al.py) ham kod sayılmaz; içinde kova, hesap, ayak ya da kurum kodu geçen
komut ekrana yazılmaz.

## "AI işi" testi

Yeni bir ekranı göndermeden önce sor: bu sayfa bir şablon gibi mi duruyor? Aşağıdakilerden biri varsa düzelt.

- Eşit kartlardan ızgara, her kartta ikon + büyük rakam + küçük etiket.
- Degrade, cam efekti, parıltı, gölgeli yüzen kutu, mor-mavi geçişler.
- Her bölümün aynı başlık-kart-başlık-kart ritmi; vurgusuz eşit ağırlık.
- Kazanç yeşil, kayıp kırmızı; lejant kutusu; etiketsiz rakam.
- "Fırsat", "öneri", emoji ya da süsleme amaçlı ikon.

## Yasaklar

- Amber yüzey ya da dolgu; `unsafe-inline` ve CSP istisnası eklemek (`csp.json` yalnızca NumberFlow özeti).
- Yeni paket (gerekçesiz); dış adrese istek (font, ikon, görsel dahil).
- Uydurma metrik, test edilmemiş sinyal, kişisel yatırım tavsiyesi.
- Eksen kesmek; 0'dan başlamayan çubuk ölçeği (grafik değer ekseni hariç).
- Metni kırpmak (`line-clamp`); dar ekranda yatay kaydırma.
