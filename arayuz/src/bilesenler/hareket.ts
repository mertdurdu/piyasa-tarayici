/**
 * Hareket kuralları (tasarım turu 4). Her hareket bir değişimi açıklar; yalnızca CSS ve yerleşik View Transitions.
 * 1. Segment göstergeleri kayar (--sure-orta).
 * 2. Sekme geçişi: document.startViewTransition varsa 160 ms çapraz soluklaşma, yoksa düz (gecisle).
 * 3. Çubuklar oturumdaki İLK açılışta 0'dan büyür (--sure-yavas, sıralı gecikme en çok 40 ms adımla); sonra
 *    yalnızca değer değişince eski değerden yeniye (useCubukGirisi).
 * 4. Rakamlar (NumberFlow) yalnızca kullanıcı ölçü ya da dönem değiştirince; açılışta düz.
 * prefers-reduced-motion hepsini kapatır: CSS süreleri index.css'te sıfırlanır, burada çubuklar ilk çizimde
 * yerinde, View Transition atlanır, NumberFlow düz.
 */
import { useEffect, useState, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

const SORGU = "(prefers-reduced-motion: reduce)";

function medya(): MediaQueryList | null {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(SORGU) : null;
}

export function hareketAzaltilmisMi(): boolean {
  return medya()?.matches ?? false;
}

function abone(geriCagir: () => void): () => void {
  const m = medya();
  if (!m) return () => {};
  m.addEventListener("change", geriCagir);
  return () => m.removeEventListener("change", geriCagir);
}

export function useHareketAzaltilmis(): boolean {
  return useSyncExternalStore(abone, hareketAzaltilmisMi, () => false);
}

/** Rakam geçişinin süresi: bu süre sonunda izin kalkar (arka plan yenilemesi düz kalır). */
export const HAREKET_SURESI_MS = 1200;

/** Çubuk girişinde sıralı gecikme adımı ve en çok kaç öğeye uygulandığı */
export const SIRA_ADIMI_MS = 40;
const SIRA_EN_COK = 6;
const YAVAS_MS = 360;

// Oturumda girişi oynatılmış çubuk grupları (sayfa yenilenince sıfırlanır; localStorage yok)
const oynatilanlar = new Set<string>();

/** Yalnızca testler için: oturum belleğini sıfırlar. */
export function girisBelleginiSifirla(): void {
  oynatilanlar.clear();
}

export interface CubukGirisi {
  /** false: çubuklar 0 genişlikte çizilir (ilk kare); true: gerçek genişlik */
  hazir: boolean;
  /** Sıralı gecikme yalnızca giriş sürerken; sonra değer değişimleri hep birlikte */
  gecikme: (sira: number) => string | undefined;
}

/**
 * Oturumdaki ilk açılışta çubuk grubunun 0'dan büyümesi. İlk çizimde hazir=false (genişlik 0), iki kare sonra
 * true (CSS geçişi gerçek genişliğe taşır). Aynı grup oturumda yeniden açılırsa (sekme dönüşü) ya da hareket
 * azaltılmışsa ilk çizimden itibaren hazir=true.
 */
export function useCubukGirisi(anahtar: string): CubukGirisi {
  const azaltilmis = useHareketAzaltilmis();
  const [hazir, setHazir] = useState(() => azaltilmis || oynatilanlar.has(anahtar));
  const [suruyor, setSuruyor] = useState(false);
  useEffect(() => {
    if (hazir) return;
    let ikinci = 0;
    const ilk = requestAnimationFrame(() => {
      ikinci = requestAnimationFrame(() => {
        oynatilanlar.add(anahtar);
        setSuruyor(true);
        setHazir(true);
      });
    });
    return () => {
      cancelAnimationFrame(ilk);
      cancelAnimationFrame(ikinci);
    };
  }, [hazir, anahtar]);
  useEffect(() => {
    if (!suruyor) return;
    const zaman = window.setTimeout(() => setSuruyor(false), YAVAS_MS + SIRA_ADIMI_MS * SIRA_EN_COK);
    return () => window.clearTimeout(zaman);
  }, [suruyor]);
  return {
    hazir,
    gecikme: (sira) => (suruyor ? `${Math.min(sira, SIRA_EN_COK) * SIRA_ADIMI_MS}ms` : undefined),
  };
}

interface Gecis {
  ready?: Promise<unknown>;
  finished?: Promise<unknown>;
  updateCallbackDone?: Promise<unknown>;
}
type GecisBelgesi = Document & { startViewTransition?: (geriCagir: () => void) => Gecis | undefined };

/**
 * Sekme geçişi: tarayıcıda View Transitions varsa ve hareket azaltılmamışsa durum değişikliği geçiş içinde
 * (flushSync ile eşzamanlı) uygulanır; yoksa düz. CSS: index.css .gecis-icerik.
 */
export function gecisle(uygula: () => void): void {
  const belge = typeof document !== "undefined" ? (document as GecisBelgesi) : null;
  if (!belge || typeof belge.startViewTransition !== "function" || hareketAzaltilmisMi()) {
    uygula();
    return;
  }
  const gecis = belge.startViewTransition(() => {
    flushSync(uygula);
  });
  // Yeni geçiş öncekini atlarsa söz reddedilir; durum yine uygulanır (hata değil, konsola düşmesin)
  for (const soz of [gecis?.ready, gecis?.finished, gecis?.updateCallbackDone]) void soz?.catch(() => {});
}
