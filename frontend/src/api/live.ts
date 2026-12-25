// The live connection to the backend, and what to do when it breaks.
//
// The backend sends the whole call every time something changes. So after a broken connection there is
// nothing to catch up on: the first message already contains everything.

import { useEffect, useState } from "react";
import { BACKEND_URL, type Call, session } from "./backend.ts";

const FIRST_WAIT_MS = 500;
/** The backend closes with this code when you are signed out. See its api/signed_in.py. */
const SIGNED_OUT = 4401;
const LONGEST_WAIT_MS = 4000; // a person may be on the phone, so never leave them waiting long

export type Connection = "connecting" | "live" | "lost";

type Listener = {
  onMessage: (data: string | ArrayBuffer) => void;
  onLost: () => void;
};

/** Opens a connection, and opens it again whenever it breaks, until you `close` it. */
export function stayConnected(path: string, { onMessage, onLost }: Listener) {
  let socket: WebSocket;
  let retry: ReturnType<typeof setTimeout>;
  let wait = FIRST_WAIT_MS;
  let stopped = false;

  function connect() {
    // http becomes ws, and https becomes wss, the encrypted version.
    socket = new WebSocket(BACKEND_URL.replace(/^http/, "ws") + path);
    socket.binaryType = "arraybuffer"; // how sound arrives. Text always arrives as a string
    socket.addEventListener("message", (event: MessageEvent<string | ArrayBuffer>) => {
      // Only a message proves that all is well. A backend without its database accepts the
      // connection and then drops it.
      wait = FIRST_WAIT_MS;
      onMessage(event.data);
    });
    // Runs when an open connection breaks, and also when connecting didn't work at all.
    socket.addEventListener("close", (event: CloseEvent) => {
      if (stopped) return;
      if (event.code === SIGNED_OUT) return session.onLost(); // trying again wouldn't help
      onLost();
      // Wait a little longer each time, so a struggling backend isn't flooded with attempts.
      retry = setTimeout(connect, wait);
      wait = Math.min(wait * 2, LONGEST_WAIT_MS);
    });
  }

  connect();
  return {
    /** While the connection is broken, this does nothing. */
    send(data: ArrayBuffer) {
      if (socket.readyState === WebSocket.OPEN) socket.send(data);
    },
    close() {
      stopped = true;
      clearTimeout(retry);
      socket.close();
    },
  };
}

/** Reports every change to the call, and whether the connection works. Returns a "stop" function. */
export function watchCall(
  onCall: (call: Call | null) => void,
  onConnection: (connection: Connection) => void,
): () => void {
  return stayConnected("/api/calls/live", {
    onMessage: (data) => {
      onConnection("live");
      onCall(JSON.parse(data as string) as Call | null);
    },
    onLost: () => onConnection("lost"),
  }).close;
}

/** The current call, for use in a component. The component redraws whenever it changes. */
export function useLiveCall(): { call: Call | null; connection: Connection } {
  const [call, setCall] = useState<Call | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  // React runs the returned "stop" function when the component goes away.
  useEffect(() => watchCall(setCall, setConnection), []);
  return { call, connection };
}
