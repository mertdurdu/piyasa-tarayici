/**
 * Genel Bakış (tasarım turu 4). Bütün rakamlar, konumlar ve metinler API'den gelir; burada yalnızca biçim ve
 * yerleşim var (hesap ve bölme yok).
 *
 * İlk ekran (1440×900'de manşet, toplam, değişim ve grafik görünür): tam genişlikte manşet ve sağda yıllık
 * dengeleme; altında iki sütun: solda toplam varlık ve Değişim (rakam, bağlam, ölçekli şelale), sağda aylık grafik
 * (okuma satırıyla) ya da kısa geçmişte zaman şeridi. Sonra Dağılım şeridi, strateji ayakları ve kovalar, en altta
 * Veri durumu ve Kurallarım.
 *
 * Nominal/Reel (üst çubukta) DEĞİŞTİRİR: Değişim bloğu, şelale, aylık grafik. DEĞİŞTİRMEZ: toplam varlık (hep
 * bugünkü fiyatla), dağılım ve ayak ağırlıkları, tutarlar. Rakam geçişi (NumberFlow) yalnızca kullanıcı ölçü ya da
 * dönem değiştirince.
 */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import {
  aylikSeriGetir,
  type AyakAgirligi,
  type Donem,
  type DonemDegisimi,
  genelBakisGetir,
  type GenelBakis as GenelBakisVerisi,
  hataMetni,
  type Kova,
  kurallarGetir,
} from "../api/istemci";
import { ay, isaretliTl, puan, tarih, tazelikEtiketi, tl, tlParcalari, uzunTarih, yuzde } from "../bicim";
import { AylikGrafik } from "../bilesenler/AylikGrafik";
import { DagilimSeridi } from "../bilesenler/DagilimSeridi";
import { BOS_VERITABANI, DurumMesaji, YukleniyorMesaji } from "../bilesenler/Durumlar";
import { HAREKET_SURESI_MS, useCubukGirisi } from "../bilesenler/hareket";
import { AyakIkonu, KovaIkonu, OkIkonu, UyariIkonu, useLogolar, VarlikSimgesi } from "../bilesenler/Ikonlar";
import { Rakam } from "../bilesenler/Rakam";
import { ayakZemini } from "../bilesenler/renkler";
import { DonemSecici, type Olcu } from "../bilesenler/Segmentler";
import { Selale } from "../bilesenler/Selale";
import { BOLUM_BASLIGI, CERCEVE, ETIKET } from "../bilesenler/stil";
import { ZamanSeridi } from "../bilesenler/ZamanSeridi";

// ---------------------------------------------------------------------------------------------------------------
// Manşet
// ---------------------------------------------------------------------------------------------------------------

/** Manşet metni; API'nin vurgu parçası (ör. "31 gün") tek amber metin vurgusudur. */
function VurguluMetin({ metin, vurgu }: { metin: string; vurgu: string | null }) {
  const yer = vurgu ? metin.indexOf(vurgu) : -1;
  if (!vurgu || yer < 0) return <>{metin}</>;
  return (
    <>
      {metin.slice(0, yer)}
      <span className="text-vurgu" data-testid="manset-vurgu">{vurgu}</span>
      {metin.slice(yer + vurgu.length)}
    </>
  );
}

/** Bu uzunluğu aşan manşet bir kademe küçük yazılır (60 px'te iki satıra sığmaz); metin hiçbir zaman kırpılmaz. */
const UZUN_MANSET = 64;

/**
 * Manşet boyu: olağan bilgi mesajı (yapacak bir şey yok, dengeleme yakın) tam boy; uyarı ve hata bir kademe küçük
 * (bağırmasın; ikon satır başında kalır). Tür API'den (ana_mesaj.tur). Uzun metin her türde küçük kademede.
 */
function mansetBoyu(tur: GenelBakisVerisi["ana_mesaj"]["tur"], uzun: boolean): string {
  if (uzun) return "sm:text-bolum lg:text-[2.75rem] lg:leading-[1.12]";
  return tur === "bilgi" ? "sm:text-manset" : "sm:text-manset-uyari";
}

function Manset({ veri }: { veri: GenelBakisVerisi }) {
  const m = veri.ana_mesaj;
  const uzun = m.metin.length > UZUN_MANSET;
  return (
    <section aria-label="Ana mesaj" data-testid="ana-mesaj"
             className="grid grid-cols-1 items-end gap-x-12 gap-y-3 lg:grid-cols-[minmax(0,1fr)_auto]">
      <div>
        <p className={`flex items-start gap-3 yazi-gosterim text-manset-dar text-balance ${mansetBoyu(m.tur, uzun)}
                       ${m.tur === "hata" ? "text-hata" : "text-metin"}`} data-testid="manset" data-uzun={uzun ? "evet" : "hayir"}
           data-tur={m.tur}>
          {m.tur !== "bilgi" ? (
            <UyariIkonu className={`mt-[0.32em] size-5 shrink-0 sm:size-6 ${m.tur === "hata" ? "text-hata" : "text-ikincil"}`} />
          ) : null}
          <span className={uzun ? "max-w-[46ch]" : "max-w-[24ch]"}><VurguluMetin metin={m.metin} vurgu={m.vurgu} /></span>
        </p>
        {m.aciklama ? <p className="mt-2 text-etiket text-ikincil">{m.aciklama}</p> : null}
        {m.digerleri.length > 0 ? (
          <ul className="mt-3 space-y-1 text-govde text-ikincil" data-testid="diger-mesajlar">
            {m.digerleri.map((d) => <li key={d}>{d}</li>)}
          </ul>
        ) : null}
      </div>
      <p className="text-etiket text-ikincil lg:pb-2 lg:text-right" data-testid="dengeleme-tarihi">
        Yıllık dengeleme: {uzunTarih(veri.dengeleme.tarih, veri.tarih)}
      </p>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Toplam varlık
// ---------------------------------------------------------------------------------------------------------------

function Toplam({ veri }: { veri: GenelBakisVerisi }) {
  const deger = veri.toplam.deger_tl;
  const p = deger != null ? tlParcalari(deger) : null;
  return (
    <div data-testid="toplam-kart">
      <h2 className={ETIKET}>Toplam varlık</h2>
      {p ? (
        // Ekran okuyucu tek sayıyı okur; ₺ ve kuruş küçük, üst hizalı, ikincil renk
        <p className="mt-1 flex items-start yazi-gosterim text-toplam-dar tracking-[-0.03em] sm:text-toplam"
           data-testid="toplam-deger">
          <span className="sr-only">{tl(deger)}</span>
          <span aria-hidden="true" className="mt-[0.1em] mr-[0.06em] text-[0.4em] leading-none text-ikincil">
            {p.isaret}₺
          </span>
          <span aria-hidden="true">{p.tam}</span>
          <span aria-hidden="true" className="mt-[0.1em] ml-[0.04em] text-[0.4em] leading-none text-ikincil">
            {p.kurus}
          </span>
        </p>
      ) : (
        <div className="mt-2 space-y-2">
          <p className="yazi-gosterim text-manset-dar text-ikincil" data-testid="toplam-deger">—</p>
          <DurumMesaji hata metin={`Değeri bilinmeyen hesap var: ${veri.toplam.eksik_adlari.join(", ")}.`} />
        </div>
      )}
      <p className="mt-3 text-etiket text-ikincil" data-testid="toplam-etiketi">
        {veri.toplam.etiket} · {uzunTarih(veri.tarih)} fiyatlarıyla
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Değişim: rakam, bağlam, şelale
// ---------------------------------------------------------------------------------------------------------------

/** "≈" ve bağlam satırı; yaklaşık ayrıntısı (okunur adlarla) tıklanınca ya da odaklanınca açılan dipnotta. */
function Baglam({ d }: { d: DonemDegisimi }) {
  const [sabit, setSabit] = useState(false);
  const [odakta, setOdakta] = useState(false);
  const acik = sabit || odakta;
  return (
    <div className="mt-1 text-govde text-ikincil" data-testid="degisim-baglami">
      {d.yaklasik_notu ? (
        <>
          <button type="button" aria-expanded={acik} aria-controls="yaklasik-dipnot" data-testid="yaklasik-dugmesi"
                  onClick={() => setSabit(!sabit)} onFocus={() => setOdakta(true)} onBlur={() => setOdakta(false)}
                  className="mr-1 text-metin underline decoration-soluk decoration-dotted underline-offset-4 gecis-hizli
                             hover:decoration-metin">
            ≈ <span className="sr-only">yaklaşık, ayrıntı</span>
          </button>
          {d.baglam}
          <p id="yaklasik-dipnot" data-testid="yaklasik-notu" role="note"
             className={`mt-1 text-etiket gecis-hizli ${acik ? "opacity-100" : "sr-only opacity-0"}`}>
            {d.yaklasik_notu}
          </p>
        </>
      ) : d.baglam}
      {d.kapsam_notu ? <p className="mt-1 text-etiket" data-testid="kapsam-notu">{d.kapsam_notu}</p> : null}
    </div>
  );
}

interface DegisimOzellikleri {
  veri: GenelBakisVerisi;
  olcu: Olcu;
  donemDegistir: (d: Donem) => void;
  hareket: boolean;
  nasilHesaplanir: () => void;
}

/**
 * Nominal: bugüne kadarki dönem; ana rakam nominal, yanında küçük reel ya da reel nedeni ("Kasım TÜFE'si
 * 05.12'de"). Reel: TÜFE'si yayımlanmış son ay sonuna kadarki dönem; ana rakam reel, yanında küçük nominal; reel
 * dönem yoksa nedeni ve bugüne kadarki nominal. Yeni fiyat yoksa büyük "%0,00" yerine API'nin cümlesi.
 */
function Degisim({ veri, olcu, donemDegistir, hareket, nasilHesaplanir }: DegisimOzellikleri) {
  const reelSecili = olcu === "reel";
  const t = veri.toplam;
  const d: DonemDegisimi | null = reelSecili ? t.reel_donem : t.donem;
  const selale = d == null ? null : reelSecili ? d.reel_selale : d.selale;
  // İki ölçünün rakamı aynı nedenle yoksa (ör. değeri bilinmeyen hesap) neden bir kez, rakamın altında yazılır
  const ayniNeden = d != null && d.nominal_yuzde == null && d.reel.yuzde == null && d.nominal_notu === d.reel.notu;
  return (
    <div data-testid="degisim">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <h3 className={ETIKET}>Değişim</h3>
        <DonemSecici secenekler={veri.donemler} secili={t.donem.donem} degistir={donemDegistir} />
      </div>
      {d == null ? (
        <>
          <p className="mt-4 max-w-[34rem] text-lg leading-7 text-metin" data-testid="birincil-notu">
            {t.reel_donem_notu}
          </p>
          <p className="mt-2 text-govde text-ikincil" data-testid="degisim-ikincil">
            nominal {t.donem.nominal_yuzde != null && !t.donem.yeni_fiyat_yok
              ? <span className="text-metin"><Rakam deger={t.donem.nominal_yuzde} bicim="yuzdeIsaretli" hareket={hareket} /></span>
              : (t.donem.yeni_fiyat_notu ?? t.donem.nominal_notu ?? "—")} · {t.donem.baglam}
          </p>
        </>
      ) : d.yeni_fiyat_yok && !reelSecili ? (
        <>
          <p className="mt-4 max-w-[34rem] text-lg leading-7 text-metin" data-testid="yeni-fiyat-yok">
            {d.yeni_fiyat_notu}
          </p>
          <Baglam d={d} />
        </>
      ) : (
        <>
          <p className="mt-3 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <span className="text-degisim font-semibold tracking-[-0.02em]" data-testid="degisim-birincil">
              <Rakam deger={reelSecili ? d.reel.yuzde : d.nominal_yuzde} bicim="yuzdeIsaretli" hareket={hareket} />
            </span>
            <span className="text-govde text-ikincil" data-testid="degisim-ikincil">
              {ayniNeden ? (
                <>{reelSecili ? "reel · nominal —" : "nominal · reel —"}</>
              ) : reelSecili ? (
                <>reel · nominal <span className="text-metin">
                  <Rakam deger={d.nominal_yuzde} bicim="yuzdeIsaretli" hareket={hareket} /></span></>
              ) : d.reel.yuzde != null ? (
                <>nominal · reel <span className="text-metin">
                  <Rakam deger={d.reel.yuzde} bicim="yuzdeIsaretli" hareket={hareket} /></span></>
              ) : (
                <span data-testid="reel-bekleniyor">nominal · reel: {d.reel.notu ?? "—"}</span>
              )}
            </span>
          </p>
          {/* Birincil rakam yoksa nedeni rakamın hemen altında */}
          {(reelSecili ? d.reel.yuzde : d.nominal_yuzde) == null ? (
            <p className="mt-1 text-etiket text-ikincil" data-testid="birincil-notu">
              {reelSecili ? d.reel.notu : d.nominal_notu}
            </p>
          ) : null}
          <Baglam d={d} />
        </>
      )}
      {selale ? <div className="mt-5"><Selale adimlar={selale} /></div> : null}
      <p className="mt-4 text-etiket text-ikincil">
        {(d ?? t.donem).yontem_kisa}{" "}
        <button type="button" onClick={nasilHesaplanir}
                className="text-metin underline decoration-soluk underline-offset-2 gecis-hizli hover:decoration-metin">
          Nasıl hesaplanır
        </button>
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Grafik ya da zaman şeridi
// ---------------------------------------------------------------------------------------------------------------

function GrafikAlani({ olcu }: { olcu: Olcu }) {
  const sorgu = useQuery({ queryKey: ["aylik-seri"], queryFn: aylikSeriGetir });
  if (sorgu.isPending) return <YukleniyorMesaji metin="Aylık değer yükleniyor." />;
  if (sorgu.isError) return <DurumMesaji hata metin={hataMetni(sorgu.error)} />;
  const veri = sorgu.data;
  const grafikNotu = olcu === "nominal" ? veri.grafik_notu : veri.reel_grafik_notu;
  const baslik = <h2 className={ETIKET}>Aylık değer · ay sonları{olcu === "reel" ? ", reel" : ""}</h2>;
  if (grafikNotu != null || veri.noktalar.length === 0) {
    return (
      <div data-testid="grafik-yerine" className="soluklas">
        {baslik}
        <p className="mt-3 max-w-[40rem] text-govde text-metin">{grafikNotu ?? "Henüz ay sonu noktası yok."}</p>
        {veri.zaman_seridi ? <div className="mt-10"><ZamanSeridi isaretler={veri.zaman_seridi} /></div> : null}
        {olcu === "reel" ? <p className="mt-6 text-etiket text-ikincil">{veri.reel_aciklama}</p> : null}
      </div>
    );
  }
  return (
    <div className="flex h-full flex-col" data-testid="grafik-alani">
      {baslik}
      {/* Ölçü değişince 180 ms soluklaşarak yeniden çizilir (çizim animasyonu yok). Geniş ekranda grafik sol
          sütunun yüksekliğini doldurur (altında boşluk kalmaz); en az 19rem. */}
      <div key={olcu} className="mt-1 flex flex-1 flex-col soluklas-grafik">
        <AylikGrafik veri={veri.noktalar} olcu={olcu} />
      </div>
      <div className="mt-2 space-y-1 text-etiket text-ikincil">
        {veri.yatirilan_notu ? <p data-testid="yatirilan-notu">{veri.yatirilan_notu}</p> : null}
        {veri.yaklasik_notu && !veri.yatirilan_notu ? <p data-testid="grafik-yaklasik-notu">{veri.yaklasik_notu}</p> : null}
        {olcu === "reel" && veri.reel_bekleyen_notu ? (
          <p data-testid="reel-bekleyen-aciklama">Kesik dikey çizgi: TÜFE bekleniyor, {veri.reel_bekleyen_notu}</p>
        ) : null}
        {olcu === "reel" ? <p>{veri.reel_aciklama}</p> : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Dağılım: şerit, strateji ayakları, kovalar (bağlantılı vurgulama)
// ---------------------------------------------------------------------------------------------------------------

interface Vurgu {
  vurgu: string | null;
  vurguDegistir: (anahtar: string | null) => void;
}

/** Bağlantılı vurgulama: satıra gelince ilgili dilim; vurgu = opaklık + ince sol çizgi. */
function vurguSinifi(anahtar: string, vurgu: string | null): string {
  if (vurgu == null) return "border-transparent";
  return vurgu === anahtar ? "border-ikincil" : "border-transparent opacity-45";
}

function AyakCubuguCizimi({ ayak, sira }: { ayak: AyakAgirligi; sira: number }) {
  const giris = useCubukGirisi("ayaklar");
  const c = ayak.cubuk;
  const genislik = (deger: string) => (giris.hazir ? `${deger}%` : "0%");
  const gecikme = giris.gecikme(sira);
  return (
    <div aria-hidden="true" className="relative h-2.5" data-testid={`ayak-cubugu-${ayak.ayak}`}>
      {/* Ölçeğin tamamı: sakin iz */}
      <span className="absolute inset-0 rounded-[2px] bg-yuzey" />
      {/* Hedefin ±5 puanı: soluk nötr bant (renksiz) */}
      <span className="absolute -inset-y-1 rounded-[2px] bg-metin/[0.07]" data-testid="ayak-bandi"
            style={{ left: `${c.bant_bas}%`, width: `${c.bant_genislik}%` }} />
      {c.eksik_bas != null && c.eksik_genislik != null ? (
        // Eksik kısım: 1 px çerçeveli boş alan
        <span className="absolute inset-y-0 rounded-[2px] border border-soluk" data-testid="ayak-eksik"
              style={{ left: `${c.eksik_bas}%`, width: `${c.eksik_genislik}%` }} />
      ) : null}
      <span className={`absolute inset-y-0 left-0 rounded-[2px] gecis-yavas ${ayakZemini(ayak.ayak)}`}
            data-testid="ayak-dolu" style={{ width: genislik(c.dolu_genislik), transitionDelay: gecikme }} />
      {c.fazla_bas != null && c.fazla_genislik != null ? (
        // Hedefi aşan kısım: açık ton
        <span className={`absolute inset-y-0 rounded-r-[2px] opacity-40 gecis-yavas ${ayakZemini(ayak.ayak)}`}
              data-testid="ayak-fazla"
              style={{ left: `${c.fazla_bas}%`, width: genislik(c.fazla_genislik), transitionDelay: gecikme }} />
      ) : null}
      {/* Hedef çizgisi: çubuğun üstüne ve altına taşar */}
      <span className="absolute -inset-y-1.5 w-0.5 bg-metin" data-testid="ayak-hedefi"
            style={{ left: `calc(${c.hedef_konum}% - 1px)` }} />
    </div>
  );
}

const AYAK_IZGARASI = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 sm:grid-cols-[10rem_minmax(0,1fr)_6.5rem]";

function AyakSatiri({ ayak, sira, strateji, logolar, vurgu, vurguDegistir }:
  { ayak: AyakAgirligi; sira: number; strateji: GenelBakisVerisi["strateji"]; logolar: Record<string, string> } & Vurgu) {
  const anahtar = `ayak-${ayak.ayak}`;
  const enEksik = strateji.en_eksik_ayaklar.includes(ayak.ayak);
  return (
    <li data-testid={anahtar} data-vurgu={vurgu === anahtar ? "evet" : undefined}
        onMouseEnter={() => vurguDegistir(anahtar)} onMouseLeave={() => vurguDegistir(null)}
        className={`${AYAK_IZGARASI} gap-y-2 border-l-2 py-3 pl-3 gecis-vurgu ${vurguSinifi(anahtar, vurgu)}`}>
      <span className="flex min-w-0 items-center gap-2 text-govde">
        <AyakIkonu ayak={ayak.ayak} logolar={logolar} />
        <span className="truncate">{ayak.ad}</span>
      </span>
      <span className="text-right text-2xl font-semibold tracking-[-0.01em] sm:col-start-3 sm:row-start-1"
            data-testid="ayak-agirligi">
        {yuzde(ayak.agirlik_yuzde)}
      </span>
      <div className="col-span-2 sm:col-span-1 sm:col-start-2 sm:row-start-1">
        <AyakCubuguCizimi ayak={ayak} sira={sira} />
      </div>
      <p className="col-span-2 flex flex-wrap justify-between gap-x-4 text-etiket text-ikincil sm:col-start-2">
        <span data-testid="ayak-tutari">{ayak.alinmadi ? "henüz alınmadı" : tl(ayak.deger_tl)}</span>
        <span data-testid="hedeften-fark">{puan(ayak.fark_puan)} · {isaretliTl(ayak.fark_tl)}</span>
      </p>
      {enEksik && strateji.en_eksik_ayaklar.length === 1 && strateji.en_eksik_etiketi ? (
        <p className="col-span-2 text-etiket text-metin sm:col-start-2" data-testid="en-eksik">
          {strateji.en_eksik_etiketi}
        </p>
      ) : null}
    </li>
  );
}

function StratejiAyaklari({ veri, logolar, ...v }: { veri: GenelBakisVerisi; logolar: Record<string, string> } & Vurgu) {
  const s = veri.strateji;
  const kova = veri.kovalar.find((k) => k.kod === "STRATEJI");
  return (
    <section aria-labelledby="ayak-baslik" data-testid="strateji-ayaklari">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 id="ayak-baslik" className={BOLUM_BASLIGI}>Strateji ayakları</h2>
        {kova ? <span className="text-2xl font-semibold tracking-[-0.01em]">{tl(kova.deger_tl)}</span> : null}
      </div>
      {s.tanimli ? (
        <p className="mt-1 text-etiket text-ikincil">
          {s.kod} · {s.ad} · başlangıç {uzunTarih(s.baslangic, veri.tarih)}
        </p>
      ) : null}
      {!s.tanimli ? (
        <p className="mt-4 text-govde text-ikincil">Strateji tanımlı değil.</p>
      ) : !s.hesaplandi ? (
        <p className="mt-4 text-govde text-ikincil">
          Ayak ağırlıkları hesaplanamadı: strateji portföyünün değeri bilinmiyor ya da sıfır.
        </p>
      ) : (
        <>
          <ul className="mt-5">
            {s.ayaklar.map((a, i) => (
              <AyakSatiri key={a.ayak} ayak={a} sira={i} strateji={s} logolar={logolar} {...v} />
            ))}
          </ul>
          {/* Eşit en eksik ayaklar: etiket satırlarda tekrar etmez, grubun altında bir kez (adlar API'de) */}
          {s.en_eksik_ayaklar.length > 1 && s.en_eksik_etiketi ? (
            <p className="mt-1 pl-3.5 text-etiket text-metin" data-testid="en-eksik">{s.en_eksik_etiketi}</p>
          ) : null}
          <div className={`${AYAK_IZGARASI} mt-1 pl-3.5`} aria-hidden="true" data-testid="ayak-olcegi">
            <div className="relative col-span-2 h-5 border-t border-ayrac sm:col-span-1 sm:col-start-2">
              {s.olcek_isaretleri.map((o, i) => (
                <span key={o.konum_yuzde}
                      className={`absolute top-1 text-etiket text-soluk
                                  ${i === 0 ? "" : i === s.olcek_isaretleri.length - 1 ? "-translate-x-full" : "-translate-x-1/2"}`}
                      style={{ left: `${o.konum_yuzde}%` }}>
                  {i === 0 ? "0" : yuzde(o.deger_yuzde)}
                </span>
              ))}
            </div>
          </div>
          <p className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 pl-3.5 text-etiket text-ikincil">
            <span className="flex items-center gap-2"><span aria-hidden="true" className="inline-block h-3 w-0.5 bg-metin" />hedef</span>
            <span className="flex items-center gap-2"><span aria-hidden="true" className="inline-block h-2.5 w-4 rounded-[2px] bg-metin/[0.07]" />hedefin ±5 puanı (görsel ölçü, kural değil)</span>
          </p>
        </>
      )}
    </section>
  );
}

function AcilIlerleme({ kova }: { kova: Kova }) {
  const giris = useCubukGirisi("acil");
  if (kova.hedef_tl == null) return <p>Hedef tutarı girilmemiş.</p>;
  if (kova.doluluk_yuzde == null || kova.hedefe_kalan_tl == null || kova.doluluk_cubuk_yuzde == null) {
    return <p>Hedef {tl(kova.hedef_tl)}</p>;
  }
  const doldu = Number(kova.hedefe_kalan_tl) === 0;
  return (
    <>
      <div className="relative mt-2 h-1 w-full max-w-60 overflow-hidden rounded-[2px] bg-yuzey" aria-hidden="true"
           data-testid="acil-cubuk">
        <div className="absolute inset-y-0 left-0 rounded-[2px] bg-kova-acil gecis-yavas"
             style={{ width: giris.hazir ? `${kova.doluluk_cubuk_yuzde}%` : "0%" }} />
      </div>
      <p className="mt-1.5">
        {doldu
          ? `Hedef ${tl(kova.hedef_tl)}: doldu, ${yuzde(kova.doluluk_yuzde)}`
          : `${yuzde(kova.doluluk_yuzde)}, ${tl(kova.hedefe_kalan_tl)} kaldı (hedef ${tl(kova.hedef_tl)})`}
      </p>
    </>
  );
}

function KovaSatiri({ kova, veri, vurgu, vurguDegistir }: { kova: Kova; veri: GenelBakisVerisi } & Vurgu) {
  const anahtar = `kova-${kova.kod}`;
  return (
    <li data-testid={`kova-${kova.kod}`} data-vurgu={vurgu === anahtar ? "evet" : undefined}
        onMouseEnter={() => vurguDegistir(anahtar)} onMouseLeave={() => vurguDegistir(null)}
        className={`border-l-2 py-4 pl-3 gecis-vurgu ${vurguSinifi(anahtar, vurgu)}`}>
      <div className="flex items-baseline justify-between gap-4">
        <h3 className="flex items-center gap-2.5 text-govde"><KovaIkonu kod={kova.kod} />{kova.ad}</h3>
        <span className="text-xl font-semibold tracking-[-0.01em]">{tl(kova.deger_tl)}</span>
      </div>
      <div className="mt-1 space-y-1 pl-7.5 text-etiket text-ikincil">
        {kova.toplam_icindeki_yuzde != null ? <p>Toplam içinde {yuzde(kova.toplam_icindeki_yuzde)}</p> : null}
        {kova.eksik_adlari.length > 0 ? <p>Değeri bilinmeyen hesap: {kova.eksik_adlari.join(", ")}</p> : null}
        {kova.kod === "ACIL" ? <AcilIlerleme kova={kova} /> : null}
        {kova.kod === "DAGITILMAMIS" ? <TamponNotu tampon={veri.tampon} /> : null}
      </div>
    </li>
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

function Dagilim({ veri, logolar }: { veri: GenelBakisVerisi; logolar: Record<string, string> }) {
  const [vurgu, setVurgu] = useState<string | null>(null);
  const v = { vurgu, vurguDegistir: setVurgu };
  return (
    <section aria-labelledby="dagilim-baslik" className="mt-16 sm:mt-20" data-testid="dagilim-bolumu">
      <h2 id="dagilim-baslik" className={BOLUM_BASLIGI}>Dağılım</h2>
      <div className="mt-5">
        <DagilimSeridi kovalar={veri.kovalar} ayaklar={veri.strateji.ayaklar} gruplar={veri.dagilim_gruplari} {...v} />
      </div>
      <div className="mt-12 grid grid-cols-1 gap-x-16 gap-y-12 lg:grid-cols-12">
        <div className="lg:col-span-7"><StratejiAyaklari veri={veri} logolar={logolar} {...v} /></div>
        <ul className="lg:col-span-5 lg:pt-1" aria-label="Strateji dışı kovalar" data-testid="kovalar">
          {veri.kovalar.filter((k) => k.kod !== "STRATEJI").map((k) => (
            <KovaSatiri key={k.kod} kova={k} veri={veri} {...v} />
          ))}
        </ul>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Veri durumu ve Kurallarım
// ---------------------------------------------------------------------------------------------------------------

function VeriDurumu({ veri, logolar }: { veri: GenelBakisVerisi; logolar: Record<string, string> }) {
  const t = veri.tazelik;
  return (
    <section className={CERCEVE} aria-labelledby="veri-baslik" data-testid="veri-durumu">
      <h2 id="veri-baslik" className={BOLUM_BASLIGI}>Veri durumu</h2>
      {veri.uyarilar.length > 0 ? (
        <ul className="mt-4 space-y-1 text-govde">
          {veri.uyarilar.map((u) => (
            <li key={u} className="flex items-start gap-2"><UyariIkonu className="mt-0.5 text-ikincil" />{u}</li>
          ))}
        </ul>
      ) : null}
      <dl className="mt-4 grid grid-cols-[6.5rem_1fr] gap-x-4 gap-y-3 text-govde">
        <dt className="text-etiket leading-5 text-ikincil">Son yedek</dt>
        <dd className="flex items-start gap-2" data-testid="son-yedek">
          {veri.son_yedek.uyari ? <UyariIkonu className="mt-0.5 text-ikincil" /> : null}
          {veri.son_yedek.metin}
        </dd>
        <dt className="text-etiket leading-5 text-ikincil">TÜFE</dt>
        <dd>
          {veri.tufe.son_ay ? `son yayımlanan: ${ay(veri.tufe.son_ay)}` : (veri.tufe.bilgi ?? "veri yok")}
          {veri.tufe.guncel_degil_notu ? (
            <span className="block text-etiket text-ikincil" data-testid="tufe-guncel-degil">
              {veri.tufe.guncel_degil_notu}
            </span>
          ) : null}
        </dd>
        <dt className="text-etiket leading-5 text-ikincil">Fiyatlar</dt>
        <dd data-testid="tazelik">
          {t.satirlar.length === 0
            ? "Fiyatı izlenen varlık yok."
            : t.eski_sayisi === 0
              ? `${t.satirlar.length} fiyat; hiçbiri ${t.esik_gun} günden eski değil.`
              : `${t.satirlar.length} fiyattan ${t.eski_sayisi} tanesi ${t.esik_gun} günden eski.`}
          {t.en_eski_tarih ? <span className="block text-etiket text-ikincil">En eski: {tarih(t.en_eski_tarih)}</span> : null}
          {t.fiyatsiz_adlari.length > 0 ? (
            <span className="block text-etiket text-ikincil">Fiyatı olmayan: {t.fiyatsiz_adlari.join(", ")}</span>
          ) : null}
        </dd>
      </dl>
      <ul className="mt-4 space-y-2 border-t border-ayrac pt-4 text-etiket">
        {t.satirlar.map((s) => (
          <li key={s.varlik} className="flex items-center justify-between gap-4" data-testid={`tazelik-${s.varlik}`}>
            <span className="flex min-w-0 items-center gap-2">
              <VarlikSimgesi varlik={{ varlik: s.varlik, tur: s.tur }} logolar={logolar} />
              <span className="truncate" title={s.ad}>{s.ad}</span>
            </span>
            <span className="shrink-0 text-ikincil">{tazelikEtiketi(s.fiyat)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Kurallarim({ acik, degistir }: { acik: boolean; degistir: (acik: boolean) => void }) {
  const sorgu = useQuery({ queryKey: ["kurallar"], queryFn: kurallarGetir });
  return (
    <section id="kurallarim" className="scroll-mt-20 border-t border-ayrac pt-6" data-testid="kurallarim">
      <h2>
        <button type="button" aria-expanded={acik} aria-controls="kurallarim-icerik" onClick={() => degistir(!acik)}
                className={`group flex w-full items-center gap-2 text-left ${BOLUM_BASLIGI}`}>
          <OkIkonu className={`text-ikincil transition-transform duration-[var(--sure-orta)] ${acik ? "rotate-90" : ""}`} />
          Kurallarım
        </button>
      </h2>
      <div id="kurallarim-icerik" className="acilir-izgara" data-acik={acik ? "evet" : "hayir"} inert={!acik}>
        <div>
          <div className="pt-4">
            {sorgu.isPending ? (
              <YukleniyorMesaji metin="Kurallar yükleniyor." />
            ) : sorgu.isError ? (
              <DurumMesaji hata metin={hataMetni(sorgu.error)} />
            ) : (
              <>
                <ol className="list-decimal space-y-2 pl-5 text-govde marker:text-soluk">
                  {sorgu.data.metinler.map((m) => <li key={m}>{m}</li>)}
                </ol>
                <h3 className={`mt-6 ${ETIKET}`}>Değişim nasıl hesaplanır</h3>
                <p className="mt-1 text-govde" data-testid="degisim-yontemi">{sorgu.data.degisim_yontemi}</p>
                <p className="mt-2 text-govde">{sorgu.data.tufe_kurali}</p>
                <p className="mt-4 text-etiket text-ikincil">{sorgu.data.tavsiye_degil}</p>
              </>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// Sayfa
// ---------------------------------------------------------------------------------------------------------------

export function GenelBakis({ olcu }: { olcu: Olcu }) {
  // null: API'nin varsayılan dönemi (kısa geçmişte "Açılıştan beri")
  const [donem, setDonem] = useState<Donem | null>(null);
  const [kurallarAcik, setKurallarAcik] = useState(false);
  const kaydirilacak = useRef(false);
  const logolar = useLogolar();
  const sorgu = useQuery({
    queryKey: ["genel-bakis", donem ?? "varsayilan"],
    queryFn: () => genelBakisGetir(donem),
    placeholderData: keepPreviousData,
  });

  // Rakam geçişi yalnızca kullanıcı seçimiyle: ölçü değiştiği çizimde açılır (prop değişince durum ayarı), süre ve
  // yeni veri gelince kapanır. Açılışta ve arka plan yenilemesinde düz.
  const [hareket, setHareket] = useState(false);
  const [oncekiOlcu, setOncekiOlcu] = useState(olcu);
  if (oncekiOlcu !== olcu) {
    setOncekiOlcu(olcu);
    setHareket(true);
  }
  useEffect(() => {
    if (!hareket || sorgu.isPlaceholderData) return;
    const zaman = window.setTimeout(() => setHareket(false), HAREKET_SURESI_MS);
    return () => window.clearTimeout(zaman);
  }, [hareket, sorgu.isPlaceholderData, sorgu.data, olcu]);

  // "Nasıl hesaplanır": Kurallarım açılır ve görünür alana kaydırılır
  useEffect(() => {
    if (kurallarAcik && kaydirilacak.current) {
      kaydirilacak.current = false;
      document.getElementById("kurallarim")?.scrollIntoView?.({ block: "start" });
    }
  }, [kurallarAcik]);

  if (sorgu.isPending) return <YukleniyorMesaji metin="Özet yükleniyor." />;
  if (sorgu.isError) return <DurumMesaji hata metin={hataMetni(sorgu.error)} />;
  const veri = sorgu.data;
  if (veri.bos) {
    return (
      <div className="soluklas space-y-6 pt-10">
        <Manset veri={veri} />
        <DurumMesaji metin={BOS_VERITABANI} />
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
    <div className="soluklas pt-8 sm:pt-10">
      <Manset veri={veri} />
      <div className="mt-10 grid grid-cols-1 gap-x-16 gap-y-12 sm:mt-12 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-10 lg:col-span-5">
          <Toplam veri={veri} />
          <Degisim veri={veri} olcu={olcu} hareket={hareket} nasilHesaplanir={nasilHesaplanir}
                   donemDegistir={(d) => { setHareket(true); setDonem(d); }} />
        </div>
        <div className="min-w-0 lg:col-span-7 lg:border-l lg:border-ayrac lg:pl-10">
          <GrafikAlani olcu={olcu} />
        </div>
      </div>
      <Dagilim veri={veri} logolar={logolar} />
      <div className="mt-16 grid grid-cols-1 gap-x-16 gap-y-10 sm:mt-20 lg:grid-cols-12">
        <div className="lg:col-span-7"><VeriDurumu veri={veri} logolar={logolar} /></div>
        <div className="lg:col-span-5"><Kurallarim acik={kurallarAcik} degistir={setKurallarAcik} /></div>
      </div>
    </div>
  );
}
