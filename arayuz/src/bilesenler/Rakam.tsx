/**
 * Rakam: API'nin ondalık metnini tr-TR biçiminde gösterir. Geçiş (NumberFlow) yalnızca `hareket` true iken
 * olur; bunu yalnızca kullanıcının dönem ya da nominal/reel seçimi açar. Açılışta ve yenilemede düz.
 * prefers-reduced-motion açıksa hiçbir zaman geçiş yok. Hesap yapılmaz: işaret ve biçim yalnızca yazımdır.
 */
import NumberFlow from "@number-flow/react";

import { sayi } from "../bicim";
import { useHareketAzaltilmis } from "./hareket";

export type RakamBicimi = "tl" | "yuzde" | "yuzdeIsaretli";

const ONDALIK = { minimumFractionDigits: 2, maximumFractionDigits: 2 } as const;

interface RakamOzellikleri {
  deger: string | null | undefined;
  bicim: RakamBicimi;
  hareket: boolean;
  className?: string;
}

export function Rakam({ deger, bicim, hareket, className }: RakamOzellikleri) {
  const azaltilmis = useHareketAzaltilmis();
  if (deger == null) return <span className={className}>—</span>;
  const s = sayi(deger);
  const isaret = s < 0 ? "−" : bicim === "yuzdeIsaretli" && s > 0 ? "+" : "";
  const onEk = bicim === "tl" ? `${isaret}₺` : `${isaret}%`;
  return (
    <NumberFlow
      value={Math.abs(s)}
      locales="tr-TR"
      format={ONDALIK}
      prefix={onEk}
      animated={hareket && !azaltilmis}
      respectMotionPreference
      {...(className ? { className } : {})}
    />
  );
}
