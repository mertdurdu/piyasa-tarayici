import { expect, test } from "@playwright/test";

import { hamKodYok, izle, tasmaYok } from "./yardimci";

/**
 * Kısa geçmişli demo (baslat.py --demo --senaryo kisa; playwright.kisa.config.ts). İlk gerçek açılışın durumu:
 * açılış 15 gün önce, strateji portföyünde yalnız gram altın dolu, açılıştan beri yeni fiyat yok, tampon tanımsız,
 * ay sonu noktası en fazla bir (grafik yok, zaman şeridi). Her genişlikte: konsol hatası yok, 127.0.0.1 dışına
 * istek yok, yatay taşma yok, görünen metinde ham kod yok.
 */

for (const genislik of [1440, 390]) {
  test(`kısa geçmiş: Genel Bakış ve Varlıklar (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const { hatalar, disIstekler } = izle(page);
    await page.goto("/");
    await expect(page.getByTestId("durum-satiri")).toContainText("DEMO");
    await expect(page.getByTestId("toplam-deger")).toBeVisible();

    // Varsayılan dönemi API seçer: Açılıştan beri; diğerleri seçilemez, nedeni ipucunda
    await expect(page.getByRole("radio", { name: "Açılıştan beri" })).toHaveAttribute("aria-checked", "true");
    const ay = page.getByRole("radio", { name: "Ay", exact: true });
    await expect(ay).toHaveAttribute("aria-disabled", "true");
    await ay.hover();
    await expect(page.getByTestId("donem-nedeni-ay")).toBeVisible();
    await expect(page.getByTestId("donem-nedeni-ay")).toHaveText(/^\d{1,2} [A-ZÇĞİÖŞÜ][a-zçğıöşü]+'(de|da|te|ta) değer yoktu$/);
    // Yeni fiyat yok: büyük %0,00 yerine cümle; şelalede fiyat adımı yok
    await expect(page.getByTestId("yeni-fiyat-yok"))
      .toHaveText("Açılıştan beri yeni fiyat girilmedi; fiyat değişimi ilk fiyat güncellemesinden sonra görünür.");
    await expect(page.getByTestId("degisim")).not.toContainText("%0,00");
    await expect(page.getByTestId("selale-fiyat")).toHaveCount(0);
    await expect(page.getByTestId("degisim-baglami")).toContainText("açılışından bugüne");
    // Grafik yok: API cümlesi ve zaman şeridi
    await expect(page.getByTestId("grafik-yerine")).toBeVisible();
    await expect(page.getByTestId("aylik-grafik")).toHaveCount(0);
    await expect(page.getByTestId("zaman-seridi")).toContainText("açılış");
    await expect(page.getByTestId("zaman-seridi")).toContainText("dengeleme");
    // Yakın tarih: katılma hesabının vadesi (API)
    await expect(page.getByTestId("zaman-seridi")).toContainText(/\d{1,2} [A-ZÇĞİÖŞÜ][a-zçğıöşü]+ vade/);
    // Uyarı manşeti (eski fiyat) bir kademe küçük: 46 px'i aşmaz, ikon satır başında
    await expect(page.getByTestId("manset")).toHaveAttribute("data-tur", "uyari");
    expect(await page.getByTestId("manset").evaluate((o) => parseFloat(getComputedStyle(o).fontSize)))
      .toBeLessThanOrEqual(48);
    await expect(page.getByTestId("manset").locator("svg").first()).toBeVisible();
    // Strateji: yalnız altın dolu, boş ayaklar "henüz alınmadı"; en eksik ayak API'den
    await expect(page.getByTestId("strateji-ayaklari").getByText("henüz alınmadı")).toHaveCount(3);
    // Üç eşit en eksik ayak: etiket satırlarda tekrar etmez, grubun altında bir kez
    await expect(page.getByTestId("strateji-ayaklari").getByTestId("en-eksik"))
      .toHaveText("S&P 500, BIST 100, TL mevduat eşit en eksik · kural 1: yeni para bunlara bölünür");
    await expect(page.getByTestId("ayak-bist100").getByTestId("en-eksik")).toHaveCount(0);
    await expect(page.getByTestId("kova-DAGITILMAMIS"))
      .toContainText("Tampon tanımlı değil; yerel ayarlardan (nakit tamponu) tanımlanır.");
    await expect(page.getByTestId("kova-DAGITILMAMIS")).not.toContainText("NAKIT_TAMPONU_TL");
    if (genislik === 1440) {
      // Plan dışı (taralı) diliminde yüzde düz renkli etiket alanında ve görünür: alan, sığma ölçüsünü erken
      // gizlemiyor (Parça 0, D5; dış + iç boşluk diğer dilimlerle aynı)
      const plan = page.getByTestId("dilim-kova-PLAN_DISI");
      await expect(plan).toHaveClass(/tarali-plan/);
      const alan = plan.getByTestId("etiket-alani-kova-PLAN_DISI");
      await expect(alan).toHaveText("%14,34");
      await expect(plan.locator("[data-etiket]")).toHaveAttribute("data-gizli", "hayir");
      await expect(alan).toBeVisible();
      expect(await alan.evaluate((o) => getComputedStyle(o).backgroundColor)).toBe("rgb(223, 226, 230)");
      expect(await alan.evaluate((o) => getComputedStyle(o).backgroundImage)).toBe("none");
    }
    // Reel: reel dönem yok, nedeni yazar
    await page.getByRole("radio", { name: "Reel" }).click();
    await expect(page.getByTestId("birincil-notu")).toContainText("Reel değişim henüz yok");
    await expect(page.getByTestId("grafik-yerine")).toBeVisible();
    await page.waitForLoadState("networkidle");
    await tasmaYok(page);
    await hamKodYok(page);

    await page.getByRole("tab", { name: "Varlıklar" }).click();
    await expect(page.getByTestId("kova-STRATEJI")).toBeVisible();
    // İlk açılış: açılış bakiyelerinin maliyeti bilinmiyor; özet yerine tek cümle, satırlarda neden
    await expect(page.getByTestId("maliyet-ozeti-notu")).toHaveText(
      "Maliyeti tam bilinen kalem yok; toplam maliyet farkı gösterilmiyor.");
    await expect(page.getByTestId("maliyet-cubugu")).toHaveCount(0);
    // Boş hesaplar gizli; vadeli katılma hesabı vade alt satırıyla; hesap okunur adla
    await expect(page.getByTestId("hesap-acil_bos_a")).toHaveCount(0);
    await expect(page.getByTestId("hesap-fon_tmg")).toHaveCount(0);
    await expect(page.getByTestId("vade-notu")).toContainText(/^vade \d{2}\.\d{2} · beklenen kâr payı ₺/);
    await expect(page.getByTestId("hesap-altin")).toContainText("altın hesabı");
    // Gümüş: kendi renginde külçe ikonu; fiyatı eski
    await expect(page.getByTestId("tur-gram_gumus")).toHaveClass(/text-gumus/);
    await expect(page.getByTestId("varlik-gram_gumus")).toContainText("eski");
    const coinB = page.getByTestId("varlik-COINB");
    await expect(coinB).toContainText(/₺0,\d{4}/);
    await expect(coinB.getByTestId("maliyet-farki-notu")).toHaveText("maliyet bilinmiyor; maliyet farkı hesaplanmadı");
    await expect(page.getByTestId("sayfa-notu")).toContainText("Beklenen kâr payı yalnızca bilgidir");
    await page.waitForLoadState("networkidle");
    await tasmaYok(page);
    await hamKodYok(page);

    expect(hatalar).toEqual([]);
    expect(disIstekler).toEqual([]);
  });
}
