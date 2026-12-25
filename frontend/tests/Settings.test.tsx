// The settings page: what an admin changes, and what is sent when they save it.

import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Profile } from "../src/api/backend.ts";
import { lasting, nameFor, withLabels, withNames } from "../src/settings/change.ts";
import { company, FakeSocket, makeCall, openApp, replies, requests, resetBackend } from "./fakes.ts";

beforeEach(resetBackend);
afterEach(cleanup);

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label, { exact: false }), { target: { value } });

/** What was sent with the last click on Save. */
function sent(): { version: number; profile: Profile } {
  const [, body = ""] = requests.at(-1)?.split("/api/company ") ?? [];
  return JSON.parse(body) as { version: number; profile: Profile };
}

async function save() {
  // The backend answers with what it has saved.
  replies.set("POST /api/company", () =>
    Response.json({ ...company, own: true, version: 4, profile: sent().profile }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await screen.findByText("Saved. The next call uses it.");
}

test("a new field gets a lasting name when it is saved", async () => {
  await openApp("/settings");
  fireEvent.click(await screen.findByRole("button", { name: "Technician visit" }));
  fireEvent.click(screen.getByRole("button", { name: "Add a field" }));
  const field = within(screen.getByRole("button", { name: /New field/ }).closest("li") as HTMLElement);
  fireEvent.change(field.getByLabelText("Name"), { target: { value: "Which floor" } });
  fireEvent.change(field.getByLabelText(/What belongs here/), { target: { value: "The floor" } });
  fireEvent.change(field.getByLabelText("Kind of answer"), { target: { value: "choice" } });
  fireEvent.click(field.getByRole("button", { name: "Add an answer" }));
  fireEvent.change(field.getByLabelText("Answer 1"), { target: { value: "Ground floor" } });
  type("Title of the request", "Visit, {which floor}");
  expect(screen.getByLabelText<HTMLInputElement>(/Title of the request/).value).toBe("Visit, {Which floor}");
  expect(screen.getByText("Not saved yet.")).toBeTruthy();
  await save();

  const visit = sent().profile.forms[1];
  expect(sent().version).toBe(3);
  expect(visit?.subject).toBe("Visit, {which_floor}");
  expect(visit?.fields[1]).toMatchObject({
    name: "which_floor",
    label: "Which floor",
    type: "choice",
    options: [{ value: "ground_floor", label: "Ground floor" }],
  });
});

test("a field from the help desk keeps its answers", async () => {
  replies.set("/api/company/ticket-fields", () =>
    Response.json([{ name: "city_office", label: "City office", type: "choice", options: { p: "Pune" } }]),
  );
  await openApp("/settings");
  const list = await screen.findByLabelText("Add a field from HubSpot");
  fireEvent.change(list, { target: { value: "city_office" } });
  expect(screen.getByLabelText<HTMLInputElement>("Answer 1").disabled).toBe(true);
  type("What belongs here", "The office");
  await save();
  expect(sent().profile.forms[0]?.fields[1]).toMatchObject({
    name: "city_office",
    ticket_field: "city_office",
    options: [{ value: "p", label: "Pune" }],
  });
});

test("the backend explains what is wrong, and nothing is lost", async () => {
  replies.set("POST /api/company", () =>
    Response.json({ detail: "Two forms are called “x”." }, { status: 422 }),
  );
  await openApp("/settings");
  type("When is it needed?", "Always");
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Two forms");
  expect(screen.getByLabelText<HTMLTextAreaElement>(/When is it needed/).value).toBe("Always");
  fireEvent.click(screen.getByRole("button", { name: "Undo my changes" }));
  expect(screen.getByLabelText<HTMLTextAreaElement>(/When is it needed/).value).toBe("Sometimes");
});

test("outcomes and notes for the AI", async () => {
  await openApp("/settings");
  fireEvent.click(await screen.findByLabelText("Outcomes"));
  fireEvent.click(screen.getByRole("button", { name: "Add an outcome" }));
  fireEvent.change(screen.getByDisplayValue("New outcome"), { target: { value: "Wrong number" } });
  fireEvent.click(screen.getByLabelText("The AI"));
  fireEvent.click(screen.getByRole("button", { name: "Add a note" }));
  fireEvent.change(screen.getByLabelText("Note 1"), { target: { value: "Never guess a day." } });
  await save();
  expect(sent().profile.outcomes[2]).toMatchObject({ value: "wrong_number", label: "Wrong number" });
  expect(sent().profile.ai_notes).toEqual(["Never guess a day."]);
});

test("the next call uses the new forms", async () => {
  await openApp("/call");
  FakeSocket.latest.send(makeCall({ status: "active", answered_at: "2026-06-12T10:00:05Z" }));
  expect(await screen.findByRole("button", { name: "Return" })).toBeTruthy();
  const changed = structuredClone(company);
  changed.profile.forms[0] = { ...changed.profile.forms[0]!, label: "Exchange" };
  replies.set("/api/company", () => Response.json({ ...changed, version: 4 }));
  FakeSocket.latest.send(makeCall({ id: "call-2", status: "active", answered_at: "2026-06-12T10:09:05Z" }));
  expect(await screen.findByRole("button", { name: "Exchange" })).toBeTruthy();
});

test("a support person doesn't see the page", async () => {
  replies.set("/api/company", () => Response.json({ ...company, may_change: false }));
  await openApp("/settings");
  expect(await screen.findByText("There is nothing here")).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
});

test("going back to the standard asks first", async () => {
  replies.set("/api/company", () => Response.json({ ...company, own: true }));
  replies.set("POST /api/company/reset", () => Response.json({ ...company, version: 4 }));
  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  await openApp("/settings");
  const button = await screen.findByRole("button", { name: "Back to the standard" });
  fireEvent.click(button);
  expect(requests).toEqual([]);
  ask.mockReturnValue(true);
  fireEvent.click(button);
  await screen.findByText("Saved. The next call uses it.");
  expect(requests).toEqual(['POST /api/company/reset {"version":3}']);
});

test("names for new things", () => {
  expect(nameFor("Preferred language", [])).toBe("preferred_language");
  expect(nameFor("  2nd Phone! ", ["nd_phone"])).toBe("nd_phone_2");
  expect(nameFor("शहर", [])).toBe("field");
  const form = company.profile.forms[0]!;
  expect(withNames("{Notes} and {what}", form.fields)).toBe("{notes} and {what}");
  expect(withLabels({ ...form, subject: "{notes} and {what}" })).toBe("{Notes} and {what}");
  // What already has a lasting name keeps it, whatever its label says now.
  const renamed = { ...company.profile, forms: [{ ...form, label: "Something else" }] };
  expect(lasting(renamed).forms[0]?.kind).toBe("return");
});
