// Stands in for a real phone line. Each button makes the phone "ring" with one sample caller. After
// you answer, you hear a recorded conversation, your side included. Or you choose to talk yourself:
// then your microphone is on, and Gemini plays the customer.
// Only shown when the backend says it is running as a sandbox.

import { useEffect, useState } from "react";
import { type Call, getSampleCallers, ring, type SampleCaller } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { askForMicrophone, release } from "./microphone.ts";
import { usePhoneLine } from "./usePhoneLine.ts";

type Props = {
  call: Call | null;
  canTalk: boolean; // false without a Gemini key
};

export function SimulatedPhone({ call, canTalk }: Props) {
  const onCall = call !== null && call.status !== "ended";
  // The backend refuses a new call until the last one is dealt with. Say so up front.
  const formOpen = call?.draft?.status === "open";
  const summaryOpen = call?.summary?.status === "open";
  const [callers, setCallers] = useState<SampleCaller[]>([]);
  const [loadProblem, setLoadProblem] = useState<string | null>(null);
  const ringing = useAction();
  const line = usePhoneLine(call);
  const [live, setLive] = useState(false);

  // The empty list at the end means: do this once, when the phone first appears.
  useEffect(() => {
    getSampleCallers().then(setCallers, (error: Error) => setLoadProblem(error.message));
  }, []);

  async function callMe(phone: string | null) {
    // Ask for the microphone now. Finding out that it doesn't work after answering is too late.
    if (live) release(await askForMicrophone());
    await ring(phone, live);
  }

  const problem = loadProblem ?? ringing.problem ?? line.problem;
  return (
    <aside className="phone">
      <h2>Simulated phone</h2>
      <p>
        {line.listening
          ? "Your microphone is on, and the customer can hear you. Greet them first."
          : onCall
            ? live
              ? "Answer, and then talk to the customer."
              : "Both sides of the conversation are played for you. End the call to try another caller."
            : formOpen && summaryOpen
              ? "Finish the form and the call summary first. Then someone else can call."
              : formOpen
                ? "Approve or discard the form first. Then someone else can call."
                : summaryOpen
                  ? "Save or skip the summary first. Then someone else can call."
                  : "Pick someone to call you."}
      </p>
      {canTalk && (
        <fieldset disabled={onCall}>
          <legend>Who answers?</legend>
          <label>
            <input type="radio" checked={!live} onChange={() => setLive(false)} />A recorded voice
          </label>
          <label>
            <input type="radio" checked={live} onChange={() => setLive(true)} />
            You, with your microphone
          </label>
          {live && (
            <p className="small">
              Gemini plays the customer. Your voice goes to Google, which may use it to improve its
              products. We don't store it. A headset works best.
            </p>
          )}
        </fieldset>
      )}
      {onCall && !line.audible && <p className="warning">Click anywhere on the page to hear the call.</p>}
      <ul>
        {callers.map((caller) => (
          <li key={caller.name}>
            <button
              type="button"
              disabled={onCall || formOpen || summaryOpen || ringing.busy}
              onClick={() => ringing.run(() => callMe(caller.phone))}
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
