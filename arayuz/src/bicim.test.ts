import { describe, expect, it } from "vitest";
import { ay, miktar, puan, tarih, tazelikEtiketi, tl, yuzde } from "./bicim";

describe("tr-TR biçim", () => {
  it("TL: binlik nokta, ondalık virgül, ₺", () => {
    expect(tl("1234.56")).toBe("₺1.234,56");
    expect(tl("716816.27")).toBe("₺716.816,27");
    expect(tl("0.00")).toBe("₺0,00");
    expect(tl("-1234.50")).toBe("−₺1.234,50");
    expect(tl(null)).toBe("—");
  });

  it("yüzde ve hedeften fark", () => {
    expect(yuzde("25.12")).toBe("%25,12");
    expect(yuzde("-3.40")).toBe("−%3,40");
    expect(yuzde("1.20", true)).toBe("+%1,20");
    expect(yuzde("-1.20", true)).toBe("−%1,20");
    expect(yuzde("0.00", true)).toBe("%0,00");
    expect(puan("1.20")).toBe("+1,20 puan");
    expect(puan("-0.85")).toBe("−0,85 puan");
    expect(yuzde(undefined)).toBe("—");
  });

  it("miktar en çok 8 ondalık", () => {
    expect(miktar("27.13013454")).toBe("27,13013454");
    expect(miktar("1500")).toBe("1.500");
  });

  it("tarih ve ay", () => {
    expect(tarih("2026-11-26")).toBe("26.11.2026");
    expect(ay("2026-10")).toBe("Ekim 2026");
    expect(ay("2026-02")).toBe("Şubat 2026");
    expect(() => tarih("26.11.2026")).toThrow();
    expect(() => ay("2026-13")).toThrow();
  });

  it("geçersiz sayı metni hata verir (sessizce NaN yazılmaz)", () => {
    expect(() => tl("1.234,56")).toThrow();
    expect(() => yuzde("abc")).toThrow();
  });

  it("tazelik etiketi: tarih ve kaynak her zaman, eski yalnızca eşikten sonra", () => {
    expect(tazelikEtiketi({ tarih: "2026-11-20", kaynak_etiketi: "elle, banka alış", eski: false }))
      .toBe("20.11.2026 · elle, banka alış");
    expect(tazelikEtiketi({ tarih: "2026-09-01", kaynak_etiketi: "TEFAS dosyası", eski: true }))
      .toBe("01.09.2026 · TEFAS dosyası · eski");
  });
});
