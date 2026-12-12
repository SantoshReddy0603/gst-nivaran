import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  reporter: "list",
  use: { baseURL: "http://localhost:3100", headless: true, launchOptions: { args: ["--mute-audio"] } },
  webServer: {
    command: "npx next build && npx next start -p 3100",
    port: 3100,
    timeout: 300_000,
    reuseExistingServer: true,
    env: { NEXT_PUBLIC_USE_MOCKS: "1" },
  },
});
