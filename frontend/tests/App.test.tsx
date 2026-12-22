import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../src/App.tsx";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the company name the backend sends", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ company_name: "Test Shop", sandbox: true }));
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Test Shop" })).toBeDefined();
});

test("explains when the backend can't be reached", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("Can't reach the backend");
});

test("shows the backend's own explanation of a problem", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ detail: "Database is asleep." }, { status: 503 }));
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Database is asleep.");
});
