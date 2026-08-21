import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    css: true,
    globals: true,
    // Booting jsdom on a synced OneDrive folder is slow, and test-all.cmd is
    // often run while the dev server is already up. The default 5 s makes these
    // render tests fail on load rather than on behaviour.
    testTimeout: 30_000,
    hookTimeout: 30_000,
  },
});
