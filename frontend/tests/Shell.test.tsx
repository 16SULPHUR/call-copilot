// Working fast: the keys, the search window and the tour.

import { cleanup, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Call } from "../src/api/backend.ts";
import { stepFor } from "../src/shell/Tour.tsx";
import {
  FakeSocket,
  makeCall,
  makeDraft,
  makePast,
  makeSummary,
  openApp,
  replies,
  requests,
  resetBackend,
  tess,
} from "./fakes.ts";

beforeEach(resetBackend);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const press = (key: string, changes = {}) => fireEvent.keyDown(document.activeElement!, { key, ...changes });
const talked = { answered_at: "2026-06-12T10:00:05Z", ended_at: "2026-06-12T10:04:12Z" };

test("answer and hang up with a key", async () => {
  await openApp();
  press("a"); // nobody is calling, so nothing happens
  FakeSocket.latest.send(makeCall());
  press("a");
  await vi.waitFor(() => expect(requests).toEqual(["POST /api/calls/call-1/answer"]));
  FakeSocket.latest.send(makeCall({ status: "active", answered_at: talked.answered_at }));
  await vi.waitFor(() => expect(screen.getByText("End call")).toHaveProperty("disabled", false));
  press("x"); // without Shift it does nothing
  press("X", { shiftKey: true });
  await vi.waitFor(() => expect(requests.at(-1)).toBe("POST /api/calls/call-1/end"));
  expect(requests).toHaveLength(2);
});

test("a letter that you type into a field is only a letter", async () => {
  await openApp();
  FakeSocket.latest.send(makeCall({ caller: "unknown", customer: null, same_number: [] }));
  screen.getByLabelText("Order number").focus();
  press("a");
  press("?");
  expect(requests).toEqual([]);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("Ctrl+Enter finishes the form you are working in", async () => {
  await openApp();
  FakeSocket.latest.send(
    makeCall({ status: "ended", ...talked, draft: makeDraft(), summary: makeSummary() }),
  );
  screen.getByLabelText(/^Summary/).focus();
  press("Enter", { ctrlKey: true });
  await vi.waitFor(() => expect(requests.at(-1)).toContain("/summary/save"));
  screen.getByLabelText(/^Topic/).focus();
  press("Enter", { ctrlKey: true });
  await vi.waitFor(() => expect(requests.at(-1)).toContain("/form/approve"));
});

test("behind an open window the keys do nothing", async () => {
  await openApp();
  FakeSocket.latest.send(makeCall());
  press("?");
  await screen.findByRole("dialog", { name: "Keyboard shortcuts" });
  press("a");
  expect(requests).toEqual([]);
});

test("Ctrl+K finds pages, customers and calls", async () => {
  replies.set("/api/customers", () => Response.json([{ id: 7, name: "Asha Nair", city: "Kochi" }]));
  replies.set("/api/history", () => Response.json({ calls: [makePast()], more: false }));
  await openApp("/");
  press("k", { ctrlKey: true });
  const field = await screen.findByRole("combobox", { name: /^Search/ });
  const names = () => screen.getAllByRole("option").map((option) => option.querySelector("strong")!.textContent);
  expect(names()).toContain("Past calls");
  expect(names()).toContain("Dark look");

  const call = makeCall({ status: "ended" });
  replies.set("/api/history/call-9", () => Response.json({ handled_by: "Priya Nair", call }));
  await userEvent.type(field, "ash");
  await vi.waitFor(() => expect(names()).toEqual(["Asha Nair", "Asha Nair"])); // the customer, the call
  await userEvent.type(field, "{ArrowDown}{Enter}");
  expect(location.pathname).toBe("/calls/call-9");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the search says so when it finds nothing", async () => {
  replies.set("/api/customers", () => Response.json([]));
  replies.set("/api/history", () => Response.json({ calls: [], more: false }));
  await openApp("/");
  press("k", { ctrlKey: true });
  await userEvent.type(await screen.findByRole("combobox", { name: /^Search/ }), "zzz{ArrowDown}{Enter}");
  await screen.findByText("Nothing found for “zzz”.");
});

test("light or dark is remembered", async () => {
  await openApp("/account");
  await userEvent.click(await screen.findByLabelText("Dark"));
  expect(document.documentElement.style.colorScheme).toBe("dark");
  cleanup();
  await openApp("/account");
  expect((await screen.findByLabelText<HTMLInputElement>("Dark")).checked).toBe(true);
});

test("the tour always fits what is happening", () => {
  const draft = makeDraft();
  const summary = makeSummary();
  const { answered_at } = talked;
  const at = (changes: Partial<Call>) => stepFor(makeCall(changes)).id;
  expect(stepFor(null).id).toBe("start");
  expect(at({})).toBe("ringing");
  expect(at({ status: "active", answered_at })).toBe("listening");
  expect(at({ status: "active", answered_at, draft })).toBe("filling");
  expect(at({ status: "active", answered_at, draft: { ...draft, status: "approved" } })).toBe("end");
  expect(at({ status: "ended", ...talked, draft, summary })).toBe("approve");
  expect(at({ status: "ended", ...talked, summary })).toBe("summary");
  expect(at({ status: "ended", ...talked, summary: { ...summary, status: "saved" } })).toBe("done");
});

test("a visitor sees the tour once, and can ask for it again", async () => {
  replies.set("/api/session", () => Response.json({ ...tess, role: "visitor", email: null }));
  await openApp("/account");
  await userEvent.click(await screen.findByRole("button", { name: "Let Sunita call me" }));
  expect(requests).toEqual(['POST /api/sandbox/calls {"phone":"+919000000001","live":false}']);
  await userEvent.click(screen.getByRole("button", { name: "End the tour" }));
  cleanup();
  await openApp("/account");
  expect(screen.queryByRole("complementary", { name: "Tour" })).toBeNull();
  await userEvent.click(await screen.findByRole("button", { name: "Show me around" }));
  expect(screen.getByRole("complementary", { name: "Tour" })).toBeDefined();
});
