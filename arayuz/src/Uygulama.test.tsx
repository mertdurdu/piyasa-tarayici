// @vitest-environment jsdom
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { aylikSeri, genelBakis, kurallar, saglik, varliklar } from "./test/veri";
import { cizim, sahteFetch } from "./test/yardimci";
import { hashOku, hashYaz, Uygulama } from "./Uygulama";

vi.mock("@number-flow/react", () => ({
  default: (p: { value: number; prefix?: string }) => <span>{p.prefix}{p.value}</span>,
}));

function api() {
  return sahteFetch((yol) => {
    if (yol.startsWith("/api/genel-bakis")) return { govde: genelBakis() };
    const yanitlar: Record<string, unknown> = {
      "/api/saglik": saglik, "/api/aylik-seri": aylikSeri, "/api/kurallar": kurallar, "/api/varliklar": varliklar,
      "/api/logolar": { dosyalar: {} },
    };
    return yol in yanitlar ? { govde: yanitlar[yol] } : undefined;
  });
}

beforeEach(() => window.history.replaceState(null, "", "/"));

describe("URL hash", () => {
  it("okur ve yazar; tanınmayan parça varsayılana düşer", () => {
    expect(hashOku("#/varliklar?olcu=reel")).toEqual({ sayfa: "varliklar", olcu: "reel" });
    expect(hashOku("")).toEqual({ sayfa: "genel", olcu: "nominal" });
    expect(hashOku("#/bilinmeyen?olcu=xyz")).toEqual({ sayfa: "genel", olcu: "nominal" });
    expect(hashYaz({ sayfa: "genel", olcu: "nominal" })).toBe("#/");
    expect(hashYaz({ sayfa: "varliklar", olcu: "reel" })).toBe("#/varliklar?olcu=reel");
  });
});

describe("kabuk: üst çubuk", () => {
  it("sol menü yok; hap sekmeler ve ölçü; durum satırı sayfa sonunda tek satır", async () => {
    api();
    cizim(<Uygulama />);
    expect(screen.queryByRole("navigation", { name: "Ana menü" })).toBeNull();
    expect(screen.getByRole("tablist", { name: "Sayfalar" })).toBeTruthy();
    expect(screen.getByRole("radiogroup", { name: "Ölçü" })).toBeTruthy();
    const durum = await screen.findByText(/Veritabanı hazır · salt okuma · şema 3/);
    expect(durum.closest("footer")).not.toBeNull();
    expect(durum.textContent).toContain("DEMO, uydurma veri");
    // Menüdeki "Toplam" kalktı
    expect(screen.queryByTestId("menu-toplam")).toBeNull();
  });

  it("sekme ve ölçü URL hash'ine yazılır; reel notu API'den; geri tuşu önceki görünüme döner", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Uygulama />);
    await screen.findByTestId("toplam-deger");
    await kullanici.click(screen.getByRole("radio", { name: "Reel" }));
    expect(window.location.hash).toBe("#/?olcu=reel");
    await waitFor(() => expect(screen.getByTestId("reel-olcu-notu").className).toContain("opacity-100"));
    expect(screen.getByTestId("reel-olcu-notu").textContent).toBe("Ekim 2026 TL'siyle");
    await kullanici.click(screen.getByRole("tab", { name: "Varlıklar" }));
    expect(window.location.hash).toBe("#/varliklar?olcu=reel");
    expect(await screen.findByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
    // Geri: tarayıcı adresi değiştirir ve popstate gönderir
    act(() => {
      window.history.replaceState(null, "", "/#/?olcu=reel");
      window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(await screen.findByTestId("toplam-deger")).toBeTruthy();
    expect(screen.getByRole("radio", { name: "Reel" }).getAttribute("aria-checked")).toBe("true");
  });

  it("hash'le açılınca aynı görünüm (yenileme); localStorage kullanılmaz", async () => {
    window.history.replaceState(null, "", "/#/varliklar?olcu=reel");
    const yaz = vi.spyOn(Storage.prototype, "setItem");
    api();
    cizim(<Uygulama />);
    expect(await screen.findByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Varlıklar" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("radio", { name: "Reel" }).getAttribute("aria-checked")).toBe("true");
    expect(yaz).not.toHaveBeenCalled();
  });

  it("sekmeler Radix: ok tuşu odağı taşır, Enter seçer (her ok basışı geçmişe yazılmaz)", async () => {
    api();
    const kullanici = userEvent.setup();
    cizim(<Uygulama />);
    await screen.findByTestId("toplam-deger");
    screen.getByRole("tab", { name: "Genel Bakış" }).focus();
    await kullanici.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(screen.getByRole("tab", { name: "Varlıklar" }));
    expect(window.location.hash).toBe("");
    await kullanici.keyboard("{Enter}");
    expect(window.location.hash).toBe("#/varliklar");
  });
});

describe("kabuk: reel notu", () => {
  it("yalnızca Genel Bakış'ta görünür (Varlıklar tutarları nominal)", async () => {
    window.history.replaceState(null, "", "/#/varliklar?olcu=reel");
    api();
    cizim(<Uygulama />);
    expect(await screen.findByRole("heading", { level: 1, name: "Varlıklar" })).toBeTruthy();
    const not = await screen.findByTestId("reel-olcu-notu");
    expect(not.className).toContain("opacity-0");
    expect(not.getAttribute("aria-hidden")).toBe("true");
  });
});
