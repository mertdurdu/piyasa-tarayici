"""İşlem veritabanından güncel durum: miktar, değer, kova toplamları, P10 ağırlıkları, FIFO maliyet.

Hesaplar yalnızca değerleme tarihine (ve veritabanına) bağlıdır; fiyat eskiliği ve
vade uyarıları da bu tarihe göre hesaplanır. Komut satırından çalıştırıldığında
yalnızca ekrana yazar, dosya yazmaz (çıktı kişisel tutar içerir).

Raporun sonundaki "son yedek" satırı istisnadır: değerleme tarihine değil bugüne bakar.
Bu yüzden durum_hesapla'nın parçası değildir ve geleceğe bakma testini etkilemez.

Kullanım: python portfoy_durum.py [--tarih YYYY-AA-GG] [--veritabani YOL]
"""

import argparse
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal

import veritabani as vt
import yedek_ortak as yo
from config import PORTFOYLER, VERITABANI_YOLU, YEDEK_KLASORLERI, YEDEK_UYARI_GUN
from portfoy_kayit import ETKIN_ISLEM_KOSULU

# calistir.py'deki tazelik eşiğiyle aynı
FIYAT_TAZELIK_ESIGI_IS_GUNU = 5
YAKLASAN_VADE_GUN = 30
YIL_GUN = 365
DAGITILMAMIS = "DAGITILMAMIS"
KOVA_SIRASI = ["P10", "ACIL", "PLAN_DISI", DAGITILMAMIS]
KOVA_ADLARI = {"P10": "P10", "ACIL": "Acil durum", "PLAN_DISI": "Plan dışı", DAGITILMAMIS: "Dağıtılmamış nakit"}
KAYNAK_ONCELIGI = "CASE kaynak WHEN 'elle' THEN 0 WHEN 'tefas_dosya' THEN 1 ELSE 2 END"
# Aynı gündeki işlemlerde FIFO sırası: önce girişler, sonra aktarımlar, en son satışlar
FIFO_GUN_ICI_SIRA = {"ACILIS": 0, "ALIS": 0, "AKTARIM": 1, "SATIS": 2}


def p10_hedefleri():
    """P10 hedef ağırlıklarını config.py'den Decimal olarak okur (backtest ile tek kaynak)."""
    return {ayak: Decimal(str(agirlik)) for ayak, agirlik in PORTFOYLER["P10"]["agirliklar"].items()}


def is_gunu_farki(once, sonra):
    """once'den sonra, sonra'ya kadar (dahil) geçen hafta içi gün sayısı; calistir.py ile aynı tanım."""
    gun, sayi = once + timedelta(days=1), 0
    while gun <= sonra:
        sayi += gun.weekday() < 5
        gun += timedelta(days=1)
    return sayi


# ---------------------------------------------------------------------------
# FIFO maliyet
# ---------------------------------------------------------------------------


def _parti_tuket(partiler, miktar, hesap_kod):
    """Hesabın partilerinden en eskisinden başlayarak miktar kadar tüketir; tüketilen partileri döndürür.

    Parti: [miktar_e8, tutar_kurus ya da None, tarih]. Kısmi tüketimde maliyet orantılı bölünür,
    yuvarlama artığı partide kalır; böylece toplam maliyet korunur.
    """
    alinan = []
    kalan = miktar
    while kalan > 0:
        if not partiler:
            raise RuntimeError(f"{hesap_kod}: FIFO partileri yetersiz (veri tutarsız).")
        parti = partiler[0]
        al = min(kalan, parti[0])
        if al == parti[0]:
            alinan.append(partiler.pop(0))
        else:
            maliyet = None if parti[1] is None else vt.bol_yuvarla(parti[1] * al, parti[0])
            alinan.append([al, maliyet, parti[2]])
            parti[0] -= al
            if parti[1] is not None:
                parti[1] -= maliyet
        kalan -= al
    return alinan


def fifo_hesapla(baglanti, tarih):
    """TL dışı hesapların kalan partilerini ve gerçekleşmiş satışları döndürür.

    Döndürür: ({hesap_id: [parti, ...]}, [satış, ...])
    """
    satirlar = baglanti.execute(
        "SELECT i.id AS islem_id, i.tarih, i.tur, b.hesap_id, h.kod AS hesap_kod, b.miktar_e8, b.tutar_kurus "
        "FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "JOIN hesaplar h ON h.id = b.hesap_id JOIN varliklar v ON v.id = h.varlik_id "
        "WHERE v.tur <> 'tl' AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU + " ORDER BY i.tarih, i.id, b.id",
        (tarih,),
    ).fetchall()

    islemler = {}
    for satir in satirlar:
        islemler.setdefault(satir["islem_id"], []).append(satir)
    sira = sorted(
        islemler.values(), key=lambda b: (b[0]["tarih"], FIFO_GUN_ICI_SIRA.get(b[0]["tur"], 1), b[0]["islem_id"])
    )

    partiler, satislar = {}, []
    for bacaklar in sira:
        tur = bacaklar[0]["tur"]
        tasinan = []
        for b in (x for x in bacaklar if x["miktar_e8"] < 0):
            alinan = _parti_tuket(partiler.setdefault(b["hesap_id"], []), -b["miktar_e8"], b["hesap_kod"])
            tasinan.extend(alinan)
            if tur == "SATIS":
                bilinmeyen = any(p[1] is None for p in alinan)
                maliyet = None if bilinmeyen else sum(p[1] for p in alinan)
                satislar.append({
                    "islem_id": b["islem_id"],
                    "tarih": b["tarih"],
                    "hesap": b["hesap_kod"],
                    "miktar_e8": -b["miktar_e8"],
                    "net_kurus": b["tutar_kurus"],
                    "maliyet_kurus": maliyet,
                    "kar_kurus": None if maliyet is None else b["tutar_kurus"] - maliyet,
                })
        for b in (x for x in bacaklar if x["miktar_e8"] > 0):
            hedef = partiler.setdefault(b["hesap_id"], [])
            if tur == "AKTARIM":
                # Maliyet ve parti tarihleri aktarımla birlikte taşınır
                hedef.extend([list(p) for p in tasinan])
            else:
                hedef.append([b["miktar_e8"], b["tutar_kurus"], b["tarih"]])
    return partiler, satislar


# ---------------------------------------------------------------------------
# Durum
# ---------------------------------------------------------------------------


def fiyat_sec(baglanti, varlik_id, tarih):
    """Tarihteki ya da önceki en yeni fiyatı seçer; aynı günde öncelik elle > tefas_dosya > evds."""
    return baglanti.execute(
        "SELECT fiyat_e8, tarih, kaynak FROM fiyatlar WHERE varlik_id = ? AND tarih <= ? "
        "ORDER BY tarih DESC, " + KAYNAK_ONCELIGI + " LIMIT 1",
        (varlik_id, tarih),
    ).fetchone()


def _hesap_satirlari(baglanti, tarih):
    """Tarihte açık olan ya da bakiyesi olan hesapları bakiyeleriyle döndürür."""
    return baglanti.execute(
        "SELECT h.id, h.kod, h.tur AS hesap_tur, h.kapanis_tarihi, k.kod AS kurum, v.id AS varlik_id, "
        "v.kod AS varlik, v.tur AS varlik_tur, v.birim, v.p10_ayagi, kv.kod AS kova, kv.hedef_tutar_kurus, "
        "COALESCE((SELECT SUM(b.miktar_e8) FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "          WHERE b.hesap_id = h.id AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU + "), 0) AS miktar_e8 "
        "FROM hesaplar h JOIN kurumlar k ON k.id = h.kurum_id JOIN varliklar v ON v.id = h.varlik_id "
        "LEFT JOIN kovalar kv ON kv.id = h.kova_id "
        "WHERE h.acilis_tarihi <= ? ORDER BY h.kod",
        (tarih, tarih),
    ).fetchall()


def _vadeler(baglanti, tarih):
    """Tarihte açık sayılan vadeleri ve beklenen kâr paylarını döndürür.

    Açık: durum 'acik' ya da kâr payı bu tarihten sonra yatmış. 'bozuldu' ve kâr payısız 'doldu'
    durumları tarih taşımadığı için geçmiş tarihli raporda da kapalı görünür.
    """
    satirlar = baglanti.execute(
        "SELECT vd.*, h.kod AS hesap, i.tarih AS kar_payi_tarihi FROM vadeler vd "
        "JOIN hesaplar h ON h.id = vd.hesap_id LEFT JOIN islemler i ON i.id = vd.kar_payi_islem_id "
        "WHERE vd.baslangic_tarihi <= ? ORDER BY vd.bitis_tarihi, vd.id",
        (tarih,),
    ).fetchall()
    sonuc = []
    for s in satirlar:
        acik = s["durum"] == "acik" or (s["kar_payi_tarihi"] is not None and s["kar_payi_tarihi"] > tarih)
        if not acik:
            continue
        gun = (date.fromisoformat(s["bitis_tarihi"]) - date.fromisoformat(s["baslangic_tarihi"])).days
        beklenen = None
        if s["beklenen_oran_bp"] is not None:
            beklenen = vt.bol_yuvarla(s["anapara_kurus"] * s["beklenen_oran_bp"] * gun, 10000 * YIL_GUN)
        sonuc.append({
            "id": s["id"],
            "hesap": s["hesap"],
            "baslangic": s["baslangic_tarihi"],
            "bitis": s["bitis_tarihi"],
            "anapara_kurus": s["anapara_kurus"],
            "oran_bp": s["beklenen_oran_bp"],
            "gun": gun,
            "beklenen_kurus": beklenen,
            "kalan_gun": (date.fromisoformat(s["bitis_tarihi"]) - date.fromisoformat(tarih)).days,
        })
    return sonuc


def durum_hesapla(baglanti, tarih, hedefler=None):
    """Değerleme tarihindeki bütün durumu sözlük olarak döndürür."""
    tarih = vt.tarih_coz(tarih)
    hedefler = hedefler or p10_hedefleri()
    partiler, satislar = fifo_hesapla(baglanti, tarih)
    gun = date.fromisoformat(tarih)
    uyarilar = []

    hesaplar = []
    for s in _hesap_satirlari(baglanti, tarih):
        kapali = s["kapanis_tarihi"] is not None and s["kapanis_tarihi"] < tarih
        if kapali and s["miktar_e8"] == 0:
            continue
        satir = {
            "kod": s["kod"], "kurum": s["kurum"], "varlik": s["varlik"], "varlik_tur": s["varlik_tur"],
            "birim": s["birim"], "kova": s["kova"] or DAGITILMAMIS, "p10_ayagi": s["p10_ayagi"],
            "miktar_e8": s["miktar_e8"], "fiyat": None, "deger_kurus": None, "maliyet": None,
        }
        if s["varlik_tur"] == "tl":
            satir["deger_kurus"] = vt.tl_miktar_kurus(s["miktar_e8"])
        else:
            kalan = partiler.get(s["id"], [])
            if sum(p[0] for p in kalan) != s["miktar_e8"]:
                raise RuntimeError(f"{s['kod']}: FIFO partileri bakiyeyle tutmuyor (veri tutarsız).")
            bilinen = [p for p in kalan if p[1] is not None]
            satir["maliyet"] = {
                "bilinen_kurus": sum(p[1] for p in bilinen),
                "bilinen_miktar_e8": sum(p[0] for p in bilinen),
                "bilinmeyen_miktar_e8": sum(p[0] for p in kalan if p[1] is None),
            }
            fiyat = fiyat_sec(baglanti, s["varlik_id"], tarih)
            if s["miktar_e8"] == 0:
                satir["deger_kurus"] = 0
            elif fiyat is None:
                uyarilar.append(f"{s['varlik']}: {tarih} veya öncesine ait fiyat yok; {s['kod']} değeri bilinmiyor.")
            else:
                satir["fiyat"] = {"fiyat_e8": fiyat["fiyat_e8"], "tarih": fiyat["tarih"], "kaynak": fiyat["kaynak"]}
                satir["deger_kurus"] = vt.deger_kurus(s["miktar_e8"], fiyat["fiyat_e8"])
                fark = is_gunu_farki(date.fromisoformat(fiyat["tarih"]), gun)
                if fark > FIYAT_TAZELIK_ESIGI_IS_GUNU:
                    uyarilar.append(f"{s['varlik']}: fiyat {fiyat['tarih']} tarihli, {fark} iş günü eski.")
        hesaplar.append(satir)
    # Aynı varlık birden fazla hesapta olabilir; uyarılar bir kez yazılır
    uyarilar = list(dict.fromkeys(uyarilar))

    kova_hedef = {
        r["kod"]: r["hedef_tutar_kurus"] for r in baglanti.execute("SELECT kod, hedef_tutar_kurus FROM kovalar")
    }
    kovalar = {}
    for kod in KOVA_SIRASI:
        icindekiler = [h for h in hesaplar if h["kova"] == kod]
        kovalar[kod] = {
            "deger_kurus": sum(h["deger_kurus"] for h in icindekiler if h["deger_kurus"] is not None),
            "eksik": [h["kod"] for h in icindekiler if h["deger_kurus"] is None],
            "hedef_kurus": kova_hedef.get(kod),
        }
    genel_toplam = sum(k["deger_kurus"] for k in kovalar.values())
    genel_eksik = [e for k in kovalar.values() for e in k["eksik"]]

    # P10 ağırlıkları
    p10 = kovalar["P10"]
    p10_sonuc = {"hesaplandi": False, "eksik": p10["eksik"], "toplam_kurus": p10["deger_kurus"], "ayaklar": []}
    if not p10["eksik"] and p10["deger_kurus"] > 0:
        toplam = p10["deger_kurus"]
        for ayak, hedef in hedefler.items():
            deger = sum(h["deger_kurus"] for h in hesaplar if h["kova"] == "P10" and h["p10_ayagi"] == ayak)
            agirlik = Decimal(deger) / Decimal(toplam)
            hedef_kurus = vt.bol_yuvarla(toplam * int(hedef * 10**6), 10**6)
            p10_sonuc["ayaklar"].append({
                "ayak": ayak, "deger_kurus": deger, "agirlik": agirlik, "hedef": hedef,
                "fark_puan": (agirlik - hedef) * 100, "hedef_kurus": hedef_kurus, "fark_kurus": deger - hedef_kurus,
            })
        p10_sonuc["hesaplandi"] = True

    acil = kovalar["ACIL"]
    acil_sonuc = {"deger_kurus": acil["deger_kurus"], "hedef_kurus": acil["hedef_kurus"], "eksik": acil["eksik"],
                  "fark_kurus": None, "doluluk": None}
    if acil["hedef_kurus"] is None:
        uyarilar.append("ACIL kovasının hedef tutarı girilmemiş ('islem_ekle.py kova-hedef ACIL <tutar>').")
    elif not acil["eksik"]:
        acil_sonuc["fark_kurus"] = acil["deger_kurus"] - acil["hedef_kurus"]
        acil_sonuc["doluluk"] = Decimal(acil["deger_kurus"]) / Decimal(acil["hedef_kurus"])

    vadeler = _vadeler(baglanti, tarih)
    for v in vadeler:
        if v["kalan_gun"] < 0:
            uyarilar.append(f"{v['hesap']}: vade {v['bitis']} tarihinde doldu ama kapatılmamış.")
        elif v["kalan_gun"] <= YAKLASAN_VADE_GUN:
            uyarilar.append(f"{v['hesap']}: vade {v['kalan_gun']} gün sonra ({v['bitis']}) doluyor.")

    return {
        "tarih": tarih, "hesaplar": hesaplar, "kovalar": kovalar, "genel_toplam_kurus": genel_toplam,
        "genel_eksik": genel_eksik, "p10": p10_sonuc, "acil": acil_sonuc, "vadeler": vadeler,
        "satislar": satislar, "uyarilar": uyarilar,
    }


def yedek_durumu(klasorler, simdi, esik_gun=YEDEK_UYARI_GUN):
    """Son şifreli yedeği anlatan metni ve uyarı olup olmadığını döndürür: (metin, uyarı_mı).

    Yalnızca yedek klasörlerindeki dosya adlarına bakar; parola ve veritabanı gerekmez.
    """
    son = yo.son_yedek(klasorler)
    if son is None:
        return "Hiç şifreli yedek bulunamadı. 'python yedek_al.py' ile yedek alın.", True
    yol, zaman = son
    gun = max((simdi - zaman).days, 0)
    metin = f"Son yedek {zaman:%Y-%m-%d %H:%M} ({gun} gün önce): {yol.name}"
    if gun > esik_gun:
        return f"{metin}. {esik_gun} günden eski; 'python yedek_al.py' ile yeni yedek alın.", True
    return metin, False


def onedrive_uyarisi(vt_yolu):
    """Canlı veritabanı OneDrive içindeyse uyarı metni, değilse None döndürür."""
    if yo.onedrive_icinde_mi(vt_yolu):
        return ("Canlı veritabanı OneDrive içinde. Eşitleme açık bir SQLite dosyasını bozabilir; "
                "veritabanını OneDrive dışına taşıyın. OneDrive'a yalnızca .ptyedek dosyaları konmalı.")
    return None


# ---------------------------------------------------------------------------
# Ekran
# ---------------------------------------------------------------------------


def tablo_yaz(basliklar, satirlar, sola=(0,)):
    """Basit hizalı tablo yazar; sola dışındaki sütunlar sağa hizalanır."""
    if not satirlar:
        print("  (yok)")
        return
    genislik = [max(len(str(x)) for x in sutun) for sutun in zip(basliklar, *satirlar)]

    def satir_yaz(satir):
        return "  ".join(str(x).ljust(g) if i in sola else str(x).rjust(g)
                         for i, (x, g) in enumerate(zip(satir, genislik)))

    print(satir_yaz(basliklar))
    print("  ".join("-" * g for g in genislik))
    for satir in satirlar:
        print(satir_yaz(satir))


def _tutar(kurus):
    return "bilinmiyor" if kurus is None else vt.kurus_metin(kurus)


def _isaretli(metin):
    """Fark sütunlarında artı değerin önüne + koyar."""
    return metin if metin.startswith("−") or metin.strip("0,") == "" else "+" + metin


def _maliyet_metni(h):
    m = h["maliyet"]
    if m is None:
        return "-", "-"
    bilinen = vt.kurus_metin(m["bilinen_kurus"]) if m["bilinen_miktar_e8"] else "-"
    bilinmeyen = f"{vt.miktar_metin(m['bilinmeyen_miktar_e8'])} {h['birim']}" if m["bilinmeyen_miktar_e8"] else "-"
    return bilinen, bilinmeyen


def durum_yaz(d):
    """durum_hesapla sonucunu ekrana yazar."""
    print(f"PORTFÖY DURUMU ({d['tarih']})")
    print("Altın ve gümüş, bankanın sizden alış fiyatıyla (sizin satış fiyatınız) değerlenir.")
    print("Bu tablolar hesap sonucudur, öneri değildir.")

    print("\nHESAPLAR")
    satirlar = []
    for h in d["hesaplar"]:
        bilinen, bilinmeyen = _maliyet_metni(h)
        f = h["fiyat"]
        satirlar.append([
            KOVA_ADLARI[h["kova"]], h["kod"], h["kurum"], h["varlik"],
            f"{vt.miktar_metin(h['miktar_e8'])} {h['birim']}",
            vt.fiyat_metin(f["fiyat_e8"]) if f else "-", f["tarih"] if f else "-", f["kaynak"] if f else "-",
            _tutar(h["deger_kurus"]), bilinen, bilinmeyen,
        ])
    tablo_yaz(["Kova", "Hesap", "Kurum", "Varlık", "Miktar", "Fiyat", "Fiyat tarihi", "Kaynak", "Değer TL",
               "Bilinen maliyet TL", "Maliyeti bilinmeyen"], satirlar, sola=(0, 1, 2, 3, 7))

    print("\nKOVALAR")
    satirlar = [[KOVA_ADLARI[k], vt.kurus_metin(v["deger_kurus"]),
                 ("eksik: " + ", ".join(v["eksik"])) if v["eksik"] else ""] for k, v in d["kovalar"].items()]
    satirlar.append(["Genel toplam", vt.kurus_metin(d["genel_toplam_kurus"]),
                     "eksik değer var" if d["genel_eksik"] else ""])
    tablo_yaz(["Kova", "Değer TL", "Not"], satirlar, sola=(0, 2))

    p = d["p10"]
    print(f"\nP10 AĞIRLIKLARI (toplam {vt.kurus_metin(p['toplam_kurus'])} TL)")
    if not p["hesaplandi"]:
        neden = f"fiyatı eksik hesap: {', '.join(p['eksik'])}" if p["eksik"] else "P10 kovası boş"
        print(f"  Hesaplanmadı ({neden}).")
    else:
        tablo_yaz(["Ayak", "Değer TL", "Ağırlık", "Hedef", "Fark (puan)", "Hedef tutar TL", "Fark TL"], [
            [a["ayak"], vt.kurus_metin(a["deger_kurus"]), vt.yuzde_metin(a["agirlik"]), vt.yuzde_metin(a["hedef"]),
             _isaretli(vt.yuzde_metin(a["fark_puan"] / 100)[1:]), vt.kurus_metin(a["hedef_kurus"]),
             _isaretli(vt.kurus_metin(a["fark_kurus"]))]
            for a in p["ayaklar"]
        ])

    a = d["acil"]
    print("\nACİL DURUM")
    doluluk = vt.yuzde_metin(a["doluluk"]) if a["doluluk"] is not None else "-"
    tablo_yaz(["Güncel TL", "Hedef TL", "Fark TL", "Doluluk"],
              [[vt.kurus_metin(a["deger_kurus"]), _tutar(a["hedef_kurus"]) if a["hedef_kurus"] else "-",
                _tutar(a["fark_kurus"]) if a["fark_kurus"] is not None else "-", doluluk]], sola=())

    print("\nAÇIK VADELER (beklenen kâr payı brüt ve bilgi amaçlıdır, değere eklenmez)")
    tablo_yaz(["Hesap", "Başlangıç", "Bitiş", "Gün", "Anapara TL", "Beklenen oran", "Beklenen kâr payı TL"], [
        [v["hesap"], v["baslangic"], v["bitis"], v["gun"], vt.kurus_metin(v["anapara_kurus"]),
         vt.oran_metin(v["oran_bp"]) if v["oran_bp"] is not None else "-", _tutar(v["beklenen_kurus"])]
        for v in d["vadeler"]
    ])

    if d["satislar"]:
        print("\nGERÇEKLEŞMİŞ SATIŞLAR (FIFO, bilgi)")
        tablo_yaz(["İşlem", "Tarih", "Hesap", "Miktar", "Net TL", "Maliyet TL", "Kâr/zarar TL"], [
            [s["islem_id"], s["tarih"], s["hesap"], vt.miktar_metin(s["miktar_e8"]), vt.kurus_metin(s["net_kurus"]),
             _tutar(s["maliyet_kurus"]), _tutar(s["kar_kurus"])]
            for s in d["satislar"]
        ], sola=(1, 2))

    print("\nUYARILAR")
    for u in d["uyarilar"] or ["(yok)"]:
        print(f"  {u}")


def main():
    """Komut satırından durum raporunu yazar."""
    ayristirici = argparse.ArgumentParser(description="İşlem veritabanının güncel durumunu yazar (dosya yazmaz).")
    ayristirici.add_argument("--tarih", default=date.today().isoformat(), help="değerleme tarihi (YYYY-AA-GG)")
    ayristirici.add_argument("--veritabani", default=VERITABANI_YOLU, help="veritabanı dosyası")
    secenekler = ayristirici.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        baglanti = vt.baglan(secenekler.veritabani)
        try:
            durum_yaz(durum_hesapla(baglanti, secenekler.tarih))
        finally:
            baglanti.close()
        metin, uyari = yedek_durumu(YEDEK_KLASORLERI, datetime.now())
        print("\nYEDEK (bugüne göre)")
        print(f"  {'UYARI: ' if uyari else ''}{metin}")
        konum = onedrive_uyarisi(secenekler.veritabani)
        if konum:
            print(f"  UYARI: {konum}")
    except (vt.VeritabaniHatasi, vt.GirdiHatasi) as hata:
        print(f"[HATA] {hata}")
        sys.exit(1)


if __name__ == "__main__":
    main()
