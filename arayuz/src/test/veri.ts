/**
 * Bileşen testleri için uydurma API yanıtları (demo verisine benzer; gerçek veriyle ilgisi yok). Tipler
 * OpenAPI şemasından gelir: şema değişirse bu dosya derlenmez.
 */
import type {
  AylikSeri, DonemDegisimi, GenelBakis, Kurallar, Maliyet, Saglik, VadeBilgisi, Varliklar,
} from "../api/istemci";

export const saglik: Saglik = {
  uygulama: "Piyasa Tarayıcı dashboard", surum: "0.1.0", demo: true, veritabani: "hazir", salt_okuma: true,
  sema_surumu: 3, tufe_son_ay: "2026-10", hata: null,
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
    reel: { yuzde: null, gecici: true, notu: "Kasım TÜFE'si 05.12'de" },
    yontem: "Yeni para hariç, yaklaşık: uzun açıklama.", yontem_kisa: "Yeni para hariç, yaklaşık.",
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
  };
}

export function genelBakis(donem: "ay" | "ceyrek" | "yil" = "ay"): GenelBakis {
  return {
    tarih: "2026-11-27",
    bos: false,
    ana_mesaj: { tur: "bilgi", metin: "Bu ay yapacak bir şey yok, dengelemeye 34 gün kaldı.", aciklama: null,
      digerleri: [] },
    toplam: {
      deger_tl: "716816.27", eksik: [], etiket: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
      donem: donemVerisi(donem), reel_donem: reelDonemVerisi(donem), reel_donem_notu: null,
    },
    kovalar: [
      { kod: "STRATEJI", ad: "Strateji portföyü", deger_tl: "524276.07", eksik: [], hedef_tl: null,
        doluluk_yuzde: null, hedefe_kalan_tl: null, toplam_icindeki_yuzde: "73.14" },
      { kod: "ACIL", ad: "Acil durum", deger_tl: "120000.00", eksik: [], hedef_tl: "150000.00",
        doluluk_yuzde: "80.00", hedefe_kalan_tl: "30000.00", toplam_icindeki_yuzde: "16.74" },
      { kod: "DAGITILMAMIS", ad: "Dağıtılmamış nakit", deger_tl: "30000.00", eksik: [], hedef_tl: null,
        doluluk_yuzde: null, hedefe_kalan_tl: null, toplam_icindeki_yuzde: "4.19" },
      { kod: "PLAN_DISI", ad: "Plan dışı", deger_tl: "6026.90", eksik: [], hedef_tl: null, doluluk_yuzde: null,
        hedefe_kalan_tl: null, toplam_icindeki_yuzde: "0.84" },
    ],
    strateji: {
      tanimli: true, kod: "P10", ad: "%25 gram altın, %25 S&P 500, %25 BIST 100, %25 TL mevduat",
      baslangic: "2026-01-01", hesaplandi: true,
      ayaklar: [
        { ayak: "gram_altin", ad: "Gram altın", deger_tl: "139345.36", agirlik_yuzde: "26.58",
          toplam_icindeki_yuzde: "19.44", hedef_yuzde: "25.00", fark_puan: "1.58", fark_tl: "8276.34",
          hedefte: true },
        { ayak: "tl_mevduat", ad: "TL mevduat", deger_tl: "118094.96", agirlik_yuzde: "22.53",
          toplam_icindeki_yuzde: "16.47", hedef_yuzde: "25.00", fark_puan: "-2.47", fark_tl: "-12974.06",
          hedefte: true },
      ],
    },
    dengeleme: { tarih: "2026-12-31", kalan_gun: 34 },
    tazelik: {
      esik_gun: 35, eski_sayisi: 0, en_eski_tarih: "2026-11-20", fiyatsiz: [],
      satirlar: [{ varlik: "gram_altin", ad: "Gram altın", fiyat: { fiyat: "5136.18", tarih: "2026-11-20",
        kaynak: "elle", kaynak_etiketi: "elle, banka alış", yas_gun: 7, eski: false } }],
    },
    tampon: { tanimli: false, tampon_tl: null, fazla_nakit_tl: null,
      bilgi: "Tampon tanımlı değil (config_yerel.py'de NAKIT_TAMPONU_TL); fazla nakit hesaplanmıyor." },
    uyarilar: [],
    son_yedek: { metin: "Demo: yedek denetimi yapılmıyor.", uyari: false, zaman: null, degisiklik_var: null },
    tufe: { son_ay: "2026-10", kural: "Reel değer kuralı.", bilgi: null, guncel_degil_notu: null },
  };
}

export const aylikSeri: AylikSeri = {
  tarih: "2026-11-27",
  reel_aciklama: "Reel değerler Ekim 2026 TL'siyle (yayımlanmış son TÜFE ayı).",
  reel_bekleyen_notu: "Kasım TÜFE'si 05.12'de",
  ay_sonu_sayisi: 2, yatirilan_notu: null, yaklasik_notu: null, grafik_notu: null, reel_grafik_notu: null,
  noktalar: [
    { tarih: "2026-09-30", ay_ici: false, toplam_tl: "597914.20", kovalar: {}, yatirilan_tl: "525500.00",
      reel_tl: "615187.98", yatirilan_reel_tl: "596749.18", reel_gecici: false },
    { tarih: "2026-10-31", ay_ici: false, toplam_tl: "643262.60", kovalar: {}, yatirilan_tl: "561000.00",
      reel_tl: "643262.60", yatirilan_reel_tl: "632249.18", reel_gecici: false },
    // TÜFE'si yayımlanmamış: reel değer yok
    { tarih: "2026-11-27", ay_ici: true, toplam_tl: "716816.27", kovalar: {}, yatirilan_tl: "592500.00",
      reel_tl: null, yatirilan_reel_tl: null, reel_gecici: true },
  ],
};

export const kurallar: Kurallar = {
  dengeleme_ay: 12, dengeleme_gun: 31, reel_dusus_esigi_yuzde: 35, fiyat_eski_gun: 35, tufe_yayin_gunu: 5,
  tufe_kurali: "Reel değer kuralı.", deger_etiketi: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
  degisim_yontemi: "Yeni para hariç, yaklaşık: dönemdeki dış nakit akışları dönem sonunda sayılır.",
  metinler: ["Sapma bandı yok; dengeleme yılda bir, 31.12'de yapılır."], tavsiye_degil: "Hesaptır, tavsiye değildir.",
};

const hesap = (kod: string, miktar: string, deger: string | null, tur = "fon") => ({
  kod, tur, kurum: "ornek", kurum_ad: "Örnek Banka (uydurma)", miktar, deger_tl: deger,
  maliyet: { durum: "bilinen", bilinen_tl: "150.00", bilinmeyen_miktar: null } as Maliyet | null,
  agirlik_yuzde: deger == null ? null : "0.50",
  sifir_bakiye: false, vadeler: [] as VadeBilgisi[],
});

export const varliklar: Varliklar = {
  tarih: "2026-11-27", bos: false, etiket: "Bugünkü fiyatla değer (vergi ve masraf öncesi)",
  agirlik_aciklama: "Ağırlık: her satırda toplam varlık içindeki pay.",
  vade_aciklama: "Beklenen kâr payı yalnızca bilgidir; değere ve toplamlara katılmaz.",
  toplam_tl: null,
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
              hesaplar: [{ ...hesap("fon_tmg", "500", null), maliyet: { durum: "bilinmiyor", bilinen_tl: null, bilinmeyen_miktar: "500" } }] },
            { varlik: "DZE", ad: "Örnek Endeks Fonu", tur: "fon", birim: "pay", miktar: "100.12345678",
              deger_tl: "200.00", deger_notu: null,
              fiyat: { fiyat: "2.00339932", tarih: "2026-09-01", kaynak: "tefas_dosya", kaynak_etiketi: "TEFAS dosyası",
                yas_gun: 87, eski: true },
              maliyet: { durum: "bilinen", bilinen_tl: "150.00", bilinmeyen_miktar: null }, agirlik_yuzde: "1.00", sifir_bakiye: false,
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
              sifir_bakiye: false,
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
            agirlik_yuzde: "0.00", sifir_bakiye: true,
            hesaplar: [{ ...hesap("kripto_uyd", "0", "0.00", "kripto"), agirlik_yuzde: "0.00", sifir_bakiye: true }] },
          { varlik: "BTC", ad: "Bitcoin (demo)", tur: "kripto", birim: "adet", miktar: "0.00201596",
            deger_tl: "6026.90", deger_notu: null,
            fiyat: { fiyat: "2989590.599712", tarih: "2026-11-20", kaynak: "elle", kaynak_etiketi: "elle",
              yas_gun: 7, eski: false },
            maliyet: { durum: "bilinen", bilinen_tl: "8000.00", bilinmeyen_miktar: null }, agirlik_yuzde: "0.84", sifir_bakiye: false,
            hesaplar: [{ ...hesap("kripto_btc", "0.00201596", "6026.90", "kripto"), kurum: "ornekborsa",
              kurum_ad: "Örnek Kripto Borsası (demo)" }] },
        ],
      }],
    },
  ],
};
