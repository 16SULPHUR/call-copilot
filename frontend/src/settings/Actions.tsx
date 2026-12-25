// What a support person may do with one click, and when.
//
// An admin can change the words and the conditions, or take an action away. A new one can't be made
// here, because somebody first has to program what it does in the shop's own system.

import type { Action } from "../api/backend.ts";
import { replaced, without } from "./change.ts";
import { Conditions } from "./Conditions.tsx";
import type { PartProps } from "./SettingsPage.tsx";

export function Actions({ profile, change }: PartProps) {
  const { actions, things } = profile;
  const set = (index: number, action: Action) => change({ actions: replaced(actions, index, action) });
  const blanks = ["number", "items", "status", ...things.facts.filter((f) => !f.of_item).map((f) => f.name)];
  return (
    <div className="stack">
      {actions.length === 0 && <p>There are no actions. Support people can only look.</p>}
      {actions.map((action, index) => (
        <section key={action.name} className="panel stack">
          <label>
            Text on the button
            <input
              value={action.label}
              maxLength={60}
              onChange={(event) => set(index, { ...action, label: event.target.value })}
            />
          </label>
          <fieldset className="answers">
            <legend>Only possible if</legend>
            <Conditions
              profile={profile}
              wholeOrder
              conditions={action.allowed_if}
              onChange={(allowed_if) => set(index, { ...action, allowed_if })}
            />
          </fieldset>
          <label>
            Warning before it happens
            <textarea
              rows={2}
              maxLength={400}
              value={action.warning}
              onChange={(event) => set(index, { ...action, warning: event.target.value })}
            />
          </label>
          <label>
            What it says afterwards
            <textarea
              rows={2}
              maxLength={400}
              value={action.done}
              onChange={(event) => set(index, { ...action, done: event.target.value })}
            />
            <span className="small">
              You can use {blanks.map((name) => `{${name}}`).join(" ")}
            </span>
          </label>
          <button
            type="button"
            className="quiet remove"
            onClick={() => change({ actions: without(actions, index) })}
          >
            Nobody may do this any more
          </button>
        </section>
      ))}
    </div>
  );
}
