// The whole page, used the way a support person would: read it, and click what it offers.

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../src/App.tsx";
import { asha,
  FakeSocket,
  fakeFetch,
  makeCall,
  makeLines,
  replies,
  requests,
  resetBackend,
} from "./fakes.ts";

beforeEach(() => {
  resetBackend();
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.stubGlobal("fetch", fakeFetch);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const page = () => document.body.textContent;

test("waits for a call, then shows who is ringing and why", async () => {
  render(<App />);
  FakeSocket.latest.send(null);
  expect(screen.getByRole("heading", { name: "Waiting for a call" })).toBeDefined();
  expect(await screen.findByText("Test Shop")).toBeDefined();

  FakeSocket.latest.send(makeCall());
  expect(screen.getByRole("heading", { name: "Asha Nair" })).toBeDefined();
  expect(document.title).toBe("Ringing: Asha Nair");
  for (const text of [
    "Delivery is 2 days late",
    "Confirm who you are speaking to",
    "Kettle × 2",
    "₹3,499",
    "Shipped, promised by 10 Jun 2026",
    "In progress",
    "Asked where the kettle is",
  ]) {
    expect(page()).toContain(text);
  }
});

test("leaves out what a store doesn't know about someone", () => {
  render(<App />);
  const order = { ...asha.orders[0]!, promised_on: null };
  const customer = { ...asha, city: null, languages: null, email_hint: null, orders: [order] };
  FakeSocket.latest.send(makeCall({ customer }));
  expect(screen.getByText("+91 90000 00001 · Customer since 9 Mar 2024")).toBeDefined();
  expect(screen.getByText("Shipped")).toBeDefined();
  expect(page()).not.toContain("null");
});

test("answers and ends the call", async () => {
  render(<App />);
  FakeSocket.latest.send(makeCall());
  fireEvent.click(await button("Answer"));
  const answered_at = new Date().toISOString();
  FakeSocket.latest.send(makeCall({ status: "active", answered_at }));
  expect(page()).toContain("On call 0:0");
  expect(screen.queryByRole("button", { name: "Answer" })).toBeNull();

  fireEvent.click(await button("End call"));
  FakeSocket.latest.send(
    makeCall({ status: "ended", answered_at: "2026-06-12T10:00:05Z", ended_at: "2026-06-12T10:04:12Z" }),
  );
  expect(page()).toContain("Ended after 4:07");
  expect(screen.queryByRole("button", { name: "End call" })).toBeNull();
  expect(document.title).toBe("Call Copilot");
  expect(requests).toEqual(["POST /api/calls/call-1/answer", "POST /api/calls/call-1/end"]);
});

test("the conversation arrives next to the customer's details, and stays after the call", () => {
  render(<App />);
  const answered_at = "2026-06-12T10:00:05Z";
  FakeSocket.latest.send(makeCall({ status: "active", answered_at, transcript: makeLines("Hello") }));
  FakeSocket.latest.send(
    makeCall({ status: "active", answered_at, transcript: makeLines("Hello", "Namaste") }),
  );
  expect(page()).toContain("Namaste");
  expect(page()).toContain("Delivery is 2 days late");

  const ended_at = "2026-06-12T10:01:05Z";
  FakeSocket.latest.send(
    makeCall({ status: "ended", answered_at, ended_at, transcript: makeLines("Hello", "Namaste") }),
  );
  expect(page()).toContain("Namaste");
});

test("asks who is calling when a number is shared", async () => {
  render(<App />);
  const same_number = [
    { id: 5, name: "Anil", city: "Surat" },
    { id: 6, name: "Rekha", city: "Surat" },
  ];
  FakeSocket.latest.send(makeCall({ caller: "shared", customer: null, likely_reasons: [], same_number }));
  expect(screen.getByRole("heading", { name: "Who is calling?" })).toBeDefined();
  fireEvent.click(await button("Rekha, Surat"));
  expect(requests).toEqual(['POST /api/calls/call-1/customer {"customer_id":6}']);
});

test.each([
  ["unknown", "New caller"],
  ["hidden", "Hidden number"],
] as const)("finds an %s caller by order number", async (caller, heading) => {
  render(<App />);
  FakeSocket.latest.send(makeCall({ caller, customer: null, same_number: [], likely_reasons: [] }));
  expect(screen.getByRole("heading", { name: heading })).toBeDefined();

  replies.set("/api/calls/call-1/order", () =>
    Response.json({ detail: "No order has that number." }, { status: 404 }),
  );
  fireEvent.change(screen.getByLabelText("Order number"), { target: { value: "HA9" } });
  fireEvent.click(await button("Find"));
  expect((await screen.findByRole("alert")).textContent).toBe("No order has that number.");
  expect(requests).toEqual(['POST /api/calls/call-1/order {"order_number":"HA9"}']);
});

test("the simulated phone rings, but not during a call", async () => {
  render(<App />);
  FakeSocket.latest.send(null);
  fireEvent.click(await button(/^Hidden number/));
  expect(requests).toEqual(['POST /api/sandbox/calls {"phone":null,"live":false}']);
  FakeSocket.latest.send(makeCall());
  expect(((await button(/^Hidden number/)) as HTMLButtonElement).disabled).toBe(true);
});

test("there is no simulated phone outside the sandbox", async () => {
  replies.set("/api/info", () => Response.json({ company_name: "Real Shop", sandbox: false }));
  render(<App />);
  FakeSocket.latest.send(null);
  expect(await screen.findByText("Real Shop")).toBeDefined();
  expect(page()).not.toContain("Simulated phone");
});

test("reconnects by itself, waiting longer each time, and catches up", () => {
  vi.useFakeTimers();
  render(<App />);
  FakeSocket.latest.send(makeCall());

  FakeSocket.latest.drop();
  // The call stays on screen, with a clear warning that it may be old.
  expect(screen.getByRole("alert").textContent).toContain("this page may be out of date");
  expect(screen.getByRole("heading", { name: "Asha Nair" })).toBeDefined();

  const pass = (milliseconds: number) => act(() => vi.advanceTimersByTime(milliseconds));
  pass(499);
  expect(FakeSocket.all).toHaveLength(1);
  pass(1);
  expect(FakeSocket.all).toHaveLength(2);
  FakeSocket.latest.drop(); // still down, so the next wait is twice as long
  pass(999);
  expect(FakeSocket.all).toHaveLength(2);
  pass(1);
  expect(FakeSocket.all).toHaveLength(3);

  FakeSocket.latest.send(null); // back, and the call has ended in the meantime
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("heading", { name: "Waiting for a call" })).toBeDefined();
});

test("stops reconnecting when the page is closed", () => {
  vi.useFakeTimers();
  const { unmount } = render(<App />);
  FakeSocket.latest.drop();
  unmount();
  vi.advanceTimersByTime(60_000);
  expect(FakeSocket.all).toHaveLength(1);
});

test("explains when the backend can't be reached", async () => {
  render(<App />);
  FakeSocket.latest.send(makeCall());
  await button(/^Hidden number/); // the page has finished loading; only now does the backend go away
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));
  fireEvent.click(await button("Answer"));
  expect((await screen.findByRole("alert")).textContent).toContain("Can't reach the backend");
  // The button works again, so the person can retry.
  expect(((await button("Answer")) as HTMLButtonElement).disabled).toBe(false);
});
