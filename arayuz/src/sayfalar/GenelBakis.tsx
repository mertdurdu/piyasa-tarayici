/**
 * Genel Bakış ekranı. Bütün rakamlar ve metinler API'den gelir; burada yalnızca biçim ve yerleşim var.
 * Kompozisyon (tasarım turu 2): üstte tek blok (ana mesaj, toplam varlık, değişim | aylık grafik), sonra
 * Dağılım (kompozisyon çubuğu + dört sütun), strateji ayakları ve veri durumu, en altta Kurallarım.
 * Rakam geçişi (NumberFlow) yalnızca kullanıcı dönem ya da nominal/reel seçimini değiştirdiğinde açılır.
 */
import * as Collapsible from "@radix-ui/react-collapsible";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import {
  aylikSeriGetir,
  type AylikSeri as AylikSeriVerisi,
  type AyakAgirligi,
  type Donem,
  type DonemDegisimi,
  genelBakisGetir,
  type GenelBakis as GenelBakisVerisi,
  hataMetni,
  type Kova,
  kurallarGetir,
} from "../api/istemci";
import { ay, isaretliTl, puan, tarih, tazelikEtiketi, tl, yuzde } from "../bicim";
import { AylikGrafik, type Olcu } from "../bilesenler/AylikGrafik";
import { DagilimCubugu } from "../bilesenler/DagilimCubugu";
import { BOS_VERITABANI, DurumKarti, DurumMesaji, Iskelet, YukleniyorKarti } from "../bilesenler/Durumlar";
import { HAREKET_SURESI_MS } from "../bilesenler/hareket";
import { OkIkonu, UyariIkonu } from "../bilesenler/Ikonlar";
import { Rakam } from "../bilesenler/Rakam";
import { ayakZemini, kovaZemini } from "../bilesenler/renkler";
import { SecimGrubu } from "../bilesenler/SecimGrubu";
import { ANA_MESAJ, BOLUM_BASLIGI, BUYUK_RAKAM, ETIKET, KART, KART_RAKAMI, KUCUK_RAKAM } from "../bilesenler/stil";

const DONEMLER = [
  { deger: "ay", ad: "Ay" },
  { deger: "ceyrek", ad: "Çeyrek" },
  { deger: "yil", ad: "Yıl" },
] as const satisfies readonly { deger: Donem; ad: string }[];

const OLCULER = [
  { deger: "nominal", ad: "Nominal" },
  { deger: "reel", ad: "Reel" },
] as const satisfies readonly { deger: Olcu; ad: string }[];

// ---------------------------------------------------------------------------------------------------------------
// Üst blok: ana mesaj, toplam varlık, değişim
// ---------------------------------------------------------------------------------------------------------------

function AnaMesaj({ veri, dengeleme }: { veri: GenelBakisVerisi["ana_mesaj"]; dengeleme: string }) {
  return (
    <section aria-label="Ana mesaj" data-testid="ana-mesaj">
      <p className={`flex items-start gap-3 text-balance ${ANA_MESAJ} ${veri.tur === "hata" ? "text-hata" : "text-metin"}`}>
        {veri.tur !== "bilgi" ? (
          <UyariIkonu className={`mt-3 shrink-0 ${veri.tur === "hata" ? "text-hata" : "text-ikincil"}`} />
        ) : null}
        <span>{veri.metin}</span>
      </p>
      <p className="mt-2 text-xs text-ikincil" data-testid="dengeleme-tarihi">
        Yıllık dengeleme: {tarih(dengeleme)}
      </p>
      {veri.aciklama ? <p className="mt-1 text-xs text-ikincil">{veri.aciklama}</p> : null}
      {veri.digerleri.length > 0 ? (
        <ul className="mt-2 space-y-1 text-sm text-ikincil">
          {veri.digerleri.map((m) => <li key={m}>{m}</li>)}
        </ul>
      ) : null}
    </section>
  );
}

interface DegisimOzellikleri {
  toplam: GenelBakisVerisi["toplam"];
  olcu: Olcu;
  donem: Donem;
  donemDegistir: (d: Donem) => void;
  hareket: boolean;
  nasilHesaplanir: () => void;
}

/**
 * Nominal seçiliyken bugüne kadarki değişim; reel rakam yerine "reel: Kasım TÜFE'si 05.12'de" yazar (içinde
 * bulunulan ayın TÜFE'si yayımlanmadı). Reel seçiliyken TÜFE'si yayımlanmış son ay sonuna kadarki değişim,
 * reel ve nominal birlikte. Reel dönem yoksa (ör. açılış, TÜFE'si yayımlanmış son aydan sonra) reel rakamın
 * yerine API'nin nedeni yazar; nominal satırı yine bugüne kadarki dönemden görünür (her getiri nominal ve reel
 * birlikte). Burada hesap yok: yalnızca hangi API alanının gösterileceği seçilir.
 */
function Degisim({ toplam, olcu, donem, donemDegistir, hareket, nasilHesaplanir }: DegisimOzellikleri) {
  const reelSecili = olcu === "reel";
  const reelDonemYok = reelSecili && toplam.reel_donem == null;
  const d: DonemDegisimi = reelSecili && toplam.reel_donem != null ? toplam.reel_donem : toplam.donem;
  const reelYuzde = reelDonemYok ? null : d.reel.yuzde;
  const reelNotu = reelDonemYok ? toplam.reel_donem_notu : d.reel.notu;
  const ayniNeden = d.nominal_yuzde == null && reelYuzde == null && d.nominal_notu === reelNotu;
  return (
    // Geniş ekranda etiketle rakam arası açılmasın: blok en fazla 30rem (1440 px'te sütun zaten daha dar)
    <div data-testid="degisim" className="max-w-[30rem]">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <h3 className={ETIKET}>Değişim</h3>
        <SecimGrubu etiket="Dönem" secenekler={DONEMLER} secili={donem} degistir={donemDegistir} />
      </div>
      <p className="mt-3 text-xs text-ikincil" data-testid="degisim-basligi">
        {d.baslik}
        {reelSecili && !reelDonemYok ? " · TÜFE'si yayımlanmış son ay" : ""}
      </p>
      {d.kapsam_notu ? (
        <p className="text-xs text-ikincil" data-testid="kapsam-notu">{d.kapsam_notu}</p>
      ) : null}
      {/* Açılış değeri sonraki bir günün fiyatıyla bulunduysa görünür etiket (API metni) */}
      {d.yaklasik_notu ? (
        <p className="text-xs text-ikincil" data-testid="yaklasik-notu">{d.yaklasik_notu}</p>
      ) : null}
      <p className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={KART_RAKAMI} data-testid="degisim-birincil">
          <Rakam deger={reelSecili ? reelYuzde : d.nominal_yuzde} bicim="yuzdeIsaretli" hareket={hareket} />
        </span>
        <span className="text-sm text-ikincil">{reelSecili ? "reel" : "nominal"}</span>
        {/* Diğer ölçü her zaman yanında: rakam yoksa nedeni (ör. "reel: Kasım TÜFE'si 05.12'de") */}
        <span className="text-sm text-ikincil" data-testid="degisim-ikincil">
          {ayniNeden ? (
            // İki ölçünün de rakamı aynı nedenle yok: neden bir kez, birincil rakamın altında yazılır
            <>{reelSecili ? "nominal" : "reel"} —</>
          ) : reelSecili ? (
            d.nominal_yuzde == null ? (
              <>nominal: {d.nominal_notu ?? "—"}</>
            ) : (
              <>nominal <span className="text-metin"><Rakam deger={d.nominal_yuzde} bicim="yuzdeIsaretli"
                                                            hareket={hareket} /></span></>
            )
          ) : reelYuzde == null ? (
            <span data-testid="reel-bekleniyor">reel: {reelNotu ?? "—"}</span>
          ) : (
            <>reel <span className="text-metin"><Rakam deger={reelYuzde} bicim="yuzdeIsaretli"
                                                       hareket={hareket} /></span></>
          )}
        </span>
      </p>
      {/* Birincil rakam yoksa nedeni rakamın hemen altında (TÜFE notu nominalin nedenini ezmez) */}
      {reelSecili && reelYuzde == null && reelNotu ? (
        <p className="mt-1 text-xs text-ikincil" data-testid="birincil-notu">{reelNotu}</p>
      ) : null}
      {!reelSecili && d.nominal_yuzde == null && d.nominal_notu ? (
        <p className="mt-1 text-xs text-ikincil" data-testid="birincil-notu">{d.nominal_notu}</p>
      ) : null}
      {d.degisim_tl != null && reelSecili ? (
        <p className="mt-4 text-xs text-ikincil" data-testid="tutarlar-nominal">Tutarlar nominal TL</p>
      ) : null}
      {d.degisim_tl != null ? (
        <dl className={`${reelSecili ? "mt-1" : "mt-4"} grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 text-sm`}>
          <dt className="text-ikincil">Değerdeki değişim</dt>
          <dd className="text-right"><Rakam deger={d.degisim_tl} bicim="tl" hareket={hareket} /></dd>
          <dt className="text-ikincil">Yeni eklenen para</dt>
          <dd className="text-right"><Rakam deger={d.yeni_para_tl} bicim="tl" hareket={hareket} /></dd>
          {/* Açılış bakiyesi yeni para değildir; dönemde açılış varsa ayrı satır (değeri bilinmiyorsa "—") */}
          {d.acilis_tl !== "0.00" ? (
            <>
              <dt className="text-ikincil" data-testid="acilis-satiri">Açılış bakiyesi (yeni para değil)</dt>
              <dd className="text-right"><Rakam deger={d.acilis_tl} bicim="tl" hareket={hareket} /></dd>
            </>
          ) : null}
          <dt className="text-ikincil">Fiyat değişiminden (yaklaşık)</dt>
          <dd className="text-right"><Rakam deger={d.piyasa_etkisi_tl} bicim="tl" hareket={hareket} /></dd>
        </dl>
      ) : null}
      <p className="mt-3 text-xs text-ikincil">
        {d.yontem_kisa}{" "}
        <button type="button" onClick={nasilHesaplanir}
                className="text-metin underline decoration-soluk underline-offset-2 transition-colors duration-150
                           hover:decoration-metin">
          Nasıl hesaplanır
        </button>
      </p>
    </div>
  );
}

function UstBlok(o: DegisimOzellikleri & { veri: GenelBakisVerisi; olcuDegistir: (o: Olcu) => void }) {
  const { veri } = o;
  return (
    <section className={`${KART} grid grid-cols-1 gap-8 xl:grid-cols-12`} aria-label="Özet">
      <div className="flex flex-col gap-8 xl:col-span-5">
        <AnaMesaj veri={veri.ana_mesaj} dengeleme={veri.dengeleme.tarih} />
        <div data-testid="toplam-kart">
          <h2 className={ETIKET}>Toplam varlık</h2>
          <p className={`mt-2 ${BUYUK_RAKAM}`} data-testid="toplam-deger">
            <Rakam deger={veri.toplam.deger_tl} bicim="tl" hareket={o.hareket} />
          </p>
          <p className="mt-1 text-xs text-ikincil">{veri.toplam.etiket}</p>
          {veri.toplam.eksik.length > 0 ? (
            <div className="mt-2">
              <DurumMesaji hata metin={`Değeri bilinmeyen hesap var: ${veri.toplam.eksik.join(", ")}.`} />
            </div>
          ) : null}
        </div>
        <Degisim toplam={veri.toplam} olcu={o.olcu} donem={o.donem} donemDegistir={o.donemDegistir}
                 hareket={o.hareket} nasilHesaplanir={o.nasilHesaplanir} />
      </div>
      <div className="flex min-w-0 flex-col xl:col-span-7 xl:border-l xl:border-ayrac xl:pl-8">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <h2 className={ETIKET}>Aylık değer</h2>
          <SecimGrubu etiket="Ölçü" secenekler={OLCULER} secili={o.olcu} degistir={o.olcuDegistir} />
        </div>
        <GrafikAlani olcu={o.olcu} />
      </div>
    </section>
  );
}

/**
 * Grafik çizilemiyorsa (değeri olan iki nokta yok: ilk ay sonu gelmedi, fiyatı olmayan hesap var, reel değeri olan
 * nokta az) API'nin tek cümlesi ve bugünkü değer. Tek noktalı çizgi ya da boş eksen çizilmez.
 */
function GrafikYerine({ notu, veri, olcu }: { notu: string; veri: AylikSeriVerisi; olcu: Olcu }) {
  const bugun = veri.noktalar.find((n) => n.ay_ici);
  return (
    <div className="mt-6 flex flex-col gap-3" data-testid="grafik-yerine">
      <p className="text-sm text-ikincil">{notu}</p>
      {bugun && bugun.toplam_tl != null ? (
        <p className="text-sm" data-testid="grafik-yerine-bugun">
          <span className="text-ikincil">
            Bugünkü değer{olcu === "reel" ? " (nominal)" : ""} · {tarih(bugun.tarih)}
          </span>{" "}
          <span className="font-semibold">{tl(bugun.toplam_tl)}</span>
        </p>
      ) : null}
    </div>
  );
}

function GrafikAlani({ olcu }: { olcu: Olcu }) {
  const sorgu = useQuery({ queryKey: ["aylik-seri"], queryFn: aylikSeriGetir });
  if (sorgu.isPending) return <div className="mt-4"><Iskelet satir={6} /></div>;
  if (sorgu.isError) return <div className="mt-4"><DurumMesaji hata metin={hataMetni(sorgu.error)} /></div>;
  const veri = sorgu.data;
  const grafikNotu = olcu === "nominal" ? veri.grafik_notu : veri.reel_grafik_notu;
  if (grafikNotu != null || veri.noktalar.length === 0) {
    return (
      <>
        <GrafikYerine notu={grafikNotu ?? "Henüz ay sonu noktası yok."} veri={veri} olcu={olcu} />
        {olcu === "reel" ? <p className="mt-2 text-xs text-ikincil">{veri.reel_aciklama}</p> : null}
      </>
    );
  }
  // Bekleyen TÜFE notu serinin kendisinden (birden çok ay beklenebilir)
  const bekleyenNotu = olcu === "reel" ? veri.reel_bekleyen_notu : null;
  // Yatırılan para çizgisinin hiç noktası yoksa açıklamada da yer almaz; nedeni altta (API notu)
  const yatirilanVar = veri.noktalar.some((n) => (olcu === "nominal" ? n.yatirilan_tl : n.yatirilan_reel_tl) != null);
  return (
    <>
      <div className="mt-4 min-h-64 flex-1"><AylikGrafik veri={veri.noktalar} olcu={olcu} /></div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ikincil" data-testid="grafik-aciklamasi">
        <span className="flex items-center gap-2">
          <span aria-hidden="true" className="h-px w-4 bg-metin" /> Toplam varlık
        </span>
        {yatirilanVar ? (
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="h-px w-4 bg-soluk" /> Yatırılan para (açılış bakiyesi + net yeni para)
          </span>
        ) : null}
        {olcu === "nominal" ? (
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="size-2 rounded-full border border-metin" /> bugün (ay içi)
          </span>
        ) : bekleyenNotu ? (
          <span className="flex items-center gap-2" data-testid="reel-bekleyen-aciklama">
            <span aria-hidden="true" className="h-3 w-px bg-soluk" />
            TÜFE bekleniyor: {bekleyenNotu}
          </span>
        ) : null}
      </div>
      {veri.yatirilan_notu ? (
        <p className="mt-2 text-xs text-ikincil" data-testid="yatirilan-notu">{veri.yatirilan_notu}</p>
      ) : null}
      {yatirilanVar && veri.yaklasik_notu ? (
        // Yatırılan para çizgisi açılış değeriyle başlar; değer sonraki bir günün fiyatıyla bulunduysa etiket
        <p className="mt-2 text-xs text-ikincil" data-testid="grafik-yaklasik-notu">{veri.yaklasik_notu}</p>
      ) : null}
      {olcu === "reel" ? <p className="mt-2 text-xs text-ikincil">{veri.reel_aciklama}</p> : null}
    </>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Dağılım: kompozisyon çubuğu + dört sütun
// ---------------------------------------------------------------------------------------------------------------

function KovaSutunu({ kova, veri }: { kova: Kova; veri: GenelBakisVerisi }) {
  const strateji = kova.kod === "STRATEJI";
  return (
    <div data-testid={`kova-${kova.kod}`} className="min-w-0">
      <h3 className={`flex items-center gap-2 ${ETIKET}`}>
        {strateji ? (
          <span aria-hidden="true" className="flex h-2 w-4 gap-px overflow-hidden rounded-[1px]">
            {veri.strateji.ayaklar.map((a) => <span key={a.ayak} className={`flex-1 ${ayakZemini(a.ayak)}`} />)}
          </span>
        ) : (
          <span aria-hidden="true" className={`h-2 w-2 rounded-[1px] ${kovaZemini(kova.kod)}`} />
        )}
        {kova.ad}
      </h3>
      <p className={`mt-2 ${strateji ? KART_RAKAMI : KUCUK_RAKAM}`}>{tl(kova.deger_tl)}</p>
      <div className="mt-1 space-y-1.5 text-xs text-ikincil">
        {kova.toplam_icindeki_yuzde != null ? <p>Toplam içinde {yuzde(kova.toplam_icindeki_yuzde)}</p> : null}
        {kova.eksik.length > 0 ? <p>Değeri bilinmeyen hesap: {kova.eksik.join(", ")}</p> : null}
        {kova.kod === "ACIL" ? <AcilIlerleme kova={kova} /> : null}
        {kova.kod === "DAGITILMAMIS" ? <TamponNotu tampon={veri.tampon} /> : null}
      </div>
    </div>
  );
}

function AcilIlerleme({ kova }: { kova: Kova }) {
  if (kova.hedef_tl == null) return <p>Hedef tutarı girilmemiş.</p>;
  if (kova.doluluk_yuzde == null || kova.hedefe_kalan_tl == null) return <p>Hedef {tl(kova.hedef_tl)}</p>;
  // Çubuk genişliği yalnızca çizim: %100'de durur
  const genislik = Math.min(Number(kova.doluluk_yuzde), 100);
  const doldu = Number(kova.hedefe_kalan_tl) === 0;
  return (
    <>
      {/* Hedef çubuğu: belirgin iz (yüzey) + nötr açık gri dolu kısım; amber değil (vurgu yalnızca çizgi) */}
      <div className="relative mt-2 h-1 w-full max-w-56 overflow-hidden rounded-[2px] bg-yuzey" aria-hidden="true"
           data-testid="acil-cubuk">
        <div className="absolute inset-y-0 left-0 rounded-[2px] bg-ikincil" style={{ width: `${genislik}%` }} />
      </div>
      <p>
        {doldu
          ? `Hedef ${tl(kova.hedef_tl)}: doldu, ${yuzde(kova.doluluk_yuzde)}`
          : `${yuzde(kova.doluluk_yuzde)}, ${tl(kova.hedefe_kalan_tl)} kaldı (hedef ${tl(kova.hedef_tl)})`}
      </p>
    </>
  );
}

function TamponNotu({ tampon }: { tampon: GenelBakisVerisi["tampon"] }) {
  if (!tampon.tanimli) return <p>{tampon.bilgi}</p>;
  return (
    <>
      <p>Tampon {tl(tampon.tampon_tl)} · üstü {tl(tampon.fazla_nakit_tl)}</p>
      {tampon.bilgi ? <p>{tampon.bilgi}</p> : null}
    </>
  );
}

function Dagilim({ veri }: { veri: GenelBakisVerisi }) {
  return (
    <section className={KART} aria-labelledby="dagilim-baslik">
      <h2 id="dagilim-baslik" className={BOLUM_BASLIGI}>Dağılım</h2>
      <div className="mt-6"><DagilimCubugu kovalar={veri.kovalar} ayaklar={veri.strateji.ayaklar} /></div>
      <div className="mt-8 grid grid-cols-1 gap-x-8 gap-y-6 sm:grid-cols-2 xl:grid-cols-[1.4fr_1fr_1fr_1fr]">
        {veri.kovalar.map((k) => <KovaSutunu key={k.kod} kova={k} veri={veri} />)}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Strateji ayakları ve veri durumu
// ---------------------------------------------------------------------------------------------------------------

const AYAK_IZGARASI = "grid grid-cols-[1fr_auto] items-center gap-x-4 sm:grid-cols-[9rem_minmax(0,1fr)_4.5rem]";

function AyakSatiri({ ayak, olcekUst }: { ayak: AyakAgirligi; olcekUst: number }) {
  // Çubuk konumları yalnızca çizim (API'nin yüzdeleri ölçeğe yerleştirilir)
  const gercek = Math.min((Number(ayak.agirlik_yuzde) / olcekUst) * 100, 100);
  const hedef = Math.min((Number(ayak.hedef_yuzde) / olcekUst) * 100, 100);
  return (
    <li data-testid={`ayak-${ayak.ayak}`} className={`${AYAK_IZGARASI} gap-y-2`}>
      <span className="flex items-center gap-2 text-sm">
        <span aria-hidden="true" className={`size-2 shrink-0 rounded-[1px] ${ayakZemini(ayak.ayak)}`} />
        {ayak.ad}
      </span>
      <span className="text-right text-sm font-semibold sm:col-start-3 sm:row-start-1">
        {yuzde(ayak.agirlik_yuzde)}
      </span>
      <div className="relative col-span-2 h-2 rounded-[1px] bg-yuzey sm:col-span-1 sm:col-start-2 sm:row-start-1"
           aria-hidden="true">
        <div className={`absolute inset-y-0 left-0 rounded-[1px] ${ayakZemini(ayak.ayak)}`}
             style={{ width: `${gercek}%` }} />
        <div className="absolute -top-1 h-4 w-0.5 bg-metin" style={{ left: `calc(${hedef}% - 1px)` }} />
      </div>
      <p className="col-span-2 flex flex-wrap justify-between gap-x-4 text-xs text-ikincil sm:col-start-2">
        <span>{tl(ayak.deger_tl)} · hedef {yuzde(ayak.hedef_yuzde)}</span>
        <span data-testid="hedeften-fark" className="text-ikincil">
          Hedeften fark {puan(ayak.fark_puan)} ({isaretliTl(ayak.fark_tl)})
        </span>
      </p>
    </li>
  );
}

function OlcekEkseni({ olcekUst }: { olcekUst: number }) {
  const isaretler = [0, olcekUst / 2, olcekUst];
  const hizalar = ["", "-translate-x-1/2", "-translate-x-full"];
  return (
    <div className={AYAK_IZGARASI} aria-hidden="true" data-testid="ayak-olcegi">
      <div className="relative col-span-2 h-5 border-t border-ayrac sm:col-span-1 sm:col-start-2">
        {isaretler.map((i, sira) => (
          <span key={i} className={`absolute top-1 text-xs text-soluk ${hizalar[sira]}`}
                style={{ left: `${(i / olcekUst) * 100}%` }}>
            {i === 0 ? "0" : `%${i}`}
          </span>
        ))}
      </div>
    </div>
  );
}

function AyakAgirliklari({ strateji }: { strateji: GenelBakisVerisi["strateji"] }) {
  // Çizim ölçeği: ağırlıklar %50'nin altındaysa çubuğun sonu %50 (hedef işareti okunur kalsın)
  const enBuyuk = Math.max(0, ...strateji.ayaklar.flatMap((a) => [Number(a.agirlik_yuzde), Number(a.hedef_yuzde)]));
  const olcekUst = enBuyuk <= 50 ? 50 : 100;
  return (
    <section className={`${KART} h-full`} aria-labelledby="ayak-baslik">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="ayak-baslik" className={BOLUM_BASLIGI}>Strateji ayakları</h2>
        {strateji.tanimli ? (
          <p className="text-xs text-ikincil">{strateji.kod} · {strateji.ad} · {tarih(strateji.baslangic)}</p>
        ) : null}
      </div>
      {!strateji.tanimli ? (
        <p className="mt-4 text-sm text-ikincil">Strateji tanımlı değil.</p>
      ) : !strateji.hesaplandi ? (
        <p className="mt-4 text-sm text-ikincil">
          Ayak ağırlıkları hesaplanamadı: strateji portföyünün değeri bilinmiyor ya da sıfır.
        </p>
      ) : (
        <>
          <ul className="mt-6 space-y-5">
            {strateji.ayaklar.map((a) => <AyakSatiri key={a.ayak} ayak={a} olcekUst={olcekUst} />)}
          </ul>
          <div className="mt-4"><OlcekEkseni olcekUst={olcekUst} /></div>
          <p className="mt-1 flex items-center gap-2 text-xs text-ikincil">
            <span aria-hidden="true" className="inline-block h-3 w-0.5 bg-metin" /> hedef ağırlık
          </p>
        </>
      )}
    </section>
  );
}

function VeriDurumu({ veri }: { veri: GenelBakisVerisi }) {
  const t = veri.tazelik;
  return (
    <section className={`${KART} h-full`} aria-labelledby="veri-baslik" data-testid="veri-durumu">
      <h2 id="veri-baslik" className={BOLUM_BASLIGI}>Veri durumu</h2>
      {veri.uyarilar.length > 0 ? (
        <ul className="mt-4 space-y-1 text-sm">
          {veri.uyarilar.map((u) => (
            <li key={u} className="flex items-start gap-2"><UyariIkonu className="mt-0.5 text-ikincil" />{u}</li>
          ))}
        </ul>
      ) : null}
      <dl className="mt-4 grid grid-cols-[6.5rem_1fr] gap-x-4 gap-y-3 text-sm">
        <dt className="text-xs leading-5 text-ikincil">Son yedek</dt>
        <dd className={`flex items-start gap-2 ${veri.son_yedek.uyari ? "text-metin" : ""}`} data-testid="son-yedek">
          {veri.son_yedek.uyari ? <UyariIkonu className="mt-0.5 text-ikincil" /> : null}
          {veri.son_yedek.metin}
        </dd>
        <dt className="text-xs leading-5 text-ikincil">TÜFE</dt>
        <dd>
          {veri.tufe.son_ay ? `son yayımlanan: ${ay(veri.tufe.son_ay)}` : (veri.tufe.bilgi ?? "veri yok")}
          {veri.tufe.guncel_degil_notu ? (
            <span className="block text-xs text-ikincil" data-testid="tufe-guncel-degil">
              {veri.tufe.guncel_degil_notu}
            </span>
          ) : null}
        </dd>
        <dt className="text-xs leading-5 text-ikincil">Fiyatlar</dt>
        <dd data-testid="tazelik">
          {t.satirlar.length === 0
            ? "Fiyatı izlenen varlık yok."
            : t.eski_sayisi === 0
              ? `${t.satirlar.length} fiyat; hiçbiri ${t.esik_gun} günden eski değil.`
              : `${t.satirlar.length} fiyattan ${t.eski_sayisi} tanesi ${t.esik_gun} günden eski.`}
          {t.en_eski_tarih ? <span className="block text-xs text-ikincil">En eski: {tarih(t.en_eski_tarih)}</span> : null}
          {t.fiyatsiz.length > 0 ? (
            <span className="block text-xs text-ikincil">Fiyatı olmayan: {t.fiyatsiz.join(", ")}</span>
          ) : null}
        </dd>
      </dl>
      <ul className="mt-4 space-y-1.5 border-t border-ayrac pt-4 text-xs">
        {t.satirlar.map((s) => (
          <li key={s.varlik} className="flex justify-between gap-4">
            <span className="min-w-0 truncate" title={s.ad}>{s.ad}</span>
            <span className="shrink-0 text-ikincil">{tazelikEtiketi(s.fiyat)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Kurallarım
// ---------------------------------------------------------------------------------------------------------------

function Kurallarim({ acik, degistir }: { acik: boolean; degistir: (acik: boolean) => void }) {
  const sorgu = useQuery({ queryKey: ["kurallar"], queryFn: kurallarGetir });
  return (
    <Collapsible.Root id="kurallarim" className={`${KART} scroll-mt-6`} open={acik} onOpenChange={degistir}>
      <Collapsible.Trigger className={`group flex w-full items-center gap-2 text-left ${BOLUM_BASLIGI}`}>
        <OkIkonu className="text-ikincil transition-transform duration-150 group-data-[state=open]:rotate-90" />
        Kurallarım
      </Collapsible.Trigger>
      <Collapsible.Content className="acilir">
        <div className="pt-4">
          {sorgu.isPending ? (
            <Iskelet satir={3} />
          ) : sorgu.isError ? (
            <DurumMesaji hata metin={hataMetni(sorgu.error)} />
          ) : (
            <>
              <ul className="list-disc space-y-2 pl-5 text-sm marker:text-soluk">
                {sorgu.data.metinler.map((m) => <li key={m}>{m}</li>)}
              </ul>
              <h3 className={`mt-6 ${ETIKET}`}>Değişim nasıl hesaplanır</h3>
              <p className="mt-1 text-sm" data-testid="degisim-yontemi">{sorgu.data.degisim_yontemi}</p>
              <p className="mt-2 text-sm">{sorgu.data.tufe_kurali}</p>
              <p className="mt-4 text-xs text-ikincil">{sorgu.data.tavsiye_degil}</p>
            </>
          )}
        </div>
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Sayfa
// ---------------------------------------------------------------------------------------------------------------

/** Kullanıcı seçimi değişince kısa süre rakam geçişine izin verir; yeni veri gelip süre dolunca kapatır. */
function useSecimHareketi(beklemede: boolean, ...bagimliliklar: unknown[]) {
  const [hareket, setHareket] = useState(false);
  useEffect(() => {
    if (!hareket || beklemede) return;
    const zamanlayici = window.setTimeout(() => setHareket(false), HAREKET_SURESI_MS);
    return () => window.clearTimeout(zamanlayici);
  }, [hareket, beklemede, ...bagimliliklar]);
  return [hareket, () => setHareket(true)] as const;
}

export function GenelBakis() {
  const [donem, setDonem] = useState<Donem>("ay");
  const [olcu, setOlcu] = useState<Olcu>("nominal");
  const [kurallarAcik, setKurallarAcik] = useState(false);
  const kaydirilacak = useRef(false);
  const sorgu = useQuery({
    queryKey: ["genel-bakis", donem],
    queryFn: () => genelBakisGetir(donem),
    placeholderData: keepPreviousData,
  });
  const [hareket, hareketAc] = useSecimHareketi(sorgu.isPlaceholderData, sorgu.data, olcu);

  // "Nasıl hesaplanır": Kurallarım açılır ve görünür alana kaydırılır
  useEffect(() => {
    if (kurallarAcik && kaydirilacak.current) {
      kaydirilacak.current = false;
      document.getElementById("kurallarim")?.scrollIntoView?.({ block: "start" });
    }
  }, [kurallarAcik]);

  if (sorgu.isPending) {
    return (
      <div className="space-y-6" aria-busy="true">
        <YukleniyorKarti etiket="Özet yükleniyor" />
        <YukleniyorKarti etiket="Dağılım yükleniyor" />
      </div>
    );
  }
  if (sorgu.isError) return <DurumKarti hata metin={hataMetni(sorgu.error)} />;
  const veri = sorgu.data;
  if (veri.bos) {
    return (
      <div className="space-y-6">
        <section className={KART}><AnaMesaj veri={veri.ana_mesaj} dengeleme={veri.dengeleme.tarih} /></section>
        <DurumKarti metin={BOS_VERITABANI} />
      </div>
    );
  }

  const nasilHesaplanir = () => {
    if (kurallarAcik) {
      document.getElementById("kurallarim")?.scrollIntoView?.({ block: "start" });
      return;
    }
    kaydirilacak.current = true;
    setKurallarAcik(true);
  };

  return (
    <div className="space-y-6">
      <UstBlok veri={veri} toplam={veri.toplam} olcu={olcu} donem={donem} hareket={hareket}
               donemDegistir={(d) => { hareketAc(); setDonem(d); }}
               olcuDegistir={(o) => { hareketAc(); setOlcu(o); }}
               nasilHesaplanir={nasilHesaplanir} />
      <Dagilim veri={veri} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7"><AyakAgirliklari strateji={veri.strateji} /></div>
        {/* Sağ sütun: veri durumu ve kurallar (Kurallarım açılınca sütun uzar) */}
        <div className="flex flex-col gap-6 xl:col-span-5">
          <div className="flex-1"><VeriDurumu veri={veri} /></div>
          <Kurallarim acik={kurallarAcik} degistir={setKurallarAcik} />
        </div>
      </div>
    </div>
  );
}
