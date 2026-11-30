/**
 * Seçim segmentleri (tasarım turu 4). Seçili öğenin göstergesi kayar (transform, --sure-orta); ilk çizimde
 * kaymaz, yerinde başlar.
 * - OlcuSecici: Nominal | Reel hapı. Elle yazılmış role="radiogroup": ok tuşları, Home/End, roving tabindex.
 * - DonemSecici: Ay | Çeyrek | Yıl | Açılıştan beri, alt çizgili metin segmenti (kayan amber alt çizgi). Dönem
 *   başında değeri olmayan seçenek aria-disabled: ok tuşuyla odaklanır ama seçilmez; nedeni (API metni) ipucunda
 *   ve aria-describedby ile okunur.
 * Konum ölçümü yalnızca yerleşimdir (piksel); finansal hesap yok.
 */
import { type CSSProperties, type KeyboardEvent, type RefObject, useId, useLayoutEffect, useRef, useState } from "react";

import type { Donem, DonemSecenegi } from "../api/istemci";

export type Olcu = "nominal" | "reel";

const OLCULER: readonly { deger: Olcu; ad: string }[] = [
  { deger: "nominal", ad: "Nominal" },
  { deger: "reel", ad: "Reel" },
];

/** Seçili öğenin (data-segment) konumunu ölçer; gösterge için transform ve genişlik. */
export function useKayanGosterge(kap: RefObject<HTMLElement | null>, sira: number): CSSProperties {
  const [olcu, setOlcu] = useState<{ sol: number; genislik: number } | null>(null);
  const ilk = useRef(true);
  useLayoutEffect(() => {
    const oge = kap.current;
    if (!oge) return;
    const olc = () => {
      const hedef = oge.querySelectorAll<HTMLElement>("[data-segment]")[sira];
      if (!hedef) return;
      // Kapsayıcıya göre (öğe kendi konumlu sarmalayıcısının içinde olabilir)
      const sol = hedef.getBoundingClientRect().left - oge.getBoundingClientRect().left - oge.clientLeft;
      setOlcu({ sol, genislik: hedef.offsetWidth });
    };
    olc();
    let etkin = true;
    void document.fonts?.ready.then(() => { if (etkin) olc(); });
    const gozlemci = typeof ResizeObserver === "function" ? new ResizeObserver(olc) : null;
    gozlemci?.observe(oge);
    return () => {
      etkin = false;
      gozlemci?.disconnect();
    };
  }, [kap, sira]);
  useLayoutEffect(() => {
    if (olcu) ilk.current = false;
  }, [olcu]);
  if (!olcu) return { opacity: 0 };
  return {
    transform: `translateX(${olcu.sol}px)`,
    width: `${olcu.genislik}px`,
    // İlk ölçümde kaymasın (0'dan değil, yerinde başlar)
    ...(ilk.current ? { transitionDuration: "0s" } : {}),
  };
}

const OK_TUSLARI: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/** Ok tuşları, Home ve End için hedef sıra (dolaşımlı); başka tuşta null. */
export function tusHedefi(tus: string, sira: number, adet: number): number | null {
  if (tus === "Home") return 0;
  if (tus === "End") return adet - 1;
  const adim = OK_TUSLARI[tus];
  return adim === undefined ? null : (sira + adim + adet) % adet;
}

export function OlcuSecici({ olcu, degistir }: { olcu: Olcu; degistir: (o: Olcu) => void }) {
  const kap = useRef<HTMLDivElement>(null);
  const dugmeler = useRef<(HTMLButtonElement | null)[]>([]);
  const sira = OLCULER.findIndex((s) => s.deger === olcu);
  const gosterge = useKayanGosterge(kap, sira);
  const tus = (olay: KeyboardEvent<HTMLButtonElement>, i: number) => {
    const hedef = tusHedefi(olay.key, i, OLCULER.length);
    if (hedef === null) return;
    olay.preventDefault();
    const secenek = OLCULER[hedef];
    if (!secenek) return;
    if (secenek.deger !== olcu) degistir(secenek.deger);
    dugmeler.current[hedef]?.focus();
  };
  return (
    <div ref={kap} role="radiogroup" aria-label="Ölçü" data-testid="olcu-secici"
         className="relative flex rounded-full border border-ayrac p-0.5">
      <span aria-hidden="true" className="absolute inset-y-0.5 left-0 rounded-full bg-yuzey gecis-orta"
            style={gosterge} />
      {OLCULER.map((s, i) => (
        <button key={s.deger} ref={(o) => { dugmeler.current[i] = o; }} type="button" role="radio"
                aria-checked={s.deger === olcu} tabIndex={s.deger === olcu ? 0 : -1} data-segment=""
                onClick={() => { if (s.deger !== olcu) degistir(s.deger); }} onKeyDown={(olay) => tus(olay, i)}
                className={`relative min-h-10 rounded-full px-3 text-etiket gecis-hizli sm:min-h-7
                            ${s.deger === olcu ? "text-metin" : "text-ikincil hover:text-metin"}`}>
          {s.ad}
        </button>
      ))}
    </div>
  );
}

interface DonemSeciciOzellikleri {
  secenekler: readonly DonemSecenegi[];
  secili: Donem;
  degistir: (d: Donem) => void;
}

export function DonemSecici({ secenekler, secili, degistir }: DonemSeciciOzellikleri) {
  const kap = useRef<HTMLDivElement>(null);
  const dugmeler = useRef<(HTMLButtonElement | null)[]>([]);
  const [ipucu, setIpucu] = useState<number | null>(null);
  const kimlik = useId();
  const sira = Math.max(0, secenekler.findIndex((s) => s.donem === secili));
  const gosterge = useKayanGosterge(kap, sira);
  const [odak, setOdak] = useState(sira);
  const tus = (olay: KeyboardEvent<HTMLButtonElement>, i: number) => {
    if (olay.key === "Escape") {
      setIpucu(null);
      return;
    }
    const hedef = tusHedefi(olay.key, i, secenekler.length);
    if (hedef === null) return;
    olay.preventDefault();
    const secenek = secenekler[hedef];
    if (!secenek) return;
    // Seçilemeyen seçenek odaklanır (nedeni okunur) ama seçilmez
    if (secenek.etkin && secenek.donem !== secili) degistir(secenek.donem);
    setOdak(hedef);
    dugmeler.current[hedef]?.focus();
  };
  const tabDuragi = secenekler[odak]?.etkin === false || odak >= secenekler.length ? sira : odak;
  return (
    <div ref={kap} role="radiogroup" aria-label="Dönem" data-testid="donem-secici"
         className="relative flex flex-wrap gap-x-4 gap-y-1">
      {secenekler.map((s, i) => (
        <span key={s.donem} className="relative" onMouseEnter={() => { if (!s.etkin) setIpucu(i); }}
              onMouseLeave={() => setIpucu(null)}>
          <button ref={(o) => { dugmeler.current[i] = o; }} type="button" role="radio"
                  aria-checked={s.donem === secili} aria-disabled={!s.etkin || undefined}
                  aria-describedby={!s.etkin && s.neden ? `${kimlik}-${s.donem}` : undefined}
                  tabIndex={i === tabDuragi ? 0 : -1} data-segment="" data-testid={`donem-${s.donem}`}
                  onClick={() => { if (s.etkin && s.donem !== secili) degistir(s.donem); }}
                  onKeyDown={(olay) => tus(olay, i)}
                  onFocus={() => { setOdak(i); if (!s.etkin) setIpucu(i); }} onBlur={() => setIpucu(null)}
                  className={`min-h-10 pb-1.5 text-govde gecis-hizli sm:min-h-0
                              ${s.donem === secili ? "text-metin"
                                : s.etkin ? "text-ikincil hover:text-metin" : "cursor-default text-soluk"}`}>
            {s.ad}
          </button>
          {!s.etkin && s.neden ? (
            <span id={`${kimlik}-${s.donem}`} role="tooltip" data-testid={`donem-nedeni-${s.donem}`}
                  className={`absolute top-full z-10 w-max max-w-56 rounded-md border
                              border-ayrac bg-yuzey px-2.5 py-1.5 text-etiket text-ikincil
                              ${i >= secenekler.length / 2 ? "right-0" : "left-0"}
                              ${ipucu === i ? "soluklas" : "hidden"}`}>
              {s.neden}
            </span>
          ) : null}
        </span>
      ))}
      <span aria-hidden="true" data-testid="donem-gostergesi"
            className="absolute bottom-0 left-0 h-0.5 bg-vurgu gecis-orta" style={gosterge} />
    </div>
  );
}
