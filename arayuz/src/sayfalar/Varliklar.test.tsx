// @vitest-environment jsdom
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { varliklar } from "../test/veri";
import { cizim, sahteFetch } from "../test/yardimci";
import { vadeTarihi, Varliklar } from "./Varliklar";

function api(govde: unknown = varliklar, logolar: Record<string, string> | null = null) {
  sahteFetch((yol) => {
    if (yol === "/api/varliklar") return { govde };
    if (yol === "/api/logolar") return { govde: { dosyalar: logolar ?? {} } };
    return undefined;
  });
}

describe("Varlıklar", () => {
  it("eksik fiyat: değer — ve görünür kısa neden", async () => {
    api();
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("varlik-TMG");
    expect(within(satir).getAllByText("—").length).toBeGreaterThan(0);
    expect(within(satir).getByTestId("deger-notu").textContent)
      .toBe("Fiyat yok (27.11.2026 veya öncesi); değer bilinmiyor.");
  });

  it("maliyeti tamamen bilinmiyorsa yalnızca 'bilinmiyor' (₺0,00 yazılmaz; miktar title'da)", async () => {
    api();
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("satir-TMG");
    const hucre = within(satir).getByTestId("maliyet-bilinmiyor");
    expect(hucre.textContent).toBe("bilinmiyor");
    expect(hucre.getAttribute("title")).toBe("500 pay");
    expect(satir.textContent).not.toContain("₺0,00");
    expect(satir.textContent).not.toContain("pay için bilinmiyor");
  });

  it("maliyeti kısmen biliniyorsa tutar ve altında bilinmeyen miktar", async () => {
    api();
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("satir-gram_altin");
    expect(within(satir).getByText("₺900,00")).toBeTruthy();
    expect(within(satir).getByText("9,50 gram için bilinmiyor")).toBeTruthy();
    expect(within(satir).queryByTestId("maliyet-bilinmiyor")).toBeNull();
  });

  it("kripto fiyatı ₺1'in altında 4 anlamlı basamak (₺0 yazılmaz)", async () => {
    const veri = structuredClone(varliklar);
    const btc = veri.kovalar[3]!.ayaklar[0]!.varliklar[1]!;
    btc.fiyat = { ...btc.fiyat!, fiyat: "0.58273416" };
    api(veri);
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("satir-BTC");
    const fiyat = within(satir).getByText("₺0,5827");
    expect(fiyat.getAttribute("title")).toBe("₺0.58273416");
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
    expect(screen.getByTestId("tablo-notu").textContent)
      .toBe("Ağırlık: her satırda toplam varlık içindeki pay. Bakiyesi sıfır hesaplar gösterilmez.");
  });

  it("bakiyesi sıfır hesap gösterilmez; kalan tek hesap varlıkla tek satırda birleşir", async () => {
    api();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    // Dağıtılmamış nakit: borsa_tl (₺0) yok; TL'nin tek hesabı vadesiz, açılır satır değil
    expect(screen.queryByTestId("satir-borsa_tl")).toBeNull();
    expect(screen.queryByTestId("hesap-borsa_tl")).toBeNull();
    const tl = screen.getByTestId("satir-TL");
    expect(within(tl).getByTestId("hesap-vadesiz")).toBeTruthy();
    expect(within(tl).queryByRole("button")).toBeNull();
    // Grup toplamı API'den, değişmez
    expect(within(screen.getByTestId("kova-DAGITILMAMIS")).getAllByText("₺30.000,00").length).toBeGreaterThan(0);
  });

  it("bütün hesapları sıfır olan varlık ve kova da gösterilmez", async () => {
    api();
    cizim(<Varliklar />);
    await screen.findByText("Strateji portföyü");
    expect(screen.queryByTestId("varlik-UYD")).toBeNull();
    expect(screen.getByTestId("varlik-BTC")).toBeTruthy();
    expect(screen.queryByTestId("kova-ACIL")).toBeNull();
    expect(screen.queryByText("Acil durum")).toBeNull();
  });

  it("sayfa başlığı ve toplam varlık başlık yazısıyla (token)", async () => {
    api({ ...varliklar, toplam_tl: "36026.90" });
    cizim(<Varliklar />);
    const toplam = await screen.findByTestId("varlik-toplam-deger");
    const baslik = screen.getByRole("heading", { level: 1, name: "Varlıklar" });
    expect(baslik.className).toContain("yazi-gosterim");
    expect(toplam.className).toContain("yazi-gosterim");
    expect(toplam.className).toContain("font-semibold");
    expect(toplam.textContent).toContain("36.026,90");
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
    // Sayfa başlığı boş, yükleniyor ve hata durumlarında da var
    expect(screen.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
  });

  it("yüklenirken ve hatada da sayfa başlığı (h1) var", async () => {
    sahteFetch((yol) => (yol === "/api/varliklar" ? { durum: 503, govde: { detail: "Veritabanı kilitli." } }
      : yol === "/api/logolar" ? { govde: { dosyalar: {} } } : undefined));
    cizim(<Varliklar />);
    expect(screen.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
    expect(screen.getByLabelText("Varlıklar yükleniyor")).toBeTruthy();
    expect(await screen.findByText("Veritabanı kilitli.")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
  });
});

describe("Varlıklar: vadeli katılma (Parça 2b)", () => {
  const vade = { baslangic: "2026-11-14", bitis: "2026-12-21", kalan_gun: 22, anapara_tl: "30000.00",
    beklenen_kar_payi_tl: "1322.88" };

  /** Dağıtılmamış nakitteki tek görünür TL hesabına (vadesiz) vade ekler; tek hesap varlık satırıyla birleşir. */
  function vadeliVeri(vadeler: (typeof vade)[]) {
    const kopya = structuredClone(varliklar);
    const tl = kopya.kovalar[2]!.ayaklar[0]!.varliklar[0]!;
    tl.hesaplar[0]!.vadeler = vadeler;
    return kopya;
  }

  it("vade tarihi alt satırda küçük ('vade 21.12'); beklenen kâr payı 'bilgi' olarak, değer değişmez", async () => {
    api(vadeliVeri([vade]));
    cizim(<Varliklar />);
    const satir = await screen.findByTestId("varlik-TL");
    const notu = within(satir).getByTestId("vade-notu");
    expect(notu.textContent).toBe("vade 21.12 · beklenen kâr payı ₺1.322,88 (bilgi)");
    expect(notu.className).toContain("text-xs");
    // Değer yalnızca bakiye (API); kâr payı eklenmez
    expect(within(satir).getAllByText("₺30.000,00").length).toBeGreaterThan(0);
    expect(within(satir).queryByText("₺31.322,88")).toBeNull();
    expect(screen.getByTestId("tablo-notu").textContent).toContain(varliklar.vade_aciklama);
  });

  it("oran girilmemişse yalnızca vade; dolmuşsa '(doldu)'; vade yoksa tablo notunda açıklama da yok", async () => {
    api(vadeliVeri([{ ...vade, beklenen_kar_payi_tl: null as unknown as string, kalan_gun: -2, bitis: "2026-11-25" }]));
    cizim(<Varliklar />);
    const notu = await screen.findByTestId("vade-notu");
    expect(notu.textContent).toBe("vade 25.11 (doldu)");
  });

  it("vadesi olmayan tabloda vade satırı ve açıklaması yok", async () => {
    api();
    cizim(<Varliklar />);
    await screen.findByTestId("varlik-TL");
    expect(screen.queryByTestId("vade-notu")).toBeNull();
    expect(screen.getByTestId("tablo-notu").textContent).not.toContain("kâr payı");
  });

  it("bir yıldan uzak vade tam tarihle yazılır", () => {
    expect(vadeTarihi({ ...vade, bitis: "2028-01-05", kalan_gun: 770 })).toBe("05.01.2028");
    expect(vadeTarihi(vade)).toBe("21.12");
  });
});
