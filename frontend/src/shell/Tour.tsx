// Shows somebody around during their first call. It explains the idea better than any text could.
//
// The tour doesn't count its steps. It looks at the call and says what fits: the phone rings, people
// talk, a form opens. So you can do things in your own order, or wait, and it never gets out of step.

import { useEffect } from "react";
import { type Call, getSampleCallers, type Me, ring } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { navigate } from "../router.ts";
import { Icon } from "./Icon.tsx";

const KEY = "tour";
/** Remembered for one person, because the next visitor on this computer hasn't seen it. */
export const tourDone = (me: Me) => localStorage.getItem(KEY) === String(me.id);

type Step = { id: string; title: string; text: string };

export function stepFor(call: Call | null): Step {
  if (!call) {
    return {
      id: "start",
      title: "You are the support person",
      text: "A customer calls you, and you talk to them like always. The copilot listens and does the paperwork. Let's take a call. Turn your sound on.",
    };
  }
  if (call.status === "ringing") {
    return {
      id: "ringing",
      title: "You already know why",
      text: "You haven't said hello yet, but the copilot has looked up who it is, and the likely reason for the call. Now answer it.",
    };
  }
  const formOpen = call.draft?.status === "open";
  if (call.status === "active" && !call.draft) {
    return {
      id: "listening",
      title: "Just listen",
      text: "Both sides are played for you. The conversation is written down as people talk. Once it is clear what the customer needs, a form opens by itself.",
    };
  }
  if (call.status === "active" && formOpen) {
    return {
      id: "filling",
      title: "It fills itself in",
      text: "Yellow is what the AI wrote. The words it used are marked in the conversation, so you can check it at a glance. Point at a field to see its words, and change what you like. When they have said goodbye, press End call.",
    };
  }
  if (formOpen) {
    return {
      id: "approve",
      title: "Nothing is saved without you",
      text: "The call is over. Check the form, correct it if something is wrong, and press Approve. Only then does it reach the company's system.",
    };
  }
  if (call.status === "active") {
    return {
      id: "end",
      title: "The form is done",
      text: "You can end the call whenever you like. Then the copilot sums it up.",
    };
  }
  if (call.summary?.status === "open") {
    return {
      id: "summary",
      title: "The notes write themselves",
      text: "What was the call about, how did it end, and what did we promise? Check it and press Save. The colleague who takes the next call will see it.",
    };
  }
  return {
    id: "done",
    title: "That is the whole idea",
    text: "People talk to people, and the AI does the typing. What you promised is now on the home page. Let the same customer call again, and it is the first thing you see.",
  };
}

type Props = { me: Me; call: Call | null; path: string; onClose: () => void };

export function Tour({ me, call, path, onClose }: Props) {
  const { busy, problem, run } = useAction();
  const step = stepFor(call);
  // Each sample company has other callers. The first one is made for this tour.
  const { data } = useLoaded(getSampleCallers, "callers");
  const first = data?.callers[0];

  // The styles make the button or panel that this step is about glow. See "tour" in app.css.
  useEffect(() => {
    document.body.dataset.tour = step.id;
    return () => {
      delete document.body.dataset.tour;
    };
  }, [step.id]);

  function finish() {
    localStorage.setItem(KEY, String(me.id));
    onClose();
  }

  return (
    <aside className="tour" aria-label="Tour" aria-live="polite">
      <button type="button" className="quiet" aria-label="End the tour" onClick={finish}>
        <Icon name="close" />
      </button>
      <h2>{step.title}</h2>
      <p>{step.text}</p>
      {problem && <p role="alert">{problem}</p>}
      {step.id === "start" ? (
        first && (
          <button
            type="button"
            className="main"
            disabled={busy}
            onClick={() =>
              run(async () => {
                await ring(first.phone, false);
                navigate("/call");
              })
            }
          >
            Let {first.name.split(" ")[0]} call me
          </button>
        )
      ) : step.id === "done" ? (
        <button
          type="button"
          className="main"
          onClick={() => {
            finish();
            navigate("/");
          }}
        >
          Show me the home page
        </button>
      ) : (
        path !== "/call" && (
          <button type="button" className="main" onClick={() => navigate("/call")}>
            Back to the call
          </button>
        )
      )}
    </aside>
  );
}
