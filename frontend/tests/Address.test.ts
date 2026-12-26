// @vitest-environment node
// (Reading the settings file needs Node, not the pretend browser that the other tests use.)

import { loadEnv } from "vite";
import { expect, test, vi } from "vitest";

// The other tests use a pretend backend, which has no cookies. So they all passed while signing in
// was impossible in a real browser. See .env.development for the reason.
test("the page and the backend are the same website, so the browser keeps the cookie", () => {
  vi.stubEnv("VITE_BACKEND_URL", undefined); // the tests' own address would win over the file

  const settings = loadEnv("development", ".", "VITE_");

  // Like the page itself, http://localhost:5173.
  expect(new URL(settings.VITE_BACKEND_URL ?? "").hostname).toBe("localhost");
  vi.unstubAllEnvs();
});

test("online, the screens ask the backend at their own address", () => {
  vi.stubEnv("VITE_BACKEND_URL", undefined);
  expect(loadEnv("production", ".", "VITE_").VITE_BACKEND_URL).toBe("/");
  vi.unstubAllEnvs();
});
