"""aylik.py sihirbazı.

Gerçek alt süreç hiç açılmaz: subprocess.Popen her testte taklit edilir (alt süreç config'i yeniden yükler ve
gerçek veritabanını görürdü). Veritabanı tmp_path içinde, uydurma hesap (aaa_vadesiz, bbb_vadesiz), coin (AAA,
BBB) ve tutarlarla kurulur. İndirilenler, data\\fonlar ve yedek klasörleri geçici klasörlere yönlendirilir;
Windows bilinen klasör çağrısı ve Explorer taklit edilir, gerçek Downloads'a bakılmaz.
"""

import builtins
import io
import os
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path, PureWindowsPath

import pytest

import aylik
import config
import conftest
import islem_ekle
import portfoy_kayit as pk
import veritabani as vt
from portfoy_kayit import Bacak

BUGUN = date(2026, 11, 30)
UYDURMA = Path(conftest.KOK) / "tests" / "veri" / "tefas_uydurma.csv"
KBM = vt.KURUS_BASINA_MIKTAR
E8 = 10**8


def tl(lira):
    return lira * 100 * KBM


# ---------------------------------------------------------------------------
# Taklitler
# ---------------------------------------------------------------------------


class SahteSurec:
    def __init__(self, kod, kesinti=0):
        self.kod = kod
        self.kesinti = kesinti
        self.bekleme = 0

    def wait(self):
        self.bekleme += 1
        if self.kesinti:
            self.kesinti -= 1
            raise KeyboardInterrupt
        return self.kod


def anahtar(argv):
    """Çağrıyı tanıyan kısa anahtar: ('islem_ekle.py', 'yatir'), ('fiyat_yukle.py', 'tefas', '--kuru') ..."""
    if isinstance(argv, str):
        return ("explorer",)
    betik, geri = Path(argv[1]).name, argv[4:]
    if betik == "fiyat_yukle.py":
        if geri[0] == "tefas":
            return (betik, "tefas", "--kuru" if "--kuru" in geri else "gercek")
        return (betik, *geri)
    if betik == "portfoy_durum.py":
        return (betik, "--yeni-para" if "--yeni-para" in geri else "durum")
    if betik == "yedek_al.py":
        return (betik,)
    return (betik, geri[0])


class Komutlar:
    """subprocess.Popen taklidi: çağrıları kaydeder; tepkiler anahtara göre çıkış kodu ya da fonksiyon."""

    def __init__(self):
        self.cagrilar = []
        self.tepkiler = {}
        self.surecler = []

    def __call__(self, argv, **ek):
        self.cagrilar.append((argv, ek))
        tepki = self.tepkiler.get(anahtar(argv), 0)
        kesinti = 0
        if isinstance(tepki, tuple):
            tepki, kesinti = tepki
        kod = tepki(argv) if callable(tepki) else tepki
        surec = SahteSurec(kod, kesinti)
        self.surecler.append(surec)
        return surec

    def anahtarlar(self):
        return [anahtar(a) for a, _ in self.cagrilar]


class Girdiler:
    def __init__(self, cevaplar):
        self.cevaplar = list(cevaplar)
        self.sorular = []

    def __call__(self, soru=""):
        self.sorular.append(soru)
        if not self.cevaplar:
            raise AssertionError(f"beklenmeyen soru: {soru}")
        cevap = self.cevaplar.pop(0)
        if isinstance(cevap, type) and issubclass(cevap, BaseException):
            raise cevap
        return cevap


@pytest.fixture
def ortam(tmp_path, monkeypatch):
    """Klasörleri geçici yollara çevirir, ortam fonksiyonlarını taklit eder, Popen'i değiştirir."""
    klasorler = {ad: tmp_path / ad for ad in ("fonlar", "ev", "yedek", "indir")}
    klasorler["yedek"].mkdir()
    monkeypatch.setattr(aylik, "FON_KLASORU", klasorler["fonlar"])
    monkeypatch.setattr(aylik, "ev_klasoru", lambda: klasorler["ev"])
    monkeypatch.setattr(aylik, "_windows_indirilenler", lambda: (None, "taklit"))
    monkeypatch.setattr(aylik, "windows_mu", lambda: False)
    monkeypatch.setattr(aylik, "terminal_var", lambda: True)
    monkeypatch.setattr(aylik, "venv_sorunu", lambda: None)
    monkeypatch.setattr(aylik, "bugun", lambda: BUGUN)
    monkeypatch.setattr(config, "YEDEK_KLASORLERI", [str(klasorler["yedek"])])
    monkeypatch.setattr(config, "INDIRILENLER_KLASORU", None, raising=False)
    komutlar = Komutlar()
    monkeypatch.setattr(aylik.subprocess, "Popen", komutlar)
    klasorler["komutlar"] = komutlar
    return klasorler


@pytest.fixture
def yol(tmp_path):
    """Uydurma senaryo: iki vadesiz hesap, dolmuş bir vade, altın, fon (TMG), coin AAA (BBB elde yok)."""
    yol = str(tmp_path / "t.db")
    vt.kur(yol)
    b = vt.baglan(yol)
    try:
        pk.kurum_ekle(b, "banka_a", "Banka A")
        pk.varlik_ekle(b, "AAA", "Uydurma coin A", "kripto", "adet")
        pk.varlik_ekle(b, "BBB", "Uydurma coin B", "kripto", "adet")
        for kod, varlik, kova, tur in [("aaa_vadesiz", "TL", None, "vadesiz"), ("bbb_vadesiz", "TL", None, "vadesiz"),
                                       ("ccc_katilma", "TL", "ACIL", "katilma"),
                                       ("a_altin", "gram_altin", "PLAN_DISI", "altin_hesabi"),
                                       ("a_fon", "TMG", "PLAN_DISI", "fon"), ("a_coin", "AAA", "PLAN_DISI", "kripto"),
                                       ("b_coin", "BBB", "PLAN_DISI", "kripto")]:
            pk.hesap_ekle(b, kod, "banka_a", varlik, kova, tur, "2026-10-01", bugun=BUGUN)
        pk.islem_kaydet(b, "2026-10-01", "ACILIS", [
            Bacak("aaa_vadesiz", tl(10_000)), Bacak("bbb_vadesiz", tl(5_000)), Bacak("ccc_katilma", tl(20_000)),
            Bacak("a_altin", 10 * E8), Bacak("a_fon", 100 * E8), Bacak("a_coin", 2 * E8)], bugun=BUGUN)
        pk.vade_ac(b, "ccc_katilma", "2026-10-01", "2026-11-20", 2_000_000, bugun=BUGUN)
        for kod in ("gram_altin", "TMG", "AAA"):
            pk.fiyat_ekle(b, kod, "2026-11-03", 100 * E8, bugun=BUGUN)
    finally:
        b.close()
    return yol


def yaz(yol, islev):
    b = vt.baglan(yol)
    try:
        islev(b)
    finally:
        b.close()


def yatir_yazar(argv):
    yaz(argv[3], lambda b: pk.islem_kaydet(b, "2026-11-15", "YATIRMA", [Bacak("aaa_vadesiz", tl(1_000))],
                                           "duzenli_birikim", bugun=BUGUN))
    return 0


def cek_yazar(lira):
    def islev(argv):
        yaz(argv[3], lambda b: pk.islem_kaydet(b, "2026-11-30", "CEKME", [Bacak("aaa_vadesiz", -tl(lira))],
                                               "kendi_kararim", bugun=BUGUN))
        return 0
    return islev


def fiyat_yazar(argv):
    yaz(argv[3], lambda b: pk.fiyat_ekle(b, "AAA", "2026-11-30", 110 * E8, bugun=BUGUN))
    return 0


def yedek_yazar(klasor, adlar=("portfoy_20261130_120000.ptyedek",)):
    def islev(_argv):
        for ad in adlar:  # os düzeyinde yazılır: builtins.open casusuna girmesin
            fd = os.open(klasor / ad, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            os.write(fd, b"uydurma")
            os.close(fd)
        return 0
    return islev


def calistir(argv, cevaplar, monkeypatch):
    girdiler = Girdiler(cevaplar)
    monkeypatch.setattr(builtins, "input", girdiler)
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        kod = aylik.main(argv)
    return kod, cikti.getvalue(), girdiler


def sihirbaz(yol, mod=aylik.AY_SONU):
    return aylik.Sihirbaz(mod, yol)


def adim_calistir(sh, kod, cevaplar, monkeypatch):
    """Tek adımı çalıştırır; (ekran, girdiler, durdu mu) döndürür."""
    girdiler = Girdiler(cevaplar)
    monkeypatch.setattr(builtins, "input", girdiler)
    cikti = io.StringIO()
    durdu = False
    with redirect_stdout(cikti):
        try:
            getattr(sh, f"adim_{kod}")()
        except aylik.Durdur:
            durdu = True
    assert not girdiler.cevaplar, f"kullanılmayan cevaplar: {girdiler.cevaplar}"
    return cikti.getvalue(), girdiler, durdu


def dokum(yol):
    b = vt.baglan(yol)
    try:
        return list(b.iterdump())
    finally:
        b.close()


def indirilenlere_koy(ortam, ad="TEFAS_indirilen.csv", veri=None):
    klasor = ortam["ev"] / "Downloads"
    klasor.mkdir(parents=True, exist_ok=True)
    hedef = klasor / ad
    hedef.write_bytes(UYDURMA.read_bytes() if veri is None else veri)
    return hedef


def disa_aktarim(zaman):
    return UYDURMA.read_bytes().replace(b"05.10.2026 18:30:00", zaman.encode())


TAM_CEVAPLAR = [
    "e", "h",               # gelir, başka gelir yok
    "e",                    # kâr payı (vade 1)
    "10000", "e", "5000",   # mutabakat: aaa fark 1000 -> çekme; bbb eşleşti
    "", "e",                # TEFAS: önerilen dosya, kopya
    "e", "e",               # kuru, gerçek
    "e", "e",               # gram_altin, AAA
    "e",                    # durum raporu
    "e", "20000",           # yeni para
    "e",                    # yedek
]


def tam_tepkiler(ortam):
    ortam["komutlar"].tepkiler.update({
        ("islem_ekle.py", "yatir"): yatir_yazar,
        ("islem_ekle.py", "cek"): cek_yazar(1_000),
        ("fiyat_yukle.py", "binance", "-h"): 2,
        ("yedek_al.py",): yedek_yazar(ortam["yedek"]),
    })


# ---------------------------------------------------------------------------
# 1, 13, 15: tam ay sonu akışı
# ---------------------------------------------------------------------------


def test_ay_sonu_sirasi_ve_komut_bicimi(yol, ortam, monkeypatch):
    tam_tepkiler(ortam)
    indirilenlere_koy(ortam)
    kod, cikti, _ = calistir(["--veritabani", yol], TAM_CEVAPLAR, monkeypatch)
    assert kod == 0, cikti
    assert ortam["komutlar"].anahtarlar() == [
        ("islem_ekle.py", "yatir"), ("islem_ekle.py", "kar-payi"), ("islem_ekle.py", "cek"),
        ("fiyat_yukle.py", "tefas", "--kuru"), ("fiyat_yukle.py", "tefas", "gercek"),
        ("islem_ekle.py", "fiyat"), ("fiyat_yukle.py", "binance", "-h"), ("islem_ekle.py", "fiyat"),
        ("portfoy_durum.py", "durum"), ("portfoy_durum.py", "--yeni-para"), ("yedek_al.py",),
    ]
    for argv, ek in ortam["komutlar"].cagrilar:
        assert argv[0] == sys.executable and argv[2:4] == ["--veritabani", yol]
        assert Path(argv[1]).parent == aylik.KOK
        assert "shell" not in ek and ek.get("cwd") == aylik.KOK
    yeni_para = [a for a, _ in ortam["komutlar"].cagrilar if "--yeni-para" in a][0]
    assert yeni_para[-1] == "20000"
    assert (ortam["fonlar"] / "tefas_2026_10.csv").read_bytes() == UYDURMA.read_bytes()
    for parca in ["Gelir", "yazıldı", "Kâr payı (vade 1)", "yazılmadı (onay verilmedi ya da vazgeçildi)",
                  "Mutabakat aaa_vadesiz", "Mutabakat bbb_vadesiz", "eşleşti", "kopyalandı: tefas_2026_10.csv",
                  "temiz (0)", "alındı: portfoy_20261130_120000.ptyedek", "KAPANIŞ ÖZETİ",
                  aylik.GELIR_METNI, aylik.ELLE_FIYAT_TARIHI, aylik.SAYI_HATIRLATMA, aylik.ALIM_KOMUTLARI,
                  "Fark (sistem − banka): 1.000,00 TL", "tutar 1000 yazın", "kalan fark (sistem − banka) 0,00 TL"]:
        assert parca in cikti, parca
    assert "Binance yükleyicisi bulundu" not in cikti
    assert "BBB" not in cikti  # elde olmayan coin sorulmaz


def test_dosya_acma_casusu(yol, ortam, monkeypatch):
    """15: .env, config_yerel.py ve .ptyedek hiç açılmaz; İndirilenler'de yalnızca .csv açılır ve seçilmeyen
    adayın yalnızca başı (BAS_BAYT) okunur."""
    tam_tepkiler(ortam)
    secilen = indirilenlere_koy(ortam, "yeni.csv", disa_aktarim("06.10.2026 09:00:00"))
    eski = indirilenlere_koy(ortam, "eski.csv")
    (ortam["ev"] / "Downloads" / "notlar.txt").write_bytes(b"x")
    (ortam["ev"] / "Downloads" / "banka.csv").write_bytes(b"Tarih;Tutar\n" * 1000)
    acilanlar = []
    gercek_open = builtins.open

    class Izleyici:
        def __init__(self, dosya, kayit):
            self._dosya, self._kayit = dosya, kayit

        def read(self, n=-1):
            self._kayit.append(n)
            return self._dosya.read(n)

        def __getattr__(self, ad):
            return getattr(self._dosya, ad)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._dosya.close()

    def casus(dosya, mod="r", *a, **k):
        kayit = []
        acilanlar.append((Path(dosya).resolve(), mod, kayit))
        return Izleyici(gercek_open(dosya, mod, *a, **k), kayit)

    monkeypatch.setattr(builtins, "open", casus)
    kod, cikti, _ = calistir(["--veritabani", yol], TAM_CEVAPLAR, monkeypatch)
    monkeypatch.setattr(builtins, "open", gercek_open)
    assert kod == 0, cikti
    assert acilanlar
    for p, _, _ in acilanlar:
        assert p.name != ".env" and not p.name.startswith(".env.") and p.name != "config_yerel.py"
        assert p.suffix != ".ptyedek"
    indir = (ortam["ev"] / "Downloads").resolve()
    for p, mod, kayit in acilanlar:
        if p.parent == indir:
            assert p.suffix == ".csv" and "w" not in mod and "x" not in mod
            if p in (eski.resolve(), (indir / "banka.csv")):
                assert kayit == [aylik.BAS_BAYT], (p.name, kayit)
    assert any(p == secilen.resolve() and kayit == [-1] for p, _, kayit in acilanlar)


def test_kaynak_kod_denetimi():
    """13 ve 15'in eki: shell=True, .env ve config_yerel içe aktarması yok; yazma bağlantısı (vt.baglan) yok."""
    kaynak = Path(aylik.__file__).read_text(encoding="utf-8")
    for yasak in ("shell=True", '".env"', "import config_yerel", "vt.baglan", "dotenv", "requests", "urllib",
                  "socket", "executescript", ".commit("):
        assert yasak not in kaynak, yasak


# ---------------------------------------------------------------------------
# 2, 3, 8: onay, atla, durma, modlar
# ---------------------------------------------------------------------------


def test_atla_komut_cagirmaz_ve_sonra_satiri_yazar(yol, ortam, monkeypatch):
    kod, cikti, _ = calistir(["on-bes", "--veritabani", yol], ["atla", "h", "atla"], monkeypatch)
    assert kod == 0, cikti
    assert ortam["komutlar"].cagrilar == []
    assert "Sonra çalıştırılacaklar:" in cikti
    assert "  python islem_ekle.py yatir" in cikti and "  python yedek_al.py" in cikti


@pytest.mark.parametrize("cevap", ["h", "", "hayır"])
def test_h_ya_da_bos_cevap_durdurur_ve_kalan_komutlari_yazar(yol, ortam, monkeypatch, cevap):
    kod, cikti, _ = calistir(["--veritabani", yol], [cevap], monkeypatch)
    assert kod == 1
    assert ortam["komutlar"].cagrilar == []
    assert "DURDU: 1) Gelir" in cikti
    for satir in ["  Gelir: python islem_ekle.py yatir", "  Metal fiyatları: python islem_ekle.py fiyat",
                  "  Şifreli yedek: python yedek_al.py", "Sihirbazla devam: aylik.cmd\n"]:
        assert satir in cikti, satir


def test_durma_fiyat_adimlarinda_fiyat_modunu_onerir(yol, ortam, monkeypatch):
    """K12: kalan adımlar yalnızca fiyat/durum/yedekse devam modu 'aylik.cmd fiyat'."""
    sh = sihirbaz(yol)
    assert sh.devam_komutu(["metal", "coin", "durum", "yeni_para", "yedek"]) == "aylik.cmd fiyat"
    assert sh.devam_komutu(["tefas_kuru", "metal"]) == "aylik.cmd"
    assert sihirbaz(yol, aylik.ON_BES).devam_komutu(["yedek"]) == "aylik.cmd on-bes"


def test_ctrl_c_alt_surec_beklenir_sonra_durur(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("islem_ekle.py", "yatir")] = (0, 1)  # ilk wait'te Ctrl+C
    kod, cikti, _ = calistir(["on-bes", "--veritabani", yol], ["e"], monkeypatch)
    assert kod == 1 and "DURDU: 1) Gelir" in cikti and "Sihirbazla devam: aylik.cmd on-bes" in cikti
    assert ortam["komutlar"].surecler[0].bekleme == 2  # çocuk öldürülmedi, bitmesi beklendi
    assert len(ortam["komutlar"].cagrilar) == 1


def test_eof_soruda_durur(yol, ortam, monkeypatch):
    kod, cikti, _ = calistir(["fiyat", "--veritabani", yol], [EOFError], monkeypatch)
    assert kod == 1 and "DURDU: 1) Metal fiyatları" in cikti and ortam["komutlar"].cagrilar == []


def test_durma_ozeti_sirasinda_ikinci_ctrl_c(yol, ortam, monkeypatch):
    def kesik(_self):
        raise KeyboardInterrupt

    monkeypatch.setattr(aylik.Sihirbaz, "calistir", kesik)
    kod, cikti, _ = calistir(["fiyat", "--veritabani", yol], [], monkeypatch)
    assert kod == 1 and "Durduruldu." in cikti


def test_ctrl_c_soruda_durur(yol, ortam, monkeypatch):
    kod, cikti, _ = calistir(["fiyat", "--veritabani", yol], [KeyboardInterrupt], monkeypatch)
    assert kod == 1 and "DURDU: 1) Metal fiyatları" in cikti and ortam["komutlar"].cagrilar == []


@pytest.mark.parametrize("devam, beklenen", [("hayır", 1), ("Devam", 1), ("devam", 2)])
def test_alt_komut_hatasinda_yalniz_devam_ile_gecilir(yol, ortam, monkeypatch, devam, beklenen):
    ortam["komutlar"].tepkiler[("islem_ekle.py", "fiyat")] = 1
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "binance", "-h")] = 2
    cevaplar = ["e", devam] + (["e", devam, "h", "atla"] if devam == "devam" else [])
    kod, cikti, _ = calistir(["fiyat", "--veritabani", yol], cevaplar, monkeypatch)
    assert kod == 1
    assert [k for k in ortam["komutlar"].anahtarlar() if k == ("islem_ekle.py", "fiyat")] == \
        [("islem_ekle.py", "fiyat")] * beklenen
    assert "[HATA] Komut 1 çıkış koduyla bitti." in cikti


def test_mod_adimlari():
    kodlar = {m: [a.kod for a in aylik.mod_adimlari(m)] for m in aylik.MODLAR}
    assert kodlar[aylik.AY_SONU] == ["on_kontrol", "gelir", "kar_payi", "girisler", "mutabakat", "tefas_dosya",
                                     "tefas_kuru", "tefas_yukle", "metal", "coin", "durum", "yeni_para", "yedek"]
    assert kodlar[aylik.ON_BES] == ["on_kontrol", "gelir", "girisler", "durum", "yedek"]
    assert kodlar[aylik.FIYAT] == ["on_kontrol", "metal", "coin", "durum", "yedek"]
    assert aylik.COIN_ADIMI in aylik.ADIMLAR and sum(a.kod == "coin" for a in aylik.ADIMLAR) == 1


def test_on_bes_ve_fiyat_modlarinin_cagirdiklari(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = yedek_yazar(ortam["yedek"])
    kod, cikti, _ = calistir(["on-bes", "--veritabani", yol], ["e", "h", "e", "e"], monkeypatch)
    assert kod == 0, cikti
    assert ortam["komutlar"].anahtarlar() == [("islem_ekle.py", "yatir"), ("portfoy_durum.py", "durum"),
                                              ("yedek_al.py",)]
    assert "YATIRMA kayıtları:" in cikti and "vadesiz hesap hareketleri" not in cikti
    ortam["komutlar"].cagrilar.clear()
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "binance", "-h")] = 2
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = yedek_yazar(ortam["yedek"], ("portfoy_20261130_130000.ptyedek",))
    kod, cikti, _ = calistir(["fiyat", "--veritabani", yol], ["e", "e", "e", "e"], monkeypatch)
    assert kod == 0, cikti
    assert ortam["komutlar"].anahtarlar() == [("islem_ekle.py", "fiyat"), ("fiyat_yukle.py", "binance", "-h"),
                                              ("islem_ekle.py", "fiyat"), ("portfoy_durum.py", "durum"),
                                              ("yedek_al.py",)]


# ---------------------------------------------------------------------------
# 9, 10: terminal ve prova
# ---------------------------------------------------------------------------


def test_terminal_yoksa_baslamaz(yol, ortam, monkeypatch):
    monkeypatch.setattr(aylik, "terminal_var", lambda: False)
    kod, cikti, girdiler = calistir(["--veritabani", yol], [], monkeypatch)
    assert kod == 1 and "gerçek bir terminal" in cikti
    assert ortam["komutlar"].cagrilar == [] and girdiler.sorular == []


@pytest.mark.parametrize("mod", aylik.MODLAR)
def test_prova_hicbir_sey_calistirmaz(tmp_path, ortam, monkeypatch, mod):
    monkeypatch.setattr(aylik, "terminal_var", lambda: False)
    indirilenlere_koy(ortam)
    once = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    kod, cikti, girdiler = calistir([mod, "--prova", "--veritabani", str(tmp_path / "yok.db")], [], monkeypatch)
    assert kod == 0
    assert ortam["komutlar"].cagrilar == [] and girdiler.sorular == []
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == once
    assert f"PROVA (mod: {mod})" in cikti and "yok.db" not in cikti
    for adim in aylik.mod_adimlari(mod):
        assert adim.ad in cikti and adim.komut in cikti


# ---------------------------------------------------------------------------
# Ön kontrol
# ---------------------------------------------------------------------------


def test_on_kontrol_venv_ve_veritabani(yol, tmp_path, ortam, monkeypatch):
    monkeypatch.setattr(aylik, "venv_sorunu", lambda: "Sanal ortam etkin değil.")
    cikti, _, durdu = adim_calistir(sihirbaz(yol), "on_kontrol", [], monkeypatch)
    assert durdu and "Sanal ortam etkin değil." in cikti
    monkeypatch.setattr(aylik, "venv_sorunu", lambda: None)
    cikti, _, durdu = adim_calistir(sihirbaz(str(tmp_path / "yok.db")), "on_kontrol", [], monkeypatch)
    assert durdu and "Veritabanı bulunamadı" in cikti
    eski = str(tmp_path / "eski.db")
    vt.kur(eski, hedef_surum=2)
    cikti, _, durdu = adim_calistir(sihirbaz(eski), "on_kontrol", [], monkeypatch)
    assert durdu and f"şema sürümü 2, beklenen {vt.SEMA_SURUMU}" in cikti
    sh = sihirbaz(yol)
    cikti, _, durdu = adim_calistir(sh, "on_kontrol", [], monkeypatch)
    assert not durdu and "Son yedek: bulunamadı." in cikti
    assert "Vade 1: ccc_katilma, 2026-10-01 - 2026-11-20 (doldu, kâr payı girilmemiş)" in cikti
    assert [v["id"] for v in sh.dolan_vadeler] == [1]


def test_venv_sorunu_gercek_fonksiyon(monkeypatch):
    monkeypatch.setattr(aylik.sys, "prefix", aylik.sys.base_prefix)
    assert aylik.venv_sorunu() == "Sanal ortam etkin değil."
    monkeypatch.setattr(aylik.sys, "prefix", str(aylik.KOK / "baska_venv"))
    assert "projenin .venv" in aylik.venv_sorunu()
    monkeypatch.setattr(aylik.sys, "prefix", str(aylik.KOK / ".venv"))
    assert aylik.venv_sorunu() is None


def test_okuma_baglantisi_salt_okuma(yol):
    """14: okuma bağlantısında query_only açık; yazma reddedilir."""
    with aylik.okuma(yol) as b:
        assert b.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(Exception, match="readonly"):
            b.execute("DELETE FROM fiyatlar")


def test_sihirbaz_veritabanina_yazmaz(yol, ortam, monkeypatch):
    """14: taklit komutlar yazmazken bütün ay sonu akışında döküm değişmez."""
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "binance", "-h")] = 2
    indirilenlere_koy(ortam)
    once = dokum(yol)
    cevaplar = ["e", "h", "e", "10000", "e", "5000", "", "e", "e", "e", "e", "e", "e", "e", "20000", "e"]
    kod, cikti, _ = calistir(["--veritabani", yol], cevaplar, monkeypatch)
    assert dokum(yol) == once
    assert "Gelir" in cikti and "yazılmadı (onay verilmedi ya da vazgeçildi)" in cikti


# ---------------------------------------------------------------------------
# 4: TEFAS kuru kodları (D3) ve sihirbazın tepkisi
# ---------------------------------------------------------------------------


@pytest.fixture
def tefas_sh(yol, ortam):
    sh = sihirbaz(yol)
    sh.tefas_dosyasi = UYDURMA
    return sh


def test_d3_kuru_0_ayri_onayla_gercek_yukleme(tefas_sh, ortam, monkeypatch):
    cikti, _, _ = adim_calistir(tefas_sh, "tefas_kuru", ["e"], monkeypatch)
    cikti, girdiler, _ = adim_calistir(tefas_sh, "tefas_yukle", ["e"], monkeypatch)
    assert "Gerçek yükleme çalışsın mı?" in girdiler.sorular[0]
    assert ortam["komutlar"].anahtarlar() == [("fiyat_yukle.py", "tefas", "--kuru"),
                                              ("fiyat_yukle.py", "tefas", "gercek")]
    assert tefas_sh.sonuclar[-1][:2] == ("TEFAS yükleme", "yazılmadı (onay verilmedi ya da vazgeçildi)")


def test_d3_kuru_3_uyari_var_yine_de_yukle(tefas_sh, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "--kuru")] = 3
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "gercek")] = 3
    adim_calistir(tefas_sh, "tefas_kuru", ["e"], monkeypatch)
    cikti, girdiler, _ = adim_calistir(tefas_sh, "tefas_yukle", ["atla"], monkeypatch)
    assert "Uyarı var, yine de yüklensin mi? (e/h/atla) [h]" in girdiler.sorular[0]
    assert ("fiyat_yukle.py", "tefas", "gercek") not in ortam["komutlar"].anahtarlar()
    cikti, _, _ = adim_calistir(tefas_sh, "tefas_yukle", ["e"], monkeypatch)
    assert ("fiyat_yukle.py", "tefas", "gercek") in ortam["komutlar"].anahtarlar()
    assert "[HATA]" not in cikti  # gerçek yüklemenin 3 kodu hata değildir


def test_d3_kuru_4_zaten_guncel_gercek_onerilmez(tefas_sh, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "--kuru")] = 4
    adim_calistir(tefas_sh, "tefas_kuru", ["e"], monkeypatch)
    cikti, girdiler, _ = adim_calistir(tefas_sh, "tefas_yukle", [], monkeypatch)
    assert "Zaten güncel" in cikti and girdiler.sorular == []
    assert ortam["komutlar"].anahtarlar() == [("fiyat_yukle.py", "tefas", "--kuru")]


@pytest.mark.parametrize("kuru_kodu", [1, 2])
def test_d3_kuru_hata_gercek_sorulmaz(tefas_sh, ortam, monkeypatch, kuru_kodu):
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "--kuru")] = kuru_kodu
    cikti, _, durdu = adim_calistir(tefas_sh, "tefas_kuru", ["e", "hayır"], monkeypatch)
    assert durdu and f"Kuru denetim {kuru_kodu} koduyla bitti" in cikti
    cikti, girdiler, _ = adim_calistir(tefas_sh, "tefas_yukle", [], monkeypatch)
    assert girdiler.sorular == []
    assert ortam["komutlar"].anahtarlar() == [("fiyat_yukle.py", "tefas", "--kuru")]


def test_d3_gercek_yukleme_yazinca_yazildi(tefas_sh, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "gercek")] = fiyat_yazar
    adim_calistir(tefas_sh, "tefas_kuru", ["e"], monkeypatch)
    adim_calistir(tefas_sh, "tefas_yukle", ["e"], monkeypatch)
    assert tefas_sh.sonuclar[-1][:2] == ("TEFAS yükleme", "yazıldı")


def test_d3_gercek_yukleme_hatasi(tefas_sh, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "tefas", "gercek")] = 1
    adim_calistir(tefas_sh, "tefas_kuru", ["e"], monkeypatch)
    cikti, _, durdu = adim_calistir(tefas_sh, "tefas_yukle", ["e", "x"], monkeypatch)
    assert durdu and tefas_sh.sonuclar[-1][1] == "hata (çıkış 1)"


# ---------------------------------------------------------------------------
# 5, 6: TEFAS dosya seçimi ve kopya
# ---------------------------------------------------------------------------


def test_aday_secimi_disa_aktarim_zamanina_gore(ortam):
    eski = indirilenlere_koy(ortam, "a_eski.csv", disa_aktarim("05.10.2026 18:30:00"))
    yeni = indirilenlere_koy(ortam, "b_yeni.csv", disa_aktarim("06.10.2026 09:00:00"))
    os.utime(yeni, (1_000_000, 1_000_000))  # değişme zamanı eski olsa da dışa aktarım belirler
    indirilenlere_koy(ortam, "c_bozuk.csv", UYDURMA.read_bytes().replace(b"Fon Kodu", b"Fon Kod"))
    indirilenlere_koy(ortam, "d_utf16.csv", UYDURMA.read_bytes().decode("utf-8-sig").encode("utf-16"))
    indirilenlere_koy(ortam, "e_kopya.CSV", disa_aktarim("05.10.2026 18:30:00"))
    indirilenlere_koy(ortam, "f.txt")
    adaylar = aylik.aday_listesi([ortam["ev"] / "Downloads", ortam["fonlar"]])
    assert [a.yol.name for a in adaylar][0] == "b_yeni.csv"
    assert sorted(a.yol.name for a in adaylar) == ["a_eski.csv", "b_yeni.csv", "e_kopya.CSV"]
    assert eski.resolve() in [a.yol for a in adaylar]


def test_bas_dogrula_yalniz_basi_okur_ve_yarim_karakteri_atar(tmp_path):
    uzun = tmp_path / "uzun.csv"
    veri = UYDURMA.read_bytes()
    # Uzun dosya: BAS_BAYT sınırı çok baytlı bir harfin ortasına denk gelebilir
    uzun.write_bytes(veri + ("FFF,ÖĞÜŞİÇ" * 2000).encode("utf-8"))
    assert aylik.bas_dogrula(uzun) is not None
    assert aylik.bas_dogrula(tmp_path / "yok.csv") is None


def test_tefas_dosyasi_kopyalanir_ve_ustune_yazilmaz(yol, ortam, monkeypatch):
    indirilenlere_koy(ortam)
    ortam["fonlar"].mkdir()
    var_olan = ortam["fonlar"] / "tefas_2026_10.csv"
    var_olan.write_bytes(b"baska icerik")
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "tefas_dosya", ["", "e"], monkeypatch)
    assert var_olan.read_bytes() == b"baska icerik"
    assert (ortam["fonlar"] / "tefas_2026_10_2.csv").read_bytes() == UYDURMA.read_bytes()
    assert sh.tefas_dosyasi == ortam["fonlar"] / "tefas_2026_10_2.csv"
    assert "tarih aralığı 2026-10-01 - 2026-10-05" in cikti


def test_ayni_dosya_yeniden_kopyalanmaz(yol, ortam, monkeypatch):
    indirilenlere_koy(ortam)
    ortam["fonlar"].mkdir()
    hedef = ortam["fonlar"] / "tefas_2026_10.csv"
    hedef.write_bytes(UYDURMA.read_bytes())
    os.utime(hedef, (1_000_000, 1_000_000))
    sh = sihirbaz(yol)
    # İki aday aynı dışa aktarımda: daha yeni değişme zamanlı (İndirilenler'deki) önerilir
    cikti, girdiler, _ = adim_calistir(sh, "tefas_dosya", ["", "e"], monkeypatch)
    assert "Aynı dosya zaten kopyalanmış" in girdiler.sorular[-1]
    assert sorted(p.name for p in ortam["fonlar"].iterdir()) == ["tefas_2026_10.csv"]
    assert sh.tefas_dosyasi == hedef


def test_fonlar_klasorundeki_dosya_kopyalanmaz(yol, ortam, monkeypatch):
    ortam["fonlar"].mkdir()
    (ortam["fonlar"] / "tefas_2026_10.csv").write_bytes(UYDURMA.read_bytes())
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "tefas_dosya", ["", ""], monkeypatch)  # Downloads yok: klasör sorulur, boş
    assert "zaten data\\fonlar içinde" in cikti and sh.tefas_dosyasi.name == "tefas_2026_10.csv"


def test_tefas_kopya_reddi_ve_atla(yol, ortam, monkeypatch):
    indirilenlere_koy(ortam)
    cikti, _, durdu = adim_calistir(sihirbaz(yol), "tefas_dosya", ["", "h"], monkeypatch)
    assert durdu and not ortam["fonlar"].exists()
    sh = sihirbaz(yol)
    adim_calistir(sh, "tefas_dosya", ["", "atla"], monkeypatch)
    assert not ortam["fonlar"].exists() and sh.tefas_dosyasi is None
    assert sh.sonuclar[-1][1] == "atlandı"


def test_bozuk_onerilen_dosyada_baska_secilir(yol, ortam, monkeypatch):
    bozuk = UYDURMA.read_bytes().replace(b"Toplam Kay\xc4\xb1t Say\xc4\xb1s\xc4\xb1:,9", "Toplam Kayıt Sayısı:,8".encode())
    indirilenlere_koy(ortam, "a.csv", bozuk.replace(b"05.10.2026 18:30:00", b"07.10.2026 09:00:00"))
    indirilenlere_koy(ortam, "b.csv")
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "tefas_dosya", ["2", "", "e"], monkeypatch)
    assert "[HATA] a.csv" in cikti and sh.tefas_dosyasi == ortam["fonlar"] / "tefas_2026_10.csv"


def test_elde_fon_yoksa_varsayilan_atla(yol, ortam, monkeypatch):
    b = vt.baglan(yol)
    try:
        pk.hesap_ekle(b, "x_tl", "banka_a", "TL", None, "diger", "2026-10-01", bugun=BUGUN)
        pk.islem_kaydet(b, "2026-11-10", "SATIS", [Bacak("a_fon", -100 * E8, 1_000_000),
                                                   Bacak("x_tl", tl(10_000))], "kendi_kararim", bugun=BUGUN)
    finally:
        b.close()
    sh = sihirbaz(yol)
    cikti, girdiler, _ = adim_calistir(sh, "tefas_dosya", [""], monkeypatch)
    assert "Elde fon yok" in girdiler.sorular[0] and "[atla]" in girdiler.sorular[0]
    assert sh.sonuclar[-1][1] == "atlandı (elde fon yok)"


# ---------------------------------------------------------------------------
# K8: İndirilenler klasörünün bulunma sırası
# ---------------------------------------------------------------------------


def test_k8_config_yerel_once(ortam, yol, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "INDIRILENLER_KLASORU", str(ortam["indir"]))
    ortam["indir"].mkdir()
    (ortam["ev"] / "Downloads").mkdir(parents=True)
    girdiler = Girdiler([])
    monkeypatch.setattr(builtins, "input", girdiler)
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        assert sihirbaz(yol).indirilenler() == ortam["indir"]
    assert "config_yerel.py INDIRILENLER_KLASORU" in cikti.getvalue()


def test_k8_windows_bilinen_klasor(ortam, yol, monkeypatch):
    bilinen = ortam["indir"]
    bilinen.mkdir()
    monkeypatch.setattr(config, "INDIRILENLER_KLASORU", str(ortam["fonlar"] / "yok"))
    monkeypatch.setattr(aylik, "windows_mu", lambda: True)
    monkeypatch.setattr(aylik, "_windows_indirilenler", lambda: (bilinen, None))
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        assert sihirbaz(yol).indirilenler() == bilinen
    assert "INDIRILENLER_KLASORU bulunamadı" in cikti.getvalue()
    assert "Windows bilinen klasör" in cikti.getvalue()


def test_k8_bilinen_klasor_hatasinda_ev_downloads(ortam, yol, monkeypatch):
    (ortam["ev"] / "Downloads").mkdir(parents=True)
    monkeypatch.setattr(aylik, "windows_mu", lambda: True)
    monkeypatch.setattr(aylik, "_windows_indirilenler", lambda: (None, "kod 0x80070002"))
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        assert sihirbaz(yol).indirilenler() == ortam["ev"] / "Downloads"
    assert "sonuç vermedi (kod 0x80070002)" in cikti.getvalue()
    assert "ev klasörü\\Downloads" in cikti.getvalue()


@pytest.mark.parametrize("cevap, beklenen", [("", None), ("yok_klasor", None), ("VAR", "VAR")])
def test_k8_hicbiri_yoksa_sorulur(ortam, yol, monkeypatch, cevap, beklenen):
    ortam["indir"].mkdir()
    cevap = str(ortam["indir"]) if cevap == "VAR" else cevap
    girdiler = Girdiler([cevap])
    monkeypatch.setattr(builtins, "input", girdiler)
    cikti = io.StringIO()
    with redirect_stdout(cikti):
        sonuc = sihirbaz(yol).indirilenler()
    assert sonuc == (ortam["indir"] if beklenen else None)
    assert "İndirilenler klasörü bulunamadı" in girdiler.sorular[0]


def test_k8_windows_disinda_bilinen_klasor_cagrilmaz(ortam, yol, monkeypatch):
    (ortam["ev"] / "Downloads").mkdir(parents=True)

    def cagrilmamali():
        raise AssertionError("Windows dışında çağrıldı")

    monkeypatch.setattr(aylik, "_windows_indirilenler", cagrilmamali)
    with redirect_stdout(io.StringIO()):
        assert sihirbaz(yol).indirilenler() == ortam["ev"] / "Downloads"


# ---------------------------------------------------------------------------
# 7: mutabakat
# ---------------------------------------------------------------------------


def test_mutabakat_fark_pozitif_sifir_negatif(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("islem_ekle.py", "cek")] = cek_yazar(250)
    sh = sihirbaz(yol)
    # aaa: 10.000 sistem, banka 9.750 -> fark 250 > 0, çekme; bbb: 5.000 sistem, banka 5.000,01 -> fark < 0
    cikti, girdiler, durdu = adim_calistir(sh, "mutabakat", ["9750", "e", "5000,01", "devam"], monkeypatch)
    assert not durdu
    assert ortam["komutlar"].anahtarlar() == [("islem_ekle.py", "cek")]
    assert any("aaa_vadesiz hesabı için 250,00 TL çekme girilsin mi?" in s for s in girdiler.sorular)
    assert "Fark (sistem − banka): 250,00 TL." in cikti and "tutar 250 yazın" in cikti
    assert "Bankada sistemden 0,01 TL fazla var" in cikti
    assert dict((a, s) for a, s, _ in sh.sonuclar) == {
        "Mutabakat aaa_vadesiz": "yazıldı", "Mutabakat bbb_vadesiz": "çözülmedi (bankada 0,01 TL fazla)"}
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "mutabakat", ["9750", "5000"], monkeypatch)
    assert "Eşleşti." in cikti and len(ortam["komutlar"].cagrilar) == 1


def test_mutabakat_negatif_farkta_devam_yazilmazsa_durur(yol, ortam, monkeypatch):
    cikti, _, durdu = adim_calistir(sihirbaz(yol), "mutabakat", ["10001", "h"], monkeypatch)
    assert durdu and ortam["komutlar"].cagrilar == []


def test_mutabakat_girdi_kurali_ve_atlama(yol, ortam, monkeypatch):
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "mutabakat", ["10.000", "10000,001", "10000", ""], monkeypatch)
    assert "Nokta binlik ayırıcı gibi görünüyor. Binlikse 10000, ondalıksa 10,000 yazın." in cikti
    assert "en çok 2 ondalık" in cikti
    assert dict((a, s) for a, s, _ in sh.sonuclar)["Mutabakat bbb_vadesiz"] == "atlandı"


def test_mutabakat_kapali_sifir_bakiyeli_hesabi_sormaz(yol, ortam, monkeypatch):
    b = vt.baglan(yol)
    try:
        pk.hesap_ekle(b, "ccc_vadesiz", "banka_a", "TL", None, "vadesiz", "2026-10-01", bugun=BUGUN)
        b.execute("UPDATE hesaplar SET kapanis_tarihi = ? WHERE kod = ?", ("2026-10-02", "ccc_vadesiz"))
    finally:
        b.close()
    assert [h[0] for h in sihirbaz(yol).mutabakat_hesaplari()] == ["aaa_vadesiz", "bbb_vadesiz"]


def test_bu_donem_girisleri(yol, ortam, monkeypatch):
    yatir_yazar([None, None, None, yol])
    cikti, _, _ = adim_calistir(sihirbaz(yol), "girisler", [], monkeypatch)
    assert "2026-11-15" in cikti and "YATIRMA" in cikti and "1.000,00" in cikti
    assert "ACILIS" not in cikti  # dönem dışı


def test_donem_ayin_ilk_gunlerinde_gecen_ayi_kapsar(yol, ortam, monkeypatch):
    monkeypatch.setattr(aylik, "bugun", lambda: date(2026, 12, 1))
    assert sihirbaz(yol).donem_baslangici() == "2026-11-01"
    monkeypatch.setattr(aylik, "bugun", lambda: date(2026, 12, 6))
    assert sihirbaz(yol).donem_baslangici() == "2026-12-01"


# ---------------------------------------------------------------------------
# Gelir, kâr payı, fiyat, yeni para
# ---------------------------------------------------------------------------


def test_kar_payi_yalniz_dolan_vadede(yol, ortam, monkeypatch):
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "kar_payi", [], monkeypatch)
    assert sh.sonuclar[-1][1] == "gerekmedi (dolan vade yok)"
    adim_calistir(sh, "on_kontrol", [], monkeypatch)
    cikti, girdiler, _ = adim_calistir(sh, "kar_payi", ["e"], monkeypatch)
    assert "Vade 1 (ccc_katilma, bitiş 2026-11-20) için kâr payı girilsin mi?" in girdiler.sorular[0]
    assert "python islem_ekle.py vade-kapat" in cikti


def test_coin_binance_varsa_onerilir_yoksa_elle(yol, ortam, monkeypatch):
    """17: 'fiyat_yukle.py binance -h' 0 dönerse Binance akışı önerilir, 2 dönerse doğrudan elle akış."""
    for kod, mesaj in [(0, True), (2, False)]:
        ortam["komutlar"].cagrilar.clear()
        ortam["komutlar"].tepkiler[("fiyat_yukle.py", "binance", "-h")] = kod
        cikti, _, _ = adim_calistir(sihirbaz(yol), "coin", ["e"], monkeypatch)
        assert ("Binance yükleyicisi bulundu" in cikti) is mesaj
        argv, ek = ortam["komutlar"].cagrilar[0]
        assert argv[-2:] == ["binance", "-h"] and ek["stdout"] == aylik.subprocess.DEVNULL
        assert ortam["komutlar"].anahtarlar()[-1] == ("islem_ekle.py", "fiyat")


def test_metal_adiminda_son_fiyat_ve_atla_sonra_fiyat_modu(yol, ortam, monkeypatch):
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "metal", ["atla"], monkeypatch)
    assert "gram_altin: son fiyat 100,00 TL / gram, 2026-11-03" in cikti
    assert aylik.GECE_MAKASI in cikti and aylik.METAL_FIYATI in cikti
    assert sh.sonuclar[-1] == ("Fiyat gram_altin", "atlandı", "aylik.cmd fiyat")
    assert ortam["komutlar"].cagrilar == []


def test_fiyat_yazildi_tespiti(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("islem_ekle.py", "fiyat")] = fiyat_yazar
    ortam["komutlar"].tepkiler[("fiyat_yukle.py", "binance", "-h")] = 2
    sh = sihirbaz(yol)
    adim_calistir(sh, "coin", ["e"], monkeypatch)
    assert sh.sonuclar[-1][:2] == ("Fiyat AAA", "yazıldı")


def test_durum_eski_fiyat_listesi(yol, ortam, monkeypatch):
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "durum", ["h"], monkeypatch)
    assert "AAA: 2026-11-03, 19 iş günü" in cikti and "gram_altin: 2026-11-03" in cikti and "TMG" in cikti
    assert ortam["komutlar"].cagrilar == [] and sh.sonuclar[-1][1] == "gösterilmedi; eski fiyat 3"


def test_yeni_para_tutar_kurali_ve_alim_komutlari(yol, ortam, monkeypatch):
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "yeni_para", ["e", "20.000", "0", "20000,5"], monkeypatch)
    argv = ortam["komutlar"].cagrilar[0][0]
    assert argv[-2:] == ["--yeni-para", "20000,50"]
    assert "Nokta binlik ayırıcı gibi görünüyor" in cikti and "Sıfırdan büyük olmalı" in cikti
    assert aylik.ALIM_KOMUTLARI in cikti


def test_k10_gosterilen_komut_adlari_islem_ekle_de_var():
    for ad in ("alis", "aktar", "yatir", "cek", "kar-payi", "vade-kapat", "fiyat", "masraf"):
        assert ad in islem_ekle.KOMUTLAR, ad
    for adim in aylik.ADIMLAR:
        if "islem_ekle.py" in adim.komut:
            assert adim.komut.split()[2] in islem_ekle.KOMUTLAR


def test_gelir_birden_fazla_kayit(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("islem_ekle.py", "yatir")] = yatir_yazar
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "gelir", ["e", "e", "e", "h"], monkeypatch)
    assert ortam["komutlar"].anahtarlar() == [("islem_ekle.py", "yatir")] * 2
    assert aylik.GELIR_METNI in cikti and "paranın hesaba yattığı gün" in cikti


# ---------------------------------------------------------------------------
# 11, 12: yedek ve Explorer
# ---------------------------------------------------------------------------


def test_yedek_yeni_dosya_tam_yol_desen_disi_sayilmaz(yol, ortam, monkeypatch):
    (ortam["yedek"] / "portfoy_20261101_090000.ptyedek").write_bytes(b"eski")
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = yedek_yazar(
        ortam["yedek"], ("portfoy_20261130_120000.ptyedek", "notlar.txt", "portfoy_x.ptyedek"))
    sh = sihirbaz(yol)
    cikti, _, _ = adim_calistir(sh, "yedek", ["e"], monkeypatch)
    assert f"Yeni yedek: {ortam['yedek'] / 'portfoy_20261130_120000.ptyedek'}" in cikti
    assert "notlar.txt" not in cikti and "portfoy_x" not in cikti and "20261101" not in cikti
    assert "Google Drive'daki PiyasaTarayiciYedek klasörüne KOPYALAYIN (kesmeyin)" in cikti
    assert f"Klasör: {ortam['yedek']}" in cikti
    assert sh.sonuclar[-1][1] == "alındı: portfoy_20261130_120000.ptyedek"


@pytest.mark.parametrize("windows, cevap, explorer", [(True, "e", True), (True, "h", False), (False, None, False)])
def test_explorer_yalniz_windows_ve_onayla(yol, ortam, monkeypatch, windows, cevap, explorer):
    monkeypatch.setattr(aylik, "windows_mu", lambda: windows)
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = yedek_yazar(ortam["yedek"])
    ortam["komutlar"].tepkiler[("explorer",)] = 1  # Explorer başarıda da 1 dönebilir: hata sayılmaz
    sh = sihirbaz(yol)
    cikti, _, durdu = adim_calistir(sh, "yedek", ["e"] + ([cevap] if cevap else []), monkeypatch)
    cagrilar = [a for a, _ in ortam["komutlar"].cagrilar if isinstance(a, str)]
    assert bool(cagrilar) is explorer and not durdu
    if explorer:
        yedek = ortam["yedek"] / "portfoy_20261130_120000.ptyedek"
        assert cagrilar == [f'"{aylik.explorer_yolu()}" /select,"{yedek}"']
        # Windows yolu her sistemde PureWindowsPath ile denetlenir (ubuntu CI'da Path bir PosixPath'tir)
        tam = PureWindowsPath(str(aylik.explorer_yolu()))
        assert tam.name.lower() == "explorer.exe" and tam.is_absolute()
        assert "[HATA]" not in cikti


def test_yedek_hatasi_ve_atla(yol, ortam, monkeypatch):
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = 1
    sh = sihirbaz(yol)
    cikti, _, durdu = adim_calistir(sh, "yedek", ["e", "devam"], monkeypatch)
    assert not durdu and sh.sonuclar[-1] == ("Yedek", "hata (çıkış 1)", "python yedek_al.py")
    sh = sihirbaz(yol)
    adim_calistir(sh, "yedek", ["atla"], monkeypatch)
    assert sh.sonuclar[-1] == ("Yedek", "atlandı", "python yedek_al.py")


@pytest.mark.parametrize("gun, prova, aralik", [(date(2027, 2, 27), True, False), (date(2026, 11, 30), False, False),
                                                 (date(2027, 12, 31), False, True), (date(2027, 3, 1), False, False)])
def test_yedek_hatirlatmalari(yol, ortam, monkeypatch, gun, prova, aralik):
    monkeypatch.setattr(aylik, "bugun", lambda: gun)
    ortam["komutlar"].tepkiler[("yedek_al.py",)] = yedek_yazar(ortam["yedek"])
    cikti, _, _ = adim_calistir(sihirbaz(yol), "yedek", ["e"], monkeypatch)
    assert ("geri yükleme provası ayı" in cikti) is prova
    assert ("yıllık kontrol listesi" in cikti) is aralik


# ---------------------------------------------------------------------------
# Küçük yardımcılar
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kurus, metin", [(1_250_000, "12500"), (292_650, "2926,50"), (5, "0,05"), (-25_000, "250")])
def test_girdi_bicimi_tutar_coz_ile_geri_okunur(kurus, metin):
    assert aylik.girdi_bicimi(kurus) == metin
    assert vt.tutar_coz(metin) == abs(kurus)


def test_bos_hedef(tmp_path):
    (tmp_path / "a.csv").write_bytes(b"1")
    (tmp_path / "a_2.csv").write_bytes(b"2")
    assert aylik.bos_hedef(tmp_path, "a.csv") == tmp_path / "a_3.csv"
    assert aylik.bos_hedef(tmp_path, "b.csv") == tmp_path / "b.csv"
