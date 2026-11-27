import { expect, type Page, test } from "@playwright/test";

/**
 * Uçtan uca test yalnızca uydurma demo verisiyle (baslat.py --demo). Her genişlikte iki sayfa: konsol hatası
 * yok, 127.0.0.1 dışına istek yok, demoda logo isteği yok, yatay taşma yok, açılışta hiçbir animasyon yok
 * (Recharts dahil), klavyeyle gezinme çalışır. Sol menü dikey sekmelerdir; dar ekranda çekmecededir.
 */

function izle(page: Page) {
  const hatalar: string[] = [];
  const disIstekler: string[] = [];
  const logoIstekleri: string[] = [];
  page.on("console", (mesaj) => {
    if (mesaj.type() === "error" || mesaj.type() === "warning") hatalar.push(`${mesaj.type()}: ${mesaj.text()}`);
  });
  page.on("pageerror", (hata) => hatalar.push(hata.message));
  page.on("request", (istek) => {
    const adres = new URL(istek.url());
    if (adres.hostname !== "127.0.0.1") disIstekler.push(istek.url());
    if (adres.pathname.startsWith("/yerel-logolar")) logoIstekleri.push(adres.pathname);
  });
  return { hatalar, disIstekler, logoIstekleri };
}

/** Sayfadaki (gölge DOM'lar dahil) çalışan animasyon ve geçiş sayısı. */
async function animasyonSayisi(page: Page) {
  return page.evaluate(() => {
    let sayi = document.getAnimations().length;
    for (const oge of document.querySelectorAll("*")) {
      if (oge.shadowRoot) sayi += oge.shadowRoot.getAnimations().length;
    }
    return sayi;
  });
}

async function tasmaYok(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth))
    .toBe(false);
}

/** Dar ekranda menü çekmecededir: önce açılır (Esc ile kapandığı da denetlenir). */
async function sayfayaGec(page: Page, ad: string) {
  const menuDugmesi = page.locator("button[aria-controls='ana-menu']");
  if (await menuDugmesi.isVisible()) {
    await menuDugmesi.click();
    await expect(menuDugmesi).toHaveAttribute("aria-expanded", "true");
    await page.keyboard.press("Escape");
    await expect(menuDugmesi).toHaveAttribute("aria-expanded", "false");
    await expect(menuDugmesi).toBeFocused();
    await menuDugmesi.click();
    await page.getByRole("tab", { name: ad }).click();
    // Seçimden sonra çekmece kapanır ve odak menü düğmesine döner (gizlenen sekmede kalmaz)
    await expect(menuDugmesi).toHaveAttribute("aria-expanded", "false");
    await expect(menuDugmesi).toBeFocused();
    return;
  }
  await page.getByRole("tab", { name: ad }).click();
}

test("demo verisi: API gerçek veriye bağlı değil, logo yok", async ({ page }) => {
  const saglik = await page.request.get("/api/saglik");
  expect(await saglik.json()).toMatchObject({ demo: true, salt_okuma: true, veritabani: "hazir" });
  expect(await (await page.request.get("/api/logolar")).json()).toEqual({ dosyalar: {} });
});

for (const genislik of [1440, 1280, 390]) {
  test(`Genel Bakış ve Varlıklar (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const { hatalar, disIstekler, logoIstekleri } = izle(page);

    await page.goto("/");
    // Dar ekranda menü kapalı çekmecededir (gizli); seçili sekme yine Genel Bakış
    await expect(page.getByRole("tab", { name: "Genel Bakış", includeHidden: true }))
      .toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("durum-satiri")).toContainText("salt okuma");
    await expect(page.getByTestId("durum-satiri")).toContainText("DEMO");
    await expect(page.getByTestId("ana-mesaj")).not.toBeEmpty();
    await expect(page.getByTestId("toplam-deger")).toBeVisible();
    // İki çizgi: toplam varlık ve yatırılan para
    await expect(page.locator(".recharts-line-curve")).toHaveCount(2);
    await expect(page.getByTestId("dagilim-cubugu")).toBeVisible();
    await page.waitForLoadState("networkidle");

    // Açılışta animasyon yok: NumberFlow düz, Recharts çizgileri kesik çizgi animasyonsuz
    expect(await animasyonSayisi(page)).toBe(0);
    for (const cizgi of await page.locator(".recharts-line-curve").all()) {
      await expect(cizgi).not.toHaveAttribute("stroke-dasharray", /.+/);
    }
    // Bugünkü (ay içi) nokta içi boş; son değer çizginin ucunda
    await expect(page.locator("circle[data-ozel='evet']").first()).toBeAttached();
    // Demo tutarları güne bağlı: biçim denetlenir
    await expect(page.getByTestId("son-deger-etiketi")).toHaveText(/^₺\d{1,3}(\.\d{3})*,\d{2}$/);
    await tasmaYok(page);

    await sayfayaGec(page, "Varlıklar");
    // Dar ekranda seçimden sonra çekmece kapanır
    await expect(page.getByRole("tab", { name: "Varlıklar", includeHidden: true }))
      .toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByTestId("fiyat-etiketi").first()).toBeAttached();
    await expect(page.locator("[data-testid^='rozet-']").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await tasmaYok(page);

    expect(hatalar).toEqual([]);
    expect(disIstekler).toEqual([]);
    expect(logoIstekleri).toEqual([]);
  });
}

test("reel: TÜFE'si yayımlanmış son aya bağlanır, yayımlanmamış nokta çizilmez", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar } = izle(page);
  await page.goto("/");
  await expect(page.getByTestId("reel-bekleniyor")).toContainText("reel: ");
  await page.getByRole("button", { name: "Reel" }).click();
  await expect(page.getByTestId("degisim-basligi")).toContainText("TÜFE'si yayımlanmış son ay");
  await expect(page.getByTestId("degisim-ikincil")).toContainText("nominal");
  await expect(page.getByTestId("reel-bekleyen-aciklama")).toContainText("TÜFE bekleniyor:");
  await expect(page.getByTestId("tutarlar-nominal")).toBeVisible();
  await expect(page.getByTestId("aylik-grafik").getByText("TÜFE bekleniyor", { exact: true })).toBeVisible();
  expect(hatalar).toEqual([]);
});

test("klavyeyle gezinme: menü sekmeleri, seçiciler, açılır satır", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar } = izle(page);
  await page.goto("/");
  await expect(page.getByTestId("toplam-deger")).toBeVisible();

  // Dikey menü sekmeleri: ok tuşlarıyla geçiş (Radix)
  const genel = page.getByRole("tab", { name: "Genel Bakış" });
  await genel.focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("tab", { name: "Varlıklar" })).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowUp");
  await expect(genel).toHaveAttribute("aria-selected", "true");

  // Tab sırası: sekme → sekme paneli (Radix deseni) → dönem seçicileri; Enter seçer
  await page.keyboard.press("Tab");
  await expect(page.getByRole("tabpanel")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Ay", exact: true })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Çeyrek" })).toHaveAttribute("aria-pressed", "true");

  // Varlıklar: çok hesaplı satır Enter ile açılır
  await page.getByRole("tab", { name: "Varlıklar" }).click();
  const tetik = page.getByRole("button", { name: /Türk lirası/ });
  await expect(tetik).toHaveAttribute("aria-expanded", "false");
  await tetik.focus();
  await page.keyboard.press("Enter");
  await expect(tetik).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("satir-vadesiz")).toBeVisible();
  expect(hatalar).toEqual([]);
});

test("hareket azaltılmışken seçim değişse de animasyon yok", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByTestId("toplam-deger")).toBeVisible();
  await page.getByRole("button", { name: "Yıl" }).click();
  await page.waitForLoadState("networkidle");
  await expect(page.getByTestId("degisim-basligi")).toContainText("Bu yıl");
  await page.getByRole("button", { name: "Reel" }).click();
  expect(await animasyonSayisi(page)).toBe(0);
});
