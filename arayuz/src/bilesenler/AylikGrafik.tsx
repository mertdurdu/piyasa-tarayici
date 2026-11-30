/**
 * Aylık değer grafiği (tasarım turu 4): toplam varlık (2,5 px çizgi) ve yatırılan para (kesik ince çizgi). Lejant
 * kutusu yok: çizgilerin ucunda doğrudan etiket. Yüzen ipucu yok: grafiğin üstündeki OKUMA SATIRI varsayılan
 * olarak son noktayı gösterir; fare, parmak ya da ok tuşlarıyla gezinince ince dikey çizgi ve satır o ayın
 * değerlerine geçer (anında). Olay notları API'den ("15 Kasım açılış").
 * Değer ekseni ₺0'dan başlamaz. Reel modda TÜFE'si yayımlanmamış nokta çizilmez; yerinde soluk dikey çizgi.
 * Recharts animasyonları kapalı; ölçü değişince kapsayıcı 180 ms soluklaşır (GenelBakis).
 */
import { type KeyboardEvent, useState } from "react";
import {
  CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import type { AylikNokta } from "../api/istemci";
import { ayKisa, kisaTl, sayi, tarihinAyi, tl, uzunTarih } from "../bicim";
import type { Olcu } from "./Segmentler";

export type { Olcu };

export interface GrafikNoktasi {
  tarih: string;
  etiket: string;
  deger: number | null;
  degerMetni: string | null;
  yatirilan: number | null;
  yatirilanMetni: string | null;
  /** Nominal: ay içi (bugün). Reel: TÜFE'si bekleniyor (değer yok). */
  ozel: boolean;
  ayIci: boolean;
  olaylar: readonly string[];
}

/** API noktalarını çizim noktalarına çevirir (yalnızca seçim ve sayıya çevirme; hesap yok). */
export function grafikNoktalari(veri: readonly AylikNokta[], olcu: Olcu): GrafikNoktasi[] {
  return veri.map((n) => {
    const metin = olcu === "nominal" ? n.toplam_tl : n.reel_tl;
    const yatirilan = olcu === "nominal" ? n.yatirilan_tl : n.yatirilan_reel_tl;
    return {
      tarih: n.tarih,
      etiket: n.ay_ici ? `${n.tarih.slice(8, 10)}.${n.tarih.slice(5, 7)}` : ayKisa(n.tarih),
      deger: metin == null ? null : sayi(metin),
      degerMetni: metin,
      yatirilan: yatirilan == null ? null : sayi(yatirilan),
      yatirilanMetni: yatirilan,
      ozel: olcu === "nominal" ? n.ay_ici : n.reel_gecici,
      ayIci: n.ay_ici,
      olaylar: n.olaylar,
    };
  });
}

/** Okuma satırının tarih parçası: "Ekim 2026 sonu" ya da "30 Kasım (bugün)". */
export function noktaAdi(n: GrafikNoktasi): string {
  return n.ayIci ? `${uzunTarih(n.tarih)} (bugün)` : `${tarihinAyi(n.tarih)} sonu`;
}

const CIZGI = "var(--color-metin)";
const YATIRILAN = "var(--color-ikincil)";
const AYRAC = "var(--color-ayrac)";
const IKINCIL = "var(--color-ikincil)";

interface EtiketOzellikleri {
  x?: number | string | undefined;
  y?: number | string | undefined;
  index?: number | undefined;
}

/** Çizginin son değerli noktasında, sağ boşlukta doğrudan etiket (lejant yerine). */
function ucEtiketi(son: number, metin: string, renk: string, dy: number, testId: string) {
  return function UcEtiketi({ x, y, index }: EtiketOzellikleri) {
    if (index !== son || typeof x !== "number" || typeof y !== "number") return <g key={`${testId}${index}`} />;
    return (
      <text key={`${testId}${index}`} x={x + 10} y={y + dy} fontSize={12} fill={renk} data-testid={testId}>
        {metin}
      </text>
    );
  };
}

function sonDegerli(data: readonly GrafikNoktasi[], alan: "deger" | "yatirilan"): number {
  let son = -1;
  data.forEach((n, i) => { if (n[alan] != null) son = i; });
  return son;
}

function OkumaSatiri({ nokta, olcu }: { nokta: GrafikNoktasi; olcu: Olcu }) {
  return (
    <p aria-live="polite" data-testid="okuma-satiri"
       className="flex min-h-10 flex-wrap items-baseline gap-x-4 gap-y-1 text-govde">
      <span className="text-ikincil" data-testid="okuma-tarihi">{noktaAdi(nokta)}</span>
      {nokta.deger == null ? (
        <span className="text-ikincil">
          {olcu === "reel" && nokta.ozel ? "Reel değer yok: TÜFE'si henüz yayımlanmadı."
            : olcu === "reel" ? "Reel değer yok (veri eksik)." : "Değer bilinmiyor (fiyatı olmayan hesap var)."}
        </span>
      ) : (
        <>
          <span><span className="text-ikincil">Toplam varlık </span>
            <span className="font-semibold">{tl(nokta.degerMetni)}</span></span>
          {nokta.yatirilanMetni != null ? (
            <span><span className="text-ikincil">Yatırılan para </span>{tl(nokta.yatirilanMetni)}</span>
          ) : null}
        </>
      )}
      {nokta.olaylar.map((o) => <span key={o} className="text-ikincil" data-testid="okuma-olayi">{o}</span>)}
    </p>
  );
}

export function AylikGrafik({ veri, olcu }: { veri: readonly AylikNokta[]; olcu: Olcu }) {
  const data = grafikNoktalari(veri, olcu);
  const son = sonDegerli(data, "deger");
  const sonYatirilan = sonDegerli(data, "yatirilan");
  const [secili, setSecili] = useState<number | null>(null);
  const etkin = secili != null && secili < data.length ? secili : Math.max(son, 0);
  const nokta = data[etkin];
  const bekleyenler = olcu === "reel" ? data.filter((n) => n.ozel && n.deger == null) : [];
  const etiketler = new Map(data.map((n) => [n.tarih, n.etiket]));
  const sec = (durum: { activeTooltipIndex?: unknown }) => {
    const i = Number(durum.activeTooltipIndex);
    if (Number.isInteger(i) && i >= 0 && i < data.length) setSecili(i);
  };
  const tus = (olay: KeyboardEvent<HTMLDivElement>) => {
    const hedefler: Record<string, number> = {
      ArrowLeft: etkin - 1, ArrowRight: etkin + 1, Home: 0, End: data.length - 1,
    };
    const hedef = hedefler[olay.key];
    if (hedef === undefined) return;
    olay.preventDefault();
    setSecili(Math.max(0, Math.min(hedef, data.length - 1)));
  };
  if (!nokta) return null;
  return (
    <div data-testid="aylik-grafik-kap" className="flex flex-1 flex-col">
      <OkumaSatiri nokta={nokta} olcu={olcu} />
      <div data-testid="aylik-grafik" tabIndex={0} role="group" onKeyDown={tus}
           aria-label={`Aylık değer grafiği, ${olcu}: ${data.length} nokta. Ok tuşlarıyla aylar arasında gezinilir; `
             + "değerler grafiğin üstündeki satırda."}
           className="mt-2 h-64 w-full rounded-sm sm:h-72 lg:h-auto lg:min-h-[19rem] lg:flex-1">
        <ResponsiveContainer width="100%" height="100%">
          {/* accessibilityLayer kapalı: kapsayıcı gezinmeyi ve okuma satırını verir */}
          <LineChart data={data} margin={{ top: 12, right: 104, bottom: 0, left: 0 }} accessibilityLayer={false}
                     onMouseMove={sec} onClick={sec} onTouchMove={sec} onMouseLeave={() => setSecili(null)}>
            <CartesianGrid vertical={false} stroke={AYRAC} strokeOpacity={0.6} strokeWidth={1} />
            <XAxis dataKey="tarih" tickFormatter={(t: string) => etiketler.get(t) ?? ""} tickLine={false}
                   axisLine={{ stroke: AYRAC }} interval="preserveStartEnd" tick={{ fill: IKINCIL, fontSize: 12 }}
                   tickMargin={8} />
            <YAxis tickFormatter={kisaTl} tickLine={false} axisLine={false} width={76} domain={["auto", "auto"]}
                   tick={{ fill: IKINCIL, fontSize: 12 }} tickCount={4} />
            {bekleyenler.map((n, i) => (
              <ReferenceLine key={n.tarih} x={n.tarih} stroke="var(--color-soluk)" strokeWidth={1}
                             ifOverflow="extendDomain" strokeDasharray="2 3"
                             {...(i === bekleyenler.length - 1
                               ? { label: { value: "TÜFE bekleniyor", position: "insideTopRight" as const,
                                            fill: IKINCIL, fontSize: 12 } }
                               : {})} />
            ))}
            {/* Okuma satırının noktası: ince dikey çizgi (yüzen ipucu yok) */}
            <ReferenceLine x={nokta.tarih} stroke={IKINCIL} strokeWidth={1} data-testid="grafik-imleci" />
            <Tooltip content={() => null} cursor={false} isAnimationActive={false} />
            <Line type="linear" dataKey="yatirilan" name="Yatırılan para" stroke={YATIRILAN} strokeWidth={1.25}
                  strokeDasharray="4 4" dot={false} activeDot={false} isAnimationActive={false} connectNulls={false}
                  label={ucEtiketi(sonYatirilan, "Yatırılan para", YATIRILAN, 14, "uc-etiketi-yatirilan")} />
            <Line type="linear" dataKey="deger" name="Toplam varlık" stroke={CIZGI} strokeWidth={2.5}
                  dot={false} activeDot={false} isAnimationActive={false} connectNulls={false}
                  label={ucEtiketi(son, "Toplam varlık", CIZGI, -4, "uc-etiketi-toplam")} />
            {nokta.deger != null ? (
              <ReferenceDot x={nokta.tarih} y={nokta.deger} r={4} fill="var(--color-zemin)" stroke={CIZGI}
                            strokeWidth={2} />
            ) : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
