/** Bileşen testi yardımcıları: sahte fetch (yalnızca /api yolları) ve sorgu istemcisi. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { vi } from "vitest";

export type Yanitlar = Record<string, unknown | { durum: number; govde: unknown }>;

export function sahteFetch(yanitlar: (yol: string) => { durum?: number; govde: unknown } | undefined) {
  const f = vi.fn(async (girdi: RequestInfo | URL) => {
    const yol = String(girdi);
    if (!yol.startsWith("/api/")) throw new Error(`Beklenmeyen istek: ${yol}`);
    const y = yanitlar(yol);
    if (!y) return new Response(JSON.stringify({ detail: "yok" }), { status: 404 });
    return new Response(JSON.stringify(y.govde), { status: y.durum ?? 200,
      headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", f);
  return f;
}

export function cizim(oge: ReactElement) {
  const istemci = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  return render(<QueryClientProvider client={istemci}>{oge}</QueryClientProvider>);
}
