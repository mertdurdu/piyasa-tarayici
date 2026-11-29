// @vitest-environment jsdom
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { HAREKET_SURESI_MS } from "../bilesenler/hareket";
import { hareketTercihi } from "../test/kurulum";
import { aylikSeri, genelBakis, kurallar } from "../test/veri";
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
      const donem = new URL(yol, "http://127.0.0.1").searchParams.get("donem") as "ay" | "ceyrek";
      return { govde: genelBakis(donem) };
    }
    if (yol === "/api/aylik-seri") return { govde: aylikSeri };
    if (yol === "/api/kurallar") return { govde: kurallar };
    return undefined;
  });
}

const rakamlar = () => Array.from(document.querySelectorAll<HTMLElement>("[data-rakam]"));

describe("Genel Bakış", () => {
  it("yüklenirken iskelet çizgiler, spinner yok", () => {
    api();
    cizim(<GenelBakis />);
    expect(screen.getAllByTestId("iskelet").length).toBeGreaterThan(0);
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  it("açılışta rakam geçişi yok; ana mesaj API'den, dengeleme tarihi altında", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.getByTestId("ana-mesaj").textContent).toContain("Bu ay yapacak bir şey yok");
    expect(screen.getByTestId("dengeleme-tarihi").textContent).toBe("Yıllık dengeleme: 31.12.2026");
    expect(rakamlar().length).toBeGreaterThan(3);
    expect(rakamlar().every((r) => r.dataset.animated === "false")).toBe(true);
  });

  it("dönem değişince geçiş açılır, süre dolunca kapanır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    await kullanici.click(screen.getByRole("button", { name: "Çeyrek" }));
    const yeni = await screen.findByText("+%4,10");
    expect(yeni.dataset.animated).toBe("true");
    await waitFor(() => expect(screen.getByText("+%4,10").dataset.animated).toBe("false"),
      { timeout: HAREKET_SURESI_MS + 1000 });
  });

  it("nominal: içinde bulunulan ay için reel RAKAM yok, ne zaman geleceği yazar", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.getByTestId("degisim-basligi").textContent).toBe("Bu ay (31.10.2026 sonrası)");
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("+%6,54");
    expect(screen.getByTestId("reel-bekleniyor").textContent).toBe("reel: Kasım TÜFE'si 05.12'de");
    // Reel için hiçbir yüzde yazılmaz (nominal tek rakam)
    expect(within(screen.getByTestId("degisim-ikincil")).queryByText(/%/)).toBeNull();
  });

  it("reel: TÜFE'si yayımlanmış son aya bağlanır, etiketlenir; nominal yanında", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    expect(screen.getByRole("button", { name: "Reel" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("degisim-basligi").textContent).toBe("Ekim 2026 · TÜFE'si yayımlanmış son ay");
    const birincil = screen.getByTestId("degisim-birincil");
    expect(birincil.textContent).toBe("−%1,21");
    expect(within(birincil).getByText("−%1,21").dataset.animated).toBe("true");
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("nominal +%1,65");
    // Çeyrek: aynı son ay sonuna kadar
    await kullanici.click(screen.getByRole("button", { name: "Çeyrek" }));
    await waitFor(() => expect(screen.getByTestId("degisim-basligi").textContent)
      .toBe("2026 4. çeyrek, Ekim sonuna kadar · TÜFE'si yayımlanmış son ay"));
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("−%1,20");
  });

  it("dönem başında değer yoksa nominalin nedeni TÜFE notuyla ezilmez", async () => {
    const veri = genelBakis();
    veri.toplam.donem.nominal_yuzde = null;
    veri.toplam.donem.nominal_notu = "Dönem başında değer yok; yüzde hesaplanmaz.";
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("—");
    expect(screen.getByTestId("birincil-notu").textContent).toBe("Dönem başında değer yok; yüzde hesaplanmaz.");
    expect(screen.getByTestId("reel-bekleniyor").textContent).toBe("reel: Kasım TÜFE'si 05.12'de");
  });

  it("nominalde reel yoksa ve geçici değilse de nedeni yanında (\"reel —\" değil)", async () => {
    const veri = genelBakis();
    veri.toplam.donem.reel = { yuzde: null, gecici: false, notu: "TÜFE verisi yok; reel değer hesaplanamadı." };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.getByTestId("reel-bekleniyor").textContent)
      .toBe("reel: TÜFE verisi yok; reel değer hesaplanamadı.");
  });

  it("reel modda tutarlar nominal TL diye etiketlenir", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.queryByTestId("tutarlar-nominal")).toBeNull();
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    expect(screen.getByTestId("tutarlar-nominal").textContent).toBe("Tutarlar nominal TL");
  });

  it("reel dönem yoksa nedeni yazar", async () => {
    const veri = genelBakis();
    veri.toplam.reel_donem = null;
    veri.toplam.reel_donem_notu = "TÜFE verisi yok; reel değer hesaplanamadı.";
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    expect(screen.getByTestId("degisim").textContent).toContain("TÜFE verisi yok; reel değer hesaplanamadı.");
  });

  it("reel dönem yokken de nominal satırı görünür (açılış TÜFE'si yayımlanmış son aydan sonra)", async () => {
    const neden = "Reel değişim henüz yok: TÜFE'si yayımlanmış son ay Ekim 2026, ilk kayıt 16.11.2026. Kasım TÜFE'si 05.12'de.";
    const veri = genelBakis("ay");
    veri.toplam.donem = { ...veri.toplam.donem, baslik: "Açılıştan bu yana (16.11.2026 sonrası)", acilistan: true,
      nominal_yuzde: "0.32", yaklasik_notu: "yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla" };
    veri.toplam.reel_donem = null;
    veri.toplam.reel_donem_notu = neden;
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    // Reel rakam yok, nedeni birincil rakamın altında; nominal yanında; başlık bugüne kadarki dönem
    expect(screen.getByTestId("degisim-birincil").textContent).toBe("—");
    expect(screen.getByTestId("birincil-notu").textContent).toBe(neden);
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("nominal +%0,32");
    expect(screen.getByTestId("degisim-basligi").textContent).toBe("Açılıştan bu yana (16.11.2026 sonrası)");
    expect(screen.getByTestId("yaklasik-notu").textContent).toBe("yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla");
    expect(screen.getByTestId("tutarlar-nominal")).toBeTruthy();
  });

  it("açılış değeri yaklaşıksa nominalde de görünür etiket", async () => {
    const veri = genelBakis("ay");
    veri.toplam.donem = { ...veri.toplam.donem, yaklasik_notu: "yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla" };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("yaklasik-notu")).textContent)
      .toBe("yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla");
  });

  it("yaklaşık etiketi yoksa satır da yok", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.queryByTestId("yaklasik-notu")).toBeNull();
  });

  it("prefers-reduced-motion açıkken seçim değişse de geçiş yok", async () => {
    hareketTercihi.azaltilmis = true;
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    await kullanici.click(screen.getByRole("button", { name: "Çeyrek" }));
    await screen.findByText("+%4,10");
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    expect(rakamlar().every((r) => r.dataset.animated === "false")).toBe(true);
  });

  it("değişim kırılımı sade metinlerle", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    const degisim = screen.getByTestId("degisim");
    for (const metin of ["Değerdeki değişim", "Yeni eklenen para", "Fiyat değişiminden (yaklaşık)"]) {
      expect(within(degisim).getByText(metin)).toBeTruthy();
    }
    expect(within(degisim).queryByText(/net dış akış|Piyasa etkisi/)).toBeNull();
  });

  it("hedeften fark: işaretli, nötr renk (kırmızı/yeşil yok)", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    const farklar = screen.getAllByTestId("hedeften-fark");
    expect(farklar.map((f) => f.textContent)).toEqual([
      "Hedeften fark +1,58 puan (+₺8.276,34)",
      "Hedeften fark −2,47 puan (−₺12.974,06)",
    ]);
    for (const f of farklar) {
      expect(f.className).toContain("text-ikincil");
      expect(f.className).not.toMatch(/hata|yesil|green|red/);
    }
    // Ölçek ekseni: 0 · %25 · %50 (ayrı "çubuk ölçeği" notu yok)
    expect(screen.getByTestId("ayak-olcegi").textContent).toBe("0%25%50");
    expect(screen.queryByText(/çubuk ölçeği/)).toBeNull();
  });

  it("Dağılım: API'nin kova sırası, acil ilerlemesi, tampon notu", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    const sutunlar = Array.from(document.querySelectorAll("[data-testid^='kova-']")).map((e) => e.getAttribute("data-testid"));
    expect(sutunlar).toEqual(["kova-STRATEJI", "kova-ACIL", "kova-DAGITILMAMIS", "kova-PLAN_DISI"]);
    const cubuk = screen.getByTestId("dagilim-cubugu");
    expect(cubuk.getAttribute("aria-label")).toBe(
      "Dağılım: Gram altın %19,44, TL mevduat %16,47, Acil durum %16,74, Dağıtılmamış nakit %4,19, Plan dışı %0,84. "
      + "Ok tuşlarıyla dilimler arasında gezinilir.");
    // Strateji ayak renkleriyle, diğer kovalar nötr grilerle; dilimler API sırasında
    const dilimler = within(cubuk).getAllByRole("img");
    expect(dilimler.map((d) => d.className.match(/bg-\S+/)?.[0]))
      .toEqual(["bg-altin", "bg-tl", "bg-kova-acil", "bg-kova-nakit", "bg-plan-disi"]);
    expect(screen.getByTestId("kova-ACIL").textContent).toContain("%80,00, ₺30.000,00 kaldı (hedef ₺150.000,00)");
    // Hedef çubuğu: yüzey rengi iz + açık gri dolu kısım (amber değil), genişlik doluluk kadar
    const acilCubuk = screen.getByTestId("acil-cubuk");
    expect(acilCubuk.className).toContain("bg-yuzey");
    const dolu = acilCubuk.firstElementChild as HTMLElement;
    expect(dolu.className).toContain("bg-ikincil");
    expect(dolu.className).not.toContain("vurgu");
    expect(dolu.style.width).toBe("80%");
    expect(screen.getByTestId("kova-DAGITILMAMIS").textContent).toContain("Tampon tanımlı değil");
  });

  it("Veri durumu: yedek, TÜFE ve fiyat tazeliği tek bölümde", async () => {
    api();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    const bolum = screen.getByTestId("veri-durumu");
    expect(bolum.textContent).toContain("Demo: yedek denetimi yapılmıyor.");
    expect(bolum.textContent).toContain("son yayımlanan: Ekim 2026");
    expect(within(bolum).getByTestId("tazelik").textContent).toContain("1 fiyat; hiçbiri 35 günden eski değil.");
    expect(bolum.textContent).toContain("20.11.2026 · elle, banka alış");
  });

  it("Veri durumu: yedek uyarısı yalnızca burada (ana mesajın altında tekrar yok), API metniyle", async () => {
    const veri = genelBakis("ay");
    const metin = "Son yedek 21.11.2026 10:15; sonrasında veritabanında değişiklik var. 'python yedek_al.py' ile yedek alın.";
    veri.son_yedek = { metin, uyari: true, zaman: "2026-11-21T10:15:00", degisiklik_var: true };
    veri.ana_mesaj = { ...veri.ana_mesaj, tur: "uyari", metin: "Örnek Banka katılma hesabı: vade 22 gün sonra (21.12.2026) doluyor." };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    const satir = await screen.findByTestId("son-yedek");
    expect(satir.textContent).toBe(metin);
    expect(satir.querySelector("svg")).toBeTruthy();
    expect(screen.getByTestId("ana-mesaj").textContent).not.toContain("yedek");
  });

  it("Veri durumu: son yedekten sonra değişiklik yoksa sakin satır (uyarı ikonu yok)", async () => {
    const veri = genelBakis("ay");
    veri.son_yedek = { metin: "Son yedek 21.11.2026 10:15, sonrasında değişiklik yok.", uyari: false,
      zaman: "2026-11-21T10:15:00", degisiklik_var: false };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    const satir = await screen.findByTestId("son-yedek");
    expect(satir.textContent).toBe("Son yedek 21.11.2026 10:15, sonrasında değişiklik yok.");
    expect(satir.querySelector("svg")).toBeNull();
  });

  it("acil durum hedefi aşıldıysa çubuk tam dolu, fazlası metinde", async () => {
    const veri = genelBakis();
    veri.kovalar[1] = { ...veri.kovalar[1]!, deger_tl: "156375.00", doluluk_yuzde: "104.25", hedefe_kalan_tl: "0.00" };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect((screen.getByTestId("acil-cubuk").firstElementChild as HTMLElement).style.width).toBe("100%");
    expect(screen.getByTestId("kova-ACIL").textContent).toContain("Hedef ₺150.000,00: doldu, %104,25");
  });

  it("boş veritabanı tek cümle", async () => {
    api({ "/api/genel-bakis?donem=ay": { govde: { ...genelBakis(), bos: true } } });
    cizim(<GenelBakis />);
    expect(await screen.findByText(/Veritabanında henüz işlem yok/)).toBeTruthy();
    expect(screen.queryByTestId("toplam-kart")).toBeNull();
  });

  it("veritabanı kilitli (503): API'nin mesajı", async () => {
    const mesaj = "Veritabanı şu an kilitli (bir yazma işlemi sürüyor olabilir); bitince sayfayı yenileyin.";
    api({ "/api/genel-bakis?donem=ay": { durum: 503, govde: { detail: mesaj } } });
    cizim(<GenelBakis />);
    expect((await screen.findByRole("alert")).textContent).toBe(mesaj);
  });

  it("API'ye ulaşılamadı", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    cizim(<GenelBakis />);
    expect((await screen.findByRole("alert")).textContent).toContain("API'ye ulaşılamadı");
  });

  it("bozuk yanıt 'ulaşılamadı' diye gösterilmez", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("bozuk", { status: 200 })));
    cizim(<GenelBakis />);
    expect((await screen.findByRole("alert")).textContent).toBe("API yanıtı okunamadı; sayfayı yenileyin.");
  });

  it("Kurallarım klavyeyle açılır", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    const tetik = screen.getByRole("button", { name: "Kurallarım" });
    expect(tetik.getAttribute("aria-expanded")).toBe("false");
    tetik.focus();
    await kullanici.keyboard("{Enter}");
    expect(tetik.getAttribute("aria-expanded")).toBe("true");
    expect(await screen.findByText(/Sapma bandı yok/)).toBeTruthy();
  });

  it("'Nasıl hesaplanır' Kurallarım'ı açar ve yöntemi gösterir (uzun paragraf değişim bloğunda yok)", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    await screen.findByText("₺716.816,27");
    expect(screen.getByTestId("degisim").textContent).not.toContain("uzun açıklama");
    await kullanici.click(screen.getByRole("button", { name: "Nasıl hesaplanır" }));
    expect(screen.getByRole("button", { name: "Kurallarım" }).getAttribute("aria-expanded")).toBe("true");
    expect((await screen.findByTestId("degisim-yontemi")).textContent).toBe(kurallar.degisim_yontemi);
  });
});

describe("Genel Bakış: kısa geçmiş (Parça 2b)", () => {
  const bugunNoktasi = aylikSeri.noktalar[2]!;

  it("ay sonu noktası yokken grafik çizilmez; API'nin cümlesi ve bugünkü değer", async () => {
    const notu = "Aylık grafik ilk ay sonundan sonra oluşur (30.11).";
    api({ "/api/aylik-seri": { govde: { ...aylikSeri, ay_sonu_sayisi: 0, grafik_notu: notu, reel_grafik_notu: notu,
      noktalar: [bugunNoktasi] } } });
    cizim(<GenelBakis />);
    const yerine = await screen.findByTestId("grafik-yerine");
    expect(yerine.textContent).toContain(notu);
    expect(screen.getByTestId("grafik-yerine-bugun").textContent).toBe("Bugünkü değer · 27.11.2026 ₺716.816,27");
    expect(screen.queryByTestId("aylik-grafik")).toBeNull();
    expect(screen.queryByTestId("grafik-aciklamasi")).toBeNull();
  });

  it("hiç nokta yoksa da boş eksen çizilmez", async () => {
    api({ "/api/aylik-seri": { govde: { ...aylikSeri, ay_sonu_sayisi: 0, grafik_notu: "Henüz işlem yok.",
      reel_grafik_notu: "Henüz işlem yok.", noktalar: [] } } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("grafik-yerine")).textContent).toContain("Henüz işlem yok.");
    expect(screen.queryByTestId("grafik-yerine-bugun")).toBeNull();
    expect(screen.queryByTestId("aylik-grafik")).toBeNull();
  });

  it("nominal çizilir, reelde tek nokta kalırsa reel grafik yerine cümle (bugünkü değer nominal diye etiketli)", async () => {
    const reelNotu = "Reel grafik, TÜFE'si yayımlanmış en az iki nokta olunca çizilir. Aralık TÜFE'si 05.01'de.";
    api({ "/api/aylik-seri": { govde: { ...aylikSeri, ay_sonu_sayisi: 1, reel_grafik_notu: reelNotu,
      noktalar: aylikSeri.noktalar.slice(1) } } });
    const kullanici = userEvent.setup();
    cizim(<GenelBakis />);
    expect(await screen.findByTestId("aylik-grafik")).toBeTruthy();
    await kullanici.click(screen.getByRole("button", { name: "Reel" }));
    expect((await screen.findByTestId("grafik-yerine")).textContent).toContain(reelNotu);
    expect(screen.getByTestId("grafik-yerine-bugun").textContent).toContain("Bugünkü değer (nominal)");
    expect(screen.queryByTestId("aylik-grafik")).toBeNull();
  });

  it("yatırılan para çizgisi yoksa açıklamada yer almaz, nedeni API notuyla yazılır", async () => {
    const notu = "Yatırılan para hesaplanamadı: açılış kaydının o gün ya da öncesine ait fiyatı yok (UYD (14.11.2026)).";
    api({ "/api/aylik-seri": { govde: { ...aylikSeri, yatirilan_notu: notu,
      noktalar: aylikSeri.noktalar.map((n) => ({ ...n, yatirilan_tl: null, yatirilan_reel_tl: null })) } } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("yatirilan-notu")).textContent).toBe(notu);
    expect(screen.getByTestId("grafik-aciklamasi").textContent).not.toContain("Yatırılan para");
  });

  it("yatırılan para çizgisindeki açılış değeri yaklaşıksa grafiğin altında etiket", async () => {
    const seri = { ...aylikSeri, yaklasik_notu: "yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla" };
    api({ "/api/aylik-seri": { govde: seri } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("grafik-yaklasik-notu")).textContent)
      .toBe("yaklaşık: Gram altın açılış değeri 21.11 fiyatıyla");
  });

  it("açılıştan bu yana: kapsam notu görünür; açılış bakiyesi yeni para satırına girmez, ayrı satırda", async () => {
    const veri = genelBakis("ay");
    veri.toplam.donem = { ...veri.toplam.donem, baslik: "Açılıştan bu yana (14.11.2026 sonrası)", acilistan: true,
      kapsam_notu: "Dönem başında (31.10.2026) değer yoktu.", yeni_para_tl: "38500.00", acilis_tl: "0.00",
      net_dis_akis_tl: "38500.00" };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("kapsam-notu")).textContent).toBe("Dönem başında (31.10.2026) değer yoktu.");
    expect(screen.getByTestId("degisim-basligi").textContent).toContain("Açılıştan bu yana");
    expect(screen.getByTestId("degisim").textContent).toContain("Yeni eklenen para₺38.500,00");
    expect(screen.queryByTestId("acilis-satiri")).toBeNull();
  });

  it("dönem içinde açılış varsa 'Açılış bakiyesi (yeni para değil)' ayrı satır", async () => {
    const veri = genelBakis("ay");
    veri.toplam.donem = { ...veri.toplam.donem, yeni_para_tl: "2500.00", acilis_tl: "40000.00",
      net_dis_akis_tl: "42500.00" };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("acilis-satiri")).textContent).toBe("Açılış bakiyesi (yeni para değil)");
    const metin = screen.getByTestId("degisim").textContent ?? "";
    expect(metin).toContain("Yeni eklenen para₺2.500,00");
    expect(metin).toContain("Açılış bakiyesi (yeni para değil)₺40.000,00");
  });

  it("iki ölçünün rakamı aynı nedenle yoksa neden bir kez yazılır", async () => {
    const neden = "Değeri bilinmeyen hesap var; değişim hesaplanamadı.";
    const veri = genelBakis("ay");
    veri.toplam.donem = { ...veri.toplam.donem, nominal_yuzde: null, nominal_notu: neden,
      reel: { yuzde: null, gecici: false, notu: neden } };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    expect((await screen.findByTestId("birincil-notu")).textContent).toBe(neden);
    expect(screen.getByTestId("degisim-ikincil").textContent).toBe("reel —");
    expect(screen.getByTestId("degisim").textContent?.split(neden).length).toBe(2);
  });

  it("TÜFE dosyası güncel değilse Veri durumu'nda sakin not (uyarı ikonu yok)", async () => {
    const veri = genelBakis("ay");
    veri.tufe = { ...veri.tufe, guncel_degil_notu: "TÜFE dosyası güncel değil (son ay Ekim 2026): python evds_cek.py tufe" };
    api({ "/api/genel-bakis?donem=ay": { govde: veri } });
    cizim(<GenelBakis />);
    const not = await screen.findByTestId("tufe-guncel-degil");
    expect(not.textContent).toBe("TÜFE dosyası güncel değil (son ay Ekim 2026): python evds_cek.py tufe");
    expect(not.className).toContain("text-ikincil");
    expect(not.querySelector("svg")).toBeNull();
  });
});
