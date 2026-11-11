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
| `config_yerel.py` | Kişisel maliyet oranları, isteğe bağlı veritabanı yolu |
| `veritabani/` | İşlem veritabanı (`portfoy.db`) ve SQLite yan dosyaları |
| `yedekler/` | Şifreli veritabanı yedekleri (3b'de eklenecek) |

## Önemli dosyalar

- `calistir.py`: Tüm adımları sırayla çalıştırır, veri tazeliğini kontrol eder.
- `config.py`: Semboller, portföyler, maliyet ve vergi varsayımları, dosya yolları. `config_yerel.py` varsa kişisel oranları oradan okur.
- `veri_cek.py` (Yahoo), `evds_cek.py` (EVDS): İndirme adımları.
- `tl_donusum.py`, `gostergeler.py`, `backtest.py`, `tl_mevduat.py`, `portfoy_backtest.py`, `arac_maliyet.py`: Hesap motorları.
- İşlem veritabanı: `veritabani.py` (bağlantı, şema, göç, sayı dönüşümleri), `portfoy_kayit.py` (doğrulamalı yazma; dashboard da bunu kullanacak), `islem_ekle.py` (komut satırından kayıt), `portfoy_durum.py` (durum raporu, dosya yazmaz).
- `*_ozet.py`, `*_grafik.py`: Rapor tabloları ve grafikler.
- Doğrulama betikleri: `gosterge_dogrulama.py`, `backtest_dogrulama.py`, `portfoy_dogrulama.py`, `mevduat_dogrulama.py`, `arac_dogrulama.py`, `veritabani_dogrulama.py`. Sonuçları bağımsız yöntemle yeniden hesaplar ve geleceğe bakma testi yaparlar. Dosya yazmazlar. `veritabani_dogrulama.py` yalnızca geçici klasörde, uydurma sayılarla çalışır.

## Adım sırası

1. Sağlamlaştırma: bitti.
2. Araç seçimi: bitti.
3. İşlem veritabanı ve yedek: 3a (veritabanı, kayıt, durum raporu) uygulandı, kullanıcı incelemesinde. 3b (şifreli yedek) ve fiyat dosyası yükleyici ayrı onay bekliyor. Plan: `raporlar/faz5_veritabani_plan.md`.
4. Dashboard.

Her yeni iş için önce plan yazılır ve kullanıcıya sunulur. Onay olmadan kod yazılmaz.

## Çalıştırma

- Komut: `python calistir.py --indirmeden` (sanal ortam etkin değilse `.venv\Scripts\python.exe calistir.py --indirmeden`).
- Yahoo'ya istek atılmaz, `veri_cek.py` çalıştırılmaz. Bu yüzden `calistir.py` `--indirmeden` olmadan çalıştırılmaz.
- Doğrulama betikleri tek tek de çalıştırılabilir.

## Güvenlik

- `.env`'deki anahtar asla yazdırılmaz, loglanmaz, commit edilmez. Hata mesajlarında maskelenir.
- `data/`, `grafikler/`, `raporlar/`, `config_yerel.py`, `.env`, veritabanı dosyaları ve yedekler git dışında kalır. Yeni bir veritabanı ya da yedek yolu eklenirse `.gitignore` aynı değişiklikte güncellenir.
- Kişisel finansal veri (tutar, işlem, hesap bilgisi) ve kişisel oranlar README'ye veya commit'e girmez. Testlerde yalnızca uydurma sayılar kullanılır. Gerçek veritabanını kullanıcı oluşturur ve açılış bakiyelerini kendisi girer.
- Her commit öncesi `git status` ve `git diff --staged` kontrol edilir.
- SQL sorguları parametreli yazılır. Değerler sorguya f-string, `%`, `+` ya da `.format` ile eklenmez.
- Dashboard yalnızca `127.0.0.1` üzerinde çalışır. `0.0.0.0` ya da dış arayüz kullanılmaz.

## Web istekleri

- Bir siteye otomatik istek atmadan önce robots.txt ve kullanım şartları kontrol edilir. Yasaksa ya da okunamıyorsa istek atılmaz, kullanıcıya sorulur.
- TEFAS'ın `/api/` yolu yasaktır.

## Bağımlılıklar

- Yeni paket `requirements.txt`'e sabit sürümle (`paket==x.y.z`) eklenir.
- Gerekçesi planda ve commit mesajında yazılır.
- `pip-audit` çalıştırılır, sonucu rapora eklenir.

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
