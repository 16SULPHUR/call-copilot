// Stand-ins for the backend, so these tests need no server and can break the connection on purpose.

import { act } from "@testing-library/react";
import type { Call, Customer, Line } from "../src/api/backend.ts";

/** Replaces the browser's WebSocket. The test decides what the "backend" says, and when. */
export class FakeSocket extends EventTarget {
  static all: FakeSocket[] = [];

  /** The connection the page opened most recently. */
  static get latest(): FakeSocket {
    const socket = FakeSocket.all.at(-1);
    if (!socket) throw new Error("The page hasn't opened a connection");
    return socket;
  }

  constructor(readonly url: string) {
    super();
    FakeSocket.all.push(this);
  }

  // act() makes React finish redrawing before the test looks at the page.
  send(call: Call | null) {
    act(() => {
      this.dispatchEvent(new MessageEvent("message", { data: JSON.stringify(call) }));
    });
  }

  drop() {
    act(() => {
      this.dispatchEvent(new Event("close"));
    });
  }

  close() {}
}

/** Every request the page made, as "POST /path {body}". */
export const requests: string[] = [];

/** Replies by address. A test can add or replace one. Anything else gets an empty success. */
export const replies = new Map<string, () => Response>();

export function resetBackend() {
  FakeSocket.all = [];
  requests.length = 0;
  replies.clear();
  replies.set("/api/info", () => Response.json({ company_name: "Test Shop", sandbox: true }));
  replies.set("/api/sandbox/callers", () =>
    Response.json([
      { name: "Asha", phone: "+919000000001", situation: "Her order is late" },
      { name: "Hidden number", phone: null, situation: "No number is sent" },
    ]),
  );
}

export async function fakeFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const { pathname } = new URL(url);
  if (options.method === "POST") {
    requests.push(["POST", pathname, options.body].filter(Boolean).join(" "));
  }
  return replies.get(pathname)?.() ?? Response.json({});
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
  contacts: [{ channel: "Phone", summary: "Asked where the kettle is", happened_on: "2026-06-11" }],
};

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
