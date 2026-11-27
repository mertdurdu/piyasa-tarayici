// @vitest-environment jsdom
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { varliklar } from "../test/veri";
import { cizim, sahteFetch } from "../test/yardimci";
import { Varliklar } from "./Varliklar";

function api(govde: unknown = varliklar, logolar: Record<string, string> | null = null) {
  sahteFetch((yol) => {
    if (yol === "/api/varliklar") return { govde };
    if (yol === "/api/logolar") return { govde: { dosyalar: logolar ?? {} } };
    return undefined;
  });
}

describe("Varlıklar", () => {
  it("eksik fiyat: değer — ve görünür kısa neden; bilinmeyen maliyet ayrı miktarla", async () => {
    api();
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("varlik-TMG");
    expect(within(satir).getAllByText("—").length).toBeGreaterThan(0);
    expect(within(satir).getByTestId("deger-notu").textContent)
      .toBe("Fiyat yok (27.11.2026 veya öncesi); değer bilinmiyor.");
    expect(within(satir).getByText("500,00 pay için bilinmiyor")).toBeTruthy();
  });

  it("fiyatın yanında tarih ve kaynak; eskiyse sakin 'eski'; fon fiyatı 6 ondalık", async () => {
    api();
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("varlik-DZE");
    const etiket = within(satir).getAllByTestId("fiyat-etiketi")[0]!;
    expect(etiket.textContent).toBe("01.09.2026 · TEFAS dosyası · eski");
    expect(etiket.className).toContain("text-ikincil");
    expect(within(satir).getByText("₺2,003399")).toBeTruthy();
  });

  it("sayı hassasiyeti: gram 2 ondalık (tam değer title'da), kripto adedi ve TL'de 0 ondalık fiyat", async () => {
    api();
    cizim(<Varliklar />);
    const altin = await screen.findByTestId("satir-gram_altin");
    const gram = within(altin).getByText("27,13 gram");
    expect(gram.getAttribute("title")).toBe("27,13013454 gram");
    expect(within(altin).getByText("₺5.136,18")).toBeTruthy();
    const btc = screen.getByTestId("satir-BTC");
    expect(within(btc).getByText("0,00201596 adet")).toBeTruthy();
    expect(within(btc).getByText("₺2.989.591")).toBeTruthy();
  });

  it("tek çocuklu düzeyler birleşir: tek varlıklı ayak ve tek hesaplı varlık tek satır", async () => {
    api();
    cizim(<Varliklar />);
    const altin = await screen.findByTestId("satir-gram_altin");
    // Ayak satırı yok, hesap satırı yok; hesap kodu ve kurum alt satırda
    expect(screen.queryByTestId("ayak-gram_altin")).toBeNull();
    expect(screen.queryByTestId("satir-kt_altin")).toBeNull();
    expect(within(altin).getByTestId("hesap-kt_altin").textContent).toBe("ÖBkt_altin · Örnek Banka (uydurma)");
    expect(within(altin).queryByRole("button")).toBeNull();
    // İki varlıklı ayak ayrı satır olarak kalır
    expect(screen.getByTestId("ayak-sp500")).toBeTruthy();
  });

  it("kovalar açık, çok hesaplı varlık kapalı; klavyeyle açılır ve kapanır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    expect(screen.getByRole("button", { name: /Strateji portföyü/ }).getAttribute("aria-expanded")).toBe("true");
    const tetik = screen.getByRole("button", { name: /S&P 500 Örnek Endeks Fonu|Örnek Endeks Fonu/ });
    expect(tetik.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByTestId("satir-fon_dze")).toBeNull();
    tetik.focus();
    await kullanici.keyboard("{Enter}");
    expect(tetik.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("satir-fon_dze")).toBeTruthy();
    expect(within(screen.getByTestId("satir-fon_dze_2")).getByText("40,12 pay").getAttribute("title"))
      .toBe("40,12345678 pay");
    await kullanici.keyboard(" ");
    expect(tetik.getAttribute("aria-expanded")).toBe("false");
  });

  it("pay sütunu: her satırda toplam içindeki pay", async () => {
    api();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    expect(screen.getByRole("columnheader", { name: "Pay" })).toBeTruthy();
    expect(screen.getByText("Ağırlık: her satırda toplam varlık içindeki pay.")).toBeTruthy();
  });

  it("Tab ile tetikler sırayla odaklanır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    await kullanici.tab();
    expect(document.activeElement?.textContent).toContain("Strateji portföyü");
    await kullanici.tab();
    expect(document.activeElement?.textContent).toContain("S&P 500");
  });

  it("ikonlar: tür ikonu varlığın renginde; logo yoksa kurum için baş harfli rozet", async () => {
    api();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    expect(screen.getByTestId("tur-gram_altin").className).toContain("text-altin");
    expect(screen.getByTestId("tur-DZE").className).toContain("text-sp500");
    expect(screen.getByTestId("tur-BTC").className).toContain("text-plan-disi");
    expect(screen.getAllByTestId("rozet-ornek")[0]!.textContent).toBe("ÖB");
    expect(screen.getByTestId("rozet-ornekborsa").textContent).toBe("ÖK");
    expect(document.querySelector("img")).toBeNull();
  });

  it("yerel logo varsa kodla eşleşen simge yüklenir (yalnızca yerel adres)", async () => {
    api(varliklar, { ornekborsa: "/yerel-logolar/ornekborsa.svg", BTC: "/yerel-logolar/BTC.png" });
    cizim(<Varliklar />);
    const kurum = await screen.findByTestId("logo-ornekborsa");
    expect(kurum.getAttribute("src")).toBe("/yerel-logolar/ornekborsa.svg");
    expect(screen.getByTestId("logo-BTC").getAttribute("src")).toBe("/yerel-logolar/BTC.png");
    // Logosu olmayan kurum rozet olarak kalır
    expect(screen.getAllByTestId("rozet-ornek").length).toBeGreaterThan(0);
  });

  it("boş veritabanı", async () => {
    // Hesap açılmış, işlem yok: ağaç dolu olsa da Genel Bakış ile aynı boş mesajı
    api({ ...varliklar, bos: true });
    cizim(<Varliklar />);
    expect(await screen.findByText(/Veritabanında henüz işlem yok/)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
