// The company's rules, as the support person will read them during a call.

import { useState } from "react";
import type { Policy } from "../api/backend.ts";
import { replaced, temporaryName, without } from "./change.ts";
import { Conditions } from "./Conditions.tsx";
import type { PartProps } from "./SettingsPage.tsx";

export function Policies({ profile, change }: PartProps) {
  const [chosen, setChosen] = useState(0);
  const { policies, things } = profile;
  const index = policies[chosen] ? chosen : 0;
  const policy = policies[index];
  const set = (some: Partial<Policy>) =>
    policy && change({ policies: replaced(policies, index, { ...policy, ...some }) });

  function add() {
    const name = temporaryName(policies.map((one) => one.name));
    const empty = { use_when: "", text: "", holds_if: [], yes: "Allowed", no: "Not allowed" };
    change({ policies: [...policies, { ...empty, name, title: "New rule" }] });
    setChosen(policies.length);
  }

  return (
    <div className="editor">
      <ul className="pick">
        {policies.map((one, at) => (
          <li key={one.name}>
            <button type="button" aria-pressed={at === index} onClick={() => setChosen(at)}>
              {one.title || "No name"}
            </button>
          </li>
        ))}
        <li>
          <button type="button" className="quiet" onClick={add}>
            Add a rule
          </button>
        </li>
      </ul>
      {policy && (
        <section key={policy.name} className="panel stack">
          <label>
            Name
            <input
              value={policy.title}
              maxLength={60}
              onChange={(event) => set({ title: event.target.value })}
            />
          </label>
          <label>
            When does somebody need it?
            <textarea
              rows={2}
              maxLength={400}
              value={policy.use_when}
              onChange={(event) => set({ use_when: event.target.value })}
            />
            <span className="small">The AI shows the rule when the customer says something like this.</span>
          </label>
          <label>
            The rule
            <textarea
              rows={5}
              maxLength={1000}
              value={policy.text}
              onChange={(event) => set({ text: event.target.value })}
            />
            <span className="small">Shown word for word. The AI never sees or changes it.</span>
          </label>
          <fieldset className="answers">
            <legend>Check it for each {things.item}</legend>
            <p className="small">
              If you add conditions, we work out whether all of them are true, and show the answer.
            </p>
            <Conditions
              profile={profile}
              conditions={policy.holds_if}
              onChange={(holds_if) => set({ holds_if })}
            />
          </fieldset>
          {policy.holds_if.length > 0 && (
            <div className="outcome">
              <label>
                If all are true, say
                <input
                  value={policy.yes}
                  maxLength={60}
                  onChange={(event) => set({ yes: event.target.value })}
                />
              </label>
              <label>
                If not, say
                <input
                  value={policy.no}
                  maxLength={60}
                  onChange={(event) => set({ no: event.target.value })}
                />
              </label>
            </div>
          )}
          <button
            type="button"
            className="quiet remove"
            onClick={() => {
              change({ policies: without(policies, index) });
              setChosen(0);
            }}
          >
            Remove this rule
          </button>
        </section>
      )}
    </div>
  );
}
