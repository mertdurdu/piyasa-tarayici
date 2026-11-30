import { describe, expect, it } from "vitest";
import {
  ay, ayKisa, isaretliTl, kisaTl, miktar, puan, sayi, tarih, tarihinAyi, tazelikEtiketi, tl, tlParcalari, uzunTarih,
  varlikFiyati,
  varlikMiktari, yuzde,
} from "./bicim";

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

describe("grafik ve tablo biçimleri", () => {
  it("kısa ay, ay sonu ayı, kısa tutar (kısaltma harfi yok)", () => {
    expect(ayKisa("2026-01-31")).toBe("Oca");
    expect(ayKisa("2026-08-31")).toBe("Ağu");
    expect(tarihinAyi("2026-02-28")).toBe("Şubat 2026");
    expect(kisaTl(800000)).toBe("₺800 bin");
    expect(kisaTl(716816.27)).toBe("₺716,8 bin");
    expect(kisaTl(1250000)).toBe("₺1,3 milyon");
    expect(kisaTl(0)).toBe("₺0");
    expect(kisaTl(-2500)).toBe("−₺2,5 bin");
    expect(() => ayKisa("2026-13-01")).toThrow();
  });

  it("miktar hassasiyeti: gram 2, fon payı 2, kripto en çok 8 anlamlı basamak", () => {
    expect(varlikMiktari("27.13013454", "metal")).toBe("27,13");
    expect(varlikMiktari("69454.16981912", "fon")).toBe("69.454,17");
    expect(varlikMiktari("0.00201596", "kripto")).toBe("0,00201596");
    expect(varlikMiktari("1.234567891", "kripto")).toBe("1,2345679");
    expect(varlikMiktari("1500", "tl")).toBe("1.500");
    expect(varlikMiktari(null, "fon")).toBe("—");
  });

  it("fiyat hassasiyeti: altın 2, fon 6, diğer 2–6", () => {
    expect(varlikFiyati("5136.18395419", "metal")).toBe("₺5.136,18");
    expect(varlikFiyati("2.00339932", "fon")).toBe("₺2,003399");
    expect(varlikFiyati("4.8", "fon")).toBe("₺4,800000");
    expect(varlikFiyati("12.5", "diger")).toBe("₺12,50");
  });

  it("kripto fiyatı büyüklüğe göre: ≥ ₺1.000 0 ondalık, ₺1–₺1.000 2 ondalık, < ₺1 4 anlamlı basamak", () => {
    expect(varlikFiyati("2989590.599712", "kripto")).toBe("₺2.989.591");
    expect(varlikFiyati("1000", "kripto")).toBe("₺1.000");
    expect(varlikFiyati("999.994", "kripto")).toBe("₺999,99");
    expect(varlikFiyati("3.3412", "kripto")).toBe("₺3,34");
    expect(varlikFiyati("1", "kripto")).toBe("₺1,00");
    expect(varlikFiyati("0.58273", "kripto")).toBe("₺0,5827");
    expect(varlikFiyati("0.45", "kripto")).toBe("₺0,45");
    expect(varlikFiyati("0.00012341", "kripto")).toBe("₺0,0001234");
    expect(varlikFiyati(null, "kripto")).toBe("—");
  });

  it("işaretli tutar ve sayı", () => {
    expect(isaretliTl("8276.34")).toBe("+₺8.276,34");
    expect(isaretliTl("-12974.06")).toBe("−₺12.974,06");
    expect(isaretliTl("0.00")).toBe("₺0,00");
    expect(sayi("6.54")).toBe(6.54);
    expect(() => sayi("6,54")).toThrow();
  });
});

describe("tasarım turu 4: mikro tipografi", () => {
  it("düzyazıda uzun tarih; yıl yalnızca referanstan farklıysa", () => {
    expect(uzunTarih("2026-11-29")).toBe("29 Kasım");
    expect(uzunTarih("2026-01-05")).toBe("5 Ocak");
    expect(uzunTarih("2026-12-31", "2026-11-29")).toBe("31 Aralık");
    expect(uzunTarih("2025-12-31", "2026-11-29")).toBe("31 Aralık 2025");
    expect(uzunTarih(null)).toBe("—");
    expect(() => uzunTarih("29.11.2026")).toThrow();
  });

  it("toplam parçaları: tam kısım binlik noktalı, kuruş virgüllü; eksi gerçek eksi işareti", () => {
    expect(tlParcalari("726027.43")).toEqual({ isaret: "", tam: "726.027", kurus: ",43" });
    expect(tlParcalari("5.00")).toEqual({ isaret: "", tam: "5", kurus: ",00" });
    expect(tlParcalari("-1234567.8")).toEqual({ isaret: "−", tam: "1.234.567", kurus: ",80" });
  });
});
