/**
 * Zaman şeridi (kısa geçmiş, aylık grafik yokken): tek yatay çizgi üzerinde açılış, bugün, ilk ay sonu (aylık
 * grafiğin ilk noktası), yakın vadeler ve sonraki dengeleme günü. Tarihler, etiketler ve konumlar API'den (konum:
 * açılış 0, dengeleme 100); uydurma metrik yok. Geniş ekranda etiketler sırayla çizginin altına ve üstüne yazılır;
 * uçtaki etiketler kenara hizalı. Dar ekranda (< 640 px) etiketler sığmaz: çizgide yalnızca noktalar, etiketler
 * altında sıralı liste. Ekran okuyucu her genişlikte yalnızca listeyi okur (çizim aria-hidden; genişte liste
 * sr-only), boş maddeli liste okunmaz.
 */
import type { ZamanIsareti } from "../api/istemci";

function Nokta({ bugun }: { bugun: boolean }) {
  return (
    <span aria-hidden="true"
          className={`absolute top-1/2 left-0 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border
                      ${bugun ? "border-metin bg-zemin" : "border-ikincil bg-ikincil"}`} />
  );
}

export function ZamanSeridi({ isaretler }: { isaretler: readonly ZamanIsareti[] }) {
  const son = isaretler.length - 1;
  return (
    <div data-testid="zaman-seridi">
      <ol aria-hidden="true" data-testid="zaman-cizgisi" className="relative mx-1 h-8 sm:h-28">
        <span aria-hidden="true" className="absolute top-1/2 right-0 left-0 h-px bg-ayrac" />
        {isaretler.map((i, sira) => {
          const ust = sira % 2 === 1;
          const bugun = i.turler.includes("bugun");
          const hiza = sira === 0 ? "left-0" : sira === son ? "right-0 text-right" : "-translate-x-1/2 text-center";
          return (
            <li key={i.tarih} data-testid={`zaman-${i.turler.join("-")}`} className="absolute inset-y-0"
                style={{ left: `${i.konum_yuzde}%` }}>
              <Nokta bugun={bugun} />
              <span className={`absolute hidden w-max max-w-[20rem] text-etiket sm:block
                                ${ust ? "bottom-[calc(50%+0.75rem)]" : "top-[calc(50%+0.75rem)]"}
                                ${sira === 0 ? "left-0" : sira === son ? "right-0" : ""}
                                ${bugun ? "text-metin" : "text-ikincil"} ${hiza}`}>
                {i.etiket}
              </span>
            </li>
          );
        })}
      </ol>
      {/* Dar ekran: etiketler sırayla, çizginin altında; genişte yalnızca ekran okuyucu için */}
      <ul aria-label="Zaman şeridi" className="mt-2 space-y-1 text-etiket sm:sr-only" data-testid="zaman-listesi">
        {isaretler.map((i) => (
          <li key={i.tarih} className={i.turler.includes("bugun") ? "text-metin" : "text-ikincil"}>{i.etiket}</li>
        ))}
      </ul>
    </div>
  );
}
