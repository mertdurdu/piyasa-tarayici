/**
 * Aylık değer grafiği: toplam varlık (ince çizgi, ay sonu noktaları) ve yatırılan para (açılış bakiyesi + net yeni
 * para, soluk düz çizgi). İki çizgi arasındaki fark gözle okunur; ayrıca hesap yapılmaz. Nominal/Reel seçimine uyar.
 * Değer ekseni ₺0'dan başlamaz (çizgi grafiği; kısa geçmişte sıfır tabanı değişimi düzleştirirdi). Değeri olan iki
 * nokta yoksa grafik hiç çizilmez; yerine API'nin tek cümlesi gösterilir (GenelBakis).
 * Reel modda TÜFE'si yayımlanmamış nokta ÇİZİLMEZ (değeri yok); yerinde soluk dikey çizgi ve açıklama durur.
 * Nominal modda bugünkü (ay içi) nokta içi boştur. Recharts animasyonları her seride ve ipucunda kapalıdır.
 */
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { AylikNokta } from "../api/istemci";
import { ayKisa, kisaTl, sayi, tarih, tarihinAyi, tl } from "../bicim";

export type Olcu = "nominal" | "reel";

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
}

/** API noktalarını çizim noktalarına çevirir (yalnızca seçim ve sayıya çevirme; hesap yok). */
export function grafikNoktalari(veri: readonly AylikNokta[], olcu: Olcu): GrafikNoktasi[] {
  return veri.map((n) => {
    const metin = olcu === "nominal" ? n.toplam_tl : n.reel_tl;
    const yatirilan = olcu === "nominal" ? n.yatirilan_tl : n.yatirilan_reel_tl;
    return {
      tarih: n.tarih,
      etiket: n.ay_ici ? tarih(n.tarih).slice(0, 5) : ayKisa(n.tarih),
      deger: metin == null ? null : sayi(metin),
      degerMetni: metin,
      yatirilan: yatirilan == null ? null : sayi(yatirilan),
      yatirilanMetni: yatirilan,
      ozel: olcu === "nominal" ? n.ay_ici : n.reel_gecici,
      ayIci: n.ay_ici,
    };
  });
}

const CIZGI = "var(--color-metin)";
const YATIRILAN = "var(--color-soluk)";
const AYRAC = "var(--color-ayrac)";
const IKINCIL = "var(--color-ikincil)";

interface NoktaOzellikleri {
  cx?: number | undefined;
  cy?: number | undefined;
  payload?: GrafikNoktasi | undefined;
  index?: number | undefined;
}

function nokta(yaricap: number) {
  return function Nokta({ cx, cy, payload, index }: NoktaOzellikleri) {
    if (cx == null || cy == null || payload == null || payload.deger == null) return <g key={`b${index}`} />;
    return (
      <circle key={`n${index}`} cx={cx} cy={cy} r={yaricap} stroke={CIZGI} strokeWidth={1.5}
              fill={payload.ozel ? "var(--color-kart)" : CIZGI} data-ozel={payload.ozel ? "evet" : undefined} />
    );
  };
}

interface EtiketOzellikleri {
  x?: number | string | undefined;
  y?: number | string | undefined;
  index?: number | undefined;
}

/** Son çizilen noktanın değeri çizginin ucunda küçük etiket. */
function sonDegerEtiketi(data: readonly GrafikNoktasi[]) {
  let son = -1;
  data.forEach((n, i) => { if (n.deger != null) son = i; });
  return function SonEtiket({ x, y, index }: EtiketOzellikleri) {
    if (index !== son || typeof x !== "number" || typeof y !== "number") return <g key={`e${index}`} />;
    return (
      <text key={`e${index}`} x={x - 8} y={y - 10} textAnchor="end" fontSize={12} fill={CIZGI}
            data-testid="son-deger-etiketi">
        {tl(data[son]?.degerMetni)}
      </text>
    );
  };
}

interface IpucuOzellikleri {
  active?: boolean | undefined;
  payload?: ReadonlyArray<{ payload?: GrafikNoktasi | undefined }> | undefined;
  olcu: Olcu;
}

function Ipucu({ active, payload, olcu }: IpucuOzellikleri) {
  const n = payload?.[0]?.payload;
  if (!active || !n) return null;
  return (
    <div className="rounded-md border border-ayrac bg-yuzey px-3 py-2 text-xs">
      <p className="text-ikincil">{n.ayIci ? `${tarih(n.tarih)} (bugün)` : `${tarihinAyi(n.tarih)} sonu`}</p>
      {n.deger == null ? (
        <p className="mt-1 text-ikincil">
          {olcu === "reel" && n.ozel
            ? "Reel değer yok: TÜFE'si henüz yayımlanmadı."
            : olcu === "reel" ? "Reel değer yok (veri eksik)." : "Değer bilinmiyor (fiyatı olmayan hesap var)."}
        </p>
      ) : (
        <dl className="mt-1 grid grid-cols-[auto_auto] gap-x-3 gap-y-0.5">
          <dt className="text-ikincil">Toplam varlık</dt>
          <dd className="text-right font-semibold">{tl(n.degerMetni)}</dd>
          <dt className="text-ikincil">Yatırılan para</dt>
          <dd className="text-right">{tl(n.yatirilanMetni)}</dd>
        </dl>
      )}
      {n.ozel && olcu === "nominal" ? <p className="mt-1 text-ikincil">ay içi, ay sonu değil</p> : null}
    </div>
  );
}

export function AylikGrafik({ veri, olcu }: { veri: readonly AylikNokta[]; olcu: Olcu }) {
  const data = grafikNoktalari(veri, olcu);
  const cizilen = data.filter((n) => n.deger != null);
  const ilk = cizilen[0];
  const son = cizilen[cizilen.length - 1];
  const bekleyenler = olcu === "reel" ? data.filter((n) => n.ozel && n.deger == null) : [];
  // Ekran okuyucu için kısa metin karşılığı (değerler API'den, yalnızca biçimlenir)
  const ozet = ilk && son
    ? `Aylık değer grafiği, ${olcu}: ${tarihinAyi(ilk.tarih)} ile ${tarih(son.tarih)} arası ${cizilen.length} nokta; `
      + `son değer ${tl(son.degerMetni)}, yatırılan para ${tl(son.yatirilanMetni)}.`
    : "Aylık değer grafiği: çizilecek nokta yok.";
  return (
    <div data-testid="aylik-grafik" className="h-full min-h-60 w-full" role="img" aria-label={ozet}>
      <ResponsiveContainer width="100%" height="100%">
        {/* accessibilityLayer kapalı: kapsayıcı role="img" + aria-label özet verir; içte ayrıca odaklanılan
            adsız bir SVG (role="application") olmaz */}
        <LineChart data={data} margin={{ top: 24, right: 12, bottom: 0, left: 0 }} accessibilityLayer={false}>
          <CartesianGrid vertical={false} stroke={AYRAC} strokeOpacity={0.6} strokeWidth={1} />
          <XAxis dataKey="etiket" tickLine={false} axisLine={{ stroke: AYRAC }} interval="preserveStartEnd"
                 tick={{ fill: IKINCIL, fontSize: 12 }} tickMargin={8} />
          <YAxis tickFormatter={kisaTl} tickLine={false} axisLine={false} width={84} domain={["auto", "auto"]}
                 tick={{ fill: IKINCIL, fontSize: 12 }} tickCount={4} />
          {bekleyenler.map((n, i) => (
            <ReferenceLine key={n.tarih} x={n.etiket} stroke="var(--color-soluk)" strokeWidth={1}
                           ifOverflow="extendDomain"
                           {...(i === bekleyenler.length - 1
                             ? { label: { value: "TÜFE bekleniyor", position: "insideTopRight" as const,
                                          fill: IKINCIL, fontSize: 12 } }
                             : {})} />
          ))}
          <Tooltip isAnimationActive={false} cursor={{ stroke: AYRAC }}
                   content={(p) => <Ipucu active={p.active} payload={p.payload as IpucuOzellikleri["payload"]}
                                          olcu={olcu} />} />
          <Line type="linear" dataKey="yatirilan" name="Yatırılan para" stroke={YATIRILAN} strokeWidth={1.5}
                dot={false} activeDot={false} isAnimationActive={false} connectNulls={false} />
          <Line type="linear" dataKey="deger" name="Toplam varlık" stroke={CIZGI} strokeWidth={1.5}
                isAnimationActive={false} dot={nokta(3)} activeDot={nokta(4)} connectNulls={false}
                label={sonDegerEtiketi(data)} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
