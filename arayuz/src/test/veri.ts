/**
 * Bileşen testleri için uydurma API yanıtları (demo verisine benzer; gerçek veriyle ilgisi yok). Tipler
 * OpenAPI şemasından gelir: şema değişirse bu dosya derlenmez.
 */
import type {
  AylikSeri, DonemDegisimi, GenelBakis, Kurallar, Maliyet, Saglik, SelaleAdimi, VadeBilgisi, Varliklar,
} from "../api/istemci";

export const adim = (tur: SelaleAdimi["tur"], etiket: string, deger: string, bas: string,
  genislik: string, onceki: string | null = null, pay: string | null = null): SelaleAdimi => ({
  tur, etiket, deger_tl: deger,
  isaret: tur === "baslangic" || tur === "bitis" ? "yok" : deger.startsWith("-") ? "eksi" : "arti",
  bas_yuzde: bas, genislik_yuzde: genislik, onceki_uc_yuzde: onceki, degisim_payi_yuzde: pay,
});

export const saglik: Saglik = {
  uygulama: "Piyasa Tarayıcı dashboard", surum: "0.1.0", demo: true, veritabani: "hazir", salt_okuma: true,
  sema_surumu: 3, tufe_son_ay: "2026-10", reel_olcu_notu: "Ekim 2026 TL'siyle", hata: null,
};

function donemVerisi(donem: "ay" | "ceyrek" | "yil"): DonemDegisimi {
  const ceyrek = donem === "ceyrek";
  return {
    donem, donem_adi: ceyrek ? "bu çeyrek" : "bu ay",
    baslik: ceyrek ? "Bu çeyrek (30.09.2026 sonrası)" : "Bu ay (31.10.2026 sonrası)",
    baslangic_tarihi: ceyrek ? "2026-09-30" : "2026-10-31", bitis_tarihi: "2026-11-27",
    onceki_deger_tl: "643262.60", son_deger_tl: "716816.27", degisim_tl: ceyrek ? "120000.00" : "73553.67",
    net_dis_akis_tl: ceyrek ? "94500.00" : "31500.00", yeni_para_tl: ceyrek ? "94500.00" : "31500.00",
    acilis_tl: "0.00", piyasa_etkisi_tl: ceyrek ? "25500.00" : "42053.67",
    nominal_yuzde: ceyrek ? "4.10" : "6.54", nominal_notu: null, acilistan: false, kapsam_notu: null, yaklasik_notu: null,
    // İçinde bulunulan ayın TÜFE'si yayımlanmadı: reel rakam yok
    reel: { yuzde: null, gecici: true, notu: "Kasım TÜFE'si 5 Aralık'ta" },
    yontem: "Yeni para hariç, yaklaşık: uzun açıklama.", yontem_kisa: "Yeni para hariç, yaklaşık.",
    baglam: ceyrek ? "30 Eylül'den bugüne" : "31 Ekim'den bugüne", yeni_fiyat_yok: false, yeni_fiyat_notu: null,
    selale: [
      adim("baslangic", ceyrek ? "30 Eylül değeri" : "31 Ekim değeri", "643262.60", "0.00", "89.74"),
      adim("yeni_para", "Yeni eklenen para", ceyrek ? "94500.00" : "31500.00", "89.74", "4.39", "89.74",
        ceyrek ? "78.75" : "42.83"),
      adim("fiyat", "Fiyat değişiminden (yaklaşık)", ceyrek ? "25500.00" : "42053.67", "94.13", "5.87", "94.13",
        ceyrek ? "21.25" : "57.17"),
      adim("bitis", "Bugün", "716816.27", "0.00", "100.00", "100.00"),
    ],
    reel_selale: null,
  };
}

function reelDonemVerisi(donem: "ay" | "ceyrek" | "yil"): DonemDegisimi {
  const ceyrek = donem === "ceyrek";
  return {
    donem, donem_adi: ceyrek ? "bu çeyrek" : "bu ay",
    baslik: ceyrek ? "2026 4. çeyrek, Ekim sonuna kadar" : "Ekim 2026",
    baslangic_tarihi: "2026-09-30", bitis_tarihi: "2026-10-31",
    onceki_deger_tl: "597914.20", son_deger_tl: "643262.60", degisim_tl: "45348.40",
    net_dis_akis_tl: "35500.00", yeni_para_tl: "35500.00", acilis_tl: "0.00", piyasa_etkisi_tl: "9848.40",
    nominal_yuzde: ceyrek ? "1.66" : "1.65", nominal_notu: null, acilistan: false, kapsam_notu: null, yaklasik_notu: null,
    reel: { yuzde: ceyrek ? "-1.20" : "-1.21", gecici: false, notu: null },
    yontem: "Yeni para hariç, yaklaşık: uzun açıklama.", yontem_kisa: "Yeni para hariç, yaklaşık.",
    baglam: "30 Eylül'den 31 Ekim'e", yeni_fiyat_yok: false, yeni_fiyat_notu: null,
    selale: [
      adim("baslangic", "30 Eylül değeri", "597914.20", "0.00", "92.95"),
      adim("yeni_para", "Yeni eklenen para", "35500.00", "92.95", "5.52", "92.95", "78.28"),
      adim("fiyat", "Fiyat değişiminden (yaklaşık)", "9848.40", "98.47", "1.53", "98.47", "21.72"),
      adim("bitis", "31 Ekim değeri", "643262.60", "0.00", "100.00", "100.00"),
    ],
    // Reel şelalede fiyat etkisi eksi: taralı geri adım
    reel_selale: [
      adim("baslangic", "30 Eylül değeri, Ekim TL'siyle", "615187.98", "0.00", "95.64"),
      adim("yeni_para", "Yeni eklenen para", "35500.00", "95.64", "4.36", "95.64"),
      adim("fiyat", "Fiyat değişiminden, reel (yaklaşık)", "-7425.38", "98.85", "1.15", "100.00"),
      adim("bitis", "31 Ekim değeri", "643262.60", "0.00", "100.00", "98.85"),
    ],
  };
}

export function genelBakis(donem: "ay" | "ceyrek" | "yil" = "ay"): GenelBakis {
  return {
    tarih: "2026-11-27",
    bos: false,
    ana_mesaj: { tur: "bilgi", metin: "Bu ay yapacak bir şey yok, dengelemeye 34 gün kaldı.", vurgu: "34 gün",
      aciklama: null, digerleri: [] },
    toplam: {
      deger_tl: "716816.27", eksik: [], eksik_adlari: [], etiket: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
      donem: donemVerisi(donem), reel_donem: reelDonemVerisi(donem), reel_donem_notu: null,
    },
    kovalar: [
      { kod: "STRATEJI", ad: "Strateji portföyü", deger_tl: "524276.07", eksik: [], eksik_adlari: [], hedef_tl: null,
        doluluk_yuzde: null, hedefe_kalan_tl: null, doluluk_cubuk_yuzde: null, toplam_icindeki_yuzde: "73.14" },
      { kod: "ACIL", ad: "Acil durum", deger_tl: "120000.00", eksik: [], eksik_adlari: [], hedef_tl: "150000.00",
        doluluk_yuzde: "80.00", hedefe_kalan_tl: "30000.00", doluluk_cubuk_yuzde: "80.00", toplam_icindeki_yuzde: "16.74" },
      { kod: "DAGITILMAMIS", ad: "Dağıtılmamış nakit", deger_tl: "30000.00", eksik: [], eksik_adlari: [], hedef_tl: null,
        doluluk_yuzde: null, hedefe_kalan_tl: null, doluluk_cubuk_yuzde: null, toplam_icindeki_yuzde: "4.19" },
      { kod: "PLAN_DISI", ad: "Plan dışı", deger_tl: "6026.90", eksik: [], eksik_adlari: [], hedef_tl: null,
        doluluk_yuzde: null, hedefe_kalan_tl: null, doluluk_cubuk_yuzde: null, toplam_icindeki_yuzde: "0.84" },
    ],
    strateji: {
      tanimli: true, kod: "P10", ad: "%25 gram altın, %25 S&P 500, %25 BIST 100, %25 TL mevduat",
      baslangic: "2026-01-01", hesaplandi: true,
      ayaklar: [
        { ayak: "gram_altin", ad: "Gram altın", deger_tl: "139345.36", agirlik_yuzde: "26.58",
          toplam_icindeki_yuzde: "19.44", hedef_yuzde: "25.00", fark_puan: "1.58", fark_tl: "8276.34",
          hedefte: true, alinmadi: false,
          cubuk: { dolu_genislik: "50.00", fazla_bas: "50.00", fazla_genislik: "3.16", eksik_bas: null,
            eksik_genislik: null, hedef_konum: "50.00", bant_bas: "40.00", bant_genislik: "20.00" } },
        { ayak: "tl_mevduat", ad: "TL mevduat", deger_tl: "118094.96", agirlik_yuzde: "22.53",
          toplam_icindeki_yuzde: "16.47", hedef_yuzde: "25.00", fark_puan: "-2.47", fark_tl: "-12974.06",
          hedefte: true, alinmadi: false,
          cubuk: { dolu_genislik: "45.06", fazla_bas: null, fazla_genislik: null, eksik_bas: "45.06",
            eksik_genislik: "4.94", hedef_konum: "50.00", bant_bas: "40.00", bant_genislik: "20.00" } },
      ],
      en_eksik_ayak: "tl_mevduat", en_eksik_ayaklar: ["tl_mevduat"],
      en_eksik_etiketi: "en eksik ayak · kural 1: yeni para buraya",
      olcek_isaretleri: [{ konum_yuzde: "0.00", deger_yuzde: "0.00" }, { konum_yuzde: "50.00", deger_yuzde: "25.00" },
        { konum_yuzde: "100.00", deger_yuzde: "50.00" }],
    },
    dengeleme: { tarih: "2026-12-31", kalan_gun: 34 },
    tazelik: {
      esik_gun: 35, eski_sayisi: 0, en_eski_tarih: "2026-11-20", fiyatsiz: [], fiyatsiz_adlari: [],
      satirlar: [{ varlik: "gram_altin", ad: "Gram altın", tur: "metal", fiyat: { fiyat: "5136.18", tarih: "2026-11-20",
        kaynak: "elle", kaynak_etiketi: "elle, banka alış", yas_gun: 7, eski: false } }],
    },
    tampon: { tanimli: false, tampon_tl: null, fazla_nakit_tl: null,
      bilgi: "Tampon tanımlı değil (config_yerel.py'de NAKIT_TAMPONU_TL); fazla nakit hesaplanmıyor." },
    uyarilar: [],
    son_yedek: { metin: "Demo: yedek denetimi yapılmıyor.", uyari: false, zaman: null, degisiklik_var: null },
    tufe: { son_ay: "2026-10", kural: "Reel değer kuralı.", bilgi: null, guncel_degil_notu: null },
    donemler: [
      { donem: "ay", ad: "Ay", etkin: true, neden: null },
      { donem: "ceyrek", ad: "Çeyrek", etkin: true, neden: null },
      { donem: "yil", ad: "Yıl", etkin: false, neden: "31 Aralık 2025'te değer yoktu" },
      { donem: "acilis", ad: "Açılıştan beri", etkin: true, neden: null },
    ],
    varsayilan_donem: "ay", reel_olcu_notu: "Ekim 2026 TL'siyle",
    dagilim_gruplari: [{ kod: "strateji", ad: "Strateji portföyü", yuzde: "73.14" },
      { kod: "diger", ad: "Strateji dışı", yuzde: "26.86" }],
  };
}

export const aylikSeri: AylikSeri = {
  tarih: "2026-11-27",
  reel_aciklama: "Reel değerler Ekim 2026 TL'siyle (yayımlanmış son TÜFE ayı).",
  reel_bekleyen_notu: "Kasım TÜFE'si 05.12'de",
  ay_sonu_sayisi: 2, yatirilan_notu: null, yaklasik_notu: null, grafik_notu: null, reel_grafik_notu: null,
  zaman_seridi: null,
  noktalar: [
    { tarih: "2026-09-30", ay_ici: false, toplam_tl: "597914.20", kovalar: {}, yatirilan_tl: "525500.00",
      reel_tl: "615187.98", yatirilan_reel_tl: "596749.18", reel_gecici: false, olaylar: [] },
    { tarih: "2026-10-31", ay_ici: false, toplam_tl: "643262.60", kovalar: {}, yatirilan_tl: "561000.00",
      reel_tl: "643262.60", yatirilan_reel_tl: "632249.18", reel_gecici: false, olaylar: [] },
    // TÜFE'si yayımlanmamış: reel değer yok
    { tarih: "2026-11-27", ay_ici: true, toplam_tl: "716816.27", kovalar: {}, yatirilan_tl: "592500.00",
      reel_tl: null, yatirilan_reel_tl: null, reel_gecici: true, olaylar: [] },
  ],
};

export const kurallar: Kurallar = {
  dengeleme_ay: 12, dengeleme_gun: 31, reel_dusus_esigi_yuzde: 35, fiyat_eski_gun: 35, tufe_yayin_gunu: 5,
  tufe_kurali: "Reel değer kuralı.", deger_etiketi: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
  degisim_yontemi: "Yeni para hariç, yaklaşık: dönemdeki dış nakit akışları dönem sonunda sayılır.",
  metinler: ["Her ayın yeni parası strateji portföyünde en eksik ayağa gider (hesap, tavsiye değil).",
    "Sapma bandı yok; dengeleme yılda bir, 31.12'de yapılır."], tavsiye_degil: "Hesaptır, tavsiye değildir.",
};

const TUR_ADLARI: Record<string, string> = {
  fon: "fon hesabı", altin_hesabi: "altın hesabı", katilma: "katılma hesabı", vadesiz: "vadesiz hesap",
  kripto: "kripto hesabı",
};

const hesap = (kod: string, miktar: string, deger: string | null, tur = "fon") => ({
  kod, tur, kurum: "ornek", kurum_ad: "Örnek Banka (uydurma)", okunur_ad: `Örnek Banka (uydurma) ${tur} hesabı`,
  tur_adi: TUR_ADLARI[tur] ?? "hesap",
  miktar, deger_tl: deger,
  maliyet: { durum: "bilinen", bilinen_tl: "150.00", bilinmeyen_miktar: null } as Maliyet | null,
  agirlik_yuzde: deger == null ? null : "0.50",
  sifir_bakiye: false, vadeler: [] as VadeBilgisi[],
});

export const varliklar: Varliklar = {
  tarih: "2026-11-27", bos: false, etiket: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
  agirlik_aciklama: "Ağırlık: her satırda toplam varlık içindeki pay.",
  vade_aciklama: "Beklenen kâr payı yalnızca bilgidir; değere ve toplamlara katılmaz.",
  toplam_tl: null,
  maliyet_ozeti: {
    maliyet_tl: "8150.00", bugun_tl: "6226.90", fark_tl: "-1923.10", fark_yuzde: "-23.60", kalem_sayisi: 2,
    kapsam_yuzde: null,
    kapsam_notu: "Kapsam: maliyeti bilinen 2 kalem; TL hesapları maliyet farkı taşımaz; maliyeti ya da değeri tam "
      + "bilinmeyen 2 kalem dahil değil.",
  },
  maliyet_ozeti_notu: null,
  kovalar: [
    {
      kod: "STRATEJI", ad: "Strateji portföyü", deger_tl: null, agirlik_yuzde: null, sifir_bakiye: false,
      ayaklar: [
        // İki varlıklı ayak: ayak satırı ayrı; TMG'nin fiyatı yok, DZE'nin iki hesabı var
        {
          ayak: "sp500", ad: "S&P 500", deger_tl: null, agirlik_yuzde: null, sifir_bakiye: false,
          varliklar: [
            { varlik: "TMG", ad: "Örnek Yabancı Hisse Fonu", tur: "fon", birim: "pay", miktar: "500",
              deger_tl: null, deger_notu: "Fiyat yok (27.11.2026 veya öncesi); değer bilinmiyor.", fiyat: null,
              maliyet: { durum: "bilinmiyor", bilinen_tl: null, bilinmeyen_miktar: "500" }, agirlik_yuzde: null, sifir_bakiye: false,
              maliyete_gore: null, maliyet_farki_notu: "değer bilinmiyor; maliyet farkı hesaplanmadı",
              hesaplar: [{ ...hesap("fon_tmg", "500", null), maliyet: { durum: "bilinmiyor", bilinen_tl: null, bilinmeyen_miktar: "500" } }] },
            { varlik: "DZE", ad: "Örnek Endeks Fonu", tur: "fon", birim: "pay", miktar: "100.12345678",
              deger_tl: "200.00", deger_notu: null,
              fiyat: { fiyat: "2.00339932", tarih: "2026-09-01", kaynak: "tefas_dosya", kaynak_etiketi: "TEFAS dosyası",
                yas_gun: 87, eski: true },
              maliyet: { durum: "bilinen", bilinen_tl: "150.00", bilinmeyen_miktar: null }, agirlik_yuzde: "1.00", sifir_bakiye: false,
              maliyete_gore: { maliyet_tl: "150.00", fark_tl: "50.00", fark_yuzde: "33.33", maliyet_konum_yuzde: "1.88",
                deger_konum_yuzde: "2.50", yon: "kar", dolu_genislik_yuzde: "1.88", ara_bas_yuzde: "1.88",
                ara_genislik_yuzde: "0.62" },
              maliyet_farki_notu: null,
              hesaplar: [hesap("fon_dze", "60", "120.00"), hesap("fon_dze_2", "40.12345678", "80.00")] },
          ],
        },
        // Tek varlıklı, tek hesaplı ayak: tek satırda birleşir
        {
          ayak: "gram_altin", ad: "Gram altın", deger_tl: "1000.00", agirlik_yuzde: "5.00", sifir_bakiye: false,
          varliklar: [
            { varlik: "gram_altin", ad: "Gram altın", tur: "metal", birim: "gram", miktar: "27.13013454",
              deger_tl: "1000.00", deger_notu: null,
              fiyat: { fiyat: "5136.18395419", tarih: "2026-11-20", kaynak: "elle", kaynak_etiketi: "elle, banka alış",
                yas_gun: 7, eski: false },
              // Kısmen bilinen maliyet: açılış bakiyesinin maliyeti bilinmiyor, sonradan alınan kısmınki biliniyor
              maliyet: { durum: "kismen", bilinen_tl: "900.00", bilinmeyen_miktar: "9.5" }, agirlik_yuzde: "5.00",
              sifir_bakiye: false, maliyete_gore: null,
              maliyet_farki_notu: "maliyetin bir kısmı bilinmiyor; maliyet farkı hesaplanmadı",
              hesaplar: [hesap("kt_altin", "27.13013454", "1000.00", "altin_hesabi")] },
          ],
        },
      ],
    },
    // Bütün hesapları sıfır olan kova: hiç gösterilmez
    {
      kod: "ACIL", ad: "Acil durum", deger_tl: "0.00", agirlik_yuzde: "0.00", sifir_bakiye: true,
      ayaklar: [{
        ayak: null, ad: "Ayaksız", deger_tl: "0.00", agirlik_yuzde: "0.00", sifir_bakiye: true,
        varliklar: [
          { varlik: "TL", ad: "Türk lirası", tur: "tl", birim: "TL", miktar: "0", deger_tl: "0.00", deger_notu: null,
            fiyat: null, maliyet: null, agirlik_yuzde: "0.00", sifir_bakiye: true,
            maliyete_gore: null, maliyet_farki_notu: null,
            hesaplar: [{ ...hesap("katilma_acil", "0", "0.00", "katilma"), maliyet: null, agirlik_yuzde: "0.00",
              sifir_bakiye: true }] },
        ],
      }],
    },
    // Dağıtılmamış nakit: TL'nin iki hesabından biri sıfır bakiyeli; gizlenince tek hesap kalır (tek satır)
    {
      kod: "DAGITILMAMIS", ad: "Dağıtılmamış nakit", deger_tl: "30000.00", agirlik_yuzde: "4.19", sifir_bakiye: false,
      ayaklar: [{
        ayak: null, ad: "Ayaksız", deger_tl: "30000.00", agirlik_yuzde: "4.19", sifir_bakiye: false,
        varliklar: [
          { varlik: "TL", ad: "Türk lirası", tur: "tl", birim: "TL", miktar: "30000", deger_tl: "30000.00",
            deger_notu: null, fiyat: null, maliyet: null, agirlik_yuzde: "4.19", sifir_bakiye: false,
            maliyete_gore: null, maliyet_farki_notu: "maliyet farkı yok (TL)",
            hesaplar: [
              { ...hesap("vadesiz", "30000", "30000.00", "vadesiz"), maliyet: null, agirlik_yuzde: "4.19" },
              { ...hesap("borsa_tl", "0", "0.00", "vadesiz"), maliyet: null, agirlik_yuzde: "0.00", kurum: "ornekborsa",
                kurum_ad: "Örnek Kripto Borsası (demo)", sifir_bakiye: true },
            ] },
        ],
      }],
    },
    {
      kod: "PLAN_DISI", ad: "Plan dışı", deger_tl: "6026.90", agirlik_yuzde: "0.84", sifir_bakiye: false,
      ayaklar: [{
        ayak: null, ad: "Ayaksız", deger_tl: "6026.90", agirlik_yuzde: "0.84", sifir_bakiye: false,
        varliklar: [
          // Bütün hesapları sıfır: varlık satırı da gösterilmez
          { varlik: "UYD", ad: "Örnek Coin (uydurma)", tur: "kripto", birim: "adet", miktar: "0", deger_tl: "0.00",
            deger_notu: null, fiyat: null, maliyet: { durum: "bilinen", bilinen_tl: "0.00", bilinmeyen_miktar: null },
            agirlik_yuzde: "0.00", sifir_bakiye: true, maliyete_gore: null, maliyet_farki_notu: null,
            hesaplar: [{ ...hesap("kripto_uyd", "0", "0.00", "kripto"), agirlik_yuzde: "0.00", sifir_bakiye: true }] },
          { varlik: "BTC", ad: "Bitcoin (demo)", tur: "kripto", birim: "adet", miktar: "0.00201596",
            deger_tl: "6026.90", deger_notu: null,
            fiyat: { fiyat: "2989590.599712", tarih: "2026-11-20", kaynak: "elle", kaynak_etiketi: "elle",
              yas_gun: 7, eski: false },
            maliyet: { durum: "bilinen", bilinen_tl: "8000.00", bilinmeyen_miktar: null }, agirlik_yuzde: "0.84", sifir_bakiye: false,
            maliyete_gore: { maliyet_tl: "8000.00", fark_tl: "-1973.10", fark_yuzde: "-24.66", maliyet_konum_yuzde: "100.00",
              deger_konum_yuzde: "75.34", yon: "zarar", dolu_genislik_yuzde: "75.34", ara_bas_yuzde: "75.34",
              ara_genislik_yuzde: "24.66" },
            maliyet_farki_notu: null,
            hesaplar: [{ ...hesap("kripto_btc", "0.00201596", "6026.90", "kripto"), kurum: "ornekborsa",
              kurum_ad: "Örnek Kripto Borsası (demo)" }] },
        ],
      }],
    },
  ],
};
