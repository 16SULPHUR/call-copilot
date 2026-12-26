// The first page, for somebody who isn't signed in.

import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../src/App.tsx";
import { navigate } from "../src/router.ts";
import { replies, resetBackend } from "./fakes.ts";

beforeEach(() => {
  resetBackend();
  replies.set("/api/session", () => Response.json({ detail: "Sign in" }, { status: 401 }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function openPage() {
  navigate("/");
  render(<App />);
  await screen.findByRole("heading", { level: 1 });
}

const current = () => document.querySelector("[aria-current=step]")?.textContent;
const caption = () => document.querySelector(".flow figcaption .shown")?.textContent;

test("a click on a step of the flow shows what happens there", async () => {
  await openPage();
  await userEvent.click(screen.getByRole("button", { name: "The AI writes" }));
  expect(current()).toBe("The AI writes");
  expect(caption()).toContain("Late delivery");
  // Another story, but still the same step, because nothing is playing.
  await userEvent.click(screen.getByRole("button", { name: "The internet is down" }));
  expect(caption()).toContain("Nothing works");
  await userEvent.click(screen.getByRole("button", { name: "It arrives" }));
  expect(document.querySelector(".flow-systems .on")?.textContent).toContain("Zoho Desk");
});

test("the flow only plays while somebody can see it", async () => {
  let tell: (seen: boolean) => void = () => {};
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(private readonly told: (entries: object[]) => void) {}
      observe(place: Element) {
        if (place.className === "flow") tell = (isIntersecting) => this.told([{ isIntersecting }]);
      }
      disconnect() {}
    },
  );
  await openPage();
  vi.useFakeTimers();
  try {
    act(() => vi.advanceTimersByTime(10_000));
    expect(current()).toBe("It rings");
    act(() => tell(true));
    act(() => vi.advanceTimersByTime(3300));
    expect(current()).toBe("You talk");
    act(() => tell(false));
    act(() => vi.advanceTimersByTime(10_000));
    expect(current()).toBe("You talk");
  } finally {
    vi.useRealTimers();
  }
});

test("less motion: everything is there from the start, and nothing plays", async () => {
  await openPage(); // the stand-in for the browser asks for less motion
  expect(current()).toBe("It arrives");
  screen.getByRole("button", { name: "Play the flow" });
});

test("a ticket in the pictures of the systems opens, and says that it is made up", async () => {
  await openPage();
  const systems = within(screen.getByRole("region", { name: "It lands where your team already works" }));
  await userEvent.click(systems.getByRole("button", { name: /Moving house/ }));
  screen.getByRole("dialog", { name: "Ticket 203 in Zoho Desk", hidden: true });
  screen.getByText(/An example with made-up data/);
});
