/**
 * Sabit renkler (token sınıfları). Strateji ayağı kodu -> varlık rengi; tanımsız ayak ve plan dışı gri.
 * Dağılım çubuğunda strateji dışı kovalar nötr gri tonlarıdır (index.css: --color-kova-*).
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
  PLAN_DISI: "bg-plan-disi",
};

/** Strateji dışı kovanın çubuk rengi (strateji kendi ayak renkleriyle çizilir). */
export function kovaZemini(kod: string): string {
  return KOVA_ZEMIN[kod] ?? "bg-plan-disi";
}
