// The summary that opens after a call: what the AI writes, what you change, and what is saved.

import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Call } from "../src/api/backend.ts";
import {
  FakeSocket,
  makeCall,
  makeDraft,
  makeLines,
  makeSummary,
  openApp,
  requests,
  resetBackend,
} from "./fakes.ts";

beforeEach(resetBackend);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SUMMARY = "/api/calls/call-1/summary";
const hungUp = (changes: Partial<Call>) =>
  makeCall({
    status: "ended",
    answered_at: "2026-06-12T10:00:05Z",
    ended_at: "2026-06-12T10:04:12Z",
    transcript: makeLines("Kettle nahi aaya", "Kal call karte hain"),
    summary: makeSummary(),
    ...changes,
  });

async function show(changes: Partial<Call> = {}) {
  await openApp();
  FakeSocket.latest.send(hungUp(changes));
}
const update = (changes: Partial<Call>) => FakeSocket.latest.send(hungUp(changes));
const input = (label: string | RegExp) =>
  screen.getByLabelText<HTMLInputElement | HTMLSelectElement>(label);
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const page = () => document.body.textContent;
const byAi = (value: string) => ({ value, source: "ai" }) as const;

test("the AI writes it, with the words behind the promise", async () => {
  await show();
  expect(page()).toContain("The AI is writing it");
  const promise = { ...byAi("Call tomorrow"), quote: "Kal call karte hain", line: 2 };
  update({ summary: makeSummary({ written: true }, { summary: byAi("Kettle is late."), promise }) });
  expect(page()).not.toContain("The AI is writing it");
  expect(input("Summary").value).toBe("Kettle is late.");
  expect(page()).toContain("“Kal call karte hain” · You, 0:10");
});

test("saving sends exactly what is on the screen", async () => {
  await show({ summary: makeSummary({ written: true }, { outcome: byAi("solved") }) });
  await userEvent.type(input(/^Summary/), "All good");
  requests.length = 0;
  await click("Save"); // without leaving the field first
  expect(requests.at(-1)).toBe(
    `POST ${SUMMARY}/save {"values":{"summary":"All good","outcome":"solved","promise":"","promise_on":""}}`,
  );
});

test("a change is sent when you leave the field, and the AI doesn't overwrite it", async () => {
  await show();
  await userEvent.type(input(/^Summary/), "Mine");
  update({ summary: makeSummary({ written: true }, { summary: byAi("The AI's") }) });
  expect(input("Summary").value).toBe("Mine");
  await userEvent.tab();
  expect(requests).toEqual([`POST ${SUMMARY}/field {"name":"summary","value":"Mine"}`]);
});

test("nobody can call until it is saved or skipped", async () => {
  await show();
  await click("Get a call");
  const caller = await screen.findByRole<HTMLButtonElement>("button", { name: /^Hidden number/ });
  expect(caller.disabled).toBe(true);
  expect(page()).toContain("Save or skip the summary first");
  await click("Skip");
  expect(requests).toEqual([`POST ${SUMMARY}/skip`]);
  update({ summary: makeSummary({ status: "skipped" }) });
  expect(page()).toContain("Skipped. Nothing was saved.");
  expect(caller.disabled).toBe(false);
});

test("the customer can still be picked for the summary", async () => {
  await show({ customer: null, caller: "shared" });
  expect(page()).toContain("so we know whose call this was");
  expect(screen.getByRole("heading", { name: "Who is calling?" })).toBeDefined();
});

test("an open form comes before the summary, and a finished one after it", async () => {
  await show({ draft: makeDraft() });
  expect(page().indexOf("Approve")).toBeLessThan(page().indexOf("Call summary"));
  update({ draft: makeDraft({ status: "approved", reference: "RQ3001" }) });
  expect(page().indexOf("saved as RQ3001")).toBeGreaterThan(page().indexOf("Call summary"));
});

test("a form that opens after the call doesn't push the summary away", async () => {
  await show();
  update({ draft: makeDraft() });
  expect(page().indexOf("Approve")).toBeGreaterThan(page().indexOf("Call summary"));
});

test("says so when the AI can't write it", async () => {
  await show({ ai_problem: "The AI is off" });
  expect(page()).toContain("The AI is off");
  expect(page()).not.toContain("The AI is writing it");
});

test("a saved summary is part of the history, with the promise", async () => {
  await show({ summary: makeSummary({ status: "saved" }) });
  expect(page()).toContain("Saved under Earlier contact.");
  expect(page()).toContain("We promised: Call with a delivery date (by 13 Jun 2026)");
  expect(page()).toContain("Phone · 11 Jun 2026 · We follow up");
});
