// Who the company is, and what else the AI has to know to fill in its forms.

import type { PartProps } from "./SettingsPage.tsx";
import { replaced, without } from "./change.ts";

export function AiNotes({ profile, change }: PartProps) {
  const notes = profile.ai_notes;
  return (
    <section className="panel stack">
      <label>
        Company
        <input
          value={profile.name}
          maxLength={60}
          onChange={(event) => change({ name: event.target.value })}
        />
      </label>
      <label>
        What kind of company is it?
        <input
          value={profile.about}
          maxLength={400}
          onChange={(event) => change({ about: event.target.value })}
        />
        <span className="small">
          The AI is told: “You listen to a phone call at {profile.about || "…"}.”
        </span>
      </label>
      <fieldset className="answers">
        <legend>What it often gets wrong</legend>
        {notes.map((note, index) => (
          // Two notes may have the same text, so their place is all that tells them apart.
          // oxlint-disable-next-line react/no-array-index-key
          <div key={index} className="answer">
            <textarea
              aria-label={`Note ${index + 1}`}
              rows={2}
              maxLength={600}
              value={note}
              onChange={(event) => change({ ai_notes: replaced(notes, index, event.target.value) })}
            />
            <button
              type="button"
              className="quiet"
              aria-label={`Remove note ${index + 1}`}
              onClick={() => change({ ai_notes: without(notes, index) })}
            >
              Remove
            </button>
          </div>
        ))}
        <button type="button" onClick={() => change({ ai_notes: [...notes, ""] })}>
          Add a note
        </button>
        <p className="small">
          Correct the AI like a new colleague: “The day of a pickup goes into the notes.” It reads this for
          every call.
        </p>
      </fieldset>
    </section>
  );
}
