/**
 * tr-TR biçimlendirme. Yalnızca biçim: API'den gelen ondalık noktalı metinler ("1234.56") Türkçe yazıma
 * çevrilir. Burada getiri, değer ya da ağırlık hesabı yapılmaz (hesap Python'da).
 */

const EKSI = "−";
const BOS = "—";
const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
  "Kasım", "Aralık"] as const;

const tlBicimi = new Intl.NumberFormat("tr-TR", {
  style: "currency", currency: "TRY", minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const isaretliIkiOndalik = new Intl.NumberFormat("tr-TR", {
  minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
const isaretsizIkiOndalik = new Intl.NumberFormat("tr-TR", {
  minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "never",
});
const miktarBicimi = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 8 });

function sayiyaCevir(metin: string): number {
  if (!/^-?\d+(\.\d+)?$/.test(metin)) throw new Error(`Geçersiz sayı metni: ${metin}`);
  return Number(metin);
}

function eksiIsareti(metin: string): string {
  return metin.replace(/^-/, EKSI);
}

/** "1234.56" -> "₺1.234,56"; "-5.00" -> "−₺5,00"; null -> "—" */
export function tl(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  return eksiIsareti(tlBicimi.format(sayiyaCevir(metin)));
}

/** "25.12" -> "%25,12"; isaretli: "1.20" -> "+%1,20", "-1.20" -> "−%1,20" */
export function yuzde(metin: string | null | undefined, isaretli = false): string {
  if (metin == null) return BOS;
  const sayi = sayiyaCevir(metin);
  const isaret = sayi < 0 ? EKSI : isaretli && sayi > 0 ? "+" : "";
  return `${isaret}%${isaretsizIkiOndalik.format(sayi)}`;
}

/** Hedeften fark (puan): "1.20" -> "+1,20 puan" */
export function puan(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  return `${eksiIsareti(isaretliIkiOndalik.format(sayiyaCevir(metin)))} puan`;
}

/** Miktar: "27.13013454" -> "27,13013454" (en çok 8 ondalık) */
export function miktar(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  return eksiIsareti(miktarBicimi.format(sayiyaCevir(metin)));
}

/** "2026-11-26" -> "26.11.2026" (saat dilimi etkisi olmasın diye Date kullanılmaz) */
export function tarih(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  const eslesme = /^(\d{4})-(\d{2})-(\d{2})$/.exec(metin);
  if (!eslesme) throw new Error(`Geçersiz tarih: ${metin}`);
  return `${eslesme[3]}.${eslesme[2]}.${eslesme[1]}`;
}

/**
 * Düzyazı tarihi (mikro tipografi: düzyazıda uzun, tablo ve listede sayısal tarih): "2026-11-29" -> "29 Kasım".
 * referans verilirse ve yılı farklıysa yıl da yazılır: ("2025-12-31", "2026-11-29") -> "31 Aralık 2025".
 * Ek gerektiren cümleler ("31 Ekim'den") API'den hazır gelir.
 */
export function uzunTarih(metin: string | null | undefined, referans?: string | null): string {
  if (metin == null) return BOS;
  const eslesme = /^(\d{4})-(\d{2})-(\d{2})$/.exec(metin);
  const ayAdi = eslesme ? AYLAR[Number(eslesme[2]) - 1] : undefined;
  if (!eslesme || ayAdi === undefined) throw new Error(`Geçersiz tarih: ${metin}`);
  const yil = referans != null && referans.slice(0, 4) !== eslesme[1] ? ` ${eslesme[1]}` : "";
  return `${Number(eslesme[3])} ${ayAdi}${yil}`;
}

export interface TlParcalari {
  /** "−" ya da boş */
  isaret: string;
  /** "726.027" */
  tam: string;
  /** ",43" */
  kurus: string;
}

/**
 * Büyük toplam için TL parçaları (₺ ve kuruş küçük yazılır; ekran okuyucu tek sayıyı tl() ile okur):
 * "726027.43" -> { isaret: "", tam: "726.027", kurus: ",43" }. Yalnızca biçim.
 */
export function tlParcalari(metin: string): TlParcalari {
  const s = sayiyaCevir(metin);
  const metinTr = isaretsizIkiOndalik.format(Math.abs(s));
  const virgul = metinTr.lastIndexOf(",");
  return { isaret: s < 0 ? EKSI : "", tam: metinTr.slice(0, virgul), kurus: metinTr.slice(virgul) };
}

/** "2026-10" -> "Ekim 2026" */
export function ay(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  const eslesme = /^(\d{4})-(\d{2})$/.exec(metin);
  const ayAdi = eslesme ? AYLAR[Number(eslesme[2]) - 1] : undefined;
  if (!eslesme || ayAdi === undefined) throw new Error(`Geçersiz ay: ${metin}`);
  return `${ayAdi} ${eslesme[1]}`;
}

export interface FiyatTazeligi {
  tarih: string;
  kaynak_etiketi: string;
  eski: boolean;
}

/** Fiyatın yanındaki tazelik etiketi: "20.11.2026 · elle, banka alış" (eskiyse "· eski" eklenir) */
export function tazelikEtiketi(fiyat: FiyatTazeligi): string {
  const temel = `${tarih(fiyat.tarih)} · ${fiyat.kaynak_etiketi}`;
  return fiyat.eski ? `${temel} · eski` : temel;
}

/** API'nin ondalık metnini sayıya çevirir (yalnızca çizim ve rakam geçişi için; hesap yapılmaz). */
export function sayi(metin: string): number {
  return sayiyaCevir(metin);
}

const KISA_AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"] as const;

/** Grafik ekseni için kısa ay adı: "2026-01-31" -> "Oca" */
export function ayKisa(metin: string): string {
  const eslesme = /^(\d{4})-(\d{2})-(\d{2})$/.exec(metin);
  const ad = eslesme ? KISA_AYLAR[Number(eslesme[2]) - 1] : undefined;
  if (!eslesme || ad === undefined) throw new Error(`Geçersiz tarih: ${metin}`);
  return ad;
}

/** Ay sonu tarihinin ayı: "2026-01-31" -> "Ocak 2026" */
export function tarihinAyi(metin: string): string {
  return ay(metin.slice(0, 7));
}

const kisaOndalik = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 1 });

/** Grafik ekseni için kısa tutar (kısaltma harfi yok): 800000 -> "₺800 bin", 1250000 -> "₺1,3 milyon" */
export function kisaTl(deger: number): string {
  const mutlak = Math.abs(deger);
  const isaret = deger < 0 ? EKSI : "";
  if (mutlak >= 1_000_000) return `${isaret}₺${kisaOndalik.format(mutlak / 1_000_000)} milyon`;
  if (mutlak >= 1_000) return `${isaret}₺${kisaOndalik.format(mutlak / 1_000)} bin`;
  return `${isaret}₺${kisaOndalik.format(mutlak)}`;
}

/*
 * Sayı hassasiyeti (tasarım turu 2, B3). Yalnızca gösterim: tam değer title/aria'da kalır.
 * Miktar: gram 2, fon payı 2, kripto adedi en çok 8 anlamlı basamak, diğerleri en çok 8 ondalık.
 * Fiyat: gram altın 2, fon 6 (TEFAS biçimi), diğerleri 2–6 ondalık. Kripto TL'de büyüklüğe göre: ₺1.000 ve üstü 0
 * ondalık, ₺1–₺1.000 arası 2 ondalık, ₺1'in altı 4 anlamlı basamak (₺0,5827; ₺0,0001234).
 */
const ikiOndalik = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const anlamli8 = new Intl.NumberFormat("tr-TR", { maximumSignificantDigits: 8 });
const fiyatBicimleri = {
  metal: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", minimumFractionDigits: 2,
    maximumFractionDigits: 2 }),
  fon: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", minimumFractionDigits: 6,
    maximumFractionDigits: 6 }),
  kriptoBuyuk: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", minimumFractionDigits: 0,
    maximumFractionDigits: 0 }),
  kriptoOrta: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", minimumFractionDigits: 2,
    maximumFractionDigits: 2 }),
  kriptoKucuk: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumSignificantDigits: 4 }),
  diger: new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", minimumFractionDigits: 2,
    maximumFractionDigits: 6 }),
} as const;

/** Varlık miktarı, türüne göre hassasiyetle: ("27.13013454", "metal") -> "27,13" */
export function varlikMiktari(metin: string | null | undefined, tur: string): string {
  if (metin == null) return BOS;
  const s = sayiyaCevir(metin);
  if (tur === "metal" || tur === "fon") return eksiIsareti(ikiOndalik.format(s));
  if (tur === "kripto") return eksiIsareti(anlamli8.format(s));
  return eksiIsareti(miktarBicimi.format(s));
}

/** Kripto fiyatının biçimi, mutlak büyüklüğe göre (yalnızca gösterim; tam değer title'da). */
function kriptoBicimi(s: number): Intl.NumberFormat {
  const mutlak = Math.abs(s);
  if (mutlak >= 1000) return fiyatBicimleri.kriptoBuyuk;
  if (mutlak >= 1) return fiyatBicimleri.kriptoOrta;
  return fiyatBicimleri.kriptoKucuk;
}

/**
 * Birim fiyat, varlık türüne göre: ("2.00339932", "fon") -> "₺2,003399", ("2989590.6", "kripto") -> "₺2.989.591",
 * ("3.3412", "kripto") -> "₺3,34", ("0.58273", "kripto") -> "₺0,5827"
 */
export function varlikFiyati(metin: string | null | undefined, tur: string): string {
  if (metin == null) return BOS;
  const s = sayiyaCevir(metin);
  const bicim = tur === "kripto" ? kriptoBicimi(s)
    : tur === "metal" || tur === "fon" ? fiyatBicimleri[tur] : fiyatBicimleri.diger;
  return eksiIsareti(bicim.format(s));
}

/** İşaretli tutar (hedeften fark gibi): "8276.34" -> "+₺8.276,34", "-12.00" -> "−₺12,00", "0.00" -> "₺0,00" */
export function isaretliTl(metin: string | null | undefined): string {
  if (metin == null) return BOS;
  const s = sayiyaCevir(metin);
  return s > 0 ? `+${tl(metin)}` : tl(metin);
}
