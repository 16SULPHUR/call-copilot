// The live connection to the backend, and what to do when it breaks.
//
// The backend sends the whole call every time something changes. So after a broken connection there is
// nothing to catch up on: the first message already contains everything.

import { useEffect, useState } from "react";
import { BACKEND_URL, type Call } from "./backend.ts";

const FIRST_WAIT_MS = 500;
const LONGEST_WAIT_MS = 4000; // a person may be on the phone, so never leave them waiting long

export type Connection = "connecting" | "live" | "lost";

/** Keeps a connection open and reports every message. Returns a function that stops it. */
export function watchCall(
  onCall: (call: Call | null) => void,
  onConnection: (connection: Connection) => void,
): () => void {
  let socket: WebSocket;
  let retry: ReturnType<typeof setTimeout>;
  let wait = FIRST_WAIT_MS;
  let stopped = false;

  function connect() {
    // http becomes ws, and https becomes wss, the encrypted version.
    socket = new WebSocket(`${BACKEND_URL.replace(/^http/, "ws")}/api/calls/live`);
    socket.addEventListener("message", (event: MessageEvent<string>) => {
      // Only a message proves that all is well. A backend without its database accepts the
      // connection and then drops it.
      wait = FIRST_WAIT_MS;
      onConnection("live");
      onCall(JSON.parse(event.data) as Call | null);
    });
    // Runs when an open connection breaks, and also when connecting didn't work at all.
    socket.addEventListener("close", () => {
      if (stopped) return;
      onConnection("lost");
      // Wait a little longer each time, so a struggling backend isn't flooded with attempts.
      retry = setTimeout(connect, wait);
      wait = Math.min(wait * 2, LONGEST_WAIT_MS);
    });
  }

  connect();
  return () => {
    stopped = true;
    clearTimeout(retry);
    socket.close();
  };
}

/** The current call, for use in a component. The component redraws whenever it changes. */
export function useLiveCall(): { call: Call | null; connection: Connection } {
  const [call, setCall] = useState<Call | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  // React runs the returned "stop" function when the component goes away.
  useEffect(() => watchCall(setCall, setConnection), []);
  return { call, connection };
}
