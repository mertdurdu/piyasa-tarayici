"""İşlem veritabanına doğrulamalı yazma fonksiyonları.

Komut satırı (islem_ekle.py) ve ileride dashboard aynı fonksiyonları kullanır;
doğrulama yalnızca burada yapılır. Her yazma fonksiyonu kuru=True ile
çağrılabilir: bütün denetimler ve veritabanı kısıtları çalışır, sonra işlem
geri alınır. Böylece kayıt kaydedilmeden önce özetlenip onaylatılabilir.

Bütün sorgular parametrelidir.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

import veritabani as vt
from veritabani import yazma_islemi

# Vade akşam açılıp ertesi gün (ya da hafta sonu, kısa bayram sonrası) başlayabilir. Bu yüzden
# vade başlangıcı bugünden en fazla bu kadar gün ileri olabilir; diğer bütün tarihler gelecekte olamaz.
VADE_EN_FAZLA_ILERI_GUN = 7


class KayitHatasi(ValueError):
    """Kayıt kurallarına uymayan girdi."""


@dataclass
class Bacak:
    """Bir işlemin tek hesaptaki hareketi.

    miktar_e8 işaretlidir: giriş +, çıkış −. tutar_kurus TL karşılığıdır;
    None ise maliyet bilinmiyor demektir. TL hesaplarında tutar miktardan
    otomatik hesaplanır.
    """

    hesap_kod: str
    miktar_e8: int
    tutar_kurus: int | None = None
    masraf_kurus: int = 0
    vergi_kurus: int = 0


# ---------------------------------------------------------------------------
# Okuma yardımcıları
# ---------------------------------------------------------------------------

_HESAP_SORGUSU = """
    SELECT h.id, h.kod, h.tur AS hesap_tur, h.kurum_id, h.kova_id, h.acilis_tarihi, h.kapanis_tarihi,
           k.kod AS kurum_kod, v.id AS varlik_id, v.kod AS varlik_kod, v.tur AS varlik_tur, v.birim,
           v.ayak_id, a.kod AS ayak_kod, kv.kod AS kova_kod
    FROM hesaplar h
    JOIN kurumlar k ON k.id = h.kurum_id
    JOIN varliklar v ON v.id = h.varlik_id
    LEFT JOIN ayaklar a ON a.id = v.ayak_id
    LEFT JOIN kovalar kv ON kv.id = h.kova_id
"""

# İptal edilmiş işlemler ve onların IPTAL kayıtları birbirini sıfırlar; hesaplarda ikisi de dışarıda kalır
ETKIN_ISLEM_KOSULU = """
    i.tur <> 'IPTAL'
    AND NOT EXISTS (SELECT 1 FROM islemler x WHERE x.iptal_edilen_islem_id = i.id)
"""


def hesap_getir(baglanti, kod):
    """Hesabı kurum, varlık ve kova bilgileriyle döndürür."""
    satir = baglanti.execute(_HESAP_SORGUSU + " WHERE h.kod = ?", (kod,)).fetchone()
    if satir is None:
        raise KayitHatasi(f"Hesap bulunamadı: {kod}")
    return satir


def hesaplar_listesi(baglanti):
    """Bütün hesapları kod sırasıyla döndürür."""
    return baglanti.execute(_HESAP_SORGUSU + " ORDER BY h.kod").fetchall()


def varlik_getir(baglanti, kod):
    """Varlığı koduyla döndürür."""
    satir = baglanti.execute("SELECT * FROM varliklar WHERE kod = ?", (kod,)).fetchone()
    if satir is None:
        raise KayitHatasi(f"Varlık bulunamadı: {kod}")
    return satir


def hesap_bakiyesi(baglanti, hesap_id, tarih=None):
    """Hesabın bakiyesini (miktar_e8) döndürür; tarih verilirse o gün sonu itibarıyla."""
    sorgu = (
        "SELECT COALESCE(SUM(b.miktar_e8), 0) FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "WHERE b.hesap_id = ? AND " + ETKIN_ISLEM_KOSULU
    )
    parametreler = [hesap_id]
    if tarih is not None:
        sorgu += " AND i.tarih <= ?"
        parametreler.append(tarih)
    return baglanti.execute(sorgu, parametreler).fetchone()[0]


def _bakiye_zaman_cizelgesi_kontrol(baglanti, hesap):
    """Hesabın gün sonu bakiyesi hiçbir tarihte eksiye düşmüyor mu, kontrol eder."""
    satirlar = baglanti.execute(
        "SELECT i.tarih, SUM(b.miktar_e8) AS degisim FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "WHERE b.hesap_id = ? AND " + ETKIN_ISLEM_KOSULU + " GROUP BY i.tarih ORDER BY i.tarih",
        (hesap["id"],),
    ).fetchall()
    bakiye = 0
    for satir in satirlar:
        bakiye += satir["degisim"]
        if bakiye < 0:
            raise KayitHatasi(
                f"{hesap['kod']} hesabının bakiyesi {satir['tarih']} günü eksiye düşüyor "
                f"({birimli_miktar(bakiye, hesap['birim'])})."
            )


def birimli_miktar(miktar_e8, birim):
    """Miktarı birimiyle yazar."""
    return f"{vt.miktar_metin(miktar_e8)} {birim}"


def _bugun(bugun):
    return bugun if bugun is not None else date.today()


def _tarih_kontrol(tarih, bugun, ileri_gun=0):
    """Tarihi doğrular ve bugünden en fazla ileri_gun gün sonra olduğunu kontrol eder (varsayılan: gelecek olamaz)."""
    try:
        tarih = vt.tarih_coz(tarih)
    except vt.GirdiHatasi as hata:
        raise KayitHatasi(str(hata)) from None
    if date.fromisoformat(tarih) > _bugun(bugun) + timedelta(days=ileri_gun):
        if ileri_gun:
            raise KayitHatasi(f"{tarih}: vade başlangıcı bugünden en fazla {ileri_gun} gün ileri olabilir.")
        raise KayitHatasi(f"{tarih}: gelecek tarihli kayıt girilemez.")
    return tarih


# ---------------------------------------------------------------------------
# Tanımlar
# ---------------------------------------------------------------------------


def kurum_ekle(baglanti, kod, ad, kuru=False):
    """Yeni kurum ekler ve id'sini döndürür."""
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute("INSERT INTO kurumlar (kod, ad) VALUES (?, ?)", (kod, ad)).lastrowid


def varlik_ekle(baglanti, kod, ad, tur, birim, ayak_kod=None, kuru=False):
    """Yeni varlık ekler ve id'sini döndürür. ayak_kod verilirse varlık o ayağa bağlanır."""
    if tur not in vt.VARLIK_TURLERI:
        raise KayitHatasi(f"Varlık türü şunlardan biri olmalı: {', '.join(vt.VARLIK_TURLERI)}")
    if birim not in vt.BIRIMLER:
        raise KayitHatasi(f"Birim şunlardan biri olmalı: {', '.join(vt.BIRIMLER)}")
    if (tur == "tl") != (birim == "TL"):
        raise KayitHatasi("TL birimi yalnızca 'tl' türündeki varlıkta kullanılır.")
    ayak_id = None if ayak_kod is None else ayak_getir(baglanti, ayak_kod)["id"]
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute(
            "INSERT INTO varliklar (kod, ad, tur, birim, ayak_id) VALUES (?, ?, ?, ?, ?)",
            (kod, ad, tur, birim, ayak_id),
        ).lastrowid


# Hesap türü -> izin verilen varlık türleri
HESAP_VARLIK_UYUMU = {
    "vadesiz": {"tl"},
    "katilma": {"tl"},
    "altin_hesabi": {"metal"},
    "fon": {"fon"},
    "kripto": {"kripto"},
    "diger": set(vt.VARLIK_TURLERI),
}


def hesap_ekle(baglanti, kod, kurum_kod, varlik_kod, kova_kod, tur, acilis_tarihi, aciklama=None, kuru=False,
               bugun=None):
    """Yeni hesap ekler ve id'sini döndürür. kova_kod None ise hesap dağıtılmamış nakittir."""
    acilis_tarihi = _tarih_kontrol(acilis_tarihi, bugun)
    if tur not in HESAP_VARLIK_UYUMU:
        raise KayitHatasi(f"Hesap türü şunlardan biri olmalı: {', '.join(HESAP_VARLIK_UYUMU)}")
    kurum = baglanti.execute("SELECT id FROM kurumlar WHERE kod = ?", (kurum_kod,)).fetchone()
    if kurum is None:
        raise KayitHatasi(f"Kurum bulunamadı: {kurum_kod}")
    varlik = varlik_getir(baglanti, varlik_kod)
    if varlik["tur"] not in HESAP_VARLIK_UYUMU[tur]:
        raise KayitHatasi(f"'{tur}' türündeki hesap {varlik['tur']} türündeki varlığı tutamaz.")
    kova_id = None
    if kova_kod is None:
        if varlik["tur"] != "tl":
            raise KayitHatasi("Kovasız (dağıtılmamış nakit) hesap yalnızca TL tutabilir.")
    else:
        kova = baglanti.execute("SELECT id FROM kovalar WHERE kod = ?", (kova_kod,)).fetchone()
        if kova is None:
            raise KayitHatasi(f"Kova bulunamadı: {kova_kod}")
        # Ayağın geçerli stratejide olup olmaması fark etmez
        if kova_kod == vt.STRATEJI_KOVASI and varlik["ayak_id"] is None:
            raise KayitHatasi(f"{varlik_kod} hiçbir ayağa bağlı değil; strateji kovasına konamaz.")
        kova_id = kova["id"]
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute(
            "INSERT INTO hesaplar (kod, kurum_id, varlik_id, kova_id, tur, acilis_tarihi, aciklama) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (kod, kurum["id"], varlik["id"], kova_id, tur, acilis_tarihi, aciklama),
        ).lastrowid


def kova_hedef_belirle(baglanti, kova_kod, hedef_kurus, kuru=False):
    """Kovanın hedef tutarını yazar (None hedefi kaldırır)."""
    if hedef_kurus is not None and hedef_kurus <= 0:
        raise KayitHatasi("Hedef tutar pozitif olmalı.")
    with yazma_islemi(baglanti, kuru):
        imlec = baglanti.execute("UPDATE kovalar SET hedef_tutar_kurus = ? WHERE kod = ?", (hedef_kurus, kova_kod))
        if imlec.rowcount != 1:
            raise KayitHatasi(f"Kova bulunamadı: {kova_kod}")


# ---------------------------------------------------------------------------
# Ayaklar ve stratejiler
# ---------------------------------------------------------------------------

AYAK_KOD_DESENI = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
STRATEJI_KOD_DESENI = re.compile(r"^[A-Za-z0-9_]{1,30}$")


def ayak_getir(baglanti, kod):
    """Ayağı koduyla döndürür."""
    satir = baglanti.execute("SELECT * FROM ayaklar WHERE kod = ?", (kod,)).fetchone()
    if satir is None:
        raise KayitHatasi(f"Ayak bulunamadı: {kod}")
    return satir


def ayaklar_listesi(baglanti):
    """Bütün ayakları kayıt sırasıyla (id) döndürür."""
    return baglanti.execute("SELECT * FROM ayaklar ORDER BY id").fetchall()


def ayak_ekle(baglanti, kod, ad, kuru=False):
    """Yeni ayak (varlık sınıfı) ekler ve id'sini döndürür."""
    if not AYAK_KOD_DESENI.match(kod or ""):
        raise KayitHatasi("Ayak kodu küçük harfle başlamalı; yalnızca a-z, 0-9 ve _ (en çok 30 karakter).")
    if not (ad or "").strip():
        raise KayitHatasi("Ayak adı boş olamaz.")
    if baglanti.execute("SELECT 1 FROM ayaklar WHERE kod = ?", (kod,)).fetchone():
        raise KayitHatasi(f"{kod} ayağı zaten var.")
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute("INSERT INTO ayaklar (kod, ad) VALUES (?, ?)", (kod, ad)).lastrowid


def _strateji_hedefleri(baglanti, strateji_id):
    """Stratejinin hedeflerini ayak sırasıyla döndürür."""
    return [
        {"ayak": r["kod"], "ayak_ad": r["ad"], "agirlik_bp": r["agirlik_bp"]}
        for r in baglanti.execute(
            "SELECT a.kod, a.ad, h.agirlik_bp FROM strateji_hedefleri h JOIN ayaklar a ON a.id = h.ayak_id "
            "WHERE h.strateji_id = ? ORDER BY a.id",
            (strateji_id,),
        )
    ]


def _strateji_sozlugu(baglanti, satir):
    return {
        "id": satir["id"], "kod": satir["kod"], "ad": satir["ad"], "baslangic": satir["baslangic_tarihi"],
        "aciklama": satir["aciklama"], "hedefler": _strateji_hedefleri(baglanti, satir["id"]),
    }


def gecerli_strateji(baglanti, tarih):
    """Tarihte geçerli stratejiyi döndürür: başlangıcı tarihe eşit ya da önce olan en son strateji.

    Yoksa None döndürür.
    """
    satir = baglanti.execute(
        "SELECT * FROM stratejiler WHERE baslangic_tarihi <= ? ORDER BY baslangic_tarihi DESC LIMIT 1", (tarih,)
    ).fetchone()
    return None if satir is None else _strateji_sozlugu(baglanti, satir)


def strateji_getir(baglanti, baslangic_tarihi):
    """Stratejiyi başlangıç tarihiyle (kimliği) döndürür."""
    satir = baglanti.execute("SELECT * FROM stratejiler WHERE baslangic_tarihi = ?", (baslangic_tarihi,)).fetchone()
    if satir is None:
        raise KayitHatasi(f"{baslangic_tarihi} başlangıçlı strateji bulunamadı.")
    return _strateji_sozlugu(baglanti, satir)


def stratejiler_listesi(baglanti):
    """Bütün stratejileri başlangıç sırasıyla, hedefleriyle döndürür."""
    return [_strateji_sozlugu(baglanti, s)
            for s in baglanti.execute("SELECT * FROM stratejiler ORDER BY baslangic_tarihi").fetchall()]


def _komsu_strateji(baglanti, tarih, sonraki):
    """Tarihten önceki en son ya da sonraki ilk stratejiyi (kod, başlangıç) olarak döndürür."""
    sorgu = ("SELECT kod, baslangic_tarihi FROM stratejiler WHERE baslangic_tarihi > ? ORDER BY baslangic_tarihi"
             if sonraki else
             "SELECT kod, baslangic_tarihi FROM stratejiler WHERE baslangic_tarihi < ? "
             "ORDER BY baslangic_tarihi DESC")
    satir = baglanti.execute(sorgu + " LIMIT 1", (tarih,)).fetchone()
    return None if satir is None else (satir["kod"], satir["baslangic_tarihi"])


def strateji_ekle(baglanti, kod, ad, baslangic_tarihi, hedefler, aciklama=None, gecmis_onayli=False, kuru=False,
                  bugun=None):
    """Yeni strateji ve hedeflerini tek işlemde ekler, özetini döndürür.

    hedefler: {ayak kodu: ağırlık baz puanı}. Her ağırlık 1-10000 arası tam sayı, toplam tam 10000.
    Kod tekrar edebilir; kimlik başlangıç tarihidir ve benzersizdir. Başlangıcı bugünden önce olan
    strateji geçmiş raporları değiştirdiği için yalnızca gecmis_onayli=True ile eklenir.
    """
    try:
        baslangic_tarihi = vt.tarih_coz(baslangic_tarihi)
    except vt.GirdiHatasi as hata:
        raise KayitHatasi(str(hata)) from None
    if not STRATEJI_KOD_DESENI.match(kod or ""):
        raise KayitHatasi("Strateji kodu yalnızca harf, rakam ve _ içerebilir (en çok 30 karakter).")
    if not (ad or "").strip():
        raise KayitHatasi("Strateji adı boş olamaz.")
    if not hedefler:
        raise KayitHatasi("Stratejinin en az bir hedefi olmalı.")
    ayak_idleri = {}
    for ayak, bp in hedefler.items():
        ayak_idleri[ayak] = ayak_getir(baglanti, ayak)["id"]
        if not isinstance(bp, int) or isinstance(bp, bool):
            raise KayitHatasi(f"{ayak}: ağırlık baz puan olarak tam sayı olmalı.")
        if not 1 <= bp <= vt.AGIRLIK_TOPLAMI:
            raise KayitHatasi(f"{ayak}: ağırlık %0'dan büyük ve en çok %100 olmalı.")
    toplam = sum(hedefler.values())
    if toplam != vt.AGIRLIK_TOPLAMI:
        raise KayitHatasi(f"Ağırlıkların toplamı {vt.oran_metin(toplam)}; %100,00 olmalı.")
    var_olan = baglanti.execute(
        "SELECT kod FROM stratejiler WHERE baslangic_tarihi = ?", (baslangic_tarihi,)
    ).fetchone()
    if var_olan is not None:
        raise KayitHatasi(f"{baslangic_tarihi} tarihinde başlayan bir strateji zaten var ({var_olan['kod']}).")
    bugun_metni = _bugun(bugun).isoformat()
    gecmis = baslangic_tarihi < bugun_metni
    if gecmis and not gecmis_onayli:
        raise KayitHatasi(
            f"{baslangic_tarihi}: başlangıç tarihi geçmişte; geçmiş raporları değiştirir, ayrıca onay gerekir."
        )

    ozet = {
        "kod": kod, "ad": ad, "baslangic": baslangic_tarihi,
        "hedefler": sorted(hedefler.items(), key=lambda x: ayak_idleri[x[0]]),
        "gecmis": gecmis, "bugun_basliyor": baslangic_tarihi == bugun_metni,
        "onceki": _komsu_strateji(baglanti, baslangic_tarihi, sonraki=False),
        "sonraki": _komsu_strateji(baglanti, baslangic_tarihi, sonraki=True),
    }
    with yazma_islemi(baglanti, kuru):
        # Önce hedefler, sonra strateji satırı: strateji eklenince tetikleyici toplamı denetler
        yeni_id = baglanti.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM stratejiler").fetchone()[0]
        baglanti.executemany(
            "INSERT INTO strateji_hedefleri (strateji_id, ayak_id, agirlik_bp) VALUES (?, ?, ?)",
            [(yeni_id, ayak_idleri[ayak], bp) for ayak, bp in hedefler.items()],
        )
        baglanti.execute(
            "INSERT INTO stratejiler (id, kod, ad, baslangic_tarihi, aciklama, kayit_zamani) VALUES (?, ?, ?, ?, ?, ?)",
            (yeni_id, kod, ad, baslangic_tarihi, aciklama, vt.utc_simdi()),
        )
        ozet["id"] = yeni_id
        return ozet


def strateji_sil(baglanti, baslangic_tarihi, kuru=False, bugun=None):
    """Başlangıcı bugünden sonra olan stratejiyi hedefleriyle siler.

    Başlamış strateji (başlangıcı bugün ya da önce) geçmiş raporları taşıdığı için silinemez;
    veritabanı tetikleyicisi de bunu engeller.
    """
    try:
        baslangic_tarihi = vt.tarih_coz(baslangic_tarihi)
    except vt.GirdiHatasi as hata:
        raise KayitHatasi(str(hata)) from None
    strateji = strateji_getir(baglanti, baslangic_tarihi)
    if baslangic_tarihi <= _bugun(bugun).isoformat():
        raise KayitHatasi(f"{strateji['kod']} ({baslangic_tarihi}) başlamış; silinemez.")
    with yazma_islemi(baglanti, kuru):
        # Önce strateji, sonra hedefleri (ertelenmiş yabancı anahtar aynı işlemde buna izin verir)
        baglanti.execute("DELETE FROM stratejiler WHERE id = ?", (strateji["id"],))
        baglanti.execute("DELETE FROM strateji_hedefleri WHERE strateji_id = ?", (strateji["id"],))


# ---------------------------------------------------------------------------
# İşlemler
# ---------------------------------------------------------------------------


def _bacak_hazirla(baglanti, bacak, tarih):
    """Bacağın hesabını bulur, tek bacaklık kuralları uygular ve hesapla birlikte döndürür."""
    hesap = hesap_getir(baglanti, bacak.hesap_kod)
    if not isinstance(bacak.miktar_e8, int) or bacak.miktar_e8 == 0:
        raise KayitHatasi(f"{hesap['kod']}: miktar sıfır olamaz.")
    for ad in ("tutar_kurus", "masraf_kurus", "vergi_kurus"):
        deger = getattr(bacak, ad)
        if deger is not None and (not isinstance(deger, int) or deger < 0):
            raise KayitHatasi(f"{hesap['kod']}: {ad} eksi olamaz.")
    if tarih < hesap["acilis_tarihi"]:
        raise KayitHatasi(f"{hesap['kod']} hesabı {hesap['acilis_tarihi']} tarihinde açıldı; daha önceye kayıt girilemez.")
    if hesap["kapanis_tarihi"] is not None and tarih > hesap["kapanis_tarihi"]:
        raise KayitHatasi(f"{hesap['kod']} hesabı {hesap['kapanis_tarihi']} tarihinde kapandı.")
    if hesap["varlik_tur"] == "tl":
        try:
            kurus = vt.tl_miktar_kurus(abs(bacak.miktar_e8))
        except vt.GirdiHatasi:
            raise KayitHatasi(f"{hesap['kod']}: TL miktarı tam kuruş olmalı.") from None
        if bacak.tutar_kurus is not None and bacak.tutar_kurus != kurus:
            raise KayitHatasi(f"{hesap['kod']}: TL bacağının tutarı miktarıyla aynı olmalı.")
        bacak = Bacak(bacak.hesap_kod, bacak.miktar_e8, kurus, bacak.masraf_kurus, bacak.vergi_kurus)
    return hesap, bacak


def _tur_kurallari(tur, hazir):
    """İşlem türüne göre bacak sayısı, işaret ve tutar kurallarını uygular. hazir: [(hesap, bacak)]."""
    tl = [(h, b) for h, b in hazir if h["varlik_tur"] == "tl"]
    diger = [(h, b) for h, b in hazir if h["varlik_tur"] != "tl"]

    def masrafsiz(liste):
        for h, b in liste:
            if b.masraf_kurus or b.vergi_kurus:
                raise KayitHatasi(f"{tur}: {h['kod']} bacağında masraf ya da vergi girilemez.")

    if tur == "ACILIS":
        if any(b.miktar_e8 < 0 for _, b in hazir):
            raise KayitHatasi("Açılış bakiyesi eksi olamaz.")
        masrafsiz(hazir)
    elif tur in ("YATIRMA", "CEKME", "MASRAF"):
        if len(hazir) != 1 or len(tl) != 1:
            raise KayitHatasi(f"{tur} tek bir TL hesabında yapılır.")
        isaret_dogru = tl[0][1].miktar_e8 > 0 if tur == "YATIRMA" else tl[0][1].miktar_e8 < 0
        if not isaret_dogru:
            raise KayitHatasi(f"{tur}: tutarın yönü yanlış.")
        masrafsiz(hazir)
    elif tur in ("ALIS", "SATIS"):
        if len(hazir) != 2 or len(tl) != 1 or len(diger) != 1:
            raise KayitHatasi(f"{tur} bir TL hesabı ve bir varlık hesabıyla yapılır.")
        (th, tb), (vh, vb) = tl[0], diger[0]
        alis = tur == "ALIS"
        if (tb.miktar_e8 < 0) != alis or (vb.miktar_e8 > 0) != alis:
            raise KayitHatasi(f"{tur}: bacakların yönü yanlış.")
        if th["kurum_id"] != vh["kurum_id"]:
            raise KayitHatasi(f"{tur}: TL hesabı ile varlık hesabı aynı kurumda olmalı.")
        if vb.tutar_kurus is None:
            raise KayitHatasi(f"{tur}: varlık bacağının TL tutarı girilmeli.")
        if vb.tutar_kurus != tb.tutar_kurus:
            raise KayitHatasi(f"{tur}: TL hesabındaki tutar ({vt.kurus_metin(tb.tutar_kurus)}) ile varlığın tutarı "
                              f"({vt.kurus_metin(vb.tutar_kurus)}) aynı olmalı.")
        if vb.masraf_kurus + vb.vergi_kurus > vb.tutar_kurus and alis:
            raise KayitHatasi(f"{tur}: masraf ve vergi toplam tutarı aşamaz.")
        if alis and vb.vergi_kurus:
            raise KayitHatasi("ALIS: vergi (stopaj) yalnızca satışta girilir.")
        masrafsiz(tl)
    elif tur == "AKTARIM":
        if len(hazir) != 2:
            raise KayitHatasi("AKTARIM iki hesap arasında yapılır.")
        (h1, b1), (h2, b2) = hazir
        if h1["varlik_id"] != h2["varlik_id"]:
            raise KayitHatasi("AKTARIM: iki hesap aynı varlığı tutmalı.")
        if b1.miktar_e8 + b2.miktar_e8 != 0:
            raise KayitHatasi("AKTARIM: çıkan ve giren miktar eşit olmalı. Ücret varsa ayrı MASRAF kaydı girin.")
        masrafsiz(hazir)
        for _, b in diger:
            if b.tutar_kurus is not None:
                raise KayitHatasi("AKTARIM: varlık bacağına tutar girilmez; maliyet FIFO partileriyle taşınır.")
    elif tur == "KAR_PAYI":
        if len(hazir) != 1 or len(tl) != 1 or tl[0][1].miktar_e8 <= 0:
            raise KayitHatasi("KAR_PAYI tek bir TL hesabına giriş olarak yapılır.")
        h, b = tl[0]
        if h["hesap_tur"] not in ("katilma", "vadesiz"):
            raise KayitHatasi("KAR_PAYI yalnızca katılma ya da vadesiz hesaba yatar.")
        if b.masraf_kurus:
            raise KayitHatasi("KAR_PAYI: masraf girilmez, yalnızca stopaj (vergi) girilir.")
    else:
        raise KayitHatasi(f"Bilinmeyen ya da elle girilemeyen işlem türü: {tur}")


def _islem_yaz(baglanti, tarih, tur, hazir, karar_kaynagi, aciklama, iptal_edilen=None):
    """Başlığı ve bacakları yazar, etkilenen hesapların bakiye çizelgesini kontrol eder."""
    islem_id = baglanti.execute(
        "INSERT INTO islemler (tarih, tur, karar_kaynagi, iptal_edilen_islem_id, aciklama, kayit_zamani) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (tarih, tur, karar_kaynagi, iptal_edilen, aciklama, vt.utc_simdi()),
    ).lastrowid
    baglanti.executemany(
        "INSERT INTO islem_bacaklari (islem_id, hesap_id, miktar_e8, tutar_kurus, masraf_kurus, vergi_kurus) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(islem_id, h["id"], b.miktar_e8, b.tutar_kurus, b.masraf_kurus, b.vergi_kurus) for h, b in hazir],
    )
    for h, _ in hazir:
        _bakiye_zaman_cizelgesi_kontrol(baglanti, h)
    return islem_id


def _ozet(baglanti, islem_id, hazir, uyarilar):
    """Kaydın özetini (işlem no, bacaklar, işlem sonrası güncel bakiyeler) döndürür."""
    return {
        "islem_id": islem_id,
        "bacaklar": [
            {
                "hesap": h["kod"],
                "kurum": h["kurum_kod"],
                "varlik": h["varlik_kod"],
                "birim": h["birim"],
                "miktar_e8": b.miktar_e8,
                "tutar_kurus": b.tutar_kurus,
                "masraf_kurus": b.masraf_kurus,
                "vergi_kurus": b.vergi_kurus,
                "sonraki_bakiye_e8": hesap_bakiyesi(baglanti, h["id"]),
            }
            for h, b in hazir
        ],
        "uyarilar": uyarilar,
    }


def islem_kaydet(baglanti, tarih, tur, bacaklar, karar_kaynagi=None, aciklama=None, vade_id=None, kuru=False,
                 bugun=None):
    """İşlemi doğrulayıp kaydeder ve özetini döndürür.

    vade_id yalnızca KAR_PAYI içindir: kâr payı o vadeye bağlanır ve vade 'doldu' olur.
    """
    tarih = _tarih_kontrol(tarih, bugun)
    if tur not in vt.ISLEM_TURLERI or tur == "IPTAL":
        raise KayitHatasi(f"Geçersiz işlem türü: {tur}. İptal için islem_iptal kullanılır.")
    if karar_kaynagi is not None and karar_kaynagi not in vt.KARAR_KAYNAKLARI:
        raise KayitHatasi(f"Karar kaynağı şunlardan biri olmalı: {', '.join(vt.KARAR_KAYNAKLARI)}")
    if karar_kaynagi is None and tur not in vt.KARARSIZ_TURLER:
        raise KayitHatasi(f"{tur} işleminde karar kaynağı girilmeli.")
    if not bacaklar:
        raise KayitHatasi("İşlemin en az bir bacağı olmalı.")
    if len({b.hesap_kod for b in bacaklar}) != len(bacaklar):
        raise KayitHatasi("Aynı hesap bir işlemde iki kez geçemez.")
    if vade_id is not None and tur != "KAR_PAYI":
        raise KayitHatasi("Vade bağlantısı yalnızca KAR_PAYI işleminde kullanılır.")

    hazir = [_bacak_hazirla(baglanti, b, tarih) for b in bacaklar]
    _tur_kurallari(tur, hazir)
    uyarilar = [
        f"{h['kod']}: maliyet bilinmiyor olarak kaydedilecek."
        for h, b in hazir
        if h["varlik_tur"] != "tl" and b.miktar_e8 > 0 and b.tutar_kurus is None and tur == "ACILIS"
    ]

    with yazma_islemi(baglanti, kuru):
        islem_id = _islem_yaz(baglanti, tarih, tur, hazir, karar_kaynagi, aciklama)
        if vade_id is not None:
            vade = baglanti.execute("SELECT * FROM vadeler WHERE id = ?", (vade_id,)).fetchone()
            if vade is None:
                raise KayitHatasi(f"Vade bulunamadı: {vade_id}")
            if vade["kar_payi_islem_id"] is not None:
                raise KayitHatasi(f"{vade_id} numaralı vadeye zaten kâr payı bağlanmış.")
            if vade["durum"] != "acik":
                raise KayitHatasi(f"{vade_id} numaralı vade açık değil ({vade['durum']}); kâr payı bağlanamaz.")
            if vade["hesap_id"] != hazir[0][0]["id"]:
                raise KayitHatasi(f"{vade_id} numaralı vade başka bir hesaba ait; kâr payı o hesaba yatmalı.")
            if tarih < vade["baslangic_tarihi"]:
                raise KayitHatasi("Kâr payı tarihi vade başlangıcından önce olamaz.")
            baglanti.execute(
                "UPDATE vadeler SET kar_payi_islem_id = ?, durum = 'doldu' WHERE id = ?", (islem_id, vade_id)
            )
        return _ozet(baglanti, islem_id, hazir, uyarilar)


def islem_iptal(baglanti, islem_id, aciklama=None, kuru=False):
    """İşlemi, bacaklarının tersini içeren bir IPTAL kaydıyla geri alır.

    Ters kayıt asıl işlemin tarihiyle yazılır; böylece geçmiş bakiyeler de düzelir.
    """
    asil = baglanti.execute("SELECT * FROM islemler WHERE id = ?", (islem_id,)).fetchone()
    if asil is None:
        raise KayitHatasi(f"İşlem bulunamadı: {islem_id}")
    if asil["tur"] == "IPTAL":
        raise KayitHatasi("IPTAL kaydı iptal edilemez.")
    if baglanti.execute("SELECT 1 FROM islemler WHERE iptal_edilen_islem_id = ?", (islem_id,)).fetchone():
        raise KayitHatasi(f"{islem_id} numaralı işlem zaten iptal edilmiş.")
    bacaklar = baglanti.execute(
        "SELECT b.*, h.kod AS hesap_kod FROM islem_bacaklari b JOIN hesaplar h ON h.id = b.hesap_id "
        "WHERE b.islem_id = ? ORDER BY b.id",
        (islem_id,),
    ).fetchall()
    hazir = [
        (hesap_getir(baglanti, b["hesap_kod"]),
         Bacak(b["hesap_kod"], -b["miktar_e8"], b["tutar_kurus"], b["masraf_kurus"], b["vergi_kurus"]))
        for b in bacaklar
    ]
    aciklama = aciklama or f"{islem_id} numaralı işlemin iptali"
    with yazma_islemi(baglanti, kuru):
        yeni_id = _islem_yaz(baglanti, asil["tarih"], "IPTAL", hazir, None, aciklama, iptal_edilen=islem_id)
        baglanti.execute(
            "UPDATE vadeler SET kar_payi_islem_id = NULL, durum = 'acik' WHERE kar_payi_islem_id = ?", (islem_id,)
        )
        return _ozet(baglanti, yeni_id, hazir, [])


# ---------------------------------------------------------------------------
# Vadeler ve fiyatlar
# ---------------------------------------------------------------------------


def vade_ac(baglanti, hesap_kod, baslangic, bitis, anapara_kurus, beklenen_oran_bp=None, kuru=False, bugun=None):
    """Katılma hesabına vade kaydı ekler ve id'sini döndürür.

    Başlangıç bugünden en fazla VADE_EN_FAZLA_ILERI_GUN gün ileri olabilir; bitiş başlangıçtan sonra olmalı.
    """
    baslangic = _tarih_kontrol(baslangic, bugun, ileri_gun=VADE_EN_FAZLA_ILERI_GUN)
    try:
        bitis = vt.tarih_coz(bitis)
    except vt.GirdiHatasi as hata:
        raise KayitHatasi(str(hata)) from None
    if bitis <= baslangic:
        raise KayitHatasi("Vade bitişi başlangıçtan sonra olmalı.")
    hesap = hesap_getir(baglanti, hesap_kod)
    if hesap["hesap_tur"] != "katilma":
        raise KayitHatasi("Vade yalnızca katılma hesabına girilir.")
    if not isinstance(anapara_kurus, int) or anapara_kurus <= 0:
        raise KayitHatasi("Anapara pozitif olmalı.")
    if beklenen_oran_bp is not None and not 0 <= beklenen_oran_bp <= 100000:
        raise KayitHatasi("Oran %0 ile %1000 arasında olmalı.")
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute(
            "INSERT INTO vadeler (hesap_id, baslangic_tarihi, bitis_tarihi, anapara_kurus, beklenen_oran_bp) "
            "VALUES (?, ?, ?, ?, ?)",
            (hesap["id"], baslangic, bitis, anapara_kurus, beklenen_oran_bp),
        ).lastrowid


def vade_kapat(baglanti, vade_id, durum, kuru=False):
    """Açık vadenin durumunu 'doldu' ya da 'bozuldu' yapar."""
    if durum not in ("doldu", "bozuldu"):
        raise KayitHatasi("Durum 'doldu' ya da 'bozuldu' olmalı.")
    with yazma_islemi(baglanti, kuru):
        imlec = baglanti.execute("UPDATE vadeler SET durum = ? WHERE id = ? AND durum = 'acik'", (durum, vade_id))
        if imlec.rowcount != 1:
            raise KayitHatasi(f"{vade_id} numaralı açık vade bulunamadı.")


def fiyat_ekle(baglanti, varlik_kod, tarih, fiyat_e8, kuru=False, bugun=None):
    """Elle girilen birim fiyatı (TL) kaydeder ve id'sini döndürür."""
    tarih = _tarih_kontrol(tarih, bugun)
    varlik = varlik_getir(baglanti, varlik_kod)
    if varlik["tur"] == "tl":
        raise KayitHatasi("TL'nin fiyatı her zaman 1'dir; fiyat girilmez.")
    if not isinstance(fiyat_e8, int) or fiyat_e8 <= 0:
        raise KayitHatasi("Fiyat pozitif olmalı.")
    var_olan = baglanti.execute(
        "SELECT id, fiyat_e8 FROM fiyatlar WHERE varlik_id = ? AND tarih = ? AND kaynak = 'elle'",
        (varlik["id"], tarih),
    ).fetchone()
    if var_olan is not None:
        raise KayitHatasi(
            f"{varlik_kod} için {tarih} tarihli elle fiyat zaten var ({vt.fiyat_metin(var_olan['fiyat_e8'])}, "
            f"no {var_olan['id']}). Değiştirmek için önce 'fiyat-sil {var_olan['id']}'."
        )
    with yazma_islemi(baglanti, kuru):
        return baglanti.execute(
            "INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, eklenme_zamani) VALUES (?, ?, ?, 'elle', ?)",
            (varlik["id"], tarih, fiyat_e8, vt.utc_simdi()),
        ).lastrowid


def fiyat_sil(baglanti, fiyat_id, kuru=False):
    """Tek bir fiyat satırını siler. Fiyat bir işlem kaydı değildir."""
    with yazma_islemi(baglanti, kuru):
        imlec = baglanti.execute("DELETE FROM fiyatlar WHERE id = ?", (fiyat_id,))
        if imlec.rowcount != 1:
            raise KayitHatasi(f"Fiyat bulunamadı: {fiyat_id}")


# ---------------------------------------------------------------------------
# Piyasa kodları ve toplu fiyat yükleme
# ---------------------------------------------------------------------------

# Kaynağa göre dış kod biçimi. TEFAS fon kodunun 3 karakter olması gözleme dayanır (resmî kural doğrulanmadı).
PIYASA_KODU_DESENLERI = {
    "tefas_dosya": re.compile(r"[A-Z0-9]{3}"),
    "binance": re.compile(r"[A-Z0-9]{2,20}"),
}
PIYASA_KODU_ADLARI = {"tefas_dosya": "TEFAS fon kodu", "binance": "Binance taban varlığı"}
PIYASA_KODU_BICIMLERI = {"tefas_dosya": "3 karakter", "binance": "2-20 karakter"}
# Varlık türü -> o türü fiyatlayan kaynak
TURUN_KAYNAGI = {tur: kaynak for kaynak, tur in vt.PIYASA_KAYNAKLARI.items()}
_SHA256_DESENI = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class PiyasaFiyati:
    """Yükleyicilerin ortak tek fiyat kaydı (TL birim fiyatı, fiyat_e8)."""

    varlik_id: int
    tarih: str
    fiyat_e8: int
    kaynak_ayrinti: str


@dataclass
class YuklemeOzeti:
    """Bir yüklemede yazılan, aynı değerle zaten bulunduğu için atlanan ve çakışan kayıtlar.

    Her eleman bir sözlüktür: varlik, tarih, fiyat_e8; çakışmada ayrıca var_olan_id ve var_olan_fiyat_e8;
    ustun_kaynak'ta (aynı gün daha öncelikli kaynakta fiyat var) kaynak ve kaynak_fiyat_e8.
    """

    yazilan: list = field(default_factory=list)
    ayni: list = field(default_factory=list)
    cakisan: list = field(default_factory=list)
    ustun_kaynak: list = field(default_factory=list)


class FiyatCakismasi(KayitHatasi):
    """Yüklenen fiyat, aynı varlık, tarih ve kaynak için veritabanındaki değerden farklı."""

    def __init__(self, kaynak, cakisanlar):
        self.cakisanlar = cakisanlar
        satirlar = [
            f"  {c['varlik']} {c['tarih']}: veritabanında {vt.fiyat_metin(c['var_olan_fiyat_e8'])} "
            f"({kaynak}, no {c['var_olan_id']}), yüklenen {vt.fiyat_metin(c['fiyat_e8'])}"
            for c in cakisanlar
        ]
        ornek = cakisanlar[0]["var_olan_id"]
        super().__init__(
            f"{len(cakisanlar)} fiyat veritabanındakinden farklı; hiçbir şey yazılmadı.\n" + "\n".join(satirlar)
            + "\n  Yüklenen değer doğruysa önce eski satırı silin "
            f"(örnek: 'python islem_ekle.py fiyat-sil {ornek}'), sonra yüklemeyi tekrarlayın. "
            "Değilse dosyayı yeniden indirin."
        )


def piyasa_kodu_dogrula(kaynak, kod):
    """Dış kodun kaynağın biçimine uyduğunu denetler ve kodu döndürür."""
    if not isinstance(kod, str) or not PIYASA_KODU_DESENLERI[kaynak].fullmatch(kod):
        raise KayitHatasi(f"{PIYASA_KODU_ADLARI[kaynak]} yalnızca büyük harf (A-Z) ve rakamdan oluşur "
                          f"({PIYASA_KODU_BICIMLERI[kaynak]}): {kod!r}")
    return kod


def piyasa_kodu_belirle(baglanti, varlik_kod, kod, kuru=False):
    """Varlığın dış piyasa kodunu yazar, değiştirir ya da (kod=None) kaldırır.

    Yalnızca fon (TEFAS) ve kripto (Binance) varlıkları için. Değişiklik DELETE + INSERT ile tek işlemde yapılır.
    """
    varlik = varlik_getir(baglanti, varlik_kod)
    kaynak = TURUN_KAYNAGI.get(varlik["tur"])
    if kaynak is None:
        raise KayitHatasi(f"{varlik_kod} {varlik['tur']} türünde; piyasa kodu yalnızca fon ve kripto varlıklarına "
                          "girilir.")
    if kod is not None:
        piyasa_kodu_dogrula(kaynak, kod)
        var_olan = baglanti.execute(
            "SELECT v.kod FROM piyasa_kodlari p JOIN varliklar v ON v.id = p.varlik_id "
            "WHERE p.kaynak = ? AND p.kod = ? AND p.varlik_id <> ?",
            (kaynak, kod, varlik["id"]),
        ).fetchone()
        if var_olan is not None:
            raise KayitHatasi(f"{kod} kodu zaten {var_olan['kod']} varlığına bağlı.")
    with yazma_islemi(baglanti, kuru):
        baglanti.execute("DELETE FROM piyasa_kodlari WHERE varlik_id = ?", (varlik["id"],))
        if kod is not None:
            baglanti.execute(
                "INSERT INTO piyasa_kodlari (varlik_id, kaynak, kod) VALUES (?, ?, ?)", (varlik["id"], kaynak, kod)
            )


def piyasa_kodlari(baglanti, kaynak):
    """Kaynağa eşlenmiş varlıkları (varlik_id, varlik_kod, kod) kod sırasıyla döndürür."""
    return baglanti.execute(
        "SELECT p.varlik_id, v.kod AS varlik_kod, p.kod FROM piyasa_kodlari p JOIN varliklar v ON v.id = p.varlik_id "
        "WHERE p.kaynak = ? ORDER BY p.kod",
        (kaynak,),
    ).fetchall()


def varlik_miktari(baglanti, varlik_id, tarih):
    """Varlığın bütün hesaplarındaki toplam miktarı (miktar_e8) tarih günü sonu itibarıyla döndürür."""
    return baglanti.execute(
        "SELECT COALESCE(SUM(b.miktar_e8), 0) FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "JOIN hesaplar h ON h.id = b.hesap_id WHERE h.varlik_id = ? AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU,
        (varlik_id, tarih),
    ).fetchone()[0]


def eslenmemis_varliklar(baglanti, kaynak, tarih):
    """Kaynağın türünde olup eşlenmemiş ve tarihte miktarı sıfırdan büyük olan varlıkların kodları.

    Satılmış (miktarı 0) ya da hiç alınmamış varlık için uyarı çıkmaz.
    """
    adaylar = baglanti.execute(
        "SELECT v.id, v.kod FROM varliklar v WHERE v.tur = ? "
        "AND NOT EXISTS (SELECT 1 FROM piyasa_kodlari p WHERE p.varlik_id = v.id) ORDER BY v.kod",
        (vt.PIYASA_KAYNAKLARI[kaynak],),
    ).fetchall()
    return [a["kod"] for a in adaylar if varlik_miktari(baglanti, a["id"], tarih) > 0]


def _oncelik(kaynak):
    return vt.FIYAT_KAYNAKLARI.index(kaynak)


def fiyatlari_yukle(baglanti, kaynak, fiyatlar, dosya_sha256=None, kuru=False, bugun=None):
    """Bir kaynağın fiyat listesini tek işlemde yazar ve özetini döndürür.

    Aynı (varlık, tarih, kaynak) aynı değerle varsa atlanır. Farklı değerle varsa hiçbir şey yazılmaz
    ve FiyatCakismasi verilir (üzerine yazma yok; INSERT OR REPLACE ve UPSERT kullanılmaz).
    dosya_sha256 yalnızca bu yüklemede yazılan satırlara konur.
    """
    if kaynak not in vt.PIYASA_KAYNAKLARI:
        raise KayitHatasi(f"Toplu yükleme kaynağı şunlardan biri olmalı: {', '.join(vt.PIYASA_KAYNAKLARI)}")
    if dosya_sha256 is not None and not _SHA256_DESENI.fullmatch(dosya_sha256):
        raise KayitHatasi("Dosya SHA-256 değeri 64 küçük onaltılık karakter olmalı.")
    tur = vt.PIYASA_KAYNAKLARI[kaynak]
    varlik_kodlari, gorulen = {}, set()
    for f in fiyatlar:
        if not isinstance(f, PiyasaFiyati):
            raise KayitHatasi("Fiyat kaydı PiyasaFiyati olmalı.")
        if _tarih_kontrol(f.tarih, bugun) != f.tarih:
            raise KayitHatasi(f"{f.tarih!r}: tarih YYYY-AA-GG biçiminde, boşluksuz olmalı.")
        if not isinstance(f.fiyat_e8, int) or isinstance(f.fiyat_e8, bool) or f.fiyat_e8 <= 0:
            raise KayitHatasi(f"{f.tarih}: fiyat pozitif tam sayı (fiyat_e8) olmalı.")
        if f.varlik_id not in varlik_kodlari:
            varlik = baglanti.execute("SELECT kod, tur FROM varliklar WHERE id = ?", (f.varlik_id,)).fetchone()
            if varlik is None:
                raise KayitHatasi(f"Varlık bulunamadı (no {f.varlik_id}).")
            if varlik["tur"] != tur:
                raise KayitHatasi(f"{varlik['kod']} {varlik['tur']} türünde; {kaynak} fiyatı yalnızca {tur} "
                                  "varlığına yazılır.")
            varlik_kodlari[f.varlik_id] = varlik["kod"]
        anahtar = (f.varlik_id, f.tarih)
        if anahtar in gorulen:
            raise KayitHatasi(f"{varlik_kodlari[f.varlik_id]} {f.tarih}: aynı varlık ve tarih listede iki kez var.")
        gorulen.add(anahtar)

    ozet = YuklemeOzeti()
    zaman = vt.utc_simdi()
    with yazma_islemi(baglanti, kuru):
        for f in fiyatlar:
            kayit = {"varlik": varlik_kodlari[f.varlik_id], "tarih": f.tarih, "fiyat_e8": f.fiyat_e8}
            var_olan = baglanti.execute(
                "SELECT id, fiyat_e8 FROM fiyatlar WHERE varlik_id = ? AND tarih = ? AND kaynak = ?",
                (f.varlik_id, f.tarih, kaynak),
            ).fetchone()
            if var_olan is None:
                baglanti.execute(
                    "INSERT INTO fiyatlar (varlik_id, tarih, fiyat_e8, kaynak, kaynak_ayrinti, dosya_sha256, "
                    "eklenme_zamani) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (f.varlik_id, f.tarih, f.fiyat_e8, kaynak, f.kaynak_ayrinti, dosya_sha256, zaman),
                )
                ozet.yazilan.append(kayit)
            elif var_olan["fiyat_e8"] == f.fiyat_e8:
                ozet.ayni.append(kayit)
            else:
                ozet.cakisan.append({**kayit, "var_olan_id": var_olan["id"],
                                     "var_olan_fiyat_e8": var_olan["fiyat_e8"]})
            ustun = baglanti.execute(
                "SELECT kaynak, fiyat_e8 FROM fiyatlar WHERE varlik_id = ? AND tarih = ? AND kaynak <> ? "
                "ORDER BY " + vt.FIYAT_ONCELIGI_SQL + " LIMIT 1",
                (f.varlik_id, f.tarih, kaynak),
            ).fetchone()
            if ustun is not None and _oncelik(ustun["kaynak"]) < _oncelik(kaynak):
                ozet.ustun_kaynak.append({**kayit, "kaynak": ustun["kaynak"], "kaynak_fiyat_e8": ustun["fiyat_e8"]})
        if ozet.cakisan:
            raise FiyatCakismasi(kaynak, ozet.cakisan)
    return ozet
