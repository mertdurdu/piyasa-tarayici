// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { hareketTercihi } from "../test/kurulum";
import { Rakam } from "./Rakam";

// NumberFlow yerine özellikleri DOM'a yazan sahte bileşen
vi.mock("@number-flow/react", () => ({
  default: (p: { value: number; prefix?: string; animated?: boolean; format?: Intl.NumberFormatOptions }) => (
    <span data-rakam="" data-animated={String(p.animated)}>
      {p.prefix}{new Intl.NumberFormat("tr-TR", p.format).format(p.value)}
    </span>
  ),
}));

describe("Rakam", () => {
  it("hareket kapalıyken geçiş yok, metin tr-TR", () => {
    render(<Rakam deger="716816.27" bicim="tl" hareket={false} />);
    expect(screen.getByText("₺716.816,27").dataset.animated).toBe("false");
  });

  it("hareket açıksa geçiş var", () => {
    render(<Rakam deger="6.54" bicim="yuzdeIsaretli" hareket />);
    expect(screen.getByText("+%6,54").dataset.animated).toBe("true");
  });

  it("prefers-reduced-motion açıkken hareket istense de geçiş yok", () => {
    hareketTercihi.azaltilmis = true;
    render(<Rakam deger="6.54" bicim="yuzdeIsaretli" hareket />);
    expect(screen.getByText("+%6,54").dataset.animated).toBe("false");
  });

  it("eksi işareti ve boş değer", () => {
    render(
      <>
        <Rakam deger="-1234.50" bicim="tl" hareket={false} />
        <Rakam deger="-2.47" bicim="yuzdeIsaretli" hareket={false} />
        <Rakam deger={null} bicim="tl" hareket={false} />
      </>,
    );
    expect(screen.getByText("−₺1.234,50")).toBeTruthy();
    expect(screen.getByText("−%2,47")).toBeTruthy();
    expect(screen.getByText("—")).toBeTruthy();
  });
});
