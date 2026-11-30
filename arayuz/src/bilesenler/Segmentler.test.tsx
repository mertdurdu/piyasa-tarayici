// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { type Olcu, OlcuSecici, tusHedefi } from "./Segmentler";

function Kap() {
  const [olcu, setOlcu] = useState<Olcu>("nominal");
  return <><OlcuSecici olcu={olcu} degistir={setOlcu} /><p data-testid="secili">{olcu}</p></>;
}

describe("segmentler", () => {
  it("tuş hedefi: ok tuşları dolaşımlı, Home ve End uçlar, başka tuş yok", () => {
    expect(tusHedefi("ArrowRight", 3, 4)).toBe(0);
    expect(tusHedefi("ArrowLeft", 0, 4)).toBe(3);
    expect(tusHedefi("ArrowDown", 1, 4)).toBe(2);
    expect(tusHedefi("Home", 2, 4)).toBe(0);
    expect(tusHedefi("End", 0, 4)).toBe(3);
    expect(tusHedefi("a", 0, 4)).toBeNull();
  });

  it("ölçü seçici: role=radiogroup, roving tabindex, ok/Home/End seçer ve odağı taşır", async () => {
    const kullanici = userEvent.setup();
    render(<Kap />);
    const grup = screen.getByRole("radiogroup", { name: "Ölçü" });
    const [nominal, reel] = screen.getAllByRole("radio");
    expect(grup).toBeTruthy();
    expect([nominal!.tabIndex, reel!.tabIndex]).toEqual([0, -1]);
    expect(nominal!.getAttribute("aria-checked")).toBe("true");
    await kullanici.tab();
    expect(document.activeElement).toBe(nominal);
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(reel);
    expect(screen.getByTestId("secili").textContent).toBe("reel");
    expect([nominal!.tabIndex, reel!.tabIndex]).toEqual([-1, 0]);
    await kullanici.keyboard("{Home}");
    expect(screen.getByTestId("secili").textContent).toBe("nominal");
    await kullanici.keyboard("{End}");
    expect(screen.getByTestId("secili").textContent).toBe("reel");
    await kullanici.click(nominal!);
    expect(screen.getByTestId("secili").textContent).toBe("nominal");
  });

  it("gösterge yüzey dolgusu, kayma süresi token'dan (gecis-orta); amber dolgu yok", () => {
    render(<Kap />);
    const gosterge = screen.getByTestId("olcu-secici").querySelector("span[aria-hidden='true']") as HTMLElement;
    expect(gosterge.className).toContain("bg-yuzey");
    expect(gosterge.className).toContain("gecis-orta");
    expect(screen.getByTestId("olcu-secici").innerHTML).not.toContain("bg-vurgu");
  });
});
