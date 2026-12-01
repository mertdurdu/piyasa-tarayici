// @vitest-environment jsdom
/**
 * Aylık grafik: uç etiketlerinin yeri (Parça 0, D2). jsdom'da ResponsiveContainer boyutsuz kaldığı için yalnızca bu
 * dosyada sabit boyutlu bir sarmalayıcıyla değiştirilir; çizim Recharts'ın kendisidir. Gerçek tarayıcıdaki geometri
 * (getBBox kesişmesi) Playwright'ta: e2e/demo.spec.ts.
 */
import { render, screen } from "@testing-library/react";
import { cloneElement, type ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";

import { aylikSeri } from "../test/veri";
import { AylikGrafik } from "./AylikGrafik";

vi.mock("recharts", async (asil) => {
  const recharts = await asil<typeof import("recharts")>();
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement<{ width?: number; height?: number }> }) =>
      cloneElement(children, { width: 900, height: 320 }),
  };
});

const x = (oge: Element | null) => Number(oge?.getAttribute("x"));
const cizgiX = (kap: Element | null) => Number(kap?.querySelector("line")?.getAttribute("x1"));

describe("Aylık grafik: uç etiketleri (D2)", () => {
  it("reel: etiketler son kategorinin (bekleyen çizgi) 10 px sağında; grafik içinde 'TÜFE bekleniyor' yok", () => {
    const { container } = render(<AylikGrafik veri={aylikSeri.noktalar} olcu="reel" />);
    const toplam = screen.getByTestId("uc-etiketi-toplam");
    const yatirilan = screen.getByTestId("uc-etiketi-yatirilan");
    const bekleyen = container.querySelector(".recharts-reference-line:has([stroke-dasharray='2 3'])");
    expect(bekleyen).not.toBeNull();
    expect(x(toplam)).toBeCloseTo(cizgiX(bekleyen) + 10, 6);
    expect(x(yatirilan)).toBe(x(toplam));
    // İmleç varsayılan olarak son değerli noktada (Ekim): etiketin solunda kalır
    const cizgiler = Array.from(container.querySelectorAll(".recharts-reference-line line"))
      .map((l) => Number(l.getAttribute("x1")));
    expect(Math.max(...cizgiler)).toBeLessThan(x(toplam));
    expect(screen.getByTestId("aylik-grafik").textContent).not.toContain("TÜFE bekleniyor");
  });

  it("nominal: son değerli nokta son kategoridir; etiketler imlecin 10 px sağında (yer değişmedi)", () => {
    const { container } = render(<AylikGrafik veri={aylikSeri.noktalar} olcu="nominal" />);
    const imlec = container.querySelector(".recharts-reference-line");
    expect(x(screen.getByTestId("uc-etiketi-toplam"))).toBeCloseTo(cizgiX(imlec) + 10, 6);
    expect(x(screen.getByTestId("uc-etiketi-yatirilan"))).toBeCloseTo(cizgiX(imlec) + 10, 6);
    expect(container.querySelector("[stroke-dasharray='2 3']")).toBeNull();
  });
});
