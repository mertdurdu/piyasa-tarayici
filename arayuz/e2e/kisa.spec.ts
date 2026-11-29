import { expect, type Page, test } from "@playwright/test";

/**
 * Kısa geçmişli demo (baslat.py --demo --senaryo kisa; playwright.kisa.config.ts). İlk gerçek açılışın durumu:
 * açılış 15 gün önce, ay sonu noktası en fazla bir, bir varlığın fiyatı yok (toplam bilinmiyor), gümüşün fiyatı
 * 35 günden eski, acil kovasında vadeli katılma hesabı ve iki boş hesap. Her genişlikte: konsol hatası yok,
 * 127.0.0.1 dışına istek yok, yatay taşma yok; grafik yerine API'nin cümlesi (tek noktalı çizgi ya da boş eksen yok).
 */

function izle(page: Page) {
  const hatalar: string[] = [];
  const disIstekler: string[] = [];
  page.on("console", (mesaj) => {
    if (mesaj.type() === "error" || mesaj.type() === "warning") hatalar.push(`${mesaj.type()}: ${mesaj.text()}`);
  });
  page.on("pageerror", (hata) => hatalar.push(hata.message));
  page.on("request", (istek) => {
    if (new URL(istek.url()).hostname !== "127.0.0.1") disIstekler.push(istek.url());
  });
  return { hatalar, disIstekler };
}

async function tasmaYok(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth))
    .toBe(false);
}

async function sayfayaGec(page: Page, ad: string) {
  const menuDugmesi = page.locator("button[aria-controls='ana-menu']");
  if (await menuDugmesi.isVisible()) await menuDugmesi.click();
  await page.getByRole("tab", { name: ad }).click();
}

for (const genislik of [1440, 390]) {
  test(`kısa geçmiş: Genel Bakış ve Varlıklar (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const { hatalar, disIstekler } = izle(page);
    await page.goto("/");
    await expect(page.getByTestId("durum-satiri")).toContainText("DEMO");

    // Toplam bilinmiyor (fiyatı olmayan hesap): rakam yerine "—" ve neden
    await expect(page.getByTestId("ana-mesaj")).toContainText("Değeri bilinmeyen hesap var");
    await expect(page.getByTestId("toplam-kart")).toContainText("coin_c");
    // Açılış bugünden 15 gün önce: ayın 16'sından itibaren aynı ayda (dönem başında değer yok, "Açılıştan bu
    // yana" ve kapsam notu), ayın ilk 15 gününde önceki ayda (normal "Bu ay" dönemi). İki durumda da tutarlı olmalı.
    const baslik = page.getByTestId("degisim-basligi");
    await expect(baslik).toContainText(/Bu ay|Açılıştan bu yana/);
    if ((await baslik.textContent())?.includes("Açılıştan bu yana")) {
      await expect(page.getByTestId("kapsam-notu")).toContainText("Dönem başında");
    } else {
      await expect(page.getByTestId("kapsam-notu")).toHaveCount(0);
    }
    // Grafik çizilmez: API'nin cümlesi, Recharts yok
    await expect(page.getByTestId("grafik-yerine")).toBeVisible();
    await expect(page.getByTestId("aylik-grafik")).toHaveCount(0);
    await page.getByRole("button", { name: "Reel" }).click();
    await expect(page.getByTestId("grafik-yerine")).toBeVisible();
    await expect(page.getByTestId("aylik-grafik")).toHaveCount(0);
    // Veri durumu: eski fiyat ve fiyatı olmayan varlık görünür
    await expect(page.getByTestId("tazelik")).toContainText("Fiyatı olmayan: COINC");
    await page.waitForLoadState("networkidle");
    await tasmaYok(page);

    await sayfayaGec(page, "Varlıklar");
    await expect(page.getByRole("table")).toBeVisible();
    // Boş acil hesapları gizli; vadeli katılma hesabı vade alt satırıyla
    await expect(page.getByTestId("hesap-acil_bos_a")).toHaveCount(0);
    await expect(page.getByTestId("hesap-acil_bos_b")).toHaveCount(0);
    await expect(page.getByTestId("vade-notu")).toContainText(/^vade \d{2}\.\d{2} · beklenen kâr payı ₺/);
    // Gümüş: kendi renginde külçe ikonu; fiyatı eski
    await expect(page.getByTestId("tur-gram_gumus")).toHaveClass(/text-gumus/);
    await expect(page.getByTestId("varlik-gram_gumus")).toContainText("eski");
    // Fiyatı olmayan coin: değer yerine neden
    await expect(page.getByTestId("varlik-COINC").getByTestId("deger-notu")).toContainText("Fiyat yok");
    // ₺1'in altındaki coin fiyatı 4 anlamlı basamak ("₺0" değil); açılış bakiyesinin maliyeti "bilinmiyor"
    // (₺0,00 değil). Fiyat ve maliyet sütunları yalnızca geniş ekranda.
    if (genislik >= 768) {
      const coinB = page.getByTestId("varlik-COINB");
      await expect(coinB).toContainText(/₺0,\d{4}/);
      await expect(coinB.getByTestId("maliyet-bilinmiyor")).toHaveText("bilinmiyor");
      await expect(coinB).not.toContainText("₺0,00");
    }
    await expect(page.getByTestId("tablo-notu")).toContainText("Beklenen kâr payı yalnızca bilgidir");
    await page.waitForLoadState("networkidle");
    await tasmaYok(page);

    expect(hatalar).toEqual([]);
    expect(disIstekler).toEqual([]);
  });
}
