/**
 * Varlıklar ekranı: kova → ayak → varlık → hesap ağacı (Radix Collapsible).
 * - Ayak düzeyi yalnızca strateji kovasında. Tek çocuklu düzeyler birleşir: ayakta tek varlık, varlıkta tek
 *   hesap varsa ayrı satır açılmaz; hesap kodu ve kurum alt satırda küçük yazılır.
 * - Ağırlık her satırda toplam varlık içindeki pay (API). Değer, ağırlık ve maliyet API'den; toplama yapılmaz.
 * - Sayı hassasiyeti varlık türüne göre (bicim.ts); tam değer title'da.
 * - İkonlar: varlık satırında tür ikonu (varlığın rengi), hesap satırında kurum simgesi (yerel logo ya da
 *   baş harfli rozet). Dar ekranda miktar, fiyat ve maliyet sütunları gizlenir.
 * - Bakiyesi sıfır hesap gösterilmez (tasarım turu 3). Kararı API verir (sifir_bakiye; gruplarda "bütün
 *   hesapları sıfır"); burada yalnızca o alana bakılır. Gizlemeden sonra tek çocuk kalırsa düzey birleşir.
 *   Gizlenen satırın değeri sıfır olduğu için hiçbir toplam değişmez.
 */
import * as Collapsible from "@radix-ui/react-collapsible";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import {
  type AyakGrubu,
  type HesapSatiri,
  hataMetni,
  type KovaGrubu,
  type Maliyet,
  type VadeBilgisi,
  type VarlikSatiri,
  varliklarGetir,
} from "../api/istemci";
import { miktar, tarih, tazelikEtiketi, tl, varlikFiyati, varlikMiktari, yuzde } from "../bicim";
import { BOS_VERITABANI, DurumKarti, Iskelet } from "../bilesenler/Durumlar";
import { KurumSimgesi, OkIkonu, useLogolar, VarlikSimgesi } from "../bilesenler/Ikonlar";
import { Rakam } from "../bilesenler/Rakam";
import { ayakZemini } from "../bilesenler/renkler";
import { BUYUK_RAKAM, ETIKET, KART, SAYFA_BASLIGI } from "../bilesenler/stil";

/** Ekranda gösterilen alt satırlar: bakiyesi sıfır olanlar (API alanı) çıkar. */
function gorunurler<T extends { sifir_bakiye: boolean }>(satirlar: readonly T[]): T[] {
  return satirlar.filter((s) => !s.sifir_bakiye);
}

// Geniş: ad | miktar | fiyat | değer | maliyet | pay. Dar: ad | değer | pay.
const SUTUNLAR =
  "grid grid-cols-[minmax(0,1fr)_auto_4rem] gap-x-3 md:gap-x-4 " +
  "md:grid-cols-[minmax(0,2.4fr)_minmax(0,1fr)_minmax(0,1.2fr)_minmax(0,1.1fr)_minmax(0,1.2fr)_4.5rem]";
const GENIS = "hidden md:block";
// Dar ekranda girinti küçük (ad sütunu okunur kalsın)
const GIRINTI = ["pl-0", "pl-3 md:pl-6", "pl-6 md:pl-12", "pl-9 md:pl-[4.5rem]"] as const;
type Seviye = 0 | 1 | 2 | 3;

interface SatirOzellikleri {
  seviye: Seviye;
  ad: ReactNode;
  simge?: ReactNode;
  alt?: ReactNode;
  miktarHucresi?: ReactNode;
  fiyatHucresi?: ReactNode;
  deger: string | null;
  degerNotu?: string | null;
  maliyetHucresi?: ReactNode;
  agirlik: string | null;
  acilir: boolean;
  grup: boolean;
  testId?: string;
}

function Satir(o: SatirOzellikleri) {
  const adIcerigi = (
    <span className="flex min-w-0 items-start gap-2">
      {o.acilir ? (
        <OkIkonu className="mt-[3px] text-ikincil transition-transform duration-150 group-data-[state=open]:rotate-90" />
      ) : (
        <span className="w-3.5 shrink-0" aria-hidden="true" />
      )}
      {o.simge ? <span className="mt-px">{o.simge}</span> : null}
      <span className="min-w-0">
        <span className={`block ${o.grup ? "font-semibold" : ""}`}>{o.ad}</span>
        {o.alt ? <span className="block text-xs text-ikincil">{o.alt}</span> : null}
      </span>
    </span>
  );
  return (
    <div role="row" data-testid={o.testId}
         className={`${SUTUNLAR} items-start border-t border-ayrac py-3 text-sm transition-colors duration-150 hover:bg-yuzey/60`}>
      <div role="cell" className={`min-w-0 ${GIRINTI[o.seviye]}`}>
        {o.acilir ? (
          <Collapsible.Trigger className="group w-full rounded-sm text-left">{adIcerigi}</Collapsible.Trigger>
        ) : adIcerigi}
      </div>
      <div role="cell" className={`${GENIS} text-right`}>{o.miktarHucresi}</div>
      <div role="cell" className={`${GENIS} text-right`}>{o.fiyatHucresi}</div>
      <div role="cell" className="text-right">
        <span className={o.grup ? "font-semibold" : ""}>{tl(o.deger)}</span>
        {o.deger == null && o.degerNotu ? (
          <span className="block text-xs text-ikincil" data-testid="deger-notu">{o.degerNotu}</span>
        ) : null}
      </div>
      <div role="cell" className={`${GENIS} text-right`}>{o.maliyetHucresi}</div>
      <div role="cell" className="text-right text-ikincil">{yuzde(o.agirlik)}</div>
    </div>
  );
}

function MiktarHucresi({ metin, varlik }: { metin: string; varlik: VarlikSatiri }) {
  if (varlik.tur === "tl") return null;
  // Gösterim türüne göre yuvarlanır; tam değer title'da
  return <span title={`${miktar(metin)} ${varlik.birim}`}>{varlikMiktari(metin, varlik.tur)} {varlik.birim}</span>;
}

/**
 * Maliyet (FIFO). Kararı API verir (maliyet.durum): tamamı bilinmiyorsa yalnızca "bilinmiyor" (₺0,00 yazılmaz);
 * kısmen biliniyorsa bilinen tutar ve altında "Y birim için bilinmiyor".
 */
function MaliyetHucresi({ maliyet, varlik }: { maliyet: Maliyet | null; varlik: VarlikSatiri }) {
  if (maliyet == null || varlik.tur === "tl") return null;
  if (maliyet.durum === "bilinmiyor") {
    return (
      <span className="block text-ikincil" data-testid="maliyet-bilinmiyor"
            title={maliyet.bilinmeyen_miktar != null ? `${miktar(maliyet.bilinmeyen_miktar)} ${varlik.birim}` : undefined}>
        bilinmiyor
      </span>
    );
  }
  return (
    <>
      <span className="block">{tl(maliyet.bilinen_tl)}</span>
      {maliyet.durum === "kismen" && maliyet.bilinmeyen_miktar != null ? (
        <span className="block text-xs text-ikincil" title={`${miktar(maliyet.bilinmeyen_miktar)} ${varlik.birim}`}>
          {varlikMiktari(maliyet.bilinmeyen_miktar, varlik.tur)} {varlik.birim} için bilinmiyor
        </span>
      ) : null}
    </>
  );
}

function FiyatHucresi({ varlik }: { varlik: VarlikSatiri }) {
  if (varlik.fiyat == null) return null;
  return (
    <>
      <span className="block" title={`₺${varlik.fiyat.fiyat}`}>{varlikFiyati(varlik.fiyat.fiyat, varlik.tur)}</span>
      <span className="block text-xs text-ikincil" data-testid="fiyat-etiketi">{tazelikEtiketi(varlik.fiyat)}</span>
    </>
  );
}

/** Vade tarihi kısa: bir yıl içindeyse gün.ay ("21.12"), değilse tam tarih. */
export function vadeTarihi(vade: VadeBilgisi): string {
  const tam = tarih(vade.bitis);
  return vade.kalan_gun >= -31 && vade.kalan_gun < 365 ? tam.slice(0, 5) : tam;
}

/**
 * Açık vadeler (katılma hesabı): "vade 21.12" ve varsa beklenen kâr payı "bilgi" olarak. Beklenen kâr payı değere
 * ve toplamlara katılmaz (API değeri yalnızca bakiyedir); açıklaması tablonun altında.
 */
export function VadeNotu({ vadeler }: { vadeler: readonly VadeBilgisi[] }) {
  if (vadeler.length === 0) return null;
  return (
    <>
      {vadeler.map((v) => (
        <span key={`${v.baslangic}-${v.bitis}`} className="block text-xs text-ikincil" data-testid="vade-notu">
          vade {vadeTarihi(v)}{v.kalan_gun < 0 ? " (doldu)" : ""}
          {v.beklenen_kar_payi_tl != null ? <> · beklenen kâr payı {tl(v.beklenen_kar_payi_tl)} (bilgi)</> : null}
        </span>
      ))}
    </>
  );
}

/** Hesap bilgisi alt satırı: kurum simgesi, hesap kodu ve kurum adı; vadeli hesapta vade alt satırı. */
function HesapBilgisi({ hesap, logolar }: { hesap: HesapSatiri; logolar: Record<string, string> }) {
  return (
    <>
      <span className="mt-1 flex items-center gap-1.5" data-testid={`hesap-${hesap.kod}`}
            title={`${hesap.kod} · ${hesap.kurum_ad}`}>
        <KurumSimgesi kod={hesap.kurum} ad={hesap.kurum_ad} logolar={logolar} />
        {/* Dar ekranda kurum adı yerine yalnızca simge (tam ad title'da) */}
        <span className="min-w-0 truncate md:whitespace-normal">
          {hesap.kod}<span className="sr-only md:not-sr-only"> · {hesap.kurum_ad}</span>
        </span>
      </span>
      <VadeNotu vadeler={hesap.vadeler} />
    </>
  );
}

/** Ekranda görünen (sıfır bakiyeli olmayan) hesaplardan birinde açık vade var mı? */
function vadeliHesapVar(kovalar: readonly KovaGrubu[]): boolean {
  return gorunurler(kovalar).some((k) => gorunurler(k.ayaklar).some((a) => gorunurler(a.varliklar).some(
    (v) => gorunurler(v.hesaplar).some((h) => h.vadeler.length > 0))));
}

interface VarlikDugumuOzellikleri {
  varlik: VarlikSatiri;
  seviye: 1 | 2;
  /** Tek varlıklı ayakla birleşik satır: ad ayağın adı, varlık adı alt satırda */
  ayak?: AyakGrubu | undefined;
  /** Varlığın içinde bulunduğu strateji ayağı (renk ve ikon için) */
  ayakKodu: string | null;
  logolar: Record<string, string>;
}

function VarlikDugumu({ varlik, seviye, ayak, ayakKodu, logolar }: VarlikDugumuOzellikleri) {
  const hesaplar = gorunurler(varlik.hesaplar);
  const tekHesap = hesaplar.length === 1 ? hesaplar[0] : undefined;
  const ad = ayak ? ayak.ad : varlik.ad;
  // Kod yalnızca fon ve kriptoda anlamlı (TMG, BTC); altın ve TL'nin iç kodu yazılmaz
  const kodGoster = varlik.tur === "fon" || varlik.tur === "kripto";
  const varlikAdi = varlik.ad === ad
    ? (kodGoster ? varlik.varlik : null)
    : kodGoster ? `${varlik.ad} (${varlik.varlik})` : varlik.tur === "tl" ? null : varlik.ad;
  const alt = (
    <>
      {varlikAdi ? (
        <span className="block truncate md:whitespace-normal" title={varlikAdi}>{varlikAdi}</span>
      ) : null}
      {tekHesap ? <HesapBilgisi hesap={tekHesap} logolar={logolar} /> : null}
      {varlik.fiyat ? <span className="block md:hidden">{tazelikEtiketi(varlik.fiyat)}</span> : null}
    </>
  );
  const satir = (
    <Satir seviye={seviye} acilir={!tekHesap} grup={false} ad={ad} alt={alt} testId={`satir-${varlik.varlik}`}
           simge={<VarlikSimgesi varlik={varlik} ayak={ayakKodu} hesapTurleri={hesaplar.map((h) => h.tur)}
                                 logolar={logolar} />}
           miktarHucresi={<MiktarHucresi metin={varlik.miktar} varlik={varlik} />}
           fiyatHucresi={<FiyatHucresi varlik={varlik} />}
           deger={varlik.deger_tl} degerNotu={varlik.deger_notu}
           maliyetHucresi={<MaliyetHucresi maliyet={varlik.maliyet} varlik={varlik} />}
           agirlik={varlik.agirlik_yuzde} />
  );
  if (tekHesap) return <div data-testid={`varlik-${varlik.varlik}`}>{satir}</div>;
  return (
    <Collapsible.Root data-testid={`varlik-${varlik.varlik}`}>
      {satir}
      <Collapsible.Content className="acilir">
        {hesaplar.map((h) => (
          <Satir key={h.kod} seviye={(seviye + 1) as Seviye} acilir={false} grup={false} testId={`satir-${h.kod}`}
                 simge={<KurumSimgesi kod={h.kurum} ad={h.kurum_ad} logolar={logolar} />}
                 ad={<span className="text-ikincil">{h.kod}</span>}
                 alt={<>{h.kurum_ad}<VadeNotu vadeler={h.vadeler} /></>}
                 miktarHucresi={<MiktarHucresi metin={h.miktar} varlik={varlik} />}
                 deger={h.deger_tl} maliyetHucresi={<MaliyetHucresi maliyet={h.maliyet} varlik={varlik} />}
                 agirlik={h.agirlik_yuzde} />
        ))}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

function AyakDugumu({ ayak, logolar }: { ayak: AyakGrubu; logolar: Record<string, string> }) {
  const varliklar = gorunurler(ayak.varliklar);
  const tek = varliklar.length === 1 ? varliklar[0] : undefined;
  if (tek) return <VarlikDugumu varlik={tek} seviye={1} ayak={ayak} ayakKodu={ayak.ayak} logolar={logolar} />;
  return (
    <Collapsible.Root defaultOpen data-testid={`ayak-${ayak.ayak ?? "yok"}`}>
      <Satir seviye={1} acilir grup ad={ayak.ad}
             simge={<span aria-hidden="true" className={`mt-1.5 block size-2 rounded-[1px] ${ayakZemini(ayak.ayak)}`} />}
             deger={ayak.deger_tl} agirlik={ayak.agirlik_yuzde}
             degerNotu={ayak.deger_tl == null ? "İçinde değeri bilinmeyen varlık var." : null} />
      <Collapsible.Content className="acilir">
        {varliklar.map((v) => (
          <VarlikDugumu key={v.varlik} varlik={v} seviye={2} ayakKodu={ayak.ayak} logolar={logolar} />
        ))}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

function KovaDugumu({ kova, logolar }: { kova: KovaGrubu; logolar: Record<string, string> }) {
  // Ayak yalnızca strateji portföyünde anlamlıdır; diğer kovalarda varlıklar doğrudan kovanın altında
  const ayakli = kova.kod === "STRATEJI";
  return (
    <Collapsible.Root defaultOpen data-testid={`kova-${kova.kod}`}>
      <Satir seviye={0} acilir grup ad={kova.ad} deger={kova.deger_tl} agirlik={kova.agirlik_yuzde}
             degerNotu={kova.deger_tl == null ? "İçinde değeri bilinmeyen varlık var." : null} />
      <Collapsible.Content className="acilir">
        {ayakli
          ? gorunurler(kova.ayaklar).map((a) => <AyakDugumu key={a.ayak ?? "ayaksiz"} ayak={a} logolar={logolar} />)
          : gorunurler(kova.ayaklar).flatMap((a) => gorunurler(a.varliklar).map((v) => (
            <VarlikDugumu key={`${a.ayak ?? "-"}:${v.varlik}`} varlik={v} seviye={1} ayakKodu={null}
                          logolar={logolar} />
          )))}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

export function Varliklar() {
  const sorgu = useQuery({ queryKey: ["varliklar"], queryFn: varliklarGetir });
  const logolar = useLogolar();
  // Sayfa başlığı (h1) her durumda: yüklenirken, hatada ve boş veritabanında da
  const baslik = <h1 className={SAYFA_BASLIGI}>Varlıklar</h1>;
  if (sorgu.isPending) {
    return (
      <div className="space-y-6">
        {baslik}
        <section className={KART} aria-busy="true" aria-label="Varlıklar yükleniyor">
          <Iskelet satir={8} />
        </section>
      </div>
    );
  }
  if (sorgu.isError) return <div className="space-y-6">{baslik}<DurumKarti hata metin={hataMetni(sorgu.error)} /></div>;
  const veri = sorgu.data;
  // Genel Bakış ile aynı tanım (API'nin bos bayrağı): etkin işlem yok
  if (veri.bos) return <div className="space-y-6">{baslik}<DurumKarti metin={BOS_VERITABANI} /></div>;
  return (
    <div className="space-y-6">
      {baslik}
      <section aria-labelledby="varlik-toplam" className="flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
        <div>
          <h2 id="varlik-toplam" className={ETIKET}>Toplam varlık</h2>
          <p className={`mt-2 ${BUYUK_RAKAM}`} data-testid="varlik-toplam-deger">
            <Rakam deger={veri.toplam_tl} bicim="tl" hareket={false} />
          </p>
        </div>
        <p className="text-xs text-ikincil">{veri.etiket} · {tarih(veri.tarih)} itibarıyla</p>
      </section>
      <section className={`${KART} px-4 py-2 md:px-6`}>
        <div role="table" aria-label="Varlıklar: kova, ayak, varlık ve hesap kırılımı">
          <div role="row" className={`${SUTUNLAR} py-3 text-xs text-ikincil`}>
            <div role="columnheader">Ad</div>
            <div role="columnheader" className={`${GENIS} text-right`}>Miktar</div>
            <div role="columnheader" className={`${GENIS} text-right`}>Fiyat (tarih · kaynak)</div>
            <div role="columnheader" className="text-right">Değer</div>
            <div role="columnheader" className={`${GENIS} text-right`}>Maliyet (FIFO)</div>
            <div role="columnheader" className="text-right">Pay</div>
          </div>
          {gorunurler(veri.kovalar).map((k) => <KovaDugumu key={k.kod} kova={k} logolar={logolar} />)}
        </div>
      </section>
      <p className="text-xs text-ikincil" data-testid="tablo-notu">
        {veri.agirlik_aciklama} Bakiyesi sıfır hesaplar gösterilmez.
        {vadeliHesapVar(veri.kovalar) ? ` ${veri.vade_aciklama}` : ""}
      </p>
    </div>
  );
}
