// The only file that sends requests to the backend. Components call these functions and never deal
// with addresses or error formats themselves. The live connection is next door, in live.ts.

import type { components } from "./schema.ts";

// These types are generated from the backend's own description of its data (see `npm run types`).
// If the backend renames a field, every place here that used the old name stops compiling.
type Schemas = components["schemas"];
export type AppInfo = Schemas["AppInfo"];
export type Call = Schemas["Call"];
export type Customer = Schemas["Customer"];
export type CustomerMatch = Schemas["CustomerMatch"];
export type Draft = Schemas["Draft"];
export type DraftField = Schemas["DraftField"];
export type Contact = Schemas["Contact"];
export type Line = Schemas["Line"];
export type Order = Schemas["Order"];
export type Reason = Schemas["Reason"];
export type RequestKind = Schemas["RequestKind"];
export type SampleCaller = Schemas["SampleCaller"];
export type ServiceRequest = Schemas["ServiceRequest"];
export type Summary = Schemas["Summary"];

const address: string | undefined = import.meta.env.VITE_BACKEND_URL;
if (!address) throw new Error("Set VITE_BACKEND_URL to the address of the backend");
export const BACKEND_URL = address;

/** Something went wrong, described in words that can be shown on the screen. */
export class BackendError extends Error {}

export const getInfo = () => send<AppInfo>("GET", "/api/info");

// What can be done to a call. The replies are not used: the new state of the call reaches the screen
// over the live connection, like every other change. One route means one version of the truth.
export const answer = (callId: string) => send("POST", `/api/calls/${callId}/answer`);
export const end = (callId: string) => send("POST", `/api/calls/${callId}/end`);
export const chooseCustomer = (callId: string, customerId: number) =>
  send("POST", `/api/calls/${callId}/customer`, { customer_id: customerId });
export const findByOrder = (callId: string, orderNumber: string) =>
  send("POST", `/api/calls/${callId}/order`, { order_number: orderNumber });

// The form. The backend decides what is allowed, and explains it if something isn't.
export const chooseForm = (callId: string, kind: RequestKind) =>
  send("POST", `/api/calls/${callId}/form`, { kind });
export const editField = (callId: string, name: string, value: string | null) =>
  send("POST", `/api/calls/${callId}/form/field`, { name, value });
export const approveForm = (callId: string, kind: RequestKind, values: Record<string, string>) =>
  send("POST", `/api/calls/${callId}/form/approve`, { kind, values });
export const discardForm = (callId: string) => send("POST", `/api/calls/${callId}/form/discard`);

// The summary after a call.
export const editSummary = (callId: string, name: string, value: string | null) =>
  send("POST", `/api/calls/${callId}/summary/field`, { name, value });
export const saveSummary = (callId: string, values: Record<string, string>) =>
  send("POST", `/api/calls/${callId}/summary/save`, { values });
export const skipSummary = (callId: string) => send("POST", `/api/calls/${callId}/summary/skip`);

// The simulated phone. The backend only offers these in the sandbox.
export const getSampleCallers = () => send<SampleCaller[]>("GET", "/api/sandbox/callers");
/** `live` means that you talk yourself, and Gemini plays the customer. */
export const ring = (phone: string | null, live: boolean) =>
  send("POST", "/api/sandbox/calls", { phone, live });

async function send<Reply>(method: "GET" | "POST", path: string, body?: unknown): Promise<Reply> {
  let response: Response;
  try {
    response = await fetch(BACKEND_URL + path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    // fetch only throws when no reply came back at all.
    throw new BackendError("Can't reach the backend. Check that it is running.");
  }
  if (!response.ok) throw new BackendError(await explain(response));
  return (await response.json()) as Reply;
}

/** The backend puts its explanation in `detail`. Anything else gets a general message. */
async function explain(response: Response): Promise<string> {
  const body: unknown = await response.json().catch(() => null);
  if (typeof body === "object" && body && "detail" in body && typeof body.detail === "string") {
    return body.detail;
  }
  return "That didn't work. Check what you entered, or look in the backend's window.";
}
