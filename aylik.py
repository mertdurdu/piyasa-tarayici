"""Aylık rutin sihirbazı: ay sonu, ayın 15'i ve elle fiyat adımlarını sırayla, onaylı yürütür.

Sihirbaz veritabanına kendisi yazmaz ve yeni finansal hesap yapmaz (mutabakattaki "sistem − banka" farkı yalnızca
bilgidir). Her yazma mevcut komutlarla (islem_ekle.py, fiyat_yukle.py, yedek_al.py) ve açık onayla yapılır:
"(e/h/atla) [h]". "e" komutu çalıştırır, "atla" adımı geçip sonra çalıştırılacak komutu not eder, "h" (ya da
boş cevap) sihirbazı durdurur. Komutlar ayrı süreçte, elle çalıştırılmış gibi çalışır (kendi soruları, özetleri
ve onayları aynen). Veritabanı yalnızca salt okuma bağlantısıyla (yedek_ortak.okuma_baglantisi) okunur.
Ağ isteği yoktur; TEFAS dosyasını kullanıcı tarayıcıyla indirir. Kapanış özeti yalnızca ekrana yazılır.

Kullanım (Windows'ta kısayol: aylik.cmd, aynı argümanlarla):
  python aylik.py               ay sonu
  python aylik.py on-bes        ayın 15'i: gelir, girişler, isteğe bağlı durum, yedek
  python aylik.py fiyat         elle fiyatlar (metal, coin), durum, yedek
  python aylik.py --prova       hiçbir şey çalıştırmadan adımları ve komutları yazar (her modla)
"""

import argparse
import csv
import hashlib
import io
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import config
import portfoy_durum as pdurum
import portfoy_kayit as pk
import tefas_dosya as td
import veritabani as vt
import yedek_ortak as yo

KOK = Path(__file__).resolve().parent
FON_KLASORU = KOK / "data" / "fonlar"
AY_SONU, ON_BES, FIYAT = "ay-sonu", "on-bes", "fiyat"
MODLAR = (AY_SONU, ON_BES, FIYAT)
# TEFAS adaylarının yalnızca başı okunur (üst bilgi ve başlık ilk birkaç yüz baytta)
BAS_BAYT = 4096
# Ayın ilk günlerinde (ay sonu rutini çoğu zaman ertesi ayın başında yapılır) girişler geçen aydan gösterilir
ONCEKI_AY_GUN = 5
# Bu ay ve sonrasında, şubat/mayıs/ağustos/kasım aylarında geri yükleme provası hatırlatılır
PROVA_BASLANGIC = date(2027, 2, 1)
PROVA_AYLARI = (2, 5, 8, 11)

SAYI_HATIRLATMA = ("Sayı biçimi: virgül ondalık; nokta ve binlik ayırıcı yazmayın: 12500 / 2,926. "
                   "Ekrandaki 2.926 (nokta binlik ayırıcı) için 2926 yazın.")
GELIR_METNI = "Gelirin yattığı hesabı seç (maaş hangi bankaya yattıysa)."
ELLE_FIYAT_TARIHI = ("Ay sonu değerlemesi için altın fiyatını ayın son günü GÜNDÜZ gir; kaçırdıysan bugünün "
                     "tarihiyle gir, geçmiş tarihe yazma.")
GECE_MAKASI = ("Bankalar gece saatlerinde alış-satış makasını açabilir; fiyatı gündüz, piyasa açıkken "
               "bakarak girin.")
METAL_FIYATI = "Bankanın sizden ALIŞ fiyatını (sizin satış fiyatınızı) girin, TL/gram."
ALIM_KOMUTLARI = ("Alım yapacaksan: python islem_ekle.py alis; hesaplar arası para için: "
                  "python islem_ekle.py aktar (sihirbaz bunları çalıştırmaz).")
YAZILMADI = "yazılmadı (onay verilmedi ya da vazgeçildi)"


@dataclass(frozen=True)
class Adim:
    """Sihirbaz adımı: kod, ad, hangi modlarda çalıştığı, gösterilen komut ve yazıp yazmadığı."""

    kod: str
    ad: str
    modlar: frozenset
    komut: str
    yazar: str


def _adim(kod, ad, modlar, komut, yazar):
    return Adim(kod, ad, frozenset(modlar), komut, yazar)


# Coin satırı tek yerde: Binance yükleyicisi geldiğinde yalnızca bu satır ve adim_coin değişir
COIN_ADIMI = _adim("coin", "Coin fiyatları", (AY_SONU, FIYAT), "python islem_ekle.py fiyat (elde olan her coin)",
                   "evet")
ADIMLAR = (
    _adim("on_kontrol", "Ön kontrol", MODLAR, "(salt okuma: sanal ortam, veritabanı, şema, son yedek, vadeler)",
          "hayır"),
    _adim("gelir", "Gelir", (AY_SONU, ON_BES), "python islem_ekle.py yatir", "evet"),
    _adim("kar_payi", "Kâr payı (dolan vade varsa)", (AY_SONU,), "python islem_ekle.py kar-payi", "evet"),
    _adim("girisler", "Bu dönemin girişleri", (AY_SONU, ON_BES), "(salt okuma)", "hayır"),
    _adim("mutabakat", "Vadesiz hesap mutabakatı", (AY_SONU,), "python islem_ekle.py cek (fark > 0 ise)", "evet"),
    _adim("tefas_dosya", "TEFAS dosyası", (AY_SONU,), r"kopya: data\fonlar\tefas_YYYY_AA.csv", "dosya"),
    _adim("tefas_kuru", "TEFAS kuru denetim", (AY_SONU,), "python fiyat_yukle.py tefas <dosya> --kuru", "hayır"),
    _adim("tefas_yukle", "TEFAS yükleme", (AY_SONU,), "python fiyat_yukle.py tefas <dosya>", "evet"),
    _adim("metal", "Metal fiyatları", (AY_SONU, FIYAT), "python islem_ekle.py fiyat (elde olan her metal)", "evet"),
    COIN_ADIMI,
    _adim("durum", "Durum raporu ve eski fiyatlar", MODLAR, "python portfoy_durum.py", "hayır"),
    _adim("yeni_para", "Yeni para hesabı (isteğe bağlı)", (AY_SONU,),
          "python portfoy_durum.py --yeni-para <tutar>", "hayır"),
    _adim("yedek", "Şifreli yedek", MODLAR, "python yedek_al.py", "evet"),
)


class Durdur(Exception):
    """Sihirbaz bu adımda durur: 'h' cevabı, 'devam' yazılmaması ya da Ctrl+C."""


def mod_adimlari(mod):
    return [a for a in ADIMLAR if mod in a.modlar]


# ---------------------------------------------------------------------------
# Ortam (testlerde taklit edilir)
# ---------------------------------------------------------------------------


def bugun():
    return date.today()


def windows_mu():
    return sys.platform == "win32"


def terminal_var():
    return bool(sys.stdin and sys.stdout and sys.stdin.isatty() and sys.stdout.isatty())


def venv_sorunu():
    """Proje .venv'inin Python'u değilse nedenini döndürür; doğruysa None."""
    if sys.prefix == sys.base_prefix:
        return "Sanal ortam etkin değil."
    if Path(sys.prefix).resolve() != (KOK / ".venv").resolve():
        return f"Bu Python projenin .venv sanal ortamı değil ({sys.prefix})."
    return None


def explorer_yolu():
    """explorer.exe'nin tam yolu: ad tek başına verilirse önce .venv\\Scripts ve geçerli klasörde aranırdı."""
    return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"


def ev_klasoru():
    return Path.home()


def _windows_indirilenler():
    """Windows'un bilinen 'İndirilenler' klasörü (SHGetKnownFolderPath): (yol ya da None, hata metni)."""
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        # FOLDERID_Downloads {374DE290-123F-4565-9164-39C4925E467B}
        kimlik = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        yol = ctypes.c_wchar_p()
        sonuc = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(kimlik), 0, None, ctypes.byref(yol))
        try:
            if sonuc != 0:
                return None, f"kod 0x{sonuc & 0xFFFFFFFF:08X}"
            return Path(yol.value), None
        finally:
            ctypes.windll.ole32.CoTaskMemFree(yol)
    except (OSError, AttributeError, ValueError) as hata:
        return None, type(hata).__name__


def surec_calistir(argv, **ek):
    """Komutu ayrı süreçte çalıştırır ve çıkış kodunu döndürür. Kabuk kullanılmaz, G/Ç yakalanmaz.

    Ctrl+C hem sihirbaza hem komuta gider; komut kendi Ctrl+C'sini işleyip bitene kadar beklenir (öldürülmez),
    sonra sihirbaz durur.
    """
    surec = subprocess.Popen(argv, cwd=KOK, **ek)
    kesildi = False
    while True:
        try:
            kod = surec.wait()
            break
        except KeyboardInterrupt:
            kesildi = True
    if kesildi:
        raise Durdur("Ctrl+C")
    return kod


@contextmanager
def okuma(yol):
    """Salt okuma bağlantısı (mode=rw + PRAGMA query_only); iş bitince kapatılır."""
    baglanti = yo.okuma_baglantisi(str(yol))
    try:
        baglanti.row_factory = sqlite3.Row
        yield baglanti
    finally:
        baglanti.close()


# ---------------------------------------------------------------------------
# Girdi
# ---------------------------------------------------------------------------


def girdi(mesaj):
    try:
        return input(mesaj).strip()
    except EOFError:
        # Windows'ta input() sırasında Ctrl+C önce EOFError, hemen ardından KeyboardInterrupt verebilir;
        # kısa bekleme ikincisini burada yakalar, durma özeti yazılırken gelmesin
        try:
            time.sleep(0.1)
        except KeyboardInterrupt:
            pass
        print()
        raise Durdur("Ctrl+C") from None
    except KeyboardInterrupt:
        print()
        raise Durdur("Ctrl+C") from None


_CEVAPLAR = {"e": "e", "evet": "e", "h": "h", "hayır": "h", "hayir": "h", "atla": "atla"}


def onay(soru, secenekler=("e", "h", "atla"), varsayilan="h"):
    """Seçeneklerden birini döndürür; boş cevap varsayılandır."""
    while True:
        cevap = girdi(f"{soru} ({'/'.join(secenekler)}) [{varsayilan}]: ").lower() or varsayilan
        cevap = _CEVAPLAR.get(cevap, cevap)
        if cevap in secenekler:
            return cevap
        print(f"  Şunlardan birini yazın: {', '.join(secenekler)}")


def devam_mi():
    return girdi("Sonraki adıma geçmek için 'devam' yazın (başka her cevap sihirbazı durdurur): ") == "devam"


def girdi_bicimi(kurus):
    """Kuruşu komutlara yazılacak biçimde verir: binlik ayırıcı yok, virgül ondalık (1250000 -> '12500')."""
    tam, kesir = divmod(abs(kurus), 100)
    return f"{tam}" + (f",{kesir:02d}" if kesir else "")


def boyut_metni(bayt):
    return f"{bayt / 1024:.1f} KB".replace(".", ",")


# ---------------------------------------------------------------------------
# TEFAS dosyası adayları
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Aday:
    yol: Path
    boyut: int
    degisme: float
    disa_aktarim: datetime


def bas_dogrula(yol):
    """Dosyanın yalnızca ilk BAS_BAYT baytını okur; TEFAS üst bilgisi ve başlığı uyuyorsa dışa aktarım zamanını,
    uymuyorsa None döndürür. Bütün dosyanın denetimi td.tefas_oku'dadır."""
    try:
        with open(yol, "rb") as dosya:
            bas = dosya.read(BAS_BAYT)
        if len(bas) == BAS_BAYT:
            bas = bas[:bas.rfind(b"\n") + 1]  # sondaki yarım satır (ve yarım UTF-8 karakteri) atılır
        metin = bas.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    satirlar = metin.splitlines()[:6]
    try:
        alanlar = list(csv.reader(io.StringIO("\n".join(satirlar))))
    except csv.Error:
        return None
    if len(alanlar) < 4 or len(alanlar[0]) != 2 or alanlar[0][0] != td.UST_DISA_AKTARIM:
        return None
    if len(alanlar[1]) != 2 or alanlar[1][0] != td.UST_KAYIT_SAYISI:
        return None
    baslik = next((a for a in alanlar[2:] if any(a)), None)
    if baslik is None or tuple(baslik) != td.BASLIK:
        return None
    try:
        return datetime.strptime(alanlar[0][1], "%d.%m.%Y %H:%M:%S")
    except ValueError:
        return None


def aday_listesi(klasorler):
    """Klasörlerdeki başlığı uyan .csv dosyaları; en yeni dışa aktarım önce, eşitlikte en yeni değişme zamanı."""
    adaylar, gorulen = [], set()
    for klasor in klasorler:
        try:
            girdiler = sorted(os.scandir(klasor), key=lambda g: g.name)
        except OSError:
            continue
        for g in girdiler:
            if not g.name.lower().endswith(".csv") or not g.is_file():
                continue
            yol = Path(g.path).resolve()
            if yol in gorulen:
                continue
            gorulen.add(yol)
            zaman = bas_dogrula(yol)
            if zaman is not None:
                bilgi = g.stat()
                adaylar.append(Aday(yol, bilgi.st_size, bilgi.st_mtime, zaman))
    return sorted(adaylar, key=lambda a: (a.disa_aktarim, a.degisme), reverse=True)


def dosya_sha(yol):
    with open(yol, "rb") as dosya:
        return hashlib.sha256(dosya.read()).hexdigest()


def bos_hedef(klasor, ad):
    """klasor/ad doluysa _2, _3 ... ekiyle ilk boş yolu verir."""
    hedef, sira = klasor / ad, 1
    while hedef.exists():
        sira += 1
        hedef = klasor / f"{Path(ad).stem}_{sira}{Path(ad).suffix}"
    return hedef


# ---------------------------------------------------------------------------
# Sihirbaz
# ---------------------------------------------------------------------------


class Sihirbaz:
    def __init__(self, mod, vt_yolu):
        self.mod = mod
        self.vt_yolu = Path(vt_yolu)
        self.adimlar = mod_adimlari(mod)
        self.bugun = bugun()
        self.sonuclar = []        # (adım, sonuç, sonra çalıştırılacak komut ya da None)
        self.dolan_vadeler = []
        self.tefas_dosyasi = None
        self.kuru_kodu = None

    # --- yardımcılar ---

    def kaydet(self, ad, sonuc, sonra=None):
        self.sonuclar.append((ad, sonuc, sonra))

    def donem_baslangici(self):
        """Girişlerin ve mutabakat hareketlerinin başlangıcı: ayın 1'i; ayın ilk günlerindeyse geçen ayın 1'i."""
        ilk = self.bugun.replace(day=1)
        if self.bugun.day <= ONCEKI_AY_GUN:
            ilk = (ilk - timedelta(days=1)).replace(day=1)
        return ilk.isoformat()

    def yedek_klasorleri(self):
        return [Path(k) if Path(k).is_absolute() else KOK / k for k in config.YEDEK_KLASORLERI]

    def alt_komut(self, betik, *argumanlar):
        """Proje betiğini aynı Python ile ve açık --veritabani ile çalıştırır."""
        print(f"\n>>> python {betik} {' '.join(argumanlar)}")
        return surec_calistir([sys.executable, str(KOK / betik), "--veritabani", str(self.vt_yolu), *argumanlar])

    def sayaclar(self):
        """(en büyük işlem numarası, fiyat satırı sayısı); komutun yazıp yazmadığını anlamak için."""
        with okuma(self.vt_yolu) as b:
            islem = b.execute("SELECT COALESCE(MAX(id), 0) FROM islemler").fetchone()[0]
            fiyat = b.execute("SELECT COUNT(*) FROM fiyatlar").fetchone()[0]
        return islem, fiyat

    def hata_sonrasi(self):
        if not devam_mi():
            raise Durdur("hata")

    def yazan_komut(self, ad, soru, betik, argumanlar, sonra, sayac=0, izinli=(0,)):
        """Onay alırsa yazan komutu çalıştırır ve önce/sonra sayaçlarıyla yazılıp yazılmadığını kaydeder.

        Döndürür: çıkış kodu; atlandıysa None. 'h' sihirbazı durdurur.
        """
        cevap = onay(soru)
        if cevap == "h":
            raise Durdur(f"{ad}: 'h'")
        if cevap == "atla":
            self.kaydet(ad, "atlandı", sonra)
            return None
        once = self.sayaclar()[sayac]
        kod = self.alt_komut(betik, *argumanlar)
        yazildi = self.sayaclar()[sayac] != once
        if kod not in izinli:
            print(f"[HATA] Komut {kod} çıkış koduyla bitti.")
            self.kaydet(ad, f"hata (çıkış {kod})" + ("; yine de yazıldı" if yazildi else ""), sonra)
            self.hata_sonrasi()
            return kod
        self.kaydet(ad, "yazıldı" if yazildi else YAZILMADI, None if yazildi else sonra)
        return kod

    def elde_olanlar(self, tur):
        """Bugün miktarı sıfırdan büyük olan, türü verilen varlıklar ve son fiyatları."""
        with okuma(self.vt_yolu) as b:
            varliklar = b.execute("SELECT id, kod, birim FROM varliklar WHERE tur = ? ORDER BY kod", (tur,)).fetchall()
            sonuc = []
            for v in varliklar:
                if pk.varlik_miktari(b, v["id"], self.bugun.isoformat()) > 0:
                    sonuc.append((v["kod"], v["birim"], pdurum.fiyat_sec(b, v["id"], self.bugun.isoformat())))
        return sonuc

    # --- akış ---

    def calistir(self):
        print(f"AYLIK RUTİN ({self.mod}, {self.bugun.isoformat()})")
        print("Yazan her adımdan önce onay sorulur: e = çalıştır, atla = geç, h = dur (varsayılan h).")
        for i, adim in enumerate(self.adimlar):
            print(f"\n=== {i}) {adim.ad} ===")
            try:
                getattr(self, f"adim_{adim.kod}")()
            except Durdur:
                self.durma_yaz(i)
                return 1
            except KeyboardInterrupt:
                print()
                self.durma_yaz(i)
                return 1
            except (sqlite3.Error, vt.VeritabaniHatasi, vt.GirdiHatasi, yo.YedekHatasi, pk.KayitHatasi,
                    RuntimeError, OSError) as hata:
                print(f"[HATA] {adim.ad}: {type(hata).__name__}: {hata}")
                self.kaydet(adim.ad, "hata", adim.komut)
                try:
                    self.hata_sonrasi()
                except Durdur:
                    self.durma_yaz(i)
                    return 1
        self.ozet_yaz()
        return 1 if any(s.startswith("hata") for _, s, _ in self.sonuclar) else 0

    def durma_yaz(self, i):
        kalan = self.adimlar[i:]
        print(f"\nDURDU: {i}) {self.adimlar[i].ad}. Girilen kayıtlar geri alınmaz.")
        print("Kalan adımlar ve elle çalıştırılacak komutları:")
        for adim in kalan:
            print(f"  {adim.ad}: {adim.komut}")
        print(f"Sihirbazla devam: {self.devam_komutu([a.kod for a in kalan])}")
        print("Sihirbaz yeniden çalışınca girilen yatırma ve vadesiz hesap hareketleri 'Bu dönemin girişleri' "
              "adımında, fiyatlar fiyat adımlarında 'son fiyat' olarak görünür; aynı kaydı ikinci kez girmeyin.")
        self.ozet_yaz()

    def devam_komutu(self, kalan):
        fiyat_adimlari = {"metal", "coin", "durum", "yeni_para", "yedek"}
        if self.mod != FIYAT and set(kalan) <= fiyat_adimlari and {"metal", "coin"} & set(kalan):
            return "aylik.cmd fiyat"
        return "aylik.cmd" + ("" if self.mod == AY_SONU else f" {self.mod}")

    def ozet_yaz(self):
        print("\nKAPANIŞ ÖZETİ (yalnızca ekranda; dosyaya yazılmaz)")
        pdurum.tablo_yaz(["Adım", "Sonuç"], [[a, s] for a, s, _ in self.sonuclar], sola=(0, 1))
        sonra = list(dict.fromkeys(k for _, _, k in self.sonuclar if k))
        if sonra:
            print("Sonra çalıştırılacaklar:")
            for komut in sonra:
                print(f"  {komut}")

    # --- adımlar ---

    def adim_on_kontrol(self):
        sorun = venv_sorunu()
        if sorun:
            print(f"[HATA] {sorun} aylik.cmd ile ya da .venv etkinken çalıştırın.")
            self.kaydet("Ön kontrol", "hata (sanal ortam)")
            raise Durdur("venv")
        print(f"Veritabanı: {self.vt_yolu}")
        try:
            with okuma(self.vt_yolu) as b:
                surum = vt.surum_oku(b)
                sorun = None if surum == vt.SEMA_SURUMU else f"şema sürümü {surum}, beklenen {vt.SEMA_SURUMU}"
                sorun = sorun or vt.sema_sorunu(b, surum)
                ay_sonu = (self.bugun.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                vadeler = b.execute(
                    "SELECT vd.id, h.kod AS hesap, vd.baslangic_tarihi, vd.bitis_tarihi FROM vadeler vd "
                    "JOIN hesaplar h ON h.id = vd.hesap_id WHERE vd.durum = 'acik' AND vd.kar_payi_islem_id IS NULL "
                    "AND vd.bitis_tarihi <= ? ORDER BY vd.bitis_tarihi, vd.id", (ay_sonu.isoformat(),)).fetchall()
        except (yo.YedekHatasi, sqlite3.Error) as hata:
            sorun = str(hata)
        if sorun:
            print(f"[HATA] Veritabanı: {sorun}. README 'Şema güncellemesi' ya da 'Kurulum ve kullanım'.")
            self.kaydet("Ön kontrol", "hata (veritabanı)")
            raise Durdur("veritabanı")
        print(f"Şema sürümü {vt.SEMA_SURUMU}: uygun.")
        son = yo.son_yedek(self.yedek_klasorleri())
        if son is None:
            print("Son yedek: bulunamadı.")
        else:
            print(f"Son yedek: {son[0]} ({son[1]:%Y-%m-%d %H:%M}, {(datetime.now() - son[1]).days} gün önce)")
        bugun_metni = self.bugun.isoformat()
        self.dolan_vadeler = [dict(v) for v in vadeler if v["bitis_tarihi"] <= bugun_metni]
        for v in vadeler:
            durum = "doldu" if v["bitis_tarihi"] <= bugun_metni else "bu ay doluyor"
            print(f"Vade {v['id']}: {v['hesap']}, {v['baslangic_tarihi']} - {v['bitis_tarihi']} ({durum}, "
                  "kâr payı girilmemiş)")
        self.kaydet("Ön kontrol", "tamam")

    def adim_gelir(self):
        print(GELIR_METNI)
        print("Tarih: paranın hesaba yattığı gün. Karar kaynağı: genellikle 'Düzenli birikim'.")
        print(SAYI_HATIRLATMA)
        while True:
            kod = self.yazan_komut("Gelir", "Gelir kaydı girilsin mi?", "islem_ekle.py", ["yatir"],
                                   "python islem_ekle.py yatir")
            if kod is None or onay("Başka gelir kaydı var mı?", ("e", "h")) != "e":
                return

    def adim_kar_payi(self):
        if not self.dolan_vadeler:
            self.kaydet("Kâr payı", "gerekmedi (dolan vade yok)")
            return
        print(SAYI_HATIRLATMA)
        for v in self.dolan_vadeler:
            self.yazan_komut(f"Kâr payı (vade {v['id']})",
                             f"Vade {v['id']} ({v['hesap']}, bitiş {v['bitis_tarihi']}) için kâr payı girilsin mi? "
                             "(listede bu vadeyi seçin)", "islem_ekle.py", ["kar-payi"], "python islem_ekle.py kar-payi")
        print("Vadeyi kapatmak için (doldu ya da bozuldu): python islem_ekle.py vade-kapat")

    def donem_girisleri(self, b, yalniz_yatirma):
        return b.execute(
            "SELECT i.tarih, i.tur, h.kod AS hesap, b.miktar_e8 FROM islemler i "
            "JOIN islem_bacaklari b ON b.islem_id = i.id JOIN hesaplar h ON h.id = b.hesap_id "
            "JOIN varliklar v ON v.id = h.varlik_id "
            "WHERE i.tarih >= ? AND i.tarih <= ? AND v.tur = 'tl' "
            "AND (i.tur = 'YATIRMA' OR (? = 0 AND h.tur = 'vadesiz')) AND " + pk.ETKIN_ISLEM_KOSULU +
            " ORDER BY i.tarih, i.id, b.id",
            (self.donem_baslangici(), self.bugun.isoformat(), 1 if yalniz_yatirma else 0),
        ).fetchall()

    def adim_girisler(self):
        yalniz_yatirma = self.mod == ON_BES
        with okuma(self.vt_yolu) as b:
            satirlar = self.donem_girisleri(b, yalniz_yatirma)
        kapsam = "YATIRMA kayıtları" if yalniz_yatirma else "YATIRMA kayıtları ve vadesiz hesap hareketleri"
        print(f"{self.donem_baslangici()} - {self.bugun.isoformat()} arası {kapsam}:")
        pdurum.tablo_yaz(["Tarih", "Tür", "Hesap", "Tutar TL"], [
            [r["tarih"], r["tur"], r["hesap"], vt.kurus_metin(vt.tl_miktar_kurus(r["miktar_e8"]))] for r in satirlar
        ], sola=(0, 1, 2))
        self.kaydet("Bu dönemin girişleri", f"{len(satirlar)} satır gösterildi")

    def mutabakat_hesaplari(self):
        bugun_metni = self.bugun.isoformat()
        with okuma(self.vt_yolu) as b:
            hareketli = {r["hesap"] for r in self.donem_girisleri(b, False)}
            sonuc = []
            for h in pk.hesaplar_listesi(b):
                if h["hesap_tur"] != "vadesiz":
                    continue
                bakiye = vt.tl_miktar_kurus(pk.hesap_bakiyesi(b, h["id"], bugun_metni))
                if h["kapanis_tarihi"] is None or bakiye != 0 or h["kod"] in hareketli:
                    sonuc.append((h["kod"], h["id"], bakiye))
        return sonuc

    def sistem_bakiyesi(self, hesap_id):
        with okuma(self.vt_yolu) as b:
            return vt.tl_miktar_kurus(pk.hesap_bakiyesi(b, hesap_id, self.bugun.isoformat()))

    def banka_bakiyesi_sor(self, kod):
        while True:
            metin = girdi(f"{kod}: bankadaki bakiye (TL; boş = bu hesabı atla): ")
            if not metin:
                return None
            try:
                return vt.tutar_coz(metin)
            except vt.GirdiHatasi as hata:
                print(f"  {hata}")

    def adim_mutabakat(self):
        hesaplar = self.mutabakat_hesaplari()
        if not hesaplar:
            self.kaydet("Mutabakat", "vadesiz hesap yok")
            return
        print(f"Sistem bakiyesi {self.bugun.isoformat()} dahil girilen kayıtlardan hesaplanır; banka bakiyesini de "
              "bugün için girin.")
        print(SAYI_HATIRLATMA)
        for kod, hesap_id, sistem in hesaplar:
            ad = f"Mutabakat {kod}"
            print(f"\n{kod}: sistem bakiyesi {vt.kurus_metin(sistem)} TL")
            banka = self.banka_bakiyesi_sor(kod)
            if banka is None:
                self.kaydet(ad, "atlandı", "aylik.cmd (mutabakat adımı)")
                continue
            fark = sistem - banka  # bilgi amaçlı tek çıkarma, kuruş tamsayı
            if fark == 0:
                print("  Eşleşti.")
                self.kaydet(ad, "eşleşti")
                continue
            if fark < 0:
                print(f"  Bankada sistemden {vt.kurus_metin(-fark)} TL fazla var: kaydedilmemiş gelir (yatir) ya da "
                      "kâr payı (kar-payi) olabilir. Çekme önerilmez.")
                self.kaydet(ad, f"çözülmedi (bankada {vt.kurus_metin(-fark)} TL fazla)",
                            "python islem_ekle.py yatir / kar-payi")
                self.hata_sonrasi()
                continue
            print(f"  Fark (sistem − banka): {vt.kurus_metin(fark)} TL.")
            print("  Bu dönemki aktarım, alış ya da satış kayıtlı değilse önce onları girin; fark harcama olmayabilir "
                  "(banka masrafı için: python islem_ekle.py masraf).")
            print(f"  Çekme kaydında: listeden {kod} hesabını seçin, tutar {girdi_bicimi(fark)} yazın; karar kaynağı "
                  f"zorunlu; açıklama önerisi: aylık mutabakat {self.bugun:%Y-%m}.")
            sonuc = self.yazan_komut(ad, f"{kod} hesabı için {vt.kurus_metin(fark)} TL çekme girilsin mi?",
                                     "islem_ekle.py", ["cek"], "python islem_ekle.py cek")
            if sonuc is not None:
                yeni = self.sistem_bakiyesi(hesap_id)
                print(f"  Yeni sistem bakiyesi {vt.kurus_metin(yeni)} TL; kalan fark (sistem − banka) "
                      f"{vt.kurus_metin(yeni - banka)} TL.")

    def adim_tefas_dosya(self):
        elde = self.elde_olanlar("fon")
        print("TEFAS 'Fon Verileri' sayfasından CSV dosyasını tarayıcıyla indirin; dosyayı Excel'de açıp kaydetmeyin.")
        if not elde and onay("Elde fon yok. TEFAS adımı yine de yapılsın mı?", ("e", "atla"), "atla") == "atla":
            self.kaydet("TEFAS dosyası", "atlandı (elde fon yok)")
            return
        klasorler = [k for k in (self.indirilenler(), FON_KLASORU) if k is not None]
        adaylar = aday_listesi(klasorler)
        secilen = self.aday_sec(adaylar)
        if secilen is None:
            self.kaydet("TEFAS dosyası", "atlandı", "python fiyat_yukle.py tefas <dosya> --kuru")
            return
        yol, dosya = secilen
        son_tarih = max(s.tarih for s in dosya.satirlar)
        if yol.parent.resolve() == FON_KLASORU.resolve():
            print(f"Dosya zaten data\\fonlar içinde, kopyalanmayacak: {yol.name}")
            self.tefas_dosyasi = yol
            self.kaydet("TEFAS dosyası", f"data\\fonlar içindeki {yol.name}")
            return
        hedef = FON_KLASORU / f"tefas_{son_tarih[:4]}_{son_tarih[5:7]}.csv"
        if hedef.exists():
            if dosya_sha(hedef) == dosya.sha256:
                if onay(f"Aynı dosya zaten kopyalanmış: {hedef}. O kullanılsın mı?", ("e", "h"), "e") == "e":
                    self.tefas_dosyasi = hedef
                    self.kaydet("TEFAS dosyası", f"zaten kopyalanmış: {hedef.name}")
                    return
            hedef = bos_hedef(FON_KLASORU, hedef.name)
            print(f"Hedef adı dolu ve içerik farklı; yeni ad önerilir: {hedef.name}")
        print(f"Kaynak: {yol}\nHedef:  {hedef}")
        cevap = onay("Kopyalansın mı? (var olan dosyanın üzerine yazılmaz)")
        if cevap == "h":
            raise Durdur("TEFAS dosyası: 'h'")
        if cevap == "atla":
            self.kaydet("TEFAS dosyası", "atlandı", f"python fiyat_yukle.py tefas {yol} --kuru")
            return
        with open(yol, "rb") as kaynak:
            veri = kaynak.read()
        FON_KLASORU.mkdir(parents=True, exist_ok=True)
        with open(hedef, "xb") as cikti:  # var olan dosyanın üzerine yazılmaz
            cikti.write(veri)
        print(f"Kopyalandı: {hedef}")
        self.tefas_dosyasi = hedef
        self.kaydet("TEFAS dosyası", f"kopyalandı: {hedef.name}")

    def indirilenler(self):
        """İndirilenler klasörü: config_yerel, Windows bilinen klasör, ev\\Downloads, yoksa kullanıcıya sorulur."""
        yerel = getattr(config, "INDIRILENLER_KLASORU", None)
        if yerel:
            if Path(yerel).is_dir():
                print(f"İndirilenler klasörü (config_yerel.py INDIRILENLER_KLASORU): {yerel}")
                return Path(yerel)
            print("config_yerel.py'deki INDIRILENLER_KLASORU bulunamadı; diğer yollara bakılıyor.")
        if windows_mu():
            yol, hata = _windows_indirilenler()
            if yol is not None and yol.is_dir():
                print(f"İndirilenler klasörü (Windows bilinen klasör): {yol}")
                return yol
            print(f"Windows bilinen klasör çağrısı sonuç vermedi ({hata or 'klasör yok'}).")
        ev = ev_klasoru() / "Downloads"
        if ev.is_dir():
            print(f"İndirilenler klasörü (ev klasörü\\Downloads): {ev}")
            return ev
        metin = girdi("İndirilenler klasörü bulunamadı. TEFAS dosyasının klasörünü yazın "
                      "(boş = yalnızca data\\fonlar): ")
        if metin and Path(metin.strip('"')).is_dir():
            print(f"İndirilenler klasörü (kullanıcı): {metin}")
            return Path(metin.strip('"'))
        if metin:
            print("Klasör bulunamadı; yalnızca data\\fonlar aranacak.")
        return None

    def aday_sec(self, adaylar):
        """Kullanıcıya önerilen adayı tam okur (td.tefas_oku); onay, numara ya da yol alır. (yol, dosya) ya da None."""
        if adaylar:
            print("Başlığı TEFAS biçimine uyan dosyalar (en yeni dışa aktarım önce):")
            for i, a in enumerate(adaylar, start=1):
                print(f"  {i}) {a.yol.name} | dışa aktarım {a.disa_aktarim:%Y-%m-%d %H:%M} | değişme "
                      f"{datetime.fromtimestamp(a.degisme):%Y-%m-%d %H:%M} | {boyut_metni(a.boyut)}\n     {a.yol}")
        else:
            print("Başlığı TEFAS biçimine uyan .csv dosyası bulunamadı.")
        secim = adaylar[0].yol if adaylar else None
        while True:
            if secim is not None:
                try:
                    dosya = td.tefas_oku(str(secim))
                except td.TefasDosyaHatasi as hata:
                    print(f"[HATA] {secim.name}: {hata}")
                else:
                    tarihler = sorted({s.tarih for s in dosya.satirlar})
                    print(f"Önerilen: {secim}\n  tarih aralığı {tarihler[0]} - {tarihler[-1]}, dışa aktarım "
                          f"{dosya.disa_aktarim.replace('T', ' ')}")
                    cevap = girdi("Enter = bu dosya, numara = listeden başka dosya, yol = başka dosya, "
                                  "atla = TEFAS'ı geç: ")
                    if not cevap:
                        return secim, dosya
                    secim = None
                    if cevap.lower() == "atla":
                        return None
                    secim = self._secim_coz(cevap, adaylar)
                    continue
            cevap = girdi("Numara ya da dosya yolu yazın (atla = TEFAS'ı geç): ")
            if cevap.lower() in ("atla", ""):
                return None
            secim = self._secim_coz(cevap, adaylar)

    @staticmethod
    def _secim_coz(cevap, adaylar):
        if cevap.isdigit() and 1 <= int(cevap) <= len(adaylar):
            return adaylar[int(cevap) - 1].yol
        yol = Path(cevap.strip('"'))
        if yol.is_file():
            return yol
        print("  Listede böyle bir numara ya da böyle bir dosya yok.")
        return None

    def adim_tefas_kuru(self):
        if self.tefas_dosyasi is None:
            self.kaydet("TEFAS kuru denetim", "atlandı (dosya yok)")
            return
        if onay("Kuru denetim çalışsın mı? (hiçbir şey yazmaz)", ("e", "h")) != "e":
            self.kaydet("TEFAS kuru denetim", "atlandı", f"python fiyat_yukle.py tefas {self.tefas_dosyasi} --kuru")
            return
        self.kuru_kodu = self.alt_komut("fiyat_yukle.py", "tefas", str(self.tefas_dosyasi), "--kuru")
        anlam = {0: "temiz (0)", 3: "uyarı var (3)", 4: "zaten güncel (4)"}
        if self.kuru_kodu in anlam:
            self.kaydet("TEFAS kuru denetim", anlam[self.kuru_kodu])
            return
        print(f"[HATA] Kuru denetim {self.kuru_kodu} koduyla bitti; yükleme önerilmez.")
        self.kaydet("TEFAS kuru denetim", f"hata (çıkış {self.kuru_kodu})",
                    f"python fiyat_yukle.py tefas {self.tefas_dosyasi} --kuru")
        self.hata_sonrasi()

    def adim_tefas_yukle(self):
        if self.kuru_kodu == 4:
            print("Zaten güncel: yazılacak yeni fiyat yok.")
            self.kaydet("TEFAS yükleme", "gerekmedi (zaten güncel)")
            return
        if self.kuru_kodu not in (0, 3):
            self.kaydet("TEFAS yükleme", "atlandı (kuru denetim temiz bitmedi)")
            return
        if self.kuru_kodu == 3:
            print("Kuru çıktısında uyarı var (yukarıdaki 'Uyarı:' satırları).")
            soru = "Uyarı var, yine de yüklensin mi?"
        else:
            soru = "Gerçek yükleme çalışsın mı? (fiyat_yukle ayrıca onay sorar)"
        self.yazan_komut("TEFAS yükleme", soru, "fiyat_yukle.py", ["tefas", str(self.tefas_dosyasi)],
                         f"python fiyat_yukle.py tefas {self.tefas_dosyasi}", sayac=1, izinli=(0, 3, 4))

    def fiyat_girisleri(self, ad, elde):
        for kod, birim, fiyat in elde:
            son = f"son fiyat {vt.fiyat_metin(fiyat['fiyat_e8'])} TL / {birim}, {fiyat['tarih']}" if fiyat else \
                "fiyat yok"
            print(f"\n{kod}: {son}")
            self.yazan_komut(f"{ad} {kod}", f"{kod} fiyatı girilsin mi? (listede {kod} seçilir)", "islem_ekle.py",
                             ["fiyat"], "aylik.cmd fiyat", sayac=1)

    def adim_metal(self):
        elde = self.elde_olanlar("metal")
        if not elde:
            self.kaydet("Metal fiyatları", "elde metal yok")
            return
        print(ELLE_FIYAT_TARIHI)
        print(GECE_MAKASI)
        print(METAL_FIYATI)
        print(SAYI_HATIRLATMA)
        self.fiyat_girisleri("Fiyat", elde)

    def binance_var_mi(self):
        """fiyat_yukle.py'de binance alt komutu var mı: '-h' 0 dönerse var (argparse yoksa 2 döner)."""
        return self.alt_komut_sessiz("fiyat_yukle.py", "binance", "-h") == 0

    def alt_komut_sessiz(self, betik, *argumanlar):
        return surec_calistir([sys.executable, str(KOK / betik), "--veritabani", str(self.vt_yolu), *argumanlar],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def adim_coin(self):
        elde = self.elde_olanlar("kripto")
        if not elde:
            self.kaydet("Coin fiyatları", "elde coin yok")
            return
        if self.binance_var_mi():
            print("Binance yükleyicisi bulundu: README 'Fiyat yükleme' bölümündeki Binance adımlarıyla yükleyin; "
                  "bulunamayan coin için aşağıdaki elle girişi kullanın.")
        print("Tarih: fiyatı gördüğünüz gün (varsayılan bugün); geçmiş tarihe yazmayın.")
        print(SAYI_HATIRLATMA)
        self.fiyat_girisleri("Fiyat", elde)

    def eski_fiyatlar(self):
        """Bugün miktarı olan ve fiyatı 5 iş gününden eski (ya da hiç olmayan) varlıklar."""
        with okuma(self.vt_yolu) as b:
            d = pdurum.durum_hesapla(b, self.bugun.isoformat())
        sonuc = {}
        for h in d["hesaplar"]:
            if h["varlik_tur"] == "tl" or h["miktar_e8"] == 0 or h["varlik"] in sonuc:
                continue
            if h["fiyat"] is None:
                sonuc[h["varlik"]] = "fiyat yok"
                continue
            gun = pdurum.is_gunu_farki(date.fromisoformat(h["fiyat"]["tarih"]), self.bugun)
            if gun > pdurum.FIYAT_TAZELIK_ESIGI_IS_GUNU:
                sonuc[h["varlik"]] = f"{h['fiyat']['tarih']}, {gun} iş günü"
        return sonuc

    def adim_durum(self):
        eski = self.eski_fiyatlar()
        if eski:
            print(f"Fiyatı {pdurum.FIYAT_TAZELIK_ESIGI_IS_GUNU} iş gününden eski ya da olmayan varlıklar:")
            for kod, metin in eski.items():
                print(f"  {kod}: {metin}")
        else:
            print("Elde olan bütün varlıkların fiyatı güncel.")
        if onay("Durum raporu gösterilsin mi?", ("e", "h")) != "e":
            self.kaydet("Durum raporu", f"gösterilmedi; eski fiyat {len(eski)}")
            return
        kod = self.alt_komut("portfoy_durum.py")
        if kod != 0:
            self.kaydet("Durum raporu", f"hata (çıkış {kod})", "python portfoy_durum.py")
            self.hata_sonrasi()
            return
        self.kaydet("Durum raporu", f"gösterildi; eski fiyat {len(eski)}")

    def adim_yeni_para(self):
        if onay("Yeni para hesabı yapılsın mı? (hesaptır, tavsiye değil)", ("e", "h")) != "e":
            self.kaydet("Yeni para hesabı", "yapılmadı")
            return
        while True:
            metin = girdi("Yeni para tutarı (TL, ör. 20000; boş = vazgeç): ")
            if not metin:
                self.kaydet("Yeni para hesabı", "yapılmadı")
                return
            try:
                kurus = vt.tutar_coz(metin)
            except vt.GirdiHatasi as hata:
                print(f"  {hata}")
                continue
            if kurus > 0:
                break
            print("  Sıfırdan büyük olmalı.")
        kod = self.alt_komut("portfoy_durum.py", "--yeni-para", girdi_bicimi(kurus))
        if kod != 0:
            self.kaydet("Yeni para hesabı", f"hata (çıkış {kod})", "python portfoy_durum.py --yeni-para <tutar>")
            self.hata_sonrasi()
            return
        print(ALIM_KOMUTLARI)
        self.kaydet("Yeni para hesabı", "gösterildi")

    def yedek_taramasi(self):
        """Yedek klasörlerindeki desene uyan .ptyedek dosyaları: {yol: (boyut, değişme)}. Dosyalar açılmaz."""
        sonuc = {}
        for klasor in self.yedek_klasorleri():
            try:
                girdiler = list(os.scandir(klasor))
            except OSError:
                continue
            for g in girdiler:
                if yo.DOSYA_DESENI.match(g.name) and g.is_file():
                    bilgi = g.stat()
                    sonuc[Path(g.path)] = (bilgi.st_size, bilgi.st_mtime_ns)
        return sonuc

    def adim_yedek(self):
        print("Yedek klasörleri (config.py YEDEK_KLASORLERI; varsayılan OneDrive içinde PiyasaTarayiciYedek, "
              "config_yerel.py ile değiştirilebilir):")
        for klasor in self.yedek_klasorleri():
            print(f"  {klasor}")
        once = self.yedek_taramasi()
        cevap = onay("Yedek alınsın mı? (parola iki kez sorulur)")
        if cevap == "h":
            raise Durdur("yedek: 'h'")
        if cevap == "atla":
            self.kaydet("Yedek", "atlandı", "python yedek_al.py")
            return
        kod = self.alt_komut("yedek_al.py")
        sonra = self.yedek_taramasi()
        yeniler = sorted(y for y, bilgi in sonra.items() if once.get(y) != bilgi)
        for yol in yeniler:
            boyut, zaman = sonra[yol]
            print(f"Yeni yedek: {yol}\n  {boyut_metni(boyut)}, {datetime.fromtimestamp(zaman / 1e9):%Y-%m-%d %H:%M}")
        if kod != 0:
            self.kaydet("Yedek", f"hata (çıkış {kod})", "python yedek_al.py")
            self.hata_sonrasi()
            return
        if not yeniler:
            print("Yeni yedek dosyası bulunamadı.")
            self.kaydet("Yedek", "yeni dosya bulunamadı", "python yedek_al.py")
            return
        self.kaydet("Yedek", f"alındı: {yeniler[-1].name}")
        print("Bu dosyayı Google Drive'daki PiyasaTarayiciYedek klasörüne KOPYALAYIN (kesmeyin).")
        if windows_mu():
            if onay("Klasör Explorer'da açılsın mı?", ("e", "h")) == "e":
                # Explorer başarıda da 1 dönebilir; çıkış kodu hata sayılmaz
                surec_calistir(f'"{explorer_yolu()}" /select,"{yeniler[-1]}"')
        else:
            print(f"Klasör: {yeniler[-1].parent}")
        if self.bugun >= PROVA_BASLANGIC and self.bugun.month in PROVA_AYLARI:
            print("Bu ay üç aylık geri yükleme provası ayı: README 'Yedeğin makine dışı kopyası ve geri yükleme "
                  "provası', 3. adım (python yedek_geri_yukle.py <dosya> --kontrol).")
        if self.bugun.month == 12:
            print("Aralık: yıllık kontrol listesini gözden geçirin (belgeler/yillik_kontrol_listesi.md, "
                  "oluşturulduysa).")


def prova_yaz(mod):
    print(f"AYLIK RUTİN: PROVA (mod: {mod})")
    print("Hiçbir komut çalıştırılmaz; veritabanı ve klasörler okunmaz, dosya yazılmaz.")
    print("Yazan her adımdan önce onay sorulur: e = çalıştır, atla = geç (sonra yapılacaklara yazılır), "
          "h = dur. Varsayılan h.")
    print('Her alt komuta "--veritabani <veritabanı yolu>" eklenir.\n')
    pdurum.tablo_yaz(["#", "Adım", "Komut", "Yazar mı"],
                     [[i, a.ad, a.komut, a.yazar] for i, a in enumerate(mod_adimlari(mod))], sola=(1, 2, 3))
    print("\nSonunda kapanış özeti yalnızca ekrana yazılır. Durunca kalan adımların komutları yazılır.")


def main(argv=None):
    """Sihirbazı çalıştırır; çıkış kodu: 0 tamam, 1 durdu ya da hata. argv yalnızca testte verilir."""
    ayr = argparse.ArgumentParser(description="Aylık rutin sihirbazı (yazmaları mevcut komutlar onayla yapar).")
    ayr.add_argument("mod", nargs="?", default=AY_SONU, choices=MODLAR, help="ay-sonu (varsayılan), on-bes, fiyat")
    ayr.add_argument("--prova", action="store_true", help="hiçbir şey çalıştırmadan adımları ve komutları yazar")
    ayr.add_argument("--veritabani", default=config.VERITABANI_YOLU, help="veritabanı dosyası")
    secenekler = ayr.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if secenekler.prova:
        prova_yaz(secenekler.mod)
        return 0
    if not terminal_var():
        print("Bu sihirbaz gerçek bir terminal ister (onay ve parola soruları). PowerShell'de ya da aylik.cmd ile "
              "çalıştırın.")
        return 1
    yol = Path(secenekler.veritabani)
    try:
        return Sihirbaz(secenekler.mod, yol if yol.is_absolute() else KOK / yol).calistir()
    except KeyboardInterrupt:  # durma özeti yazılırken gelen ikinci Ctrl+C
        print("\nDurduruldu. Girilen kayıtlar geri alınmaz.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
