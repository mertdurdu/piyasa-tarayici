// @vitest-environment jsdom
/**
 * NumberFlow gölge DOM'una sabit bir <style> ekler. Sunucunun CSP'si satır içi stile yalnızca bu stilin
 * SHA-256 özetiyle izin verir ('unsafe-inline' yok). Özet csp.json'da durur ve dashboard_api.py oradan okur.
 * NumberFlow güncellenip stili değişirse bu test düşer: yeni özet csp.json'a yazılmalıdır.
 */
import { createHash } from "node:crypto";

import NumberFlow from "@number-flow/react";
import { render } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import csp from "../csp.json";

// esm-env tarayıcı kipinde: öğe tanımlanır ve gölge DOM kurulur (vite.config.ts'de inline)
vi.mock("esm-env", () => ({ BROWSER: true, DEV: false, NODE: false }));

it("NumberFlow stilinin özeti csp.json'da", () => {
  const { container } = render(<NumberFlow value={1234.5} />);
  const stiller = container.firstElementChild?.shadowRoot?.querySelectorAll("style") ?? [];
  expect(stiller.length).toBe(1);
  const metin = stiller[0]?.textContent ?? "";
  expect(metin.length).toBeGreaterThan(0);
  const ozet = `sha256-${createHash("sha256").update(metin, "utf8").digest("base64")}`;
  expect(csp.stil_ozetleri).toEqual([ozet]);
});
