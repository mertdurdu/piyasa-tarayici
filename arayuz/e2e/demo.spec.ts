import { expect, type Page, test } from "@playwright/test";

/**
 * Uçtan uca test yalnızca uydurma demo verisiyle (baslat.py --demo). Her genişlikte iki sayfa: konsol hatası
 * yok, 127.0.0.1 dışına istek yok (fontlar dahil), demoda logo isteği yok, yatay taşma yok, html ve body zemini
 * koyu, içerik en fazla 1600 px, açılışta hiçbir animasyon yok (Recharts dahil), klavyeyle gezinme çalışır.
 * Sol menü dikey sekmelerdir; dar ekranda çekmecededir.
 */

const ZEMIN = "rgb(11, 15, 20)";

function izle(page: Page) {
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

/** html ve body zemini koyu token (pencere ne kadar geniş olursa olsun açık şerit yok); içerik ≤ 1600 px. */
async function zeminVeGenislik(page: Page) {
  const olcu = await page.evaluate(() => ({
    html: getComputedStyle(document.documentElement).backgroundColor,
    body: getComputedStyle(document.body).backgroundColor,
    icerik: document.querySelector("main")?.getBoundingClientRect().width ?? 0,
  }));
  expect(olcu.html).toBe(ZEMIN);
  expect(olcu.body).toBe(ZEMIN);
  expect(olcu.icerik).toBeLessThanOrEqual(1600);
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

for (const genislik of [1440, 1280, 1920, 2560, 390]) {
  test(`Genel Bakış ve Varlıklar (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const { hatalar, disIstekler, logoIstekleri, fontIstekleri } = izle(page);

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
    // Dağılım çubuğu: dar ekranda etiket satırı gizli, çubuk görünür; genişte geniş dilimin etiketi yazılı,
    // dar dilimin (Plan dışı) etiketi yazılmaz
    await expect(page.getByTestId("dagilim-cubugu")).toBeVisible();
    if (genislik < 640) {
      await expect(page.getByTestId("dagilim-etiketleri")).toBeHidden();
    } else {
      await expect(page.getByTestId("etiket-kova-ACIL")).toHaveAttribute("data-gizli", "hayir");
      await expect(page.getByTestId("etiket-kova-PLAN_DISI")).toHaveAttribute("data-gizli", "evet");
    }
    // Başlık yazı tipi yerel dosyadan yüklendi (font isteği yalnızca 127.0.0.1)
    expect(await page.evaluate(async () => {
      await document.fonts.ready;
      const aile = getComputedStyle(document.querySelector("#dagilim-baslik")!).fontFamily.split(",")[0]!.trim()
        .replace(/"/g, "");
      return [...document.fonts].some((f) => f.family.replace(/"/g, "") === aile && f.status === "loaded");
    })).toBe(true);
    expect(fontIstekleri.length).toBeGreaterThan(0);
    await zeminVeGenislik(page);
    await tasmaYok(page);

    await sayfayaGec(page, "Varlıklar");
    // Dar ekranda seçimden sonra çekmece kapanır
    await expect(page.getByRole("tab", { name: "Varlıklar", includeHidden: true }))
      .toHaveAttribute("aria-selected", "true");
    await expect(page.getByRole("table")).toBeVisible();
    await expect(page.getByTestId("fiyat-etiketi").first()).toBeAttached();
    await expect(page.locator("[data-testid^='rozet-']").first()).toBeVisible();
    // Bakiyesi sıfır hesap (demoda borsa_tl) gösterilmez; Türk lirasının kalan tek hesabı satırla birleşir
    await expect(page.getByTestId("hesap-borsa_tl")).toHaveCount(0);
    await expect(page.getByTestId("satir-borsa_tl")).toHaveCount(0);
    await expect(page.getByTestId("hesap-vadesiz")).toBeAttached();
    await expect(page.getByTestId("tablo-notu")).toContainText("Bakiyesi sıfır hesaplar gösterilmez.");
    await page.waitForLoadState("networkidle");
    await zeminVeGenislik(page);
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

  // Dağılım çubuğu: tek Tab durağı, ok tuşları dilimler arasında gezer, odakta ipucu
  const ilkDilim = page.getByTestId("dagilim-cubugu").getByRole("img").first();
  await ilkDilim.focus();
  await expect(page.getByTestId("dagilim-ipucu")).toBeVisible();
  await page.keyboard.press("ArrowRight");
  const ikinci = page.getByTestId("dagilim-cubugu").getByRole("img").nth(1);
  await expect(ikinci).toBeFocused();
  await expect(page.getByTestId("dagilim-ipucu")).toContainText("Toplam içinde");
  await page.keyboard.press("End");
  await expect(page.getByTestId("dilim-kova-PLAN_DISI")).toBeFocused();
  await expect(page.getByTestId("dagilim-ipucu")).toContainText("Plan dışı");

  // Varlıklar: kova satırı Enter ile kapanır ve açılır (demoda çok hesaplı görünür varlık yok: borsa_tl sıfır)
  await page.getByRole("tab", { name: "Varlıklar" }).click();
  const tetik = page.getByRole("button", { name: /Plan dışı/ });
  await expect(tetik).toHaveAttribute("aria-expanded", "true");
  await tetik.focus();
  await page.keyboard.press("Enter");
  await expect(tetik).toHaveAttribute("aria-expanded", "false");
  await expect(page.getByTestId("satir-BTC")).toBeHidden();
  await page.keyboard.press("Enter");
  await expect(tetik).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByTestId("satir-BTC")).toBeVisible();
  expect(hatalar).toEqual([]);
});

test("hareket azaltılmışken seçim değişse de animasyon yok", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByTestId("toplam-deger")).toBeVisible();
  await page.getByRole("button", { name: "Yıl" }).click();
  await page.waitForLoadState("networkidle");
  // Mart'tan itibaren demo bu yılın ilk iş gününde başlar: yıl başında değer yok, değişim açılıştan bu yana
  // (Parça 2b). Ocak ve Şubat'ta demo geçen yıl başlar ve başlık "Bu yıl" olur.
  await expect(page.getByTestId("degisim-basligi")).toContainText(/Bu yıl|Açılıştan bu yana/);
  await page.getByRole("button", { name: "Reel" }).click();
  expect(await animasyonSayisi(page)).toBe(0);
});
