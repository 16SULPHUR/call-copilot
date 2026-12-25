// How the company works: its forms and rules, what one click may do, how a call can end, and what else
// the AI should know.
//
// Everything is changed here first, and nothing reaches the backend before you click Save. So you can
// try things out, and a half-finished form never appears in front of a colleague who is on the phone.

import { useState } from "react";
import { type Company, type Profile, resetCompany, saveCompany } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useCompany } from "../company.ts";
import { Actions } from "./Actions.tsx";
import { AiNotes } from "./AiNotes.tsx";
import { lasting } from "./change.ts";
import { Forms } from "./Forms.tsx";
import { Outcomes } from "./Outcomes.tsx";
import { Policies } from "./Policies.tsx";

const PARTS = ["Forms", "Rules", "Actions", "Outcomes", "The AI"] as const;

/** What each part gets: the profile as it is on the screen, and a way to change some of it. */
export type PartProps = { profile: Profile; change: (some: Partial<Profile>) => void };

export function SettingsPage({ onSaved }: { onSaved: (company: Company) => void }) {
  const company = useCompany();
  const [part, setPart] = useState<(typeof PARTS)[number]>("Forms");
  // What is on the screen, and the version it started from. A colleague may save in the meantime, and
  // then the backend refuses this one instead of losing theirs.
  const [draft, setDraft] = useState(() => start(company));
  const { busy, problem, run } = useAction();
  const [done, setDone] = useState(false);
  const { profile } = draft;
  const changed = profile !== draft.before;
  // Somebody else saved, and nothing here would be lost: show theirs.
  if (!changed && draft.version < company.version) setDraft(start(company));

  const change: PartProps["change"] = (some) => {
    setDone(false);
    setDraft({ ...draft, profile: { ...profile, ...some } });
  };

  const send = (request: () => Promise<Company>) =>
    run(async () => {
      const saved = await request();
      setDraft(start(saved));
      onSaved(saved);
      setDone(true);
    });

  function reset() {
    if (confirm("Go back to the standard forms, rules and outcomes? Your own changes will be lost.")) {
      void send(() => resetCompany(draft.version));
    }
  }

  return (
    <div className="page settings">
      <h1>How you work</h1>
      <p className="lead">
        Describe it in plain sentences. The AI reads them, and your next call already uses them.
      </p>
      <fieldset className="switch">
        <legend className="for-screen-readers">What to change</legend>
        {PARTS.map((name) => (
          <label key={name}>
            <input type="radio" name="part" checked={part === name} onChange={() => setPart(name)} />
            {name}
          </label>
        ))}
      </fieldset>

      {part === "Forms" && <Forms profile={profile} change={change} />}
      {part === "Rules" && <Policies profile={profile} change={change} />}
      {part === "Actions" && <Actions profile={profile} change={change} />}
      {part === "Outcomes" && <Outcomes profile={profile} change={change} />}
      {part === "The AI" && <AiNotes profile={profile} change={change} />}

      {/* Always in sight, because a page with many forms is long. */}
      <div className="save-bar" hidden={!changed && !done && !company.own}>
        <button
          type="button"
          className="main"
          disabled={busy || !changed}
          onClick={() => send(() => saveCompany(lasting(profile), draft.version))}
        >
          Save
        </button>
        {changed && (
          <button
            type="button"
            disabled={busy}
            onClick={() => setDraft(start(company))}
          >
            Undo my changes
          </button>
        )}
        {problem ? (
          <p role="alert">{problem}</p>
        ) : (
          <output>{done ? "Saved. The next call uses it." : changed && "Not saved yet."}</output>
        )}
        {company.own && !changed && (
          <button type="button" className="quiet" disabled={busy} onClick={reset}>
            Back to the standard
          </button>
        )}
      </div>
    </div>
  );
}

const start = ({ profile, version }: Company) => ({ profile, before: profile, version });
