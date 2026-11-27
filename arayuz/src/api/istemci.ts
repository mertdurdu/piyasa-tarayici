/**
 * Yerel API istemcisi. Yalnızca GET; aynı köken (/api). Tipler OpenAPI şemasından üretilir (npm run tip).
 */
import type { components } from "./sema";

export type Saglik = components["schemas"]["Saglik"];
export type GenelBakis = components["schemas"]["GenelBakis"];
export type AylikSeri = components["schemas"]["AylikSeri"];
export type Varliklar = components["schemas"]["Varliklar"];
export type Kurallar = components["schemas"]["Kurallar"];

export class ApiHatasi extends Error {
  constructor(public readonly durum: number, mesaj: string) {
    super(mesaj);
  }
}

async function getir<T>(yol: string): Promise<T> {
  const yanit = await fetch(yol, { headers: { Accept: "application/json" } });
  if (!yanit.ok) {
    let mesaj = `İstek başarısız (${yanit.status})`;
    try {
      const govde = (await yanit.json()) as { detail?: unknown };
      if (typeof govde.detail === "string") mesaj = govde.detail;
    } catch {
      // gövde JSON değil; genel mesaj kalır
    }
    throw new ApiHatasi(yanit.status, mesaj);
  }
  return (await yanit.json()) as T;
}

export const saglikGetir = () => getir<Saglik>("/api/saglik");
