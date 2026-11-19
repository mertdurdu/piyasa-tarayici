"""Şifreli yedeğin ortak parçaları: anlık görüntü, şifreleme, çözme ve güvenli dosya yazma.

yedek_al.py ve yedek_geri_yukle.py bu modülü kullanır. Parola her fonksiyona parametre
olarak verilir. Bu modül parolayı sormaz, saklamaz ve yazdırmaz. Böylece doğrulama
betiği diske parola yazmadan test edebilir.

Yedek dosyası (.ptyedek) biçimi, sürüm 1. Sayılar büyük uçlu (big-endian) yazılır:

    bayt  uzunluk  alan
    0     7        sihirli metin "PTYEDEK"
    7     1        biçim sürümü (1)
    8     1        scrypt n'in 2 tabanında logaritması (17 -> n = 131072)
    9     1        scrypt r (8)
    10    1        scrypt p (1)
    11    16       tuz (her yedekte rastgele)
    27    12       nonce (her yedekte rastgele)
    39    8        şifreli içeriğin bayt sayısı (16 baytlık GCM etiketi dahil)
    47    ...      şifreli içerik

Şifreleme AES-256-GCM'dir, anahtar paroladan scrypt ile türetilir. Başlık şifrelenmez
ama GCM'ye ek doğrulanan veri (AAD) olarak verilir. Bu yüzden başlıkta ya da şifreli
içerikte tek bir bayt değişse şifre çözme reddedilir.

Şifrelenen içerik: 4 baytlık üst bilgi uzunluğu + üst bilgi (JSON) + veritabanı baytları.
Üst bilgi; oluşturma zamanını, şema sürümünü, veritabanı baytlarının SHA-256 değerini ve
tablo satır sayılarını içerir. Tablo adları da şifreli kısımdadır, dosyada düz metin
olarak geçmez.
"""

import getpass
import hashlib
import json
import os
import re
import secrets
import sqlite3
import struct
import sys
import unicodedata
import warnings
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

import veritabani as vt

SIHIRLI = b"PTYEDEK"
BICIM_SURUMU = 1
# sihirli, sürüm, log2(n), r, p, tuz, nonce, şifreli içerik uzunluğu -> 47 bayt
BASLIK = struct.Struct(">7sBBBB16s12sQ")
TUZ_BOYU = 16
NONCE_BOYU = 12
ANAHTAR_BOYU = 32  # 256 bit
ETIKET_BOYU = 16  # GCM doğrulama etiketi

# scrypt: n = 2^17, r = 8, p = 1. Yaklaşık 128 MB bellek ister, bu bilgisayarda yarım saniye sürer.
SCRYPT_LOG_N = 17
SCRYPT_R = 8
SCRYPT_P = 1
# Okurken kabul edilen en yüksek scrypt belleği. Bozuk bir başlık bilgisayarı
# gigabaytlarca bellek ayırmaya zorlayamasın diye sınır konur.
SCRYPT_EN_COK_BELLEK = 512 * 1024 * 1024
# p kadar scrypt sırayla çalışır; bozuk bir başlık dakikalarca bekletmesin diye sınırlanır
SCRYPT_EN_COK_P = 4

PAROLA_EN_AZ = 12
UZANTI = ".ptyedek"
DOSYA_DESENI = re.compile(r"^portfoy_(\d{8}_\d{6})(?:_\d+)?\.ptyedek$")
SQLITE_BASLIGI = b"SQLite format 3\x00"
ONEDRIVE_DEGISKENLERI = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
SQLITE_YAN_DOSYALARI = ("-wal", "-shm", "-journal")
_INSERT_DESENI = re.compile(r'^INSERT INTO "((?:[^"]|"")+)" VALUES')


class YedekHatasi(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek yedek hatası. Mesajda parola geçmez."""


# ---------------------------------------------------------------------------
# Parola ve şifreleme
# ---------------------------------------------------------------------------


def parola_al(mesaj):
    """Parolayı getpass ile, ekranda göstermeden sorar.

    Gerçek bir terminal yoksa (bazı IDE konsolları gibi) getpass parolayı ekranda gösterebilir;
    bu durumda parola hiç sorulmaz.
    """
    terminal_yok = YedekHatasi("Parola yalnızca gerçek bir terminal penceresinde sorulur, çünkü burada ekranda "
                               "görünebilir. Komutu PowerShell ya da Komut İstemi penceresinde çalıştırın.")
    if sys.stdin is None or not sys.stdin.isatty():
        raise terminal_yok
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(mesaj)
        except getpass.GetPassWarning:
            raise terminal_yok from None


def parola_kontrol(parola):
    """Parolanın en az PAROLA_EN_AZ karakter olduğunu kontrol eder."""
    if len(parola) < PAROLA_EN_AZ:
        raise YedekHatasi(f"Parola en az {PAROLA_EN_AZ} karakter olmalı.")


def _anahtar(parola, tuz, log_n, r, p):
    """Paroladan scrypt ile 32 baytlık anahtar türetir.

    Parola NFC biçimine getirilir. Böylece aynı Türkçe harfin farklı klavye ya da
    terminalde farklı kodlanması yüzünden yedek açılamaz hale gelmez.
    """
    metin = unicodedata.normalize("NFC", parola).encode("utf-8")
    return Scrypt(salt=tuz, length=ANAHTAR_BOYU, n=2**log_n, r=r, p=p).derive(metin)


def sifrele(icerik, parola):
    """İçeriği şifreler, başlık + şifreli içerik baytlarını döndürür. Her çağrıda tuz ve nonce yenidir."""
    parola_kontrol(parola)
    tuz = secrets.token_bytes(TUZ_BOYU)
    nonce = secrets.token_bytes(NONCE_BOYU)
    baslik = BASLIK.pack(SIHIRLI, BICIM_SURUMU, SCRYPT_LOG_N, SCRYPT_R, SCRYPT_P, tuz, nonce,
                         len(icerik) + ETIKET_BOYU)
    anahtar = _anahtar(parola, tuz, SCRYPT_LOG_N, SCRYPT_R, SCRYPT_P)
    return baslik + AESGCM(anahtar).encrypt(nonce, icerik, baslik)


def coz(veri, parola):
    """Yedek dosyasının baytlarını çözer ve içeriği döndürür.

    Başlık, uzunluk ve GCM doğrulaması tutmazsa YedekHatasi verir. GCM, yanlış parolayı
    ve değiştirilmiş baytı birbirinden ayıramaz; ikisi için de aynı mesaj verilir.
    """
    if len(veri) < BASLIK.size:
        raise YedekHatasi("Dosya bir yedek olamayacak kadar kısa; kesik ya da bozuk.")
    sihirli, surum, log_n, r, p, tuz, nonce, uzunluk = BASLIK.unpack_from(veri)
    if sihirli != SIHIRLI:
        raise YedekHatasi("Bu dosya bir Piyasa Tarayıcı yedeği (.ptyedek) değil ya da başı bozulmuş.")
    if surum != BICIM_SURUMU:
        raise YedekHatasi(f"Yedek biçim sürümü {surum} bu kodla açılamıyor (desteklenen: {BICIM_SURUMU}). "
                          "Dosya bozuk ya da daha yeni bir sürümle alınmış.")
    if not 10 <= log_n <= 24 or r < 1 or not 1 <= p <= SCRYPT_EN_COK_P or 128 * r * 2**log_n > SCRYPT_EN_COK_BELLEK:
        raise YedekHatasi("Başlıktaki şifreleme ayarları geçersiz; dosya bozuk.")
    bulunan = len(veri) - BASLIK.size
    if bulunan < uzunluk:
        raise YedekHatasi(f"Dosya kesik: {uzunluk - bulunan} bayt eksik. Yedeğin başka bir kopyasını deneyin.")
    if bulunan > uzunluk:
        raise YedekHatasi("Dosyanın sonunda fazladan veri var; dosya bozuk.")
    if uzunluk < ETIKET_BOYU:
        raise YedekHatasi("Şifreli içerik eksik; dosya bozuk.")
    anahtar = _anahtar(parola, tuz, log_n, r, p)
    try:
        return AESGCM(anahtar).decrypt(nonce, veri[BASLIK.size:], veri[:BASLIK.size])
    except InvalidTag:
        raise YedekHatasi("Şifre çözülemedi: parola yanlış ya da dosya bozulmuş veya değiştirilmiş.") from None


def paketle(db_baytlari, ust_bilgi):
    """Üst bilgi ve veritabanı baytlarını şifrelenecek tek içerikte birleştirir."""
    ust = json.dumps(ust_bilgi, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return struct.pack(">I", len(ust)) + ust + db_baytlari


def _paketi_ac(icerik):
    """paketle'nin tersi: (üst bilgi, veritabanı baytları) döndürür."""
    if len(icerik) < 4:
        raise YedekHatasi("Yedeğin içeriği eksik; dosya bozuk.")
    uzunluk = struct.unpack_from(">I", icerik)[0]
    if 4 + uzunluk > len(icerik):
        raise YedekHatasi("Yedeğin üst bilgisi eksik; dosya bozuk.")
    try:
        ust = json.loads(icerik[4:4 + uzunluk].decode("utf-8"))
    except ValueError:
        raise YedekHatasi("Yedeğin üst bilgisi okunamadı; dosya bozuk.") from None
    if not isinstance(ust, dict):
        raise YedekHatasi("Yedeğin üst bilgisi beklenen biçimde değil; dosya bozuk.")
    return ust, icerik[4 + uzunluk:]


# ---------------------------------------------------------------------------
# Veritabanı: anlık görüntü, kontrol, yazma
# ---------------------------------------------------------------------------


def okuma_baglantisi(yol):
    """Var olan veritabanına yalnızca okumak için bağlanır.

    mode=rw dosya yoksa oluşturmaz. query_only açık olduğu için bu bağlantıdan yazma
    komutu çalışmaz. mode=ro kullanılmaz: WAL kipindeki dosyada -wal ve -shm yan
    dosyalarını silemeden geride bırakıyor. Bedeli: SQLite son bağlantıyı kapatırken
    WAL'daki kaydedilmiş sayfaları ana dosyaya aktarabilir. İçerik değişmez, ama dosyanın
    baytları ve değişme zamanı değişebilir.
    """
    if not os.path.isfile(yol):
        raise YedekHatasi(f"Veritabanı bulunamadı: {yol}")
    baglanti = sqlite3.connect(Path(yol).resolve().as_uri() + "?mode=rw", uri=True, autocommit=True)
    baglanti.execute("PRAGMA query_only = ON")
    baglanti.execute("PRAGMA temp_store = MEMORY")
    return baglanti


def bellek_baglantisi():
    """Şifresiz verinin tutulduğu bellek veritabanı. temp_store = MEMORY: SQLite sıralama gibi
    işlerde geçici dosya açmasın, şifresiz parça diske düşmesin."""
    baglanti = sqlite3.connect(":memory:", autocommit=True)
    baglanti.execute("PRAGMA temp_store = MEMORY")
    return baglanti


def icerik_ozeti(baglanti):
    """Veritabanı içeriğinin (iterdump) SHA-256 değeri. Dosya baytlarına değil içeriğe bakar."""
    ozet = hashlib.sha256()
    for ifade in baglanti.iterdump():
        ozet.update(ifade.encode("utf-8") + b"\n")
    return ozet.hexdigest()


def yan_dosyalar(yol):
    """Veritabanı yolunun yanında duran SQLite yan dosyalarının (-wal, -shm, -journal) adları."""
    return [os.path.basename(yol) + ek for ek in SQLITE_YAN_DOSYALARI if os.path.exists(f"{yol}{ek}")]


def yan_dosya_kontrol(yol):
    """Hedefin yanında eski yan dosya varsa reddeder.

    Böyle bir -wal ya da -journal dosyası, yeni yazılan veritabanına ilk bağlantıda uygulanır
    ve yedeği eski veriyle karıştırır.
    """
    adlar = yan_dosyalar(yol)
    if adlar:
        raise YedekHatasi(
            f"{yol} yanında SQLite yan dosyaları var ({', '.join(adlar)}). Bunlar geri yüklenen veritabanına "
            "karışabilir. Veritabanını kullanan programları kapatın. Dosyalar eski bir veritabanından kaldıysa "
            "onları da başka bir klasöre taşıyın."
        )


def saglamlik_kontrol(baglanti, ad):
    """PRAGMA integrity_check ve foreign_key_check çalıştırır. Sorun varsa YedekHatasi verir."""
    sonuc = [satir[0] for satir in baglanti.execute("PRAGMA integrity_check")]
    if sonuc != ["ok"]:
        raise YedekHatasi(f"{ad} bütünlük kontrolünden geçmedi: {'; '.join(map(str, sonuc[:3]))}")
    if baglanti.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise YedekHatasi(f"{ad} yabancı anahtar kontrolünden geçmedi.")


def tablo_ozeti(baglanti):
    """(şema satırları, {tablo adı: [satırlar]}) döndürür. Satırlar iterdump() çıktısıdır.

    Tablo adları sorguya eklenmez; satırlar iterdump'ın INSERT ifadelerinden ayrılır.
    Boş tablolar da sözlükte boş liste olarak yer alır.
    """
    tablolar = {
        satir[0]: []
        for satir in baglanti.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    }
    sema = []
    for ifade in baglanti.iterdump():
        eslesme = _INSERT_DESENI.match(ifade)
        if eslesme:
            tablolar.setdefault(eslesme.group(1).replace('""', '"'), []).append(ifade)
        elif ifade not in ("BEGIN TRANSACTION;", "COMMIT;"):
            sema.append(ifade)
    return sema, tablolar


def _wal_isaretini_kaldir(baytlar):
    """SQLite başlığındaki günlük kipi işaretini (18. ve 19. bayt) klasik kipe (1) çevirir.

    WAL kipindeki bir veritabanının bellek görüntüsünde bu baytlar 2 kalır ve görüntü
    deserialize() ile açılamaz. SQLite da WAL'dan çıkarken aynı iki baytı 1 yapar.
    Sayfaların içeriğine dokunulmaz. Geri yüklenen dosya ilk bağlantıda yine WAL'a geçer.
    """
    if baytlar[:16] != SQLITE_BASLIGI:
        raise YedekHatasi("Anlık görüntü SQLite biçiminde değil.")
    if baytlar[18] == 1 and baytlar[19] == 1:
        return baytlar
    duzeltilmis = bytearray(baytlar)
    duzeltilmis[18] = duzeltilmis[19] = 1
    return bytes(duzeltilmis)


def anlik_goruntu(vt_yolu):
    """Veritabanının tutarlı anlık görüntüsünü bellekte alır: (baytlar, üst bilgi) döndürür.

    sqlite3 backup API kullanılır, dosya kopyalanmaz. Böylece WAL'daki kaydedilmiş
    değişiklikler dahil olur, başka bir bağlantının kaydedilmemiş işlemi dahil olmaz.
    Görüntü diske yazılmaz.
    """
    try:
        kaynak = okuma_baglantisi(vt_yolu)
        bellek = bellek_baglantisi()
        try:
            try:
                kaynak.backup(bellek)
            finally:
                kaynak.close()
            saglamlik_kontrol(bellek, "Veritabanı")
            surum = vt.surum_oku(bellek)
            if surum == 0:
                raise YedekHatasi(f"{vt_yolu} bu projenin veritabanı değil gibi görünüyor.")
            _, tablolar = tablo_ozeti(bellek)
            baytlar = _wal_isaretini_kaldir(bellek.serialize())
        finally:
            bellek.close()
    except sqlite3.DatabaseError as hata:
        raise YedekHatasi(f"Veritabanı okunamadı ({type(hata).__name__}: {hata}).") from None
    ust_bilgi = {
        "olusturma_zamani": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sema_surumu": surum,
        "sha256": hashlib.sha256(baytlar).hexdigest(),
        "satir_sayilari": {ad: len(satirlar) for ad, satirlar in tablolar.items()},
    }
    return baytlar, ust_bilgi


def yedek_coz(dosya_yolu, parola):
    """Yedek dosyasını bellekte çözer ve kontrol eder: (bellek bağlantısı, üst bilgi) döndürür.

    Kontroller: GCM bütünlüğü, içerideki SHA-256, integrity_check, foreign_key_check,
    şema sürümü ve uyumluluğu (3c öncesi şema ve eksik tetikleyici reddedilir; koddan eski
    sürüm kabul edilir, geri yüklenen dosya 'islem_ekle.py kur' ile güncellenir). Hiçbir dosya yazılmaz.
    Bağlantıyı çağıran kapatır.
    """
    try:
        with open(dosya_yolu, "rb") as dosya:
            veri = dosya.read()
    except FileNotFoundError:
        raise YedekHatasi(f"Yedek dosyası bulunamadı: {dosya_yolu}") from None
    except OSError as hata:
        raise YedekHatasi(f"Yedek dosyası okunamadı: {hata}") from None
    ust, db_baytlari = _paketi_ac(coz(veri, parola))
    if hashlib.sha256(db_baytlari).hexdigest() != ust.get("sha256"):
        raise YedekHatasi("Yedekteki veritabanının SHA-256 değeri tutmuyor; dosya bozuk.")
    bellek = bellek_baglantisi()
    try:
        bellek.deserialize(db_baytlari)
        saglamlik_kontrol(bellek, "Yedekteki veritabanı")
        surum = vt.surum_oku(bellek)
        if surum != ust.get("sema_surumu"):
            raise YedekHatasi("Yedeğin şema sürümü üst bilgiyle tutmuyor; dosya bozuk.")
        if surum < 1:
            raise YedekHatasi("Yedekteki dosya bu projenin veritabanı değil.")
        if surum > vt.SEMA_SURUMU:
            raise YedekHatasi(f"Yedeğin şema sürümü ({surum}) koddan ({vt.SEMA_SURUMU}) yeni; önce kodu güncelleyin.")
        sorun = vt.sema_sorunu(bellek, surum)
        if sorun:
            raise YedekHatasi(f"Yedekteki veritabanı: {sorun}. Bu yedek bu kodla geri yüklenemez.")
    except sqlite3.DatabaseError as hata:
        bellek.close()
        raise YedekHatasi(f"Yedekteki veritabanı açılamadı ({type(hata).__name__}: {hata}).") from None
    except BaseException:
        bellek.close()
        raise
    return bellek, ust


def _gecici_dosyalari_sil(yol):
    """Geçici veritabanı dosyasını ve olası yan dosyalarını siler.

    Silme hatası bastırılır: yazma başarılı olduktan sonra temizlikteki bir hata, işlemi
    başarısız gösterip .eski kopyasının silinmesine yol açmasın.
    """
    for ek in ("",) + SQLITE_YAN_DOSYALARI:
        with suppress(OSError):
            os.remove(f"{yol}{ek}")


def veritabani_yaz(kaynak, hedef_yolu):
    """kaynak bağlantısındaki veritabanını hedef_yolu'na yazar.

    Önce aynı klasörde geçici bir dosyaya backup API ile yazılır ve bütünlüğü kontrol
    edilir. Sonra os.replace ile tek adımda yerine konur. Hata olursa geçici dosya silinir,
    hedefte yarım dosya kalmaz. Hedefin yanında eski -wal, -shm ya da -journal dosyası
    varsa yazılmaz (yan_dosya_kontrol).
    """
    hedef = Path(hedef_yolu)
    if not hedef.parent.is_dir():
        raise YedekHatasi(f"Klasör yok: {hedef.parent}")
    yan_dosya_kontrol(hedef_yolu)
    gecici = hedef.with_name(f"{hedef.stem}.gecici_{secrets.token_hex(4)}.db")
    try:
        baglanti = sqlite3.connect(gecici, autocommit=True)
        try:
            baglanti.execute("PRAGMA temp_store = MEMORY")
            kaynak.backup(baglanti)
            saglamlik_kontrol(baglanti, "Yazılan veritabanı")
        finally:
            baglanti.close()
        # Kontrolle yerine koyma arasında yan dosya oluşmuşsa (başka program açtıysa) yazılmaz
        yan_dosya_kontrol(hedef_yolu)
        os.replace(gecici, hedef)
    except sqlite3.DatabaseError as hata:
        raise YedekHatasi(f"Veritabanı yazılamadı ({type(hata).__name__}: {hata}).") from None
    finally:
        _gecici_dosyalari_sil(gecici)


# ---------------------------------------------------------------------------
# Yedek dosyaları ve klasörler
# ---------------------------------------------------------------------------


def yedek_dosyasi_yaz(klasor, veri, zaman):
    """Şifreli yedeği klasöre portfoy_YYYYMMDD_HHMMSS.ptyedek adıyla yazar, yolunu döndürür.

    Önce aynı klasörde geçici dosyaya yazılır, sonra os.replace ile adına taşınır;
    yarım yedek kalmaz. Aynı saniyede ikinci yedek _2, _3 ekiyle yazılır, var olan
    dosyanın üzerine yazılmaz.
    """
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    temel = f"portfoy_{zaman:%Y%m%d_%H%M%S}"
    yol, sira = klasor / f"{temel}{UZANTI}", 1
    while yol.exists():
        sira += 1
        yol = klasor / f"{temel}_{sira}{UZANTI}"
    gecici = klasor / f".gecici_{secrets.token_hex(4)}{UZANTI}"
    try:
        with open(gecici, "xb") as dosya:
            dosya.write(veri)
            dosya.flush()
            os.fsync(dosya.fileno())
        os.replace(gecici, yol)
    finally:
        with suppress(FileNotFoundError):
            os.remove(gecici)
    return yol


def son_yedek(klasorler):
    """Klasörlerdeki en yeni yedeği (yol, yerel zaman) olarak döndürür; yoksa None.

    Zaman dosya adından okunur. Ulaşılamayan klasör (takılı olmayan USB gibi) atlanır.
    """
    en_yeni = None
    for klasor in klasorler:
        try:
            adlar = os.listdir(klasor)
        except OSError:
            continue
        for ad in adlar:
            eslesme = DOSYA_DESENI.match(ad)
            if not eslesme:
                continue
            try:
                zaman = datetime.strptime(eslesme.group(1), "%Y%m%d_%H%M%S")
            except ValueError:
                continue
            if en_yeni is None or zaman > en_yeni[1]:
                en_yeni = (Path(klasor) / ad, zaman)
    return en_yeni


def onedrive_klasorleri():
    """Windows'un OneDrive ortam değişkenlerindeki klasörleri döndürür."""
    return [Path(deger).resolve() for ad in ONEDRIVE_DEGISKENLERI if (deger := os.environ.get(ad))]


def onedrive_icinde_mi(yol):
    """Yol bir OneDrive klasörünün içindeyse True. Canlı veritabanı oraya konmaz."""
    gercek = Path(yol).resolve()
    return any(gercek.is_relative_to(klasor) for klasor in onedrive_klasorleri())
