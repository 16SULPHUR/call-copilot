// Stands in for a real phone line. Each button makes the phone "ring" with one sample caller. After
// you answer, the backend plays that caller's written conversation, your side included.
// Only shown when the backend says it is running as a sandbox.

import { useEffect, useState } from "react";
import { type Call, getSampleCallers, ring, type SampleCaller } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";

export function SimulatedPhone({ call }: { call: Call | null }) {
  const onCall = call !== null && call.status !== "ended";
  // The backend refuses a new call until the last one's form is dealt with. Say so up front.
  const formOpen = call?.draft?.status === "open";
  const [callers, setCallers] = useState<SampleCaller[]>([]);
  const [loadProblem, setLoadProblem] = useState<string | null>(null);
  const ringing = useAction();

  // The empty list at the end means: do this once, when the phone first appears.
  useEffect(() => {
    getSampleCallers().then(setCallers, (error: Error) => setLoadProblem(error.message));
  }, []);

  const problem = loadProblem ?? ringing.problem;
  return (
    <aside className="phone">
      <h2>Simulated phone</h2>
      <p>
        {onCall
          ? "Both sides of the conversation are played for you. End the call to try another caller."
          : formOpen
            ? "Approve or discard the form first. Then someone else can call."
            : "Pick someone to call you."}
      </p>
      <ul>
        {callers.map((caller) => (
          <li key={caller.name}>
            <button
              type="button"
              disabled={onCall || formOpen || ringing.busy}
              onClick={() => ringing.run(() => ring(caller.phone))}
            >
              {caller.name}
              <span>{caller.situation}</span>
            </button>
          </li>
        ))}
      </ul>
      {problem && <p role="alert">{problem}</p>}
    </aside>
  );
}
