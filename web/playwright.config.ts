import { defineConfig } from "@playwright/test";

// E2E_URL points the tests at an already running build (for example one talking to the real API)
const external = process.env.E2E_URL;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  reporter: "list",
  use: { baseURL: external ?? "http://localhost:3100", headless: true, launchOptions: { args: ["--mute-audio"] } },
  webServer: external ? undefined : {
    command: "npx next build && npx next start -p 3100",
    port: 3100,
    timeout: 300_000,
    reuseExistingServer: true,
    env: { NEXT_PUBLIC_USE_MOCKS: "1" },
  },
});
