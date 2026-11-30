/**
 * Tek ikon seti: lucide-react (ISC, pakette gömülü; CDN yok). İnce çizgi (1.5), renk metinden (currentColor).
 * - Uyarı ve açılır ok (her yerde).
 * - Varlık türü ikonları: yalnızca varlık, hesap ve kurum satırlarında; varlığın sabit renginde.
 * - Marka simgeleri commit edilmez: git dışı arayuz/public/yerel-logolar/<kod>.svg|png varsa API (/api/logolar)
 *   adresini verir ve <img> yüklenir; yoksa (ve demoda her zaman) kurum için baş harfli sade rozet, varlık için
 *   tür ikonu. Kod logo indirmez; eşleme yalnızca kodla.
 */
import { useQuery } from "@tanstack/react-query";
import {
  Banknote,
  ChartCandlestick,
  ChartLine,
  ChevronDown,
  ChevronRight,
  Coins,
  Cuboid,
  Globe,
  Hexagon,
  Landmark,
  LifeBuoy,
  type LucideIcon,
  Shapes,
  TriangleAlert,
  Wallet,
} from "lucide-react";

import { logolarGetir } from "../api/istemci";
import { kovaMetni } from "./renkler";

const CIZGI = 1.5;

export function UyariIkonu({ className = "" }: { className?: string }) {
  return <TriangleAlert size={14} strokeWidth={CIZGI} aria-hidden="true" className={`shrink-0 ${className}`} />;
}

export function OkIkonu({ className = "", asagi = false }: { className?: string; asagi?: boolean }) {
  const Ikon = asagi ? ChevronDown : ChevronRight;
  return <Ikon size={14} strokeWidth={CIZGI} aria-hidden="true" className={`shrink-0 ${className}`} />;
}

/** Strateji ayağının sabit rengi (metin rengi sınıfı); tanımsızsa null. */
const AYAK_METNI: Record<string, string> = {
  gram_altin: "text-altin",
  sp500: "text-sp500",
  bist100: "text-bist100",
  tl_mevduat: "text-tl",
};

export interface TurGorunumu {
  Ikon: LucideIcon;
  renk: string;
  ad: string;
}

/**
 * Varlık türü ikonu ve rengi. Strateji ayağı biliniyorsa renk ayağın rengidir; hisse fonlarında S&P 500 (küre) ile
 * BIST 100 (mum grafiği) ayrı biçimdedir. TL hesabı (katılma, vadesiz) banka binası; "diger" TL hesabı nakit.
 */
export function turGorunumu(varlik: { varlik: string; tur: string }, ayak: string | null | undefined,
  hesapTurleri: readonly string[] = []): TurGorunumu {
  const ayakRengi = ayak ? AYAK_METNI[ayak] : undefined;
  switch (varlik.tur) {
    case "metal": {
      const gumus = varlik.varlik.toLowerCase().includes("gumus");
      return gumus
        ? { Ikon: Cuboid, renk: ayakRengi ?? "text-gumus", ad: "gümüş" }
        : { Ikon: Coins, renk: ayakRengi ?? "text-altin", ad: "altın" };
    }
    case "fon":
      if (ayak === "sp500") return { Ikon: Globe, renk: "text-sp500", ad: "yabancı hisse fonu" };
      if (ayak === "bist100") return { Ikon: ChartCandlestick, renk: "text-bist100", ad: "BIST hisse fonu" };
      return { Ikon: ChartLine, renk: ayakRengi ?? "text-plan-disi", ad: "fon" };
    case "tl": {
      const nakit = hesapTurleri.length > 0 && hesapTurleri.every((t) => t === "diger");
      return nakit
        ? { Ikon: Banknote, renk: ayakRengi ?? "text-tl", ad: "nakit" }
        : { Ikon: Landmark, renk: ayakRengi ?? "text-tl", ad: "TL hesabı" };
    }
    case "kripto":
      return { Ikon: Hexagon, renk: ayakRengi ?? "text-plan-disi", ad: "kripto" };
    default:
      return { Ikon: ChartLine, renk: ayakRengi ?? "text-plan-disi", ad: varlik.tur };
  }
}

/** /api/logolar: kod -> yerel adres. Demoda ve klasör yoksa boş; hata da boş sayılır (rozet ve ikon kalır). */
export function useLogolar(): Record<string, string> {
  const sorgu = useQuery({ queryKey: ["logolar"], queryFn: logolarGetir, staleTime: Infinity, retry: false });
  return sorgu.data?.dosyalar ?? {};
}

/** Kurum adının baş harfleri: "Örnek Katılım Bankası (demo)" -> "ÖK"; tek kelimede ilk iki harf. */
export function basHarfler(ad: string): string {
  const kelimeler = ad.replace(/\(.*?\)/g, " ").split(/[\s.\-_/]+/).filter((k) => /\p{L}/u.test(k));
  const harfler = kelimeler.length >= 2
    ? `${kelimeler[0]?.[0] ?? ""}${kelimeler[1]?.[0] ?? ""}`
    : (kelimeler[0] ?? ad).slice(0, 2);
  return harfler.toLocaleUpperCase("tr-TR");
}

const SIMGE = "inline-flex size-5 shrink-0 items-center justify-center";

/** Logo yokken kurum için baş harf rozeti: ince çerçeveli daire, nötr ton (tasarım turu 4). */
export function KurumSimgesi({ kod, ad, logolar }: { kod: string; ad: string; logolar: Record<string, string> }) {
  const adres = logolar[kod];
  if (adres) {
    return <img src={adres} alt="" className={`${SIMGE} rounded-full object-contain`} data-testid={`logo-${kod}`} />;
  }
  return (
    <span aria-hidden="true" data-testid={`rozet-${kod}`}
          className={`${SIMGE} rounded-full border border-soluk text-[9px] leading-none text-ikincil`}>
      {basHarfler(ad)}
    </span>
  );
}

const KOVA_IKONLARI: Record<string, { Ikon: LucideIcon; ad: string }> = {
  ACIL: { Ikon: LifeBuoy, ad: "acil durum" },
  DAGITILMAMIS: { Ikon: Wallet, ad: "nakit" },
  PLAN_DISI: { Ikon: Shapes, ad: "plan dışı" },
};

/** Kova ikonu (renk karesi yerine), kova renginde: acil can simidi, nakit cüzdan, plan dışı nötr küme. */
export function KovaIkonu({ kod }: { kod: string }) {
  const { Ikon, ad } = KOVA_IKONLARI[kod] ?? { Ikon: Shapes, ad: "kova" };
  return (
    <span className={`${SIMGE} ${kovaMetni(kod)}`} data-testid={`kova-ikonu-${kod}`} title={ad}>
      <Ikon size={16} strokeWidth={CIZGI} aria-hidden="true" />
    </span>
  );
}

const AYAK_IKONLARI: Record<string, LucideIcon> = {
  gram_altin: Coins,
  sp500: Globe,
  bist100: ChartCandlestick,
  tl_mevduat: Landmark,
};

/** Strateji ayağının tür ikonu, ayağın renginde (16 px). Yerel logo ayak koduyla eşleşirse o (ör. gram_altin). */
export function AyakIkonu({ ayak, logolar }: { ayak: string; logolar: Record<string, string> }) {
  const adres = logolar[ayak];
  if (adres) {
    return <img src={adres} alt="" className={`${SIMGE} object-contain`} data-testid={`logo-${ayak}`} />;
  }
  const Ikon = AYAK_IKONLARI[ayak] ?? ChartLine;
  return (
    <span className={`${SIMGE} ${AYAK_METNI[ayak] ?? "text-plan-disi"}`} data-testid={`ayak-ikonu-${ayak}`}>
      <Ikon size={16} strokeWidth={CIZGI} aria-hidden="true" />
    </span>
  );
}

interface VarlikSimgesiOzellikleri {
  varlik: { varlik: string; tur: string };
  ayak?: string | null | undefined;
  hesapTurleri?: readonly string[];
  logolar: Record<string, string>;
}

export function VarlikSimgesi({ varlik, ayak, hesapTurleri = [], logolar }: VarlikSimgesiOzellikleri) {
  const adres = logolar[varlik.varlik];
  if (adres) {
    return <img src={adres} alt="" className={`${SIMGE} object-contain`} data-testid={`logo-${varlik.varlik}`} />;
  }
  const { Ikon, renk, ad } = turGorunumu(varlik, ayak, hesapTurleri);
  return (
    <span className={`${SIMGE} ${renk}`} data-testid={`tur-${varlik.varlik}`} title={ad}>
      <Ikon size={16} strokeWidth={CIZGI} aria-hidden="true" />
    </span>
  );
}
