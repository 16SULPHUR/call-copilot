// The whole page: the simulated phone on the left, and the call on the right.

import { useEffect, useState } from "react";
import { type AppInfo, type Call, getInfo } from "./api/backend.ts";
import { type Connection, useLiveCall } from "./api/live.ts";
import { CallScreen, callerName } from "./call/CallScreen.tsx";
import { SimulatedPhone } from "./sandbox/SimulatedPhone.tsx";

export function App() {
  const { call, connection } = useLiveCall();
  const [info, setInfo] = useState<AppInfo | null>(null);

  // Ask only once the live connection works. If the backend starts later than the page, this then
  // happens by itself, without refreshing.
  useEffect(() => {
    if (connection !== "live" || info) return;
    // A failure needs no message here: the connection line below already says what is wrong.
    getInfo().then(setInfo, () => {});
  }, [connection, info]);

  const news = call ? `${NEWS[call.status]}: ${callerName(call)}` : "";
  // The browser tab shows who is ringing, even while the person is looking at another tab.
  useEffect(() => {
    document.title = call && call.status !== "ended" ? news : "Call Copilot";
  }, [call, news]);

  return (
    <div className="page">
      {info?.sandbox && <SimulatedPhone callOpen={call !== null && call.status !== "ended"} />}
      <main>
        <header className="top">
          <span>{info?.company_name}</span>
          <ConnectionLine connection={connection} />
        </header>
        {/* Not visible. Screen readers read it aloud whenever its text changes. */}
        <output className="for-screen-readers">{news}</output>
        {call ? <CallScreen key={call.id} call={call} /> : <Waiting />}
      </main>
    </div>
  );
}

const NEWS: Record<Call["status"], string> = {
  ringing: "Ringing",
  active: "On call",
  ended: "Call ended",
};

function ConnectionLine({ connection }: { connection: Connection }) {
  if (connection === "lost") {
    return (
      <span className="connection lost" role="alert">
        Not connected, so this page may be out of date. Check that the backend and its database are
        running. Trying again…
      </span>
    );
  }
  return (
    <span className={`connection ${connection}`}>
      {connection === "live" ? "Connected" : "Connecting…"}
    </span>
  );
}

function Waiting() {
  return (
    <div className="waiting">
      <h1>Waiting for a call</h1>
      <p>The caller's details appear here as soon as the phone rings.</p>
    </div>
  );
}
