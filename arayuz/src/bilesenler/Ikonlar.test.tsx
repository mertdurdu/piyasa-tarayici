// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { render, screen } from "@testing-library/react";
import { Banknote, ChartCandlestick, Coins, Cuboid, Globe, Hexagon, Landmark } from "lucide-react";
import { describe, expect, it } from "vitest";

import { aylikSeri } from "../test/veri";
import { grafikNoktalari } from "./AylikGrafik";
import { AyakIkonu, basHarfler, KovaIkonu, KurumSimgesi, turGorunumu } from "./Ikonlar";

describe("kurum rozeti", () => {
  it("baş harfler (parantez yok sayılır, tr-TR büyük harf)", () => {
    expect(basHarfler("Örnek Katılım Bankası (demo)")).toBe("ÖK");
    expect(basHarfler("Örnek Banka (uydurma)")).toBe("ÖB");
    expect(basHarfler("istanbul")).toBe("İS");
    expect(basHarfler("İş Portföy")).toBe("İP");
  });
});

describe("varlık türü ikonu", () => {
  it("hisse fonlarında S&P 500 ile BIST 100 ayrı biçim ve ayağın rengi", () => {
    const sp = turGorunumu({ varlik: "TMG", tur: "fon" }, "sp500");
    const bist = turGorunumu({ varlik: "DZE", tur: "fon" }, "bist100");
    expect([sp.Ikon, sp.renk]).toEqual([Globe, "text-sp500"]);
    expect([bist.Ikon, bist.renk]).toEqual([ChartCandlestick, "text-bist100"]);
    expect(sp.Ikon).not.toBe(bist.Ikon);
  });

  it("altın, TL hesabı, nakit, kripto", () => {
    expect(turGorunumu({ varlik: "gram_altin", tur: "metal" }, "gram_altin")).toMatchObject({ Ikon: Coins, renk: "text-altin" });
    expect(turGorunumu({ varlik: "TL", tur: "tl" }, null, ["katilma"])).toMatchObject({ Ikon: Landmark, renk: "text-tl" });
    expect(turGorunumu({ varlik: "TL", tur: "tl" }, null, ["diger"])).toMatchObject({ Ikon: Banknote });
    expect(turGorunumu({ varlik: "BTC", tur: "kripto" }, null)).toMatchObject({ Ikon: Hexagon, renk: "text-plan-disi" });
    // Strateji dışı altın da altın rengi
    expect(turGorunumu({ varlik: "gram_altin", tur: "metal" }, null).renk).toBe("text-altin");
  });
});

describe("grafik noktaları", () => {
  it("nominal: toplam ve yatırılan para; bugünkü nokta içi boş", () => {
    const n = grafikNoktalari(aylikSeri.noktalar, "nominal");
    expect(n.map((x) => x.deger)).toEqual([597914.2, 643262.6, 716816.27]);
    expect(n.map((x) => x.yatirilan)).toEqual([525500, 561000, 592500]);
    expect(n.map((x) => x.ozel)).toEqual([false, false, true]);
    expect(n.map((x) => x.etiket)).toEqual(["Eyl", "Eki", "27.11"]);
  });

  it("reel: TÜFE'si yayımlanmamış nokta çizilmez (değer yok), yatırılan para da reel", () => {
    const n = grafikNoktalari(aylikSeri.noktalar, "reel");
    expect(n.map((x) => x.deger)).toEqual([615187.98, 643262.6, null]);
    expect(n.map((x) => x.yatirilan)).toEqual([596749.18, 632249.18, null]);
    expect(n[2]?.ozel).toBe(true);
  });
});

describe("gümüş (Parça 2b)", () => {
  const css = readFileSync(resolve(import.meta.dirname, "../index.css"), "utf8");
  const renk = (ad: string) => css.match(new RegExp(`--color-${ad}:\\s*(#[0-9a-f]{6})`))?.[1];

  it("kendi sabit renk token'ı var; altın, plan dışı ve acil gri tonlarından ayrı", () => {
    const gumus = renk("gumus");
    expect(gumus).toMatch(/^#[0-9a-f]{6}$/);
    for (const diger of ["altin", "plan-disi", "kova-acil", "kova-nakit", "metin"]) {
      expect(renk(diger)).toBeDefined();
      expect(gumus).not.toBe(renk(diger));
    }
  });

  it("gümüş ikonu külçe (altının sikkesinden ayrı biçim) ve gümüş renginde; plan dışı gri değil", () => {
    const gumus = turGorunumu({ varlik: "gram_gumus", tur: "metal" }, null);
    expect(gumus).toMatchObject({ Ikon: Cuboid, renk: "text-gumus", ad: "gümüş" });
    expect(gumus.Ikon).not.toBe(turGorunumu({ varlik: "gram_altin", tur: "metal" }, null).Ikon);
  });
});

describe("tasarım turu 4: rozet ve kova/ayak ikonları", () => {
  it("logo yokken baş harf rozeti ince çerçeveli daire, nötr ton", () => {
    render(<KurumSimgesi kod="ornek" ad="Örnek Banka (uydurma)" logolar={{}} />);
    const rozet = screen.getByTestId("rozet-ornek");
    expect(rozet.textContent).toBe("ÖB");
    expect(rozet.className).toContain("rounded-full");
    expect(rozet.className).toContain("border");
    expect(rozet.className).toContain("text-ikincil");
  });

  it("yerel logo varsa yalnızca yerel adresle yüklenir (kurum, varlık ve ayak)", () => {
    const logolar = { ornek: "/yerel-logolar/ornek.svg", gram_altin: "/yerel-logolar/gram_altin.svg" };
    render(<><KurumSimgesi kod="ornek" ad="Örnek" logolar={logolar} /><AyakIkonu ayak="gram_altin" logolar={logolar} /></>);
    expect(screen.getByTestId("logo-ornek").getAttribute("src")).toBe("/yerel-logolar/ornek.svg");
    expect(screen.getByTestId("logo-gram_altin").getAttribute("src")).toBe("/yerel-logolar/gram_altin.svg");
  });

  it("kova ikonları kova renginde (renk karesi değil); ayak ikonu ayağın renginde", () => {
    render(<>{["ACIL", "DAGITILMAMIS", "PLAN_DISI"].map((k) => <KovaIkonu key={k} kod={k} />)}
      <AyakIkonu ayak="bist100" logolar={{}} /></>);
    expect(screen.getByTestId("kova-ikonu-ACIL").className).toContain("text-kova-acil");
    expect(screen.getByTestId("kova-ikonu-DAGITILMAMIS").className).toContain("text-kova-nakit");
    expect(screen.getByTestId("kova-ikonu-PLAN_DISI").className).toContain("text-plan-disi");
    expect(screen.getByTestId("ayak-ikonu-bist100").className).toContain("text-bist100");
    for (const k of ["ACIL", "DAGITILMAMIS", "PLAN_DISI"]) {
      expect(screen.getByTestId(`kova-ikonu-${k}`).querySelector("svg")).not.toBeNull();
    }
  });
});
