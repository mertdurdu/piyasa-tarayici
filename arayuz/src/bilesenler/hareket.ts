/**
 * Hareket tercihi. prefers-reduced-motion açıksa rakam geçişleri (NumberFlow) kapalıdır; CSS geçişleri
 * index.css'te aynı sorguyla kapanır.
 */
import { useSyncExternalStore } from "react";

const SORGU = "(prefers-reduced-motion: reduce)";

function medya(): MediaQueryList | null {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(SORGU) : null;
}

export function hareketAzaltilmisMi(): boolean {
  return medya()?.matches ?? false;
}

function abone(geriCagir: () => void): () => void {
  const m = medya();
  if (!m) return () => {};
  m.addEventListener("change", geriCagir);
  return () => m.removeEventListener("change", geriCagir);
}

export function useHareketAzaltilmis(): boolean {
  return useSyncExternalStore(abone, hareketAzaltilmisMi, () => false);
}

/** Rakam geçişinin süresi: bu süre sonunda izin kalkar (arka plan yenilemesi düz kalır). */
export const HAREKET_SURESI_MS = 1200;
