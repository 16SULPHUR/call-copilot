// The only file that sends requests to the backend. Components call these functions and never deal
// with addresses or error formats themselves.

import type { components } from "./schema.ts";

// These types are generated from the backend's own description of its data (see `npm run types`).
// If the backend renames a field, every place here that used the old name stops compiling.
type Schemas = components["schemas"];
export type AppInfo = Schemas["AppInfo"];

const BACKEND_URL: string | undefined = import.meta.env.VITE_BACKEND_URL;
if (!BACKEND_URL) throw new Error("Set VITE_BACKEND_URL to the address of the backend");

/** Something went wrong, described in words that can be shown on the screen. */
export class BackendError extends Error {}

export function getInfo(): Promise<AppInfo> {
  return send<AppInfo>("GET", "/api/info");
}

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
  return "Something went wrong in the backend. Its window shows the details.";
}
