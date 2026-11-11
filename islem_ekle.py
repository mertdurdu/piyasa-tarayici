"""İşlem veritabanına komut satırından kayıt girme.

Eksik bilgiler sırayla sorulur, her girdi hemen doğrulanır. Kayıt önce kaydedilmeden
denetlenir (bütün kurallar ve veritabanı kısıtları çalışır), özet gösterilir ve
onay istenir. Varsayılan cevap "hayır"dır.

Kullanım örnekleri:
  python islem_ekle.py kur
  python islem_ekle.py kurum-ekle
  python islem_ekle.py hesap-ekle
  python islem_ekle.py acilis
  python islem_ekle.py alis
  python islem_ekle.py fiyat
  python islem_ekle.py liste --son 20
  python islem_ekle.py iptal 12
Tüm komutlar: python islem_ekle.py -h
"""

import argparse
import re
import sqlite3
import sys
from datetime import date

import portfoy_kayit as pk
import veritabani as vt
from config import VERITABANI_YOLU
from portfoy_durum import tablo_yaz

KARAR_ETIKETLERI = {
    "yillik_dengeleme": "Yıllık dengeleme",
    "duzenli_birikim": "Düzenli birikim",
    "kendi_kararim": "Kendi kararım",
}
KOVA_ETIKETLERI = {"P10": "P10", "ACIL": "Acil durum", "PLAN_DISI": "Plan dışı"}
FIYAT_ACIKLAMALARI = {
    "metal": "Bankanın sizden ALIŞ fiyatını (yani sizin SATIŞ fiyatınızı) girin, TL/gram.",
    "fon": "Fonun birim pay fiyatını girin, TL.",
    "kripto": "Coinin TL fiyatını girin (1 adet için).",
}
KOD_DESENI = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
VARLIK_KOD_DESENI = re.compile(r"^[A-Za-z0-9_]{1,30}$")


class Vazgecildi(Exception):
    """Kullanıcı girişi yarıda kesti."""


# ---------------------------------------------------------------------------
# Girdi yardımcıları
# ---------------------------------------------------------------------------


def sor(mesaj, coz=lambda x: x, varsayilan=None, bos_olabilir=False):
    """Geçerli bir cevap gelene kadar sorar; boş cevapta varsayılanı ya da None'ı döndürür."""
    while True:
        ek = f" [{varsayilan}]" if varsayilan is not None else (" (boş geçilebilir)" if bos_olabilir else "")
        try:
            metin = input(f"{mesaj}{ek}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise Vazgecildi from None
        if not metin:
            if varsayilan is not None:
                metin = varsayilan
            elif bos_olabilir:
                return None
            else:
                print("  Boş bırakılamaz.")
                continue
        try:
            return coz(metin)
        except (vt.GirdiHatasi, pk.KayitHatasi) as hata:
            print(f"  {hata}")


def sec(mesaj, secenekler, bos_olabilir=False, bos_etiketi="yok"):
    """Numaralı listeden seçim yaptırır. secenekler: [(değer, etiket)]."""
    if not secenekler and not bos_olabilir:
        raise pk.KayitHatasi(f"{mesaj}: seçilebilecek kayıt yok.")
    print(mesaj)
    for i, (_, etiket) in enumerate(secenekler, start=1):
        print(f"  {i}) {etiket}")
    if bos_olabilir:
        print(f"  (boş: {bos_etiketi})")

    def coz(metin):
        if not metin.isdigit() or not 1 <= int(metin) <= len(secenekler):
            raise vt.GirdiHatasi("Listedeki numaralardan birini girin.")
        return secenekler[int(metin) - 1][0]

    return sor("Seçiminiz", coz, bos_olabilir=bos_olabilir)


def onayla(soru="Kaydedilsin mi?"):
    """e/h sorar; yalnızca 'e' onaydır."""
    try:
        cevap = input(f"{soru} (e/h) [h]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        raise Vazgecildi from None
    return cevap in ("e", "evet")


def kod_coz(metin):
    if not KOD_DESENI.match(metin):
        raise vt.GirdiHatasi("Kod küçük harfle başlamalı; yalnızca a-z, 0-9 ve _ (en çok 30 karakter).")
    return metin


def varlik_kod_coz(metin):
    if not VARLIK_KOD_DESENI.match(metin):
        raise vt.GirdiHatasi("Kod yalnızca harf, rakam ve _ içerebilir (en çok 30 karakter).")
    return metin


def tarih_sor(mesaj="Tarih (YYYY-AA-GG)", varsayilan_bugun=True, gelecek_olabilir=False):
    def coz(metin):
        tarih = vt.tarih_coz(metin)
        if not gelecek_olabilir and tarih > date.today().isoformat():
            raise vt.GirdiHatasi(f"{tarih}: gelecek tarihli kayıt girilemez.")
        return tarih
    return sor(mesaj, coz, varsayilan=date.today().isoformat() if varsayilan_bugun else None)


def pozitif(coz):
    """Sıfırı reddeden çözücü üretir."""
    def sar(metin):
        deger = coz(metin)
        if deger == 0:
            raise vt.GirdiHatasi("Sıfır olamaz.")
        return deger
    return sar


def karar_sor(zorunlu=True):
    return sec("Karar kaynağı:", list(KARAR_ETIKETLERI.items()), bos_olabilir=not zorunlu)


def hesap_etiketi(baglanti, h):
    kova = KOVA_ETIKETLERI.get(h["kova_kod"], "dağıtılmamış nakit")
    bakiye = pk.hesap_bakiyesi(baglanti, h["id"])
    return f"{h['kod']} ({h['kurum_kod']}, {h['varlik_kod']}, {kova}, bakiye {pk.birimli_miktar(bakiye, h['birim'])})"


def hesap_sec(baglanti, mesaj, kosul=lambda h: True):
    hesaplar = [h for h in pk.hesaplar_listesi(baglanti) if h["kapanis_tarihi"] is None and kosul(h)]
    return pk.hesap_getir(baglanti, sec(mesaj, [(h["kod"], hesap_etiketi(baglanti, h)) for h in hesaplar]))


def miktar_sor(hesap, mesaj="Miktar"):
    tl_mi = hesap["varlik_tur"] == "tl"
    return sor(f"{mesaj} ({hesap['birim']})", pozitif(lambda m: vt.miktar_coz(m, tl_mi=tl_mi)))


def tutar_sor(mesaj, varsayilan=None, bos_olabilir=False, sifir_olabilir=False):
    coz = vt.tutar_coz if sifir_olabilir else pozitif(vt.tutar_coz)
    return sor(f"{mesaj} (TL)", coz, varsayilan=varsayilan, bos_olabilir=bos_olabilir)


def tl_bacak(hesap, kurus):
    """TL hesabı için işaretli kuruştan bacak üretir."""
    return pk.Bacak(hesap["kod"], kurus * vt.KURUS_BASINA_MIKTAR)


# ---------------------------------------------------------------------------
# Özet ve kayıt
# ---------------------------------------------------------------------------


def islem_ozeti_yaz(tur, tarih, karar, aciklama, ozet):
    print("\nÖZET")
    print(f"  İşlem: {tur}, tarih {tarih}, karar kaynağı: {KARAR_ETIKETLERI.get(karar, '-')}")
    if aciklama:
        print(f"  Açıklama: {aciklama}")
    satirlar = [
        [b["hesap"], b["kurum"], b["varlik"], f"{vt.miktar_metin(b['miktar_e8'])} {b['birim']}",
         "bilinmiyor" if b["tutar_kurus"] is None else vt.kurus_metin(b["tutar_kurus"]),
         vt.kurus_metin(b["masraf_kurus"]), vt.kurus_metin(b["vergi_kurus"]),
         f"{vt.miktar_metin(b['sonraki_bakiye_e8'])} {b['birim']}"]
        for b in ozet["bacaklar"]
    ]
    tablo_yaz(["Hesap", "Kurum", "Varlık", "Miktar", "Tutar TL", "Masraf TL", "Vergi TL", "Sonraki bakiye"],
              satirlar, sola=(0, 1, 2))
    for uyari in ozet["uyarilar"]:
        print(f"  Uyarı: {uyari}")


def islem_tamamla(baglanti, tarih, tur, bacaklar, karar=None, vade_id=None):
    """İşlemi kaydetmeden denetler, özetler, onay alırsa kaydeder."""
    aciklama = sor("Açıklama", bos_olabilir=True)
    ozet = pk.islem_kaydet(baglanti, tarih, tur, bacaklar, karar, aciklama, vade_id=vade_id, kuru=True)
    islem_ozeti_yaz(tur, tarih, karar, aciklama, ozet)
    if not onayla():
        print("Kaydedilmedi.")
        return
    ozet = pk.islem_kaydet(baglanti, tarih, tur, bacaklar, karar, aciklama, vade_id=vade_id)
    print(f"Kaydedildi: işlem no {ozet['islem_id']}.")


def tanim_tamamla(ozet_satirlari, kaydet):
    """Tanım kaydını önce kuru çalıştırır, özetler, onay alırsa kaydeder."""
    kaydet(True)
    print("\nÖZET")
    for satir in ozet_satirlari:
        print(f"  {satir}")
    if not onayla():
        print("Kaydedilmedi.")
        return
    sonuc = kaydet(False)
    print("Kaydedildi." + (f" No: {sonuc}." if isinstance(sonuc, int) else ""))


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------


def k_kurum_ekle(b, s):
    kod = sor("Kurum kodu (örnek: banka1)", kod_coz)
    ad = sor("Kurum adı")
    tanim_tamamla([f"Kurum: {kod} - {ad}"], lambda kuru: pk.kurum_ekle(b, kod, ad, kuru=kuru))


def k_varlik_ekle(b, s):
    kod = sor("Varlık kodu (örnek: BTC)", varlik_kod_coz)
    ad = sor("Varlık adı")
    tur = sec("Tür:", [(t, t) for t in vt.VARLIK_TURLERI])
    birim = "TL" if tur == "tl" else sec("Birim:", [(x, x) for x in vt.BIRIMLER if x != "TL"])
    ayak = sec("P10 ayağı:", [(a, a) for a in vt.P10_AYAKLARI], bos_olabilir=True, bos_etiketi="P10'da değil")
    tanim_tamamla([f"Varlık: {kod} - {ad}", f"Tür: {tur}, birim: {birim}, P10 ayağı: {ayak or '-'}"],
                  lambda kuru: pk.varlik_ekle(b, kod, ad, tur, birim, ayak, kuru=kuru))


def k_hesap_ekle(b, s):
    kod = sor("Hesap kodu (örnek: a_altin)", kod_coz)
    kurumlar = b.execute("SELECT kod, ad FROM kurumlar ORDER BY kod").fetchall()
    kurum = sec("Kurum:", [(k["kod"], f"{k['kod']} - {k['ad']}") for k in kurumlar])
    varliklar = b.execute("SELECT kod, ad, tur FROM varliklar ORDER BY kod").fetchall()
    varlik = sec("Varlık:", [(v["kod"], f"{v['kod']} - {v['ad']} ({v['tur']})") for v in varliklar])
    v = pk.varlik_getir(b, varlik)
    # Yalnızca bu varlığa uyan kova ve hesap türleri sunulur; son denetim yine portfoy_kayit'tadır
    kovalar = [(k, e) for k, e in KOVA_ETIKETLERI.items() if k != "P10" or v["p10_ayagi"] is not None]
    kova = sec("Kova:", kovalar, bos_olabilir=v["tur"] == "tl", bos_etiketi="kovasız, dağıtılmamış nakit")
    tur = sec("Hesap türü:", [(t, t) for t, uyan in pk.HESAP_VARLIK_UYUMU.items() if v["tur"] in uyan])
    acilis = tarih_sor("Açılış tarihi (YYYY-AA-GG)")
    aciklama = sor("Açıklama", bos_olabilir=True)
    tanim_tamamla(
        [f"Hesap: {kod}", f"Kurum: {kurum}, varlık: {varlik}, kova: {KOVA_ETIKETLERI.get(kova, 'dağıtılmamış nakit')}",
         f"Tür: {tur}, açılış: {acilis}"],
        lambda kuru: pk.hesap_ekle(b, kod, kurum, varlik, kova, tur, acilis, aciklama, kuru=kuru),
    )


def k_kova_hedef(b, s):
    kova = s.kova or sec("Kova:", list(KOVA_ETIKETLERI.items()))
    hedef = vt.tutar_coz(s.tutar) if s.tutar else tutar_sor("Hedef tutar")
    tanim_tamamla([f"Kova {kova} hedefi: {vt.kurus_metin(hedef)} TL"],
                  lambda kuru: pk.kova_hedef_belirle(b, kova, hedef, kuru=kuru))


def k_acilis(b, s):
    print("Açılış bakiyesi: hesapları tek tek seçin; bitirmek için boş bırakın.")
    tarih = tarih_sor()
    bacaklar, secilen = [], set()
    while True:
        hesaplar = [h for h in pk.hesaplar_listesi(b) if h["kapanis_tarihi"] is None and h["kod"] not in secilen]
        kod = sec("Hesap:", [(h["kod"], hesap_etiketi(b, h)) for h in hesaplar], bos_olabilir=True,
                  bos_etiketi="bitir")
        if kod is None:
            break
        hesap = pk.hesap_getir(b, kod)
        miktar = miktar_sor(hesap)
        tutar = None
        if hesap["varlik_tur"] != "tl":
            tutar = tutar_sor("Toplam maliyet; bilinmiyorsa boş bırakın", bos_olabilir=True, sifir_olabilir=True)
        bacaklar.append(pk.Bacak(kod, miktar, tutar))
        secilen.add(kod)
    if not bacaklar:
        print("Hesap seçilmedi, kayıt yapılmadı.")
        return
    islem_tamamla(b, tarih, "ACILIS", bacaklar)


def _alis_satis(b, tur):
    tarih = tarih_sor()
    karar = karar_sor()
    varlik_h = hesap_sec(b, "Varlık hesabı:", lambda h: h["varlik_tur"] != "tl")
    tl_h = hesap_sec(b, "TL hesabı (aynı kurum):",
                     lambda h: h["varlik_tur"] == "tl" and h["kurum_id"] == varlik_h["kurum_id"])
    miktar = miktar_sor(varlik_h)
    if tur == "ALIS":
        tutar = tutar_sor("Ödenen toplam tutar, masraf dahil")
        masraf = tutar_sor("Bunun içindeki masraf (komisyon, BSMV)", varsayilan="0", sifir_olabilir=True)
        vergi = 0
        bacaklar = [tl_bacak(tl_h, -tutar), pk.Bacak(varlik_h["kod"], miktar, tutar, masraf)]
    else:
        tutar = tutar_sor("Hesaba geçen net tutar, masraf ve vergi düşülmüş")
        masraf = tutar_sor("Düşülen masraf", varsayilan="0", sifir_olabilir=True)
        vergi = tutar_sor("Düşülen vergi (stopaj)", varsayilan="0", sifir_olabilir=True)
        bacaklar = [pk.Bacak(varlik_h["kod"], -miktar, tutar, masraf, vergi), tl_bacak(tl_h, tutar)]
    islem_tamamla(b, tarih, tur, bacaklar, karar)


def k_alis(b, s):
    _alis_satis(b, "ALIS")


def k_satis(b, s):
    _alis_satis(b, "SATIS")


def _tek_tl(b, tur, isaret, karar_zorunlu):
    tarih = tarih_sor()
    karar = karar_sor(zorunlu=karar_zorunlu)
    hesap = hesap_sec(b, "TL hesabı:", lambda h: h["varlik_tur"] == "tl")
    tutar = tutar_sor("Tutar")
    islem_tamamla(b, tarih, tur, [tl_bacak(hesap, isaret * tutar)], karar)


def k_yatir(b, s):
    _tek_tl(b, "YATIRMA", 1, True)


def k_cek(b, s):
    _tek_tl(b, "CEKME", -1, True)


def k_masraf(b, s):
    _tek_tl(b, "MASRAF", -1, False)


def k_aktar(b, s):
    tarih = tarih_sor()
    karar = karar_sor()
    kaynak = hesap_sec(b, "Çıkan hesap:")
    hedef = hesap_sec(b, "Giren hesap (aynı varlık):",
                      lambda h: h["varlik_id"] == kaynak["varlik_id"] and h["id"] != kaynak["id"])
    miktar = miktar_sor(kaynak)
    print("  Not: Aktarım ücreti varsa ayrıca 'masraf' komutuyla girin.")
    islem_tamamla(b, tarih, "AKTARIM", [pk.Bacak(kaynak["kod"], -miktar), pk.Bacak(hedef["kod"], miktar)], karar)


def k_kar_payi(b, s):
    tarih = tarih_sor()
    hesap = hesap_sec(b, "Kâr payının yattığı hesap:",
                      lambda h: h["varlik_tur"] == "tl" and h["hesap_tur"] in ("katilma", "vadesiz"))
    tutar = tutar_sor("Yatan net kâr payı")
    stopaj = tutar_sor("Kesilen stopaj", varsayilan="0", sifir_olabilir=True)
    vadeler = b.execute(
        "SELECT vd.id, h.kod, vd.baslangic_tarihi, vd.bitis_tarihi, vd.anapara_kurus FROM vadeler vd "
        "JOIN hesaplar h ON h.id = vd.hesap_id WHERE vd.durum = 'acik' AND vd.kar_payi_islem_id IS NULL "
        "AND vd.hesap_id = ? ORDER BY vd.bitis_tarihi",
        (hesap["id"],),
    ).fetchall()
    vade_id = sec("Bağlanacak vade:", [
        (v["id"], f"{v['id']}: {v['kod']}, {v['baslangic_tarihi']} - {v['bitis_tarihi']}, "
                  f"anapara {vt.kurus_metin(v['anapara_kurus'])}") for v in vadeler
    ], bos_olabilir=True, bos_etiketi="vadeye bağlama")
    bacak = pk.Bacak(hesap["kod"], tutar * vt.KURUS_BASINA_MIKTAR, vergi_kurus=stopaj)
    islem_tamamla(b, tarih, "KAR_PAYI", [bacak], vade_id=vade_id)


def k_vade_ac(b, s):
    hesap = hesap_sec(b, "Katılma hesabı:", lambda h: h["hesap_tur"] == "katilma")
    baslangic = tarih_sor("Vade başlangıcı (YYYY-AA-GG)")
    bitis = tarih_sor("Vade sonu (YYYY-AA-GG)", varsayilan_bugun=False, gelecek_olabilir=True)
    anapara = tutar_sor("Anapara")
    oran = sor("İlan edilen yıllık brüt kâr payı oranı, % (örnek: 42,5)", vt.oran_coz, bos_olabilir=True)
    tanim_tamamla(
        [f"Vade: {hesap['kod']}, {baslangic} - {bitis}", f"Anapara: {vt.kurus_metin(anapara)} TL, "
         f"oran: {vt.oran_metin(oran) if oran is not None else '-'}"],
        lambda kuru: pk.vade_ac(b, hesap["kod"], baslangic, bitis, anapara, oran, kuru=kuru),
    )


def k_vade_kapat(b, s):
    vadeler = b.execute(
        "SELECT vd.id, h.kod, vd.baslangic_tarihi, vd.bitis_tarihi FROM vadeler vd "
        "JOIN hesaplar h ON h.id = vd.hesap_id WHERE vd.durum = 'acik' ORDER BY vd.bitis_tarihi"
    ).fetchall()
    vade_id = sec("Vade:", [(v["id"], f"{v['id']}: {v['kod']}, {v['baslangic_tarihi']} - {v['bitis_tarihi']}")
                            for v in vadeler])
    durum = sec("Yeni durum:", [("doldu", "doldu"), ("bozuldu", "bozuldu")])
    tanim_tamamla([f"Vade {vade_id}: {durum}"], lambda kuru: pk.vade_kapat(b, vade_id, durum, kuru=kuru))


def k_fiyat(b, s):
    varliklar = b.execute("SELECT kod, ad, tur, birim FROM varliklar WHERE tur <> 'tl' ORDER BY kod").fetchall()
    kod = sec("Varlık:", [(v["kod"], f"{v['kod']} - {v['ad']}") for v in varliklar])
    varlik = pk.varlik_getir(b, kod)
    print(f"  {FIYAT_ACIKLAMALARI[varlik['tur']]}")
    tarih = tarih_sor()
    fiyat = sor(f"Birim fiyat (TL / {varlik['birim']})", pozitif(vt.fiyat_coz))
    tanim_tamamla([f"Fiyat: {kod}, {tarih}, {vt.fiyat_metin(fiyat)} TL / {varlik['birim']} (kaynak: elle)"],
                  lambda kuru: pk.fiyat_ekle(b, kod, tarih, fiyat, kuru=kuru))


def k_fiyat_sil(b, s):
    satir = b.execute(
        "SELECT f.*, v.kod FROM fiyatlar f JOIN varliklar v ON v.id = f.varlik_id WHERE f.id = ?", (s.id,)
    ).fetchone()
    if satir is None:
        raise pk.KayitHatasi(f"Fiyat bulunamadı: {s.id}")
    print(f"Silinecek: {satir['kod']}, {satir['tarih']}, {vt.fiyat_metin(satir['fiyat_e8'])} ({satir['kaynak']})")
    if onayla("Silinsin mi?"):
        pk.fiyat_sil(b, s.id)
        print("Silindi.")
    else:
        print("Silinmedi.")


def k_iptal(b, s):
    asil = b.execute("SELECT * FROM islemler WHERE id = ?", (s.id,)).fetchone()
    if asil is None:
        raise pk.KayitHatasi(f"İşlem bulunamadı: {s.id}")
    print(f"İptal edilecek: işlem {asil['id']}, {asil['tur']}, {asil['tarih']}")
    ozet = pk.islem_iptal(b, s.id, kuru=True)
    islem_ozeti_yaz("IPTAL", asil["tarih"], None, f"{s.id} numaralı işlemin iptali", ozet)
    if onayla("İptal kaydı yazılsın mı?"):
        ozet = pk.islem_iptal(b, s.id)
        print(f"Kaydedildi: iptal işlemi no {ozet['islem_id']}.")
    else:
        print("Kaydedilmedi.")


def k_liste(b, s):
    sorgu = (
        "SELECT i.id, i.tarih, i.tur, i.karar_kaynagi, i.iptal_edilen_islem_id, h.kod AS hesap, v.birim, "
        "b.miktar_e8, b.tutar_kurus, "
        "EXISTS (SELECT 1 FROM islemler x WHERE x.iptal_edilen_islem_id = i.id) AS iptal_edildi "
        "FROM islemler i JOIN islem_bacaklari b ON b.islem_id = i.id JOIN hesaplar h ON h.id = b.hesap_id "
        "JOIN varliklar v ON v.id = h.varlik_id "
        "WHERE i.id IN (SELECT i2.id FROM islemler i2 "
        "  WHERE (? IS NULL OR i2.tur = ?) "
        "  AND (? IS NULL OR EXISTS (SELECT 1 FROM islem_bacaklari b2 JOIN hesaplar h2 ON h2.id = b2.hesap_id "
        "                            WHERE b2.islem_id = i2.id AND h2.kod = ?)) "
        "  ORDER BY i2.tarih DESC, i2.id DESC LIMIT ?) "
        "ORDER BY i.tarih, i.id, b.id"
    )
    satirlar = b.execute(sorgu, (s.tur, s.tur, s.hesap, s.hesap, s.son)).fetchall()
    tablo_yaz(["No", "Tarih", "Tür", "Karar", "Hesap", "Miktar", "Tutar TL", "Not"], [
        [r["id"], r["tarih"], r["tur"], KARAR_ETIKETLERI.get(r["karar_kaynagi"], "-"), r["hesap"],
         f"{vt.miktar_metin(r['miktar_e8'])} {r['birim']}",
         "bilinmiyor" if r["tutar_kurus"] is None else vt.kurus_metin(r["tutar_kurus"]),
         "iptal edildi" if r["iptal_edildi"] else (f"{r['iptal_edilen_islem_id']} iptali" if r["iptal_edilen_islem_id"]
                                                   else "")]
        for r in satirlar
    ], sola=(1, 2, 3, 4, 7))


KOMUTLAR = {
    "kurum-ekle": (k_kurum_ekle, "Kurum ekler"),
    "varlik-ekle": (k_varlik_ekle, "Varlık ekler (örnek: kripto coin)"),
    "hesap-ekle": (k_hesap_ekle, "Hesap ekler (kurum + varlık + kova)"),
    "kova-hedef": (k_kova_hedef, "Kova hedef tutarını yazar"),
    "acilis": (k_acilis, "Açılış bakiyesi girer"),
    "alis": (k_alis, "Alış"),
    "satis": (k_satis, "Satış"),
    "yatir": (k_yatir, "Dışarıdan TL girişi"),
    "cek": (k_cek, "Dışarıya TL çıkışı"),
    "masraf": (k_masraf, "Hesap masrafı, aktarım ücreti"),
    "aktar": (k_aktar, "Hesaplar arası aktarım"),
    "kar-payi": (k_kar_payi, "Katılma hesabı kâr payı"),
    "vade-ac": (k_vade_ac, "Katılma hesabına vade kaydı"),
    "vade-kapat": (k_vade_kapat, "Vadeyi 'doldu' ya da 'bozuldu' yapar"),
    "fiyat": (k_fiyat, "Elle fiyat girer"),
    "fiyat-sil": (k_fiyat_sil, "Bir fiyat satırını siler"),
    "iptal": (k_iptal, "İşlemi ters kayıtla iptal eder"),
    "liste": (k_liste, "Son işlemleri listeler"),
}


def ayristirici_kur():
    ayr = argparse.ArgumentParser(description="İşlem veritabanına kayıt girer.")
    ayr.add_argument("--veritabani", default=VERITABANI_YOLU, help="veritabanı dosyası")
    alt = ayr.add_subparsers(dest="komut", required=True)
    alt.add_parser("kur", help="Veritabanını oluşturur ya da göçleri uygular")
    for ad, (_, yardim) in KOMUTLAR.items():
        p = alt.add_parser(ad, help=yardim)
        if ad == "kova-hedef":
            p.add_argument("kova", nargs="?", choices=list(KOVA_ETIKETLERI))
            p.add_argument("tutar", nargs="?", help="TL, virgüllü (örnek: 50000)")
        elif ad in ("iptal", "fiyat-sil"):
            p.add_argument("id", type=int)
        elif ad == "liste":
            p.add_argument("--son", type=int, default=20, help="son kaç işlem")
            p.add_argument("--hesap", help="hesap kodu")
            p.add_argument("--tur", choices=[t for t in vt.ISLEM_TURLERI])
    return ayr


def main():
    secenekler = ayristirici_kur().parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if secenekler.komut == "kur":
            print(vt.kur(secenekler.veritabani))
            return
        baglanti = vt.baglan(secenekler.veritabani)
        try:
            KOMUTLAR[secenekler.komut][0](baglanti, secenekler)
        finally:
            baglanti.close()
    except Vazgecildi:
        print("Vazgeçildi, kayıt yapılmadı.")
    except (pk.KayitHatasi, vt.GirdiHatasi, vt.VeritabaniHatasi) as hata:
        print(f"[HATA] {hata}")
        sys.exit(1)
    except sqlite3.IntegrityError as hata:
        neden = "bu kod zaten kayıtlı" if "UNIQUE" in str(hata) else "veritabanı kuralına uymuyor"
        print(f"[HATA] Kayıt yapılmadı: {neden} ({hata}).")
        sys.exit(1)
    except sqlite3.DatabaseError as hata:
        # Örneğin veritabanı başka bir süreçte kilitliyse; yarım kayıt kalmaz, işlem geri alınır
        print(f"[HATA] Veritabanı hatası, kayıt yapılmadı ({type(hata).__name__}: {hata}).")
        sys.exit(1)


if __name__ == "__main__":
    main()
