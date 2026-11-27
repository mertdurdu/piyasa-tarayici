import { rmSync } from "node:fs";
import { resolve } from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/**
 * public/yerel-logolar/ (git dışı kişisel marka simgeleri) derlemeye kopyalanmaz: Vite public/'i olduğu gibi
 * kopyalar, bu eklenti derleme bitince dist/yerel-logolar'ı siler. Gerçek veride simgeleri dashboard_api
 * doğrudan bu klasörden sunar (/yerel-logolar); demoda hiç kullanılmaz.
 */
function yerelLogolariDisla(): Plugin {
  return {
    name: "yerel-logolari-disla",
    apply: "build",
    closeBundle() {
      rmSync(resolve(import.meta.dirname, "dist", "yerel-logolar"), { recursive: true, force: true });
    },
  };
}

// Geliştirme sunucusu yalnızca 127.0.0.1'de; /api istekleri yerel dashboard API'sine aktarılır.
// assetsInlineLimit 0: fontlar data: adresi olarak gömülmez (CSP default-src 'self' bunu engeller).
export default defineConfig({
  plugins: [react(), tailwindcss(), yerelLogolariDisla()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8765" },
    // Geliştirmede /yerel-logolar Vite'in public/ klasöründen gelir
  },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true },
  build: {
    outDir: "dist",
    sourcemap: false,
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
  },
  test: {
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
    environment: "node",
    setupFiles: ["src/test/kurulum.ts"],
    // NumberFlow ve esm-env dönüştürülür: CSP testi tarayıcı kipini (BROWSER) taklit eder
    server: { deps: { inline: ["number-flow", "@number-flow/react", "esm-env"] } },
  },
});
