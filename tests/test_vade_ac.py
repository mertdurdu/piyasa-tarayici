"""Vade başlangıcının ileri tarihli olabilmesi (en fazla pk.VADE_EN_FAZLA_ILERI_GUN gün).

Geçici veritabanında, uydurma kurum, hesap ve tutarlarla çalışır. "Bugün" sabittir:
portfoy_kayit fonksiyonlarına bugun= verilir; islem_ekle komutlarında islem_ekle.date ve
portfoy_kayit.date sabit tarih veren bir alt sınıfla değiştirilir.
"""

import builtins
from datetime import date, timedelta

import pytest

import islem_ekle
import portfoy_durum as pdurum
import portfoy_kayit as pk
import veritabani as vt
from portfoy_kayit import Bacak, PiyasaFiyati

BUGUN = date(2026, 11, 10)
N = pk.VADE_EN_FAZLA_ILERI_GUN


def gun(k):
    """BUGUN'den k gün sonrası, YYYY-AA-GG."""
    return (BUGUN + timedelta(days=k)).isoformat()


def tl(metin):
    return vt.tutar_coz(metin)


@pytest.fixture
def b(tmp_path):
    yol = str(tmp_path / "vade.db")
    vt.kur(yol)
    baglanti = vt.baglan(yol)
    pk.kurum_ekle(baglanti, "banka_u", "Uydurma Banka")
    pk.hesap_ekle(baglanti, "u_katilma", "banka_u", "TL", "STRATEJI", "katilma", "2026-11-01", bugun=BUGUN)
    yield baglanti
    baglanti.close()


def vade_sayisi(baglanti):
    return baglanti.execute("SELECT COUNT(*) FROM vadeler").fetchone()[0]


class SabitTarih(date):
    @classmethod
    def today(cls):
        return cls(BUGUN.year, BUGUN.month, BUGUN.day)


@pytest.fixture
def sabit_bugun(monkeypatch):
    monkeypatch.setattr(islem_ekle, "date", SabitTarih)
    monkeypatch.setattr(pk, "date", SabitTarih)


@pytest.fixture
def girdi(monkeypatch):
    """builtins.input'a sırayla verilecek cevapları ayarlar."""
    def ayarla(*cevaplar):
        akis = iter(cevaplar)
        monkeypatch.setattr(builtins, "input", lambda _soru="": next(akis))
    return ayarla


# ---------------------------------------------------------------------------
# portfoy_kayit.vade_ac
# ---------------------------------------------------------------------------


def test_sinir_yedi_gun():
    assert N == 7


@pytest.mark.parametrize("k", [0, 1, N])
def test_baslangic_sinir_icinde_kabul(b, k):
    vade_id = pk.vade_ac(b, "u_katilma", gun(k), gun(k + 180), tl("1000"), bugun=BUGUN)
    satir = b.execute("SELECT baslangic_tarihi, bitis_tarihi FROM vadeler WHERE id = ?", (vade_id,)).fetchone()
    assert tuple(satir) == (gun(k), gun(k + 180))


@pytest.mark.parametrize("k", [N + 1, 30, 365])
def test_baslangic_sinir_disinda_ret(b, k):
    with pytest.raises(pk.KayitHatasi, match="en fazla 7 gün ileri"):
        pk.vade_ac(b, "u_katilma", gun(k), gun(k + 180), tl("1000"), bugun=BUGUN)
    assert vade_sayisi(b) == 0


def test_gecmis_baslangic_kabul(b):
    pk.vade_ac(b, "u_katilma", gun(-30), gun(150), tl("1000"), bugun=BUGUN)
    assert vade_sayisi(b) == 1


@pytest.mark.parametrize("baslangic_k", [0, 3])
def test_bitis_baslangictan_sonra_olmali(b, baslangic_k):
    bas = gun(baslangic_k)
    with pytest.raises(pk.KayitHatasi, match="bitişi başlangıçtan sonra"):
        pk.vade_ac(b, "u_katilma", bas, bas, tl("1000"), bugun=BUGUN)
    with pytest.raises(pk.KayitHatasi, match="bitişi başlangıçtan sonra"):
        pk.vade_ac(b, "u_katilma", bas, gun(baslangic_k - 1), tl("1000"), bugun=BUGUN)
    assert vade_sayisi(b) == 0
    pk.vade_ac(b, "u_katilma", bas, gun(baslangic_k + 1), tl("1000"), bugun=BUGUN)
    assert vade_sayisi(b) == 1


def test_kuru_calisma(b):
    with pytest.raises(pk.KayitHatasi, match="en fazla"):
        pk.vade_ac(b, "u_katilma", gun(N + 1), gun(N + 100), tl("1000"), kuru=True, bugun=BUGUN)
    pk.vade_ac(b, "u_katilma", gun(N), gun(N + 100), tl("1000"), kuru=True, bugun=BUGUN)
    assert vade_sayisi(b) == 0


# ---------------------------------------------------------------------------
# Gerileme: _tarih_kontrol'ü kullanan diğer bütün kayıtlar gelecek tarihi hâlâ reddeder
# ---------------------------------------------------------------------------


def test_hesap_acilisi_gelecek_olamaz(b):
    with pytest.raises(pk.KayitHatasi, match="gelecek tarihli kayıt girilemez"):
        pk.hesap_ekle(b, "u_vadesiz", "banka_u", "TL", None, "vadesiz", gun(1), bugun=BUGUN)
    pk.hesap_ekle(b, "u_vadesiz", "banka_u", "TL", None, "vadesiz", gun(0), bugun=BUGUN)


def test_islem_gelecek_olamaz(b):
    with pytest.raises(pk.KayitHatasi, match="gelecek tarihli kayıt girilemez"):
        pk.islem_kaydet(b, gun(1), "ACILIS", [Bacak("u_katilma", tl("1") * vt.KURUS_BASINA_MIKTAR)], bugun=BUGUN)


def test_fiyat_gelecek_olamaz(b):
    with pytest.raises(pk.KayitHatasi, match="gelecek tarihli kayıt girilemez"):
        pk.fiyat_ekle(b, "gram_altin", gun(1), vt.fiyat_coz("5000"), bugun=BUGUN)


def test_toplu_fiyat_gelecek_olamaz(b):
    vid = pk.varlik_getir(b, "TMG")["id"]
    with pytest.raises(pk.KayitHatasi, match="gelecek tarihli kayıt girilemez"):
        pk.fiyatlari_yukle(b, "tefas_dosya", [PiyasaFiyati(vid, gun(1), vt.fiyat_coz("2,5"), "uydurma")],
                           bugun=BUGUN)
    assert b.execute("SELECT COUNT(*) FROM fiyatlar").fetchone()[0] == 0


# ---------------------------------------------------------------------------
# Kâr payı bağlantısı ve durum raporu
# ---------------------------------------------------------------------------


def test_ileri_tarihli_vadeye_bugun_kar_payi_baglanamaz(b):
    vade_id = pk.vade_ac(b, "u_katilma", gun(2), gun(180), tl("1000"), bugun=BUGUN)
    with pytest.raises(pk.KayitHatasi, match="başlangıcından önce"):
        pk.islem_kaydet(b, gun(0), "KAR_PAYI", [Bacak("u_katilma", tl("10") * vt.KURUS_BASINA_MIKTAR)],
                        vade_id=vade_id, bugun=BUGUN)


def test_durum_raporu_baslangictan_once_gostermez(b):
    pk.vade_ac(b, "u_katilma", gun(3), gun(183), tl("1000"), vt.oran_coz("40"), bugun=BUGUN)
    assert pdurum.durum_hesapla(b, gun(2))["vadeler"] == []
    vadeler = pdurum.durum_hesapla(b, gun(3))["vadeler"]
    assert [(v["baslangic"], v["bitis"], v["gun"]) for v in vadeler] == [(gun(3), gun(183), 180)]


# ---------------------------------------------------------------------------
# islem_ekle: tarih_sor, vade-ac ve kar-payi komutları
# ---------------------------------------------------------------------------


def test_tarih_sor_ileri_gun(sabit_bugun, girdi, capsys):
    girdi(gun(N + 1), gun(N))
    assert islem_ekle.tarih_sor("Vade başlangıcı", ileri_gun=N) == gun(N)
    assert "en fazla 7 gün ileri" in capsys.readouterr().out


def test_tarih_sor_varsayilan_gelecegi_reddeder(sabit_bugun, girdi, capsys):
    girdi(gun(1), "")
    assert islem_ekle.tarih_sor() == gun(0)
    assert "gelecek tarihli kayıt girilemez" in capsys.readouterr().out


@pytest.mark.parametrize("k, notlu", [(1, True), (0, False)])
def test_vade_ac_komutu(b, sabit_bugun, girdi, capsys, k, notlu):
    # hesap seçimi, başlangıç, bitiş, anapara, oran (boş), onay
    girdi("1", gun(k), gun(k + 180), "1000", "", "e")
    islem_ekle.k_vade_ac(b, None)
    cikti = capsys.readouterr().out
    assert ("ileri tarihli" in cikti) is notlu
    if notlu:
        assert f"Başlangıç ileri tarihli ({k} gün sonra)" in cikti
    assert "Kaydedildi" in cikti
    satir = b.execute("SELECT baslangic_tarihi FROM vadeler").fetchone()
    assert satir[0] == gun(k)


def test_vade_ac_komutu_sinir_disini_yeniden_sorar(b, sabit_bugun, girdi, capsys):
    girdi("1", gun(N + 1), gun(N), gun(N + 180), "1000", "", "e")
    islem_ekle.k_vade_ac(b, None)
    cikti = capsys.readouterr().out
    assert "en fazla 7 gün ileri" in cikti and "Kaydedildi" in cikti
    assert b.execute("SELECT baslangic_tarihi FROM vadeler").fetchone()[0] == gun(N)


def test_kar_payi_listesinde_baslamamis_vade_yok(b, sabit_bugun, girdi, capsys):
    baslamis = pk.vade_ac(b, "u_katilma", gun(-10), gun(170), tl("1000"), bugun=BUGUN)
    bugun_baslayan = pk.vade_ac(b, "u_katilma", gun(0), gun(181), tl("2000"), bugun=BUGUN)
    baslamamis = pk.vade_ac(b, "u_katilma", gun(2), gun(182), tl("3000"), bugun=BUGUN)
    # tarih (varsayılan: bugün), hesap, net kâr payı, stopaj (varsayılan 0), vade (boş), açıklama, onay (hayır)
    girdi("", "1", "10", "", "", "", "h")
    islem_ekle.k_kar_payi(b, None)
    cikti = capsys.readouterr().out
    vade_satirlari = [s.strip() for s in cikti.splitlines() if ": u_katilma, " in s]
    assert any(s.endswith(f"{baslamis}: u_katilma, {gun(-10)} - {gun(170)}, anapara 1.000,00") for s in vade_satirlari)
    assert any(f"{bugun_baslayan}: u_katilma, {gun(0)}" in s for s in vade_satirlari)
    assert not any(f"{baslamamis}: u_katilma" in s for s in vade_satirlari)
    assert "Kaydedilmedi" in cikti
