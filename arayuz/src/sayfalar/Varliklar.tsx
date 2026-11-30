/**
 * Varlıklar ekranı (tasarım turu 4, V-C "varlık sayfaları"). Tablo yok: her varlık tam genişlikte editoryal satır.
 * - Sayfa başı: Varlıklar, toplam (Fraunces, ₺ ve kuruş küçük) ve tek satır "Toplam maliyet → bugün" (API özeti,
 *   kapsam notuyla). Maliyeti bilinen kalem yoksa yalnızca API'nin nedeni.
 * - Kova: Fraunces bölüm başlığı + dağılım şeridi (bu kovanın dilimleri parlak, diğerleri soluk; Genel Bakış'la bağ).
 * - Satır: solda ikon + ad, altında fon adı ve hesaplar (kurum · tür; rozet yalnızca yerel logo varsa). Ortada imza
 *   öğe "maliyet → bugün" çubuğu: ortak ölçek, dolu kısım küçük uca kadar, kâr açık ton, zarar taralı geri adım,
 *   maliyet ince dikey çizgi; altında nötr fark satırı. Çubuk çizilemiyorsa API'nin nedeni. Sağda değer (Fraunces),
 *   pay, miktar × fiyat ve fiyat tarihi · kaynağı (sayısal tarih).
 * - Bütün sayılar ve konumlar API'den; burada toplama, çıkarma ya da bölme yok. Bakiyesi sıfır satır gösterilmez.
 * - Dar ekran (< 640 px): ad | değer, altında tam genişlikte çubuk, en altta pay ve fiyat; uzun adlar tek satıra
 *   kısalır (tam ad title'da). Yatay kaydırma yok.
 */
import { useQuery } from "@tanstack/react-query";

import {
  type HesapSatiri,
  hataMetni,
  type KovaGrubu,
  type VadeBilgisi,
  type VarlikSatiri,
  varliklarGetir,
  type Varliklar as VarliklarVerisi,
} from "../api/istemci";
import { isaretliTl, miktar, tarih, tazelikEtiketi, tl, tlParcalari, uzunTarih, varlikFiyati, varlikMiktari,
  yuzde } from "../bicim";
import { BOS_VERITABANI, DurumMesaji, YukleniyorMesaji } from "../bilesenler/Durumlar";
import { useCubukGirisi } from "../bilesenler/hareket";
import { KurumSimgesi, useLogolar, VarlikSimgesi } from "../bilesenler/Ikonlar";
import { ayakZemini, kovaZemini } from "../bilesenler/renkler";
import { BOLUM_BASLIGI, ETIKET, SAYFA_BASLIGI } from "../bilesenler/stil";

/** Ekranda gösterilen alt satırlar: bakiyesi sıfır olanlar (API alanı) çıkar. */
function gorunurler<T extends { sifir_bakiye: boolean }>(satirlar: readonly T[]): T[] {
  return satirlar.filter((s) => !s.sifir_bakiye);
}

/** Vade tarihi kısa: bir yıl içindeyse gün.ay ("21.12"), değilse tam tarih (satır içi bilgi, sayısal). */
export function vadeTarihi(vade: VadeBilgisi): string {
  const tam = tarih(vade.bitis);
  return vade.kalan_gun >= -31 && vade.kalan_gun < 365 ? tam.slice(0, 5) : tam;
}

/**
 * Açık vadeler (katılma hesabı): "vade 21.12" ve varsa beklenen kâr payı "bilgi" olarak. Beklenen kâr payı değere
 * ve toplamlara katılmaz (API değeri yalnızca bakiyedir); açıklaması sayfa notunda.
 */
export function VadeNotu({ vadeler }: { vadeler: readonly VadeBilgisi[] }) {
  if (vadeler.length === 0) return null;
  return (
    <>
      {vadeler.map((v) => (
        <span key={`${v.baslangic}-${v.bitis}`} className="mt-1.5 block text-etiket text-ikincil" data-testid="vade-notu">
          vade {vadeTarihi(v)}{v.kalan_gun < 0 ? " (doldu)" : ""}
          {v.beklenen_kar_payi_tl != null ? <> · beklenen kâr payı {tl(v.beklenen_kar_payi_tl)} (bilgi)</> : null}
        </span>
      ))}
    </>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Sayfa başı
// ---------------------------------------------------------------------------------------------------------------

function ToplamBasi({ veri }: { veri: VarliklarVerisi }) {
  const p = veri.toplam_tl != null ? tlParcalari(veri.toplam_tl) : null;
  const o = veri.maliyet_ozeti;
  return (
    <section aria-label="Toplam varlık" className="mt-6" data-testid="varlik-toplam">
      <h2 className={ETIKET}>Toplam varlık</h2>
      {p ? (
        <p className="mt-1 flex items-start yazi-gosterim text-manset-dar tracking-[-0.02em] sm:text-[4rem] sm:leading-none"
           data-testid="varlik-toplam-deger">
          <span className="sr-only">{tl(veri.toplam_tl)}</span>
          <span aria-hidden="true" className="mt-[0.12em] mr-[0.06em] text-[0.42em] leading-none text-ikincil">{p.isaret}₺</span>
          <span aria-hidden="true">{p.tam}</span>
          <span aria-hidden="true" className="mt-[0.12em] ml-[0.04em] text-[0.42em] leading-none text-ikincil">{p.kurus}</span>
        </p>
      ) : (
        <p className="mt-1 yazi-gosterim text-manset-dar text-ikincil" data-testid="varlik-toplam-deger">—</p>
      )}
      <p className={`mt-2 ${ETIKET}`}>{veri.etiket} · {uzunTarih(veri.tarih)} fiyatlarıyla</p>
      {o ? (
        <div className="mt-5" data-testid="maliyet-ozeti">
          <p className="text-base text-metin">
            Toplam maliyet <span className="font-semibold">{tl(o.maliyet_tl)}</span>
            <span aria-hidden="true" className="mx-2 text-soluk">→</span>
            <span className="sr-only">, </span>bugün <span className="font-semibold">{tl(o.bugun_tl)}</span>
            <span aria-hidden="true" className="mx-2 text-soluk">·</span>
            <span className="sr-only">, fark </span>
            {isaretliTl(o.fark_tl)}{o.fark_yuzde != null ? ` (${yuzde(o.fark_yuzde, true)})` : ""}
          </p>
          <p className={`mt-1 ${ETIKET}`} data-testid="maliyet-kapsami">{o.kapsam_notu}</p>
        </div>
      ) : veri.maliyet_ozeti_notu ? (
        <p className={`mt-5 ${ETIKET}`} data-testid="maliyet-ozeti-notu">{veri.maliyet_ozeti_notu}</p>
      ) : null}
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Kova başlığı ve şeridi
// ---------------------------------------------------------------------------------------------------------------

interface SeritDilimi {
  anahtar: string;
  kova: string;
  pay: string;
  zemin: string;
}

/** Dağılım şeridinin dilimleri (Genel Bakış'la aynı sıra ve renk): strateji ayakları, sonra diğer kovalar. */
export function seritDilimleri(kovalar: readonly KovaGrubu[]): SeritDilimi[] {
  const dilimler: SeritDilimi[] = [];
  for (const k of gorunurler(kovalar)) {
    if (k.kod === "STRATEJI") {
      for (const a of gorunurler(k.ayaklar)) {
        if (a.agirlik_yuzde != null) dilimler.push({ anahtar: `ayak-${a.ayak ?? "yok"}`, kova: k.kod, pay: a.agirlik_yuzde, zemin: ayakZemini(a.ayak) });
      }
    } else if (k.agirlik_yuzde != null) {
      dilimler.push({ anahtar: `kova-${k.kod}`, kova: k.kod, pay: k.agirlik_yuzde, zemin: kovaZemini(k.kod) });
    }
  }
  return dilimler.filter((d) => Number(d.pay) > 0);
}

function KovaSeridi({ kod, dilimler }: { kod: string; dilimler: readonly SeritDilimi[] }) {
  if (dilimler.length === 0) return null;
  return (
    <div aria-hidden="true" className="flex h-1.5 gap-0.5" data-testid={`kova-seridi-${kod}`}>
      {dilimler.map((d) => (
        <span key={d.anahtar} data-testid={`serit-${d.anahtar}`} data-parlak={d.kova === kod ? "evet" : "hayir"}
              className={`block min-w-0.5 rounded-[1px] ${d.zemin} ${d.kova === kod ? "" : "opacity-15"}`}
              style={{ flexGrow: Number(d.pay), flexBasis: 0 }} />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Maliyet → bugün
// ---------------------------------------------------------------------------------------------------------------

/** Çubuğun dolgusu: strateji ayağının rengi, diğer kovalarda kovanın tonu (plan dışı taralı). */
function cubukZemini(kova: string, ayak: string | null): string {
  return kova === "STRATEJI" ? ayakZemini(ayak) : kovaZemini(kova);
}

export function MaliyetCubugu({ varlik, zemin }: { varlik: VarlikSatiri; zemin: string }) {
  const giris = useCubukGirisi("maliyet");
  const m = varlik.maliyete_gore;
  if (m == null) {
    const kismen = varlik.maliyet?.durum === "kismen" && varlik.maliyet.bilinmeyen_miktar != null;
    return (
      <div className="text-etiket text-soluk" data-testid="maliyet-farki-notu">
        <p>{varlik.maliyet_farki_notu}</p>
        {kismen ? (
          <p className="mt-1" title={`${miktar(varlik.maliyet?.bilinmeyen_miktar)} ${varlik.birim}`}>
            bilinen maliyet {tl(varlik.maliyet?.bilinen_tl)} · {varlikMiktari(varlik.maliyet?.bilinmeyen_miktar, varlik.tur)}{" "}
            {varlik.birim} için bilinmiyor
          </p>
        ) : null}
      </div>
    );
  }
  const genislik = (deger: string) => (giris.hazir ? `${deger}%` : "0%");
  return (
    <div data-testid="maliyet-cubugu" data-yon={m.yon}>
      <div role="img" aria-label={`Maliyet ${tl(m.maliyet_tl)}, bugün ${tl(varlik.deger_tl)}`} className="relative h-3">
        <span aria-hidden="true" className="absolute inset-x-0 top-[5px] h-0.5 rounded-[1px] bg-ayrac" />
        <span data-testid="maliyet-dolu"
              className={`absolute inset-y-0 left-0 min-w-0.5 rounded-l-[2px] gecis-yavas ${zemin}`}
              style={{ width: genislik(m.dolu_genislik_yuzde) }} />
        {m.yon === "kar" ? (
          // Maliyetin üstündeki kazanç: aynı renk, açık ton (üstüne açık örtü)
          <span data-testid="maliyet-kar"
                className={`absolute inset-y-0 min-w-1 overflow-hidden rounded-r-[2px] gecis-yavas ${zemin}`}
                style={{ left: `${m.ara_bas_yuzde}%`, width: genislik(m.ara_genislik_yuzde) }}>
            <span className="absolute inset-0 bg-metin/45" />
          </span>
        ) : m.yon === "zarar" ? (
          // Maliyetin altına geri adım: taralı, çerçeveli
          <span data-testid="maliyet-zarar" className="absolute inset-y-0 min-w-1 rounded-r-[2px] tarali-eksi"
                style={{ left: `${m.ara_bas_yuzde}%`, width: `${m.ara_genislik_yuzde}%` }} />
        ) : null}
        {/* Maliyet: ince dikey çizgi, çubuğun üstüne ve altına taşar */}
        <span data-testid="maliyet-cizgisi" className="absolute -inset-y-1.5 w-0.5 bg-metin"
              style={{ left: `calc(${m.maliyet_konum_yuzde}% - 1px)` }} />
      </div>
      <p className="mt-3.5 text-govde text-metin" data-testid="maliyet-farki">
        {isaretliTl(m.fark_tl)}
        {m.fark_yuzde != null ? <><span aria-hidden="true" className="mx-1.5 text-soluk">·</span>{yuzde(m.fark_yuzde, true)}</> : null}
        {/* Dar ekranda maliyet ayrı satırda (fark satırı kırılmasın) */}
        <span aria-hidden="true" className="mx-1.5 hidden text-soluk sm:inline">·</span>
        <span className="block text-ikincil sm:inline">maliyet {tl(m.maliyet_tl)}</span>
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Varlık satırı
// ---------------------------------------------------------------------------------------------------------------

/** Hesap satırı: kurum · tür (aynı yazıyı taşıyan başka görünen hesap varsa API'nin ayırt edici okunur adı). */
function HesapBilgisi({ hesap, ayirt, logolar }: { hesap: HesapSatiri; ayirt: boolean; logolar: Record<string, string> }) {
  const ad = ayirt ? hesap.okunur_ad : `${hesap.kurum_ad} · ${hesap.tur_adi}`;
  return (
    <span className="mt-0.5 flex min-w-0 items-center gap-1.5" data-testid={`hesap-${hesap.kod}`}>
      {logolar[hesap.kurum] ? <KurumSimgesi kod={hesap.kurum} ad={hesap.kurum_ad} logolar={logolar} /> : null}
      <span className="min-w-0 truncate sm:whitespace-normal" title={hesap.okunur_ad}>{ad}</span>
    </span>
  );
}

interface SatirOzellikleri {
  varlik: VarlikSatiri;
  kova: string;
  ayak: string | null;
  /** Strateji ayağının adı (ayaklı kovada satırın başlığı) */
  ayakAdi: string | null;
  logolar: Record<string, string>;
}

function VarlikSatirCizimi({ varlik, kova, ayak, ayakAdi, logolar }: SatirOzellikleri) {
  const hesaplar = gorunurler(varlik.hesaplar);
  const baslik = ayakAdi ?? varlik.ad;
  // Fon ve kripto: tam ad (başlık ayaksa) ya da piyasa kodu; TL ve metalde ikinci satır yok
  const kodlu = varlik.tur === "fon" || varlik.tur === "kripto";
  const ikinci = varlik.tur === "tl" ? null : varlik.ad !== baslik ? varlik.ad : kodlu ? varlik.varlik : null;
  const yazilar = hesaplar.map((h) => `${h.kurum_ad} · ${h.tur_adi}`);
  const p = varlik.deger_tl != null ? tlParcalari(varlik.deger_tl) : null;
  return (
    <article data-testid={`varlik-${varlik.varlik}`} aria-label={baslik}
             className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-3.5 border-t border-ayrac py-5
                        [grid-template-areas:'ad_deger'_'cubuk_cubuk'_'alt_alt']
                        sm:grid-cols-[minmax(0,15rem)_minmax(0,1fr)_12rem] sm:gap-x-8 sm:py-7
                        sm:[grid-template-areas:'ad_cubuk_deger'] lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)_16rem] lg:gap-x-10">
      <div className="flex min-w-0 gap-3 [grid-area:ad]">
        <span className="mt-0.5"><VarlikSimgesi varlik={varlik} ayak={kova === "STRATEJI" ? ayak : null}
                                                 hesapTurleri={hesaplar.map((h) => h.tur)} logolar={logolar} /></span>
        <div className="min-w-0">
          <h3 className="text-base text-metin sm:text-lg">{baslik}</h3>
          {ikinci ? (
            <p className="mt-0.5 truncate text-govde text-ikincil sm:whitespace-normal" title={varlik.ad} data-testid="varlik-ikinci-ad">
              {ikinci}
            </p>
          ) : null}
          <div className="text-etiket text-soluk">
            {hesaplar.map((h, i) => (
              <div key={h.kod}>
                <HesapBilgisi hesap={h} ayirt={yazilar.indexOf(yazilar[i] ?? "") !== yazilar.lastIndexOf(yazilar[i] ?? "")}
                              logolar={logolar} />
                {hesaplar.length > 1 ? <span className="block text-ikincil">{tl(h.deger_tl)}</span> : null}
                <VadeNotu vadeler={h.vadeler} />
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="min-w-0 pl-8 [grid-area:cubuk] sm:pt-1.5 sm:pl-0">
        <MaliyetCubugu varlik={varlik} zemin={cubukZemini(kova, ayak)} />
      </div>
      <div className="contents sm:block sm:text-right sm:[grid-area:deger]">
        <p className="text-right yazi-gosterim text-[1.625rem] leading-none tracking-[-0.02em] [grid-area:deger] sm:text-[2.25rem]"
           data-testid="varlik-degeri">
          {p ? (
            <>
              <span className="sr-only">{tl(varlik.deger_tl)}</span>
              <span aria-hidden="true" className="align-[0.8em] text-[0.5em] text-ikincil">{p.isaret}₺</span>
              <span aria-hidden="true">{p.tam}</span>
              <span aria-hidden="true" className="align-[0.8em] text-[0.5em] text-ikincil">{p.kurus}</span>
            </>
          ) : "—"}
        </p>
        <div className="pl-8 text-etiket text-soluk [grid-area:alt] sm:mt-2.5 sm:pl-0">
          {varlik.deger_tl == null && varlik.deger_notu ? (
            <p className="text-ikincil" data-testid="deger-notu">{varlik.deger_notu}</p>
          ) : null}
          <p className="text-govde text-metin" data-testid="varlik-payi">
            <span className="text-soluk">Pay</span> {yuzde(varlik.agirlik_yuzde)}
          </p>
          {varlik.tur !== "tl" ? (
            <p className="mt-1" title={`${miktar(varlik.miktar)} ${varlik.birim}`}>
              {varlikMiktari(varlik.miktar, varlik.tur)} {varlik.birim}
              {varlik.fiyat ? <> × <span title={`₺${varlik.fiyat.fiyat}`}>{varlikFiyati(varlik.fiyat.fiyat, varlik.tur)}</span></> : null}
            </p>
          ) : null}
          {varlik.fiyat ? <p className="mt-0.5" data-testid="fiyat-etiketi">{tazelikEtiketi(varlik.fiyat)}</p> : null}
        </div>
      </div>
    </article>
  );
}

function KovaBolumu({ kova, dilimler, logolar }: { kova: KovaGrubu; dilimler: readonly SeritDilimi[]; logolar: Record<string, string> }) {
  const baslikKimligi = `kova-baslik-${kova.kod}`;
  const ayakli = kova.kod === "STRATEJI";
  const satirlar = gorunurler(kova.ayaklar).flatMap((a) => gorunurler(a.varliklar).map((v) => ({ a, v })));
  return (
    <section aria-labelledby={baslikKimligi} data-testid={`kova-${kova.kod}`} className="mt-14 sm:mt-16">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 pb-3">
        <h2 id={baslikKimligi} className={`${BOLUM_BASLIGI} w-full sm:w-auto sm:flex-1`}>{kova.ad}</h2>
        <span className="text-lg font-semibold tracking-[-0.01em] sm:text-xl">{tl(kova.deger_tl)}</span>
        <span className="min-w-16 text-govde text-ikincil sm:text-right">{yuzde(kova.agirlik_yuzde)}</span>
      </div>
      {kova.deger_tl == null ? <p className={`pb-3 ${ETIKET}`}>İçinde değeri bilinmeyen varlık var.</p> : null}
      <KovaSeridi kod={kova.kod} dilimler={dilimler} />
      <div className="mt-3.5 [&>article:first-child]:border-t-0">
        {satirlar.map(({ a, v }) => (
          <VarlikSatirCizimi key={`${a.ayak ?? "-"}:${v.varlik}`} varlik={v} kova={kova.kod} ayak={a.ayak}
                             ayakAdi={ayakli && a.ayak ? a.ad : null} logolar={logolar} />
        ))}
      </div>
    </section>
  );
}

/** Ekranda görünen (sıfır bakiyeli olmayan) hesaplardan birinde açık vade var mı? */
function vadeliHesapVar(kovalar: readonly KovaGrubu[]): boolean {
  return gorunurler(kovalar).some((k) => gorunurler(k.ayaklar).some((a) => gorunurler(a.varliklar).some(
    (v) => gorunurler(v.hesaplar).some((h) => h.vadeler.length > 0))));
}

export const CUBUK_ACIKLAMASI = "Çubuk: dolu kısım maliyete kadar, açık ton maliyetin üstündeki kazanç, taralı kısım "
  + "maliyetin altına geri adım; dikey çizgi maliyet. Ölçek bütün satırlarda ortak. Fark: bugünkü değer eksi FIFO "
  + "maliyet, yüzde maliyete göre.";

export function Varliklar() {
  const sorgu = useQuery({ queryKey: ["varliklar"], queryFn: varliklarGetir });
  const logolar = useLogolar();
  // Sayfa başlığı (h1) her durumda: yüklenirken, hatada ve boş veritabanında da
  const baslik = <h1 className={SAYFA_BASLIGI}>Varlıklar</h1>;
  if (sorgu.isPending) return <div className="pt-10">{baslik}<YukleniyorMesaji metin="Varlıklar yükleniyor." /></div>;
  if (sorgu.isError) {
    return <div className="space-y-6 pt-10">{baslik}<DurumMesaji hata metin={hataMetni(sorgu.error)} /></div>;
  }
  const veri = sorgu.data;
  if (veri.bos) return <div className="space-y-6 pt-10">{baslik}<DurumMesaji metin={BOS_VERITABANI} /></div>;
  const dilimler = seritDilimleri(veri.kovalar);
  return (
    <div className="soluklas pt-8 sm:pt-10">
      {baslik}
      <ToplamBasi veri={veri} />
      {gorunurler(veri.kovalar).map((k) => <KovaBolumu key={k.kod} kova={k} dilimler={dilimler} logolar={logolar} />)}
      <p className={`mt-8 max-w-[56rem] ${ETIKET}`} data-testid="sayfa-notu">
        {veri.agirlik_aciklama} Bakiyesi sıfır hesaplar gösterilmez. {CUBUK_ACIKLAMASI}
        {vadeliHesapVar(veri.kovalar) ? ` ${veri.vade_aciklama}` : ""}
      </p>
    </div>
  );
}
