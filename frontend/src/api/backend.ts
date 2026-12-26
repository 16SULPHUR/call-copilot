// The only file that sends requests to the backend. Components call these functions and never deal
// with addresses or error formats themselves. The live connection is next door, in live.ts.

import type { components } from "./schema.ts";

// These types are generated from the backend's own description of its data (see `npm run types`).
// If the backend renames a field, every place here that used the old name stops compiling.
type Schemas = components["schemas"];
export type AppInfo = Schemas["AppInfo"];
export type Colleague = Schemas["Colleague"];
export type CustomerPage = Schemas["CustomerPage"];
export type Me = Schemas["Me"];
export type NewPassword = Schemas["NewPassword"];
export type OpenedCall = Schemas["OpenedCall"];
export type Overview = Schemas["Overview"];
export type PastCall = Schemas["PastCall"];
export type PastCalls = Schemas["PastCalls"];
export type Role = Schemas["Role"];
export type SampleCallers = Schemas["SampleCallers"];
export type Company = Schemas["CompanyPage"];
export type Profile = Schemas["Profile"];
export type ProfileForm = Schemas["Form"];
export type FormField = Schemas["Field"];
export type Outcome = Schemas["Outcome"];
export type Policy = Schemas["Policy"];
export type Action = Schemas["Action"];
export type Condition = Schemas["Condition"];
export type PolicyNote = Schemas["PolicyNote"];
export type PossibleAction = Schemas["PossibleAction"];
export type TicketField = Schemas["TicketField"];
export type Todo = Schemas["Todo"];
export type ConnectionsPage = Schemas["ConnectionsPage"];
export type Choice = Schemas["Choice"];
export type Offer = Schemas["Offer"];
export type Preview = Schemas["Preview"];
export type ConnectionInput = Schemas["Input"];
// The rules of a policy also have a "Check". With two of the same name, the backend writes where each is from.
export type ConnectionCheck = Schemas["call_copilot__connections__manager__Check"];
export type Call = Schemas["Call"];
export type Customer = Schemas["Customer"];
export type CustomerMatch = Schemas["CustomerMatch"];
export type Draft = Schemas["Draft"];
export type DraftField = Schemas["DraftField"];
export type Contact = Schemas["Contact"];
export type Line = Schemas["Line"];
export type Order = Schemas["Order"];
export type Reason = Schemas["Reason"];
export type SampleCaller = Schemas["SampleCaller"];
export type ServiceRequest = Schemas["ServiceRequest"];
export type Summary = Schemas["Summary"];

const address: string | undefined = import.meta.env.VITE_BACKEND_URL;
if (!address) throw new Error("Set VITE_BACKEND_URL to the address of the backend");
// "/" means: at the same address as this page. That is how it is online, see hosting/cloudfront.json.
export const BACKEND_URL = address === "/" ? location.origin : address;

/** Something went wrong, described in words that can be shown on the screen. */
export class BackendError extends Error {}

/** Runs when the backend says that nobody is signed in any more. App.tsx fills this in. */
export const session = { onLost: () => {} };

export const getInfo = () => send<AppInfo>("GET", "/api/info");

// Who is signed in. The browser keeps the secret in a cookie that this code can't even read, and
// sends it along by itself. So there is nothing to store or to pass around here.
export const whoAmI = () => send<Me | null>("GET", "/api/session");
export const signIn = (email: string, password: string) =>
  send<Me>("POST", "/api/session", { email, password });
/** `company` is the key of a sample company, see `samples` in AppInfo. */
export const startDemo = (company: string) => send<Me>("POST", "/api/session/demo", { company });
export const signOut = () => send("POST", "/api/session/end");
export const changePassword = (current: string, next: string) =>
  send<Me>("POST", "/api/session/password", { current, new: next });

// The team. The backend only lets admins do this.
export const getTeam = () => send<Colleague[]>("GET", "/api/team");
export const addColleague = (name: string, email: string, role: Role) =>
  send<NewPassword>("POST", "/api/team", { name, email, role });
export const changeColleague = (id: number, role: Role, active: boolean) =>
  send("POST", `/api/team/${id}`, { role, active });
export const resetPassword = (id: number) => send<NewPassword>("POST", `/api/team/${id}/password`);

// How the company works. Only an admin may change it, or a visitor in their own copy.
export const getCompany = () => send<Company>("GET", "/api/company");
export const saveCompany = (profile: Profile, version: number) =>
  send<Company>("POST", "/api/company", { profile, version });
export const resetCompany = (version: number) => send<Company>("POST", "/api/company/reset", { version });
export const getTicketFields = () => send<TicketField[]>("GET", "/api/company/ticket-fields");

// The company's own store and help desk. The backend only lets admins do this, and never sends a key back.
export const getPreviews = () => send<Preview[]>("GET", "/api/connections/previews");
export const getConnections = () => send<ConnectionsPage>("GET", "/api/connections");
/** `values` are the keys, by the name of the input. */
export const connectService = (service: string, values: Record<string, string>) =>
  send<ConnectionsPage>("POST", `/api/connections/${service}`, { values });
export const checkConnection = (kind: Choice["kind"]) =>
  send<ConnectionCheck>("POST", `/api/connections/${kind}/check`);
export const disconnectService = (kind: Choice["kind"]) =>
  send<ConnectionsPage>("POST", `/api/connections/${kind}/disconnect`);

// The pages beside the call.
export const getOverview = () => send<Overview>("GET", "/api/overview");
export const getPastCalls = (search: string, before?: string) =>
  send<PastCalls>("GET", `/api/history?${new URLSearchParams({ search, ...(before && { before }) })}`);
export const getPastCall = (callId: string) => send<OpenedCall>("GET", `/api/history/${callId}`);
export const searchCustomers = (search: string) =>
  send<CustomerMatch[]>("GET", `/api/customers?${new URLSearchParams({ search })}`);
export const getCustomer = (id: number) => send<CustomerPage>("GET", `/api/customers/${id}`);
/** `done` false takes it back, after a click by mistake. */
export const tickOff = ({ contact_id, reference }: Todo, done: boolean) =>
  send("POST", contact_id ? `/api/promises/${contact_id}/done` : `/api/requests/${reference}/done`, {
    done,
  });

// What can be done to a call. The replies are not used: the new state of the call reaches the screen
// over the live connection, like every other change. One route means one version of the truth.
export const answer = (callId: string) => send("POST", `/api/calls/${callId}/answer`);
export const end = (callId: string) => send("POST", `/api/calls/${callId}/end`);
export const chooseCustomer = (callId: string, customerId: number) =>
  send("POST", `/api/calls/${callId}/customer`, { customer_id: customerId });
export const findByOrder = (callId: string, orderNumber: string) =>
  send("POST", `/api/calls/${callId}/order`, { order_number: orderNumber });

// The form. The backend decides what is allowed, and explains it if something isn't.
export const chooseForm = (callId: string, kind: string) =>
  send("POST", `/api/calls/${callId}/form`, { kind });
export const editField = (callId: string, name: string, value: string | null) =>
  send("POST", `/api/calls/${callId}/form/field`, { name, value });
export const approveForm = (callId: string, kind: string, values: Record<string, string>) =>
  send("POST", `/api/calls/${callId}/form/approve`, { kind, values });
export const discardForm = (callId: string) => send("POST", `/api/calls/${callId}/form/discard`);

/** Something in the company's own system, such as cancelling an order. Only after a second click. */
export const doAction = (callId: string, name: string, orderNumber: string) =>
  send("POST", `/api/calls/${callId}/actions`, { name, order_number: orderNumber });

// The summary after a call.
export const editSummary = (callId: string, name: string, value: string | null) =>
  send("POST", `/api/calls/${callId}/summary/field`, { name, value });
export const saveSummary = (callId: string, values: Record<string, string>) =>
  send("POST", `/api/calls/${callId}/summary/save`, { values });
export const skipSummary = (callId: string) => send("POST", `/api/calls/${callId}/summary/skip`);

// The simulated phone. The backend only offers these in the sandbox.
export const getSampleCallers = () => send<SampleCallers>("GET", "/api/sandbox/callers");
/** `live` means that you talk yourself, and Gemini plays the customer. */
export const ring = (phone: string | null, live: boolean) =>
  send("POST", "/api/sandbox/calls", { phone, live });

async function send<Reply>(method: "GET" | "POST", path: string, body?: unknown): Promise<Reply> {
  let response: Response;
  try {
    response = await fetch(BACKEND_URL + path, {
      method,
      credentials: "include", // send the cookie along, although the backend has another address
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    // fetch only throws when no reply came back at all.
    throw new BackendError("Can't reach the backend. Check that it is running.");
  }
  if (response.status === 401) session.onLost();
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
