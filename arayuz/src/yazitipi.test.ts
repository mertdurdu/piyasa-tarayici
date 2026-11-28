/**
 * Başlık yazı tipi (tasarım turu 3, kullanıcı seçimi: Fraunces). Tek token: index.css'te --font-display.
 * Glif denetimi font dosyasının cmap tablosundan yapılır (tarayıcının unicode-range ile seçtiği dosya): ₺ ve
 * Türkçe harflerin hepsi Fraunces'te olmalı; eksik glif sessizce başka fonttan gelmesin.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { glifDenetimi, yuzTanimlari } from "./test/woff2";

const KOK = resolve(import.meta.dirname, "..");
const INDEX_CSS = resolve(KOK, "src/index.css");
const INTER_CSS = resolve(KOK, "node_modules/@fontsource-variable/inter/index.css");
const css = readFileSync(INDEX_CSS, "utf8");

const TURKCE = ["ğ", "Ğ", "ş", "Ş", "ı", "İ", "ç", "Ç", "ö", "Ö", "ü", "Ü"] as const;
const RAKAM_VE_ISARET = ["0", "1", "5", "9", ",", ".", "%", "+", "−"] as const;
const KARAKTERLER = [...TURKCE, "₺", ...RAKAM_VE_ISARET];

function tokenDegeri(ad: string): string {
  const eslesme = new RegExp(`^\\s*${ad}:\\s*([^;]+);`, "m").exec(css);
  if (!eslesme?.[1]) throw new Error(`${ad} token'ı yok`);
  return eslesme[1].trim();
}

function aileler(deger: string): string[] {
  return deger.split(",").map((a) => a.trim().replace(/^["']|["']$/g, ""));
}

describe("başlık yazı tipi token'ı", () => {
  it("--font-display tek satır: Fraunces, yedek Inter", () => {
    expect(css.match(/^\s*--font-display:/gm)).toHaveLength(1);
    expect(aileler(tokenDegeri("--font-display")).slice(0, 2)).toEqual(["Fraunces Gosterim", "Inter Variable"]);
    // Seçim tamamlandı: aday token'ları ve kaldırılan aday yok
    expect(css).not.toMatch(/--font-aday-|Instrument Serif|Gosterim TL/);
  });

  it("başlık yazısı token'ı kullanır, sahte kalın üretmez; gövde Inter kalır", () => {
    const blok = /@utility yazi-gosterim\s*{([^}]*)}/.exec(css)?.[1] ?? "";
    expect(blok).toContain("font-family: var(--font-display)");
    expect(blok).toContain("font-synthesis: none");
    // Sakin ayar: WONK kapalı
    expect(blok).toMatch(/"WONK" 0/);
    expect(tokenDegeri("--font-sans")).toMatch(/^"Inter Variable"/);
    expect(css).toMatch(/body\s*{[^}]*font-family: var\(--font-sans\)/);
  });

  it("Fraunces tek kalınlıkta: @font-face kalınlığı tek değer (400), dosyalar yerel paketten", () => {
    const yuzler = yuzTanimlari(INDEX_CSS);
    expect(yuzler.map((y) => y.aile)).toEqual(["Fraunces Gosterim", "Fraunces Gosterim"]);
    for (const blok of css.matchAll(/@font-face\s*{([^}]*)}/g)) {
      expect(blok[1]).toMatch(/font-weight:\s*400;/);
      expect(blok[1]).not.toMatch(/https?:/);
    }
    for (const y of yuzler) expect(y.dosya).toMatch(/@fontsource-variable[\\/]fraunces[\\/]/);
  });

  it("kaldırılan aday paket içe aktarılmıyor", () => {
    const main = readFileSync(resolve(KOK, "src/main.tsx"), "utf8");
    expect(main).not.toContain("instrument-serif");
    const paket = JSON.parse(readFileSync(resolve(KOK, "package.json"), "utf8")) as {
      dependencies: Record<string, string>;
    };
    expect(Object.keys(paket.dependencies)).not.toContain("@fontsource/instrument-serif");
    expect(paket.dependencies["@fontsource-variable/fraunces"]).toBe("5.3.0");
  });
});

describe("glif denetimi (font dosyasının cmap tablosu)", () => {
  it("Fraunces: ₺, Türkçe harfler, rakam ve işaretlerin hepsi fontta", () => {
    const sonuc = glifDenetimi(INDEX_CSS, KARAKTERLER, "Fraunces Gosterim");
    for (const k of KARAKTERLER) expect([k, sonuc[k]]).toEqual([k, true]);
  });

  it("Inter (gövde ve yedek): ₺ ve Türkçe harfler fontta", () => {
    const sonuc = glifDenetimi(INTER_CSS, KARAKTERLER);
    for (const k of KARAKTERLER) expect([k, sonuc[k]]).toEqual([k, true]);
  });

  it("hiçbir unicode-range'in kapsamadığı karakter yok sayılır (cmap'e bakılmaz)", () => {
    expect(glifDenetimi(INDEX_CSS, ["Ж", "中"], "Fraunces Gosterim")).toEqual({ Ж: false, 中: false });
  });
});
