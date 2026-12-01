import { defineConfig } from "@playwright/test";

import temel from "./playwright.config";

/**
 * Kısa geçmişli demo senaryosu (baslat.py --demo --senaryo kisa): ilk gerçek açılışın durumu, uydurma rakamlarla.
 * Port sabit (8765) olduğu için ana yapılandırmayla aynı anda değil, ondan sonra çalışır:
 * npx playwright test -c playwright.kisa.config.ts
 */
const python = process.env.PYTHON ?? "python";
// Açılış "bugün"den 15 gün önce; önceki ay sonundan sonra kalsın diye ayın 16'sından sonraki bir gün (yoksa "Ay"
// seçilebilir ve varsayılan olur). pytest'teki kısa senaryo günüyle aynı (tests/test_dashboard_kisa.py KISA_BUGUN).
const kisaBugun = process.env.PIYASA_DEMO_BUGUN || "2026-11-29";

export default defineConfig({
  ...temel,
  testMatch: "kisa.spec.ts",
  testIgnore: [],
  webServer: {
    ...temel.webServer,
    command: `"${python}" ../baslat.py --demo --senaryo kisa --tarayicisiz`,
    env: { PIYASA_DEMO_BUGUN: kisaBugun },
  },
});
