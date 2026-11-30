/**
 * Yerel API istemcisi. Yalnızca GET; aynı köken (/api). Tipler OpenAPI şemasından üretilir (npm run tip).
 */
import type { components } from "./sema";

export type Saglik = components["schemas"]["Saglik"];
export type GenelBakis = components["schemas"]["GenelBakis"];
export type AylikSeri = components["schemas"]["AylikSeri"];
export type Varliklar = components["schemas"]["Varliklar"];
export type Kurallar = components["schemas"]["Kurallar"];
type Sema = components["schemas"];
export type Kova = Sema["Kova"];
export type AyakAgirligi = Sema["AyakAgirligi"];
export type AylikNokta = Sema["AylikNokta"];
export type KovaGrubu = Sema["KovaGrubu"];
export type AyakGrubu = Sema["AyakGrubu"];
export type VarlikSatiri = Sema["VarlikSatiri"];
export type HesapSatiri = Sema["HesapSatiri"];
export type Maliyet = Sema["Maliyet"];
export type VadeBilgisi = Sema["VadeBilgisi"];
export type DonemDegisimi = Sema["DonemDegisimi"];
export type Logolar = Sema["Logolar"];
export type SelaleAdimi = Sema["SelaleAdimi"];
export type DonemSecenegi = Sema["DonemSecenegi"];
export type DagilimGrubu = Sema["DagilimGrubu"];
export type ZamanIsareti = Sema["ZamanIsareti"];
export type AyakCubugu = Sema["AyakCubugu"];
export type OlcekIsareti = Sema["OlcekIsareti"];
export type TazelikSatiri = Sema["TazelikSatiri"];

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

export type Donem = DonemSecenegi["donem"];

/** Dönem verilmezse API varsayılanı seçer (kısa geçmişte "Açılıştan beri"); seçilen dönem yanıtta yazar. */
export const genelBakisGetir = (donem?: Donem | null) =>
  getir<GenelBakis>(donem ? `/api/genel-bakis?donem=${encodeURIComponent(donem)}` : "/api/genel-bakis");
export const aylikSeriGetir = () => getir<AylikSeri>("/api/aylik-seri");
export const varliklarGetir = () => getir<Varliklar>("/api/varliklar");
export const kurallarGetir = () => getir<Kurallar>("/api/kurallar");
export const logolarGetir = () => getir<Logolar>("/api/logolar");

/** Sorgu hatasını tek cümlelik Türkçe metne çevirir (API yanıt verdiyse kendi mesajı). */
export function hataMetni(hata: unknown): string {
  if (hata instanceof ApiHatasi) return hata.message;
  // fetch bağlantı kurulamayınca TypeError verir; başka hata (ör. bozuk JSON) yanıtın okunamadığıdır
  if (hata instanceof TypeError) return "API'ye ulaşılamadı. Dashboard'u 'python baslat.py' ile başlatın.";
  return "API yanıtı okunamadı; sayfayı yenileyin.";
}
