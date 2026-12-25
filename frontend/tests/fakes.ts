// Stand-ins for the backend, so these tests need no server and can break the connection on purpose.

import { act, render, waitFor } from "@testing-library/react";
import { createElement } from "react";
import { vi } from "vitest";
import type { Call, Customer, Draft, DraftField, Line, Me, Overview, PastCall, Summary } from "../src/api/backend.ts";
import { App } from "../src/App.tsx";
import { navigate } from "../src/router.ts";

/** Replaces the browser's WebSocket. The test decides what the "backend" says, and when. */
export class FakeSocket extends EventTarget {
  static all: FakeSocket[] = [];

  /** The newest connection for the call itself. */
  static get latest(): FakeSocket {
    return FakeSocket.newest("/api/calls/live");
  }

  /** How many times the page has connected to the call so far. */
  static get tries(): number {
    return FakeSocket.all.filter(({ url }) => url.endsWith("/api/calls/live")).length;
  }

  static newest(path: string): FakeSocket {
    const socket = FakeSocket.all.findLast(({ url }) => url.endsWith(path));
    if (!socket) throw new Error("The page hasn't opened a connection");
    return socket;
  }

  constructor(readonly url: string) {
    super();
    FakeSocket.all.push(this);
  }

  // act() makes React finish redrawing before the test looks at the page.
  send(call: Call | null) {
    this.sendRaw(JSON.stringify(call));
  }

  sendRaw(data: string | ArrayBuffer) {
    act(() => {
      this.dispatchEvent(new MessageEvent("message", { data }));
    });
  }

  /** 1006 is what a browser reports when a connection just breaks. */
  drop(code = 1006) {
    act(() => {
      this.dispatchEvent(new CloseEvent("close", { code }));
    });
  }

  close() {}
}

/** Replaces the browser's sound. It writes down what would be heard. */
export class FakeAudio {
  static heard: string[] = [];
  static allowed = true;

  state = FakeAudio.allowed ? "running" : "suspended";
  currentTime = 10;
  destination = {};
  private report = () => {};

  // A real browser reports "running" shortly after the start. Here it happens at once.
  set onstatechange(report: () => void) {
    this.report = report;
    if (this.state === "running") report();
  }

  async resume() {
    this.state = "running";
    this.report();
  }
  async close() {}

  createBuffer(_: number, length: number, rate: number) {
    const samples = new Float32Array(length);
    return { duration: length / rate, getChannelData: () => samples };
  }
  createBufferSource() {
    return {
      buffer: { duration: 0 },
      connect() {},
      start(at: number) {
        FakeAudio.heard.push(`voice at ${at} for ${this.buffer.duration}`);
      },
      stop: () => FakeAudio.heard.push("voice stops"),
    };
  }
  createOscillator() {
    return {
      frequency: { value: 0 },
      connect: (next: unknown) => next,
      start: (at: number) => FakeAudio.heard.push(`tone at ${at}`),
      stop() {},
    };
  }
  createAnalyser() {
    return { fftSize: 8, connect() {}, getFloatTimeDomainData() {} };
  }
  createGain() {
    return { gain: { value: 0 }, connect() {} };
  }
}

/** Every change the page asked for, as "POST /path {body}". */
export const requests: string[] = [];

/** Every question the page asked, as "/path?search=...". */
export const questions: string[] = [];

export const tess: Me = {
  id: 1000,
  name: "Tess Ter",
  email: "tess@example.com",
  role: "admin",
  must_change_password: false,
};

/** Replies by address, or by "POST /address". A test can add or replace one. Anything else gets an empty success. */
export const replies = new Map<string, () => Response>();

export function resetBackend() {
  FakeSocket.all = [];
  FakeAudio.heard = [];
  FakeAudio.allowed = true;
  vi.stubGlobal("AudioContext", FakeAudio);
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.stubGlobal("fetch", fakeFetch);
  addWhatIsMissing();
  localStorage.clear();
  requests.length = 0;
  questions.length = 0;
  replies.clear();
  setInfo({});
  replies.set("/api/session", () => Response.json(tess));
  replies.set("/api/overview", () => Response.json(overview));
  replies.set("/api/sandbox/callers", () =>
    Response.json({
      can_talk: true,
      callers: [
        { name: "Asha", phone: "+919000000001", situation: "Her order is late" },
        { name: "Hidden number", phone: null, situation: "No number is sent" },
      ],
    }),
  );
}

export function setInfo(changes: object) {
  const info = { company_name: "Test Shop", sandbox: true, demo: true, needs_admin: false, ...changes };
  replies.set("/api/info", () => Response.json(info));
}

/** The pretend browser can't do everything that a real one can. */
function addWhatIsMissing() {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  Element.prototype.scrollIntoView = () => {};
  HTMLCanvasElement.prototype.getContext = () => null;
  // "Yes" to every question, so also to "do you want less motion?". Then nothing moves in the tests.
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  vi.stubGlobal("scrollTo", () => {});
}

/** Opens the app at this address, signed in, and waits for the live connection. */
export async function openApp(path = "/call") {
  navigate(path);
  const page = render(createElement(App));
  await waitFor(() => FakeSocket.latest);
  return page;
}

export async function fakeFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const { pathname } = new URL(url);
  if (options.method === "POST") {
    requests.push(["POST", pathname, options.body].filter(Boolean).join(" "));
  } else {
    questions.push(url.replace("http://backend.test", ""));
  }
  const reply = replies.get(`${options.method} ${pathname}`) ?? replies.get(pathname);
  return reply?.() ?? Response.json({});
}

export const asha: Customer = {
  id: 7,
  name: "Asha Nair",
  city: "Kochi",
  languages: "Malayalam, English",
  email_hint: "a•••@example.com",
  customer_since: "2024-03-09",
  orders: [
    {
      number: "HA1",
      bought_through: "Website",
      status: "shipped",
      placed_on: "2026-06-01",
      promised_on: "2026-06-10",
      delivered_on: null,
      items: [{ title: "Kettle", quantity: 2, price_paise: 174950, warranty_until: null }],
    },
  ],
  requests: [
    {
      reference: "RQ1",
      kind: "callback",
      status: "in_progress",
      subject: "Call back about delivery",
      notes: "Prefers mornings.",
      order_number: "HA1",
      opened_on: "2026-06-11",
      due_on: "2026-06-12",
    },
  ],
  contacts: [
    {
      id: 31,
      promise_kept_on: null,
      channel: "Phone",
      summary: "Asked where the kettle is",
      happened_on: "2026-06-11",
      outcome: "follow_up",
      promise: "Call with a delivery date",
      promise_on: "2026-06-13",
    },
  ],
};

/** Two things to do: one from a request, and one that was promised in a call. */
export const overview: Overview = {
  today: "2026-06-12",
  todos: [
    {
      customer_id: 7,
      customer_name: "Asha Nair",
      title: "Refund for kettle",
      detail: "It leaked.",
      due_on: "2026-06-10",
      overdue: true,
      contact_id: null,
      reference: "RQ1",
    },
    {
      customer_id: 8,
      customer_name: "Bela Shah",
      title: "Call with a date",
      detail: "Her order is late.",
      due_on: "2026-06-13",
      overdue: false,
      contact_id: 31,
      reference: null,
    },
  ],
  days: ["06", "07", "08", "09", "10", "11", "12"].map((day) => ({
    day: `2026-06-${day}`,
    answered: 1,
    missed: day === "12" ? 1 : 0,
  })),
  talk_seconds: 4000,
  outcomes: [{ outcome: "solved", calls: 7 }],
  people: [],
  fields_saved: 40,
  fields_by_ai: 38,
};

export function makePast(changes: Partial<PastCall> = {}): PastCall {
  return {
    id: "call-9",
    customer_name: "Asha Nair",
    phone: "+91 90000 00001",
    started_at: "2026-06-11T10:00:00Z",
    seconds: 75,
    handled_by: "Priya Nair",
    summary: "The kettle is late.",
    outcome: "follow_up",
    request_kind: "complaint",
    reference: "RQ3001",
    ...changes,
  };
}

/** A ringing call from a known customer. Pass only what should be different. */
export function makeCall(changes: Partial<Call> = {}): Call {
  return {
    id: "call-1",
    status: "ringing",
    phone: "+91 90000 00001",
    started_at: "2026-06-12T10:00:00Z",
    answered_at: null,
    ended_at: null,
    caller: "known",
    same_number: [{ id: 7, name: "Asha Nair", city: "Kochi" }],
    customer: asha,
    likely_reasons: [{ urgency: "problem", title: "Delivery is 2 days late", detail: "Kettle · HA1" }],
    transcript: [],
    draft: null,
    summary: null,
    ai_problem: null,
    ...changes,
  };
}

/** The customer and the support person taking turns, one line every five seconds. */
export function makeLines(...texts: string[]): Line[] {
  return texts.map((text, index) => ({
    number: index + 1,
    speaker: index % 2 === 0 ? "customer" : "support",
    text,
    said_at: new Date(Date.parse("2026-06-12T10:00:10Z") + index * 5000).toISOString(),
  }));
}

function makeField(name: string, label: string, changes: Partial<DraftField>): DraftField {
  return {
    name,
    label,
    type: "text",
    required: false,
    options: [],
    value: null,
    source: null, // nobody touched it
    quote: null,
    line: null,
    ...changes,
  };
}

/** An open complaint. `fields` says what is filled in, by field name. */
export function makeDraft(
  changes: Partial<Draft> = {},
  fields: Record<string, Partial<DraftField>> = {},
): Draft {
  const topics = [
    { value: "late_delivery", label: "Late delivery" },
    { value: "other", label: "Other" },
  ];
  const kettle = { value: "HA1 Kettle", label: "Kettle · HA1" };
  return {
    id: "draft-1",
    kind: "complaint",
    chosen_by: "ai",
    status: "open",
    fields: [
      makeField("topic", "Topic", { type: "choice", required: true, options: topics, ...fields.topic }),
      makeField("product", "Product", { type: "product", options: [kettle], ...fields.product }),
      makeField("wish", "Customer wants", { required: true, ...fields.wish }),
      makeField("call_on", "Call back on", { type: "date", ...fields.call_on }),
    ],
    remarks: [],
    reference: null,
    ...changes,
  };
}

/** An open summary that the AI hasn't written yet. */
export function makeSummary(
  changes: Partial<Summary> = {},
  fields: Record<string, Partial<DraftField>> = {},
): Summary {
  const outcomes = [
    { value: "solved", label: "Solved" },
    { value: "follow_up", label: "We follow up" },
  ];
  return {
    status: "open",
    written: false,
    fields: [
      makeField("summary", "Summary", { required: true, ...fields.summary }),
      makeField("outcome", "Outcome", {
        type: "choice",
        required: true,
        options: outcomes,
        ...fields.outcome,
      }),
      makeField("promise", "What we promised", { ...fields.promise }),
      makeField("promise_on", "By when", { type: "date", ...fields.promise_on }),
    ],
    ...changes,
  };
}
