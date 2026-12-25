// The simulated phone's sound: ringing, voices, and silence at the right moment.

import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Call } from "../src/api/backend.ts";
import { CallHeader } from "../src/call/CallHeader.tsx";
import { SimulatedPhone } from "../src/sandbox/SimulatedPhone.tsx";
import { usePhoneLine } from "../src/sandbox/usePhoneLine.ts";
import { FakeAudio, FakeSocket, makeCall, requests, resetBackend } from "./fakes.ts";

beforeEach(resetBackend);

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

// jsdom has no microphone. What is tested here is when it goes on and off.
const microphone = vi.hoisted(() => ({
  askForMicrophone: vi.fn(),
  release: vi.fn(),
  listen: vi.fn(),
}));
vi.mock("../src/sandbox/microphone.ts", () => microphone);

const line = () => FakeSocket.newest("/api/sandbox/line");
const voices = () => FakeAudio.heard.filter((sound) => sound.startsWith("voice"));
const tones = () => FakeAudio.heard.filter((sound) => sound.startsWith("tone"));
const oneSecond = () => new Int16Array(8000).buffer;

/** The parts of the app that make or show sound. */
function Phone({ call }: { call: Call }) {
  const phoneLine = usePhoneLine(call, true);
  return (
    <>
      <CallHeader call={call} line={phoneLine} onNext={null} />
      <SimulatedPhone call={call} onRinging={() => {}} />
    </>
  );
}

function show(status: Call["status"]) {
  const page = render(<Phone call={makeCall({ status })} />);
  return (next: Call["status"]) => page.rerender(<Phone call={makeCall({ status: next })} />);
}

test("voices are played one after the other", () => {
  show("active");
  line().sendRaw(oneSecond());
  line().sendRaw(oneSecond());
  expect(voices()).toEqual(["voice at 10 for 1", "voice at 11 for 1"]);
});

test("it rings until someone answers", () => {
  vi.useFakeTimers();
  const change = show("ringing");
  const once = tones().length;
  expect(once).toBeGreaterThan(0);
  act(() => void vi.advanceTimersByTime(3000));
  expect(tones()).toHaveLength(2 * once);
  change("active");
  act(() => void vi.advanceTimersByTime(9000));
  expect(tones()).toHaveLength(2 * once);
});

test("hanging up stops the voices, then beeps", () => {
  const change = show("active");
  line().sendRaw(oneSecond());
  FakeAudio.heard = [];
  change("ended");
  expect(FakeAudio.heard[0]).toBe("voice stops");
  expect(tones().length).toBeGreaterThan(0);
});

test("the backend can stop a voice", () => {
  show("active");
  line().sendRaw(oneSecond());
  line().sendRaw("hush");
  expect(voices().at(-1)).toBe("voice stops");
});

test("before the first click it asks for one, and doesn't save up old sound", async () => {
  FakeAudio.allowed = false;
  show("active");
  line().sendRaw(oneSecond());
  expect(voices()).toEqual([]);
  await userEvent.click(screen.getByText(/Click anywhere/));
  expect(screen.queryByText(/Click anywhere/)).toBeNull();
  line().sendRaw(oneSecond());
  expect(voices()).toEqual(["voice at 10 for 1"]);
});

test("the microphone is on exactly while the backend wants to hear you", async () => {
  const off = vi.fn();
  microphone.listen.mockResolvedValue(off);
  show("active");
  expect(microphone.listen).not.toHaveBeenCalled();
  line().sendRaw("listen");
  await screen.findByText(/microphone is on/);
  line().sendRaw("stop listening");
  expect(off).toHaveBeenCalledOnce();
  expect(screen.queryByText(/microphone is on/)).toBeNull();
});

test("hanging up before the microphone is ready still switches it off", async () => {
  let ready: (off: () => void) => void = () => {};
  microphone.listen.mockReturnValue(new Promise((resolve) => (ready = resolve)));
  show("active");
  line().sendRaw("listen");
  line().sendRaw("stop listening");
  const off = vi.fn();
  await act(async () => ready(off));
  expect(off).toHaveBeenCalledOnce();
  expect(screen.queryByText(/microphone is on/)).toBeNull();
});

test("a problem on the line is shown until the call ends", () => {
  const change = show("active");
  line().sendRaw("The customer's line was cut");
  expect(screen.getByRole("alert").textContent).toBe("The customer's line was cut");
  change("ended");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("nobody calls when you want to talk but have no microphone", async () => {
  show("ended");
  await userEvent.click(await screen.findByRole("button", { name: /Asha/ }));
  expect(requests).toEqual(['POST /api/sandbox/calls {"phone":"+919000000001","live":false}']);
  requests.length = 0;

  await userEvent.click(screen.getByLabelText(/You, with your microphone/));
  microphone.askForMicrophone.mockRejectedValueOnce(new Error("Can't use the microphone"));
  await userEvent.click(screen.getByRole("button", { name: /Asha/ }));
  expect(screen.getByRole("alert").textContent).toContain("Can't use the microphone");
  expect(requests).toEqual([]);

  await userEvent.click(screen.getByRole("button", { name: /Asha/ }));
  expect(requests).toEqual(['POST /api/sandbox/calls {"phone":"+919000000001","live":true}']);
});
