// @vitest-environment jsdom
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { girisBelleginiSifirla, HAREKET_SURESI_MS } from "../bilesenler/hareket";
import type { Olcu } from "../bilesenler/Segmentler";
import { hareketTercihi } from "../test/kurulum";
import { adim, aylikSeri, genelBakis, kurallar } from "../test/veri";
import { cizim, sahteFetch } from "../test/yardimci";
import { GenelBakis } from "./GenelBakis";

vi.mock("@number-flow/react", () => ({
  default: (p: { value: number; prefix?: string; animated?: boolean; format?: Intl.NumberFormatOptions }) => (
    <span data-rakam="" data-animated={String(p.animated)}>
      {p.prefix}{new Intl.NumberFormat("tr-TR", p.format).format(p.value)}
    </span>
  ),
}));

type Yanit = { durum?: number; govde: unknown };

function api(ozel: Record<string, Yanit> = {}) {
  return sahteFetch((yol) => {
    if (yol in ozel) return ozel[yol];
    if (yol.startsWith("/api/genel-bakis")) {
      const donem = new URL(yol, "http://127.0.0.1").searchParams.get("donem") as "ay" | "ceyrek" | null;
      return { govde: genelBakis(donem ?? "ay") };
    }
    if (yol === "/api/aylik-seri") return { govde: aylikSeri };
    if (yol === "/api/kurallar") return { govde: kurallar };
    if (yol === "/api/logolar") return { govde: { dosyalar: {} } };
    return undefined;
  });
}

/** Üst çubuktaki ölçü seçicinin yerine: düğmeyle ölçü değiştiren sarmalayıcı. */
function Kap({ ilk = "nominal" }: { ilk?: Olcu }) {
  const [olcu, setOlcu] = useState<Olcu>(ilk);
  return (
    <>
      <button type="button" onClick={() => setOlcu(olcu === "nominal" ? "reel" : "nominal")}>ölçü değiştir</button>
      <GenelBakis olcu={olcu} />
    </>
  );
}

const rakamlar = () => Array.from(document.querySelectorAll<HTMLElement>("[data-rakam]"));
const TOPLAM = "₺716.816,27";

beforeEach(() => girisBelleginiSifirla());

describe("Genel Bakış: ilk ekran", () => {
  it("yüklenirken sakin tek cümle; spinner ve iskelet yok", () => {
    api();
    cizim(<Kap />);
    expect(screen.getByTestId("yukleniyor").textContent).toBe("Özet yükleniyor.");
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.queryByTestId("iskelet")).toBeNull();
  });

  it("manşet API'den, tek amber vurgu; dengeleme uzun tarihle; açılışta rakam geçişi yok", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("manset").textContent).toBe("Bu ay yapacak bir şey yok, dengelemeye 34 gün kaldı.");
    const vurgu = screen.getByTestId("manset-vurgu");
    expect(vurgu.textContent).toBe("34 gün");
    expect(vurgu.className).toContain("text-vurgu");
    expect(document.querySelectorAll(".text-vurgu").length).toBe(1);
    expect(screen.getByTestId("dengeleme-tarihi").textContent).toBe("Yıllık dengeleme: 31 Aralık");
    expect(rakamlar().length).toBeGreaterThan(0);
    expect(rakamlar().every((r) => r.dataset.animated === "false")).toBe(true);
  });

  it("toplam: ekran okuyucu tek sayıyı okur; ₺ ve kuruş ayrı (küçük); alt etiket uzun tarihle", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const toplam = screen.getByTestId("toplam-deger");
    expect(within(toplam).getByText(TOPLAM).className).toContain("sr-only");
    const gorunen = Array.from(toplam.querySelectorAll("[aria-hidden='true']")).map((o) => o.textContent);
    expect(gorunen).toEqual(["₺", "716.816", ",27"]);
    expect(screen.getByTestId("toplam-etiketi").textContent)
      .toBe("Bugünkü fiyatla değer (vergi ve masraf öncesi) · 27 Kasım fiyatlarıyla");
  });

  it("nominal: ana rakam, yanında reel nedeni (reel RAKAM yok); bağlam satırı", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("+%6,54");
    expect(screen.getByTestId("reel-bekleniyor").textContent).toBe("nominal · reel: Kasım TÜFE'si 5 Aralık'ta");
    expect(within(screen.getByTestId("degisim-ikincil")).queryByText(/%/)).toBeNull();
    expect(screen.getByTestId("degisim-baglami").textContent).toBe("31 Ekim'den bugüne");
  });

  it("şelale: adımlar API sırasıyla, konum ve genişlik API yüzdesi, doğrudan etiketli; kırmızı/yeşil yok", async () => {
    hareketTercihi.azaltilmis = true; // çubuklar ilk çizimde yerinde
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const selale = screen.getByTestId("selale");
    expect(within(selale).getAllByRole("listitem").map((l) => l.dataset.testid))
      .toEqual(["selale-baslangic", "selale-yeni_para", "selale-fiyat", "selale-bitis"]);
    expect(screen.getByTestId("selale-yeni_para").textContent)
      .toBe("Yeni eklenen para+₺31.500,00toplam değişimde %42,83");
    const cubuk = screen.getByTestId("selale-cubuk-fiyat");
    expect([cubuk.style.left, cubuk.style.width]).toEqual(["94.13%", "5.87%"]);
    // Ara adım en az 4 px görünür; uçlar 2 px
    expect(cubuk.className).toContain("min-w-1");
    expect(screen.getByTestId("selale-cubuk-bitis").className).toContain("min-w-[2px]");
    // Gerçek şelale: her adım önceki ara toplamın ucuna kesik çizgiyle bağlı (konum API'den); başlangıçta bağ yok
    expect(screen.queryByTestId("selale-bag-baslangic")).toBeNull();
    expect(screen.getByTestId("selale-bag-yeni_para").style.left).toBe("calc(89.74% - 0.5px)");
    expect(screen.getByTestId("selale-bag-fiyat").style.left).toBe("calc(94.13% - 0.5px)");
    expect(screen.getByTestId("selale-bag-bitis").style.left).toBe("calc(100% - 0.5px)");
    // Pay yalnızca ara adımlarda (API); uçlarda yok
    expect(screen.getByTestId("selale-pay-fiyat").textContent).toBe("toplam değişimde %57,17");
    expect(screen.queryByTestId("selale-pay-bitis")).toBeNull();
    expect(cubuk.className).toContain("bg-selale-fiyat");
    expect(screen.getByTestId("selale-cubuk-baslangic").className).toContain("bg-selale-uc");
    expect(selale.innerHTML).not.toMatch(/red|green|kirmizi|yesil|text-hata/);
  });

  it("hedeften fark işaretli, nötr renk; en eksik ayak etiketi API'nin ayağında", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const farklar = screen.getAllByTestId("hedeften-fark");
    expect(farklar.map((f) => f.textContent)).toEqual(["+1,58 puan · +₺8.276,34", "−2,47 puan · −₺12.974,06"]);
    for (const f of farklar) expect(f.closest("p")?.className).toContain("text-ikincil");
    expect(within(screen.getByTestId("ayak-tl_mevduat")).getByTestId("en-eksik").textContent)
      .toBe("en eksik ayak · kural 1: yeni para buraya");
    expect(within(screen.getByTestId("ayak-gram_altin")).queryByTestId("en-eksik")).toBeNull();
  });

  it("ayak çubuğu: ±5 bandı, hedefi aşan açık ton, eksik kısım çerçeveli; konumlar API'den", async () => {
    hareketTercihi.azaltilmis = true;
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const altin = screen.getByTestId("ayak-cubugu-gram_altin");
    const bant = within(altin).getByTestId("ayak-bandi");
    expect([bant.style.left, bant.style.width]).toEqual(["40%", "20%"]);
    expect(within(altin).getByTestId("ayak-fazla").style.width).toBe("3.16%");
    expect(within(altin).queryByTestId("ayak-eksik")).toBeNull();
    const tl = screen.getByTestId("ayak-cubugu-tl_mevduat");
    expect(within(tl).getByTestId("ayak-eksik").className).toContain("border");
    expect(within(tl).getByTestId("ayak-hedefi").style.left).toBe("calc(50% - 1px)");
  });

  it("henüz alınmamış ayak: tutar yerine 'henüz alınmadı', çerçeveli hedef alanı", async () => {
    const veri = genelBakis();
    const sp = { ...veri.strateji.ayaklar[1]!, ayak: "sp500", ad: "S&P 500", deger_tl: "0.00", agirlik_yuzde: "0.00",
      alinmadi: true, cubuk: { ...veri.strateji.ayaklar[1]!.cubuk, dolu_genislik: "0.00", eksik_bas: "0.00",
        eksik_genislik: "50.00" } };
    veri.strateji.ayaklar.push(sp);
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const satir = screen.getByTestId("ayak-sp500");
    expect(within(satir).getByTestId("ayak-tutari").textContent).toBe("henüz alınmadı");
    expect(within(satir).getByTestId("ayak-eksik").style.width).toBe("50%");
  });
});

describe("Genel Bakış: dönem segmenti", () => {
  it("dönem verilmeden istenir (varsayılanı API seçer); seçili olan radyo, amber kayan alt çizgi", async () => {
    const f = api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(f.mock.calls.map((c) => String(c[0]))).toContain("/api/genel-bakis");
    const grup = screen.getByRole("radiogroup", { name: "Dönem" });
    expect(within(grup).getByRole("radio", { name: "Ay" }).getAttribute("aria-checked")).toBe("true");
    expect(screen.getByTestId("donem-gostergesi").className).toContain("bg-vurgu");
  });

  it("dönem değişince rakam geçişi açılır, süre dolunca kapanır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await kullanici.click(screen.getByRole("radio", { name: "Çeyrek" }));
    const yeni = await screen.findByText("+%4,10");
    expect(yeni.dataset.animated).toBe("true");
    expect(screen.getByRole("radio", { name: "Çeyrek" }).getAttribute("aria-checked")).toBe("true");
    await waitFor(() => expect(screen.getByText("+%4,10").dataset.animated).toBe("false"),
      { timeout: HAREKET_SURESI_MS + 1000 });
  });

  it("dönem başı olmayan seçenek aria-disabled: seçilmez, nedeni ipucunda ve aria-describedby ile", async () => {
    const f = api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const yil = screen.getByRole("radio", { name: "Yıl" });
    expect(yil.getAttribute("aria-disabled")).toBe("true");
    const neden = screen.getByTestId("donem-nedeni-yil");
    expect(neden.textContent).toBe("31 Aralık 2025'te değer yoktu");
    expect(yil.getAttribute("aria-describedby")).toBe(neden.id);
    expect(neden.className).toContain("hidden");
    await kullanici.hover(yil);
    expect(neden.className).not.toContain("hidden");
    await kullanici.click(yil);
    expect(yil.getAttribute("aria-checked")).toBe("false");
    expect(f.mock.calls.map((c) => String(c[0]))).not.toContain("/api/genel-bakis?donem=yil");
  });

  it("klavye: ok tuşları seçer, seçilemeyende yalnızca odaklanır; tek Tab durağı", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const radyolar = within(screen.getByRole("radiogroup", { name: "Dönem" })).getAllByRole("radio");
    expect(radyolar.map((r) => r.tabIndex)).toEqual([0, -1, -1, -1]);
    radyolar[0]!.focus();
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(radyolar[1]);
    await waitFor(() => expect(radyolar[1]!.getAttribute("aria-checked")).toBe("true"));
    await kullanici.keyboard("{ArrowRight}");
    // Yıl seçilemez: odak gelir, seçim Çeyrek'te kalır, neden görünür
    expect(document.activeElement).toBe(radyolar[2]);
    expect(radyolar[1]!.getAttribute("aria-checked")).toBe("true");
    expect(screen.getByTestId("donem-nedeni-yil").className).not.toContain("hidden");
    await kullanici.keyboard("{End}");
    expect(document.activeElement).toBe(radyolar[3]);
    await waitFor(() => expect(radyolar[3]!.getAttribute("aria-checked")).toBe("true"));
  });
});

describe("Genel Bakış: Nominal/Reel", () => {
  it("reel DEĞİŞTİRİR: değişim (reel dönem, rakam geçişli), bağlam, şelale (reel TL, eksi adım taralı)", async () => {
    hareketTercihi.azaltilmis = false;
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await kullanici.click(screen.getByText("ölçü değiştir"));
    const birincil = screen.getByTestId("degisim-birincil");
    expect(birincil.textContent).toBe("−%1,21");
    expect(within(birincil).getByText("−%1,21").dataset.animated).toBe("true");
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("reel · nominal +%1,65");
    expect(screen.getByTestId("degisim-baglami").textContent).toBe("30 Eylül'den 31 Ekim'e");
    expect(screen.getByTestId("selale-baslangic").textContent).toContain("30 Eylül değeri, Ekim TL'siyle");
    const fiyat = screen.getByTestId("selale-fiyat");
    expect(fiyat.dataset.isaret).toBe("eksi");
    expect(fiyat.textContent).toContain("−₺7.425,38");
    expect(screen.getByTestId("selale-cubuk-fiyat").className).toContain("tarali-eksi");
  });

  it("reel DEĞİŞTİRMEZ: toplam, dağılım şeridi, ayak ağırlıkları ve çubukları, kova tutarları", async () => {
    hareketTercihi.azaltilmis = true;
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const anlik = () => ({
      toplam: screen.getByTestId("toplam-deger").textContent,
      serit: screen.getAllByTestId(/^dilim-/).map((d) => `${d.dataset.testid}:${d.style.flexGrow}`).join("|"),
      agirlik: screen.getAllByTestId("ayak-agirligi").map((a) => a.textContent).join("|"),
      cubuk: screen.getAllByTestId("ayak-dolu").map((c) => c.style.width).join("|"),
      kova: screen.getByTestId("kovalar").textContent,
    });
    const once = anlik();
    await kullanici.click(screen.getByText("ölçü değiştir"));
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("−%1,21");
    expect(anlik()).toEqual(once);
  });

  it("reel dönem yoksa nedeni ve bugüne kadarki nominal", async () => {
    const veri = genelBakis();
    veri.toplam.reel_donem = null;
    veri.toplam.reel_donem_notu = "Reel değişim henüz yok: ilk kayıt 15 Kasım. Kasım TÜFE'si 5 Aralık'ta.";
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap ilk="reel" />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("birincil-notu").textContent).toBe(veri.toplam.reel_donem_notu);
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("nominal +%6,54 · 31 Ekim'den bugüne");
    expect(screen.queryByTestId("selale")).toBeNull();
  });

  it("prefers-reduced-motion açıkken seçim değişse de geçiş yok", async () => {
    hareketTercihi.azaltilmis = true;
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await kullanici.click(screen.getByText("ölçü değiştir"));
    expect(rakamlar().every((r) => r.dataset.animated === "false")).toBe(true);
  });
});

describe("Genel Bakış: durumlar", () => {
  it("yeni fiyat yoksa büyük %0,00 yerine API cümlesi; şelalede fiyat adımı yok", async () => {
    const veri = genelBakis();
    Object.assign(veri.toplam.donem, {
      nominal_yuzde: "0.00", piyasa_etkisi_tl: "0.00", yeni_fiyat_yok: true, acilistan: true,
      yeni_fiyat_notu: "Açılıştan beri yeni fiyat girilmedi; fiyat değişimi ilk fiyat güncellemesinden sonra görünür.",
      baglam: "15 Kasım açılışından bugüne",
      selale: [adim("baslangic", "15 Kasım açılış değeri", "183232.28", "0.00", "82.64"),
        adim("yeni_para", "Yeni eklenen para", "38500.00", "82.64", "17.36"),
        adim("bitis", "Bugün", "221732.28", "0.00", "100.00")],
    });
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("yeni-fiyat-yok").textContent).toBe(veri.toplam.donem.yeni_fiyat_notu);
    expect(screen.queryByTestId("degisim-birincil")).toBeNull();
    expect(screen.getByTestId("degisim").textContent).not.toContain("%0,00");
    expect(screen.queryByTestId("selale-fiyat")).toBeNull();
    expect(screen.getByTestId("degisim-baglami").textContent).toBe("15 Kasım açılışından bugüne");
  });

  it("yaklaşık değer: ≈ ve bağlam; ayrıntı tıklanınca açılan dipnotta (okunur adla)", async () => {
    const veri = genelBakis();
    veri.toplam.donem.yaklasik_notu = "yaklaşık: Gram altın açılış değeri 19.11 fiyatıyla";
    api({ "/api/genel-bakis": { govde: veri } });
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const dugme = screen.getByTestId("yaklasik-dugmesi");
    expect(dugme.textContent).toContain("≈");
    expect(dugme.getAttribute("aria-expanded")).toBe("false");
    expect(screen.getByTestId("yaklasik-notu").className).toContain("sr-only");
    await kullanici.click(dugme);
    expect(dugme.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByTestId("yaklasik-notu").className).not.toContain("sr-only");
    expect(screen.getByTestId("yaklasik-notu").textContent).toBe("yaklaşık: Gram altın açılış değeri 19.11 fiyatıyla");
  });

  it("boş veritabanı tek cümle", async () => {
    const veri = genelBakis();
    veri.bos = true;
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    expect(await screen.findByText(/Veritabanında henüz işlem yok/)).toBeTruthy();
  });

  it("veritabanı kilitli (503): API'nin mesajı, ikonla", async () => {
    api({ "/api/genel-bakis": { durum: 503, govde: { detail: "Veritabanı şu an kilitli." } } });
    cizim(<Kap />);
    const mesaj = await screen.findByRole("alert");
    expect(mesaj.textContent).toBe("Veritabanı şu an kilitli.");
    expect(mesaj.querySelector("svg")).not.toBeNull();
  });

  it("API'ye ulaşılamadı", async () => {
    sahteFetch(() => { throw new TypeError("ağ"); });
    cizim(<Kap />);
    expect((await screen.findByRole("alert")).textContent).toContain("API'ye ulaşılamadı");
  });
});

describe("Genel Bakış: dağılım ve bağlantılı vurgulama", () => {
  it("şerit: strateji ayakları önce, sonra kovalar; plan dışı taralı; strateji/strateji dışı ayrımı API'den", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getAllByTestId(/^dilim-/).map((d) => d.dataset.testid)).toEqual([
      "dilim-ayak-gram_altin", "dilim-ayak-tl_mevduat", "dilim-kova-ACIL", "dilim-kova-DAGITILMAMIS",
      "dilim-kova-PLAN_DISI"]);
    expect(screen.getByTestId("dilim-kova-PLAN_DISI").className).toContain("tarali-plan");
    expect(screen.getByTestId("dilim-kova-ACIL").className).toContain("bg-kova-acil");
    expect(screen.getByTestId("dilim-kova-ACIL").className).toContain("ml-1");
    expect(screen.getByTestId("dagilim-gruplari").textContent).toBe("Strateji portföyü %73,14Strateji dışı %26,86");
  });

  it("taralı plan dışı diliminde yüzde düz renkli etiket alanında; dilim taralı kalır; diğer dilimlerde alan yok", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const plan = screen.getByTestId("dilim-kova-PLAN_DISI");
    expect(plan.className).toContain("tarali-plan");
    const alan = within(plan).getByTestId("etiket-alani-kova-PLAN_DISI");
    expect(alan.className).toContain("bg-plan-disi");
    expect(alan.textContent).toMatch(/^%\d+,\d{2}$/);
    // Dış + iç boşluk = diğer dilimlerin px-2.5'i (yazının yeri ve sığma ölçüsü aynı)
    expect(alan.parentElement?.classList.contains("px-1")).toBe(true);
    expect(alan.classList.contains("px-1.5")).toBe(true);
    expect(screen.getAllByTestId(/^etiket-alani-/)).toHaveLength(1);
    for (const dilim of screen.getAllByTestId(/^dilim-/).filter((d) => d !== plan)) {
      expect(dilim.querySelector(".bg-plan-disi")).toBeNull();
      expect(dilim.querySelector("[data-etiket]")?.className).toContain("px-2.5");
    }
  });

  it("dilime gelince diğerleri soluklaşır ve ilgili satır vurgulanır; satıra gelince dilim", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await kullanici.hover(screen.getByTestId("dilim-ayak-gram_altin"));
    expect(screen.getByTestId("ayak-gram_altin").dataset.vurgu).toBe("evet");
    expect(screen.getByTestId("ayak-gram_altin").className).toContain("border-ikincil");
    expect(screen.getByTestId("ayak-tl_mevduat").className).toContain("opacity-45");
    expect(screen.getByTestId("dilim-kova-ACIL").className).toContain("opacity-35");
    await kullanici.unhover(screen.getByTestId("dilim-ayak-gram_altin"));
    expect(screen.getByTestId("ayak-tl_mevduat").className).not.toContain("opacity-45");
    await kullanici.hover(screen.getByTestId("kova-ACIL"));
    expect(screen.getByTestId("dilim-kova-ACIL").dataset.vurgu).toBe("evet");
    expect(screen.getByTestId("dilim-ayak-gram_altin").className).toContain("opacity-35");
  });

  it("klavye odağı da vurgular; şerit tek Tab durağı, ok tuşlarıyla gezilir", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const dilimler = screen.getAllByTestId(/^dilim-/);
    expect(dilimler.filter((d) => d.tabIndex === 0)).toHaveLength(1);
    dilimler[0]!.focus();
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(dilimler[1]);
    expect(screen.getByTestId("ayak-tl_mevduat").dataset.vurgu).toBe("evet");
  });

  it("kovalar: renk karesi yerine kova renginde ikon; acil hedef çubuğu API genişliğiyle; tampon notu", async () => {
    hareketTercihi.azaltilmis = true;
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("kova-ikonu-ACIL").className).toContain("text-kova-acil");
    expect(screen.getByTestId("kova-ikonu-DAGITILMAMIS").className).toContain("text-kova-nakit");
    expect(screen.getByTestId("kova-ikonu-PLAN_DISI").className).toContain("text-plan-disi");
    const acil = screen.getByTestId("kova-ACIL");
    expect((within(acil).getByTestId("acil-cubuk").firstElementChild as HTMLElement).style.width).toBe("80%");
    expect(acil.textContent).toContain("%80,00, ₺30.000,00 kaldı (hedef ₺150.000,00)");
    expect(screen.getByTestId("kova-DAGITILMAMIS").textContent).toContain("Tampon tanımlı değil");
  });
});

describe("Genel Bakış: grafik ve zaman şeridi", () => {
  it("okuma satırı varsayılan son nokta; ok tuşlarıyla aylar arasında gezinir; yüzen ipucu yok", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const satir = await screen.findByTestId("okuma-satiri");
    expect(satir.getAttribute("aria-live")).toBe("polite");
    expect(satir.textContent).toBe("27 Kasım (bugün)Toplam varlık ₺716.816,27Yatırılan para ₺592.500,00");
    screen.getByTestId("aylik-grafik").focus();
    await kullanici.keyboard("{ArrowLeft}");
    expect(screen.getByTestId("okuma-tarihi").textContent).toBe("Ekim 2026 sonu");
    expect(screen.getByTestId("okuma-satiri").textContent).toContain("₺643.262,60");
    await kullanici.keyboard("{Home}");
    expect(screen.getByTestId("okuma-tarihi").textContent).toBe("Eylül 2026 sonu");
    expect(document.querySelector(".recharts-tooltip-wrapper .recharts-default-tooltip")).toBeNull();
  });

  it("okuma satırında olay notu; reelde TÜFE'si beklenen noktada değer yok cümlesi", async () => {
    const seri = structuredClone(aylikSeri);
    seri.noktalar[0]!.olaylar = ["13 Eylül açılış"];
    api({ "/api/aylik-seri": { govde: seri } });
    const kullanici = userEvent.setup();
    cizim(<Kap ilk="reel" />);
    await screen.findByTestId("toplam-deger");
    // Reelde varsayılan: değeri olan son nokta (Ekim sonu)
    expect((await screen.findByTestId("okuma-tarihi")).textContent).toBe("Ekim 2026 sonu");
    screen.getByTestId("aylik-grafik").focus();
    await kullanici.keyboard("{End}");
    expect(screen.getByTestId("okuma-satiri").textContent).toContain("Reel değer yok: TÜFE'si henüz yayımlanmadı.");
    await kullanici.keyboard("{Home}");
    expect(screen.getByTestId("okuma-olayi").textContent).toBe("13 Eylül açılış");
  });

  it("reel: kesik çizginin anlamı grafiğin altındaki notta (tarih API'den); grafiğin içinde yazı yok", async () => {
    api();
    cizim(<Kap ilk="reel" />);
    expect((await screen.findByTestId("reel-bekleyen-aciklama")).textContent)
      .toBe("Kesik dikey çizgi: TÜFE bekleniyor, Kasım TÜFE'si 05.12'de");
    expect(screen.getByTestId("aylik-grafik").textContent).not.toContain("TÜFE bekleniyor");
  });

  it("kısa geçmiş: grafik yerine API cümlesi ve zaman şeridi (tarihler, konumlar API'den)", async () => {
    const seri = structuredClone(aylikSeri);
    seri.grafik_notu = "Aylık grafik ilk ay sonundan sonra oluşur (30.11).";
    seri.reel_grafik_notu = seri.grafik_notu;
    seri.noktalar = seri.noktalar.slice(-1);
    seri.zaman_seridi = [
      { turler: ["acilis"], tarih: "2026-11-15", etiket: "15 Kasım açılış", konum_yuzde: "0.00" },
      { turler: ["bugun", "ilk_ay_sonu"], tarih: "2026-11-30", etiket: "bugün · 30 Kasım: aylık grafik bu gün başlar",
        konum_yuzde: "32.61" },
      { turler: ["dengeleme"], tarih: "2026-12-31", etiket: "31 Aralık dengeleme", konum_yuzde: "100.00" },
    ];
    api({ "/api/aylik-seri": { govde: seri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect((await screen.findByTestId("grafik-yerine")).textContent).toContain(seri.grafik_notu);
    expect(screen.queryByTestId("aylik-grafik")).toBeNull();
    const serit = screen.getByTestId("zaman-seridi");
    // Ekran okuyucu yalnızca etiket listesini okur; çizim (konumlar API'den) aria-hidden
    expect(within(within(serit).getByRole("list", { name: "Zaman şeridi" })).getAllByRole("listitem")
      .map((l) => l.textContent)).toEqual(seri.zaman_seridi?.map((i) => i.etiket));
    expect(within(serit).getByTestId("zaman-cizgisi").getAttribute("aria-hidden")).toBe("true");
    expect([...within(serit).getByTestId("zaman-cizgisi").querySelectorAll("li")]
      .map((l) => [l.textContent, l.style.left])).toEqual([
      ["15 Kasım açılış", "0%"], ["bugün · 30 Kasım: aylık grafik bu gün başlar", "32.61%"],
      ["31 Aralık dengeleme", "100%"]]);
  });
});

describe("Genel Bakış: Veri durumu, Kurallarım, metinler", () => {
  it("Veri durumu çerçeveli; yedek, TÜFE ve fiyat tazeliği; fiyatı olmayan okunur adla", async () => {
    const veri = genelBakis();
    veri.tazelik.fiyatsiz = ["COINC"];
    veri.tazelik.fiyatsiz_adlari = ["Örnek coin C (demo)"];
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const bolum = screen.getByTestId("veri-durumu");
    expect(bolum.className).toContain("border");
    expect(screen.getByTestId("son-yedek").textContent).toBe("Demo: yedek denetimi yapılmıyor.");
    expect(screen.getByTestId("tazelik").textContent).toContain("Fiyatı olmayan: Örnek coin C (demo)");
    expect(bolum.textContent).not.toContain("COINC");
    expect(within(bolum).getByTestId("tur-gram_altin")).toBeTruthy();
  });

  it("Kurallarım numaralı (kural 1 en eksik ayak kuralı); 'Nasıl hesaplanır' açar", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const dugme = screen.getByRole("button", { name: "Kurallarım" });
    expect(dugme.getAttribute("aria-expanded")).toBe("false");
    expect(document.getElementById("kurallarim-icerik")?.hasAttribute("inert")).toBe(true);
    await kullanici.click(screen.getByRole("button", { name: "Nasıl hesaplanır" }));
    await waitFor(() => expect(dugme.getAttribute("aria-expanded")).toBe("true"));
    const maddeler = document.querySelectorAll("#kurallarim-icerik ol > li");
    expect(maddeler[0]?.textContent).toMatch(/^Her ayın yeni parası strateji portföyünde en eksik ayağa/);
    expect(screen.getByTestId("degisim-yontemi").textContent).toContain("Yeni para hariç");
  });

  it("görünen metinde ham kod yok (ayak, kova, hesap kodları)", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await screen.findByTestId("okuma-satiri");
    const metin = document.body.textContent ?? "";
    for (const kod of ["gram_altin", "tl_mevduat", "sp500", "bist100", "STRATEJI", "ACIL", "DAGITILMAMIS",
      "PLAN_DISI", "fon_dze", "kt_altin"]) {
      expect(metin.includes(kod), kod).toBe(false);
    }
  });

  it("Tab sırası: manşetten sonra dönem, şelale yok sayılır, grafik odaklanır", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    await screen.findByTestId("aylik-grafik");
    fireEvent.keyDown(screen.getByTestId("aylik-grafik"), { key: "ArrowLeft" });
    expect(screen.getByTestId("okuma-tarihi").textContent).toBe("Ekim 2026 sonu");
  });
});

describe("Genel Bakış: denetim düzeltmeleri", () => {
  it("iki ölçünün rakamı aynı nedenle yoksa neden bir kez yazılır", async () => {
    const veri = genelBakis();
    const neden = "Değeri bilinmeyen hesap var; değişim hesaplanamadı.";
    Object.assign(veri.toplam.donem, { nominal_yuzde: null, nominal_notu: neden, selale: null,
      reel: { yuzde: null, gecici: false, notu: neden } });
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("nominal · reel —");
    expect(screen.getByTestId("birincil-notu").textContent).toBe(neden);
    expect(screen.getByTestId("degisim").textContent?.split(neden).length).toBe(2);
  });

  it("toplam bilinmiyorsa: büyük rakam yerine —, okunur adla neden; dağılım çizilmez", async () => {
    const veri = genelBakis();
    veri.toplam.deger_tl = null;
    veri.toplam.eksik = ["coin_c"];
    veri.toplam.eksik_adlari = ["Uydurma Kripto Borsası (demo) kripto hesabı"];
    for (const k of veri.kovalar) k.toplam_icindeki_yuzde = null;
    veri.dagilim_gruplari = [];
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    expect((await screen.findByTestId("toplam-deger")).textContent).toBe("—");
    expect(screen.getByTestId("toplam-kart").textContent)
      .toContain("Değeri bilinmeyen hesap var: Uydurma Kripto Borsası (demo) kripto hesabı.");
    expect(screen.getByTestId("toplam-kart").textContent).not.toContain("coin_c");
    expect(screen.getByText("Değeri bilinmeyen hesap olduğu için dağılım çizilmedi.")).toBeTruthy();
    expect(screen.queryByTestId("dagilim-seridi")).toBeNull();
  });

  it("uzun manşet kırpılmaz: tam metin, bir kademe küçük yazı", async () => {
    const veri = genelBakis();
    veri.ana_mesaj = { tur: "uyari", vurgu: null, aciklama: null, digerleri: [],
      metin: "Örnek Katılım Bankası B (demo) katılma hesabı (Acil durum): vade 22 gün sonra (22.12.2026) doluyor." };
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const manset = screen.getByTestId("manset");
    expect(manset.textContent).toBe(veri.ana_mesaj.metin);
    expect(manset.dataset.uzun).toBe("evet");
    expect(manset.innerHTML).not.toContain("line-clamp");
  });

  it("uyarı manşeti bir kademe küçük, ikon satır başında; olağan bilgi mesajı tam boy (tür API'den)", async () => {
    const veri = genelBakis();
    veri.ana_mesaj = { tur: "uyari", vurgu: null, aciklama: null, digerleri: [],
      metin: "35 günden eski fiyat: Gram gümüş (21 Ekim)." };
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const manset = screen.getByTestId("manset");
    expect(manset.dataset.tur).toBe("uyari");
    expect(manset.className).toContain("sm:text-manset-uyari");
    expect(manset.className).not.toMatch(/sm:text-manset(\s|$)/);
    expect(manset.firstElementChild?.tagName.toLowerCase()).toBe("svg");
  });

  it("bilgi manşeti tam boy", async () => {
    api();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    const manset = screen.getByTestId("manset");
    expect(manset.dataset.tur).toBe("bilgi");
    expect(manset.className).toMatch(/sm:text-manset(\s|$)/);
  });

  it("reelde yeni fiyat yok cümlesi kullanılmaz: TÜFE etkisi reel rakam ve şelaleyle görünür", async () => {
    hareketTercihi.azaltilmis = true;
    const veri = genelBakis();
    veri.toplam.reel_donem!.yeni_fiyat_yok = true;
    veri.toplam.reel_donem!.yeni_fiyat_notu = "30 Eylül'den beri yeni fiyat girilmedi; fiyat değişimi ilk fiyat güncellemesinden sonra görünür.";
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap ilk="reel" />);
    await screen.findByTestId("toplam-deger");
    expect(screen.queryByTestId("yeni-fiyat-yok")).toBeNull();
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("−%1,21");
    expect(screen.getByTestId("selale-fiyat").dataset.isaret).toBe("eksi");
  });

  it("eşit en eksik ayaklar: etiket satırlarda tekrar etmez, grubun altında bir kez (adlar API'de)", async () => {
    const veri = genelBakis();
    veri.strateji.en_eksik_ayaklar = ["gram_altin", "tl_mevduat"];
    veri.strateji.en_eksik_etiketi = "Gram altın, TL mevduat eşit en eksik · kural 1: yeni para bunlara bölünür";
    api({ "/api/genel-bakis": { govde: veri } });
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    expect(screen.getAllByTestId("en-eksik").map((e) => e.textContent))
      .toEqual(["Gram altın, TL mevduat eşit en eksik · kural 1: yeni para bunlara bölünür"]);
    expect(within(screen.getByTestId("ayak-gram_altin")).queryByTestId("en-eksik")).toBeNull();
    expect(within(screen.getByTestId("ayak-tl_mevduat")).queryByTestId("en-eksik")).toBeNull();
  });

  it("dönem ipucu: Esc ile kapanır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Kap />);
    await screen.findByTestId("toplam-deger");
    act(() => screen.getByRole("radio", { name: "Yıl" }).focus());
    expect(screen.getByTestId("donem-nedeni-yil").className).not.toContain("hidden");
    await kullanici.keyboard("{Escape}");
    expect(screen.getByTestId("donem-nedeni-yil").className).toContain("hidden");
  });
});
