"""İşlem veritabanından güncel durum: miktar, değer, kova toplamları, strateji ağırlıkları, FIFO maliyet.

Hesaplar yalnızca değerleme tarihine (ve veritabanına) bağlıdır; ağırlıklar o tarihte
geçerli stratejiyle, fiyat eskiliği ve vade uyarıları da bu tarihe göre hesaplanır.
Komut satırından çalıştırıldığında yalnızca ekrana yazar, dosya yazmaz (çıktı kişisel
tutar içerir).

Raporun sonundaki "son yedek" satırı istisnadır: değerleme tarihine değil bugüne bakar.
Bu yüzden durum_hesapla'nın parçası değildir ve geleceğe bakma testini etkilemez.

--yeni-para: yeni paranın strateji ayaklarına "su doldurma" ile nasıl bölüneceğini
hesaplar (yalnızca ekleme, satış yok). Hesaptır, al-sat tavsiyesi değildir.

Kullanım: python portfoy_durum.py [--tarih YYYY-AA-GG] [--yeni-para TUTAR] [--veritabani YOL]
"""

import argparse
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

import portfoy_kayit as pk
import veritabani as vt
import yedek_ortak as yo
from config import VERITABANI_YOLU, YEDEK_KLASORLERI, YEDEK_UYARI_GUN
from portfoy_kayit import ETKIN_ISLEM_KOSULU

# calistir.py'deki tazelik eşiğiyle aynı
FIYAT_TAZELIK_ESIGI_IS_GUNU = 5
YAKLASAN_VADE_GUN = 30
YIL_GUN = 365
DAGITILMAMIS = "DAGITILMAMIS"
STRATEJI = vt.STRATEJI_KOVASI
KOVA_SIRASI = [STRATEJI, "ACIL", "PLAN_DISI", DAGITILMAMIS]
KOVA_ADLARI = {**vt.KOVA_ADLARI, DAGITILMAMIS: "Dağıtılmamış nakit"}
KAYNAK_ONCELIGI = "CASE kaynak WHEN 'elle' THEN 0 WHEN 'tefas_dosya' THEN 1 ELSE 2 END"
# Aynı gündeki işlemlerde FIFO sırası: önce girişler, sonra aktarımlar, en son satışlar
FIFO_GUN_ICI_SIRA = {"ACILIS": 0, "ALIS": 0, "AKTARIM": 1, "SATIS": 2}
TAVSIYE_DEGIL = "Bu bir hesaptır, al-sat tavsiyesi değildir; karar sizindir."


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
        "v.kod AS varlik, v.tur AS varlik_tur, v.birim, a.kod AS ayak, kv.kod AS kova, kv.hedef_tutar_kurus, "
        "COALESCE((SELECT SUM(b.miktar_e8) FROM islem_bacaklari b JOIN islemler i ON i.id = b.islem_id "
        "          WHERE b.hesap_id = h.id AND i.tarih <= ? AND " + ETKIN_ISLEM_KOSULU + "), 0) AS miktar_e8 "
        "FROM hesaplar h JOIN kurumlar k ON k.id = h.kurum_id JOIN varliklar v ON v.id = h.varlik_id "
        "LEFT JOIN ayaklar a ON a.id = v.ayak_id LEFT JOIN kovalar kv ON kv.id = h.kova_id "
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


def _strateji_sonucu(baglanti, tarih, hesaplar, kova):
    """Strateji kovasının, değerleme tarihinde geçerli stratejiye göre ağırlıklarını hesaplar.

    Ayak satırları: hedefteki ayaklar ile strateji kovasında miktarı sıfır olmayan hesabı bulunan
    ayaklar, ayak kayıt sırasıyla. Hedefte olmayan ayağın hedefi %0'dır.
    """
    strateji = pk.gecerli_strateji(baglanti, tarih)
    ayaklar = pk.ayaklar_listesi(baglanti)
    sonuc = {
        "tanimli": strateji is not None, "kod": None, "ad": None, "baslangic": None, "hedefler_bp": {},
        "hesaplandi": False, "eksik": kova["eksik"], "toplam_kurus": kova["deger_kurus"], "ayaklar": [],
        "ayak_sirasi": [a["kod"] for a in ayaklar],
    }
    if strateji is None:
        return sonuc
    hedef_bp = {h["ayak"]: h["agirlik_bp"] for h in strateji["hedefler"]}
    sonuc.update(kod=strateji["kod"], ad=strateji["ad"], baslangic=strateji["baslangic"], hedefler_bp=hedef_bp)
    toplam = kova["deger_kurus"]
    if kova["eksik"] or toplam <= 0:
        return sonuc
    kovadaki = [h for h in hesaplar if h["kova"] == STRATEJI]
    elde = {h["ayak"] for h in kovadaki if h["miktar_e8"] != 0}
    for a in ayaklar:
        ayak = a["kod"]
        if ayak not in hedef_bp and ayak not in elde:
            continue
        bp = hedef_bp.get(ayak, 0)
        deger = sum(h["deger_kurus"] for h in kovadaki if h["ayak"] == ayak)
        agirlik = Decimal(deger) / Decimal(toplam)
        hedef = Decimal(bp) / vt.AGIRLIK_TOPLAMI
        hedef_kurus = vt.bol_yuvarla(toplam * bp, vt.AGIRLIK_TOPLAMI)
        sonuc["ayaklar"].append({
            "ayak": ayak, "ayak_ad": a["ad"], "deger_kurus": deger, "agirlik": agirlik, "hedef_bp": bp,
            "hedef": hedef, "fark_puan": (agirlik - hedef) * 100, "hedef_kurus": hedef_kurus,
            "fark_kurus": deger - hedef_kurus, "hedefte": ayak in hedef_bp,
        })
    sonuc["hesaplandi"] = True
    return sonuc


def durum_hesapla(baglanti, tarih):
    """Değerleme tarihindeki bütün durumu sözlük olarak döndürür.

    Strateji ağırlıkları "strateji" anahtarındadır ve o tarihte geçerli stratejiyle hesaplanır.
    """
    tarih = vt.tarih_coz(tarih)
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
            "birim": s["birim"], "kova": s["kova"] or DAGITILMAMIS, "ayak": s["ayak"],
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

    strateji_sonuc = _strateji_sonucu(baglanti, tarih, hesaplar, kovalar[STRATEJI])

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
        "genel_eksik": genel_eksik, "strateji": strateji_sonuc, "acil": acil_sonuc, "vadeler": vadeler,
        "satislar": satislar, "uyarilar": uyarilar,
    }


# ---------------------------------------------------------------------------
# Yeni para dağılımı (su doldurma)
# ---------------------------------------------------------------------------


def yeni_para_dagit(degerler, hedefler, yeni_para):
    """Yeni parayı, hedefe en çok yaklaştıracak şekilde ayaklara böler. Saf fonksiyondur.

    degerler: {ayak: kuruş} (hedefte olmayan ayaklar da olabilir), hedefler: {ayak: baz puan}
    (her biri > 0, toplam 10000), yeni_para: kuruş. Döndürür: {ayak: eklenecek kuruş}; bütün
    ayaklar yer alır, toplam tam yeni_para'dır, hedefi olmayan ayak 0 alır. Satış yoktur.

    Yöntem (su doldurma): ayağın doluluk oranı değer / hedef ağırlıktır. En düşük oranlı ayaklardan
    başlayarak oranlar eşitlenecek şekilde para eklenir; bütün açıklar kapanınca kalan para hedef
    ağırlıklarla bölünür. Tam kuruşa çevirmede tabanlar alınır, kalan kuruşlar kesir payı en büyük
    ayaklara birer birer verilir; eşitlikte ayak kodunun alfabetik sırası belirler.
    """
    for sozluk in (degerler, hedefler):
        if any(not isinstance(x, int) or isinstance(x, bool) for x in sozluk.values()):
            raise ValueError("değerler ve ağırlıklar tam sayı olmalı")
    if not isinstance(yeni_para, int) or isinstance(yeni_para, bool) or yeni_para < 0:
        raise ValueError("yeni para eksi olmayan tam sayı (kuruş) olmalı")
    if any(v < 0 for v in degerler.values()):
        raise ValueError("ayak değeri eksi olamaz")
    if not hedefler or any(w <= 0 for w in hedefler.values()):
        raise ValueError("hedef ağırlıklar boş olamaz ve her biri sıfırdan büyük olmalı")
    if sum(hedefler.values()) != vt.AGIRLIK_TOPLAMI:
        raise ValueError(f"hedef ağırlıkların toplamı {vt.AGIRLIK_TOPLAMI} olmalı")

    sonuc = {ayak: 0 for ayak in sorted(set(degerler) | set(hedefler))}
    if yeni_para == 0:
        return sonuc
    v = {ayak: degerler.get(ayak, 0) for ayak in hedefler}
    sira = sorted(hedefler, key=lambda a: (Fraction(v[a], hedefler[a]), a))
    # S: oranı en düşük k ayak. Bir sonraki ayağın oranına çıkarmak yeni paradan pahalıysa durulur.
    for k in range(1, len(sira) + 1):
        kume = sira[:k]
        v_s = sum(v[a] for a in kume)
        w_s = sum(hedefler[a] for a in kume)
        if k == len(sira):
            break
        siradaki = sira[k]
        if v[siradaki] * w_s >= (yeni_para + v_s) * hedefler[siradaki]:
            break
    pay = {a: (yeni_para + v_s) * hedefler[a] for a in kume}
    for a in kume:
        sonuc[a] = pay[a] // w_s - v[a]
    kalan = yeni_para - sum(sonuc.values())
    for a in sorted(kume, key=lambda a: (-(pay[a] % w_s), a))[:kalan]:
        sonuc[a] += 1
    return sonuc


def yeni_para_hesapla(d, yeni_para):
    """durum_hesapla sonucundan yeni para dağılımını hesaplar; veritabanına yazmaz.

    Strateji tanımlı değilse ya da strateji kovasında fiyatı eksik hesap varsa hesap yapılmaz.
    Kova boşsa para hedef ağırlıklarıyla bölünür.
    """
    s = d["strateji"]
    sonuc = {"yapildi": False, "neden": None, "satirlar": [], "toplam_sonra_kurus": None}
    if not s["tanimli"]:
        sonuc["neden"] = "bu tarihte geçerli strateji tanımlı değil"
        return sonuc
    if s["eksik"]:
        sonuc["neden"] = f"strateji kovasında fiyatı eksik hesap var: {', '.join(s['eksik'])}"
        return sonuc
    kovadaki = [h for h in d["hesaplar"] if h["kova"] == STRATEJI]
    degerler = {}
    for h in kovadaki:
        degerler[h["ayak"]] = degerler.get(h["ayak"], 0) + h["deger_kurus"]
    elde = {h["ayak"] for h in kovadaki if h["miktar_e8"] != 0}
    hedefler = s["hedefler_bp"]
    ekle = yeni_para_dagit({a: x for a, x in degerler.items() if a in hedefler or a in elde}, hedefler, yeni_para)
    toplam_sonra = s["toplam_kurus"] + yeni_para
    sira = {a: i for i, a in enumerate(s["ayak_sirasi"])}
    for ayak in sorted(ekle, key=lambda a: sira.get(a, len(sira))):
        simdi = degerler.get(ayak, 0)
        sonra = simdi + ekle[ayak]
        sonuc["satirlar"].append({
            "ayak": ayak, "simdi_kurus": simdi, "ekle_kurus": ekle[ayak], "sonra_kurus": sonra,
            "sonra_agirlik": Decimal(sonra) / Decimal(toplam_sonra) if toplam_sonra else Decimal(0),
            "hedef": Decimal(hedefler.get(ayak, 0)) / vt.AGIRLIK_TOPLAMI,
        })
    sonuc.update(yapildi=True, toplam_sonra_kurus=toplam_sonra)
    return sonuc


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
    s = d["strateji"]
    print(f"PORTFÖY DURUMU ({d['tarih']})")
    if s["tanimli"]:
        print(f"Geçerli strateji: {s['kod']} – {s['ad']} (başlangıç {s['baslangic']})")
    else:
        print("Geçerli strateji: tanımlı değil")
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

    if not s["tanimli"]:
        print(f"\nSTRATEJİ AĞIRLIKLARI (toplam {vt.kurus_metin(s['toplam_kurus'])} TL)")
        print("  Strateji tanımlı değil (bu tarihte geçerli strateji yok).")
    else:
        print(f"\nSTRATEJİ AĞIRLIKLARI: {s['kod']} (başlangıç {s['baslangic']}, "
              f"toplam {vt.kurus_metin(s['toplam_kurus'])} TL)")
        if not s["hesaplandi"]:
            neden = f"fiyatı eksik hesap: {', '.join(s['eksik'])}" if s["eksik"] else "strateji kovası boş"
            print(f"  Hesaplanmadı ({neden}).")
        else:
            tablo_yaz(["Ayak", "Değer TL", "Ağırlık", "Hedef", "Fark (puan)", "Hedef tutar TL", "Fark TL", "Not"], [
                [a["ayak"], vt.kurus_metin(a["deger_kurus"]), vt.yuzde_metin(a["agirlik"]),
                 vt.yuzde_metin(a["hedef"]), _isaretli(vt.yuzde_metin(a["fark_puan"] / 100)[1:]),
                 vt.kurus_metin(a["hedef_kurus"]), _isaretli(vt.kurus_metin(a["fark_kurus"])),
                 "" if a["hedefte"] else "hedefte yok"]
                for a in s["ayaklar"]
            ], sola=(0, 7))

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


def yeni_para_yaz(sonuc, yeni_para):
    """yeni_para_hesapla sonucunu ekrana yazar."""
    print(f"\nYENİ PARA DAĞILIMI ({vt.kurus_metin(yeni_para)} TL)")
    if not sonuc["yapildi"]:
        print(f"  Hesap yapılmadı: {sonuc['neden']}.")
        return
    satirlar = [
        [r["ayak"], vt.kurus_metin(r["simdi_kurus"]), vt.kurus_metin(r["ekle_kurus"]), vt.kurus_metin(r["sonra_kurus"]),
         vt.yuzde_metin(r["sonra_agirlik"]), vt.yuzde_metin(r["hedef"])]
        for r in sonuc["satirlar"]
    ]
    satirlar.append(["Toplam", vt.kurus_metin(sum(r["simdi_kurus"] for r in sonuc["satirlar"])),
                     vt.kurus_metin(yeni_para), vt.kurus_metin(sonuc["toplam_sonra_kurus"]), "", ""])
    tablo_yaz(["Ayak", "Şimdi TL", "Ekle TL", "Sonra TL", "Sonra ağırlık", "Hedef"], satirlar)
    print(TAVSIYE_DEGIL)


def _yeni_para_coz(metin):
    """--yeni-para değerini kuruşa çevirir; sıfırdan büyük olmalı."""
    kurus = vt.tutar_coz(metin)
    if kurus <= 0:
        raise vt.GirdiHatasi("--yeni-para sıfırdan büyük olmalı.")
    return kurus


def main(argv=None):
    """Komut satırından durum raporunu yazar. argv yalnızca testte verilir."""
    ayristirici = argparse.ArgumentParser(description="İşlem veritabanının güncel durumunu yazar (dosya yazmaz).")
    ayristirici.add_argument("--tarih", default=date.today().isoformat(), help="değerleme tarihi (YYYY-AA-GG)")
    ayristirici.add_argument("--yeni-para", metavar="TUTAR",
                             help="yeni paranın ayaklara dağılımını hesaplar (TL, virgüllü; örnek: 20000)")
    ayristirici.add_argument("--veritabani", default=VERITABANI_YOLU, help="veritabanı dosyası")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    secenekler = ayristirici.parse_args(argv)
    try:
        yeni_para = None if secenekler.yeni_para is None else _yeni_para_coz(secenekler.yeni_para)
        baglanti = vt.baglan(secenekler.veritabani)
        try:
            durum = durum_hesapla(baglanti, secenekler.tarih)
        finally:
            baglanti.close()
        durum_yaz(durum)
        if yeni_para is not None:
            yeni_para_yaz(yeni_para_hesapla(durum, yeni_para), yeni_para)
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
