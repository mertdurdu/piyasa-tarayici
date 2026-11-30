// @vitest-environment jsdom
/**
 * Hareket kuralları (tasarım turu 4): çubuklar oturumdaki ilk açılışta 0'dan büyür (sıralı gecikme 40 ms adım), sonra
 * yeniden açılışta düz; hareket azaltılmışsa ilk çizimden yerinde. Sekme geçişi View Transitions ile, hareket
 * azaltılmışsa ya da API yoksa düz. Rakam geçişleri açılışta yok (Rakam.test, GenelBakis.test).
 */
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { hareketTercihi } from "../test/kurulum";
import { adim } from "../test/veri";
import { gecisle, girisBelleginiSifirla, SIRA_ADIMI_MS } from "./hareket";
import { Selale } from "./Selale";

const ADIMLAR = [adim("baslangic", "31 Ekim değeri", "100.00", "0.00", "80.00"),
  adim("yeni_para", "Yeni eklenen para", "25.00", "80.00", "20.00"), adim("bitis", "Bugün", "125.00", "0.00", "100.00")];

const genislikler = () => screen.getAllByTestId(/^selale-cubuk-/).map((c) => c.style.width);

beforeEach(() => girisBelleginiSifirla());
afterEach(() => {
  delete (document as { startViewTransition?: unknown }).startViewTransition;
});

describe("çubuk girişi", () => {
  it("oturumdaki ilk açılışta 0'dan gerçek genişliğe, sıralı gecikmeyle", async () => {
    render(<Selale adimlar={ADIMLAR} />);
    expect(genislikler()).toEqual(["0%", "0%", "0%"]);
    await waitFor(() => expect(genislikler()).toEqual(["80%", "20%", "100%"]));
    const gecikmeler = screen.getAllByTestId(/^selale-cubuk-/).map((c) => c.style.transitionDelay);
    expect(gecikmeler).toEqual(["0ms", `${SIRA_ADIMI_MS}ms`, `${2 * SIRA_ADIMI_MS}ms`]);
    expect(screen.getByTestId("selale-cubuk-baslangic").className).toContain("gecis-yavas");
  });

  it("aynı oturumda yeniden açılınca 0'dan değil: ilk çizimde gerçek genişlik", async () => {
    const ilk = render(<Selale adimlar={ADIMLAR} />);
    await waitFor(() => expect(genislikler()).toEqual(["80%", "20%", "100%"]));
    ilk.unmount();
    render(<Selale adimlar={ADIMLAR} />);
    expect(genislikler()).toEqual(["80%", "20%", "100%"]);
  });

  it("değer değişince eski genişlikten yeniye (öğe yerinde kalır, CSS geçişi)", async () => {
    const r = render(<Selale adimlar={ADIMLAR} />);
    await waitFor(() => expect(genislikler()[0]).toBe("80%"));
    const oge = screen.getByTestId("selale-cubuk-baslangic");
    r.rerender(<Selale adimlar={[adim("baslangic", "31 Ekim değeri", "100.00", "0.00", "60.00"), ...ADIMLAR.slice(1)]} />);
    expect(screen.getByTestId("selale-cubuk-baslangic")).toBe(oge);
    expect(oge.style.width).toBe("60%");
  });

  it("prefers-reduced-motion: ilk çizimde yerinde, gecikme yok", () => {
    hareketTercihi.azaltilmis = true;
    render(<Selale adimlar={ADIMLAR} />);
    expect(genislikler()).toEqual(["80%", "20%", "100%"]);
    expect(screen.getAllByTestId(/^selale-cubuk-/).every((c) => c.style.transitionDelay === "")).toBe(true);
  });
});

describe("sekme geçişi", () => {
  it("View Transitions varsa güncelleme geçiş içinde", () => {
    const gecis = vi.fn((f: () => void) => f());
    Object.assign(document, { startViewTransition: gecis });
    const uygula = vi.fn();
    gecisle(uygula);
    expect(gecis).toHaveBeenCalledTimes(1);
    expect(uygula).toHaveBeenCalledTimes(1);
  });

  it("hareket azaltılmışsa ya da API yoksa düz", () => {
    const uygula = vi.fn();
    gecisle(uygula);
    expect(uygula).toHaveBeenCalledTimes(1);
    const gecis = vi.fn();
    Object.assign(document, { startViewTransition: gecis });
    hareketTercihi.azaltilmis = true;
    gecisle(uygula);
    expect(gecis).not.toHaveBeenCalled();
    expect(uygula).toHaveBeenCalledTimes(2);
  });
});
