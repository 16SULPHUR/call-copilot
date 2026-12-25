// Who gets in: signing in, the demo, a first password, and the team.

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../src/App.tsx";
import { navigate } from "../src/router.ts";
import { FakeSocket, makeCall, openApp, replies, requests, resetBackend, setInfo, tess } from "./fakes.ts";

beforeEach(resetBackend);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const page = () => document.body.textContent;
const click = async (name: string | RegExp) =>
  userEvent.click(await screen.findByRole("button", { name }));
const type = (label: string, text: string) => userEvent.type(screen.getByLabelText(label), text);
const heading = (name: string | RegExp) => screen.findByRole("heading", { name });

/** Opens the app as somebody who isn't signed in. */
function arrive(path: string) {
  replies.set("/api/session", () => Response.json(null));
  navigate(path);
  render(<App />);
}

test("a stranger sees what this is about, and can try it", async () => {
  arrive("/");
  await heading(/The AI does the typing/);
  replies.set("/api/session/demo", () => Response.json({ ...tess, role: "visitor", email: null }));
  await userEvent.click((await screen.findAllByRole("button", { name: "Try the demo" }))[0]!);
  await screen.findByText("Demo with made-up data");
  expect(requests).toEqual(['POST /api/session/demo {"company":"appliances"}']);
  expect(screen.queryByRole("link", { name: "Team" })).toBeNull();
  await heading("You are the support person"); // the tour starts by itself
});

test("explains when the demo is full", async () => {
  arrive("/");
  const detail = "Too many people are trying the demo right now.";
  replies.set("/api/session/demo", () => Response.json({ detail }, { status: 429 }));
  await userEvent.click((await screen.findAllByRole("button", { name: "Try the demo" }))[0]!);
  expect((await screen.findAllByText(detail)).length).toBeGreaterThan(0);
});

test("after signing in, you are on the page you wanted", async () => {
  arrive("/customers");
  await heading("Sign in");
  await type("Email", "tess@example.com");
  await type("Password", "wrong words here");
  replies.set("/api/session", () => Response.json({ detail: "Email or password is wrong." }, { status: 422 }));
  await click("Sign in");
  expect((await screen.findByRole("alert")).textContent).toBe("Email or password is wrong.");

  replies.set("/api/session", () => Response.json(tess));
  await click("Sign in");
  await heading("Customers");
  expect(requests.at(-1)).toBe(
    'POST /api/session {"email":"tess@example.com","password":"wrong words here"}',
  );
});

test("the very first time, it says how to make an account", async () => {
  setInfo({ needs_admin: true, demo: false });
  arrive("/sign-in");
  await screen.findByText("Nobody has an account yet.");
  expect(page()).toContain("add-admin");
  expect(screen.queryByRole("button", { name: "Try the demo" })).toBeNull();
});

test("a new colleague first chooses a password", async () => {
  replies.set("/api/session", () => Response.json({ ...tess, must_change_password: true }));
  navigate("/");
  render(<App />);
  await heading("Welcome, Tess Ter");
  expect(FakeSocket.all).toEqual([]); // no calls until then
  await type("Temporary password", "from the admin");
  await type("New password", "three random words");
  replies.set("/api/session/password", () => Response.json(tess));
  await click("Save password");
  await screen.findByText("Refund for kettle"); // the home page
  expect(requests).toEqual([
    'POST /api/session/password {"current":"from the admin","new":"three random words"}',
  ]);
});

test.each([
  ["the live connection", () => FakeSocket.latest.drop(4401)],
  [
    "a click",
    async () => {
      const detail = "Please sign in.";
      replies.set("/api/calls/call-1/answer", () => Response.json({ detail }, { status: 401 }));
      await click("Answer");
    },
  ],
])("signed out elsewhere: %s finds out, and asks to sign in again", async (_, notice) => {
  await openApp("/call");
  FakeSocket.latest.send(makeCall());
  const connected = FakeSocket.all.length;
  await notice();
  await heading("Sign in");
  expect(location.pathname).toBe("/call"); // to come back to
  expect(page()).not.toContain("Asha Nair");
  await new Promise((resolve) => setTimeout(resolve, 600)); // longer than the first wait
  expect(FakeSocket.all).toHaveLength(connected); // it doesn't keep knocking
});

test("signing out", async () => {
  await openApp("/customers");
  await click("Sign out");
  await heading(/The AI does the typing/);
  expect(requests).toEqual(["POST /api/session/end"]);
});

const ravi = {
  id: 7,
  name: "Ravi",
  email: "ravi@example.com",
  role: "support",
  active: true,
  must_change_password: true,
  created_at: "2026-06-12T10:00:00Z",
  calls: 1,
};

test("an admin adds a colleague, and sees the password once", async () => {
  replies.set("/api/team", () => Response.json([{ ...ravi, ...tess, calls: 3 }]));
  await openApp("/team");
  await click("Add a colleague");
  await type("Name", "Ravi");
  await type("Email", "ravi@example.com");
  replies.set("POST /api/team", () => Response.json({ person_id: 7, password: "lamp-river-tiger" }));
  await click("Add");
  await screen.findByText("lamp-river-tiger");
  expect(requests).toEqual(['POST /api/team {"name":"Ravi","email":"ravi@example.com","role":"support"}']);
  await click("I have passed it on");
  expect(page()).not.toContain("lamp-river-tiger");
});

test("an admin changes and switches off others, but not themselves", async () => {
  replies.set("/api/team", () => Response.json([{ ...ravi, ...tess }, ravi]));
  await openApp("/team");
  await screen.findByText("Tess Ter (you)");
  const [mine, theirs] = within(screen.getAllByRole("list").at(-1)!).getAllByRole("listitem");
  expect(within(mine!).queryAllByRole("button")).toEqual([]);
  expect(theirs!.textContent).toContain("1 call · Not signed in yet");
  await userEvent.selectOptions(screen.getByLabelText("Role of Ravi"), "admin");
  await waitFor(() => expect(screen.getByLabelText<HTMLSelectElement>("Role of Ravi").disabled).toBe(false));
  await click("Switch off");
  expect(requests).toEqual([
    'POST /api/team/7 {"role":"admin","active":true}',
    'POST /api/team/7 {"role":"support","active":false}',
  ]);
});

test("a support person has no team page", async () => {
  replies.set("/api/session", () => Response.json({ ...tess, role: "support" }));
  await openApp("/team");
  await heading("There is nothing here");
  expect(screen.queryByRole("link", { name: "Team" })).toBeNull();
});

test("with several sample companies, a stranger chooses one", async () => {
  setInfo({
    samples: [
      { key: "appliances", name: "Test Shop", about: "a shop" },
      { key: "internet", name: "Test Net", about: "an internet provider" },
    ],
  });
  replies.set("POST /api/session/demo", () => Response.json({ ...tess, role: "visitor" }));
  arrive("/");
  await userEvent.click((await screen.findAllByRole("button", { name: /Test Net/ }))[0]!);
  await screen.findByText("Demo with made-up data");
  expect(requests).toEqual(['POST /api/session/demo {"company":"internet"}']);
});
