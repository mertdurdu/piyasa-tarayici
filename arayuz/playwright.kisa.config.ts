import { defineConfig } from "@playwright/test";

import temel from "./playwright.config";

/**
 * Kısa geçmişli demo senaryosu (baslat.py --demo --senaryo kisa): ilk gerçek açılışın durumu, uydurma rakamlarla.
 * Port sabit (8765) olduğu için ana yapılandırmayla aynı anda değil, ondan sonra çalışır:
 * npx playwright test -c playwright.kisa.config.ts
 */
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  ...temel,
  testMatch: "kisa.spec.ts",
  testIgnore: [],
  webServer: {
    ...temel.webServer,
    command: `"${python}" ../baslat.py --demo --senaryo kisa --tarayicisiz`,
  },
});
