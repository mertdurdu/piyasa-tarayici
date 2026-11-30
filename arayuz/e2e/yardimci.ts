/** Uçtan uca test yardımcıları (yalnızca demo verisiyle). */
import { expect, type Page } from "@playwright/test";

export function izle(page: Page) {
  const hatalar: string[] = [];
  const disIstekler: string[] = [];
  const logoIstekleri: string[] = [];
  const fontIstekleri: string[] = [];
  page.on("console", (mesaj) => {
    if (mesaj.type() === "error" || mesaj.type() === "warning") hatalar.push(`${mesaj.type()}: ${mesaj.text()}`);
  });
  page.on("pageerror", (hata) => hatalar.push(hata.message));
  page.on("request", (istek) => {
    const adres = new URL(istek.url());
    if (adres.hostname !== "127.0.0.1") disIstekler.push(istek.url());
    if (adres.pathname.startsWith("/yerel-logolar")) logoIstekleri.push(adres.pathname);
    if (istek.resourceType() === "font") fontIstekleri.push(istek.url());
  });
  return { hatalar, disIstekler, logoIstekleri, fontIstekleri };
}

export async function tasmaYok(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth))
    .toBe(false);
}

/**
 * Görünen metinde ham kod yok: hesap, kurum, ayak, kova ve fon/kripto dışı varlık kodları API'den toplanır
 * (fon ve kripto kodu piyasa sembolüdür). Türkçe sözcükle aynı kod (ör. "vadesiz") denetlenemez.
 */
export async function hamKodYok(page: Page) {
  const v = await (await page.request.get("/api/varliklar")).json() as {
    kovalar: { kod: string; ayaklar: { ayak: string | null; varliklar: { varlik: string; tur: string;
      hesaplar: { kod: string; kurum: string }[] }[] }[] }[];
  };
  const kodlar = new Set<string>(["STRATEJI", "ACIL", "DAGITILMAMIS", "PLAN_DISI", "gram_altin", "sp500", "bist100",
    "tl_mevduat"]);
  for (const k of v.kovalar) {
    for (const a of k.ayaklar) {
      for (const va of a.varliklar) {
        if (!["fon", "kripto", "tl"].includes(va.tur)) kodlar.add(va.varlik);
        for (const h of va.hesaplar) { kodlar.add(h.kod); kodlar.add(h.kurum); }
      }
    }
  }
  for (const sozcuk of ["vadesiz", "hesap", "altin"]) kodlar.delete(sozcuk);
  const metin = await page.evaluate(() => document.body.innerText);
  const bulunan = [...kodlar].filter((k) => new RegExp(`(^|[^\\p{L}\\d_])${k}([^\\p{L}\\d_]|$)`, "u").test(metin));
  expect(bulunan).toEqual([]);
}
