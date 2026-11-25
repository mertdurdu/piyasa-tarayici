import { expect, test } from "@playwright/test";

for (const genislik of [1440, 1280]) {
  test(`demo sayfası açılır, konsol hatası yok, yalnızca 127.0.0.1 (${genislik} px)`, async ({ page }) => {
    await page.setViewportSize({ width: genislik, height: 900 });
    const hatalar: string[] = [];
    const disIstekler: string[] = [];
    page.on("console", (mesaj) => {
      if (mesaj.type() === "error") hatalar.push(mesaj.text());
    });
    page.on("pageerror", (hata) => hatalar.push(hata.message));
    page.on("request", (istek) => {
      if (new URL(istek.url()).hostname !== "127.0.0.1") disIstekler.push(istek.url());
    });

    // Gerçek veriye bağlanılmadığından emin ol
    const saglik = await page.request.get("/api/saglik");
    expect(await saglik.json()).toMatchObject({ demo: true, salt_okuma: true, veritabani: "hazir" });

    await page.goto("/");
    await expect(page.getByRole("tab", { name: "Genel Bakış" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("durum-satiri")).toContainText("salt okuma");
    await expect(page.getByTestId("durum-satiri")).toContainText("DEMO");
    await page.getByRole("tab", { name: "Varlıklar" }).click();
    await expect(page.getByRole("tab", { name: "Varlıklar" })).toHaveAttribute("aria-selected", "true");
    // Klavyeyle sekme değişimi (Radix: ok tuşları)
    await page.keyboard.press("ArrowLeft");
    await expect(page.getByRole("tab", { name: "Genel Bakış" })).toHaveAttribute("aria-selected", "true");
    await page.waitForLoadState("networkidle");

    // Yatay taşma yok
    const tasma = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(tasma).toBe(false);
    expect(hatalar).toEqual([]);
    expect(disIstekler).toEqual([]);
  });
}
