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
