import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "path";
import { fileURLToPath } from "url";

const rootDir = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    globals: true,
    // e2e/ holds Playwright specs, which import from "@playwright/test"
    // and drive a real browser. Vitest's default include pattern picks
    // up any **/*.test.* OR **/*.spec.* file, so without this it
    // collects them and fails at import. They are run by
    // `npx playwright test`, never here.
    exclude: ["**/node_modules/**", "**/dist/**", "**/.next/**", "e2e/**"],
  },
  resolve: {
    alias: {
      "@": rootDir,
    },
  },
});
