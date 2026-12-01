# CLAUDE.md

Bu dosya, Claude Code'un bu repoda uyduğu kalıcı çalışma kurallarıdır. Ayrıntılı proje belgesi README.md'dedir.

## Proje özeti

Piyasa Tarayıcı; döviz, metal, endeks, kripto ve TL mevduatın günlük verisini toplayan kişisel bir analiz projesidir. Bu verilerden TL bazında göstergeler, sabit kurallı backtest'ler ve sabit ağırlıklı portföy testleri üretir. Veriler Yahoo Finance ve TCMB EVDS'den gelir. Sonuçlar nominal ve TÜFE'den arındırılmış (reel) olarak hesaplanır. Seçilen portföy ayrıca gerçek araç maliyetleri ve vergilerle test edilmiştir.

## Klasör yapısı

Tüm Python betikleri kök dizindedir (paket yapısı yok). Aşağıdakilerin hepsi git dışındadır:

| Yol | İçerik |
|---|---|
| `data/` | Ham Yahoo fiyatları |
| `data/evds/` | TCMB serileri (TÜFE, mevduat faizi, BIST 100 getiri endeksi) |
| `data/tl/` | TL bazında seriler ve mevduat endeksi |
| `data/gostergeler/`, `data/backtest/`, `data/portfoy/`, `data/araclar/`, `data/fonlar/` | Hesap sonuçları |
| `grafikler/` | Üretilen grafikler |
| `raporlar/` | Faz raporları (yerel) |
| `.env` | EVDS API anahtarı |
| `config_yerel.py` | Kişisel maliyet oranları, isteğe bağlı veritabanı yolu ve yedek klasörleri |
| `veritabani/` | İşlem veritabanı (`portfoy.db`) ve SQLite yan dosyaları |
| `yedekler/` | Şifreli yedekler (`*.ptyedek`); yalnızca OneDrive yoksa kullanılan yedek klasörü |
| `.hypothesis/`, `.pytest_cache/`, `.ruff_cache/` | Test ve lint araçlarının önbellekleri |
| `arayuz/node_modules/`, `arayuz/dist/`, `arayuz/test-results/`, `arayuz/playwright-report/` | npm paketleri, arayüz derlemesi, Playwright çıktıları |
| `design-references/` | Üçüncü taraf tasarım referansı ekran görüntüleri (commit edilmez) |
| `arayuz/public/yerel-logolar/` | Kişisel kurum/varlık simgeleri (`<kurum_kodu>` ya da `<varlik_kodu>` + `.svg`/`.png`; marka logoları commit edilmez, derlemeye kopyalanmaz) |
| `.playwright-mcp/` | Playwright MCP oturum çıktıları (sayfa anlık görüntüleri, konsol kayıtları) |

## Önemli dosyalar

- `calistir.py`: Tüm adımları sırayla çalıştırır, veri tazeliğini kontrol eder.
- `config.py`: Semboller, portföyler, maliyet ve vergi varsayımları, dosya yolları. `config_yerel.py` varsa kişisel oranları oradan okur.
- `veri_cek.py` (Yahoo), `evds_cek.py` (EVDS): İndirme adımları.
- `tl_donusum.py`, `gostergeler.py`, `backtest.py`, `tl_mevduat.py`, `portfoy_backtest.py`, `arac_maliyet.py`: Hesap motorları.
- İşlem veritabanı: `veritabani.py` (bağlantı, şema sürüm 3 ve göçleri `GOCLER`, `kur` öncesi şema uyumluluk denetimi (tablo ve tetikleyici adları), fiyat kaynağı önceliği `FIYAT_KAYNAKLARI`, sayı dönüşümleri; kurulumda kovalar, ayaklar ve `config.PORTFOYLER["P10"]`'dan 2026-01-01 başlangıçlı P10 stratejisi), `portfoy_kayit.py` (doğrulamalı yazma, ayak ve strateji kayıtları, piyasa kodları, toplu fiyat yükleme `fiyatlari_yukle`; dashboard yazmaz, `demo_veri.py` uydurma veriyi bununla yazar), `islem_ekle.py` (komut satırından kayıt, strateji ekleme/listeleme/silme, `piyasa-kodu`), `portfoy_durum.py` (durum raporu, değerleme tarihinde geçerli stratejiyle ağırlıklar, `--yeni-para` su doldurma hesabı ve son yedek uyarısı, dosya yazmaz). Strateji hedefleri veritabanındadır; `config.PORTFOYLER` yalnızca backtest tanımıdır.
- Şifreli yedek: `yedek_ortak.py` (anlık görüntü, AES-256-GCM, scrypt, güvenli dosya yazma), `yedek_al.py`, `yedek_geri_yukle.py` (`--kontrol`, `--hedef` ya da onaylı canlı geri yükleme). Yedek klasörleri `config.py`'deki `YEDEK_KLASORLERI`; varsayılan OneDrive içinde `PiyasaTarayiciYedek/`.
- `*_ozet.py`, `*_grafik.py`: Rapor tabloları ve grafikler.
- Dashboard: `baslat.py` (yalnızca `127.0.0.1:8765`; `--demo`, `--senaryo`, `--tamponsuz`, `--tarayicisiz`, `--gelistirme`; `--logo-listesi` veritabanını salt okuma açıp yerel logo dosya adlarını yazar, sunucu açmaz; port doluysa durur; eski demo klasörlerini temizler; kısayol `dashboard.cmd`), `dashboard_api.py` (FastAPI, yalnızca GET: `saglik`, `genel-bakis`, `aylik-seri`, `varliklar`, `kurallar`, `logolar`; `/yerel-logolar/<ad>` yalnızca `/api/logolar`'ın listelediği dosyaları sunar, SVG `sandbox` CSP'siyle, demoda kapalı; salt okuma bağlantısı `yedek_ortak.okuma_baglantisi`, istek başına; Host denetimi, CSP, `/docs` kapalı; ana mesaj `ana_mesaj_uret`; ekran kova sırası `EKRAN_KOVA_SIRASI` (Strateji, Acil, Dağıtılmamış, Plan dışı), komut satırı raporunun sırası `portfoy_durum.KOVA_SIRASI` ayrıdır ve değişmez), `tufe.py` (tek reel kural: dönem eşleme + yayın kapısı; düzyazı tarihinin tek yardımcısı `uzun_tarih`, `duz_tarih`, `tarih_ekli`: düzyazıda uzun tarih ve Türkçe ek, tablo ve listelerde sayısal tarih; "geçici" = TÜFE'si yayımlanmamış, reel değer yok (NaN), son yayımlanan TÜFE kullanılmaz; `son_yayimlanan_ay_sonu` reel dönemin bitişi; `reel_kesit` backtest yardımcısı: kuralı değiştirmez, geçerli öneki keser, TÜFE'den önceki ya da ay boşluğundaki günde `TufeHatasi`; dashboard ve backtest'ler (`portfoy_backtest`, `portfoy_ozet`, `arac_maliyet`, `analiz_saglamlik`) kullanır, backtest'te hesap tarihi koşunun takvim bitişi `portfoy_backtest.hesap_tarihi` (bugüne bağlı değil), nominal tam dönem ve reel kısaltılmış dönem (`reel_son_gun`); vergi endekslemesi `arac_maliyet.tufe_ay` ayrı kuraldır, bağlı değildir), `demo_veri.py` (sabit tohumlu uydurma veritabanı ve TÜFE, yalnızca boş klasöre; senaryolar `varsayilan` ve `kisa` (ilk gerçek açılışın durumu, `--senaryo kisa`), `--tamponsuz`), `openapi_yaz.py` (`arayuz/openapi.json`), `arayuz/` (React + Vite + TypeScript strict + Tailwind; token'lar `arayuz/src/index.css` (varlık renkleri, amber: odak halkası, seçili göstergenin ince çizgisi ve ana mesajda tek metin vurgusu; yüzey/dolgu yok, Dağılım için `--color-kova-acil` ve `--color-kova-nakit`), tr-TR biçim ve sayı hassasiyeti `arayuz/src/bicim.ts`, tipler `npm run tip` ile `src/api/sema.d.ts`, ikonlar lucide-react; `arayuz/csp.json` CSP'nin tek satır içi stil istisnası olan NumberFlow gölge DOM stilinin SHA-256 özeti: NumberFlow sürümü değişirse `src/csp.test.tsx` düşer ve özet yeniden hesaplanıp yazılır, `unsafe-inline` eklenmez). Sabitler `config.py`: `DASHBOARD_HOST`, `DASHBOARD_PORT`, `DASHBOARD_FIYAT_ESKI_GUN` (35), `ACILIS_YAKLASIK_FIYAT_GUN` (7; açılış günü fiyatı yoksa açılış değeri sonraki en fazla 7 günün ilk fiyatıyla, "yaklaşık" etiketli; yalnızca açılış değeri, günlük değerleme geleceğe bakmaz), `DENGELEME_AY_GUN`, `GOZDEN_GECIRME_REEL_DUSUS_YUZDE`, isteğe bağlı `NAKIT_TAMPONU_TL` (`config_yerel.py`'den).
- Testler ve CI: `tests/` (pytest; `conftest.py` yolları ve OneDrive değişkenlerini geçici klasöre yönlendirir, gerçek dosyaların değişmediğini denetler; Hypothesis profilleri `yerel`, `ci`, `derin`), `pyproject.toml` (ruff ve pytest ayarı), `.github/workflows/ci.yml` (gitleaks, ruff, pytest Linux ve Windows, pip-audit, arayüz: npm audit/tip/vitest/derleme, uçtan uca: Playwright yalnızca demo ve ubuntu), `.github/dependabot.yml` (pip, npm, github-actions; haftalık, 14 gün bekleme), `denetci_kontrol.py` (denetçinin değer yazdırmayan sızıntı kontrolleri: `anahtar`, `yerel-oran`).
- Fiyat yükleme: `fiyat_yukle.py` (komut satırı, `tefas` alt komutu, önce kuru denetim ve onay), `tefas_dosya.py` (elle indirilen TEFAS CSV'sinin katı ayrıştırıcısı; veritabanına ve ağa dokunmaz), `ag_engeli.py` (testlerde ve `veritabani_dogrulama.py`'de yerel olmayan ağ bağlantısını engeller). Yükleyici yalnızca `piyasa_kodlari` tablosunda eşlenmiş varlıkları alır; aynı değeri atlar, farklı değerde hiçbir şey yazmaz. Uydurma test dosyası `tests/veri/tefas_uydurma.csv` (`.gitattributes` ile baytları korunur).
  `fiyat_yukle.py tefas` çıkış kodları: 0 temiz, 1 hata, 3 uyarı var, 4 zaten güncel.
- Aylık rutin: `aylik.py` (sihirbaz; modlar `ay-sonu`, `on-bes`, `fiyat`, `--prova`; veritabanına
  kendisi yazmaz, yazmaları `islem_ekle.py`, `fiyat_yukle.py`, `yedek_al.py` onayla yapar; okuma
  `yedek_ortak.okuma_baglantisi`; ağ yok; isteğe bağlı `INDIRILENLER_KLASORU`), `aylik.cmd`
  (`.venv` Python'u, argümanlar aynen, sonda bekler). Testler alt süreci taklit eder.
- Doğrulama betikleri: `gosterge_dogrulama.py`, `backtest_dogrulama.py`, `portfoy_dogrulama.py`, `mevduat_dogrulama.py`, `arac_dogrulama.py`, `veritabani_dogrulama.py`. Sonuçları bağımsız yöntemle yeniden hesaplar ve geleceğe bakma testi yaparlar. Dosya yazmazlar. `veritabani_dogrulama.py` yalnızca geçici klasörde, uydurma sayılarla ve rastgele üretilen parolayla çalışır.

## Adım sırası

1. Sağlamlaştırma: bitti.
2. Araç seçimi: bitti.
3. İşlem veritabanı ve yedek: 3a (veritabanı, kayıt, durum raporu) bitti (commit 580fef1). 3b (şifreli yedek) bitti (commit d45bf42). Fiyat yükleyici: aşağıda 3d. Plan: `raporlar/faz5_veritabani_plan.md`.
   - 3c strateji genelleştirme: bitti (commit 2d8adf7). Plan: `raporlar/faz5c_strateji_plan.md`.
   - CI aşaması: Parça 1 (ruff, pytest ve Hypothesis, `denetci_kontrol.py`, GitHub Actions, gitleaks) bitti (commit 45ebb82). Parça 2 (şema göçü 2: INSERT OR REPLACE kapatma, işlem bacağı olan hesabın varlık ve kurumunun değişmemesi, ASCII dışı rakam düzeltmesi, `kur` ve `sema_uyumlu_mu` düzeltmeleri) uygulandı; gerçek veritabanında göçü kullanıcı README "Şema güncellemesi" adımlarıyla kendisi çalıştırır. CI aşaması bitti (merge 5777367). Plan: `raporlar/ci_plan.md`.
   - 3d fiyat yükleyici: Parça 1 (şema göçü 3: `fiyatlar`'a `binance` kaynağı ve `piyasa_kodlari` tablosu, fiyat önceliği, `piyasa-kodu`, TEFAS dosya yükleyici, ağ engeli) bitti (merge 491872e); göç 3 gerçek veritabanında kullanıcı tarafından uygulandı ve doğrulandı (2026-11-19). Parça 2 (Binance yükleyici, `durum` komutu) ertelendi: kripto payı küçük, kripto fiyatı elle girilir. Sonraki işler: README "Sürüm 3" adımlarına kopyada göç provası, önce/sonra hash listesini denetçinin okuyabileceği yere bırakmak, EVDS kontrol serisi. Plan: `raporlar/fiyat_yukleyici_plan.md`.
   - Analiz sağlamlaştırma: bitti (20.11.2026). Tek seferlik betik `analiz_saglamlik.py` (BIST getiri endeksi + reel düşüş a/b/c); rapor `raporlar/analiz_saglamlik.md` git dışı. Walk-forward denetçi tarafında yapıldı. Özetlerde düşüşün ana rakamı ay sonu, günlük değer kur sıçraması notuyla yanında. Reel CAGR ile reel düşüşün farklı TÜFE kuralı Dashboard Parça 0'da tek kurala (`tufe.reel_kesit`) bağlandı; analizde (a)/(b) yalnızca yerel yöntem karşılaştırması, B4'e (d) eklendi.
   - Altyapı temizliği: yerel gitleaks 8.30.1 ve pre-commit kancası, `vade-ac` ileri tarihli başlangıç (en fazla 7 gün, `portfoy_kayit.VADE_EN_FAZLA_ILERI_GUN`; `kar-payi` listesi başlamamış vadeyi göstermez), `portfoy_backtest.py` varlık kodlarının sıralı işlenmesi, README'ye yedeğin makine dışı kopyası ve prova bölümü: bitti (PR #5, 21.11.2026). Plan: `raporlar/altyapi_plan.md`.
   - Aylık sihirbaz (`aylik.py`, `aylik.cmd`; D1 binlik iletisi, D2 fiyat oranı uyarısı, D3
     `fiyat_yukle` çıkış kodları): bitti (PR #17, merge 213fe96).
     Plan: `raporlar/aylik_plan.md`.
4. Dashboard. Plan: `raporlar/dashboard_plan.md` (K1–K9 kararları ve D1–D4 düzeltmeleriyle).
   - Parça 1 (salt-okuma API, `tufe.py`, demo verisi, `baslat.py`, güvenlik testleri, arayüz iskeleti, CI ve Dependabot, Python kilit dosyası): bitti (PR #6).
   - Parça 2a (Genel Bakış ve Varlıklar ekranları, demo veriyle; tasarım turu 2 kararları plan §12): bitti (PR #11, merge 0da2a8d). Bu parçada `tufe.py`'nin yayımlanmamış ay kuralı değişti; plan §4 B sütunu 5,68 / −27,67 / −32,14.
   - Tasarım turu 3 (başlık yazı tipi Fraunces, imza dağılım çubuğu, geniş ekran, sıfır bakiyeli hesap gizleme): bitti (PR #14, merge cf3bae8).
   - Parça 2b: bitti (PR #15, merge a831ebb).
   - Tasarım turu 4: bitti (PR #16, merge e07541b). Sıra: Parça 0 → Performans → Dengeleme → (v1 sonrası) Analiz, İşlemler.
   - Parça 0: ekran düzeltmeleri (grafik uç etiketleri, soluk kontrast, plan dışı yüzde, komutsuz uyarı) ve tek TÜFE kuralı (backtest, özet, araç, analiz ve doğrulama `tufe.reel_kesit`'e bağlı; H = koşunun takvim bitişi; nominal tam, reel kısaltılmış dönem; düşüşün ana rakamı ay sonu). `dashboard-parca0` dalında, merge bekliyor. Plan: `raporlar/parca0_plan.md`. Ayrı işler: vergi endekslemesinin mevzuat doğrulaması (TÜFE/Yİ-ÜFE, alış ayı, ayın 1-4'ündeki satış), kısmi yılın en kötü yıl seçimine girmesi, aynı adlı hesaplarda ada eklenen hesap kodu (`dashboard_api.py`, plan R10).
   - E2E takvim düzeltmesi: Playwright demo gününü `PIYASA_DEMO_BUGUN` ile sabitler (`baslat.py` yalnızca `--demo` ile okur, gerçek veriyle yok sayar); `e2e-takvim` dalında.
   - Yeni ekranlar `arayuz/TASARIM.md`'ye uyar.

Her yeni iş için önce plan yazılır ve kullanıcıya sunulur. Onay olmadan kod yazılmaz.

## Çalıştırma

- Komut: `python calistir.py --indirmeden` (sanal ortam etkin değilse `.venv\Scripts\python.exe calistir.py --indirmeden`).
- Yahoo'ya istek atılmaz, `veri_cek.py` çalıştırılmaz. Bu yüzden `calistir.py` `--indirmeden` olmadan çalıştırılmaz.
- Doğrulama betikleri tek tek de çalıştırılabilir.
- Fiyat yükleme: `python fiyat_yukle.py tefas data\fonlar\tefas_2026_11.csv --kuru`, sonra `--kuru` olmadan (onaylı). Eşleme: `python islem_ekle.py piyasa-kodu`. Bunlar kişisel veriyle çalışır; Claude gerçek veritabanında çalıştırmaz.
- Aylık rutin: `aylik.cmd` ya da `python aylik.py [on-bes|fiyat]`. Claude yalnızca `--prova`
  çalıştırır (hiçbir şey okumaz ya da yazmaz); gerçek veritabanıyla sihirbazı çalıştırmaz.
- Dashboard: `python baslat.py --demo` (uydurma veri). Claude gerçek veriyle `baslat.py` çalıştırmaz ve gerçek veriyle Playwright MCP kullanmaz. Arayüz: `cd arayuz; npm ci; npm run build`; testler `npx vitest run`, `npx playwright test` ve kısa senaryo için `npx playwright test -c playwright.kisa.config.ts` (yerelde `PYTHON` yorumlayıcı yolu, isteğe bağlı `PW_KANAL=msedge`).
- Lint ve testler: `ruff check .` ve `pytest`. CI'daki örneklerin aynısı için `$env:HYPOTHESIS_PROFILE="ci"; pytest`. pytest `calistir.py`'nin adımı değildir.

## Güvenlik

- `.env`'deki anahtar asla yazdırılmaz, loglanmaz, commit edilmez. Hata mesajlarında maskelenir.
- `data/`, `grafikler/`, `raporlar/`, `config_yerel.py`, `.env`, veritabanı dosyaları ve yedekler git dışında kalır. Yeni bir veritabanı ya da yedek yolu eklenirse `.gitignore` aynı değişiklikte güncellenir. Elle indirilen fiyat dosyaları için `*.csv` ve `*.xlsx` de git dışındadır (`tests/veri/*.csv` hariç; orada yalnızca uydurma dosyalar durur).
- Kişisel finansal veri (tutar, işlem, hesap bilgisi) ve kişisel oranlar README'ye veya commit'e girmez. Testlerde yalnızca uydurma sayılar kullanılır. Gerçek veritabanını kullanıcı oluşturur ve açılış bakiyelerini kendisi girer.
- Her commit öncesi `git status` ve `git diff --staged` kontrol edilir.
- SQL sorguları parametreli yazılır. Değerler sorguya f-string, `%`, `+` ya da `.format` ile eklenmez.
- Dashboard yalnızca `127.0.0.1` üzerinde çalışır. `0.0.0.0` ya da dış arayüz kullanılmaz.
- Yedek parolası yalnızca `getpass` ile alınır. Dosyaya, loga, ekrana, ortam değişkenine ya da komut satırı argümanına yazılmaz. Şifresiz veritabanı görüntüsü diske geçici dosya olarak da yazılmaz.
- Canlı veritabanı OneDrive'a konmaz. OneDrive'a yalnızca `.ptyedek` dosyaları gider.
- Testler gerçek veritabanına ve gerçek yedek klasörlerine dokunmaz.
- `.claude/settings.json` izin kuralları Claude'un şu dosyaları okumasını ve yazmasını engeller: çalışma klasörü içinde `.env` ve `.env.*`, `config_yerel.py`, `veritabani/`, `yedekler/` ve `*.db*`; diskin tamamında yalnızca `*.ptyedek` ve `portfoy.db*`. Ayrıca `git push --force`, `git reset --hard` ve `git clean` komutlarını engeller. Bu bir kaza önleyicidir, güvenlik sınırı değildir; buradaki kurallar aynen geçerlidir.
- Denetçinin sızıntı ve kişisel oran kontrolleri (`denetci_kontrol.py`) `.env`'yi ve `config_yerel.py`'yi Bash'te Python ile (`dotenv_values`, `runpy`) okur ve değer yazdırmaz. Bu komutları engelleyen kural eklenmez. "Geçti" yalnızca çıkış kodu 0 ve son satır `SONUÇ: GEÇTİ` ise verilir.
- CI'da secret kullanılmaz, iş akışı yalnızca `contents: read` yetkisiyle çalışır. Üçüncü taraf action'lar tam commit SHA'sıyla sabitlenir. CI loglarına kişisel veri, gerçek tutar, yol ya da anahtar yazılmaz; gitleaks CI'da `-v` olmadan çalışır. CI'da `data/`, `veritabani/`, `yedekler/`, `.env` ve `config_yerel.py` yoktur ve oluşturulmaz.
- gitleaks ikili dosyası repo dışında tutulur, SHA-256'sı resmî `checksums.txt` ile doğrulanır. `gitleaks dir` kullanılmaz. Her commit öncesi `gitleaks git --pre-commit --staged --redact` çalıştırılır. Yerelde gitleaks 8.30.1 repo dışında kurulu ve kullanıcı PATH'inde. Yerel `.git/hooks/pre-commit` kancası (commit edilmez) bu taramayı her commit'te çalıştırır; gitleaks bulunamazsa commit'i durdurur. `--no-verify` kullanıcı açıkça istemedikçe kullanılmaz.

## Web istekleri

- Bir siteye otomatik istek atmadan önce robots.txt ve kullanım şartları kontrol edilir. Yasaksa ya da okunamıyorsa istek atılmaz, kullanıcıya sorulur.
- TEFAS'ın `/api/` yolu yasaktır. TEFAS'a otomatik istek atılmaz; fon dosyası kullanıcı tarafından elle indirilir ve kod yalnızca yerel dosyayı okur. Kuveyt Türk'e otomatik istek atılmaz; altın fiyatı elle girilir.
- Binance: yalnızca `data-api.binance.vision` (anahtarsız, herkese açık piyasa verisi; `/api/v3/klines`, `/api/v3/exchangeInfo`). `robots.txt` 404 döndürüyor (RFC 9309'a göre kısıtlama yok). Kullanıcı istek atmaya 19.11.2026'da onay verdi. API anahtarı kullanılmaz, `.env`'ye anahtar eklenmez. İsteklere yalnızca sembol ve tarih girer; User-Agent genel kalır (proje adı, kişisel bilgi yok). Binance yükleyicisi fiyat yükleyici Parça 2'dedir (ertelendi; şu an Binance'e istek atan kod yok).
- Testlerde ve CI'da ağ yoktur: `tests/conftest.py` oturum boyunca ağ engelini açar; dış servis yanıtları sahte nesnelerle verilir.

## Bağımlılıklar

- Yeni paket `requirements.txt`'e sabit sürümle (`paket==x.y.z`) eklenir. Yalnızca geliştirmede gereken araçlar (`pip-audit`, `ruff`, `pytest`, `hypothesis`, `httpx2`) `requirements-dev.txt`'e girer. Sürüm: en az 14 gün önce yayımlanmış, geri çekilmemiş en yeni kararlı sürüm.
- Dolaylılar dahil bütün Python paketleri `requirements-kilit.txt`'te; CI ve yerel kurulum bu dosyadan. Doğrudan bağımlılık değişince kilit boş bir sanal ortamda `pip install --uploaded-prior-to=<bugün−14 gün>` ve `pip freeze` ile yeniden üretilir (PyPI'nin `/pypi/*/json` yolu robots.txt'te yasak; tarih için pip'in kendi seçeneği kullanılır).
- npm paketleri `arayuz/` içinde `npm install --before=<bugün−14 gün>` ile; `arayuz/.npmrc` tam sürüm ve `ignore-scripts`. `package-lock.json` commit edilir; CI'da `npm ci` ve `npm audit --audit-level=high`.
- Gerekçesi planda ve commit mesajında yazılır.
- `pip-audit -r requirements-kilit.txt` ve `arayuz`'da `npm audit` çalıştırılır, sonuçları rapora eklenir.

## Sonuçları etkileyebilecek değişiklikler

- Mevcut sonuç dosyalarını (`data/` altındaki CSV'ler, ekran raporları) etkileyebilecek her değişiklikte önce/sonra karşılaştırması yapılır. Değişiklikten önce ilgili çıktıların kopyası repo dışına alınır, sonra fark raporlanır. İstenmeyen bir fark varsa durulur ve kullanıcıya sorulur.
- Doğrulama betiklerinin hepsi çalıştırılır, sonuçları rapora yazılır.

## Denetim

- Her kod görevinin sonunda `denetci` alt ajanı (`.claude/agents/denetci.md`) çalıştırılır. Raporunun özeti kullanıcıya verilen sonuca eklenir.

## Commit ve dil

- Commit ve push yalnızca kullanıcı onaylayınca yapılır.
- Commit mesajları ve raporlar Türkçe ve sade yazılır.

## Kapsam

- Kişisel yatırım tavsiyesi verilmez.
- Test edilmemiş sinyal ya da "fırsat" eklenmez.
