import { defineConfig, devices } from "@playwright/test";

/**
 * Uçtan uca test yalnızca uydurma demo verisiyle çalışır: sunucuyu "baslat.py --demo" başlatır. Port 8765
 * doluysa baslat.py durur ve test düşer (açık kalmış gerçek veriyle çalışan bir dashboard'a bağlanılmaz).
 * PYTHON: Python yorumlayıcısı (varsayılan "python"); PW_KANAL: isteğe bağlı tarayıcı kanalı (ör. msedge).
 */
const python = process.env.PYTHON ?? "python";
const kanal = process.env.PW_KANAL;
/**
 * Demo "bugün"ü sabit (baslat.py yalnızca --demo ile okur): sonuç takvime bağlı kalmasın. Varsayılan gün
 * pytest'teki demo günüyle aynı (tests/conftest.py DEMO_BUGUN). Başka bir günü denemek için PIYASA_DEMO_BUGUN
 * verilebilir. Arayüz kendisi tarih üretmez (tarihler API'den gelir), tarayıcı saati sabitlenmez.
 */
const demoBugun = process.env.PIYASA_DEMO_BUGUN || "2026-11-26";

export default defineConfig({
  testDir: "e2e",
  // Kısa senaryo ayrı sunucuyla çalışır (playwright.kisa.config.ts)
  testIgnore: "kisa.spec.ts",
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:8765",
    trace: "off",
    screenshot: "off",
    video: "off",
    ...(kanal ? { channel: kanal } : {}),
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `"${python}" ../baslat.py --demo --tarayicisiz`,
    url: "http://127.0.0.1:8765/api/saglik",
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: "ignore",
    stderr: "pipe",
    env: { PIYASA_DEMO_BUGUN: demoBugun },
  },
});
