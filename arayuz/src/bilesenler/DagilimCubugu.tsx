/**
 * Dağılım çubuğu (tasarım turu 3, sayfanın imza öğesi). Strateji portföyü ayak renkleriyle (sabit varlık
 * renkleri), diğer kovalar nötr grilerle; dilimler arasında 2 px boşluk (kartın zemini görünür), köşeler yalnızca
 * uçlarda yuvarlak. Genişlikler API'nin toplam içindeki paylarıdır (flex-grow); burada toplama ya da bölme yok.
 *
 * - Doğrudan etiket: çubuğun altında, dilimin başına hizalı pay (üstte, rakam) ve ad. Dilime sığmayan etiket yazılmaz
 *   (ölçülür; ad ve pay alttaki listede zaten var). 640 px altında etiket satırı gizlenir, çubuk kalır.
 * - Fare ya da klavye odağı: sade ipucu (ad, tutar, pay); diğer dilimler 150 ms'de soluklaşır, başka hareket yok.
 * - Klavye: çubuk tek Tab durağıdır; ok tuşları, Home ve End dilimler arasında gezer. Her dilimin erişilebilir
 *   adı ipucuyla aynı bilgiyi taşır.
 */
import { type KeyboardEvent, useLayoutEffect, useRef, useState } from "react";

import type { AyakAgirligi, Kova } from "../api/istemci";
import { tl, yuzde } from "../bicim";
import { ayakZemini, kovaZemini } from "./renkler";

export interface Dilim {
  anahtar: string;
  ad: string;
  /** Strateji ayağıysa üst grup adı (ipucunda) */
  grup: string | null;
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
        dilimler.push({ anahtar: `ayak-${a.ayak}`, ad: a.ad, grup: k.ad, tutar: a.deger_tl,
          pay: a.toplam_icindeki_yuzde ?? "0", renk: ayakZemini(a.ayak) });
      }
      continue;
    }
    dilimler.push({ anahtar: `kova-${k.kod}`, ad: k.ad, grup: null, tutar: k.deger_tl, pay: k.toplam_icindeki_yuzde,
      renk: kovaZemini(k.kod) });
  }
  return dilimler.filter((d) => Number(d.pay) > 0);
}

/** Etiket dilime sığıyor mu? (iki genişlik de piksel; etiketin sağ iç boşluğu ölçüye dahildir) */
export function etiketSigar(etiketGenisligi: number, dilimGenisligi: number): boolean {
  return etiketGenisligi > 0 && etiketGenisligi <= dilimGenisligi;
}

const IPUCU_GENISLIGI = "14rem";

export function DagilimCubugu({ kovalar, ayaklar }: { kovalar: readonly Kova[]; ayaklar: readonly AyakAgirligi[] }) {
  const dilimler = dilimleriKur(kovalar, ayaklar);
  const [odakSirasi, setOdakSirasi] = useState(0);
  const [uzerinde, setUzerinde] = useState<number | null>(null);
  const [odakta, setOdakta] = useState<number | null>(null);
  const [gizli, setGizli] = useState<ReadonlySet<number>>(() => new Set());
  const [ipucuSolu, setIpucuSolu] = useState(0);
  const dilimOgeleri = useRef<(HTMLDivElement | null)[]>([]);
  const etiketSatiri = useRef<HTMLDivElement>(null);
  // Odaklı dilim veri yenilenirken kaybolursa blur gelmez: dilim sayısı dışındaki sıra etkin sayılmaz
  const etkinHam = uzerinde ?? odakta;
  const etkin = etkinHam != null && etkinHam < dilimler.length ? etkinHam : null;
  const imza = dilimler.map((d) => `${d.anahtar}:${d.pay}`).join("|");

  // Etiket sığma ölçüsü: ilk çizimden önce ve genişlik değiştikçe (yalnızca yerleşim, hesap değil)
  useLayoutEffect(() => {
    const satir = etiketSatiri.current;
    if (!satir) return;
    const olc = () => {
      const yeni = new Set<number>();
      satir.querySelectorAll<HTMLElement>("[data-etiket-hucre]").forEach((hucre, sira) => {
        const etiket = hucre.firstElementChild;
        if (!(etiket instanceof HTMLElement) || !etiketSigar(etiket.offsetWidth, hucre.clientWidth)) yeni.add(sira);
      });
      setGizli((eski) => (eski.size === yeni.size && [...yeni].every((s) => eski.has(s)) ? eski : yeni));
    };
    olc();
    // Inter geç yüklenirse (font-display: swap) etiket genişliği değişir; satırın boyutu değişmez
    let etkinMi = true;
    void document.fonts?.ready.then(() => { if (etkinMi) olc(); });
    const gozlemci = new ResizeObserver(olc);
    gozlemci.observe(satir);
    return () => {
      etkinMi = false;
      gozlemci.disconnect();
    };
  }, [imza]);

  // İpucu etkin dilimin başına hizalanır (sağ kenarda kart içinde kalır)
  useLayoutEffect(() => {
    if (etkin != null) setIpucuSolu(dilimOgeleri.current[etkin]?.offsetLeft ?? 0);
  }, [etkin]);

  if (kovalar.some((k) => k.toplam_icindeki_yuzde == null)) {
    return <p className="text-sm text-ikincil">Değeri bilinmeyen hesap olduğu için dağılım çizilmedi.</p>;
  }

  const odakla = (sira: number) => {
    const hedef = Math.max(0, Math.min(sira, dilimler.length - 1));
    dilimOgeleri.current[hedef]?.focus();
  };
  const tus = (olay: KeyboardEvent<HTMLDivElement>, sira: number) => {
    const hedefler: Record<string, number> = {
      ArrowRight: sira + 1, ArrowDown: sira + 1, ArrowLeft: sira - 1, ArrowUp: sira - 1, Home: 0,
      End: dilimler.length - 1,
    };
    const hedef = hedefler[olay.key];
    if (hedef === undefined) return;
    olay.preventDefault();
    odakla(hedef);
  };
  const etkinDilim = etkin != null ? dilimler[etkin] : undefined;
  // Veri yenilenip dilim azalırsa Tab durağı kaybolmasın
  const tabDuragi = Math.min(odakSirasi, dilimler.length - 1);
  const ozet = dilimler.map((d) => `${d.ad} ${yuzde(d.pay)}`).join(", ");

  return (
    <div>
      {/* İpucu çubuğun altında, etkin dilimin etiketinin üzerinde (etiket aynı bilgiyi taşır); kartın dışına taşmaz */}
      <div className="relative">
        <div role="group" aria-label={`Dağılım: ${ozet}. Ok tuşlarıyla dilimler arasında gezinilir.`}
             data-testid="dagilim-cubugu" className="flex h-2.5 w-full gap-[2px]">
          {dilimler.map((d, sira) => (
            <div key={d.anahtar} ref={(oge) => { dilimOgeleri.current[sira] = oge; }}
                 role="img" aria-label={`${d.ad}${d.grup ? ` (${d.grup})` : ""}: ${tl(d.tutar)}, toplam içinde ${yuzde(d.pay)}`}
                 tabIndex={sira === tabDuragi ? 0 : -1} data-testid={`dilim-${d.anahtar}`}
                 className={`min-w-[2px] basis-0 ${d.renk} transition-opacity duration-150 first:rounded-l-[3px]
                             last:rounded-r-[3px] focus-visible:relative focus-visible:z-10
                             ${etkin != null && etkin !== sira ? "opacity-35" : ""}`}
                 style={{ flexGrow: Number(d.pay) }}
                 onMouseEnter={() => setUzerinde(sira)} onMouseLeave={() => setUzerinde(null)}
                 onFocus={() => { setOdakSirasi(sira); setOdakta(sira); }} onBlur={() => setOdakta(null)}
                 onKeyDown={(olay) => tus(olay, sira)} />
          ))}
        </div>
        {etkinDilim ? (
          <div aria-hidden="true" data-testid="dagilim-ipucu"
               className="pointer-events-none absolute top-full z-10 mt-2 rounded-md border border-ayrac bg-yuzey px-3
                          py-2.5 text-xs"
               style={{ width: IPUCU_GENISLIGI, left: `clamp(0px, ${ipucuSolu}px, calc(100% - ${IPUCU_GENISLIGI}))` }}>
            <p className="flex items-center gap-2 text-sm text-metin">
              <span aria-hidden="true" className={`size-2 shrink-0 rounded-[1px] ${etkinDilim.renk}`} />
              {etkinDilim.ad}
            </p>
            {etkinDilim.grup ? <p className="mt-0.5 pl-4 text-ikincil">{etkinDilim.grup}</p> : null}
            <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1">
              <dt className="text-ikincil">Tutar</dt>
              <dd className="text-right text-metin">{tl(etkinDilim.tutar)}</dd>
              <dt className="text-ikincil">Toplam içinde</dt>
              <dd className="text-right text-metin">{yuzde(etkinDilim.pay)}</dd>
            </dl>
          </div>
        ) : null}
      </div>
      {/* Doğrudan etiketler: dilimlerle aynı esneme ve boşluk, böylece her etiket kendi diliminin başında */}
      <div ref={etiketSatiri} aria-hidden="true" data-testid="dagilim-etiketleri" className="mt-2 hidden gap-[2px] sm:flex">
        {dilimler.map((d, sira) => (
          <div key={d.anahtar} data-etiket-hucre="" className="min-w-[2px] basis-0 overflow-hidden"
               style={{ flexGrow: Number(d.pay) }}>
            <span data-testid={`etiket-${d.anahtar}`} data-gizli={gizli.has(sira) ? "evet" : "hayir"}
                  className={`inline-block border-l border-ayrac pt-1 pr-3 pl-2 whitespace-nowrap
                              ${gizli.has(sira) ? "invisible" : ""}`}>
              <span className="block text-sm leading-5 font-semibold text-metin">{yuzde(d.pay)}</span>
              <span className="block text-xs leading-5 text-ikincil">{d.ad}</span>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
