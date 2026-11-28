/**
 * Kabuk (tasarım turu 2): sol menü gezinmedir. Üstte uygulama adı, "Genel Bakış" ve "Varlıklar" (seçili öğe
 * amber sol çizgiyle; Radix dikey sekmeler), altında küçük toplam, en altta durum satırı (veritabanı, salt
 * okuma, demo). Kova rakamları menüde yok (Dağılım bölümünde). Dar ekranda (< 1024 px) menü üst çubuk ve
 * açılır çekmecedir. Henüz yapılmamış bölümler menüde yok.
 */
import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { genelBakisGetir, hataMetni, saglikGetir } from "./api/istemci";
import { ay, tarih, tl } from "./bicim";
import { OkIkonu, UyariIkonu } from "./bilesenler/Ikonlar";
import { GenelBakis } from "./sayfalar/GenelBakis";
import { Varliklar } from "./sayfalar/Varliklar";

type Sayfa = "genel" | "varliklar";
const SAYFA_ADLARI: Record<Sayfa, string> = { genel: "Genel Bakış", varliklar: "Varlıklar" };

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
    <div data-testid="durum-satiri" role="status" className={`text-xs ${hata ? "text-hata" : "text-ikincil"}`}>
      {hata ? <UyariIkonu className="mb-1" /> : null}
      <ul className="space-y-0.5">
        {parcalar.map((p) => <li key={p}>{p}</li>)}
      </ul>
    </div>
  );
}

function useGenelBakis() {
  return useQuery({ queryKey: ["genel-bakis", "ay"], queryFn: () => genelBakisGetir("ay") });
}

function MenuToplami() {
  const sorgu = useGenelBakis();
  if (!sorgu.data || sorgu.data.bos) return null;
  return (
    <div className="px-3" data-testid="menu-toplam">
      <p className="text-xs text-ikincil">Toplam</p>
      <p className="mt-0.5 text-sm font-semibold">{tl(sorgu.data.toplam.deger_tl)}</p>
      <p className="mt-0.5 text-xs text-ikincil">{tarih(sorgu.data.tarih)} fiyatlarıyla</p>
    </div>
  );
}

function DemoIsareti() {
  const sorgu = useQuery({ queryKey: ["saglik"], queryFn: saglikGetir });
  return sorgu.data?.demo ? <span className="text-xs text-ikincil">demo</span> : null;
}

const menuOgesi =
  "block w-full border-l-2 border-transparent px-3 py-2 text-left text-sm text-ikincil transition-colors " +
  "duration-150 hover:text-metin data-[state=active]:border-vurgu data-[state=active]:text-metin";

export function Uygulama() {
  const [sayfa, setSayfa] = useState<Sayfa>("genel");
  const [menuAcik, setMenuAcik] = useState(false);
  const menuDugmesi = useRef<HTMLButtonElement>(null);
  // Çekmece Esc ile kapanır, odak menü düğmesine döner
  useEffect(() => {
    if (!menuAcik) return;
    const tus = (olay: KeyboardEvent) => {
      if (olay.key === "Escape") {
        setMenuAcik(false);
        menuDugmesi.current?.focus();
      }
    };
    document.addEventListener("keydown", tus);
    return () => document.removeEventListener("keydown", tus);
  }, [menuAcik]);
  return (
    <Tabs.Root value={sayfa} onValueChange={(v) => {
      setSayfa(v as Sayfa);
      // Dar ekranda seçim çekmeceyi kapatır; odak gizlenen sekmede kalmasın, menü düğmesine döner
      // (geniş ekranda düğme görünmez, focus() etkisizdir ve odak sekmede kalır)
      if (menuAcik) {
        setMenuAcik(false);
        // Fareyle seçimde tarayıcının mousedown odaklaması bitsin diye bir sonraki görevde
        window.setTimeout(() => menuDugmesi.current?.focus(), 0);
      }
    }}
               orientation="vertical" className="flex min-h-screen flex-col lg:flex-row">
      {/* Dar ekran: üst çubuk; menü düğmesi çekmeceyi açar */}
      <header className="flex items-center justify-between gap-4 border-b border-ayrac bg-kart px-4 py-3 lg:hidden">
        <p className="flex items-baseline gap-2 text-sm font-semibold">Piyasa Tarayıcı <DemoIsareti /></p>
        <button ref={menuDugmesi} type="button" aria-expanded={menuAcik} aria-controls="ana-menu"
                aria-label={`Menü (${SAYFA_ADLARI[sayfa]})`} onClick={() => setMenuAcik(!menuAcik)}
                className="flex items-center gap-1.5 text-sm text-ikincil transition-colors duration-150 hover:text-metin">
          {SAYFA_ADLARI[sayfa]}
          <OkIkonu asagi className={`transition-transform duration-150 ${menuAcik ? "rotate-180" : ""}`} />
        </button>
      </header>

      {/* Geniş ekranda menü sabit ve tam yükseklik (kaydırırken yerinde kalır, zemini sayfa kısa olsa da kesilmez) */}
      <nav id="ana-menu" aria-label="Ana menü"
           className={`${menuAcik ? "block" : "hidden"} shrink-0 border-b border-ayrac bg-kart lg:fixed lg:inset-y-0
                       lg:left-0 lg:block lg:w-60 lg:overflow-y-auto lg:border-r lg:border-b-0`}>
        <div className="flex flex-col gap-8 px-3 py-4 lg:min-h-full lg:py-6">
          <p className="hidden px-3 text-sm font-semibold lg:block">Piyasa Tarayıcı</p>
          <Tabs.List aria-label="Bölümler" className="flex flex-col gap-1">
            <Tabs.Trigger value="genel" className={menuOgesi}>Genel Bakış</Tabs.Trigger>
            <Tabs.Trigger value="varliklar" className={menuOgesi}>Varlıklar</Tabs.Trigger>
          </Tabs.List>
          <MenuToplami />
          <div className="mt-auto px-3"><DurumSatiri /></div>
        </div>
      </nav>

      <div className="flex min-w-0 flex-1 flex-col lg:pl-60">
        {/* İçerik en fazla 1600 px, menünün sağındaki alanda ortalı: geniş ekranda boşluk iki yana eşit dağılır,
            tablo sütunları sonsuza uzamaz. Varlıklar sayfa başlığını kendisi gösterir. */}
        <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-6 md:px-8 md:py-8">
          {sayfa === "genel" ? <h1 className="sr-only">{SAYFA_ADLARI.genel}</h1> : null}
          <Tabs.Content value="genel"><GenelBakis /></Tabs.Content>
          <Tabs.Content value="varliklar"><Varliklar /></Tabs.Content>
        </main>
      </div>
    </Tabs.Root>
  );
}
