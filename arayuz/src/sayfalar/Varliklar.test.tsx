// @vitest-environment jsdom
import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { hareketTercihi } from "../test/kurulum";
import { varliklar } from "../test/veri";
import { cizim, sahteFetch } from "../test/yardimci";
import { CUBUK_ACIKLAMASI, seritDilimleri, vadeTarihi, Varliklar } from "./Varliklar";

function api(govde: unknown = varliklar, logolar: Record<string, string> | null = null) {
  sahteFetch((yol) => {
    if (yol === "/api/varliklar") return { govde };
    if (yol === "/api/logolar") return { govde: { dosyalar: logolar ?? {} } };
    return undefined;
  });
}

async function ac(govde: unknown = varliklar, logolar: Record<string, string> | null = null) {
  hareketTercihi.azaltilmis = true; // çubuklar ilk çizimde yerinde
  api(govde, logolar);
  cizim(<Varliklar />);
  await screen.findByTestId("varlik-BTC");
}

describe("Varlıklar (V-C): maliyet → bugün", () => {
  it("kâr satırı: dolu kısım maliyete kadar, kazanç açık ton, maliyet dikey çizgi; konumlar API'den", async () => {
    await ac();
    const satir = screen.getByTestId("varlik-DZE");
    const cubuk = within(satir).getByTestId("maliyet-cubugu");
    expect(cubuk.dataset.yon).toBe("kar");
    expect(within(cubuk).getByTestId("maliyet-dolu").style.width).toBe("1.88%");
    const kar = within(cubuk).getByTestId("maliyet-kar");
    expect([kar.style.left, kar.style.width]).toEqual(["1.88%", "0.62%"]);
    expect(within(cubuk).queryByTestId("maliyet-zarar")).toBeNull();
    expect(within(cubuk).getByTestId("maliyet-cizgisi").style.left).toBe("calc(1.88% - 1px)");
    // Strateji ayağının rengi (S&P 500)
    expect(within(cubuk).getByTestId("maliyet-dolu").className).toContain("bg-sp500");
    // Nötr fark satırı: işaretli tutar, işaretli yüzde, maliyet
    const fark = within(satir).getByTestId("maliyet-farki");
    expect(fark.textContent).toBe("+₺50,00·+%33,33·maliyet ₺150,00");
    expect(fark.innerHTML).not.toMatch(/text-hata|red|green|yesil|kirmizi/);
    expect(within(cubuk).getByRole("img").getAttribute("aria-label")).toBe("Maliyet ₺150,00, bugün ₺200,00");
  });

  it("zarar satırı: maliyetin altına taralı geri adım; plan dışı taralı dolgu", async () => {
    await ac();
    const satir = screen.getByTestId("varlik-BTC");
    const cubuk = within(satir).getByTestId("maliyet-cubugu");
    expect(cubuk.dataset.yon).toBe("zarar");
    const zarar = within(cubuk).getByTestId("maliyet-zarar");
    expect([zarar.style.left, zarar.style.width]).toEqual(["75.34%", "24.66%"]);
    expect(zarar.className).toContain("tarali-eksi");
    expect(within(cubuk).queryByTestId("maliyet-kar")).toBeNull();
    expect(within(cubuk).getByTestId("maliyet-dolu").className).toContain("tarali-plan");
    expect(within(satir).getByTestId("maliyet-farki").textContent).toBe("−₺1.973,10·−%24,66·maliyet ₺8.000,00");
  });

  it("maliyetsiz satırlar: çubuk yerine API'nin nedeni; kısmen bilinende bilinen kısım ve miktar", async () => {
    await ac();
    const tl = screen.getByTestId("varlik-TL");
    expect(within(tl).queryByTestId("maliyet-cubugu")).toBeNull();
    expect(within(tl).getByTestId("maliyet-farki-notu").textContent).toBe("maliyet farkı yok (TL)");
    const altin = screen.getByTestId("varlik-gram_altin");
    const notu = within(altin).getByTestId("maliyet-farki-notu");
    expect(notu.textContent).toBe("maliyetin bir kısmı bilinmiyor; maliyet farkı hesaplanmadı"
      + "bilinen maliyet ₺900,00 · 9,50 gram için bilinmiyor");
    expect(within(screen.getByTestId("varlik-TMG")).getByTestId("maliyet-farki-notu").textContent)
      .toBe("değer bilinmiyor; maliyet farkı hesaplanmadı");
    // ₺0,00 maliyet ya da "bilinmiyor" kelimesi tek başına yazılmaz
    expect(within(altin).queryByText("₺0,00")).toBeNull();
  });

  it("sayfa başında toplam maliyet → bugün ve kapsam notu (API özeti)", async () => {
    await ac();
    const ozet = screen.getByTestId("maliyet-ozeti");
    expect(ozet.textContent).toContain("Toplam maliyet ₺8.150,00");
    expect(ozet.textContent).toContain("bugün ₺6.226,90");
    expect(ozet.textContent).toContain("−₺1.923,10 (−%23,60)");
    expect(within(ozet).getByTestId("maliyet-kapsami").textContent).toBe(varliklar.maliyet_ozeti?.kapsam_notu);
    expect(screen.queryByTestId("maliyet-ozeti-notu")).toBeNull();
  });

  it("maliyeti bilinen kalem yoksa özet yerine API'nin tek cümlesi", async () => {
    await ac({ ...varliklar, maliyet_ozeti: null,
      maliyet_ozeti_notu: "Maliyeti tam bilinen kalem yok; toplam maliyet farkı gösterilmiyor." });
    expect(screen.queryByTestId("maliyet-ozeti")).toBeNull();
    expect(screen.getByTestId("maliyet-ozeti-notu").textContent)
      .toBe("Maliyeti tam bilinen kalem yok; toplam maliyet farkı gösterilmiyor.");
  });
});

describe("Varlıklar (V-C): düzen ve içerik", () => {
  it("toplam Fraunces ile, ₺ ve kuruş küçük; ekran okuyucu tek sayıyı okur", async () => {
    await ac({ ...varliklar, toplam_tl: "716816.27" });
    const toplam = screen.getByTestId("varlik-toplam-deger");
    expect(toplam.className).toContain("yazi-gosterim");
    expect(toplam.querySelector(".sr-only")?.textContent).toBe("₺716.816,27");
    expect(toplam.textContent).toContain("716.816");
  });

  it("toplam bilinmiyorsa —", async () => {
    await ac();
    expect(screen.getByTestId("varlik-toplam-deger").textContent).toBe("—");
  });

  it("kova başlıkları bölüm başlığı; şerit Genel Bakış sırasında, bu kovanın dilimi parlak", async () => {
    await ac();
    const kova = screen.getByTestId("kova-PLAN_DISI");
    expect(within(kova).getByRole("heading", { level: 2, name: "Plan dışı" }).className).toContain("yazi-gosterim");
    const serit = within(kova).getByTestId("kova-seridi-PLAN_DISI");
    expect([...serit.children].map((c) => [(c as HTMLElement).dataset.testid, (c as HTMLElement).dataset.parlak]))
      .toEqual([["serit-ayak-gram_altin", "hayir"], ["serit-kova-DAGITILMAMIS", "hayir"],
        ["serit-kova-PLAN_DISI", "evet"]]);
    expect(within(serit).getByTestId("serit-kova-DAGITILMAMIS").className).toContain("opacity-15");
    expect(within(serit).getByTestId("serit-kova-PLAN_DISI").className).not.toContain("opacity-15");
    expect(within(serit).getByTestId("serit-kova-PLAN_DISI").style.flexGrow).toBe("0.84");
  });

  it("şerit dilimleri: payı bilinmeyen ya da sıfır dilim ve sıfır bakiyeli kova çizilmez", () => {
    expect(seritDilimleri(varliklar.kovalar).map((d) => d.anahtar))
      .toEqual(["ayak-gram_altin", "kova-DAGITILMAMIS", "kova-PLAN_DISI"]);
  });

  it("satır: ayak adı başlık, fon tam adı ikinci satırda; plan dışında kripto kodu; TL'de ikinci satır yok", async () => {
    await ac();
    const dze = screen.getByTestId("varlik-DZE");
    expect(within(dze).getByRole("heading", { level: 3 }).textContent).toBe("S&P 500");
    expect(within(dze).getByTestId("varlik-ikinci-ad").textContent).toBe("Örnek Endeks Fonu");
    expect(within(screen.getByTestId("varlik-BTC")).getByTestId("varlik-ikinci-ad").textContent).toBe("BTC");
    expect(within(screen.getByTestId("varlik-gram_altin")).queryByTestId("varlik-ikinci-ad")).toBeNull();
    expect(within(screen.getByTestId("varlik-TL")).queryByTestId("varlik-ikinci-ad")).toBeNull();
  });

  it("hesap: kurum · tür; aynı yazılı iki hesapta API'nin okunur adı ve hesap başına tutar", async () => {
    await ac();
    expect(screen.getByTestId("hesap-kt_altin").textContent).toBe("Örnek Banka (uydurma) · altın hesabı");
    const dze = screen.getByTestId("varlik-DZE");
    expect(within(dze).getByTestId("hesap-fon_dze").textContent).toBe("Örnek Banka (uydurma) fon hesabı");
    expect(within(dze).getByText("₺120,00")).toBeTruthy();
    expect(within(dze).getByText("₺80,00")).toBeTruthy();
  });

  it("sağ blok: değer Fraunces, pay, miktar × fiyat (hassasiyet), tarih · kaynak sayısal", async () => {
    await ac();
    const altin = screen.getByTestId("varlik-gram_altin");
    expect(within(altin).getByTestId("varlik-degeri").className).toContain("yazi-gosterim");
    expect(within(altin).getByTestId("varlik-degeri").querySelector(".sr-only")?.textContent).toBe("₺1.000,00");
    expect(within(altin).getByTestId("varlik-payi").textContent).toBe("Pay %5,00");
    expect(within(altin).getByText(/^27,13 gram/).getAttribute("title")).toBe("27,13013454 gram");
    expect(within(altin).getByText("₺5.136,18")).toBeTruthy();
    expect(within(altin).getByTestId("fiyat-etiketi").textContent).toBe("20.11.2026 · elle, banka alış");
    const btc = screen.getByTestId("varlik-BTC");
    expect(within(btc).getByText(/^0,00201596 adet/)).toBeTruthy();
    expect(within(btc).getByText("₺2.989.591")).toBeTruthy();
    const dze = screen.getByTestId("varlik-DZE");
    expect(within(dze).getByText("₺2,003399")).toBeTruthy();
    expect(within(dze).getByTestId("fiyat-etiketi").textContent).toBe("01.09.2026 · TEFAS dosyası · eski");
  });

  it("kripto fiyatı ₺1'in altında 4 anlamlı basamak (₺0 yazılmaz)", async () => {
    const kopya = structuredClone(varliklar);
    const btc = kopya.kovalar[3]!.ayaklar[0]!.varliklar[1]!;
    btc.fiyat = { ...btc.fiyat!, fiyat: "0.58273" };
    await ac(kopya);
    expect(within(screen.getByTestId("varlik-BTC")).getByText("₺0,5827")).toBeTruthy();
  });

  it("eksik fiyat: değer — ve görünür kısa neden", async () => {
    await ac();
    const satir = screen.getByTestId("varlik-TMG");
    expect(within(satir).getByTestId("varlik-degeri").textContent).toBe("—");
    expect(within(satir).getByTestId("deger-notu").textContent).toBe("Fiyat yok (27.11.2026 veya öncesi); değer bilinmiyor.");
  });

  it("bakiyesi sıfır hesap, varlık ve kova gösterilmez", async () => {
    await ac();
    expect(screen.queryByTestId("hesap-borsa_tl")).toBeNull();
    expect(screen.getByTestId("hesap-vadesiz")).toBeTruthy();
    expect(screen.queryByTestId("varlik-UYD")).toBeNull();
    expect(screen.queryByTestId("kova-ACIL")).toBeNull();
    expect(screen.queryByText("Acil durum")).toBeNull();
  });

  it("görünen metinde ham kod yok; tablo yok", async () => {
    await ac();
    const metin = document.body.textContent ?? "";
    expect(metin).not.toMatch(/\b[a-z]+_[a-z_]+\b/);
    expect(metin).not.toMatch(/STRATEJI|DAGITILMAMIS|PLAN_DISI/);
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("ikonlar varlığın renginde; logo yoksa kurum rozeti satırlarda tekrar etmez", async () => {
    await ac();
    expect(screen.getByTestId("tur-gram_altin").className).toContain("text-altin");
    expect(screen.getByTestId("tur-DZE").className).toContain("text-sp500");
    expect(screen.getByTestId("tur-BTC").className).toContain("text-plan-disi");
    expect(screen.queryAllByTestId(/^rozet-/)).toEqual([]);
  });

  it("yerel logo varsa kurum ve varlık simgesi yüklenir (yalnızca yerel adres)", async () => {
    await ac(varliklar, { ornekborsa: "/yerel-logolar/ornekborsa.svg", BTC: "/yerel-logolar/BTC.png" });
    expect((await screen.findByTestId("logo-ornekborsa")).getAttribute("src")).toBe("/yerel-logolar/ornekborsa.svg");
    expect(screen.getByTestId("logo-BTC").getAttribute("src")).toBe("/yerel-logolar/BTC.png");
  });

  it("sayfa notu: ağırlık, sıfır bakiye ve çubuk açıklaması", async () => {
    await ac();
    const notu = screen.getByTestId("sayfa-notu").textContent ?? "";
    expect(notu).toContain(varliklar.agirlik_aciklama);
    expect(notu).toContain("Bakiyesi sıfır hesaplar gösterilmez.");
    expect(notu).toContain(CUBUK_ACIKLAMASI);
  });

  it("boş veritabanı", async () => {
    api({ ...varliklar, bos: true });
    cizim(<Varliklar />);
    expect(await screen.findByText(/Veritabanında henüz işlem yok/)).toBeTruthy();
    expect(screen.queryByTestId("varlik-BTC")).toBeNull();
    expect(screen.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
  });

  it("yüklenirken ve hatada da sayfa başlığı (h1) var", async () => {
    sahteFetch((yol) => (yol === "/api/varliklar" ? { durum: 503, govde: { detail: "Veritabanı kilitli." } }
      : yol === "/api/logolar" ? { govde: { dosyalar: {} } } : undefined));
    cizim(<Varliklar />);
    expect(screen.getByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
    expect(screen.getByTestId("yukleniyor").textContent).toBe("Varlıklar yükleniyor.");
    expect(await screen.findByText("Veritabanı kilitli.")).toBeTruthy();
  });
});

describe("Varlıklar: vadeli katılma (Parça 2b)", () => {
  const vade = { baslangic: "2026-11-14", bitis: "2026-12-21", kalan_gun: 22, anapara_tl: "30000.00",
    beklenen_kar_payi_tl: "1322.88" };

  /** Dağıtılmamış nakitteki tek görünür TL hesabına (vadesiz) vade ekler. */
  function vadeliVeri(vadeler: (typeof vade)[]) {
    const kopya = structuredClone(varliklar);
    const tl = kopya.kovalar[2]!.ayaklar[0]!.varliklar[0]!;
    tl.hesaplar[0]!.vadeler = vadeler;
    return kopya;
  }

  it("vade tarihi hesap satırının altında küçük ('vade 21.12'); beklenen kâr payı 'bilgi', değer değişmez", async () => {
    await ac(vadeliVeri([vade]));
    const satir = screen.getByTestId("varlik-TL");
    const notu = within(satir).getByTestId("vade-notu");
    expect(notu.textContent).toBe("vade 21.12 · beklenen kâr payı ₺1.322,88 (bilgi)");
    expect(notu.className).toContain("text-etiket");
    expect(within(satir).getByTestId("varlik-degeri").querySelector(".sr-only")?.textContent).toBe("₺30.000,00");
    expect(within(satir).queryByText("₺31.322,88")).toBeNull();
    expect(screen.getByTestId("sayfa-notu").textContent).toContain(varliklar.vade_aciklama);
  });

  it("oran girilmemişse yalnızca vade; dolmuşsa '(doldu)'", async () => {
    await ac(vadeliVeri([{ ...vade, beklenen_kar_payi_tl: null as unknown as string, kalan_gun: -2, bitis: "2026-11-25" }]));
    expect(screen.getByTestId("vade-notu").textContent).toBe("vade 25.11 (doldu)");
  });

  it("vadesi olmayan sayfada vade satırı ve açıklaması yok", async () => {
    await ac();
    expect(screen.queryByTestId("vade-notu")).toBeNull();
    expect(screen.getByTestId("sayfa-notu").textContent).not.toContain("kâr payı");
  });

  it("bir yıldan uzak vade tam tarihle yazılır", () => {
    expect(vadeTarihi({ ...vade, bitis: "2028-01-05", kalan_gun: 770 })).toBe("05.01.2028");
    expect(vadeTarihi(vade)).toBe("21.12");
  });
});
