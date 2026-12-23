// The conversation panel: who said what, and staying at the newest line without being annoying.

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Transcript } from "../src/call/Transcript.tsx";
import { makeCall, makeLines } from "./fakes.ts";

const talking = (...texts: string[]) =>
  makeCall({ status: "active", answered_at: "2026-06-12T10:00:05Z", transcript: makeLines(...texts) });

// The pretend browser doesn't lay out pages, so every size is 0. Here each line is 100 pixels high,
// and the panel shows 200 pixels at a time.
beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(200);
  vi.spyOn(HTMLElement.prototype, "scrollHeight", "get").mockImplementation(function (
    this: HTMLElement,
  ) {
    return this.querySelectorAll("li").length * 100;
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("shows who said what, and when", () => {
  render(<Transcript call={talking("Order nahi aaya", "Hum check kar lete hain")} />);
  expect(screen.getAllByRole("listitem").map((line) => line.textContent)).toEqual([
    "Customer · 0:05Order nahi aaya",
    "You · 0:10Hum check kar lete hain",
  ]);
});

test("explains an empty conversation", () => {
  const { rerender } = render(<Transcript call={makeCall()} />);
  expect(screen.getByText("The conversation appears here when you answer.")).toBeDefined();
  rerender(<Transcript call={talking()} />);
  expect(screen.getByText("Listening…")).toBeDefined();
  rerender(<Transcript call={makeCall({ status: "ended" })} />);
  expect(screen.getByText("Nothing was said.")).toBeDefined();
});

test("follows the newest line, unless the person scrolled up to read", () => {
  const { rerender } = render(<Transcript call={talking("1", "2", "3")} />);
  const list = screen.getByRole("list");
  expect(list.scrollTop).toBe(300);

  list.scrollTop = 0;
  fireEvent.scroll(list);
  rerender(<Transcript call={talking("1", "2", "3", "4")} />);
  expect(list.scrollTop).toBe(0); // left where the person put it

  list.scrollTop = 180; // almost at the end again: 400 in total, 200 visible, 20 left
  fireEvent.scroll(list);
  rerender(<Transcript call={talking("1", "2", "3", "4", "5")} />);
  expect(list.scrollTop).toBe(500);
});
