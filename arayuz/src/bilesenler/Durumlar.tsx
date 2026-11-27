/**
 * Yükleniyor, hata ve boş durumları. Spinner ve nabız animasyonu yok: iskelet sabit çizgilerdir.
 * Her durum sade Türkçe tek cümle.
 */
import { UyariIkonu } from "./Ikonlar";
import { KART } from "./stil";

export const BOS_VERITABANI =
  "Veritabanında henüz işlem yok; açılış bakiyelerini komut satırından girin (python islem_ekle.py).";

export function Iskelet({ satir = 3, className = "" }: { satir?: number; className?: string }) {
  return (
    <div aria-hidden="true" className={`space-y-3 ${className}`} data-testid="iskelet">
      {Array.from({ length: satir }, (_, i) => (
        <div key={i} className={`h-3 rounded-sm bg-yuzey ${i === 0 ? "w-1/3" : i % 2 ? "w-full" : "w-2/3"}`} />
      ))}
    </div>
  );
}

export function YukleniyorKarti({ etiket }: { etiket: string }) {
  return (
    <section className={KART} aria-busy="true" aria-label={etiket}>
      <Iskelet />
    </section>
  );
}

export function DurumMesaji({ metin, hata = false }: { metin: string; hata?: boolean }) {
  return (
    <p role={hata ? "alert" : "status"}
       className={`flex items-start gap-2 text-sm ${hata ? "text-hata" : "text-ikincil"}`}>
      {hata ? <UyariIkonu className="mt-0.5" /> : null}
      <span>{metin}</span>
    </p>
  );
}

export function DurumKarti({ metin, hata = false }: { metin: string; hata?: boolean }) {
  return (
    <section className={KART}>
      <DurumMesaji metin={metin} hata={hata} />
    </section>
  );
}
