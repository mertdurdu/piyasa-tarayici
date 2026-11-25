/**
 * Boş kabuk (Parça 1): sol menü, üstte Genel Bakış / Varlıklar sekmeleri, içerik yer tutucu ve API durum
 * satırı. Ekran tasarımı Parça 2a'da yapılır.
 */
import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";

import { ApiHatasi, saglikGetir } from "./api/istemci";
import { ay } from "./bicim";

const SONRAKI_BOLUMLER = ["Performans", "Dengeleme", "Analiz", "İşlemler"] as const;

function DurumSatiri() {
  const sorgu = useQuery({ queryKey: ["saglik"], queryFn: saglikGetir });
  let metin: string;
  let hata = false;
  if (sorgu.isPending) {
    metin = "API'ye bağlanılıyor…";
  } else if (sorgu.isError) {
    // API yanıt verdiyse kendi mesajı; hiç yanıt yoksa sunucu kapalıdır
    metin = sorgu.error instanceof ApiHatasi
      ? sorgu.error.message
      : "API'ye ulaşılamadı. Dashboard'u 'python baslat.py' ile başlatın.";
    hata = true;
  } else if (sorgu.data.veritabani !== "hazir") {
    metin = sorgu.data.hata ?? "Veritabanı kullanılamıyor.";
    hata = true;
  } else {
    const parcalar = [
      "Veritabanı hazır",
      sorgu.data.salt_okuma ? "salt okuma" : "salt okuma doğrulanamadı",
      `şema ${sorgu.data.sema_surumu ?? "?"}`,
      sorgu.data.tufe_son_ay ? `TÜFE son ay: ${ay(sorgu.data.tufe_son_ay)}` : "TÜFE verisi yok",
    ];
    if (sorgu.data.demo) parcalar.push("DEMO, uydurma veri");
    metin = parcalar.join(" · ");
    hata = !sorgu.data.salt_okuma;
  }
  return (
    <p data-testid="durum-satiri" role="status"
       className={`text-xs ${hata ? "text-hata" : "text-ikincil"}`}>
      {hata ? "⚠ " : ""}{metin}
    </p>
  );
}

function YerTutucu({ baslik }: { baslik: string }) {
  return (
    <section className="rounded-md border border-ayrac bg-kart p-6">
      <h2 className="text-sm font-medium text-ikincil">{baslik}</h2>
      <p className="mt-2 text-sm text-ikincil">Bu ekran bir sonraki adımda hazırlanacak.</p>
    </section>
  );
}

const sekmeSinifi =
  "border-b-2 border-transparent px-1 pb-2 text-sm text-ikincil transition-colors duration-150 " +
  "hover:text-metin data-[state=active]:border-vurgu data-[state=active]:text-metin";

export function Uygulama() {
  return (
    <div className="flex min-h-screen">
      <nav aria-label="Ana menü" className="w-56 shrink-0 border-r border-ayrac bg-kart px-4 py-6">
        <p className="text-sm font-semibold tracking-wide">Piyasa Tarayıcı</p>
        <ul className="mt-6 space-y-1 text-sm">
          <li>
            <span aria-current="page" className="block rounded px-2 py-1.5 text-metin bg-yuzey">Portföy</span>
          </li>
          {SONRAKI_BOLUMLER.map((ad) => (
            <li key={ad}>
              <span aria-disabled="true" className="block px-2 py-1.5 text-ikincil">
                {ad} <span className="text-xs">(sonra)</span>
              </span>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <Tabs.Root defaultValue="genel" className="flex flex-1 flex-col">
          <header className="border-b border-ayrac px-8 pt-6">
            <Tabs.List aria-label="Portföy görünümleri" className="flex gap-6">
              <Tabs.Trigger value="genel" className={sekmeSinifi}>Genel Bakış</Tabs.Trigger>
              <Tabs.Trigger value="varliklar" className={sekmeSinifi}>Varlıklar</Tabs.Trigger>
            </Tabs.List>
          </header>
          <main className="flex-1 px-8 py-6">
            <Tabs.Content value="genel"><YerTutucu baslik="Genel Bakış" /></Tabs.Content>
            <Tabs.Content value="varliklar"><YerTutucu baslik="Varlıklar" /></Tabs.Content>
          </main>
        </Tabs.Root>
        <footer className="border-t border-ayrac px-8 py-3">
          <DurumSatiri />
        </footer>
      </div>
    </div>
  );
}
