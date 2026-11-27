/**
 * Vitest kurulumu. jsdom ortamında: ResizeObserver yer tutucusu (Recharts için), denetlenebilir
 * prefers-reduced-motion (matchMedia) ve her testten sonra temizlik. Ağ yok: fetch testlerde sahtedir.
 */
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

export const hareketTercihi = { azaltilmis: false };

if (typeof window !== "undefined") {
  class SahteResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Object.assign(window, { ResizeObserver: SahteResizeObserver });
  window.matchMedia = (sorgu: string) => ({
    matches: sorgu.includes("prefers-reduced-motion") ? hareketTercihi.azaltilmis : false,
    media: sorgu, onchange: null,
    addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {},
    dispatchEvent: () => false,
  });
  afterEach(() => {
    cleanup();
    hareketTercihi.azaltilmis = false;
  });
}
