/**
 * Küçük seçim grubu (dönem, nominal/reel). Seçili olan yalnızca alt çizgiyle (vurgu rengi) ve metin rengiyle
 * ayrılır; dolgu yok.
 */
interface Secenek<T extends string> {
  deger: T;
  ad: string;
}

interface SecimGrubuOzellikleri<T extends string> {
  etiket: string;
  secenekler: readonly Secenek<T>[];
  secili: T;
  degistir: (deger: T) => void;
}

export function SecimGrubu<T extends string>({ etiket, secenekler, secili, degistir }: SecimGrubuOzellikleri<T>) {
  return (
    <div role="group" aria-label={etiket} className="flex items-center gap-4">
      <span className="text-xs text-ikincil">{etiket}</span>
      <div className="flex gap-3">
        {secenekler.map((s) => (
          <button key={s.deger} type="button" aria-pressed={s.deger === secili}
                  onClick={() => { if (s.deger !== secili) degistir(s.deger); }}
                  className="border-b-2 border-transparent pb-1 text-sm text-ikincil transition-colors duration-150
                             hover:text-metin aria-pressed:border-vurgu aria-pressed:text-metin">
            {s.ad}
          </button>
        ))}
      </div>
    </div>
  );
}
