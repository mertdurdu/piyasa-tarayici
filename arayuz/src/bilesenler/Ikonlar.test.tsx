// @vitest-environment jsdom
import { Banknote, ChartCandlestick, Coins, Globe, Hexagon, Landmark } from "lucide-react";
import { describe, expect, it } from "vitest";

import { aylikSeri } from "../test/veri";
import { grafikNoktalari } from "./AylikGrafik";
import { basHarfler, turGorunumu } from "./Ikonlar";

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
