// The page where an admin connects the company's own store and help desk.

import { cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Choice, ConnectionsPage, Offer } from "../src/api/backend.ts";
import { company, openApp, questions, replies, requests, resetBackend, tess } from "./fakes.ts";

const shopify: Offer = {
  key: "shopify",
  name: "Shopify",
  about: "An online shop.",
  address: "https://shop.test",
  steps: ["Create an app."],
  allow: "read_orders",
  inputs: [{ name: "store", label: "Store address", hint: "", secret: false, options: {} }],
  why_not: null,
};
const hubspot: Offer = { ...shopify, key: "hubspot", name: "HubSpot", about: "Forms become tickets." };
const zoho: Offer = {
  ...hubspot,
  key: "zoho",
  name: "Zoho Desk",
  address: "https://desk.test",
  steps: ["Sign up.", "Make a code."],
  allow: "Desk.tickets.READ,Desk.tickets.CREATE",
  inputs: [
    { name: "place", label: "Where", hint: "", secret: false, options: { in: "India", eu: "Europe" } },
    { name: "code", label: "Code", hint: "Works only once", secret: true, options: {} },
  ],
};

const connected: Choice["now"] = {
  service: "hubspot",
  name: "HubSpot",
  account: "Account 12",
  since: "2026-06-11T10:00:00Z",
  by: "Tess Ter",
};

function makePage(now: Choice["now"], changes: Partial<ConnectionsPage> = {}): ConnectionsPage {
  return {
    can_save: true,
    choices: [
      { kind: "store", now: null, falls_back_to: null, offers: [shopify] },
      { kind: "help_desk", now, falls_back_to: null, offers: [hubspot, zoho] },
    ],
    ...changes,
  };
}

async function open(page: ConnectionsPage) {
  replies.set("/api/connections", () => Response.json(page));
  await openApp("/connections");
  return within(await screen.findByRole("region", { name: "Requests and tickets" }));
}

beforeEach(resetBackend);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("an admin follows the steps and connects a service", async () => {
  const user = userEvent.setup();
  const desk = await open(makePage(null));
  expect(desk.getByText("Our own, with made-up data")).toBeTruthy();
  expect(desk.queryByRole("button", { name: /Check|Disconnect/ })).toBeNull();

  await user.click(desk.getByRole("button", { name: "Connect Zoho Desk" }));
  const window = within(screen.getByRole("dialog"));
  const link = window.getByRole("link", { name: "Open Zoho Desk" });
  expect([link.getAttribute("href"), link.getAttribute("rel")]).toEqual(["https://desk.test", "noreferrer"]);
  expect(document.activeElement).toBe(link); // the steps come before the fields
  expect(window.getAllByRole("listitem").map((step) => step.textContent)).toEqual(zoho.steps);
  await user.click(window.getByRole("button", { name: "Copy the permissions" }));
  await window.findByText("Copied.");
  expect(await navigator.clipboard.readText()).toBe(zoho.allow);

  const code = window.getByLabelText<HTMLInputElement>("Code");
  expect([code.type, code.autocomplete]).toEqual(["password", "new-password"]);
  await user.selectOptions(window.getByLabelText("Where"), "Europe");
  await user.type(code, "1000.abc");
  const detail = "Zoho doesn't accept this code.";
  replies.set("POST /api/connections/zoho", () => Response.json({ detail }, { status: 422 }));
  await user.click(window.getByRole("button", { name: "Connect" }));
  expect((await window.findByRole("alert")).textContent).toBe(detail);
  expect(code.value).toBe("1000.abc"); // to correct it

  const now = { ...connected, service: "zoho", name: "Zoho Desk", account: "Test Shop" };
  replies.set("POST /api/connections/zoho", () => Response.json(makePage(now)));
  replies.set("/api/company", () => Response.json({ ...company, help_desk: "Zoho Desk" }));
  const asked = questions.filter((question) => question === "/api/company").length;
  await user.click(window.getByRole("button", { name: "Connect" }));
  await desk.findByText("Test Shop · Connected on 11 Jun 2026 by Tess Ter");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(requests.at(-1)).toBe(
    'POST /api/connections/zoho {"values":{"place":"eu","code":"1000.abc"}}',
  );
  // The rest of the app also has to know the new help desk. The key is nowhere any more.
  await waitFor(() =>
    expect(questions.filter((question) => question === "/api/company").length).toBe(asked + 1),
  );
  expect(document.body.innerHTML + JSON.stringify({ ...localStorage })).not.toContain("1000.abc");
});

test("says what to do when the browser refuses to copy", async () => {
  const user = userEvent.setup();
  const desk = await open(makePage(null));
  await user.click(desk.getByRole("button", { name: "Connect HubSpot" }));
  vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("not allowed"));
  await user.click(screen.getByRole("button", { name: "Copy the permissions" }));
  await screen.findByText(/Click the text, then press Ctrl\+C/);
});

test("checks a connection, and disconnects only after a question", async () => {
  const desk = await open(makePage(connected));
  desk.getByRole("button", { name: "Enter new keys for HubSpot" });
  desk.getByRole("button", { name: "Use Zoho Desk instead" });

  const check = () => userEvent.click(desk.getByRole("button", { name: "Check HubSpot" }));
  const answer = (works: boolean, message: string) =>
    replies.set("/api/connections/help_desk/check", () => Response.json({ works, message }));
  answer(true, "It works: Account 12.");
  await check();
  expect((await desk.findByText("It works: Account 12.")).tagName).toBe("OUTPUT");
  answer(false, "HubSpot refuses our key.");
  await check();
  expect((await desk.findByRole("alert")).textContent).toBe("HubSpot refuses our key.");

  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  const disconnect = () => userEvent.click(desk.getByRole("button", { name: "Disconnect HubSpot" }));
  await disconnect();
  expect(ask).toHaveBeenCalledWith(expect.stringContaining("own tables are used, with made-up data"));
  expect(requests.some((request) => request.endsWith("/disconnect"))).toBe(false);

  ask.mockReturnValue(true);
  const detail = "Ravi is on the phone. Do this when the call is over.";
  replies.set("/api/connections/help_desk/disconnect", () => Response.json({ detail }, { status: 409 }));
  await disconnect();
  await desk.findByText(detail);
  replies.set("/api/connections/help_desk/disconnect", () => Response.json(makePage(null)));
  await disconnect();
  await desk.findByText("Our own, with made-up data");
  expect(desk.queryByRole("alert")).toBeNull();
});

test("what comes from the settings file can't be disconnected here", async () => {
  const fromFile = { ...connected, account: null, since: null, by: null };
  const desk = await open(makePage(fromFile));
  desk.getByText("Set up in backend/.env");
  desk.getByRole("button", { name: "Check HubSpot" });
  desk.getByRole("button", { name: "Connect Zoho Desk" });
  expect(desk.queryByRole("button", { name: /Disconnect/ })).toBeNull();
});

test("after disconnecting, the settings file counts again", async () => {
  const page = makePage(connected);
  page.choices[1]!.falls_back_to = "HubSpot";
  const desk = await open(page);
  const ask = vi.fn(() => false);
  vi.stubGlobal("confirm", ask);
  await userEvent.click(desk.getByRole("button", { name: "Disconnect HubSpot" }));
  expect(ask).toHaveBeenCalledWith(expect.stringContaining("Then HubSpot is used, as set up in backend/.env."));
});

test("without a secret key, it says how to make one", async () => {
  const desk = await open(makePage(null, { can_save: false }));
  screen.getByText("uv run --directory backend python -m call_copilot secret-key");
  expect(desk.queryAllByRole("button")).toEqual([]);
});

test("a service that doesn't suit the company can't be chosen", async () => {
  const page = makePage(null);
  page.choices[0]!.offers = [{ ...shopify, why_not: "Only for companies that sell things." }];
  await open(page);
  const store = within(screen.getByRole("region", { name: "Customers and orders" }));
  store.getByText("Only for companies that sell things.");
  expect(store.queryAllByRole("button")).toEqual([]);
});

test.each(["support", "visitor"])("a %s has no such page", async (role) => {
  replies.set("/api/session", () => Response.json({ ...tess, role }));
  await openApp("/connections");
  await screen.findByRole("heading", { name: "There is nothing here" });
  expect(screen.queryByRole("link", { name: "Connections" })).toBeNull();
});

const ticket = {
  number: "101",
  title: "Repair visit",
  customer: "Asha Nair",
  state: "open",
  status: "Open",
  since: "11 Jun 2026",
  due: "13 Jun 2026",
  notes: "Problem: No water comes out",
  price_paise: null,
};

test("an admin sees the newest records, and which system doesn't answer", async () => {
  replies.set("/api/connections/previews", () =>
    Response.json([
      { service: "shopify", name: "Shopify", kind: "store", is_example: false, works: false, records: [] },
      { service: "hubspot", name: "HubSpot", kind: "help_desk", is_example: false, works: true, records: [ticket] },
    ]),
  );
  await open(makePage(connected));
  const text = (await screen.findByRole("region", { name: "What arrives there" })).textContent;
  expect(text).toContain("ShopifyDoesn't answer");
  expect(text).not.toContain("No orders yet");
  expect(text).toContain("We can't look inside right now.");
  expect(text).toContain("HubSpotWorks");
  expect(text).toContain("OpenRepair visitTicket 101");
  await userEvent.click(screen.getByRole("button", { name: /Repair visit/ }));
  const opened = within(screen.getByRole("dialog", { name: "Ticket 101 in HubSpot", hidden: true }));
  opened.getByText("Problem: No water comes out");
  opened.getByText("Asha Nair", { selector: "dd" });
  opened.getByText(/a real one from your account/);
});

test("a visitor sees examples on the home page, and nothing says that they are real", async () => {
  replies.set("/api/session", () => Response.json({ ...tess, role: "visitor" }));
  replies.set("/api/connections/previews", () =>
    Response.json([
      { service: "hubspot", name: "HubSpot", kind: "help_desk", is_example: true, works: true, records: [ticket] },
      { service: "zoho", name: "Zoho Desk", kind: "help_desk", is_example: true, works: null, records: [] },
    ]),
  );
  await openApp("/");
  const section = await screen.findByRole("region", { name: "In the systems a company already has" });
  expect(section.textContent).toContain("HubSpotWorks");
  expect(section.textContent).toContain("Zoho DeskNo account connected");
  expect(section.textContent).toContain("Approve a form in a call");
  await userEvent.click(screen.getByRole("button", { name: /Repair visit/ }));
  screen.getByText(/An example with made-up data/);
  // First what the systems say, then the work of the day.
  const todos = screen.getByRole("heading", { name: "What we owe our customers" });
  expect(section.compareDocumentPosition(todos)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
});

test("a support person's home page doesn't ask for them, because only an admin may see them", async () => {
  replies.set("/api/session", () => Response.json({ ...tess, role: "support" }));
  await openApp("/");
  await screen.findByRole("heading", { level: 1 });
  expect(questions.join()).not.toContain("/api/connections/previews");
});
