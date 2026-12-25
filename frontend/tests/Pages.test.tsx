// The pages beside the call: home, past calls and customers.

import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  asha,
  FakeSocket,
  makeCall,
  makeDraft,
  makeLines,
  makePast,
  makeSummary,
  openApp,
  overview,
  questions,
  replies,
  requests,
  resetBackend,
} from "./fakes.ts";

beforeEach(resetBackend);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const page = () => document.body.textContent;
const heading = (name: string | RegExp) => screen.findByRole("heading", { name });
const click = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole("button", { name }));

test("home shows what is due, and how the week went", async () => {
  await openApp("/");
  await heading("1 thing is overdue");
  for (const text of ["2 days late", "Tomorrow", "95%", "7 calls answered in seven days, 1 missed", "1 h 7 min"]) {
    expect(page()).toContain(text);
  }
  // The chart is a table for whoever can't see it.
  expect(screen.getByRole("row", { name: "Fri 1 1" })).toBeDefined();
});

test("ticking something off, and taking it back", async () => {
  await openApp("/");
  const [request, promise] = await screen.findAllByRole<HTMLInputElement>("checkbox");
  await userEvent.click(promise!);
  await vi.waitFor(() => expect(promise!.checked).toBe(true));
  await userEvent.click(promise!);
  await vi.waitFor(() => expect(promise!.checked).toBe(false));

  const detail = "Only the store can do that.";
  replies.set("/api/requests/RQ1/done", () => Response.json({ detail }, { status: 409 }));
  await userEvent.click(request!);
  await screen.findByText(detail);
  expect(request!.checked).toBe(false);
  expect(requests).toEqual([
    'POST /api/promises/31/done {"done":true}',
    'POST /api/promises/31/done {"done":false}',
    'POST /api/requests/RQ1/done {"done":true}',
  ]);
});

test("home on the very first day", async () => {
  const days = overview.days.map(({ day }) => ({ day, answered: 0, missed: 0 }));
  const nothing = { ...overview, todos: [], days, fields_saved: 0, fields_by_ai: 0 };
  replies.set("/api/overview", () => Response.json(nothing));
  await openApp("/");
  await heading("Nothing left to do");
  expect(page()).toContain("No calls yet.");
  expect(page()).not.toContain("NaN");
});

test("past calls: search them, and load older ones", async () => {
  replies.set("/api/history", () => Response.json({ calls: [makePast()], more: true }));
  await openApp("/calls");
  await screen.findByText("The kettle is late.");
  expect(page()).toContain("1:15");
  expect(page()).toContain("Complaint RQ3001");

  const missed = { id: "call-8", customer_name: null, phone: null, seconds: null, summary: null };
  replies.set("/api/history", () => Response.json({ calls: [makePast(missed)], more: false }));
  await click("Show older calls");
  await screen.findByText("Hidden number");
  expect(page()).toContain("The kettle is late."); // the newer one stays
  expect(page()).toContain("Missed");
  expect(screen.queryByRole("button", { name: "Show older calls" })).toBeNull();

  replies.set("/api/history", () => Response.json({ calls: [], more: false }));
  await userEvent.type(screen.getByLabelText("Search past calls"), "kal & aaj");
  await screen.findByText("No call matches “kal & aaj”.");
  const asked = questions.filter((question) => question.startsWith("/api/history"));
  expect(asked).toEqual([
    "/api/history?search=",
    "/api/history?search=&before=2026-06-11T10%3A00%3A00Z",
    "/api/history?search=kal+%26+aaj", // once, and not at every letter
  ]);
});

test("a past call shows what was said, and marks what the AI used", async () => {
  const call = makeCall({
    status: "ended",
    answered_at: "2026-06-12T10:00:05Z",
    ended_at: "2026-06-12T10:01:20Z",
    transcript: makeLines("Order abhi tak nahi aaya", "Kal call karte hain"),
    draft: makeDraft(
      { status: "approved", reference: "RQ3001" },
      { topic: { value: "late_delivery", source: "ai", quote: "abhi tak nahi aaya", line: 1 } },
    ),
    summary: makeSummary({ status: "skipped" }),
  });
  replies.set("/api/history/call-9", () => Response.json({ handled_by: "Priya Nair", call }));
  await openApp("/calls/call-9");
  await heading("Complaint RQ3001");
  expect(page()).toContain("1:15 minutes · Priya Nair");
  const marks = [...document.querySelectorAll(".transcript li mark")].map((mark) => mark.textContent);
  expect(marks).toEqual(["abhi tak nahi aaya"]);
  expect(screen.queryByRole("heading", { name: "Call summary" })).toBeNull(); // it was skipped

  await userEvent.hover(screen.getByText("Late delivery"));
  expect(document.querySelector("mark.strong")?.textContent).toBe("abhi tak nahi aaya");
});

test("customers: search, and open one", async () => {
  replies.set("/api/customers", () => Response.json([{ id: 7, name: "Asha Nair", city: "Kochi" }]));
  replies.set("/api/customers/7", () =>
    Response.json({
      customer: asha,
      likely_reasons: [{ urgency: "open", title: "We made a promise", detail: "Call back" }],
      calls: [makePast()],
    }),
  );
  await openApp("/customers");
  await userEvent.click(await screen.findByRole("link", { name: /Asha Nair/ }));
  await heading("Asha Nair");
  expect(location.pathname).toBe("/customers/7");
  for (const text of ["We made a promise", "Kettle × 2", "The kettle is late."]) {
    expect(page()).toContain(text);
  }
  history.back();
  await screen.findByLabelText("Search customers");
});

test("something that doesn't exist, or isn't yours", async () => {
  const detail = "We can't find that call.";
  replies.set("/api/history/nope", () => Response.json({ detail }, { status: 404 }));
  await openApp("/calls/nope");
  await screen.findByText(detail);
});

test("the phone rings on every page, and answering opens the call", async () => {
  await openApp("/customers");
  FakeSocket.latest.send(makeCall());
  expect(page()).toContain("Asha Nair is calling · Delivery is 2 days late");
  await click("Answer");
  await vi.waitFor(() => expect(location.pathname).toBe("/call"));
  expect(requests).toEqual(["POST /api/calls/call-1/answer"]);
});

test("a page that breaks doesn't take the call with it", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {}); // React reports it there, as it should
  replies.set("/api/overview", () => Response.json({ nonsense: true }));
  await openApp("/");
  await heading("This page broke");
  FakeSocket.latest.send(makeCall());
  await click("Answer");
  await heading("Asha Nair");
});
