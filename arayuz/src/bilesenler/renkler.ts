/**
 * Sabit renkler (token sınıfları). Strateji ayağı kodu -> varlık rengi; tanımsız ayak plan dışı tonu.
 * Kovalar (tasarım turu 4, karışım seti): acil durum lila, dağıtılmamış nakit koyu mavi, plan dışı açık nötr
 * üzerine tarama. Dilimin üstüne yazılan yüzdenin rengi zemin kontrastına göre (koyu mavi üstünde açık metin).
 */
const AYAK_ZEMIN: Record<string, string> = {
  gram_altin: "bg-altin",
  sp500: "bg-sp500",
  bist100: "bg-bist100",
  tl_mevduat: "bg-tl",
};

export function ayakZemini(ayak: string | null | undefined): string {
  return (ayak ? AYAK_ZEMIN[ayak] : undefined) ?? "bg-plan-disi";
}

const KOVA_ZEMIN: Record<string, string> = {
  ACIL: "bg-kova-acil",
  DAGITILMAMIS: "bg-kova-nakit",
  PLAN_DISI: "tarali-plan",
};

/** Strateji dışı kovanın şerit rengi (strateji kendi ayak renkleriyle çizilir); plan dışı taralı. */
export function kovaZemini(kod: string): string {
  return KOVA_ZEMIN[kod] ?? "tarali-plan";
}

const KOVA_METIN: Record<string, string> = {
  ACIL: "text-kova-acil",
  DAGITILMAMIS: "text-kova-nakit",
  PLAN_DISI: "text-plan-disi",
};

/** Kova ikonunun rengi (metin rengi sınıfı). */
export function kovaMetni(kod: string): string {
  return KOVA_METIN[kod] ?? "text-plan-disi";
}

/**
 * Taralı dilimde yazı düz renkli küçük etiket alanında (tarama çizgileri harflerin içinden geçmesin); dilimin geri
 * kalanı taralı kalır (renk tek kodlama değil). Taralı olmayan dilimde boş.
 */
export function dilimEtiketZemini(renk: string): string {
  return renk === "tarali-plan" ? "bg-plan-disi" : "";
}

/** Şerit diliminin üstündeki yüzdenin rengi: koyu mavi nakitte açık metin, diğer bütün dolgularda koyu. */
export function dilimYazisi(anahtar: string): string {
  return anahtar === "kova-DAGITILMAMIS" ? "text-metin" : "text-zemin";
}
