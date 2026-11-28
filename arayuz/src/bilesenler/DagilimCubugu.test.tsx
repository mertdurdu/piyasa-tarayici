// @vitest-environment jsdom
/**
 * İmza dağılım çubuğu: dilimler API paylarından (hesap yok), dar dilimde etiket yazılmaz, 640 px altında etiket
 * satırı gizlidir, ipucu tr-TR biçimde, klavyeyle dilimler arasında gezinilir (tek Tab durağı).
 */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Kova } from "../api/istemci";
import { genelBakis } from "../test/veri";
import { DagilimCubugu, dilimleriKur, etiketSigar } from "./DagilimCubugu";

const veri = genelBakis();
const cizCubuk = (kovalar: readonly Kova[] = veri.kovalar) =>
  render(<DagilimCubugu kovalar={kovalar} ayaklar={veri.strateji.ayaklar} />);

/** jsdom yerleşim yapmaz: dilim hücresi genişliği = pay × 10 px (1000 px çubuk), etiket = karakter × 6 px. */
function genislikleriTaklitEt() {
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockImplementation(function (this: HTMLElement) {
    return this.dataset.etiketHucre !== undefined ? Number(this.style.flexGrow) * 10 : 0;
  });
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockImplementation(function (this: HTMLElement) {
    return this.dataset.testid?.startsWith("etiket-") ? (this.textContent?.length ?? 0) * 6 : 0;
  });
}

afterEach(() => vi.restoreAllMocks());

describe("Dağılım çubuğu", () => {
  it("dilimler: strateji ayaklarına açılır, diğer kovalar tek dilim; payı sıfır olan çizilmez", () => {
    const kovalar = veri.kovalar.map((k) => (k.kod === "PLAN_DISI" ? { ...k, toplam_icindeki_yuzde: "0.00" } : k));
    const dilimler = dilimleriKur(kovalar, veri.strateji.ayaklar);
    expect(dilimler.map((d) => [d.ad, d.pay, d.renk])).toEqual([
      ["Gram altın", "19.44", "bg-altin"],
      ["TL mevduat", "16.47", "bg-tl"],
      ["Acil durum", "16.74", "bg-kova-acil"],
      ["Dağıtılmamış nakit", "4.19", "bg-kova-nakit"],
    ]);
    // Genişlik yalnızca API payıdır (flex-grow), hesaplanmaz
    cizCubuk();
    const altin = screen.getByTestId("dilim-ayak-gram_altin");
    expect(altin.style.flexGrow).toBe("19.44");
  });

  it("değeri bilinmeyen hesap varsa çubuk çizilmez", () => {
    cizCubuk(veri.kovalar.map((k) => (k.kod === "ACIL" ? { ...k, toplam_icindeki_yuzde: null } : k)));
    expect(screen.queryByTestId("dagilim-cubugu")).toBeNull();
    expect(screen.getByText("Değeri bilinmeyen hesap olduğu için dağılım çizilmedi.")).toBeTruthy();
  });

  it("görünüm: 10 px, dilimler arası 2 px boşluk, yalnızca uçlar yuvarlak, hareket yalnızca opaklık", () => {
    cizCubuk();
    const cubuk = screen.getByTestId("dagilim-cubugu");
    expect(cubuk.className).toContain("h-2.5");
    expect(cubuk.className).toContain("gap-[2px]");
    for (const dilim of within(cubuk).getAllByRole("img")) {
      expect(dilim.className).toContain("first:rounded-l-[3px]");
      expect(dilim.className).toContain("last:rounded-r-[3px]");
      expect(dilim.className).toContain("transition-opacity duration-150");
      expect(dilim.className).not.toMatch(/\banimate-|shadow|gradient/);
    }
  });

  it("etiket sığma kuralı", () => {
    expect(etiketSigar(80, 120)).toBe(true);
    expect(etiketSigar(120, 120)).toBe(true);
    expect(etiketSigar(121, 120)).toBe(false);
    // Ölçülemeyen (0 genişlik) etiket yazılmaz
    expect(etiketSigar(0, 120)).toBe(false);
  });

  it("dar dilimde etiket yazılmaz, geniş dilimde ad ve pay dilimin başında", () => {
    genislikleriTaklitEt();
    cizCubuk();
    // Gram altın: 194 px dilim, "%19,44Gram altın" 16 × 6 = 96 px → yazılır
    const altin = screen.getByTestId("etiket-ayak-gram_altin");
    expect(altin.dataset.gizli).toBe("hayir");
    expect(altin.className).not.toContain("invisible");
    expect(altin.textContent).toBe("%19,44Gram altın");
    // Dağıtılmamış nakit: 41,9 px dilim; Plan dışı: 8,4 px → yazılmaz (alttaki listede var)
    for (const id of ["etiket-kova-DAGITILMAMIS", "etiket-kova-PLAN_DISI"]) {
      expect(screen.getByTestId(id).dataset.gizli).toBe("evet");
      expect(screen.getByTestId(id).className).toContain("invisible");
    }
    // Etiketler ekran okuyucuya ikinci kez okunmaz (dilimlerin adı aynı bilgiyi taşır)
    expect(screen.getByTestId("dagilim-etiketleri").getAttribute("aria-hidden")).toBe("true");
  });

  it("640 px altında etiket satırı gizli, çubuk kalır", () => {
    cizCubuk();
    const satir = screen.getByTestId("dagilim-etiketleri");
    expect(satir.className.split(/\s+/)).toEqual(expect.arrayContaining(["hidden", "sm:flex"]));
    expect(screen.getByTestId("dagilim-cubugu").className).not.toContain("hidden");
  });

  it("fareyle üzerine gelince ipucu: ad, grup, tutar ve pay tr-TR; diğer dilimler soluklaşır", async () => {
    const kullanici = userEvent.setup();
    cizCubuk();
    expect(screen.queryByTestId("dagilim-ipucu")).toBeNull();
    await kullanici.hover(screen.getByTestId("dilim-ayak-gram_altin"));
    const ipucu = screen.getByTestId("dagilim-ipucu");
    expect(ipucu.textContent).toBe("Gram altınStrateji portföyüTutar₺139.345,36Toplam içinde%19,44");
    expect(screen.getByTestId("dilim-kova-ACIL").className).toContain("opacity-35");
    expect(screen.getByTestId("dilim-ayak-gram_altin").className).not.toContain("opacity-35");
    await kullanici.unhover(screen.getByTestId("dilim-ayak-gram_altin"));
    expect(screen.queryByTestId("dagilim-ipucu")).toBeNull();
    // Kova dilimi: grup satırı yok
    await kullanici.hover(screen.getByTestId("dilim-kova-DAGITILMAMIS"));
    expect(screen.getByTestId("dagilim-ipucu").textContent)
      .toBe("Dağıtılmamış nakitTutar₺30.000,00Toplam içinde%4,19");
  });

  it("klavye: tek Tab durağı; ok tuşları, Home ve End dilimler arasında gezer; odakta ipucu", async () => {
    const kullanici = userEvent.setup();
    cizCubuk();
    const dilimler = within(screen.getByTestId("dagilim-cubugu")).getAllByRole("img");
    expect(dilimler.map((d) => d.tabIndex)).toEqual([0, -1, -1, -1, -1]);
    await kullanici.tab();
    expect(document.activeElement).toBe(dilimler[0]);
    expect(dilimler[0]?.getAttribute("aria-label")).toBe(
      "Gram altın (Strateji portföyü): ₺139.345,36, toplam içinde %19,44");
    expect(screen.getByTestId("dagilim-ipucu").textContent).toContain("Gram altın");
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(dilimler[1]);
    expect(screen.getByTestId("dagilim-ipucu").textContent).toContain("TL mevduat");
    await kullanici.keyboard("{End}");
    expect(document.activeElement).toBe(dilimler[4]);
    expect(dilimler[4]?.getAttribute("aria-label")).toBe("Plan dışı: ₺6.026,90, toplam içinde %0,84");
    // Sonda sağ ok yerinde kalır
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(dilimler[4]);
    await kullanici.keyboard("{Home}");
    expect(document.activeElement).toBe(dilimler[0]);
    await kullanici.keyboard("{ArrowLeft}");
    expect(document.activeElement).toBe(dilimler[0]);
    // Odaklanan dilim Tab durağı olur; çubuktan çıkınca ipucu kapanır
    await kullanici.keyboard("{ArrowRight}");
    expect(dilimler.map((d) => d.tabIndex)).toEqual([-1, 0, -1, -1, -1]);
    await kullanici.tab();
    expect(screen.queryByTestId("dagilim-ipucu")).toBeNull();
  });

  it("veri yenilenip dilim azalınca çubuk Tab sırasında kalır; odaklı dilim soluk komşuların üstünde", async () => {
    const kullanici = userEvent.setup();
    const { rerender } = cizCubuk();
    await kullanici.tab();
    await kullanici.keyboard("{End}");
    const sonDilim = screen.getByTestId("dilim-kova-PLAN_DISI");
    expect(sonDilim.className).toContain("focus-visible:z-10");
    // Plan dışı ve dağıtılmamış nakit sıfırlandı: üç dilim kalır, yine tam bir Tab durağı var
    const kovalar = veri.kovalar.map((k) => (["PLAN_DISI", "DAGITILMAMIS"].includes(k.kod)
      ? { ...k, toplam_icindeki_yuzde: "0.00" } : k));
    rerender(<DagilimCubugu kovalar={kovalar} ayaklar={veri.strateji.ayaklar} />);
    const dilimler = within(screen.getByTestId("dagilim-cubugu")).getAllByRole("img");
    expect(dilimler.map((d) => d.tabIndex).filter((t) => t === 0)).toHaveLength(1);
    expect(dilimler.at(-1)?.tabIndex).toBe(0);
    // Kaybolan odaklı dilim yüzünden çubuk soluk kalmaz
    expect(dilimler.every((d) => !d.className.includes("opacity-35"))).toBe(true);
  });
});
