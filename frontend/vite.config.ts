// Vite runs the site while you develop, and turns it into plain files for hosting.
// Vitest, which runs the tests, reads the same file.

import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // The backend only accepts this exact address, so stop with an error rather than pick another port.
  server: { port: 5173, strictPort: true },
  test: {
    environment: "jsdom", // a pretend browser, so tests can draw components without opening one
    include: ["tests/**/*.test.{ts,tsx}"],
    env: { VITE_BACKEND_URL: "http://backend.test" },
  },
});
