/**
 * Kova renk ölçümü (tasarım turu 4; raporlar/ekran/tur4/taslak/renk_olc.py ile aynı yöntem). Renkler token'dan
 * (index.css) okunur; token değişirse ölçüm yeniden yapılır.
 * - WCAG kontrastı: kart #111820 ve zemin #0B0F14'e karşı ≥ 3:1 (grafik nesnesi).
 * - Ayrım: OKLab ΔE ×100. Normal görüşte ≥ 15; Machado-Oliveira-Fernandes (2009, şiddet 1,0) deuteranopi ve
 *   protanopi benzetiminde ≥ 8. Her kova rengi dört varlık rengiyle ve diğer kovalarla karşılaştırılır (şeritte yan
 *   yana dururlar). Plan dışının taraması ek kodlamadır; düz rengi ölçülür.
 * - Soluk metin (Parça 0): zemin, kart ve yüzeyde ≥ 4,5:1; ikincilden parlaklık oranı ≥ 1,4. Ayraç zemininde soluk
 *   metin kullanılmaz (TASARIM.md), o yüzden ölçülmez.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(import.meta.dirname, "index.css"), "utf8");

function token(ad: string): string {
  const eslesme = new RegExp(`--color-${ad}:\\s*(#[0-9a-fA-F]{6})`).exec(css);
  if (!eslesme?.[1]) throw new Error(`Token yok: --color-${ad}`);
  return eslesme[1];
}

const rgb = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255) as [number, number, number];
const dogrusal = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);

function parlaklik(h: string): number {
  const [r, g, b] = rgb(h).map(dogrusal) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function kontrast(a: string, b: string): number {
  const [ust, alt] = [parlaklik(a), parlaklik(b)].sort((x, y) => y - x) as [number, number];
  return (ust + 0.05) / (alt + 0.05);
}

const MACHADO = {
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
} as const;
type Gorus = "normal" | keyof typeof MACHADO;

function benzet(h: string, gorus: Gorus): number[] {
  const lin = rgb(h).map(dogrusal);
  if (gorus === "normal") return lin;
  return MACHADO[gorus].map((satir) => Math.min(1, Math.max(0, satir.reduce((t, m, j) => t + m * (lin[j] ?? 0), 0))));
}

function oklab([r = 0, g = 0, b = 0]: number[]): [number, number, number] {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}

export function deltaE(a: string, b: string, gorus: Gorus): number {
  const [x, y] = [oklab(benzet(a, gorus)), oklab(benzet(b, gorus))];
  return 100 * Math.hypot(x[0] - y[0], x[1] - y[1], x[2] - y[2]);
}

const VARLIK = ["altin", "sp500", "bist100", "tl"].map((ad) => [ad, token(ad)] as const);
const KOVA = ["kova-acil", "kova-nakit", "plan-disi"].map((ad) => [ad, token(ad)] as const);

describe("kova renk ölçümü (token'dan)", () => {
  it("karışım seti: acil #B8AAD2, nakit #346D9F, plan dışı #DFE2E6", () => {
    expect(KOVA.map(([, r]) => r.toLowerCase())).toEqual(["#b8aad2", "#346d9f", "#dfe2e6"]);
  });

  it.each(KOVA)("%s: kart ve zemine kontrast ≥ 3:1", (_ad, renk) => {
    expect(kontrast(renk, token("kart"))).toBeGreaterThanOrEqual(3);
    expect(kontrast(renk, token("zemin"))).toBeGreaterThanOrEqual(3);
  });

  it.each(KOVA)("%s: varlık renkleri ve diğer kovalarla ΔE normal ≥ 15, renk körlüğünde ≥ 8", (ad, renk) => {
    const digerleri = [...VARLIK, ...KOVA.filter(([a]) => a !== ad)];
    for (const [digerAd, diger] of digerleri) {
      expect(deltaE(renk, diger, "normal"), `${ad}/${digerAd} normal`).toBeGreaterThanOrEqual(15);
      expect(deltaE(renk, diger, "deutan"), `${ad}/${digerAd} deutan`).toBeGreaterThanOrEqual(8);
      expect(deltaE(renk, diger, "protan"), `${ad}/${digerAd} protan`).toBeGreaterThanOrEqual(8);
    }
  });

  it("ölçüm Python betiğiyle aynı sonucu verir (bilinen değerler)", () => {
    // renk_olc.py: nakit/S&P normal 15,5; acil/TL protan 10,7; nakit kart kontrastı 3,26
    expect(deltaE(token("kova-nakit"), token("sp500"), "normal")).toBeCloseTo(15.5, 1);
    expect(deltaE(token("kova-acil"), token("tl"), "protan")).toBeCloseTo(10.7, 1);
    expect(kontrast(token("kova-nakit"), token("kart"))).toBeCloseTo(3.26, 2);
  });

  it("soluk #7a8591 (Parça 0)", () => {
    expect(token("soluk").toLowerCase()).toBe("#7a8591");
  });

  it.each(["zemin", "kart", "yuzey"])("soluk metin %s üstünde ≥ 4,5:1 (WCAG AA, küçük yazı)", (zemin) => {
    expect(kontrast(token("soluk"), token(zemin))).toBeGreaterThanOrEqual(4.5);
  });

  it("soluk, ikincilden belirgin koyu: parlaklık oranı ≥ 1,4", () => {
    expect(kontrast(token("ikincil"), token("soluk"))).toBeGreaterThanOrEqual(1.4);
  });

  it("nakit dilimindeki açık yazı ve diğer dilimlerdeki koyu yazı okunur (≥ 3:1, büyük yazı)", () => {
    expect(kontrast(token("metin"), token("kova-nakit"))).toBeGreaterThanOrEqual(3);
    for (const [, renk] of [...VARLIK, ["kova-acil", token("kova-acil")] as const, ["plan", token("plan-disi")] as const]) {
      expect(kontrast(token("zemin"), renk)).toBeGreaterThanOrEqual(3);
    }
  });
});
