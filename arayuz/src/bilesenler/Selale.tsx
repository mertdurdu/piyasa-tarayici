/**
 * Ölçekli şelale (tasarım turu 4): dönem başı değer → yeni eklenen para → (açılış bakiyesi) → fiyat değişimi →
 * bugün. Her adım iki satır: etiket ve tutar, altında sütun genişliğinde ölçekli çubuk. Konum ve genişlik API'nin
 * yüzdeleri (ölçek API'de); burada hesap yok. Başlangıç ve bitiş nötr açık, yeni para nötr orta, fiyat değişimi
 * nötr koyu ton; eksi adım taralı geri adım. Kırmızı/yeşil ve lejant kutusu yok: her satır doğrudan etiketli.
 *
 * Durak B: gerçek şelale okunsun diye her adım bir öncekine ince kesik çizgiyle bağlanır (API'nin önceki ara toplam
 * konumu); ara adımlar en az 4 px görünür ve yanında toplam değişimdeki payı (API, yalnızca bütün adımlar aynı
 * yöndeyse) yazar. Eksen kesilmez: uçlar ve adımlar aynı ölçekte.
 */
import type { SelaleAdimi } from "../api/istemci";
import { isaretliTl, tl, yuzde } from "../bicim";
import { useCubukGirisi } from "./hareket";

const DOLGU: Record<SelaleAdimi["tur"], string> = {
  baslangic: "bg-selale-uc",
  bitis: "bg-selale-uc",
  yeni_para: "bg-selale-para",
  acilis: "bg-selale-para",
  fiyat: "bg-selale-fiyat",
};

export function Selale({ adimlar }: { adimlar: readonly SelaleAdimi[] }) {
  const giris = useCubukGirisi("selale");
  return (
    <ol aria-label="Değişimin kaynağı" data-testid="selale" className="space-y-3">
      {adimlar.map((a, i) => {
        const uc = a.isaret === "yok";
        const dolgu = a.isaret === "eksi" ? "tarali-eksi" : DOLGU[a.tur];
        return (
          <li key={a.tur} data-testid={`selale-${a.tur}`} data-isaret={a.isaret}>
            <p className="flex items-baseline justify-between gap-4">
              <span className="min-w-0 text-etiket text-ikincil">{a.etiket}</span>
              <span className={`relative z-10 shrink-0 bg-zemin pl-2 text-govde ${uc ? "font-semibold text-metin" : "text-ikincil"}`}>
                {uc ? tl(a.deger_tl) : isaretliTl(a.deger_tl)}
                {a.degisim_payi_yuzde != null ? (
                  <span className="ml-2 text-etiket text-soluk" data-testid={`selale-pay-${a.tur}`}>
                    toplam değişimde {yuzde(a.degisim_payi_yuzde)}
                  </span>
                ) : null}
              </span>
            </p>
            <span aria-hidden="true" className="relative mt-1 block h-2">
              {a.onceki_uc_yuzde != null ? (
                // Bağlantı: önceki ara toplamın ucundan bu satırın çubuğuna inen ince kesik çizgi (etiket satırını aşar)
                <span data-testid={`selale-bag-${a.tur}`}
                      className="absolute bottom-full h-9 border-l border-dashed border-soluk"
                      style={{ left: `calc(${a.onceki_uc_yuzde}% - 0.5px)` }} />
              ) : null}
              <span data-testid={`selale-cubuk-${a.tur}`}
                    className={`absolute inset-y-0 rounded-[2px] gecis-yavas ${uc ? "min-w-[2px]" : "min-w-1"} ${dolgu}`}
                    style={{ left: `${a.bas_yuzde}%`, width: giris.hazir ? `${a.genislik_yuzde}%` : "0%",
                             transitionDelay: giris.gecikme(i) }} />
            </span>
          </li>
        );
      })}
    </ol>
  );
}
