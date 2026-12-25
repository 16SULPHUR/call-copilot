// How a call can end. The summary after each call has one of these.

import type { Outcome } from "../api/backend.ts";
import { replaced, temporaryName, without } from "./change.ts";
import type { PartProps } from "./SettingsPage.tsx";

// The app has to know what an outcome means, whatever the company calls it. A promise is only kept in
// mind while something is still to do, for example.
const ENDINGS: Record<Outcome["ending"], string> = {
  done: "Solved: nobody has to do anything",
  ours: "We still have to do something",
  theirs: "The customer has to do something",
  open: "Not solved, and we leave it there",
};

export function Outcomes({ profile: { outcomes }, change }: PartProps) {
  const set = (index: number, outcome: Outcome) =>
    change({ outcomes: replaced(outcomes, index, outcome) });
  const add = () => {
    const value = temporaryName(outcomes.map((one) => one.value));
    change({ outcomes: [...outcomes, { value, label: "New outcome", meaning: "", ending: "ours" }] });
  };
  return (
    <div className="stack">
      {outcomes.map((outcome, index) => (
        <section key={outcome.value} className="panel outcome">
          <label>
            Name
            <input
              value={outcome.label}
              maxLength={60}
              onChange={(event) => set(index, { ...outcome, label: event.target.value })}
            />
          </label>
          <label>
            What it means for us
            <select
              value={outcome.ending}
              onChange={(event) =>
                set(index, { ...outcome, ending: event.target.value as Outcome["ending"] })
              }
            >
              {Object.entries(ENDINGS).map(([ending, text]) => (
                <option key={ending} value={ending}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          <label className="wide">
            When does the AI choose it?
            <textarea
              rows={2}
              maxLength={400}
              value={outcome.meaning}
              onChange={(event) => set(index, { ...outcome, meaning: event.target.value })}
            />
          </label>
          {outcomes.length > 2 && (
            <button
              type="button"
              className="quiet remove"
              onClick={() => change({ outcomes: without(outcomes, index) })}
            >
              Remove this outcome
            </button>
          )}
        </section>
      ))}
      <button type="button" onClick={add}>
        Add an outcome
      </button>
    </div>
  );
}
