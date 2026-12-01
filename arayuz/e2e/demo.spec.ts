import { expect, type Page, test } from "@playwright/test";

import { hamKodYok, izle, tasmaYok } from "./yardimci";

/**
 * Uçtan uca test yalnızca uydurma demo verisiyle (baslat.py --demo). Tasarım turu 4: üst çubuk (hap sekmeler,
 * Nominal | Reel), URL hash, ilk ekran, ölçekli şelale, dağılım şeridi ve bağlantılı vurgulama, okuma satırı.
 * Her genişlikte: konsol hatası yok (CSP ihlali dahil), 127.0.0.1 dışına istek yok (fontlar dahil), yatay taşma
 * yok, html ve body zemini koyu, içerik en fazla 1440 px, görünen metinde ham kod yok.
 */

const ZEMIN = "rgb(11, 15, 20)";

async function zeminVeGenislik(page: Page) {
  const olcu = await page.evaluate(() => ({
    html: getComputedStyle(document.documentElement).backgroundColor,
    body: getComputedStyle(document.body).backgroundColor,
    icerik: document.querySelector("main")?.getBoundingClientRect().width ?? 0,
  }));
  expect(olcu.html).toBe(ZEMIN);
  expect(olcu.body).toBe(ZEMIN);
  expect(olcu.icerik).toBeLessThanOrEqual(1440);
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

async function sayfayaGec(page: Page, ad: string) {
  await page.getByRole("tab", { name: ad }).click();
  await expect(page.getByRole("tab", { name: ad })).toHaveAttribute("aria-selected", "true");
}

test("demo verisi: API gerçek veriye bağlı değil, logo yok", async ({ page }) => {
  const saglik = await page.request.get("/api/saglik");
  expect(await saglik.json()).toMatchObject({ demo: true, salt_okuma: true, veritabani: "hazir" });
  expect(await (await page.request.get("/api/logolar")).json()).toEqual({ dosyalar: {} });
});

for (const genislik of [1440, 1280, 1920, 390]) {
  test(`Genel Bakış ve Varlıklar (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const { hatalar, disIstekler, logoIstekleri, fontIstekleri } = izle(page);

    await page.goto("/");
    await expect(page.getByRole("tab", { name: "Genel Bakış" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("durum-satiri")).toContainText("salt okuma");
    await expect(page.getByTestId("durum-satiri")).toContainText("DEMO");
    await expect(page.getByTestId("manset")).not.toBeEmpty();
    await expect(page.getByTestId("toplam-deger")).toBeVisible();
    await expect(page.getByTestId("selale")).toBeVisible();
    // İki çizgi: toplam varlık (düz) ve yatırılan para (kesik); çizim animasyonu yok
    await expect(page.locator(".recharts-line-curve")).toHaveCount(2);
    await expect(page.getByTestId("uc-etiketi-toplam")).toHaveText("Toplam varlık");
    await expect(page.getByTestId("uc-etiketi-yatirilan")).toHaveText("Yatırılan para");
    await expect(page.getByTestId("okuma-satiri")).toContainText(/\(bugün\)Toplam varlık ₺\d{1,3}(\.\d{3})*,\d{2}/);
    await expect(page.getByTestId("dagilim-seridi")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(800);

    // Açılış hareketi bittikten sonra çalışan animasyon yok; rakamlar (NumberFlow) açılışta düz
    expect(await animasyonSayisi(page)).toBe(0);

    if (genislik === 1440) {
      // İlk ekran: toplam, değişim ve grafik 900 px içinde
      for (const id of ["toplam-deger", "degisim-birincil", "aylik-grafik"]) {
        const kutu = await page.getByTestId(id).boundingBox();
        expect(kutu, id).not.toBeNull();
        expect(kutu!.y + kutu!.height, id).toBeLessThanOrEqual(900);
      }
    }
    if (genislik >= 1280) {
      // Grafik sütunu sol sütunla hizalı: grafik alanı sütunun altına kadar iner (altında boşluk yok)
      const fark = await page.getByTestId("grafik-alani").evaluate((o) =>
        o.parentElement!.getBoundingClientRect().bottom - o.getBoundingClientRect().bottom);
      expect(Math.abs(fark)).toBeLessThanOrEqual(1);
      const grafikAlti = await page.getByTestId("aylik-grafik").evaluate((o) =>
        o.closest("[data-testid='grafik-alani']")!.getBoundingClientRect().bottom - o.getBoundingClientRect().bottom);
      expect(grafikAlti).toBeLessThanOrEqual(80);
    }
    // Olağan bilgi manşeti tam boy
    await expect(page.getByTestId("manset")).toHaveAttribute("data-tur", "bilgi");
    if (genislik < 640) {
      // Dar ekran: üst çubuk yapışkan değil; dokunma hedefleri ≥ 40 px
      expect(await page.getByTestId("ust-cubuk").evaluate((o) => getComputedStyle(o).position)).toBe("static");
      for (const hedef of [page.getByRole("tab", { name: "Varlıklar" }), page.getByRole("radio", { name: "Reel" }),
        page.getByRole("radio", { name: "Çeyrek" })]) {
        expect((await hedef.boundingBox())!.height).toBeGreaterThanOrEqual(40);
      }
      await expect(page.getByTestId("dagilim-adlari")).toBeHidden();
    } else {
      expect(await page.getByTestId("ust-cubuk").evaluate((o) => getComputedStyle(o).position)).toBe("sticky");
      await expect(page.getByTestId("ust-cubuk")).toHaveAttribute("data-kaydirildi", "hayir");
      await page.mouse.wheel(0, 1200);
      await expect(page.getByTestId("ust-cubuk")).toHaveAttribute("data-kaydirildi", "evet");
      await page.mouse.wheel(0, -5000);
      await expect(page.getByTestId("ust-cubuk")).toHaveAttribute("data-kaydirildi", "hayir");
      // Geniş dilimde yüzde içinde yazılı, dar dilimde (plan dışı) yazılmaz
      await expect(page.getByTestId("dilim-kova-ACIL").locator("[data-etiket]")).toHaveAttribute("data-gizli", "hayir");
      await expect(page.getByTestId("dilim-kova-PLAN_DISI").locator("[data-etiket]")).toHaveAttribute("data-gizli", "evet");
    }
    // Başlık yazı tipi yerel dosyadan yüklendi
    expect(await page.evaluate(async () => {
      await document.fonts.ready;
      const aile = getComputedStyle(document.querySelector("#dagilim-baslik")!).fontFamily.split(",")[0]!.trim()
        .replace(/"/g, "");
      return [...document.fonts].some((f) => f.family.replace(/"/g, "") === aile && f.status === "loaded");
    })).toBe(true);
    expect(fontIstekleri.length).toBeGreaterThan(0);
    await zeminVeGenislik(page);
    await tasmaYok(page);
    await hamKodYok(page);

    await sayfayaGec(page, "Varlıklar");
    expect(page.url()).toContain("#/varliklar");
    // V-C: tablo yok; kova bölümleri, maliyet → bugün çubukları, sayfa başında maliyet özeti
    await expect(page.getByTestId("kova-STRATEJI")).toBeVisible();
    await expect(page.getByRole("table")).toHaveCount(0);
    await expect(page.getByTestId("varlik-toplam-deger").locator(".sr-only")).toHaveText(/^₺\d{1,3}(\.\d{3})*,\d{2}$/);
    await expect(page.getByTestId("maliyet-ozeti")).toContainText(/^Toplam maliyet ₺/);
    await expect(page.getByTestId("maliyet-kapsami")).toContainText("Kapsam: maliyeti bilinen 4 kalem");
    await expect(page.getByTestId("varlik-DZE").getByTestId("maliyet-cubugu")).toHaveAttribute("data-yon", "kar");
    await expect(page.getByTestId("varlik-BTC").getByTestId("maliyet-cubugu")).toHaveAttribute("data-yon", "zarar");
    await expect(page.getByTestId("varlik-BTC").getByTestId("maliyet-zarar")).toBeVisible();
    await expect(page.getByTestId("kova-ACIL").getByTestId("maliyet-farki-notu")).toHaveText("maliyet farkı yok (TL)");
    // Logo yokken kurum rozeti satırlarda tekrar etmez
    await expect(page.locator("[data-testid^='rozet-']")).toHaveCount(0);
    await expect(page.getByTestId("hesap-borsa_tl")).toHaveCount(0);
    await expect(page.getByTestId("hesap-vadesiz")).toBeAttached();
    await expect(page.getByTestId("sayfa-notu")).toContainText("Bakiyesi sıfır hesaplar gösterilmez.");
    if (genislik >= 640) {
      // Geniş ekranda fon adı kesilmez (tam ad); dar ekranda tek satıra kısalır, tam ad title'da
      const ad = page.getByTestId("varlik-DZE").getByTestId("varlik-ikinci-ad");
      await expect(ad).toHaveText("Deniz Portföy BIST 100 Endeksi Hisse Senedi Fonu");
      expect(await ad.evaluate((o) => o.scrollWidth <= o.clientWidth)).toBe(true);
    }
    await page.waitForLoadState("networkidle");
    await zeminVeGenislik(page);
    await tasmaYok(page);
    await hamKodYok(page);

    expect(hatalar).toEqual([]);
    expect(disIstekler).toEqual([]);
    expect(logoIstekleri).toEqual([]);
  });
}

test("reel: değişim, şelale ve grafik değişir; toplam ve dağılım değişmez; not üst çubukta", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar } = izle(page);
  await page.goto("/");
  await expect(page.getByTestId("reel-bekleniyor")).toContainText("reel: ");
  const once = {
    toplam: await page.getByTestId("toplam-deger").innerText(),
    serit: await page.getByTestId("dagilim-seridi").innerHTML(),
    ayak: await page.getByTestId("strateji-ayaklari").innerText(),
  };
  await page.getByRole("radio", { name: "Reel" }).click();
  expect(page.url()).toContain("#/?olcu=reel");
  await expect(page.getByTestId("reel-olcu-notu")).toHaveText(/^[A-ZÇĞİÖŞÜ][a-zçğıöşü]+ \d{4} TL'siyle$/);
  await expect(page.getByTestId("degisim-ikincil")).toContainText("reel · nominal");
  await expect(page.getByTestId("selale-baslangic")).toContainText("TL'siyle");
  // Kesik çizginin anlamı grafiğin altındaki notta; grafiğin içinde yazı yok (Parça 0, D2)
  await expect(page.getByTestId("reel-bekleyen-aciklama"))
    .toHaveText(/^Kesik dikey çizgi: TÜFE bekleniyor, [A-ZÇĞİÖŞÜ][a-zçğıöşü]+ TÜFE'si \d{1,2} [A-ZÇĞİÖŞÜ][a-zçğıöşü]+'(de|da|te|ta)$/);
  await expect(page.getByTestId("aylik-grafik").getByText("TÜFE bekleniyor")).toHaveCount(0);
  await page.waitForTimeout(500);
  expect(await page.getByTestId("toplam-deger").innerText()).toBe(once.toplam);
  expect(await page.getByTestId("dagilim-seridi").innerHTML()).toBe(once.serit);
  expect(await page.getByTestId("strateji-ayaklari").innerText()).toBe(once.ayak);
  // Yenileme aynı görünümü verir
  await page.reload();
  await expect(page.getByRole("radio", { name: "Reel" })).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("degisim-ikincil")).toContainText("reel · nominal");
  expect(hatalar).toEqual([]);
});

/** Uç etiketlerinin kutuları ve grafikteki bütün dikey çizgilerin (imleç, TÜFE bekleyen) x'leri, ekran pikseli. */
async function grafikGeometrisi(page: Page) {
  return page.getByTestId("aylik-grafik").evaluate((grafik) => {
    const kutu = (id: string) => {
      const oge = grafik.querySelector<SVGGraphicsElement>(`[data-testid="${id}"]`);
      if (!oge) return null;
      const r = oge.getBoundingClientRect();
      return { sol: r.left, sag: r.right, ust: r.top, alt: r.bottom };
    };
    const cizgiler = Array.from(grafik.querySelectorAll<SVGLineElement>(".recharts-reference-line line"))
      .map((l) => l.getBoundingClientRect())
      .map((r) => ({ sol: r.left, sag: r.right }));
    const yuzey = grafik.querySelector("svg.recharts-surface")?.getBoundingClientRect();
    return { toplam: kutu("uc-etiketi-toplam"), yatirilan: kutu("uc-etiketi-yatirilan"), cizgiler,
      yuzeySag: yuzey?.right ?? 0 };
  });
}

for (const genislik of [1440, 1280]) {
  for (const olcu of ["reel", "nominal"] as const) {
    test(`grafik uç etiketleri dikey çizgilerle kesişmez (${olcu}, ${genislik} px)`, async ({ page }) => {
      await page.setViewportSize({ width: genislik, height: 900 });
      await page.goto(olcu === "reel" ? "/#/?olcu=reel" : "/");
      const grafik = page.getByTestId("aylik-grafik");
      await expect(grafik).toBeVisible();
      await expect(page.getByTestId("uc-etiketi-toplam")).toHaveText("Toplam varlık");
      await page.waitForLoadState("networkidle");
      await grafik.focus();
      // İmleç son kategoride (End) ve bir önceki ayda (Ekim sonu)
      for (const [tus, beklenen] of [["End", /\(bugün\)/], ["ArrowLeft", /^Ekim \d{4} sonu$/]] as const) {
        await page.keyboard.press(tus);
        await expect(page.getByTestId("okuma-tarihi")).toHaveText(beklenen);
        const g = await grafikGeometrisi(page);
        expect(g.cizgiler.length, "imleç çizgisi var").toBeGreaterThanOrEqual(olcu === "reel" ? 2 : 1);
        for (const [ad, etiket] of [["toplam", g.toplam], ["yatirilan", g.yatirilan]] as const) {
          expect(etiket, ad).not.toBeNull();
          if (!etiket) continue;
          for (const c of g.cizgiler) {
            const kesisir = c.sag > etiket.sol && c.sol < etiket.sag;
            expect(kesisir, `${ad} etiketi (${etiket.sol}-${etiket.sag}) / çizgi (${c.sol}-${c.sag}), ${tus}`)
              .toBe(false);
          }
          // Etiket grafik yüzeyinin içinde (sağdan kırpılmaz)
          expect(etiket.sag, `${ad} sağ kenar`).toBeLessThanOrEqual(g.yuzeySag);
        }
      }
    });
  }
}

test("URL hash ve geri tuşu; sekme geçişi CSP'yi bozmaz", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar } = izle(page);
  await page.goto("/#/varliklar?olcu=reel");
  await expect(page.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Reel" })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("tab", { name: "Genel Bakış" }).click();
  await expect(page.getByTestId("toplam-deger")).toBeVisible();
  expect(page.url()).toMatch(/#\/\?olcu=reel$/);
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeVisible();
  await page.goForward();
  await expect(page.getByTestId("toplam-deger")).toBeVisible();
  // View Transitions API bu tarayıcıda var ve CSP ihlali konsola düşmedi
  expect(await page.evaluate(() => "startViewTransition" in document)).toBe(true);
  expect(hatalar).toEqual([]);
});

test("klavye: sekmeler, ölçü, dönem, şerit, okuma satırı; Varlıklar başlıkları", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar } = izle(page);
  await page.goto("/");
  await expect(page.getByTestId("toplam-deger")).toBeVisible();

  // Ölçü: radiogroup, ok tuşu seçer
  await page.getByRole("radio", { name: "Nominal" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Reel" })).toBeFocused();
  await expect(page.getByRole("radio", { name: "Reel" })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("Home");
  await expect(page.getByRole("radio", { name: "Nominal" })).toHaveAttribute("aria-checked", "true");

  // Dönem: ok tuşu seçer
  await page.getByRole("radio", { name: "Ay", exact: true }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Çeyrek" })).toHaveAttribute("aria-checked", "true");

  // Okuma satırı: grafik odaklanır, sol ok bir önceki ay sonu
  await page.getByTestId("aylik-grafik").focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByTestId("okuma-tarihi")).toHaveText(/^[A-ZÇĞİÖŞÜ][a-zçğıöşü]+ \d{4} sonu$/);

  // Şerit: tek Tab durağı; odak ilgili ayak satırını vurgular
  const ilkDilim = page.getByTestId("dagilim-seridi").getByRole("img").first();
  await ilkDilim.focus();
  await expect(page.getByTestId("ayak-gram_altin")).toHaveAttribute("data-vurgu", "evet");
  await page.keyboard.press("End");
  await expect(page.getByTestId("dilim-kova-PLAN_DISI")).toBeFocused();
  await expect(page.getByTestId("kova-PLAN_DISI")).toHaveAttribute("data-vurgu", "evet");

  // Sekmeler: ok odağı taşır, Enter seçer
  await page.getByRole("tab", { name: "Genel Bakış" }).focus();
  await page.keyboard.press("ArrowRight");
  // Radix odağı bir sonraki görevde taşır; elle etkinleştirme: ok yalnızca odaklar, Enter seçer
  await expect(page.getByRole("tab", { name: "Varlıklar" })).toBeFocused();
  await expect(page.getByRole("tab", { name: "Varlıklar" })).toHaveAttribute("aria-selected", "false");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: "Varlıklar" })).toHaveAttribute("aria-selected", "true");
  // V-C: açılır grup yok; kova başlıkları bölüm başlığı, satırlar başlıklı makaleler (ekran okuyucu gezinmesi)
  await expect(page.getByRole("heading", { level: 2, name: "Plan dışı" })).toBeVisible();
  await expect(page.getByRole("article", { name: "Bitcoin (demo)" })).toBeVisible();
  expect(hatalar).toEqual([]);
});

test("bağlantılı vurgulama: dilime gelince satır, satıra gelince dilim", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await page.getByTestId("dilim-ayak-bist100").hover();
  await expect(page.getByTestId("ayak-bist100")).toHaveAttribute("data-vurgu", "evet");
  await expect(page.getByTestId("dilim-ayak-sp500")).toHaveClass(/opacity-35/);
  await page.getByTestId("kova-ACIL").hover();
  await expect(page.getByTestId("dilim-kova-ACIL")).toHaveAttribute("data-vurgu", "evet");
});

test("hareket azaltılmışken açılışta ve seçim değişince animasyon yok, sekme geçişi atlanır", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.getByTestId("toplam-deger")).toBeVisible();
  expect(await animasyonSayisi(page)).toBe(0);
  await page.getByRole("radio", { name: "Çeyrek" }).click();
  await page.getByRole("radio", { name: "Reel" }).click();
  await page.getByTestId("dilim-ayak-sp500").hover();
  expect(await animasyonSayisi(page)).toBe(0);
  await page.getByRole("tab", { name: "Varlıklar" }).click();
  expect(await animasyonSayisi(page)).toBe(0);
});

test("yerel logo (yalnızca test: istek yakalanır, dosya yerel): Varlıklar, Dağılım ve Veri durumu", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const { hatalar, disIstekler } = izle(page);
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="#9aa4af"/></svg>';
  await page.route("**/api/logolar", (r) => r.fulfill({ json: { dosyalar: {
    gram_altin: "/yerel-logolar/gram_altin.svg", ornekbanka: "/yerel-logolar/ornekbanka.svg" } } }));
  await page.route("**/yerel-logolar/*.svg", (r) => r.fulfill({ body: svg, contentType: "image/svg+xml" }));
  await page.goto("/");
  await expect(page.getByTestId("strateji-ayaklari").getByTestId("logo-gram_altin")).toBeVisible();
  await expect(page.getByTestId("veri-durumu").getByTestId("logo-gram_altin")).toBeVisible();
  await page.getByRole("tab", { name: "Varlıklar" }).click();
  await expect(page.getByTestId("kova-STRATEJI").getByTestId("logo-gram_altin").first()).toBeVisible();
  await expect(page.getByTestId("kova-STRATEJI").getByTestId("logo-ornekbanka").first()).toBeVisible();
  // Görüntü gerçekten yüklendi (kırık görsel değil)
  expect(await page.getByTestId("kova-STRATEJI").getByTestId("logo-ornekbanka").first()
    .evaluate((o) => (o as HTMLImageElement).naturalWidth > 0)).toBe(true);
  expect(hatalar).toEqual([]);
  expect(disIstekler).toEqual([]);
});
