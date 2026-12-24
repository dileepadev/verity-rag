import { defineConfig, devices } from "@playwright/test";

const WEB = "http://localhost:3010";
const API = "http://localhost:8010";

export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  use: { baseURL: WEB, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: devices["Desktop Chrome"] },
    { name: "phone", use: devices["Pixel 7"] },
  ],
  webServer: [
    {
      command: "uv run python tests/e2e_server.py",
      cwd: "..",
      url: `${API}/healthz`,
      timeout: 60_000,
    },
    {
      command: "npm run build && npm run start -- --port 3010",
      env: { NEXT_PUBLIC_API_URL: API },
      url: WEB,
      timeout: 180_000,
    },
  ],
});
