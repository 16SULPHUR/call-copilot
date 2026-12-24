// The form: what the AI fills in, what you change, and what is sent when you approve.

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Call } from "../src/api/backend.ts";
import { App } from "../src/App.tsx";
import {
  asha,
  FakeSocket,
  fakeFetch,
  makeCall,
  makeDraft,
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
  vi.unstubAllGlobals();
});

const FORM = "/api/calls/call-1/form";
const onCall = (changes: Partial<Call>) =>
  makeCall({
    status: "active",
    answered_at: "2026-06-12T10:00:05Z",
    transcript: makeLines("Order abhi tak nahi aaya"),
    ...changes,
  });

/** Show the page with this call on it. */
function show(changes: Partial<Call>) {
  render(<App />);
  FakeSocket.latest.send(onCall(changes));
}
const update = (changes: Partial<Call>) => FakeSocket.latest.send(onCall(changes));

const input = (label: string | RegExp) =>
  screen.getByLabelText<HTMLInputElement | HTMLSelectElement>(label);
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));
const page = () => document.body.textContent;

const late = { value: "late_delivery", source: "ai", quote: "abhi tak nahi aaya", line: 1 } as const;

test("there is no form before the call is answered", () => {
  render(<App />);
  FakeSocket.latest.send(makeCall());
  expect(screen.queryByRole("heading", { name: "Form" })).toBeNull();
});

test("a form can be started by hand", async () => {
  show({});
  expect(page()).toContain("Opens by itself");
  await click("Return");
  expect(requests).toEqual([`POST ${FORM} {"kind":"return"}`]);
});

test("the AI's values come with the words they are based on", () => {
  show({ draft: makeDraft({ remarks: ["RQ1 is already open"] }, { topic: late }) });
  expect(input("Topic").value).toBe("late_delivery");
  expect(page()).toContain("“abhi tak nahi aaya” · Customer, 0:05");
  expect(page()).toContain("RQ1 is already open");
  // What is still missing stands out. The topic is filled in, so it doesn't.
  expect(screen.getAllByText(/needed/)).toHaveLength(1);
  expect(input(/^Customer wants · needed/).value).toBe("");
});

test("an update from the AI doesn't touch what you are typing", async () => {
  show({ draft: makeDraft() });
  await userEvent.type(input(/^Customer wants/), "Deliver by");
  update({ draft: makeDraft({}, { topic: late, wish: { value: "A refund", source: "ai" } }) });
  expect(input(/^Customer wants/).value).toBe("Deliver by");
  expect(input("Topic").value).toBe("late_delivery"); // the other fields do follow the AI
  expect(requests).toEqual([]); // nothing is sent at every letter

  await userEvent.type(input(/^Customer wants/), " Friday");
  await userEvent.tab();
  expect(requests).toEqual([`POST ${FORM}/field {"name":"wish","value":"Deliver by Friday"}`]);
  // From now on the backend has it, so changes made on another screen show up here as well.
  update({ draft: makeDraft({}, { wish: { value: "Deliver by Friday", source: "person" } }) });
  expect(page()).toContain("Filled in by you");
  update({ draft: makeDraft({}, { wish: { value: "By Monday", source: "person" } }) });
  expect(input("Customer wants").value).toBe("By Monday");
});

test("picking from a list is saved at once, and emptying a field too", async () => {
  show({ draft: makeDraft({}, { product: { value: "HA1 Kettle", source: "ai", line: 1 } }) });
  await userEvent.selectOptions(input(/^Topic/), "other");
  await userEvent.selectOptions(input("Product"), "");
  expect(requests).toEqual([
    `POST ${FORM}/field {"name":"topic","value":"other"}`,
    `POST ${FORM}/field {"name":"product","value":null}`,
  ]);
});

test("a refused value stays on the screen, with the reason", async () => {
  replies.set(`${FORM}/field`, () =>
    Response.json({ detail: "Call back on: pick a day from today on." }, { status: 422 }),
  );
  show({ draft: makeDraft() });
  fireEvent.change(input("Call back on"), { target: { value: "2020-01-01" } });
  fireEvent.blur(input("Call back on"));
  expect((await screen.findByRole("alert")).textContent).toContain("pick a day from today on");
  expect(input("Call back on").value).toBe("2020-01-01");
});

test("approving sends exactly what is on the screen", async () => {
  show({ draft: makeDraft({}, { topic: late }) });
  await userEvent.type(input(/^Customer wants/), "Deliver soon");
  requests.length = 0;
  await click("Approve"); // without leaving the field first
  expect(requests.at(-1)).toBe(
    `POST ${FORM}/approve {"kind":"complaint","values":{"topic":"late_delivery","product":"","wish":"Deliver soon","call_on":""}}`,
  );
});

test("pressing Enter doesn't approve", async () => {
  show({ draft: makeDraft({}, { topic: late, wish: { value: "Refund", source: "ai" } }) });
  await userEvent.type(input("Call back on"), "{Enter}");
  await userEvent.type(input("Customer wants"), "{Enter}");
  expect(requests.filter((request) => request.includes("approve"))).toEqual([]);
});

test("changing the kind of form keeps the text you are still typing in a shared field", async () => {
  show({ draft: makeDraft() });
  await userEvent.selectOptions(input("Kind of form"), "return");
  expect(requests).toEqual([`POST ${FORM} {"kind":"return"}`]);
  fireEvent.change(input("Call back on"), { target: { value: "2026-06-20" } });
  const other = makeDraft();
  update({ draft: { ...other, kind: "return", fields: other.fields.slice(1) } });
  expect(input("Call back on").value).toBe("2026-06-20");
});

test("another customer never keeps the product you picked for the first one", async () => {
  show({ draft: makeDraft() });
  await userEvent.selectOptions(input("Product"), "HA1 Kettle");
  await userEvent.type(input(/^Customer wants/), "Refund");
  update({ draft: makeDraft(), customer: { ...asha, id: 8, name: "Bela Shah" } });
  expect(input("Product").value).toBe("");
  expect(input("Customer wants").value).toBe("Refund");
});

test("after hanging up, the form must be finished before the next call", async () => {
  const ended = { status: "ended", ended_at: "2026-06-12T10:04:12Z" } as const;
  const draft = makeDraft({}, { product: { options: [] } });
  show({ ...ended, customer: null, caller: "shared", draft });
  // It may only now become clear who that was.
  expect(screen.getByRole("heading", { name: "Who is calling?" })).toBeDefined();
  expect(page()).toContain("Pick the customer first");
  const caller = await screen.findByRole<HTMLButtonElement>("button", { name: /^Hidden number/ });
  expect(caller.disabled).toBe(true);
  expect(page()).toContain("Approve or discard the form first");

  await click("Discard");
  expect(requests).toEqual([`POST ${FORM}/discard`]);
  update({ ...ended, draft: makeDraft({ status: "discarded" }) });
  expect(page()).toContain("Nothing was saved");
  expect(caller.disabled).toBe(false);
});

test("shows the number of the saved request", () => {
  show({ draft: makeDraft({ status: "approved", reference: "RQ3001" }) });
  expect(page()).toContain("Complaint saved as RQ3001.");
  expect(screen.getByRole("button", { name: "Return" })).toBeDefined(); // for a second form
});

test.each([null, makeDraft()])("says so when the AI isn't helping", (draft) => {
  show({ draft, ai_problem: "The AI is off" });
  expect(page()).toContain("The AI is off");
  expect(page()).not.toContain("Opens by itself");
});
