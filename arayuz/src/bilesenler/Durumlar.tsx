/**
 * Yükleniyor, hata ve boş durumları: sakin tek cümle. Spinner, nabız ve shimmer yok; ikon yalnızca hata ve
 * uyarıda. İçerik gelince 120 ms soluklaşır (index.css .soluklas).
 */
import { UyariIkonu } from "./Ikonlar";

export const BOS_VERITABANI =
  "Veritabanında henüz işlem yok; açılış bakiyelerini komut satırından girin (python islem_ekle.py).";

export function YukleniyorMesaji({ metin }: { metin: string }) {
  return (
    <p role="status" aria-busy="true" className="py-10 text-govde text-ikincil" data-testid="yukleniyor">{metin}</p>
  );
}

export function DurumMesaji({ metin, hata = false }: { metin: string; hata?: boolean }) {
  return (
    <p role={hata ? "alert" : "status"}
       className={`flex items-start gap-2 text-govde ${hata ? "text-hata" : "text-ikincil"}`}>
      {hata ? <UyariIkonu className="mt-0.5" /> : null}
      <span>{metin}</span>
    </p>
  );
}
