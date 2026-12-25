// The company's rules during a call, and the buttons that change something in its system.

import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";
import type { Call, Profile } from "../src/api/backend.ts";
import { company, FakeSocket, makeCall, makeLines, openApp, replies, requests, resetBackend } from "./fakes.ts";

beforeEach(resetBackend);
afterEach(cleanup);

const quote = "wapas karna hai";
const returns = {
  name: "returns",
  quote,
  line: 1,
  checks: [{ title: "Kettle", number: "HA1", holds: true, because: "Delivered 3 Jun 2026" }],
};
const cancel = {
  name: "cancel",
  label: "Cancel order",
  order_number: "HA1",
  warning: "Order HA1 (Kettle) will be cancelled.",
};

async function openCall(changes: Partial<Call>) {
  await openApp();
  FakeSocket.latest.send(
    makeCall({
      status: "active",
      answered_at: "2026-06-12T10:00:05Z",
      transcript: makeLines("Mujhe kettle wapas karna hai.", "Ji."),
      ...changes,
    }),
  );
  return screen.findByText("Asha Nair", { selector: "h1" });
}

test("a rule appears when the customer asks about it, with the answer worked out", async () => {
  await openCall({ policies: [{ ...returns, quote: null, line: null }] });
  expect(screen.queryByText("What our rules say")).toBeNull();

  FakeSocket.latest.send(
    makeCall({
      status: "active",
      answered_at: "2026-06-12T10:00:05Z",
      transcript: makeLines("Mujhe kettle wapas karna hai.", "Ji."),
      policies: [returns],
    }),
  );
  const rules = within(screen.getByText("What our rules say").closest("section") as HTMLElement);
  const card = rules.getByText("Returns within 10 days").parentElement;
  expect(card?.textContent).toContain("Can go back");
  expect(card?.textContent).toContain("Kettle · HA1 · Delivered 3 Jun 2026");
  expect(card?.textContent).toContain("It can go back within 10 days.");

  // Pointing at it shows the words that brought it up.
  const words = screen.getByText(quote, { selector: "mark" });
  expect(words.className).toBe("");
  fireEvent.mouseEnter(card as HTMLElement);
  expect(screen.getByText(quote, { selector: "mark" }).className).toBe("strong");
});

test("every rule can be looked up by hand", async () => {
  await openCall({});
  const list = within(screen.getByText("Look up a rule").closest("details") as HTMLElement);
  const titles = () => list.getAllByRole("heading", { hidden: true }).map((title) => title.textContent);
  expect(titles()).toHaveLength(2);
  const search = list.getByLabelText("Search our rules");
  fireEvent.change(search, { target: { value: "money REFUND" } });
  expect(titles()).toEqual(["How long a refund takes"]);
  fireEvent.change(search, { target: { value: "elephant" } });
  expect(list.getByText("No rule mentions “elephant”.")).toBeTruthy();
});

test("nothing happens before the second click", async () => {
  await openCall({ actions: [cancel] });
  fireEvent.click(screen.getByRole("button", { name: "Cancel order" }));
  expect(screen.getByText(cancel.warning)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "No, leave it" }));
  expect(screen.queryByText(cancel.warning)).toBeNull();
  expect(requests).toEqual([]);

  replies.set("POST /api/calls/call-1/actions", () =>
    Response.json({ detail: "This order has already been sent." }, { status: 409 }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Cancel order" }));
  fireEvent.click(screen.getByRole("button", { name: "Yes, cancel order" }));
  expect((await screen.findByRole("alert")).textContent).toBe("This order has already been sent.");
  expect(requests).toEqual(['POST /api/calls/call-1/actions {"name":"cancel","order_number":"HA1"}']);
});

test("what was done stays with the order", async () => {
  const done = { label: "Cancel order", order_number: "HA1", result: "Order HA1 is cancelled.", done_at: "2026-06-12T10:01:00Z" };
  await openCall({ done: [done] });
  expect(screen.getByText("Order HA1 is cancelled.").closest("li")?.textContent).toContain("Kettle");
  expect(screen.queryByRole("button", { name: "Cancel order" })).toBeNull();
});

test("an admin changes ten days to fourteen, and adds a rule", async () => {
  await openApp("/settings");
  fireEvent.click(await screen.findByLabelText("Rules"));
  fireEvent.click(screen.getByRole("button", { name: "Add a condition" }));
  fireEvent.change(screen.getByLabelText("Condition 2: about what"), { target: { value: "delivered_on" } });
  fireEvent.change(screen.getByLabelText("Condition 2: what has to be true"), { target: { value: "last_days" } });
  fireEvent.change(screen.getByLabelText("Condition 2: days"), { target: { value: "14" } });
  fireEvent.click(screen.getByRole("button", { name: "Add a rule" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Gift cards" } });

  fireEvent.click(screen.getByLabelText("Actions"));
  fireEvent.click(screen.getByLabelText("Delivered")); // besides orders that were only placed
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(requests).toHaveLength(1));
  const { profile } = JSON.parse(requests[0]?.split("/api/company ")[1] ?? "") as { profile: Profile };
  expect(profile.policies[0]?.holds_if[1]).toEqual({ fact: "delivered_on", how: "last_days", values: [], days: 14 });
  expect(profile.policies[2]).toEqual({
    name: "gift_cards",
    title: "Gift cards",
    use_when: "",
    text: "",
    holds_if: [],
    yes: "Allowed",
    no: "Not allowed",
  });
  expect(profile.actions[0]?.allowed_if[0]?.values).toEqual(["placed", "delivered"]);
  expect(company.profile.actions[0]?.allowed_if[0]?.values).toEqual(["placed"]);
});
