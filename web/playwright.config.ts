import { defineConfig } from "@playwright/test";

// Needs: docker compose up -d, the API on :8000, and the static export served on :3000
// (npm run build && python -m http.server 3000 -d out). See build/dev-setup.md.
export default defineConfig({
  testDir: "e2e",
  use: { baseURL: process.env.WEB_URL ?? "http://localhost:3000", trace: "retain-on-failure" },
});
