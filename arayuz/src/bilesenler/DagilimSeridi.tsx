/**
 * Dağılım şeridi (tasarım turu 4, sayfanın imza öğesi). Sayfa genişliğinde 44 px şerit: önce strateji ayakları
 * (sabit varlık renkleri), 4 px boşluk, sonra kovalar (acil, nakit, taralı plan dışı). Genişlikler API'nin toplam
 * içindeki paylarıdır (flex-grow); burada toplama ya da bölme yok.
 *
 * - Yüzde şeridin içinde büyük; sığmayan dilimde yazılmaz (ölçülür; değer alttaki listelerde var). Adlar altında,
 *   aynı kural; 640 px altında ad satırı yok. En altta strateji / strateji dışı ayrımı ve toplamları (API).
 * - Bağlantılı vurgulama: dilime gelince (fare, dokunma, odak) diğer dilimler 150 ms soluklaşır ve ilgili liste
 *   satırı vurgulanır; listedeki satıra gelince de bu dilim (durum GenelBakis'te).
 * - Klavye: şerit tek Tab durağı; ok tuşları, Home ve End dilimler arasında gezer.
 * - İlk açılış: şerit soldan sağa açılır (clip-path, --sure-yavas); sonra paylar değişirse eski genişlikten yeniye.
 */
import { type KeyboardEvent, type RefObject, useLayoutEffect, useRef, useState } from "react";

import type { AyakAgirligi, DagilimGrubu, Kova } from "../api/istemci";
import { tl, yuzde } from "../bicim";
import { useCubukGirisi } from "./hareket";
import { ayakZemini, dilimEtiketZemini, dilimYazisi, kovaZemini } from "./renkler";
import { tusHedefi } from "./Segmentler";

export interface Dilim {
  anahtar: string;
  ad: string;
  grup: "strateji" | "diger";
  tutar: string | null;
  pay: string;
  renk: string;
}

/** API'nin kova ve ayak satırlarından çizim dilimleri; payı sıfır olan dilim çizilmez. */
export function dilimleriKur(kovalar: readonly Kova[], ayaklar: readonly AyakAgirligi[]): Dilim[] {
  const dilimler: Dilim[] = [];
  for (const k of kovalar) {
    if (k.toplam_icindeki_yuzde == null) continue;
    if (k.kod === "STRATEJI" && ayaklar.length > 0 && ayaklar.every((a) => a.toplam_icindeki_yuzde != null)) {
      for (const a of ayaklar) {
        dilimler.push({ anahtar: `ayak-${a.ayak}`, ad: a.ad, grup: "strateji", tutar: a.deger_tl,
          pay: a.toplam_icindeki_yuzde ?? "0", renk: ayakZemini(a.ayak) });
      }
      continue;
    }
    dilimler.push({ anahtar: `kova-${k.kod}`, ad: k.ad, grup: k.kod === "STRATEJI" ? "strateji" : "diger",
      tutar: k.deger_tl, pay: k.toplam_icindeki_yuzde, renk: kovaZemini(k.kod) });
  }
  return dilimler.filter((d) => Number(d.pay) > 0);
}

/** Etiket dilime sığıyor mu? (iki genişlik de piksel) */
export function etiketSigar(etiketGenisligi: number, dilimGenisligi: number): boolean {
  return etiketGenisligi > 0 && etiketGenisligi <= dilimGenisligi;
}

/** Hücrelerin ilk çocuğu sığmıyorsa sırasını döndürür (yalnızca yerleşim ölçüsü). */
function useSigmayanlar(satir: RefObject<HTMLDivElement | null>, imza: string): ReadonlySet<number> {
  const [gizli, setGizli] = useState<ReadonlySet<number>>(() => new Set());
  useLayoutEffect(() => {
    const oge = satir.current;
    if (!oge) return;
    const olc = () => {
      const yeni = new Set<number>();
      oge.querySelectorAll<HTMLElement>("[data-hucre]").forEach((hucre, sira) => {
        const etiket = hucre.querySelector<HTMLElement>("[data-etiket]");
        if (!etiket || !etiketSigar(etiket.offsetWidth, hucre.clientWidth)) yeni.add(sira);
      });
      setGizli((eski) => (eski.size === yeni.size && [...yeni].every((s) => eski.has(s)) ? eski : yeni));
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
  }, [satir, imza]);
  return gizli;
}

interface SeritOzellikleri {
  kovalar: readonly Kova[];
  ayaklar: readonly AyakAgirligi[];
  gruplar: readonly DagilimGrubu[];
  vurgu: string | null;
  vurguDegistir: (anahtar: string | null) => void;
}

export function DagilimSeridi({ kovalar, ayaklar, gruplar, vurgu, vurguDegistir }: SeritOzellikleri) {
  const dilimler = dilimleriKur(kovalar, ayaklar);
  const imza = dilimler.map((d) => `${d.anahtar}:${d.pay}`).join("|");
  const serit = useRef<HTMLDivElement>(null);
  const adSatiri = useRef<HTMLDivElement>(null);
  const dilimOgeleri = useRef<(HTMLDivElement | null)[]>([]);
  const [tabSirasi, setTabSirasi] = useState(0);
  const sigmayanYuzde = useSigmayanlar(serit, imza);
  const sigmayanAd = useSigmayanlar(adSatiri, imza);
  const giris = useCubukGirisi("serit");

  if (kovalar.some((k) => k.toplam_icindeki_yuzde == null)) {
    return <p className="text-govde text-ikincil">Değeri bilinmeyen hesap olduğu için dağılım çizilmedi.</p>;
  }
  const ilkDiger = dilimler.findIndex((d) => d.grup === "diger");
  const tus = (olay: KeyboardEvent<HTMLDivElement>, sira: number) => {
    const hedef = tusHedefi(olay.key, sira, dilimler.length);
    if (hedef === null) return;
    olay.preventDefault();
    dilimOgeleri.current[hedef]?.focus();
  };
  const durak = Math.min(tabSirasi, dilimler.length - 1);
  const ozet = dilimler.map((d) => `${d.ad} ${yuzde(d.pay)}`).join(", ");
  const bosluk = (sira: number) => (sira === ilkDiger && sira > 0 ? "ml-1" : "");
  const esneme = (d: Dilim) => ({ flexGrow: Number(d.pay), flexBasis: 0 });

  return (
    <div data-testid="dagilim">
      <div ref={serit} role="group" aria-label={`Dağılım: ${ozet}. Ok tuşlarıyla dilimler arasında gezinilir.`}
           data-testid="dagilim-seridi" className="flex h-11 w-full gap-[3px] gecis-yavas"
           style={{ clipPath: giris.hazir ? "inset(0 0 0 0)" : "inset(0 100% 0 0)" }}>
        {dilimler.map((d, sira) => (
          <div key={d.anahtar} ref={(o) => { dilimOgeleri.current[sira] = o; }} data-hucre=""
               role="img" aria-label={`${d.ad}: ${tl(d.tutar)}, toplam içinde ${yuzde(d.pay)}`}
               tabIndex={sira === durak ? 0 : -1} data-testid={`dilim-${d.anahtar}`}
               data-vurgu={vurgu === d.anahtar ? "evet" : undefined}
               className={`flex min-w-[2px] items-center overflow-hidden rounded-[2px] ${d.renk} ${bosluk(sira)}
                           gecis-vurgu focus-visible:relative focus-visible:z-10
                           ${vurgu != null && vurgu !== d.anahtar ? "opacity-35" : ""}`}
               style={esneme(d)}
               onMouseEnter={() => vurguDegistir(d.anahtar)} onMouseLeave={() => vurguDegistir(null)}
               onFocus={() => { setTabSirasi(sira); vurguDegistir(d.anahtar); }} onBlur={() => vurguDegistir(null)}
               onKeyDown={(olay) => tus(olay, sira)}>
            {/* Taralı dilimde yazı düz zeminli küçük etiket alanında; dış boşluk + iç boşluk = px-2.5, yani
                yazının yeri ve sığma ölçüsü diğer dilimlerle aynı */}
            <span data-etiket="" aria-hidden="true" data-gizli={sigmayanYuzde.has(sira) ? "evet" : "hayir"}
                  className={`${dilimEtiketZemini(d.renk) ? "px-1" : "px-2.5"} text-[15px] leading-none font-semibold
                              whitespace-nowrap sm:text-lg ${dilimYazisi(d.anahtar)}
                              ${sigmayanYuzde.has(sira) ? "invisible" : ""}`}>
              {dilimEtiketZemini(d.renk) ? (
                <span data-testid={`etiket-alani-${d.anahtar}`}
                      className={`rounded-[2px] px-1.5 py-0.5 ${dilimEtiketZemini(d.renk)}`}>
                  {yuzde(d.pay)}
                </span>
              ) : yuzde(d.pay)}
            </span>
          </div>
        ))}
      </div>
      {/* Adlar: dilimlerle aynı esneme ve boşluk; her ad kendi diliminin başında */}
      <div ref={adSatiri} aria-hidden="true" data-testid="dagilim-adlari" className="mt-2 hidden gap-[3px] sm:flex">
        {dilimler.map((d, sira) => (
          <div key={d.anahtar} data-hucre="" className={`min-w-[2px] overflow-hidden ${bosluk(sira)}`}
               style={esneme(d)}>
            <span data-etiket="" data-testid={`ad-${d.anahtar}`}
                  className={`inline-block pr-2 pl-2.5 text-etiket whitespace-nowrap text-ikincil
                              ${sigmayanAd.has(sira) ? "invisible" : ""}`}>
              {d.ad}
            </span>
          </div>
        ))}
      </div>
      {gruplar.length > 0 ? (
        <div className="mt-3 flex gap-1 text-etiket sm:text-govde" data-testid="dagilim-gruplari">
          {gruplar.map((g) => (
            <p key={g.kod} style={{ flexGrow: Number(g.yuzde), flexBasis: 0 }}
               className={`min-w-fit border-t-2 pt-1.5 ${g.kod === "strateji"
                 ? "border-metin text-metin" : "border-soluk text-ikincil"} whitespace-nowrap`}>
              {g.ad} {yuzde(g.yuzde)}
            </p>
          ))}
        </div>
      ) : null}
    </div>
  );
}
