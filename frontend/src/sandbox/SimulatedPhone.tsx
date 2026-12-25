// Stands in for a real phone line. Each button makes the phone "ring" with one sample caller. After
// you answer, you hear a recorded conversation, your side included. Or you choose to talk yourself:
// then your microphone is on, and Gemini plays the customer.
// Only shown when the backend says it is running as a sandbox.

import { useState } from "react";
import { type Call, getSampleCallers, ring } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { askForMicrophone, release } from "./microphone.ts";

type Props = { call: Call | null; onRinging: () => void };

export function SimulatedPhone({ call, onRinging }: Props) {
  const { data, problem: loadProblem } = useLoaded(getSampleCallers, "callers");
  const { busy, problem, run } = useAction();
  const [live, setLive] = useState(false);
  const wait = whyWait(call);

  async function callMe(phone: string | null) {
    // Ask for the microphone now. Finding out that it doesn't work after answering is too late.
    if (live) release(await askForMicrophone());
    await ring(phone, live);
    onRinging();
  }

  return (
    <section className="simulated" aria-label="Simulated phone">
      <p>{wait ?? "Pick somebody. They are made up, and so are their orders."}</p>
      {(loadProblem ?? problem) && <p role="alert">{loadProblem ?? problem}</p>}
      {data?.can_talk && (
        <fieldset className="switch" disabled={wait !== null}>
          <legend>Who talks to them?</legend>
          <label>
            <input type="radio" checked={!live} onChange={() => setLive(false)} />A recorded voice
          </label>
          <label>
            <input type="radio" checked={live} onChange={() => setLive(true)} />
            You, with your microphone
          </label>
        </fieldset>
      )}
      {live && (
        <p className="small">
          Gemini plays the customer. Your voice goes to Google, which may use it to improve its products. We
          don't store it. A headset works best.
        </p>
      )}
      <ul className="callers">
        {data?.callers.map((caller) => (
          <li key={caller.name}>
            <button
              type="button"
              disabled={wait !== null || busy}
              onClick={() => run(() => callMe(caller.phone))}
            >
              <strong>{caller.name}</strong>
              <span>{caller.situation}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The backend refuses a new call until the last one is dealt with. Say so up front. */
function whyWait(call: Call | null): string | null {
  if (!call) return null;
  if (call.status !== "ended") return "End the current call first. Then somebody else can call.";
  const form = call.draft?.status === "open";
  const summary = call.summary?.status === "open";
  if (form && summary) return "Finish the form and the call summary first. Then somebody else can call.";
  if (form) return "Approve or discard the form first. Then somebody else can call.";
  if (summary) return "Save or skip the summary first. Then somebody else can call.";
  return null;
}
