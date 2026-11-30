/**
 * Kabuk (tasarım turu 4): sol menü yok. 56 px üst çubuk: solda "Piyasa Tarayıcı" ve sayfa sekmeleri (Genel Bakış |
 * Varlıklar; hap segment, seçili öğenin arkasında nötr yüzey dolgusu kayar; Radix sekmeler), sağda Nominal | Reel
 * (bir boy küçük; reel seçiliyken yanında API'nin "Ekim 2026 TL'siyle" notu). ≥640 px'te çubuk yapışkan;
 * sayfa kayınca zemin rengi ve alt ince çizgi belirir (IntersectionObserver). Dar ekranda iki satır (ad + ölçü /
 * tam genişlik sekme hapı), yapışkan değil.
 *
 * Sekme ve ölçü URL hash'inde (#/varliklar?olcu=reel): yenileme ve geri tuşu aynı görünümü verir; localStorage
 * yok. Sekme geçişi View Transitions ile (varsa). Durum satırı sayfa sonunda tek satır soluk altbilgi.
 */
import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { hataMetni, saglikGetir } from "./api/istemci";
import { ay } from "./bicim";
import { gecisle } from "./bilesenler/hareket";
import { UyariIkonu } from "./bilesenler/Ikonlar";
import { type Olcu, OlcuSecici, useKayanGosterge } from "./bilesenler/Segmentler";
import { GenelBakis } from "./sayfalar/GenelBakis";
import { Varliklar } from "./sayfalar/Varliklar";

export type Sayfa = "genel" | "varliklar";
const SAYFALAR: readonly { deger: Sayfa; ad: string }[] = [
  { deger: "genel", ad: "Genel Bakış" },
  { deger: "varliklar", ad: "Varlıklar" },
];

export interface Gorunum {
  sayfa: Sayfa;
  olcu: Olcu;
}

/** "#/varliklar?olcu=reel" -> { sayfa: "varliklar", olcu: "reel" }; tanınmayan parça varsayılana düşer. */
export function hashOku(hash: string): Gorunum {
  const eslesme = /^#\/([^?]*)(?:\?(.*))?$/.exec(hash);
  const yol = eslesme?.[1] ?? "";
  const parametreler = new URLSearchParams(eslesme?.[2] ?? "");
  return { sayfa: yol === "varliklar" ? "varliklar" : "genel", olcu: parametreler.get("olcu") === "reel" ? "reel" : "nominal" };
}

/** { sayfa: "varliklar", olcu: "reel" } -> "#/varliklar?olcu=reel"; Genel Bakış nominal -> "#/". */
export function hashYaz(g: Gorunum): string {
  return `#/${g.sayfa === "varliklar" ? "varliklar" : ""}${g.olcu === "reel" ? "?olcu=reel" : ""}`;
}

function useGorunum(): [Gorunum, (yeni: Gorunum) => void] {
  const [gorunum, setGorunum] = useState<Gorunum>(() => hashOku(window.location.hash));
  const gecerli = useRef(gorunum);
  useEffect(() => {
    // Geri/ileri tuşu ve elle yazılan adres: hash'ten oku (sayfa değiştiyse geçişle)
    const dinle = () => {
      const yeni = hashOku(window.location.hash);
      const eski = gecerli.current;
      if (yeni.sayfa === eski.sayfa && yeni.olcu === eski.olcu) return;
      // Geri tuşu hem popstate hem hashchange gönderir: ikincisi aynı görünümü yeniden başlatmasın
      gecerli.current = yeni;
      if (yeni.sayfa !== eski.sayfa) gecisle(() => setGorunum(yeni));
      else setGorunum(yeni);
    };
    window.addEventListener("hashchange", dinle);
    window.addEventListener("popstate", dinle);
    return () => {
      window.removeEventListener("hashchange", dinle);
      window.removeEventListener("popstate", dinle);
    };
  }, []);
  const degistir = (yeni: Gorunum) => {
    const eski = gecerli.current;
    if (yeni.sayfa === eski.sayfa && yeni.olcu === eski.olcu) return;
    // pushState hashchange üretmez: durum burada güncellenir; geri tuşu popstate ile önceki görünüme döner
    window.history.pushState(null, "", hashYaz(yeni));
    gecerli.current = yeni;
    if (yeni.sayfa !== eski.sayfa) gecisle(() => setGorunum(yeni));
    else setGorunum(yeni);
  };
  return [gorunum, degistir];
}

function DurumSatiri() {
  const sorgu = useQuery({ queryKey: ["saglik"], queryFn: saglikGetir });
  let parcalar: string[];
  let hata = false;
  if (sorgu.isPending) {
    parcalar = ["API'ye bağlanılıyor…"];
  } else if (sorgu.isError) {
    parcalar = [hataMetni(sorgu.error)];
    hata = true;
  } else if (sorgu.data.veritabani !== "hazir") {
    parcalar = [sorgu.data.hata ?? "Veritabanı kullanılamıyor."];
    hata = true;
  } else {
    parcalar = [
      "Veritabanı hazır",
      sorgu.data.salt_okuma ? "salt okuma" : "salt okuma doğrulanamadı",
      `şema ${sorgu.data.sema_surumu ?? "?"}`,
      sorgu.data.tufe_son_ay ? `TÜFE son ay: ${ay(sorgu.data.tufe_son_ay)}` : "TÜFE verisi yok",
    ];
    if (sorgu.data.demo) parcalar.push("DEMO, uydurma veri");
    hata = !sorgu.data.salt_okuma;
  }
  return (
    <footer className="mx-auto w-full max-w-[1440px] px-5 pt-16 pb-8 sm:px-12">
      <p data-testid="durum-satiri" role="status"
         className={`flex flex-wrap items-center gap-x-2 border-t border-ayrac pt-4 text-etiket
                     ${hata ? "text-hata" : "text-soluk"}`}>
        {hata ? <UyariIkonu /> : null}
        {parcalar.join(" · ")}
      </p>
    </footer>
  );
}

function HapSekmeler({ sayfa }: { sayfa: Sayfa }) {
  const kap = useRef<HTMLDivElement>(null);
  const gosterge = useKayanGosterge(kap, SAYFALAR.findIndex((s) => s.deger === sayfa));
  return (
    <Tabs.List ref={kap} aria-label="Sayfalar" data-testid="sayfa-sekmeleri"
               className="relative order-3 flex w-full rounded-full border border-ayrac p-0.5 sm:order-none sm:w-auto">
      <span aria-hidden="true" className="absolute inset-y-0.5 left-0 rounded-full bg-yuzey gecis-orta" style={gosterge} />
      {SAYFALAR.map((s) => (
        <Tabs.Trigger key={s.deger} value={s.deger} data-segment=""
                      className="relative min-h-10 flex-1 rounded-full px-4 text-govde text-ikincil gecis-hizli
                                 hover:text-metin data-[state=active]:text-metin sm:min-h-8 sm:flex-none">
          {s.ad}
        </Tabs.Trigger>
      ))}
    </Tabs.List>
  );
}

/** Reel seçiliyken API'nin notu ("Ekim 2026 TL'siyle"); yalnızca Genel Bakış'ta (Varlıklar tutarları nominaldir). */
function ReelNotu({ olcu, sayfa }: { olcu: Olcu; sayfa: Sayfa }) {
  const sorgu = useQuery({ queryKey: ["saglik"], queryFn: saglikGetir });
  const not = sorgu.data?.reel_olcu_notu;
  if (!not) return null;
  const gorunur = olcu === "reel" && sayfa === "genel";
  return (
    <span data-testid="reel-olcu-notu" aria-hidden={!gorunur}
          className={`hidden text-etiket text-ikincil transition-opacity duration-150 sm:inline
                      ${gorunur ? "opacity-100" : "opacity-0"}`}>
      {not}
    </span>
  );
}

function DarReelNotu({ olcu, sayfa }: { olcu: Olcu; sayfa: Sayfa }) {
  const sorgu = useQuery({ queryKey: ["saglik"], queryFn: saglikGetir });
  const not = sorgu.data?.reel_olcu_notu;
  if (!not || olcu !== "reel" || sayfa !== "genel") return null;
  return <p className="order-4 w-full text-etiket text-ikincil soluklas sm:hidden">{not}</p>;
}

export function Uygulama() {
  const [gorunum, degistir] = useGorunum();
  const nobetci = useRef<HTMLDivElement>(null);
  const [kaydirildi, setKaydirildi] = useState(false);
  // Sayfa kayınca çubuğun zemini ve alt çizgisi belirir
  useEffect(() => {
    const oge = nobetci.current;
    if (!oge || typeof IntersectionObserver !== "function") return;
    const gozlemci = new IntersectionObserver(([kayit]) => setKaydirildi(kayit ? !kayit.isIntersecting : false));
    gozlemci.observe(oge);
    return () => gozlemci.disconnect();
  }, []);
  return (
    <Tabs.Root value={gorunum.sayfa} onValueChange={(v) => degistir({ ...gorunum, sayfa: v as Sayfa })}
               activationMode="manual" className="flex min-h-screen flex-col">
      <div ref={nobetci} aria-hidden="true" className="h-px" />
      <header data-testid="ust-cubuk" data-kaydirildi={kaydirildi ? "evet" : "hayir"}
              className={`top-0 z-20 border-b transition-[background-color,border-color] duration-150 sm:sticky
                          ${kaydirildi ? "border-ayrac bg-zemin" : "border-transparent bg-transparent"}`}>
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-6 gap-y-3 px-5 py-3 sm:h-14
                        sm:flex-nowrap sm:px-12 sm:py-0">
          <p className="text-govde font-semibold whitespace-nowrap">Piyasa Tarayıcı</p>
          <HapSekmeler sayfa={gorunum.sayfa} />
          <div className="ml-auto flex items-center gap-3">
            <ReelNotu olcu={gorunum.olcu} sayfa={gorunum.sayfa} />
            <OlcuSecici olcu={gorunum.olcu} degistir={(o) => degistir({ ...gorunum, olcu: o })} />
          </div>
          <DarReelNotu olcu={gorunum.olcu} sayfa={gorunum.sayfa} />
        </div>
      </header>
      {/* İçerik en fazla 1440 px, ortalı; sekme geçişi yalnızca bu alanda (view-transition-name) */}
      <main className="gecis-icerik mx-auto w-full max-w-[1440px] flex-1 px-5 sm:px-12">
        {gorunum.sayfa === "genel" ? <h1 className="sr-only">Genel Bakış</h1> : null}
        <Tabs.Content value="genel" tabIndex={-1}><GenelBakis olcu={gorunum.olcu} /></Tabs.Content>
        <Tabs.Content value="varliklar" tabIndex={-1}><Varliklar /></Tabs.Content>
      </main>
      <DurumSatiri />
    </Tabs.Root>
  );
}
